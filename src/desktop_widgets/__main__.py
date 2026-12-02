"""Run with python -m desktop_widgets."""

import argparse
import os
from pathlib import Path

from . import __version__


def default_data_dir():
    """Keep checkout data in place; installed wheels use a writable user directory."""
    root = Path(__file__).resolve().parents[2]
    if (root / "pyproject.toml").is_file() and (root / "src" / "desktop_widgets").is_dir():
        return root / ".local-data"
    if os.name == "nt":
        return (
            Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
            / "DesktopWidgets"
        )
    return (
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "desktop-widgets"
    )


def main():
    parser = argparse.ArgumentParser(description="桌面组件：待办、便签和 Outlook 日程")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    parser.add_argument("--background", action="store_true", help="启动时只显示组件及托盘")
    args = parser.parse_args()
    from .ui import run

    return run(args.data_dir.resolve(), args.background)


if __name__ == "__main__":
    raise SystemExit(main())
