"""Screen capture, manual fitting, and reversible overlay alignment."""
import traceback

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets

from table_detection import detect_tables
from window_controls import DragHandle
from app_version import TITLE


def image_rgb(image):
    image = image.convertToFormat(QtGui.QImage.Format_RGB888)
    data = image.bits()
    data.setsize(image.byteCount())
    return np.frombuffer(data, np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width()*3].reshape(image.height(), image.width(), 3).copy()


def logical_rect(pixel_rect, image_size, screen_geometry):
    """Convert screenshot pixels to coordinates local to a logical Qt screen."""
    sx = screen_geometry.width() / image_size.width()
    sy = screen_geometry.height() / image_size.height()
    x, y, w, h = pixel_rect
    return QtCore.QRectF(x*sx, y*sy, w*sx, h*sy)


class SelectionView(QtWidgets.QWidget):
    changed = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self.picture = QtGui.QPixmap()
        self.selection = QtCore.QRectF()
        self.start = None
        self.setMinimumSize(400, 240)
        self.setCursor(QtCore.Qt.CrossCursor)

    def set_picture(self, picture, candidate=None):
        self.picture = QtGui.QPixmap(picture)
        # Work explicitly in screenshot pixels, independent of Windows scaling.
        self.picture.setDevicePixelRatio(1)
        self.selection = QtCore.QRectF(*candidate) if candidate else QtCore.QRectF()
        self.start = None
        self.update()
        self.changed.emit()

    def image_box(self):
        size = self.picture.size()
        if size.isEmpty():
            return QtCore.QRectF()
        scaled = size.scaled(self.size(), QtCore.Qt.KeepAspectRatio)
        return QtCore.QRectF((self.width()-scaled.width())/2, (self.height()-scaled.height())/2,
                             scaled.width(), scaled.height())

    def image_point(self, point):
        box = self.image_box()
        return QtCore.QPointF(min(max((point.x()-box.x())/box.width(), 0), 1)*self.picture.width(),
                             min(max((point.y()-box.y())/box.height(), 0), 1)*self.picture.height())

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and self.image_box().contains(event.pos()):
            self.start = self.image_point(event.pos())
            self.selection = QtCore.QRectF(self.start, self.start)
            self.changed.emit()
            self.update()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.selection = QtCore.QRectF(self.start, self.image_point(event.pos())).normalized()
            self.changed.emit()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.mouseMoveEvent(event)
            self.start = None

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor('#20252b'))
        box = self.image_box()
        if box.isEmpty():
            return
        painter.drawPixmap(box, self.picture, QtCore.QRectF(self.picture.rect()))
        if not self.selection.isEmpty():
            sx, sy = box.width()/self.picture.width(), box.height()/self.picture.height()
            rect = QtCore.QRectF(box.x()+self.selection.x()*sx, box.y()+self.selection.y()*sy,
                                 self.selection.width()*sx, self.selection.height()*sy)
            painter.setPen(QtGui.QPen(QtGui.QColor('#ffdf40'), 3))
            painter.setBrush(QtGui.QColor(255, 223, 64, 35))
            painter.drawRect(rect)


class FitDialog(QtWidgets.QDialog):
    def __init__(self, captures, message, candidates=None):
        super().__init__()
        self.captures = captures
        self.candidates = candidates or {}
        self.setWindowTitle('Fit overlay to your game')
        self.setWindowFlag(QtCore.Qt.WindowStaysOnTopHint)
        self.resize(1000, 700)
        layout = QtWidgets.QVBoxLayout(self)
        instruction = QtWidgets.QLabel(message + '\nDrag from the top-left to the bottom-right of the INNER playing area, inside the cushions.')
        instruction.setWordWrap(True)
        layout.addWidget(instruction)
        self.screens = QtWidgets.QComboBox()
        for geometry, picture, name in captures:
            self.screens.addItem(name)
        layout.addWidget(self.screens)
        self.view = SelectionView()
        layout.addWidget(self.view, 1)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
        self.use = buttons.addButton('Use this alignment', QtWidgets.QDialogButtonBox.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.view.changed.connect(self.validate)
        self.screens.currentIndexChanged.connect(self.change_screen)
        self.change_screen(0)

    def change_screen(self, index):
        self.view.set_picture(self.captures[index][1], self.candidates.get(index))

    def selected_rect(self):
        index = self.screens.currentIndex()
        geometry, picture, _ = self.captures[index]
        r = self.view.selection
        return geometry, logical_rect((r.x(), r.y(), r.width(), r.height()), picture.size(), geometry)

    def validate(self):
        _, rect = self.selected_rect()
        self.use.setEnabled(rect.width() >= 120 and rect.height() >= 80)


class AlignmentController(QtCore.QObject):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.previous = None
        self.busy = False
        self.bar = QtWidgets.QFrame(overlay, QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint |
                                   QtCore.Qt.WindowStaysOnTopHint)
        self.bar.setWindowTitle(TITLE + ' - Controls')
        self.bar.setAttribute(QtCore.Qt.WA_QuitOnClose, False)
        self.bar.setStyleSheet('QFrame { background: #20252b; border-radius: 6px; } QPushButton { padding: 6px; color: white; background: #365770; } QPushButton:disabled { color: #aab3ba; background: #293942; } QLabel, QCheckBox { color: white; }')
        layout = QtWidgets.QVBoxLayout(self.bar)
        layout.setSpacing(4)
        title_row = QtWidgets.QHBoxLayout()
        self.move_overlay = DragHandle(TITLE + '  •  Drag menu', self.bar)
        self.move_overlay.setToolTip('Move this menu independently of the table.')
        title_row.addWidget(self.move_overlay, 1)
        self.minimize = QtWidgets.QPushButton('Minimize')
        self.minimize.setToolTip('Hide the overlay; restore it from the taskbar or desktop shortcut.')
        self.minimize.clicked.connect(overlay.minimize_app)
        self.close = QtWidgets.QPushButton('Close')
        self.close.setStyleSheet('background: #a82f37; color: white; padding: 7px;')
        self.close.clicked.connect(overlay.close)
        title_row.addWidget(self.minimize)
        title_row.addWidget(self.close)
        layout.addLayout(title_row)
        row = QtWidgets.QHBoxLayout()
        overlay.menu_button.setText('Settings')
        overlay.menu_button.setFixedSize(72, 34)
        overlay.menu_button.setStyleSheet('')
        self.auto = QtWidgets.QPushButton('Align + scan')
        self.manual = QtWidgets.QPushButton('Fit manually')
        self.undo = QtWidgets.QPushButton('Undo alignment')
        self.undo.setEnabled(False)
        self.auto.clicked.connect(lambda: overlay.scanner.begin())
        self.manual.clicked.connect(lambda: self.begin(False))
        self.undo.clicked.connect(self.restore)
        for button in (self.auto,):
            row.addWidget(button)
        layout.addLayout(row)
        self.status = QtWidgets.QLabel('Open your game, then click Align to game.')
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(24)
        layout.addWidget(self.status)
        from planner import Planner
        overlay.planner = Planner(overlay, layout)
        self.adjust = QtWidgets.QPushButton('Adjust table edges')
        self.adjust.clicked.connect(self.adjust_table)
        manual_row=QtWidgets.QHBoxLayout()
        for button in (overlay.menu_button,self.manual,self.undo):manual_row.addWidget(button)
        overlay.planner.manual_layout.addLayout(manual_row)
        overlay.planner.manual_layout.addWidget(self.adjust)
        self.move_controls = DragHandle('Drag here to move controls only', self.bar)
        self.move_controls.setToolTip('Moves these buttons without changing the table alignment.')
        layout.addWidget(self.move_controls)
        self.bar.setFixedWidth(520)
        self.bar.adjustSize()
        self.bar.move(overlay.mapToGlobal(QtCore.QPoint(94, 34)))
        if overlay._controls_position is not None:
            self.bar.move(*overlay._controls_position)
        self.keep_controls_visible()
        self.bar.show()

    def keep_controls_visible(self):
        screen = QtWidgets.QApplication.screenAt(self.bar.pos()) or self.overlay.screen()
        rect = screen.availableGeometry()
        self.bar.move(max(rect.left(), min(self.bar.x(), rect.right()-self.bar.width()+1)),
                      max(rect.top(), min(self.bar.y(), rect.bottom()-self.bar.height()+1)))

    def adjust_table(self):
        self.overlay.set_edit_mode(True)
        self.overlay.locked = not self.overlay.locked
        self.adjust.setText('Finish adjusting table' if not self.overlay.locked else 'Adjust table edges')
        self.status.setText('Drag the white table edges or inside the table. Click Finish when done.' if not self.overlay.locked else 'Table locked. Ball editing is protected.')
        self.overlay.planner.invalidate()
        if self.overlay.locked:
            raw = self.overlay.calibration.get('detected')
            if raw:
                r, d = self.overlay.table_rect, QtCore.QRectF(*raw)
                self.overlay.calibration['offsets'] = [(r.left()-d.left())/d.width(), (r.top()-d.top())/d.height(),
                                                       (r.right()-d.right())/d.width(), (r.bottom()-d.bottom())/d.height()]
            self.overlay.save_config()
        self.overlay.update_input_region()
        self.overlay.update()

    def begin(self, automatic):
        if self.busy:
            return
        self.busy = True
        # Hiding the last window must not quit the application during capture.
        self.quit_on_close = QtWidgets.QApplication.instance().quitOnLastWindowClosed()
        QtWidgets.QApplication.instance().setQuitOnLastWindowClosed(False)
        self.settings_visible = self.overlay.panel.isVisible()
        self.physics_visible = self.overlay.planner.physics.dialog.isVisible()
        self.overlay.planner.physics.dialog.hide()
        self.overlay.cancel_input()
        self.bar.hide()
        self.overlay.panel.hide()
        self.overlay.hide()
        # Let the compositor remove all overlay lines before grabbing the screen.
        QtCore.QTimer.singleShot(400, lambda: self.capture_and_fit(automatic))

    def capture_and_fit(self, automatic):
        try:
            captures = []
            for screen in QtWidgets.QApplication.screens():
                picture = screen.grabWindow(0)
                if not picture.isNull():
                    captures.append((screen.geometry(), picture, screen.name()))
            if not captures:
                self.status.setText('Screen capture failed. Try a windowed game, then retry.')
                return
            ranked = []
            if automatic:
                for index, (_, picture, _) in enumerate(captures):
                    for candidate in detect_tables(image_rgb(picture.toImage())):
                        ranked.append((candidate.score, index, candidate.rect))
                ranked.sort(reverse=True)
            if ranked and (len(ranked) == 1 or ranked[0][0]-ranked[1][0] > 0.08):
                _, index, rect = ranked[0]
                geometry, picture, _ = captures[index]
                detected = logical_rect(rect, picture.size(), geometry)
                self.apply(geometry, self.corrected(detected), detected=detected)
                self.status.setText('Table detected and fitted. Check the edges; Enter unlocks. Save keeps it.')
            else:
                message = ('No clear table found. You can fit it below.' if not ranked else
                           'More than one possible table found. Select your game below.') if automatic else 'Select your table below.'
                candidates = {}
                for _, index, rect in ranked:
                    candidates.setdefault(index, rect)
                dialog = FitDialog(captures, message, candidates)
                if dialog.exec_() == QtWidgets.QDialog.Accepted:
                    geometry, selected = dialog.selected_rect()
                    picture = captures[dialog.screens.currentIndex()][1]
                    nearby = [logical_rect(c.rect, picture.size(), geometry)
                              for c in detect_tables(image_rgb(picture.toImage()))]
                    reference = min(nearby, key=lambda r: (r.center()-selected.center()).manhattanLength()) if nearby else None
                    if reference is not None and (reference.center()-selected.center()).manhattanLength() > selected.width()/4:
                        reference = None
                    self.apply(geometry, selected, detected=reference)
                    if reference is not None:
                        self.overlay.calibration['offsets'] = [(selected.left()-reference.left())/reference.width(),
                            (selected.top()-reference.top())/reference.height(), (selected.right()-reference.right())/reference.width(),
                            (selected.bottom()-reference.bottom())/reference.height()]
                        self.overlay.save_config()
                    self.status.setText('Alignment applied. Enter unlocks for adjustments. Save keeps it.')
                else:
                    self.status.setText('Alignment cancelled. Your previous position is unchanged.')
                dialog.deleteLater()
            # Screen images are used only in memory and are never saved or sent.
        except Exception:
            traceback.print_exc()
            self.status.setText('Alignment failed. Your overlay is available; try Fit manually.')
        finally:
            self.busy = False
            self.overlay.show()
            self.bar.show()
            if self.settings_visible:
                self.overlay.panel.show()
            if self.physics_visible:
                self.overlay.planner.physics.dialog.show()
            self.overlay.raise_()
            self.overlay.activateWindow()
            self.overlay.setFocus()
            QtWidgets.QApplication.instance().setQuitOnLastWindowClosed(self.quit_on_close)

    def corrected(self, rect):
        offsets = self.overlay.calibration.get('offsets', [0,0,0,0])
        if not isinstance(offsets, list) or len(offsets) != 4: offsets = [0,0,0,0]
        r = QtCore.QRectF(rect)
        r.adjust(offsets[0]*rect.width(), offsets[1]*rect.height(),
                 offsets[2]*rect.width(), offsets[3]*rect.height())
        return r if r.width() >= 120 and r.height() >= 80 else rect

    def apply(self, geometry, rect, detected=None):
        window = self.overlay
        self.previous = (QtCore.QRect(window.geometry()), QtCore.QRectF(window.table_rect),
                         [QtCore.QPointF(getattr(window, key)) for key in ('p1', 'p2', 'marker')], window.locked,
                         window.planner.radius.value(), dict(window.calibration))
        old = window.table_rect
        for key in ('p1', 'p2', 'marker'):
            point = getattr(window, key)
            u = min(1, max(0, (point.x()-old.x())/max(1, old.width())))
            v = min(1, max(0, (point.y()-old.y())/max(1, old.height())))
            setattr(window, key, QtCore.QPointF(rect.x()+u*rect.width(), rect.y()+v*rect.height()))
        window.setGeometry(geometry)
        window.table_rect = QtCore.QRectF(rect)
        window.planner.arm('new')
        # Scale a calibrated radius only when table size changes; never reset it.
        window.planner.setting_radius = True
        window.planner.radius.setValue(round(window.planner.radius.value()*rect.width()/max(1, old.width()), 1))
        window.planner.setting_radius = False
        if detected is not None:
            window.calibration['detected'] = [detected.x(), detected.y(), detected.width(), detected.height()]
        else:
            window.calibration = {}
        window.locked = True
        self.adjust.setText('Adjust table edges')
        window.carrying = window.dragging_handle = None
        window._snap_active = False
        window._snap_endpoint = None
        self.undo.setEnabled(True)
        window.update_input_region()
        window.save_config()
        window.update()

    def restore(self):
        if self.previous is None:
            return
        geometry, rect, points, locked, radius, calibration = self.previous
        window = self.overlay
        window.setGeometry(geometry)
        window.table_rect = rect
        window.planner.arm('new')
        window.planner.setting_radius = True
        window.planner.radius.setValue(radius)
        window.planner.setting_radius = False
        window.calibration = calibration
        window.p1, window.p2, window.marker = points
        window.locked = locked
        window.carrying = window.dragging_handle = None
        window._snap_active = False
        window._snap_endpoint = None
        self.previous = None
        self.undo.setEnabled(False)
        self.status.setText('Previous alignment restored.')
        window.update_input_region()
        window.save_config()
        window.update()
