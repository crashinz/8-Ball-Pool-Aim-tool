"""Measurement host plus fixed local input checks and a requested practice break."""
import os
from pathlib import Path
import sys
import time
from measurement_host import Recorder,read_message,write_message,atomic_json,register
from tab_probe_bridge import ProbeRelay


def main():
    if '--register' in sys.argv:return register()
    directory=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'8 Ball Pool Aim/Engine Measurements'
    recorder=Recorder(directory);relay=ProbeRelay(directory)
    source,destination=sys.stdin.buffer,sys.stdout.buffer
    session=None
    try:
        while (message:=read_message(source)) is not None:
            if message.get('kind')=='tab-heartbeat':
                from tab_menu_bridge import heartbeat
                try:state=heartbeat(message,session,time.time())
                except ValueError:
                    # A delayed replaceable heartbeat must not disconnect shot
                    # recording. It supplies no geometry and relays no input.
                    write_message(destination,dict(kind='accepted',heartbeatRejected=True))
                    continue
                try:atomic_json(directory/'tab.json',state)
                except PermissionError:pass  # The next heartbeat retries; never refresh stale geometry.
                response=dict(kind='accepted')
            else:
                response=recorder.accept(message)
                if message.get('kind')=='hello':session=message['session']
            try:request=relay.accept(message)
            except (OSError,ValueError,TypeError,KeyError):request=None
            if request:response=dict(response,probeRequest=request)
            cancel=relay.take_cancel()
            if cancel:response=dict(response,cancelProbe=cancel)
            release=relay.take_release()
            if release:response=dict(response,releaseShot=release)
            write_message(destination,response)
    except (ValueError,OSError,TypeError,KeyError) as error:
        try:atomic_json(directory/'last-error.json',dict(at=time.time(),error=str(error)))
        except OSError:pass
        write_message(destination,dict(kind='error',error=str(error)));return 1
    finally:
        try:relay.close()
        except OSError:pass
    return 0


if __name__=='__main__':raise SystemExit(main())
