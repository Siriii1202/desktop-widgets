"""Local activation channel, scoped to the same directory as the data lock."""

import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QAbstractSocket, QLocalServer, QLocalSocket


def server_name(data_dir: Path) -> str:
    identity = os.path.normcase(str(data_dir.resolve())).encode("utf-8")
    return "desktop-widgets-" + hashlib.sha256(identity).hexdigest()[:32]


def activate_existing(data_dir: Path, timeout=3000) -> bool:
    socket = QLocalSocket()
    try:
        socket.connectToServer(server_name(data_dir))
        if not socket.waitForConnected(timeout):
            return False
        socket.write(b"show-manager\n")
        socket.flush()
        if not socket.bytesAvailable() and not socket.waitForReadyRead(timeout):
            return False
        return bytes(socket.readAll()) == b"ok\n"
    finally:
        socket.abort()


class ActivationServer(QObject):
    requested = Signal()

    def __init__(self, data_dir: Path, parent=None):
        super().__init__(parent)
        self.name = server_name(data_dir)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.connections = set()
        self.server.newConnection.connect(self.accept)

    def listen(self):
        # Only the owner of application.lock may clear an abandoned endpoint.
        QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):
            if self.server.serverError() == QAbstractSocket.SocketError.SocketAccessError:
                raise PermissionError(self.server.errorString())
            raise OSError(self.server.errorString())

    def accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            self.connections.add(socket)
            socket.readyRead.connect(lambda s=socket: self.receive(s))
            socket.disconnected.connect(lambda s=socket: self.release(s))
            if socket.bytesAvailable():
                self.receive(socket)

    def receive(self, socket):
        if socket.canReadLine():
            if bytes(socket.readLine(64)) == b"show-manager\n":
                self.requested.emit()
                socket.write(b"ok\n")
                socket.flush()
            socket.disconnectFromServer()

    def release(self, socket):
        self.connections.discard(socket)
        socket.deleteLater()

    def close(self):
        for socket in tuple(self.connections):
            socket.abort()
        self.server.close()
