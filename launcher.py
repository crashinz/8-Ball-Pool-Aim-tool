"""Windowed entry point with per-user settings and visible startup errors."""
import ctypes
import os
from pathlib import Path
import sys
import traceback


def data_directory():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "8 Ball Pool Aim"


def command_error(details, arguments):
    """Noninteractive command failures must not steal focus from a live shot."""
    flags={'--diagnostics','--record-shot','--stop-recording','--practice-step',
           '--practice-batch','--stop-practice','--current-match','--next-match','--city-session','--background-practice','--lucky-check-only','--play-lucky-shot','--align-scan','--background-city-checks','--shot-lab-checks','--lucky-runtime-checks','--lucky-vision-checks','--timer-runtime-checks'}
    if not flags.intersection(arguments):return False
    folder=data_directory();folder.mkdir(parents=True,exist_ok=True)
    path=folder/'last-command-error.txt';path.write_text(details,encoding='utf-8')
    if sys.stderr:sys.stderr.write(f'Pool app command failed; details: {path}\n')
    return True


def practice_command(arguments):
    """Explicit local automation entry point; never inferred from startup."""
    from practice_spin import FAMILIES
    if '--practice-batch' not in arguments:return None
    if '--practice-table' not in arguments:
        raise ValueError('--practice-batch requires --practice-table for the current practice game')
    count=int(arguments[arguments.index('--practice-batch')+1])
    family=arguments[arguments.index('--practice-family')+1] if '--practice-family' in arguments else 'pots'
    if not 1<=count<=30 or family not in FAMILIES:
        raise ValueError('Practice batch requires 1–30 shots and pots, banks, collisions, spin, side or mixed')
    suffix=':open' if '--practice-open-table' in arguments else ''
    if '--practice-player-one' in arguments:
        group=arguments[arguments.index('--practice-player-one')+1]
        if group not in ('solids','stripes') or suffix:raise ValueError('Confirm Player 1 solids or stripes, or an open table, not both')
        suffix=':p1-'+group
    return f'practice-batch:{count}:{family}'+suffix


def match_command(arguments):
    modes=[m for m in ('--current-match','--next-match') if m in arguments]
    if not modes:return None
    if len(modes)!=1 or '--player-one-only' not in arguments or '--practice-batch' in arguments:
        raise ValueError('Choose one match mode with --player-one-only, without a practice batch')
    return modes[0][2:]+(':called-eight' if '--call-eight-pocket' in arguments else ':ordinary')


def background_command(arguments):
    if '--background-practice' not in arguments:return None
    if '--practice-table' not in arguments or any(v in arguments for v in ('--practice-batch','--current-match','--next-match','--city-session')):
        raise ValueError('Background practice requires --practice-table and no other automatic mode')
    count=int(arguments[arguments.index('--background-practice')+1])
    family=arguments[arguments.index('--practice-family')+1] if '--practice-family' in arguments else 'pots'
    if not 0<=count<=30 or family not in ('pots','mixed','strategy'):raise ValueError('Choose 0 for the current game or 1-30 background shots and pots, mixed or strategy')
    return f'background-practice:{count}:{family}'


def city_command(arguments):
    if '--city-session' not in arguments:return None
    from city_vision import CITIES
    if '--loss-limit' not in arguments or any(v in arguments for v in ('--current-match','--next-match','--practice-batch')):
        raise ValueError('City session requires an explicit loss limit and no other automatic mode')
    city=arguments[arguments.index('--city-session')+1]
    limit=int(arguments[arguments.index('--loss-limit')+1])
    if city not in CITIES or not CITIES[city]<=limit<=1000000:raise ValueError('Invalid city or loss limit')
    return f'city-session:{city}:{limit}'+(':background' if '--background-city' in arguments else '')


def main():
    log_path = None
    try:
        if any(arg.endswith(('-checks','-test')) for arg in sys.argv[1:]):
            raise SystemExit('Private regression fixtures are not included in the public source.')
        folder = data_directory()
        from PyQt5 import QtWidgets
        from window_controls import SingleInstance
        app = QtWidgets.QApplication(sys.argv)
        app.setApplicationName("8 Ball Pool Aim")
        instance = SingleInstance(folder, app)
        command='record-shot' if '--record-shot' in sys.argv else 'show'
        if '--diagnostics' in sys.argv:command='diagnostics'
        if '--lucky-check-only' in sys.argv:command='lucky-check-only'
        if '--play-lucky-shot' in sys.argv:command='play-lucky-shot'
        if '--align-scan' in sys.argv:command='align-scan'
        if '--stop-recording' in sys.argv:command='stop-recording'
        if '--practice-step' in sys.argv:
            command='practice:'+sys.argv[sys.argv.index('--practice-step')+1]
        command=practice_command(sys.argv) or command
        command=match_command(sys.argv) or command
        command=city_command(sys.argv) or command
        command=background_command(sys.argv) or command
        if '--stop-practice' in sys.argv:command='stop-practice'
        if not instance.acquire(command):
            return 0
        folder.mkdir(parents=True, exist_ok=True)
        log_path = folder / "app.log"
        if log_path.exists() and log_path.stat().st_size > 1_000_000:
            log_path.replace(folder / "app.previous.log")
        log = log_path.open("a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log

        def report_error(kind, value, tb):
            traceback.print_exception(kind, value, tb, file=log)
            ctypes.windll.user32.MessageBoxW(
                None, f"The aim tool encountered a problem.\n\nDetails: {log_path}",
                "8 Ball Pool Aim", 0x10)

        sys.excepthook = report_error
        import aim
        aim.CONFIG_FILE = str(folder / "pf_config.json")
        window = aim.Overlay()
        instance.reopen.connect(window.restore_app)
        def requested(action):
            recorder=window.planner.recorder
            if action=='align-scan':
                runner=window.planner.practice_runner
                if not (runner.running or runner.background.active or runner.city_session.active or window.planner.lucky_guidance.auto.active):
                    window.scanner.begin()
                return
            if action=='play-lucky-shot':
                window.planner.lucky_guidance.auto.start()
                return
            if action=='lucky-check-only':
                window.planner.lucky_guidance.auto.start(dry=True)
                return
            if action.startswith('background-practice:'):
                try:
                    _,count,family=action.split(':');window.planner.practice_runner.background.start(int(count),family)
                except ValueError:pass
                return
            if action.startswith('city-session:'):
                parts=action.split(':')
                if len(parts) not in (3,4) or (len(parts)==4 and parts[3]!='background'):return
                _,city,limit=parts[:3]
                window.planner.practice_runner.city_session.start(city,int(limit),background=len(parts)==4)
                return
            if action in ('current-match:ordinary','current-match:called-eight'):
                window.planner.practice_runner.arm_match(action.endswith(':called-eight'))
                return
            if action in ('next-match:ordinary','next-match:called-eight'):
                window.planner.practice_runner.arm_next_match(action.endswith(':called-eight'))
                return
            if action=='stop-practice':
                window.planner.practice_runner.city_session.stop('Stopped by explicit local command')
                window.planner.practice_runner.stop('Stopped by explicit local command')
                return
            if action.startswith('practice-batch:'):
                try:
                    parts=action.split(':')
                    if len(parts) not in (3,4) or (len(parts)==4 and parts[3] not in ('open','p1-solids','p1-stripes')):return
                    option=parts[3] if len(parts)==4 else ''
                    window.planner.practice_runner.arm_batch(int(parts[1]),parts[2],option=='open',option[3:] if option.startswith('p1-') else None)
                except ValueError:pass
                return
            if action=='diagnostics':
                import json,time
                p=window.planner;game=window.game_window
                displayed=p.physics.display_preview()
                snapshot=p.physics.snapshot()
                report=dict(version=VERSION,at=time.time(),vision=game.layout.health(),lucky=p.lucky,
                    lucky_advice=dict(message=p.lucky_guidance.message,ready=bool(p.lucky_guidance.plan),
                        plan=p.lucky_guidance.plan,auto_active=p.lucky_guidance.auto.active,
                        auto_phase=p.lucky_guidance.auto.phase,auto_message=p.lucky_guidance.auto.message,
                        held=p.lucky_guidance.auto.held,used=p.lucky_guidance.auto.used),
                    city_session=p.practice_runner.city_session.snapshot(),
                    practice=dict(running=p.practice_runner.running,phase=p.practice_runner.phase,
                        background=p.practice_runner.background.snapshot(),
                        mode='single-match-player-one' if p.practice_runner.match_mode else 'practice',
                        completed=p.practice_runner.completed,status=p.practice_runner.status.text(),
                        next_match_queued=p.practice_runner.pending_next_match is not None,
                        current_match_queued=p.practice_runner.pending_match is not None,
                        turn_player=p.practice_runner.turn.player,active_player=p.practice_runner.turn.active_player,
                        turn_readable=p.practice_runner.turn.readable),
                    visible=window.isVisible(),minimized=window.isMinimized(),locked=window.locked,
                    editing=window.edit_mode,scanner_busy=window.scanner.busy,alignment_busy=window.alignment.busy,
                    auto_scan=p.auto_scan.isChecked(),scan_scope=p.scan_scope.currentIndex(),stale=p.stale,
                    cue=p.cue,aim=p.live_aim,aim_status=p.aim_status.text(),
                    map_status=p.info.text(),map_revision=p.revision,
                    target=p.target,group=p.auto_target.group_name(),target_status=p.auto_target.status.text(),
                    strategy=getattr(p.auto_target,'last_strategy_advice',None),
                    placement=getattr(p.auto_target,'last_placement_advice',None),
                    selected_pocket=p.selected_route.pocket if p.selected_route else None,
                    physics=dict(engine_reference=p.physics.engine_trial(),status=p.physics.status.text(),
                        preview_ready=p.physics.has_preview(),preview_displayed=displayed is not None,
                        preview_updating=bool(displayed and displayed[2]),displayed_power=displayed[1]['power'] if displayed else None,
                        input_problem=getattr(p.physics,'input_problem',''),
                        exact_inputs=bool(p.physics.exact_current()),
                        exact_power=p.physics.exact_power(),
                        recommended_power=p.physics.recommended_power(),
                        route_power=p.physics.route_power.text(),
                        search_running=bool(p.physics.search_worker and p.physics.search_worker.isRunning()),
                        search_had_spin_options=getattr(p.physics,'search_had_spin_options',False),
                        spin_retry_pending=p.physics.spin_retry_key is not None,
                        exact_binding=p.physics.exact_binding.reason,
                        exact_read_reason=p.physics.exact_read_reason,
                        exact_binding_observation=p.physics.exact_binding.last_observation,
                        exact_binding_age=(time.monotonic()-p.physics.exact_binding.bound[3]
                            if p.physics.exact_binding.bound else None),
                        worker_running=bool(p.physics.worker and p.physics.worker.isRunning()),
                        worker_matches=bool(snapshot and p.physics.worker and p.physics.worker.key==snapshot[0]),
                        result_matches=bool(snapshot and p.physics.result_key==snapshot[0]),
                        snapshot_available=snapshot is not None,
                        pocket_geometry=snapshot[1].get('pocket_geometry') if snapshot else None,
                        pocket_guard=snapshot[1].get('guard_pockets') if snapshot else None,
                        measured_guide=p.live_measurement,
                        precision_frame=(p.physics.precision_frame.get(p.physics.frame_key()).__dict__
                            if p.physics.precision_frame.get(p.physics.frame_key()) is not None else None),
                        game_spin_control=p.physics.spin_guide.current(),
                        spin_target_mapping=(p.physics.spin_guide.mapped_target(p.physics.spin_guide.current(),p.physics.spin_guide.target())
                            if p.physics.spin_guide.current() and p.physics.spin_guide.target() is not None else None),
                        suggested_spin=p.physics.spin_guide.target()),
                    balls=[(b.center,b.identity.number) for b in p.identities.balls])
                if getattr(window.scanner,'last_scan_pixels',None) is not None:
                    import cv2
                    cv2.imwrite(str(folder/'last-scan.png'),cv2.cvtColor(window.scanner.last_scan_pixels,cv2.COLOR_RGB2BGR))
                    report['last_scan']=window.scanner.last_scan_map
                (folder/'diagnostics.json').write_text(json.dumps(report,indent=2))
                return
            if action=='stop-recording':recorder.stop()
            if action.startswith('practice:'):
                step=action.split(':',1)[1]
                index=recorder.practice.steps.findData(step)
                if index<0:return
                recorder.practice.steps.setCurrentIndex(index)
                recorder.selected_setup=dict(recorder.practice.selected())
                recorder.practice.show()
            if action=='record-shot':
                if not recorder.pending and not (recorder.worker and recorder.worker.isRunning()):
                    recorder.toggle()
            import json
            (folder/'recording-request.json').write_text(json.dumps(dict(command=action,
                pending=recorder.pending,running=bool(recorder.worker and recorder.worker.isRunning()),
                game_bound=bool(window.game_window.handle),visible=window.isVisible(),
                status=recorder.status.text()),indent=2))
        instance.command.connect(requested)
        from app_version import TITLE, VERSION
        app.setApplicationVersion(VERSION)
        window.setWindowTitle(TITLE)
        window.show()
        if command!='show':
            from PyQt5 import QtCore
            QtCore.QTimer.singleShot(1500,lambda:requested(command))
        return app.exec_()
    except Exception:
        details = traceback.format_exc()
        if command_error(details,sys.argv):return 1
        if log_path:
            with log_path.open("a", encoding="utf-8") as log:
                log.write(details)
        ctypes.windll.user32.MessageBoxW(
            None, f"The aim tool could not start.\n\n{details}\nLog: {log_path}",
            "8 Ball Pool Aim", 0x10)
        return 1


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
