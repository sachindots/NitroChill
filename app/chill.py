# SPDX-License-Identifier: GPL-2.0-only
"""NitroChill sensor reader, control policy, local service and CLI."""
import ctypes
import json
from pathlib import Path
import re
import select
import signal
import socket
import struct
import subprocess
import sys
import time

WMI = Path('/sys/bus/wmi/devices/7A4DDFE7-5B5D-40B4-8595-4408E0CC7F56')
RUN = Path('/run/nitrochill')
STATE = Path('/var/lib/nitrochill')
SAMPLE = 3
LIMITS = {'cpu': 85, 'gpu': 78, 'igpu': 80}
NAMES = {'cpu': 'CPU', 'gpu': 'NVIDIA', 'igpu': 'Radeon'}
EFFECTS = ['Static', 'Breathing', 'Neon', 'Wave', 'Shifting', 'Zoom']
COLORS = ['30EAC9', '38ACFF', '956BFF', 'FF5789']


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def number(raw, high=100, low=0):
    try:
        n = int(raw)
        if low <= n <= high:
            return n
    except (ValueError, TypeError):
        pass
    return None


def temp(path):
    value = number(read(path), 120000, 5000)
    return round(value / 1000, 1) if value else None


def atomic(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(value)
    tmp.replace(path)


def conflicts():
    modules = ('acer_fan_ctl', 'acer_kbd_rgb', 'linuwu_sense', 'facer',
               'acer_nitro_ec', 'acer_rgb', 'acer_wmi_gaming')
    for mod in modules:
        if Path('/sys/module', mod).exists():
            return f'Competing driver loaded: {mod}'
    for d in Path('/sys/class/hwmon').glob('hwmon*'):
        if read(d / 'name').startswith('acer') and (d / 'pwm1_enable').exists():
            return 'Native Acer PWM is already available'
    return ''


def check():
    for key, required in (('sys_vendor', 'Acer'), ('product_name', 'Nitro AN515-45'),
                          ('board_name', 'Scala_CAS')):
        if read(Path('/sys/class/dmi/id', key)) != required:
            return f'Unsupported hardware. Expected {required}.'
    if not WMI.exists():
        return 'Acer gaming WMI device missing'
    return conflicts()


def cpu_ticks():
    with open('/proc/stat') as f:
        values = list(map(int, f.readline().split()[1:9]))
    return sum(values), values[3] + values[4]


def utilization(previous, current):
    elapsed = current[0] - previous[0]
    if elapsed <= 0:
        return None
    return number(round(100 * (1 - (current[1] - previous[1]) / elapsed)))


def nvidia(device):
    unavailable = (None, None, 'unavailable', None)
    if device is None:
        return unavailable
    state = read(device / 'power/runtime_status')
    if state in ('suspended', 'suspending', 'resuming'):
        return None, None, 'asleep', None
    if state != 'active' or not Path('/dev/nvidiactl').exists():
        return unavailable
    fields = 'temperature.gpu,utilization.gpu'
    flags = ',clocks_event_reasons.sw_thermal_slowdown,clocks_event_reasons.hw_thermal_slowdown'
    for query in (fields + flags, fields):
        try:
            output = subprocess.check_output(
                ['/usr/bin/nvidia-smi', '-i', device.name,
                 '--query-gpu=' + query, '--format=csv,noheader,nounits'],
                text=True, timeout=1.5, stderr=subprocess.DEVNULL)
            t, pct, *reasons = [x.strip() for x in output.strip().split(',')]
            slowdown = True if 'Active' in reasons else (
                False if reasons == ['Not Active', 'Not Active'] else None)
            return number(t, 115, 5), number(pct), 'active', slowdown
        except subprocess.CalledProcessError:
            continue  # An older driver may lack clock event fields.
        except (OSError, ValueError, subprocess.TimeoutExpired):
            break
    return unavailable


class Sensors:
    def __init__(self):
        self.before = cpu_ticks()
        self.nv = next((d for d in Path('/sys/bus/pci/devices').glob('*')
                        if read(d / 'vendor') == '0x10de'
                        and read(d / 'class').startswith('0x03')), None)

    def sample(self):
        hw = {read(d / 'name'): d for d in Path('/sys/class/hwmon').glob('hwmon*')}
        cpu = temp(hw['k10temp'] / 'temp1_input') if 'k10temp' in hw else None
        integrated = busy = None
        if 'amdgpu' in hw:
            integrated = temp(hw['amdgpu'] / 'temp1_input')
            busy = number(read(hw['amdgpu'] / 'device/gpu_busy_percent'))
        gpu, gpu_load, state, slowdown = nvidia(self.nv)
        raw = read(WMI / 'telemetry').split()
        a, b, fallback = raw if len(raw) == 3 else ('', '', '')
        if gpu is None and state != 'asleep':
            gpu = number(fallback, 115, 5)
            if gpu is not None:
                state = 'firmware'
        now = cpu_ticks()
        cpu_load = utilization(self.before, now)
        self.before = now
        return dict(cpu=cpu, cpu_load=cpu_load, igpu=integrated, igpu_load=busy,
                    gpu=gpu, gpu_load=gpu_load, gpu_state=state, thermal_slowdown=slowdown,
                    cpu_rpm=number(a, 15000), gpu_rpm=number(b, 15000))


class Policy:
    def __init__(self, mode='smart'):
        self.mode = mode
        self.end = 0
        self.cool_since = None
        self.high = 0
        self.history = []
        self.idle_since = None
        self.holding = False

    def choose(self, mode, now):
        if mode == 'turbo':
            self.end = now + 300
        elif mode in ('auto', 'smart', 'adaptive'):
            self.__init__('smart' if mode == 'adaptive' else mode)
        else:
            raise ValueError('Unknown cooling mode')

    def rising(self, s, now):
        # Three real samples with a consistent upward trend. A single CPU
        # boost spike or a stale sample after sleep cannot count as a trend.
        if self.history and now - self.history[-1][0] < 2:
            return []
        self.history = (self.history + [(now, s)])[-3:]
        if len(self.history) < 3 or now - self.history[0][0] > 9:
            return []
        rising = []
        for k, limit in LIMITS.items():
            first, middle, last = (data.get(k) for _, data in self.history)
            if None in (first, middle, last) or not first < middle < last:
                continue
            if last >= limit - 5 and last - first >= 4 and (s.get(k + '_load') or 0) >= 55:
                rising.append(NAMES[k])
        return rising

    def decide(self, s, now):
        if now < self.end:
            return True, 'Timed Turbo'
        if self.mode == 'auto':
            return False, 'Firmware controls both fans'
        hot = [NAMES[k] for k, limit in LIMITS.items()
               if s.get(k) is not None and s[k] >= limit]
        busy = [NAMES[k] for k in LIMITS if (s.get(k + '_load') or 0) >= 90]
        self.high = self.high + 1 if busy else 0
        rising = self.rising(s, now)
        if hot or self.high >= 2 or rising or s.get('thermal_slowdown'):
            self.holding = True
            self.cool_since = None
            self.idle_since = None
            if s.get('thermal_slowdown'):
                return True, 'NVIDIA thermal limit'
            if hot:
                return True, ' + '.join(hot) + ' temperature'
            if self.high >= 2:
                return True, ' + '.join(busy) + ' load'
            return True, ' + '.join(rising) + ' warming quickly'
        if s.get('cpu') is None:
            self.holding = False
            self.cool_since = None
            return False, 'CPU sensor unavailable · firmware control'
        if self.holding:
            # Performance profiles sometimes settle a few degrees above the
            # normal release point. Allow a quieter handoff after a longer idle.
            idle = (s.get('cpu_load') is not None and
                    all((s.get(k + '_load') or 0) < 35 for k in LIMITS) and
                    all(s.get(k) is None or s[k] <= v - 3 for k, v in LIMITS.items()) and
                    (s.get('gpu_state') == 'asleep' or s.get('gpu_load') is not None))
            if not idle:
                self.idle_since = None
            elif self.idle_since is None:
                self.idle_since = now
            elif now - self.idle_since >= 90:
                self.holding = False
                return False, 'Low load for 90s'
            warm = any(s.get(k) is not None and s[k] > v - 7 for k, v in LIMITS.items())
            if warm or any((s.get(k + '_load') or 0) >= 75 for k in LIMITS):
                self.cool_since = None
                return True, 'Cooling down'
            if self.cool_since is None:
                self.cool_since = now
            if now - self.cool_since < 30:
                return True, f'Cooling down · {int(30 - (now - self.cool_since))}s'
            self.holding = False
        return False, 'Monitoring temperatures and load'


def light_packet(command):
    parts = command.split()
    if len(parts) != 9 or parts[0] != 'rgb' or not all(
            re.fullmatch('[a-fA-F0-9]{6}', v) for v in parts[5:]):
        raise ValueError('Expected rgb MODE SPEED BRIGHTNESS DIRECTION RRGGBB × 4')
    fields = [number(n, hi, lo) for n, (lo, hi) in zip(
        parts[1:5], ((0, 5), (1, 9), (0, 100), (1, 2)))]
    if None in fields:
        raise ValueError('Invalid effect, speed, brightness or direction')
    return bytes(fields).hex() + ''.join(parts[5:])


def write(path, line):
    with path.open('w', encoding='ascii') as f:
        f.write(line + '\n')


class Controller:
    def __init__(self):
        self.policy = Policy('auto' if read(STATE / 'mode') == 'auto' else 'smart')
        self.light = read(STATE / 'rgb')
        self.light_error = ''
        self.trip = ''
        self.started = None
        self.last = None
        self.data = {}
        self.sensors = Sensors()

    def restore_light(self):
        if self.light:
            try:
                write(WMI / 'lighting', light_packet(self.light))
                self.light_error = ''
            except (OSError, ValueError):
                self.light_error = 'Could not restore keyboard lighting'
                self.light = ''

    def command(self, line, now):
        if line.startswith('rgb '):
            packet = light_packet(line)
            write(WMI / 'lighting', packet)
            atomic(STATE / 'rgb', line)
            self.light = line
            self.light_error = ''
        else:
            if self.trip and line == 'turbo':
                self.policy.end = 0
                raise ValueError('Check both fans, then select Auto to reset')
            self.policy.choose(line, now)
            if line != 'turbo':
                atomic(STATE / 'mode', line)
            if line == 'auto':
                self.trip = ''
            self.control(now, fresh=False)
        self.publish(now)

    def control(self, now, fresh=True):
        if fresh:
            self.data = self.sensors.sample()
        boost, why = self.policy.decide(self.data, now)
        if self.started is not None and now - self.started >= 15 and fresh:
            if any(self.data.get(k) == 0 for k in ('cpu_rpm', 'gpu_rpm')):
                self.trip = 'Fan reads 0 RPM in Turbo. Stop heavy work and check airflow.'
                self.policy.end = 0
        if self.trip:
            boost, why = False, self.trip
        mode = 'turbo' if boost else 'auto'
        if boost or self.last != mode or read(WMI / 'cooling') == 'turbo':
            write(WMI / 'cooling', mode)
        if boost and self.started is None:
            self.started = now
        elif not boost:
            self.started = None
        self.last, self.reason = mode, why

    def publish(self, now):
        warning = ''
        if self.data.get('thermal_slowdown'):
            warning = 'NVIDIA is throttling due to heat. Ease the workload and check airflow.'
        elif self.started is not None and now - self.started >= 60 and (
                (self.data.get('cpu') or 0) >= 90 or (self.data.get('gpu') or 0) >= 85):
            warning = 'Still hot after a minute at maximum. Reduce load and check the vents.'
        data = dict(self.data, warning=warning, requested=self.last, reason=self.reason, mode=self.policy.mode,
                    remaining=max(0, int(self.policy.end - now)), lighting=self.light,
                    light_error=self.light_error, trip=self.trip, timestamp=now)
        atomic(RUN / 'status.json', json.dumps(data))

    def tick(self):
        now = clock()
        if hasattr(self, 'previous') and now - self.previous > 12:
            self.policy = Policy(self.policy.mode)
            self.started = None
            self.restore_light()
        self.previous = now
        self.control(now)
        self.publish(now)


def clock():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def allowed(client):
    _, uid, _ = struct.unpack('3i', client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid == 0:
        return True
    sd = ctypes.CDLL('libsystemd.so.0')
    return sd.sd_uid_is_on_seat(ctypes.c_uint(uid), 1, b'seat0') > 0


def process(listener, controller):
    client, _ = listener.accept()
    with client:
        client.settimeout(0.5)
        try:
            data = client.recv(129)
            if not allowed(client):
                raise ValueError('Only the active desktop user can control this laptop')
            if not 1 <= len(data) <= 128:
                raise ValueError('Invalid command size')
            line = data.decode('ascii')
            controller.command(line, clock())
            answer = 'OK'
        except (ValueError, OSError) as err:
            answer = f'Error: {err}'
        try:
            client.send(answer.encode())
        except OSError:
            pass


def stop(*_):
    raise SystemExit(0)


def daemon():
    reason = check()
    if reason or not (WMI / 'cooling').exists():
        raise SystemExit(reason or 'NitroChill driver unavailable')
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    ctl = Controller()
    endpoint = RUN / 'control'
    endpoint.unlink(missing_ok=True)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
            server.bind(str(endpoint))
            server.listen(4)
            endpoint.chmod(0o666)  # Each peer is authenticated using logind.
            ctl.restore_light()
            deadline = 0
            while True:
                if clock() >= deadline:
                    deadline = clock() + SAMPLE
                    ctl.tick()
                if select.select([server], [], [], max(0, deadline - clock()))[0]:
                    process(server, ctl)
    finally:
        write(WMI / 'cooling', 'auto')


def request(command):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
        client.settimeout(5)
        client.connect(str(RUN / 'control'))
        client.send(command.encode('ascii'))
        reply = client.recv(512).decode()
        if reply != 'OK':
            raise ValueError(reply or 'No response from service')


def status():
    try:
        state = json.loads(read(RUN / 'status.json'))
        if 0 <= clock() - state['timestamp'] < 12:
            return state
    except (ValueError, TypeError, KeyError):
        pass
    return {}


def main(args):
    if args == ['daemon']:
        daemon()
    elif args == ['check']:
        reason = check()
        print(reason or 'Acer Nitro AN515-45 · gaming WMI detected')
        print('Driver:', 'ready' if (WMI / 'cooling').exists() else 'unavailable')
        print('Service:', 'online' if status() else 'offline')
        return int(bool(reason))
    elif args == ['status']:
        state = status()
        if not state:
            print('Service offline. Read-only sensor snapshot:')
            sensors = Sensors()
            time.sleep(0.5)
            state = sensors.sample()
        print(json.dumps(state, indent=2))
    elif args in (['auto'], ['smart'], ['adaptive'], ['turbo']) or args[:1] == ['rgb']:
        try:
            request(' '.join(args))
            print('OK')
        except (OSError, ValueError) as err:
            raise SystemExit(str(err))
    else:
        print('nitrochill [check | status | auto | smart | turbo | rgb MODE SPEED BRIGHTNESS DIR HEX1 HEX2 HEX3 HEX4]')
        return int(args != ['--help'])


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
