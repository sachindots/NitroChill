# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import chill as c


def sample(**changes):
    return dict(dict(cpu=60, gpu=55, igpu=50, cpu_rpm=2400, gpu_rpm=2200,
                     cpu_load=10, gpu_load=3, igpu_load=2), **changes)


class PolicyTests(unittest.TestCase):
    def test_high_load_per_device(self):
        for key in ('cpu_load', 'gpu_load', 'igpu_load'):
            p = c.Policy()
            data = sample(**{key: 90})
            self.assertFalse(p.decide(data, 1)[0])
            self.assertTrue(p.decide(data, 4)[0])

    def test_brief_spike(self):
        p = c.Policy()
        for pct in [90, 89, 100, 0]:
            self.assertFalse(p.decide(sample(cpu_load=pct), 0)[0])

    def test_hot_triggers_immediately(self):
        for key, threshold in c.LIMITS.items():
            self.assertTrue(c.Policy().decide(sample(**{key: threshold}), 0)[0])

    def test_hysteresis_and_cooldown(self):
        p = c.Policy()
        for t, cpu in [(0, 85), (10, 78), (36, 79), (44, 75), (73, 75)]:
            self.assertTrue(p.decide(sample(cpu=cpu), t)[0])
        self.assertFalse(p.decide(sample(cpu=75), 74)[0])

    def test_sensor_loss(self):
        p = c.Policy()
        self.assertFalse(p.decide(sample(cpu=None), 0)[0])
        self.assertTrue(p.decide(sample(cpu=None, gpu=83), 1)[0])
        self.assertFalse(p.decide(sample(cpu=None, gpu=None), 2)[0])

    def test_turbo_and_cancel(self):
        p = c.Policy('auto')
        p.choose('turbo', 10)
        self.assertTrue(p.decide(sample(), 10)[0])
        self.assertTrue(p.decide(sample(), 309)[0])
        self.assertFalse(p.decide(sample(cpu=95), 310)[0])
        p.choose('turbo', 400)
        p.choose('auto', 401)
        self.assertFalse(p.decide(sample(), 402)[0])

    def test_turbo_reverts_to_adaptive_when_hot(self):
        p = c.Policy()
        p.choose('turbo', 0)
        self.assertTrue(p.decide(sample(gpu=82), 300)[0])

    def test_missing_nvidia(self):
        self.assertTrue(c.Policy().decide(sample(gpu=None, gpu_load=None, cpu=94), 0)[0])

    def test_asleep_gpu_not_polled(self):
        with patch.object(c, 'read', return_value='suspended'), patch('subprocess.check_output') as query:
            self.assertEqual(c.nvidia(Path('fake')), (None, None, 'asleep', None))
            query.assert_not_called()

    def test_bad_readings(self):
        self.assertIsNone(c.number('N/A'))
        self.assertIsNone(c.number('65535', 15000))
        self.assertIsNone(c.utilization((5,3), (5,3)))
        self.assertEqual(c.utilization((5,3), (105,13)), 90)

    def test_predictive_ramp_on_each_sensor(self):
        for key, limit in c.LIMITS.items():
            policy = c.Policy()
            for t, gap in [(0, 10), (3, 8), (6, 5)]:
                data = sample(**{key: limit-gap, key+'_load': 62})
                boost, why = policy.decide(data, t)
                self.assertEqual(boost, t == 6)
            self.assertIn('warming quickly', why)

    def test_ignore_spike_or_stale_history(self):
        for values in [[(0,70),(3,83),(6,80)],[(0,70),(3,76),(18,81)]]:
            policy = c.Policy()
            for now, value in values:
                self.assertFalse(policy.decide(sample(cpu=value, cpu_load=85), now)[0])

    def test_thermal_flag(self):
        policy = c.Policy()
        self.assertTrue(policy.decide(sample(thermal_slowdown=True), 0)[0])
        policy.choose('auto', 1)
        self.assertFalse(policy.decide(sample(thermal_slowdown=True), 2)[0])

    def test_light_load_release(self):
        policy = c.Policy()
        self.assertTrue(policy.decide(sample(cpu=90), 1)[0])
        for t in range(3, 93, 3):
            self.assertTrue(policy.decide(sample(cpu=80), t)[0])
        self.assertFalse(policy.decide(sample(cpu=80), 93)[0])

    def test_sustained_work_prevents_idle_release(self):
        policy = c.Policy()
        self.assertTrue(policy.decide(sample(cpu=90), 1)[0])
        for t in range(3, 105, 3):
            self.assertTrue(policy.decide(sample(cpu=80, gpu_load=64), t)[0])

    def test_legacy_alias(self):
        p = c.Policy('auto')
        p.choose('adaptive', 0)
        self.assertEqual(p.mode, 'smart')

    def test_nvidia_diagnostics(self):
        with patch.object(c, 'read', return_value='active'), patch.object(Path, 'exists', return_value=True):
            with patch('subprocess.check_output', return_value='87, 62, Active, Not Active'):
                self.assertEqual(c.nvidia(Path('fake')), (87, 62, 'active', True))
            error = c.subprocess.CalledProcessError(1, 'nvidia-smi')
            with patch('subprocess.check_output', side_effect=[error,'73, 45']):
                self.assertEqual(c.nvidia(Path('fake')), (73, 45, 'active', None))

    def test_lighting(self):
        for mode in range(6):
            cmd = f'rgb {mode} 4 100 1 112233 445566 778899 aabbcc'
            self.assertEqual(c.light_packet(cmd), f'0{mode}046401112233445566778899aabbcc')

    def test_malformed_rgb(self):
        for params in ['6 1 88 1','0 0 22 1','-1 5 0 2','0 9 101 1','0 5 0 0','0 5 0 3']:
            with self.assertRaises(ValueError):
                c.light_packet(f'rgb {params} 112233 334455 667788 aabbcc')
        with self.assertRaises(ValueError):
            c.light_packet('rgb 0 3 0 1 ffffff ffffff ffffff xxxxxx')


class FakeDevice(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        for key in ['WMI', 'RUN', 'STATE']:
            directory = folder / key
            directory.mkdir()
            change = patch.object(c, key, directory)
            change.start()
            self.addCleanup(change.stop)
        self.ctrl = c.Controller()
        self.ctrl.sensors.sample = sample
        self.ctrl.control(0)

    def test_stall_and_reset(self):
        self.ctrl.command('turbo', 1)
        self.assertEqual(c.read(c.WMI / 'cooling'), 'turbo')
        self.ctrl.sensors.sample = lambda: sample(cpu_rpm=0)
        self.ctrl.control(16)
        self.assertTrue(self.ctrl.trip)
        self.assertEqual(c.read(c.WMI / 'cooling'), 'auto')
        with self.assertRaises(ValueError):
            self.ctrl.command('turbo', 20)
        self.ctrl.command('auto', 21)
        self.assertFalse(self.ctrl.trip)

    def test_persistence(self):
        line = 'rgb 3 3 70 2 112233 445566 778899 AABBCC'
        self.ctrl.command(line, 10)
        self.assertEqual(c.read(c.WMI / 'lighting'), c.light_packet(line))
        self.ctrl.command('auto', 10)
        self.ctrl.command('turbo', 11)
        other = c.Controller()
        self.assertEqual(other.light, line)
        self.assertEqual(other.policy.mode, 'auto')
        self.assertEqual(other.policy.end, 0)

    def test_resume(self):
        self.ctrl.command('turbo', 5)
        self.ctrl.previous = 5
        with patch.object(c, 'clock', return_value=30):
            self.ctrl.tick()
        self.assertEqual(c.read(c.WMI / 'cooling'), 'auto')

    def test_control_permissions(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
            path = str(c.RUN / 'control')
            server.bind(path)
            server.listen()
            for access, payload, expect_ok in [(False, b'turbo', False), (True,b'bad',False),
                                                (True,b'turbo',True), (True,b'auto',True)]:
                with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
                    client.connect(path)
                    client.send(payload)
                    with patch.object(c, 'allowed', return_value=access):
                        c.process(server, self.ctrl)
                    self.assertEqual(client.recv(512) == b'OK', expect_ok)


if __name__ == '__main__':
    unittest.main()
