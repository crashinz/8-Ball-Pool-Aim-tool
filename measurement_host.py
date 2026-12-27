"""Local-only Chrome native messaging host for exact shot validation.

Accepts measurements, never commands, paths, executable code or game writes.
No sockets, network requests, shell calls or arbitrary filesystem access.
"""
import json
import math
import os
from pathlib import Path
import struct
import sys
import time
import uuid
from lucky_measurements import valid as lucky_valid

BUILD = '4.4.3_8602f'
LIMIT = 96 * 1024
MOTION_LIMIT = 600


def finite(value, bound):
    return type(value) in (int, float) and math.isfinite(value) and abs(value) <= bound


def vector(value, count, bound):
    return isinstance(value, list) and len(value) == count and all(finite(v, bound) for v in value)


def balls_valid(balls):
    if not isinstance(balls, list) or len(balls) != 16:
        return False
    addresses = set()
    for index, ball in enumerate(balls):
        if not isinstance(ball, dict) or ball.get('index') != index:
            return False
        address = ball.get('address')
        if type(address) is not int or not 0 < address < 2**32 or address in addresses:
            return False
        addresses.add(address)
        if (not finite(ball.get('radius'), 10) or abs(ball['radius'] - 3.800475) > 1e-9 or
                ball.get('type') not in (0, 1, 2, 3, 4, 8) or
                type(ball.get('state')) is not int or not 0 <= ball['state'] <= 16 or
                not vector(ball.get('position'), 2, 1024) or
                not vector(ball.get('velocity'), 2, 2000)):
            return False
        if 'angular' in ball and not vector(ball['angular'], 3, 2000):
            return False
    return balls[0]['type'] == 0


def controls_valid(value):
    return value is None or (isinstance(value, dict) and
        finite(value.get('power'), 100) and value['power'] >= 0 and
        finite(value.get('angle'), 100) and vector(value.get('spin'), 2, 1.000001) and
        math.hypot(*value['spin']) <= 1.000001 and
        type(value.get('phase')) is int and 0 <= value['phase'] <= 16 and
        type(value.get('visible')) is int and value['visible'] in (0, 1) and
        finite(value.get('maxStrength'), 1100) and value['maxStrength'] >= 100 and
        finite(value.get('maxSpin'), 2) and value['maxSpin'] >= .1)


def validate(message):
    if not isinstance(message, dict) or message.get('schema') != 1 or message.get('build') != BUILD:
        raise ValueError('Unsupported measurement protocol or game build')
    try:
        if str(uuid.UUID(message['session'])) != message['session']:
            raise ValueError()
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError('Invalid session') from None
    kind = message.get('kind')
    if kind not in ('hello', 'launch', 'snapshot', 'stop', 'lucky'):
        raise ValueError('Unsupported measurement message')
    if kind == 'lucky' and (not lucky_valid(message.get('measurement')) or
            not finite(message.get('sampledAt'),1e11) or message['sampledAt']<=0):
        raise ValueError('Invalid Lucky Shot measurement')
    if kind == 'snapshot' and not balls_valid(message.get('balls')):
        raise ValueError('Invalid ball snapshot')
    if kind == 'snapshot' and not controls_valid(message.get('controls')):
        raise ValueError('Invalid live controls')
    if kind=='snapshot' and message.get('sceneStatus','unknown') not in ('unknown','running','exited'):
        raise ValueError('Invalid scene status')
    if kind=='snapshot' and ('controlStatus' in message and message['controlStatus'] not in
            ('waiting-for-controls','waiting-for-spin-control','invalid-controls','visible-control',
             'ambiguous-visible-controls','no-visible-control')):
        raise ValueError('Invalid control status')
    if kind == 'snapshot' and 'sampledAt' in message and (not finite(message['sampledAt'], 1e11) or message['sampledAt'] <= 0):
        raise ValueError('Invalid snapshot capture time')
    if kind == 'launch':
        launch = message.get('launch')
        if (not isinstance(launch, dict) or not balls_valid(launch.get('balls')) or
                type(launch.get('engine')) is not int or not 0 < launch['engine'] < 2**32 or
                not finite(launch.get('force'), 1100) or launch['force'] < 0 or
                not finite(launch.get('angle'), 100) or not vector(launch.get('scaledSpin'), 2, 2) or
                not vector(launch.get('position'), 2, 1024) or
                not finite(launch.get('radius'), 10) or abs(launch['radius'] - 3.800475) > 1e-9 or
                launch['position'] != launch['balls'][0]['position']):
            raise ValueError('Invalid launch measurement')
    return message


def atomic_json(path, value):
    data = json.dumps(value, separators=(',', ':'), allow_nan=False)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(data + '\n', encoding='utf-8')
    # On Windows, an overlay/diagnostic reader can briefly hold current.json
    # without delete sharing. Retry the atomic rename, never expose half JSON
    # or terminate all recording because of that brief read lock.
    for attempt in range(10):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 9:raise
            time.sleep(.01)


class Recorder:
    def __init__(self, directory, clock=time.time):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.session = None
        self.pending = None
        self.moved = False
        self.stable_at = None
        self.last_write = 0.
        self.last_warning = None
        self.live_before_launch = None

    def current(self, value):
        # Live snapshots are replaceable; exact launch/settled records are not.
        # A scanner or reader can hold a Windows file beyond the short retry
        # budget. Drop only this live publication, keep consuming measurements,
        # and try the newest state on the next snapshot. Never refresh the old
        # file's timestamp or suppress failures saving a completed shot.
        try:
            atomic_json(self.directory / 'current.json', value)
            return True
        except PermissionError as error:
            now = self.clock()
            if self.last_warning is None or now-self.last_warning >= 10:
                self.last_warning = now
                try:
                    atomic_json(self.directory / 'last-warning.json', dict(at=now,
                        warning='Live snapshot busy; recording continues and the next frame retries',
                        error=str(error)))
                except OSError:
                    pass
            return False

    def accept(self, raw):
        message = validate(raw)
        session, kind, now = message['session'], message['kind'], self.clock()
        if session != self.session:
            if kind != 'hello':
                raise ValueError('A new measurement session requires hello')
            self.session, self.pending = session, None
        if kind == 'hello':
            self.live_before_launch=None
            atomic_json(self.directory / 'lucky.json', dict(schema=1,build=BUILD,session=session,at=now,status='waiting'))
            self.current(dict(schema=1, build=BUILD, session=session, at=now, status='waiting-for-shot'))
            return dict(kind='ready')
        if kind == 'stop':
            self.live_before_launch=None
            atomic_json(self.directory / 'lucky.json', dict(schema=1,build=BUILD,session=session,at=now,status='stopped'))
            self.current(dict(schema=1, build=BUILD, session=session, at=now, status='stopped'))
            self.pending = None
        elif kind == 'lucky':
            # Never insert gold/obstacle balls into the ordinary numbered map,
            # create a launch, or imply that the stopping prediction is verified.
            atomic_json(self.directory / 'lucky.json', dict(schema=1,build=BUILD,session=session,
                at=min(now,message['sampledAt']),status='diagnostic' if message['measurement'] else 'unavailable',
                measurement=message['measurement']))
        elif kind == 'launch':
            self.pending = dict(schema=1, build=BUILD, session=session, started=now, launch=message['launch'],
                                motionSamples=[], motionSampleLimitReached=False)
            previous=self.live_before_launch
            if previous and 0<=now-previous['at']<=.6:
                self.pending['liveBeforeLaunch']=previous
            self.live_before_launch=None
            self.moved, self.stable_at = False, None
        elif kind == 'snapshot':
            balls = message['balls']
            sampled = min(now, message.get('sampledAt', now))
            self.live_before_launch=dict(at=sampled,controls=message.get('controls'),
                controlStatus=message.get('controlStatus','unknown'))
            moving = any(b['state'] == 1 and any(v != 0 for v in b['velocity']) for b in balls)
            transitioning = any(b['state'] not in (1,4) or
                (b['state']==1 and any(v!=0 for v in b['angular'])) for b in balls)
            if now - self.last_write >= .09:
                if self.current(dict(schema=1, build=BUILD, session=session,
                    at=sampled, status='moving' if moving or transitioning else 'stationary', balls=balls, controls=message.get('controls'),controlStatus=message.get('controlStatus','unknown'),sceneStatus=message.get('sceneStatus','unknown'))):
                    self.last_write = now
            if self.pending is not None:
                expected = [b['address'] for b in self.pending['launch']['balls']]
                if expected != [b['address'] for b in balls]:
                    self.pending = None
                    return dict(kind='discarded', reason='table-replaced')
                self.moved |= moving
                # Keep the already-read travel evidence, not just its endpoint.
                # Bound both memory and disk size; never interpolate missed
                # frames or refresh a delayed sample's source timestamp.
                samples = self.pending['motionSamples']
                if (self.moved and sampled >= self.pending['started'] and
                        (not samples or sampled-samples[-1]['at'] >= .075)):
                    if len(samples) < MOTION_LIMIT:
                        samples.append(dict(at=sampled, balls=[dict(
                            index=b['index'], address=b['address'], state=b['state'],
                            position=list(b['position']), velocity=list(b['velocity'])) for b in balls]))
                    else:
                        self.pending['motionSampleLimitReached'] = True
                # Falling/rattling pocket states and residual on-table spin
                # are not a settled shot. Tray motion (state 4) is irrelevant.
                if moving or transitioning:
                    self.stable_at = None
                elif self.moved:
                    if self.stable_at is None:
                        self.stable_at = sampled
                    elif sampled - self.stable_at >= .5:
                        record = dict(self.pending, finished=now, settled=balls,
                            method='Read-only Chrome native measurements; exact launch, bounded moving samples and sampled settled states.',
                            note='A reset or respotted cue requires review; a saved observation is not an accuracy pass.')
                        name = 'shot-' + str(time.time_ns()) + '.json'
                        atomic_json(self.directory / name, record)
                        self.pending = None
                        return dict(kind='saved', name=name)
        return dict(kind='accepted')


def read_message(stream):
    header = stream.read(4)
    if not header:
        return None
    if len(header) != 4:
        raise ValueError('Truncated message header')
    size = struct.unpack('<I', header)[0]
    if not 0 < size <= LIMIT:
        raise ValueError('Message exceeds measurement size limit')
    data = stream.read(size)
    if len(data) != size:
        raise ValueError('Truncated message body')
    return json.loads(data.decode('utf-8'))


def write_message(stream, message):
    data = json.dumps(message, allow_nan=False).encode('utf-8')
    stream.write(struct.pack('<I', len(data)) + data)
    stream.flush()


def main():
    if '--register' in sys.argv:
        return register()
    directory = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / '8 Ball Pool Aim' / 'Engine Measurements'
    recorder = Recorder(directory)
    source, destination = sys.stdin.buffer, sys.stdout.buffer
    try:
        while (message := read_message(source)) is not None:
            write_message(destination, recorder.accept(message))
    except (ValueError, OSError, TypeError, KeyError) as error:
        try:atomic_json(directory / 'last-error.json', dict(at=time.time(),error=str(error)))
        except OSError:pass
        write_message(destination, dict(kind='error', error=str(error)))
        return 1
    return 0


def register():
    """Explicit setup action only; never called by ordinary app startup."""
    import base64
    import hashlib
    import winreg
    if not getattr(sys, 'frozen', False):
        raise ValueError('Use the packaged measurement host to register')
    executable = Path(sys.executable).resolve()
    extension = executable.parent / 'extension'
    manifest = json.loads((extension / 'manifest.json').read_text(encoding='utf-8'))
    digest = hashlib.sha256(base64.b64decode(manifest['key'], validate=True)).hexdigest()[:32]
    extension_id = ''.join(chr(ord('a') + int(n, 16)) for n in digest)
    folder = Path(os.environ['LOCALAPPDATA']) / '8 Ball Pool Aim' / 'Companion'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'com.poolaim.measurements.json'
    host = dict(name='com.poolaim.measurements', description='Local exact pool-shot measurements',
                path=str(executable), type='stdio', allowed_origins=[f'chrome-extension://{extension_id}/'])
    key_name = r'Software\Google\Chrome\NativeMessagingHosts\com.poolaim.measurements'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_name) as key:
            existing, _ = winreg.QueryValueEx(key, None)
            if Path(existing).resolve() != path.resolve():
                raise ValueError('An unrelated native host already uses this name')
    except FileNotFoundError:
        pass
    atomic_json(path, host)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_name) as key:
        winreg.SetValueEx(key, None, 0, winreg.REG_SZ, str(path))
    print('Local host registered for extension ' + extension_id)
    print('Load this unpacked extension in Chrome: ' + str(extension))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
