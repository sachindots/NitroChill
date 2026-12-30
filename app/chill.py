# SPDX-License-Identifier: GPL-2.0-only
"""NitroChill sensor reader, control policy, local service and CLI."""
from collections import deque
import csv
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
VERSION = '0.3.0'
NATIVE_MODELS = {'Nitro AN515-58', 'Predator PH16-72', 'Predator PHN16-72', 'Predator PT14-51'}
DMI = Path('/sys/class/dmi/id')
ACER_HWMON = Path('/sys/devices/platform/acer-wmi/hwmon')
STEPS = '70 75 80 85 90 95'
HISTORY_KEYS = ('timestamp', 'cpu', 'gpu', 'igpu', 'cpu_rpm', 'gpu_rpm',
                'cpu_load', 'gpu_load', 'igpu_load', 'thermal_slowdown', 'requested')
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


def native_device():
    if read(DMI / 'sys_vendor') != 'Acer' or read(DMI / 'product_name') not in NATIVE_MODELS:
        return None
    for d in ACER_HWMON.glob('hwmon*'):
        if read(d / 'name') == 'acer' and all((d / a).exists() for a in (
                'fan1_input', 'fan2_input', 'pwm1_enable', 'pwm2_enable')):
            return d
    return None


def conflicts(native=False):
    modules = ('acer_fan_ctl', 'acer_kbd_rgb', 'linuwu_sense', 'facer',
               'acer_nitro_ec', 'acer_rgb', 'acer_wmi_gaming')
    for mod in modules:
        if Path('/sys/module', mod).exists():
            return f'Competing driver loaded: {mod}'
    if native:
        return ''
    for d in Path('/sys/class/hwmon').glob('hwmon*'):
        if read(d / 'name').startswith('acer') and (d / 'pwm1_enable').exists():
            return 'Native Acer PWM is already available'
    return ''


def check():
    if read(DMI / 'product_name') in NATIVE_MODELS:
        if not native_device():
            return 'Required native Acer dual-fan hwmon controls missing'
        return conflicts(native=True)
    for key, required in (('sys_vendor', 'Acer'), ('product_name', 'Nitro AN515-45'),
                          ('board_name', 'Scala_CAS')):
        if read(DMI / key) != required:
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
    def __init__(self, native=None):
        self.native = native
        self.before = cpu_ticks()
        self.nv = next((d for d in Path('/sys/bus/pci/devices').glob('*')
                        if read(d / 'vendor') == '0x10de'
                        and read(d / 'class').startswith('0x03')), None)

    def sample(self):
        hw = {read(d / 'name'): d for d in Path('/sys/class/hwmon').glob('hwmon*')}
        cpu = temp(hw['k10temp'] / 'temp1_input') if 'k10temp' in hw else None
        if cpu is None and 'coretemp' in hw:
            cpu = temp(hw['coretemp'] / 'temp1_input')
        integrated = busy = None
        if 'amdgpu' in hw:
            integrated = temp(hw['amdgpu'] / 'temp1_input')
            busy = number(read(hw['amdgpu'] / 'device/gpu_busy_percent'))
        gpu, gpu_load, state, slowdown = nvidia(self.nv)
        if self.native:
            a, b = (read(self.native / f'fan{i}_input') for i in (1, 2))
            cpu = cpu or temp(self.native / 'temp1_input')
            fallback = int(temp(self.native / 'temp2_input') or 0)
        else:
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


class Curve:
    """Only moderates non-emergency Smart Fan decisions."""
    def __init__(self):
        self.level = 0
        self.warm_samples = 0
        self.last_change = None
        self.idle_at = None

    @staticmethod
    def target(margin):
        # Relative to the closest limit. 18° below it starts at 70%.
        if margin <= 0:
            return 100
        if margin > 18:
            return 0
        return min(95, 70 + 5 * int((18 - margin) // 3))

    def step(self, s, now, boost):
        if boost:
            self.level = 100
            self.last_change = now
            self.warm_samples = 0
            self.idle_at = None
            return 100
        if (s.get('cpu') is None or s.get('igpu') is None or
                (s.get('gpu_state') != 'asleep' and s.get('gpu') is None) or
                not all(s.get(k) for k in ('cpu_rpm', 'gpu_rpm'))):
            self.__init__()
            return 0
        margin = min(v - s[k] for k, v in LIMITS.items() if s.get(k) is not None)
        target = self.target(margin)
        if target == 100 or s.get('thermal_slowdown'):
            return self.step(s, now, True)
        idle = (margin >= 10 and s.get('cpu_load') is not None and
                (s.get('gpu_load') is not None or s.get('gpu_state') == 'asleep') and
                all((s.get(k + '_load') or 0) < 35 for k in LIMITS))
        if not idle:
            self.idle_at = None
        elif self.idle_at is None:
            self.idle_at = now
        elif now - self.idle_at >= 90:
            target = 0
        if not self.level:
            self.warm_samples = self.warm_samples + 1 if target else 0
            # Avoid taking over from fans already spinning quickly under Auto.
            if (self.warm_samples < 2 or max(s['cpu_rpm'], s['gpu_rpm']) >= 3900):
                return 0
            self.level = target
            self.last_change = now
        elif target > self.level:
            self.level = target
            self.last_change = now
        elif target < self.level and now - self.last_change >= 6:
            # A one-degree deadband prevents hunting on bucket boundaries.
            if self.level == 100 or not target or self.target(margin - 1) < self.level:
                self.level = self.level - 5 if self.level > 70 else 0
                self.last_change = now
        return self.level


class History:
    def __init__(self):
        self.records = deque(maxlen=3600 // SAMPLE + 1)

    def add(self, state):
        now = state['timestamp']
        if self.records and now <= self.records[-1][0]:
            return
        while self.records and now - self.records[0][0] > 3600:
            self.records.popleft()
        self.records.append([state.get(k) for k in HISTORY_KEYS])

    def save(self):
        atomic(RUN / 'history.json', json.dumps(list(self.records), separators=(',', ':')))


def history():
    try:
        rows = json.loads(read(RUN / 'history.json'))
        return [dict(zip(HISTORY_KEYS, row, strict=True)) for row in rows]
    except (ValueError, TypeError):
        return []


class Fans:
    """Only the model-gated module accepts intermediate requests.
    Native acer-wmi supports Auto (2) and Turbo (0) here, never manual PWM.
    """
    def __init__(self, native):
        self.native = native
        self.supports_steps = not native and read(WMI / 'steps') == STEPS
        self.last_native = None

    def apply(self, mode):
        if not self.native:
            if mode.isdigit() and (not self.supports_steps or mode not in STEPS.split()):
                raise ValueError('Unavailable duty step')
            if mode != 'auto' or read(WMI / 'cooling') != 'auto':
                write(WMI / 'cooling', mode)
            return
        if mode not in ('auto', 'turbo'):
            raise ValueError('Native Acer fans accept Auto and Turbo only')
        value = '0' if mode == 'turbo' else '2'
        nodes = [self.native / f'pwm{i}_enable' for i in (1, 2)]
        if mode == self.last_native and all(read(p) == value for p in nodes):
            return
        try:
            for node in nodes:
                write(node, value)
        except OSError:
            for node in nodes:
                try:
                    write(node, '2')
                except OSError:
                    pass
            raise
        self.last_native = mode


class Controller:
    def __init__(self):
        self.native = native_device()
        self.fans = Fans(self.native)
        self.policy = Policy('auto' if read(STATE / 'mode') == 'auto' else 'smart')
        self.light = '' if self.native else read(STATE / 'rgb')
        self.curve = Curve()
        self.smooth = self.fans.supports_steps and read(STATE / 'curve') == 'on'
        self.records = History()
        self.light_error = ''
        self.trip = ''
        self.fault = ''
        self.started = self.maximum = self.last = None
        self.data = {}
        self.sensors = Sensors(self.native)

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
            if self.native:
                raise ValueError('No keyboard writes on native hwmon models')
            packet = light_packet(line)
            write(WMI / 'lighting', packet)
            atomic(STATE / 'rgb', line)
            self.light = line
            self.light_error = ''
        elif line in ('curve on', 'curve off'):
            if not self.fans.supports_steps:
                raise ValueError('The stepped fan driver is unavailable')
            self.smooth = line == 'curve on'
            self.fault = ''
            self.curve = Curve()
            atomic(STATE / 'curve', line.split()[1])
            self.control(now)
        else:
            if self.trip and line == 'turbo':
                raise ValueError('Check both fans, then select Auto to reset')
            self.policy.choose(line, now)
            if line != 'turbo':
                atomic(STATE / 'mode', line)
            if line == 'auto':
                self.trip = ''
                self.curve = Curve()
            self.control(now, fresh=False)
        self.publish(now)

    def control(self, now, fresh=True):
        if fresh:
            self.data = self.sensors.sample()
        boost, why = self.policy.decide(self.data, now)
        if self.started is not None and now - self.started >= 15 and fresh:
            if any(self.data.get(k) == 0 for k in ('cpu_rpm', 'gpu_rpm')):
                self.trip = 'Fan reads 0 RPM. Stop heavy work and check airflow.'
                self.policy.end = 0
        duty = 100 if boost else 0
        if self.trip:
            duty, why = 0, self.trip
        elif self.smooth and self.policy.mode == 'smart':
            duty = self.curve.step(self.data, now, boost)
            if 0 < duty < 100:
                why = 'Smooth curve'
        mode = 'turbo' if duty == 100 else str(duty) if duty else 'auto'
        try:
            self.fans.apply(mode)
        except OSError:
            if mode in ('auto', 'turbo'):
                raise
            self.fans.apply('auto')
            mode, why = 'auto', 'Curve command failed'
            self.smooth = False
            self.fault = 'Curve disabled after a firmware error. Check the fans.'
            atomic(STATE / 'curve', 'off')
        if mode == 'auto':
            self.started = None
        elif self.started is None:
            self.started = now
        if mode != 'turbo':
            self.maximum = None
        elif self.maximum is None:
            self.maximum = now
        self.last, self.reason = mode, why

    def publish(self, now, record=False):
        warning = self.fault
        if self.data.get('thermal_slowdown'):
            warning = 'NVIDIA is throttling due to heat. Ease the workload and check airflow.'
        elif self.maximum is not None and now - self.maximum >= 60 and (
                (self.data.get('cpu') or 0) >= 90 or (self.data.get('gpu') or 0) >= 85):
            warning = 'Still hot after a minute at maximum. Reduce load and check the vents.'
        data = dict(self.data, warning=warning, requested=self.last, reason=self.reason, mode=self.policy.mode,
                    remaining=max(0, int(self.policy.end - now)), lighting=self.light,
                    light_error=self.light_error, trip=self.trip, timestamp=now, version=VERSION,
                    curve_supported=self.fans.supports_steps, smooth=self.smooth, native=bool(self.native))
        atomic(RUN / 'status.json', json.dumps(data))
        if record:
            self.records.add(data)
            try:
                self.records.save()
            except OSError:
                pass  # Monitoring I/O must not stop the control loop.

    def tick(self):
        now = clock()
        if hasattr(self, 'previous') and now - self.previous > 12:
            self.policy = Policy(self.policy.mode)
            self.curve = Curve()
            self.started = self.maximum = None
            self.restore_light()
        self.previous = now
        self.control(now)
        self.publish(now, record=True)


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
    if reason or not (native_device() or (WMI / 'cooling').exists()):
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
        ctl.fans.apply('auto')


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
    elif args == ['history']:
        writer = csv.DictWriter(sys.stdout, fieldnames=HISTORY_KEYS)
        writer.writeheader()
        writer.writerows(history())
    elif args == ['release-native']:
        # systemd also runs this after an unexpected exit (including SIGKILL).
        native = native_device()
        if native and (RUN / 'control').exists():
            Fans(native).apply('auto')
    elif args == ['driver']:
        reason = check()
        if reason:
            raise SystemExit(reason)
        if not native_device():
            subprocess.run(['/usr/sbin/modprobe', 'nitrochill'], check=True)
    elif args == ['check']:
        reason = check()
        print(reason or read(DMI / 'product_name') + (' · Acer hwmon' if native_device() else ' · gaming WMI'))
        print('Driver:', 'ready' if native_device() or (WMI / 'cooling').exists() else 'unavailable')
        print('Service:', 'online' if status() else 'offline')
        return int(bool(reason))
    elif args == ['status']:
        state = status()
        if not state:
            print('Service offline. Read-only sensor snapshot:')
            sensors = Sensors(native_device())
            time.sleep(0.5)
            state = sensors.sample()
        print(json.dumps(state, indent=2))
    elif args in (['auto'], ['smart'], ['adaptive'], ['turbo'], ['curve','on'], ['curve','off']) or args[:1] == ['rgb']:
        try:
            request(' '.join(args))
            print('OK')
        except (OSError, ValueError) as err:
            raise SystemExit(str(err))
    else:
        print('nitrochill [check | status | history | auto | smart | turbo | curve on/off | rgb MODE SPEED BRIGHTNESS DIR HEX1 HEX2 HEX3 HEX4]')
        return int(args != ['--help'])


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
