# SPDX-License-Identifier: GPL-2.0-only
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import chill as c
from test_chill import sample


class CurveTests(unittest.TestCase):
    def test_bounds_and_monotonicity(self):
        values = [c.Curve.target(t/10) for t in range(400, -101, -1)]
        self.assertEqual(sorted(values), values)
        self.assertEqual(set(values), {0,70,75,80,85,90,95,100})

    def test_gradual_rise_and_cooldown(self):
        fan = c.Curve()
        for i, duty in enumerate((0,70,75,80,85,90,95,100)):
            s = sample(cpu=67+3*max(0,i-1), cpu_load=60)
            self.assertEqual(fan.step(s, 3*i, duty == 100), duty)
        for t, duty in [(24,100),(27,95),(30,95),(33,90),(39,85),(45,80),(51,75),(57,70),(63,0)]:
            self.assertEqual(fan.step(sample(), t, False), duty)

    def test_deadband(self):
        fan = c.Curve()
        for t in [0,3]:
            fan.step(sample(cpu=73), t, False)
        self.assertEqual(fan.step(sample(cpu=72.5), 12, False),80)
        self.assertEqual(fan.step(sample(cpu=71), 15, False),75)

    def test_no_takeover_if_auto_fast(self):
        fan = c.Curve()
        for t in [0,3,6]:
            self.assertEqual(fan.step(sample(cpu=78,gpu_rpm=4300),t,False),0)

    def test_loss_of_telemetry(self):
        for key in ('cpu','gpu','igpu','cpu_rpm','gpu_rpm'):
            fan = c.Curve()
            fan.step(sample(cpu=75),0,False)
            self.assertEqual(fan.step(sample(cpu=75),3,False),80)
            self.assertEqual(fan.step(sample(**{key:None}),6,False),0)

    def test_sleeping_gpu(self):
        fan = c.Curve()
        for t in [0,3]:
            duty = fan.step(sample(gpu=None,gpu_state='asleep',cpu=73), t,False)
        self.assertEqual(duty,80)

    def test_hot_and_turbo_never_wait(self):
        for kwargs in [dict(gpu=79), dict(igpu=88), dict(cpu=91), dict(thermal_slowdown=True)]:
            self.assertEqual(c.Curve().step(sample(**kwargs),0,False),100)
        self.assertEqual(c.Curve().step(sample(cpu=None),0,True),100)

    def test_light_use_returns_auto(self):
        fan = c.Curve()
        for t in range(0,150,3):
            duty=fan.step(sample(cpu=71),t,False)
        self.assertEqual(duty,0)


class BackendTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for key in ('RUN','STATE','WMI','DMI','ACER_HWMON'):
            p=pathlib.Path(d.name,key)
            p.mkdir()
            change=patch.object(c,key,p)
            change.start()
            self.addCleanup(change.stop)
        (c.WMI/'steps').write_text(c.STEPS)
        (c.WMI/'cooling').write_text('auto')
        self.d = c.Controller()
        self.d.sensors.sample = lambda: sample(cpu=75,cpu_load=52)

    def test_curve_opt_in_and_cancel(self):
        for t in (0,3):
            self.d.control(t)
        self.assertFalse(self.d.smooth)
        self.assertEqual(self.d.last,'auto')
        self.d.command('curve on',6)
        self.d.control(9)
        self.assertEqual(self.d.last, '80')
        self.assertTrue(c.Controller().smooth)
        self.d.command('curve off',12)
        self.assertEqual(self.d.last,'auto')

    def test_old_module_rejects_curve(self):
        (c.WMI/'steps').unlink()
        with self.assertRaises(ValueError):
            c.Controller().command('curve on',0)

    def test_duty_failure_falls_back(self):
        self.d.command('curve on',0)
        apply = self.d.fans.apply
        def fail(mode):
            if mode.isdigit():
                raise OSError('firmware refused')
            apply(mode)
        self.d.fans.apply=fail
        self.d.control(3)
        self.assertEqual(self.d.last,'auto')
        self.assertFalse(self.d.smooth)
        self.assertFalse(c.Controller().smooth)
        self.d.sensors.sample=lambda: sample(thermal_slowdown=True)
        self.d.control(6)
        self.assertEqual(self.d.last,'turbo')

    def test_full_path_load_trigger(self):
        self.d.command('curve on',0)
        self.d.control(3)
        self.d.sensors.sample=lambda: sample(gpu_load=99)
        self.d.control(6)
        self.d.control(9)
        self.assertEqual(self.d.last,'turbo')
        self.d.command('auto',10)
        self.assertEqual(self.d.last,'auto')

    def test_resume_drops_old_curve_level_and_timer(self):
        self.d.command('curve on',0)
        self.d.control(3)
        self.d.command('turbo',5)
        self.d.previous=6
        with patch.object(c,'clock',return_value=35):
            self.d.tick()
        self.assertEqual(self.d.last,'auto')
        self.assertEqual(self.d.policy.end,0)
        self.assertEqual(c.history()[0]['timestamp'],35)

    def test_history_expiry_and_gaps(self):
        h=c.History()
        for t in range(0,7201,3):
            h.add(dict(timestamp=t,gpu=None))
        self.assertEqual(len(h.records),1201)
        h.add(dict(timestamp=7200,gpu=95))
        h.save()
        self.assertIsNone(c.history()[-1]['gpu'])
        self.assertEqual(c.history()[0]['timestamp'],3600)
        h.add(dict(timestamp=10801))
        self.assertEqual(len(h.records),1)

    def test_history_read_error(self):
        (c.RUN/'history.json').write_text('not valid')
        self.assertEqual(c.history(),[])

    def test_native_model_and_rollback(self):
        (c.DMI/'sys_vendor').write_text('Acer')
        (c.DMI/'product_name').write_text('Nitro AN515-58')
        self.assertIsNone(c.native_device())
        h=c.ACER_HWMON/'hwmon9'
        h.mkdir()
        (h/'name').write_text('acer')
        for key in ('pwm1_enable','pwm2_enable','fan1_input','fan2_input'):
            (h/key).write_text('2')
        for model in c.NATIVE_MODELS:
            (c.DMI/'product_name').write_text(model)
            self.assertEqual(c.native_device(),h)
        hw=c.Fans(h)
        hw.apply('turbo')
        self.assertEqual(c.read(h/'pwm1_enable'),'0')
        with self.assertRaises(ValueError):
            hw.apply('70')
        hw.apply('auto')
        write=c.write
        def fault(path, value):
            if path.name=='pwm2_enable' and value=='0':
                raise OSError('simulated')
            write(path,value)
        with patch.object(c,'write',side_effect=fault), self.assertRaises(OSError):
            hw.apply('turbo')
        self.assertEqual([c.read(h/f'pwm{i}_enable') for i in [1,2]],['2','2'])
        (c.DMI/'product_name').write_text('Nitro AN515-44')
        self.assertIsNone(c.native_device())

    def test_native_ignores_rgb(self):
        with patch.object(c,'native_device',return_value=c.ACER_HWMON):
            native=c.Controller()
        self.assertFalse(native.fans.supports_steps)
        with self.assertRaises(ValueError):
            native.command('rgb 3 2 60 1 000000 112233 445566 778899',0)
