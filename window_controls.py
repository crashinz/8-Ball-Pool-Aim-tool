"""Small native-window helpers for movement, settings, and reopening."""
import hashlib
import time

from PyQt5 import QtCore, QtWidgets, QtNetwork


class DragHandle(QtWidgets.QLabel):
    def __init__(self, text, target, parent=None):
        super().__init__(text, parent)
        self.target = target
        self.anchor = None
        self.setCursor(QtCore.Qt.SizeAllCursor)
        self.setMinimumHeight(28)
        self.setStyleSheet('padding: 3px; font-weight: bold;')

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.anchor = event.globalPos()
            self.origin = self.target.pos()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.anchor is not None:
            point = self.origin + event.globalPos() - self.anchor
            parent = self.target.parentWidget()
            if parent is not None and not self.target.isWindow():
                point.setX(max(0, min(point.x(), parent.width()-self.target.width())))
                point.setY(max(0, min(point.y(), parent.height()-self.target.height())))
            self.target.move(point)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.mouseMoveEvent(event)
            self.anchor = None
            event.accept()


class SettingsWindow(QtWidgets.QDialog):
    def __init__(self, overlay):
        super().__init__(overlay, QtCore.Qt.Tool | QtCore.Qt.WindowTitleHint |
                         QtCore.Qt.WindowCloseButtonHint | QtCore.Qt.WindowStaysOnTopHint)
        from app_version import TITLE
        self.setWindowTitle(TITLE + ' - Settings')
        self.setModal(False)
        self.setAttribute(QtCore.Qt.WA_QuitOnClose, False)
        self.placed = False

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.hide()
        elif event.modifiers() & QtCore.Qt.ControlModifier and event.key() == QtCore.Qt.Key_S:
            self.parentWidget().save_config()
        elif event.modifiers() & QtCore.Qt.ControlModifier and event.key() == QtCore.Qt.Key_L:
            self.parentWidget().load_config()
        else:
            super().keyPressEvent(event)


class SingleInstance(QtCore.QObject):
    """A second desktop launch restores the first window using a local pipe."""
    reopen = QtCore.pyqtSignal()
    command = QtCore.pyqtSignal(str)

    def __init__(self, identity, parent=None):
        super().__init__(parent)
        self.name = 'pool-aim-' + hashlib.sha256(str(identity).casefold().encode()).hexdigest()[:24]
        self.server = QtNetwork.QLocalServer(self)
        self.server.setSocketOptions(QtNetwork.QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self._connected)
        self.commands=QtNetwork.QLocalServer(self)
        self.commands.setSocketOptions(QtNetwork.QLocalServer.UserAccessOption)
        self.commands.newConnection.connect(self._command_connected)

    def acquire(self,command='show'):
        self.launch_command=command
        if self._notify_running():
            return False
        if self.server.listen(self.name):
            self.commands.listen(self.name+'-commands')
            return True
        # A simultaneous launch may have acquired the name during our check.
        if self._notify_running():
            return False
        raise RuntimeError('Unable to open the local app window connection: ' + self.server.errorString())

    def _notify_running(self):
        socket = QtNetwork.QLocalSocket()
        channel=self.name if self.launch_command=='show' else self.name+'-commands'
        socket.connectToServer(channel)
        if not socket.waitForConnected(500):
            return False
        if self.launch_command!='show':
            socket.write((self.launch_command+'\n').encode('utf-8'))
            socket.waitForBytesWritten(500)
            deadline=time.monotonic()+5.
            # The write wait may already have buffered the reply. Do not wait
            # for a second readyRead notification or resend a delivered action.
            while not socket.canReadLine():
                remaining=deadline-time.monotonic()
                if remaining<=0:break
                if not socket.waitForReadyRead(max(1,int(remaining*1000))):break
            if not socket.canReadLine() or bytes(socket.readLine())!=b'ok\n':
                socket.disconnectFromServer()
                raise RuntimeError('Command acknowledgement unavailable; the request may still have been received. No retry was sent.')
        socket.disconnectFromServer()
        return True

    def _connected(self):
        while self.server.hasPendingConnections():
            socket=self.server.nextPendingConnection()
            socket.close();socket.deleteLater();self.reopen.emit()

    def _command_connected(self):
        while self.commands.hasPendingConnections():
            socket=self.commands.nextPendingConnection()
            if not socket.canReadLine():socket.waitForReadyRead(200)
            if socket.canReadLine() and socket.bytesAvailable()<=1024:
                command=bytes(socket.readLine()).decode('utf-8',errors='replace').strip()
                if command in ('record-shot','stop-recording','diagnostics','stop-practice','lucky-check-only','play-lucky-shot','align-scan',
                               'current-match:ordinary','current-match:called-eight',
                               'next-match:ordinary','next-match:called-eight') or command.startswith(('practice:','practice-batch:','city-session:','background-practice:')):
                    # Receipt is acknowledged before a slot starts expensive
                    # capture/planning work. Otherwise the sender can report
                    # failure even though the command already took effect.
                    socket.write(b'ok\n');socket.waitForBytesWritten(500)
                    self.command.emit(command)
            socket.close();socket.deleteLater()
