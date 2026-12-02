"""Exercise the activation handshake across two real processes."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from desktop_widgets.instance import ActivationServer, activate_existing, server_name


@pytest.mark.skipif(
    os.environ.get("DESKTOP_WIDGETS_TEST_NO_IPC") == "1",
    reason="Runner explicitly disables IPC because local named pipes are denied",
)
def test_second_process_activates_existing_instance(tmp_path):
    app = QApplication.instance() or QApplication([])
    server = ActivationServer(tmp_path)
    calls = []
    server.requested.connect(lambda: calls.append(True))
    try:
        server.listen()
    except PermissionError as exc:
        pytest.skip(f"Execution environment denied local IPC: {exc}")
    code = (
        "import sys; from pathlib import Path; "
        "from PySide6.QtCore import QCoreApplication; "
        "from desktop_widgets.instance import activate_existing; "
        "app = QCoreApplication([]); "
        "sys.exit(0 if activate_existing(Path(sys.argv[1])) else 1)"
    )
    # Use the same source checkout, including when the package is not installed.
    from desktop_widgets import instance

    env = dict(os.environ, PYTHONPATH=str(Path(instance.__file__).parents[1]))
    process = subprocess.Popen([sys.executable, "-X", "utf8", "-c", code, str(tmp_path)], env=env)
    try:
        deadline = time.monotonic() + 10
        while process.poll() is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert process.poll() == 0
        assert calls == [True]
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        server.close()


def test_missing_instance_and_separate_data_directories(tmp_path):
    app = QApplication.instance() or QApplication([])
    assert app
    assert not activate_existing(tmp_path, timeout=50)
    assert server_name(tmp_path) == server_name(tmp_path / "child" / "..")
    assert server_name(tmp_path) != server_name(tmp_path / "other")
