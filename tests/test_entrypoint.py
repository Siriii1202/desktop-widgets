from pathlib import Path

import desktop_widgets.__main__ as entry


def test_checkout_keeps_existing_data_location():
    assert entry.default_data_dir() == Path(entry.__file__).resolve().parents[2] / ".local-data"


def test_installed_package_uses_user_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(
        entry, "__file__", str(tmp_path / "site-packages/desktop_widgets/__main__.py")
    )
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    result = entry.default_data_dir()
    assert "site-packages" not in result.parts
    assert result == (
        tmp_path / "local/DesktopWidgets"
        if entry.os.name == "nt"
        else tmp_path / "xdg/desktop-widgets"
    )
