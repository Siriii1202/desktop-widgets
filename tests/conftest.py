"""Keep one Qt application alive across IPC and widget tests."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session", autouse=True)
def qt_application():
    # Qt application destruction/recreation in one process is unsupported.
    # Keep a strong reference even between modules and IPC test functions.
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    yield application
