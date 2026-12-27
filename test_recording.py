"""User-started, bounded local game recordings with synchronized diagnostics."""
import copy
import datetime
import json
from pathlib import Path
import queue
import shutil
import threading
import time

import cv2
import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from window_capture import capture_window
from app_version import VERSION

RECORDING_SECONDS = 20
RECORDING_FPS = 30
SHOT_TIMEOUT = 60
RECORDING_LABEL = 'Record shot (auto-stop)'


def geometry_evidence(planner,aim,contact):
    """Save first-contact geometry and the chosen route, not just an aim ray."""
    from dataclasses import asdict
    from close_aim import aimed_shot
    p=planner
    data=dict(max_banks=p.banks.value(),selected_target=p.target,
              selected_route=asdict(p.selected_route) if p.selected_route else None,
              geometric_paths=[])
    if p.selected_route and hasattr(p,'route_contact'):
        data['selected_route']['ghost']=p.route_contact(p.selected_route)[0]
    if p.stale or not p.active or p.cue is None or aim is None:return data
    table=p.table();balls=p.obstacles+([p.target] if p.target is not None else [])
    if not table.contains(p.cue) or any(np.linalg.norm(np.subtract(p.cue,b))<2*p.radius.value()-.25 for b in balls):return data
    paths=aimed_shot(table,p.cue,aim,list(enumerate(balls)),p.banks.value(),contact,precise=getattr(p,'live_precise',False))
    data['geometric_paths']=[dict(kind=kind,**asdict(path)) for kind,path in zip(('incoming','object','cue_after_contact'),paths) if path is not None]
    return data


def direction_paths(state):
    """Reconstruct the visible direction guide, including recontact limits."""
    from trajectory import Path,recontact_risk,split_uncertain_path
    paths={v['kind']:Path(**{k:x for k,x in v.items() if k!='kind'})
           for v in state.get('geometric_paths',[])}
    risk=recontact_risk(paths.get('object'),paths.get('cue_after_contact'),state['radius'])
    if risk:
        for kind,distance in [('object',risk.object_distance),('cue_after_contact',risk.cue_distance)]:
            paths[kind]=split_uncertain_path(paths[kind],distance)[0]
    return [dict(points=path.points,bgr=(103,90,255) if kind=='object' else (255,226,104))
            for kind,path in paths.items()]


def recording_crop(window_bounds,screen):
    """Keep the visible game browser, including controls outside the cloth.

    Both rectangles use physical desktop pixels. The result is relative to
    the capture, matching capture_window's placement on that screen.
    """
    x,y,w,h=window_bounds
    sx,sy,sw,sh=screen
    left,top=max(x,sx),max(y,sy)
    right,bottom=min(x+w,sx+sw),min(y+h,sy+sh)
    if right<=left or bottom<=top:return None
    return left-sx,top-sy,right-left,bottom-top


class RecordingFiles:
    """Raw game frames and a local viewer; duplicate AVI is opt-in."""
    def __init__(self,folder,make_video=False,export_video=False):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=False)
        (self.folder/'frames').mkdir()
        self.log=(self.folder/'timeline.jsonl').open('w',encoding='utf-8')
        self.video=None;self.count=0;self.size=None;self.make_video=make_video
        self.export_video=export_video
        from recording_quality import RecordingQuality
        self.quality=RecordingQuality();self.metadata={}
        from recording_controls import ControlFrames
        self.controls=ControlFrames(self.folder)
        from recording_tables import TableFrames
        self.tables=TableFrames(self.folder)

    def add(self,rgb,state):
        if self.count%RECORDING_FPS==0 and shutil.disk_usage(self.folder).free<1024**3:
            raise OSError('Low disk space: recording stopped to preserve free space. Captured frames are kept.')
        state=dict(state,**self.quality.observe(rgb,state))
        state['spin_control_pixels']=self.controls.add(rgb,state)
        self.tables.add(rgb,state,self.count,self.quality.motion_at)
        self.last_state=state
        frame=cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR)
        name=f'frames/{self.count:04d}.jpg'
        if not cv2.imwrite(str(self.folder/name),frame,[cv2.IMWRITE_JPEG_QUALITY,94]):
            raise OSError('Could not save a game frame')
        state=dict(state,frame=name)
        self.log.write(json.dumps(state)+'\n');self.log.flush()
        self.count+=1
        if not self.make_video:return
        self.render_video(frame,state)

    def render_video(self,frame,state,repeats=1):
        x,y,w,h=state['crop'];ratio=state['ratio']
        def pixel(p):return (round(p[0]*ratio-x),round(p[1]*ratio-y))
        # Reconstruct only our current prediction; raw pixels stay available.
        for path in state.get('paths',[]):
            points=np.array([pixel(p) for p in path['points']],np.int32)
            if path.get('uncertain'):
                for a,b in zip(points,points[1:]):
                    distance=np.linalg.norm(b-a)
                    for offset in np.arange(0,distance,8):
                        first=np.round(a+(b-a)*offset/max(distance,1)).astype(int)
                        last=np.round(a+(b-a)*min(distance,offset+3)/max(distance,1)).astype(int)
                        cv2.line(frame,tuple(first),tuple(last),tuple(path['bgr']),1,cv2.LINE_AA)
            elif len(points)>1:cv2.polylines(frame,[points],False,tuple(path['bgr']),1,cv2.LINE_AA)
        if not state.get('display_mode') and state.get('cue') and state.get('aim') and not state.get('paths'):
            cv2.line(frame,pixel(state['cue']),pixel(state['aim']),(255,255,80),1,cv2.LINE_AA)
        if state.get('cue') and state.get('ghost'):
            cv2.line(frame,pixel(state['cue']),pixel(state['ghost']),(145,255,118),1,cv2.LINE_AA)
        for center,number in state.get('balls',[]):
            point=pixel(center)
            cv2.circle(frame,point,max(3,round(state['radius']*ratio)),(100,220,245),1,cv2.LINE_AA)
            cv2.putText(frame,'?' if number is None else 'C' if number==0 else str(number),
                        (point[0]+12,point[1]-8),cv2.FONT_HERSHEY_SIMPLEX,.4,(100,220,245),1,cv2.LINE_AA)
        mouse=state.get('mouse')
        if mouse:cv2.drawMarker(frame,pixel(mouse),(255,100,255),cv2.MARKER_CROSS,10,1)
        banner=np.zeros((52,frame.shape[1],3),np.uint8)
        percent=state.get('percent')
        power=('idle' if not state['active'] else 'uncalibrated') if percent is None else f'{percent:.1f}%'
        lines=[f"{state['elapsed']:.2f}s | mouse {'HELD' if state['down'] else 'UP'} | pull {state['distance']:.1f}px / {power}",
               f"peak {state['peak']:.1f}px | target {state['target_power']}% | v{VERSION} | estimates"]
        for i,line in enumerate(lines):cv2.putText(banner,line,(8,19+i*23),cv2.FONT_HERSHEY_SIMPLEX,.47,(220,240,255),1,cv2.LINE_AA)
        frame=np.concatenate((frame,banner),axis=0)
        frame=cv2.copyMakeBorder(frame,0,frame.shape[0]%2,0,frame.shape[1]%2,cv2.BORDER_CONSTANT)
        if self.video is None:
            self.size=(frame.shape[1],frame.shape[0])
            self.video=cv2.VideoWriter(str(self.folder/'test.avi'),cv2.VideoWriter_fourcc(*'MJPG'),RECORDING_FPS,self.size)
            if not self.video.isOpened():raise OSError('Video encoder unavailable; raw frames were saved')
        if (frame.shape[1],frame.shape[0])!=self.size:frame=cv2.resize(frame,self.size)
        for _ in range(repeats):self.video.write(frame)

    def close(self,error=''):
        self.log.close()
        try:self.metadata['table_evidence']=self.tables.close()
        except Exception as ex:error=error or ('Table evidence export failed; recorded frames retained: '+str(ex))
        if self.count:
            try:
                from recording_video import write_playback,write_review
                started=time.monotonic()
                rows=[json.loads(line) for line in (self.folder/'timeline.jsonl').read_text().splitlines()]
                write_review(self.folder,rows)
                self.metadata['review']='review.html'
                if self.export_video and not self.make_video:
                    playback_bytes=sum(p.stat().st_size for p in (self.folder/'frames').glob('*.jpg'))
                    if shutil.disk_usage(self.folder).free<playback_bytes*1.2+256*1024**2:
                        raise OSError('Not enough free space for a duplicate playback video; captured frames and measurements are kept')
                    self.metadata['playback']=write_playback(self.folder,rows,RECORDING_FPS)
                self.metadata['export_seconds']=time.monotonic()-started
            except Exception as ex:
                error=error or ('Playback export failed; raw frames retained: '+str(ex))
        if self.video is not None:self.video.release()
        self.error=error
        (self.folder/'recording.json').write_text(json.dumps(dict(version=VERSION,frames=self.count,error=error,
            requested_fps=RECORDING_FPS,quality=self.quality.summary(),**self.metadata,
            note='Visible game browser window including its surrounding controls and browser chrome. Read elapsed timestamps for actual timing. No audio or upload.',
            spin_evidence='The visible browser is recorded; game controls must be on screen to be inspected. Timeline spin/app_spin is only the app estimate, not a game measurement. spin_control_pixels links unchanged RGB control crops saved as PNG, deduplicated within this recording. Source table-region-unconfirmed preserves the expected control area when live vision is unavailable; it is not a detected dot or confirmed spin setting. Missing or unreadable spin remains unknown.'),indent=2),encoding='utf-8')


class RecordingWorker(QtCore.QThread):
    def __init__(self,folder,parent=None,backend='graphics',auto_stop=True):
        super().__init__(parent);self.folder=Path(folder);self.jobs=queue.Queue(maxsize=1)
        self.stopping=threading.Event();self.error='';self.count=0
        self.backend=backend;self.auto_stop=auto_stop;self.stop_reason='cancelled';self.quality={}
        self.latest_capture=None
        self.motion_state=None
        self.shot_started=False

    def run(self):
        files=None;source=None;state=None;capture=None
        limit=SHOT_TIMEOUT if self.auto_stop else RECORDING_SECONDS
        deadline=time.monotonic()+limit+2
        try:
            files=RecordingFiles(self.folder)
            while not self.stopping.is_set() and time.monotonic()<deadline and self.count<limit*RECORDING_FPS:
                try:
                    capture,state=self.jobs.get(timeout=.05 if state is None else .001)
                except queue.Empty:
                    if self.backend=='legacy' or state is None:continue
                current=dict(state)
                if self.backend=='legacy':
                    rgb=capture_window(*capture)
                    if rgb is None:raise RuntimeError('Game capture unavailable')
                    x,y,w,h=current['crop'];crop=rgb[y:y+h,x:x+w]
                    if crop.size==0:raise RuntimeError('Game crop outside the screen')
                    current['capture_delay']=time.monotonic()-current.pop('sample_at')
                else:
                    from recording_capture import WindowFrames,cropped_frame
                    if source is None:source=WindowFrames(capture[0],RECORDING_FPS)
                    try:bgr,arrived,ticks=source.read()
                    except queue.Empty:continue
                    crop,current['crop']=cropped_frame(bgr,source.bounds,capture[1])
                    sampled=current.pop('sample_at')
                    current.update(capture_delay=arrived-sampled,capture_elapsed=arrived-(sampled-current['elapsed']),
                                   source_timestamp_ticks=ticks,metadata_age_seconds=max(0.,arrived-sampled),
                                   capture_backend='Windows Graphics Capture')
                    self.latest_capture=(arrived,crop,current['crop'],capture[1])
                files.add(crop,current);self.count=files.count
                quality=files.quality
                self.shot_started=quality.motion_at is not None
                observed=files.last_state.get('capture_elapsed',files.last_state['elapsed'])
                moving=(quality.motion_at is not None and quality.end_at is None
                        and quality.changed_at is not None and 0<=observed-quality.changed_at<.6)
                # Publish one immutable snapshot for the UI thread. Motion
                # analysis already runs on every recorded frame; a second
                # full-table scan during travel cannot improve the ball map.
                self.motion_state=(arrived if self.backend=='graphics' else time.monotonic(),moving)
                if self.auto_stop and files.last_state.get('table_settled'):
                    self.stop_reason='table settled for two seconds after cue motion';break
            else:
                if not self.stopping.is_set():self.stop_reason='recording time limit reached'
        except Exception as ex:self.error=str(ex)
        finally:
            if source:
                try:source.close()
                except Exception as ex:self.error=self.error or str(ex)
            if files:
                self.quality=files.quality.summary()
                files.metadata=dict(backend=self.backend,stop_reason=self.stop_reason,
                                    dropped_capture_frames=source.dropped if source else 0)
                files.close(self.error)
                self.error=files.error


class TestRecorder(QtCore.QObject):
    def __init__(self,planner,layout):
        super().__init__(planner);self.p=planner;self.w=planner.overlay
        self.worker=None;self.pending=False;self.last_folder=None
        self.selected_setup=None
        from practice_calibration import PracticeCalibration
        self.practice=PracticeCalibration(self)
        row=QtWidgets.QHBoxLayout()
        self.button=QtWidgets.QPushButton(RECORDING_LABEL)
        self.open_button=QtWidgets.QPushButton('Open recordings')
        row.addWidget(self.button);row.addWidget(self.open_button);layout.addLayout(row)
        self.status=QtWidgets.QLabel('30 fps target. Starts before the shot and stops after the table settles (60-second limit). Keep game controls visible. Local only.')
        self.status.setWordWrap(True);layout.addWidget(self.status)
        self.button.clicked.connect(self.toggle);self.open_button.clicked.connect(self.open_folder)
        self.practice_button=QtWidgets.QPushButton('Practice calibration guides')
        layout.addWidget(self.practice_button)
        self.practice_button.clicked.connect(self.practice.show)
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.setInterval(100)

    def root(self):
        from launcher import data_directory
        return data_directory()/'Recordings'

    def open_folder(self):
        path=self.root();path.mkdir(parents=True,exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path)))

    def toggle(self):
        if self.pending or self.worker and self.worker.isRunning():self.stop();return
        game=self.w.game_window
        if not game.handle:game.find_recording_window()
        if not game.handle:
            self.status.setText('Find or align the visible game first.');return
        self.w.set_edit_mode(False)
        self.handle=game.handle;self.start_table=QtCore.QRectF(self.w.table_rect)
        self.starts=time.monotonic()+3;self.pending=True
        self.button.setText('Stop recording');self.status.setText('Recording in 3 seconds. Play normally; the surrounding game controls are included.')
        self.timer.start();self.w.update()
        if game.user:game.user.SetForegroundWindow(game.handle)

    def stop(self):
        self.pending=False;self.timer.stop()
        if self.worker and self.worker.isRunning():
            self.worker.stopping.set();self.status.setText('Saving recording...')
        else:self.button.setText(RECORDING_LABEL);self.status.setText('Recording cancelled.')
        self.w.update()

    def done(self):
        self.timer.stop();self.pending=False
        self.button.setText(RECORDING_LABEL)
        self.last_folder=self.worker.folder
        quality=self.worker.quality
        timing='timing check passed' if quality.get('timing_suitable') else 'review timing before calibration'
        self.status.setText((f'Recording stopped: {self.worker.error}. ' if self.worker.error else '')+
                            f'Saved {self.worker.count} frames; {timing}. Open recordings: {self.last_folder.name}')
        self.w.update()

    def tick(self):
        now=time.monotonic();game=self.w.game_window
        # Foreground changes hide only the overlay. An explicitly requested
        # window recording must survive that, so messages can be read during it.
        # Closing/minimizing the app still stops through the normal lifecycle.
        if game.handle!=self.handle or (not self.w.isVisible() and not game.hidden) or self.w.isMinimized():
            self.stop();return
        if self.w.table_rect!=self.start_table:
            if self.worker and self.worker.isRunning() and self.worker.shot_started:
                self.worker.stop_reason='table alignment changed after the shot started'
                self.stop();return
            self.start_table=QtCore.QRectF(self.w.table_rect)
            if self.pending:self.starts=now+1
        if now<self.starts:
            self.status.setText(f'Recording in {max(1,int(self.starts-now)+1)} seconds. Play normally; keep game controls visible.');return
        if self.pending:
            self.pending=False
            folder=self.root()/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            folder.parent.mkdir(parents=True,exist_ok=True)
            if self.worker:self.worker.deleteLater()
            self.worker=RecordingWorker(folder,self);self.worker.finished.connect(self.done);self.worker.start()
        if now-self.starts>=SHOT_TIMEOUT:
            self.worker.stop_reason='recording time limit reached';self.stop();return
        if not self.worker.isRunning() or self.worker.jobs.full():return
        screen=self.w.screen();ratio=screen.devicePixelRatio();geometry=screen.geometry()
        native=game.rect(int(self.w.winId()))
        if native is None:self.stop();return
        sw,sh=round(geometry.width()*ratio),round(geometry.height()*ratio)
        r=self.w.table_rect
        browser_bounds=game.rect(self.handle)
        if browser_bounds is None:self.stop();return
        capture_screen=(native[0],native[1],sw,sh)
        crop=recording_crop(browser_bounds,capture_screen)
        if crop is None:self.stop();return
        pull=self.p.physics.pull;physics=self.p.physics;cursor=self.w.mapFromGlobal(QtGui.QCursor.pos())
        aim=pull.frozen_aim if pull.active else self.p.live_aim
        state=dict(elapsed=now-self.starts,sample_at=now,crop=crop,ratio=ratio,
            table=list(r.getRect()),cue=self.p.cue,aim=aim,aim_precise=getattr(self.p,'live_precise',False),
            contact=pull.frozen_contact if pull.active else self.p.live_contact,
            mouse=(cursor.x(),cursor.y()),radius=self.p.radius.value(),
            ghost=self.p.route_contact(self.p.selected_route)[0] if self.p.selected_route else None,
            down=bool(game.user.GetAsyncKeyState(1)&0x8000),active=pull.active,
            cue_placement=pull.placing,
            distance=pull.tracker.distance,peak=pull.tracker.peak,percent=pull.percent,
            power_source=pull.source,mouse_percent=pull.mouse_percent,
            visible_percent=pull.visual_percent,power_target_ready=pull.target_ready,
            visual_pull_widths=pull.visual.delta,visual_reading_at=pull.visual.at,
            raw_distance=pull.tracker.raw_distance,pull_interruption=pull.interruption,
            pull_blocked=pull.blocked,turn_border=pull.turn_watch.baseline,
            target_power=physics.power.value(),spin=(physics.disk.side,physics.disk.top),
            app_spin=(physics.disk.side,physics.disk.top),game_spin=None,
            game_spin_control=copy.deepcopy(physics.spin_guide.current()),
            game_spin_age=(now-physics.spin_guide.at if physics.spin_guide.current() else None),
            game_spin_source='Visible control and full red ring; HUD coordinates saved when readable. Small near-center offsets enter live estimates; general nonzero advice remains under validation.',
            overlay_hidden=game.hidden,
            profile=copy.deepcopy(physics.profiles[physics.index]),stale=self.p.stale,
            aim_status=self.p.aim_status.text(),aim_reading_status=game.layout.last_aim_state,
            vision_health=game.layout.health(),
            follow_aim=self.p.follow.isChecked(),physics_source=physics.source.currentText(),
            cue_manual=bool((tracked:=self.p.identities.nearest(self.p.cue,self.p.radius.value())) and tracked.manual),
            preview_status=physics.status.text(),
            measured_guide=copy.deepcopy(self.p.live_measurement),
            precision_frame=copy.deepcopy(self.p.physics.precision_frame.get(self.p.physics.frame_key()).__dict__
                if self.p.physics.precision_frame.get(self.p.physics.frame_key()) is not None else None),
            balls=[(b.center,b.identity.number) for b in self.p.identities.balls],paths=[])
        state.update(geometry_evidence(self.p,aim,state['contact']))
        state['keyboard_power']=self.p.keyboard_power_control.snapshot()
        state['practice_setup']=self.selected_setup
        state['practice_guide_visible']=self.practice.show_guide.isChecked()
        snap=physics.snapshot()
        state['physics_input']=({k:v for k,v in snap[1].items() if k!='table'} if snap else None)
        from dataclasses import asdict
        state['physics_table']=asdict(snap[1]['table']) if snap else None
        if game.hidden:
            # Raw target-window pixels remain valid; paused foreground vision
            # must not masquerade as a fresh power/aim measurement.
            state.update(physics_input=None,physics_table=None,measured_guide=None,aim=None,contact=None,
                         percent=None,visible_percent=None,mouse_percent=None,active=False,down=False,
                         aim_status='Background recording: app aim and power measurements paused')
        displayed=None if game.hidden else physics.display_preview()
        state['display_mode']=('background' if game.hidden else 'power estimate' if displayed else
                               'power estimate pending' if physics.power_pull_mode() else 'direction guide')
        state['displayed_power']=displayed[1]['power'] if displayed else None
        state['preview_updating']=bool(displayed and displayed[2])
        if displayed:
            state['jaw_checked']=displayed[0].jaw_checked
            state['position_uncertainty']=dict(status=displayed[0].position_status,outcome=displayed[0].outcome_status,
                cases=displayed[0].position_cases,spread_pixels=displayed[0].position_spread)
            if displayed[0].uncertain_paths:
                for key,path in displayed[0].uncertain_paths.items():
                    state['paths'].append(dict(points=path.points,bgr=(200,170,80) if key=='cue' else (80,70,180),uncertain=True))
            for key,path in displayed[0].paths.items():
                state['paths'].append(dict(points=path.points,bgr=(255,226,104) if key=='cue' else (103,90,255),
                                          uncertain=displayed[0].position_status=='sensitive'))
        elif state['display_mode']=='direction guide':
            state['paths']=direction_paths(state)
        self.worker.jobs.put_nowait(((self.handle,capture_screen),state))
        readiness=('game captured in background; app measurements paused' if game.hidden else
                   'Restoring ball map - keep balls still' if self.p.stale or self.p.cue is None else 'local only')
        self.status.setText(f'RECORDING | {max(0,SHOT_TIMEOUT-(now-self.starts)):.0f}s remaining | {readiness}')
        self.w.update()

    def shutdown(self):
        self.stop()
        return not (self.worker and self.worker.isRunning())
