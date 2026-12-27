"""Fast two-frame scan; heavy vision runs off the Qt UI thread."""
import time
import traceback
from PyQt5 import QtCore, QtWidgets
from alignment import image_rgb, logical_rect
from table_detection import detect_tables
from ball_detection import detect_balls_at_table, moving
from ball_inventory import remaining_rows


class ScanWorker(QtCore.QThread):
    result = QtCore.pyqtSignal(object)

    def __init__(self, captures, parent=None):
        super().__init__(parent)
        self.captures = captures

    def run(self):
        try:
            ranked = []
            from lucky_shot import detect as detect_lucky
            for i, (geometry, first, second) in enumerate(self.captures):
                lucky=detect_lucky(second)
                if lucky is not None:
                    x,y,w,h=map(lambda v:int(round(v)),lucky.rect)
                    if moving(first[y:y+h,x:x+w],second[y:y+h,x:x+w]):
                        self.result.emit({'error':'Balls are moving. Scan again when they stop.'});return
                    self.result.emit(dict(index=i,rect=lucky.rect,balls=lucky.balls,lucky=lucky));return
                for item in detect_tables(second): ranked.append((item.score, i, item.rect))
            ranked.sort(reverse=True)
            if not ranked or (len(ranked) > 1 and ranked[0][0]-ranked[1][0] <= .08):
                self.result.emit({'error': 'Table not clearly visible. Open the game and try Scan again.'}); return
            _, index, rect = ranked[0]
            geometry, first, second = self.captures[index]
            x,y,w,h = (int(round(v)) for v in rect)
            a, b = first[y:y+h,x:x+w], second[y:y+h,x:x+w]
            if moving(a,b):
                self.result.emit({'error': 'Balls are moving. Scan again when they stop.'}); return
            balls = detect_balls_at_table(second,(x,y,w,h))
            if not balls.centers:
                self.result.emit({'error': 'No dependable balls found. Try again or use Set cue / Set target.'}); return
            rows=remaining_rows(second,rect)
            if rows!=remaining_rows(first,rect):rows={}
            self.result.emit(dict(index=index, rect=rect, balls=balls, inventory=rows))
        except Exception:
            traceback.print_exc()
            self.result.emit({'error': 'Scan failed. Manual ball placement is still available.'})


class BallScanner(QtCore.QObject):
    completed = QtCore.pyqtSignal(bool)
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.busy = False
        self.worker = None
        self.completed.connect(overlay.planner.fine_control.scan_finished)

    def begin(self, stay_edit=False):
        w = self.overlay
        if self.busy or w.alignment.busy: return
        if QtWidgets.QApplication.mouseButtons():
            QtCore.QTimer.singleShot(40, lambda: self.begin(stay_edit)); return
        self.busy = True
        self.stay_edit = stay_edit
        self.started = time.perf_counter()
        w.set_edit_mode(True)
        w.planner.invalidate()
        w.planner.scan.setEnabled(False)
        w.alignment.bar.setEnabled(False)
        w.planner.info.setText('Scanning…')
        self.panel_visible = w.panel.isVisible()
        self.physics_visible = w.planner.physics.dialog.isVisible()
        self.quit_on_close = QtWidgets.QApplication.instance().quitOnLastWindowClosed()
        QtWidgets.QApplication.instance().setQuitOnLastWindowClosed(False)
        w.planner.physics.dialog.hide()
        w.hide(); w.panel.hide(); w.alignment.bar.hide()
        QtCore.QTimer.singleShot(120, self.first_frame)

    def frame(self):
        return [(s.geometry(), s.grabWindow(0)) for s in QtWidgets.QApplication.screens()]

    def first_frame(self):
        try:
            self.first = self.frame()
            QtCore.QTimer.singleShot(160, self.second_frame)
        except Exception: self.finish({'error': 'Screen capture failed. Try again.'})

    def second_frame(self):
        try:
            second = self.frame()
            self.frames = []
            self.sizes = []
            for (g,a),(g2,b) in zip(self.first, second):
                if g == g2 and not a.isNull() and not b.isNull():
                    self.frames.append((g, image_rgb(a.toImage()).copy(), image_rgb(b.toImage()).copy()))
                    self.sizes.append(b.size())
            # Resolve the underlying game window while our overlay is hidden.
            self.underlying = []
            self.restore_windows()
            self.worker = ScanWorker(self.frames, self)
            self.worker.result.connect(self.finish)
            self.worker.finished.connect(self.worker.deleteLater)
            self.worker.start()
        except Exception:
            traceback.print_exc(); self.finish({'error': 'Screen capture failed. Try again.'})

    def restore_windows(self):
        w = self.overlay
        w.show(); w.alignment.bar.show()
        if self.panel_visible: w.panel.show()
        if self.physics_visible: w.planner.physics.dialog.show()
        QtWidgets.QApplication.instance().setQuitOnLastWindowClosed(self.quit_on_close)

    def finish(self, result):
        w = self.overlay
        if 'error' not in result:
            try:
                index, raw, balls = result['index'], result['rect'], result['balls']
                x,y,width,height = (int(round(v)) for v in raw)
                # Preserve exactly the table pixels used for identification.
                # JPEG recordings can hide small color/occlusion failures.
                self.last_scan_pixels = self.frames[index][2][y:y+height,x:x+width].copy()
                self.last_scan_map = dict(centers=balls.centers, radius=balls.radius,
                    identities=[dict(candidates=v.candidates,number=v.number,confidence=v.confidence) for v in balls.identities])
                geometry = self.frames[index][0]
                size = self.sizes[index]
                detected = logical_rect(raw, size, geometry)
                fitted = detected if result.get('lucky') else w.alignment.corrected(detected)
                w.alignment.apply(geometry, fitted, detected=detected)
                sx, sy = geometry.width()/size.width(), geometry.height()/size.height()
                centers = [((raw[0]+x)*sx, (raw[1]+y)*sy) for x,y in balls.centers]
                # Ignore spurious circles outside the calibrated playing surface.
                kept = [(i,p) for i,p in enumerate(centers) if fitted.contains(QtCore.QPointF(*p))]
                cue = next((j for j,(i,p) in enumerate(kept) if i == balls.cue), None)
                if result.get('lucky'):
                    from lucky_shot_ui import accept
                    accept(w.planner,result['lucky'],sx,sy)
                else:
                    from lucky_shot_ui import leave
                    leave(w.planner)
                    w.planner.accept_scan([p for _,p in kept], cue, balls.radius*(sx+sy)/2,
                                      time.perf_counter()-self.started,
                                      [balls.identities[i] for i,_ in kept] if balls.identities else [])
                w.game_window.layout.reset_balls()
                if result.get('inventory'):
                    w.planner.accept_inventory(result['inventory'])
                    w.planner.accept_inventory(result['inventory'])
                if not result.get('lucky'):w.alignment.status.setText('Alignment saved. Choose target ball for pocket routes; Play sends clicks to the game.')
                # Binding must occur with our windows hidden for WindowFromPoint.
                w.planner.physics.dialog.hide()
                w.hide(); w.alignment.bar.hide(); w.panel.hide()
                w.game_window.bind(w.game_window.desktop_point(fitted.center()))
                w.save_config()
            except Exception:
                traceback.print_exc(); result = {'error': 'Scan could not be applied. Try again.'}
        if 'error' in result:
            w.planner.info.setText(result['error'])
            w.planner.invalidate()
            w.planner.info.setText(result['error'])
        self.busy = False
        if not self.stay_edit:
            w.planner.cancel()
            w.set_edit_mode(False)
            if 'error' not in result and not result.get('lucky'):
                w.planner.info.setText(f'{len(w.planner.identities.balls)} markers ready. '+
                    ('Choose target ball for routes; Manual tools corrects missed markers.' if w.planner.cue is not None else
                     'Cue not identified yet. You can choose a target; use Manual tools → Set cue ball if needed.'))
        self.restore_windows()
        w.planner.scan.setEnabled(True)
        w.alignment.bar.setEnabled(True)
        w.update_input_region(); w.update()
        self.first = self.frames = []
        self.completed.emit('error' not in result)
