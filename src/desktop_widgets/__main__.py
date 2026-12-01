"""Run with python -m desktop_widgets."""

import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="桌面组件：待办、便签和 Outlook 日程")
    parser.add_argument(
        "--data-dir", type=Path, default=Path(__file__).resolve().parents[2] / ".local-data"
    )
    parser.add_argument("--background", action="store_true", help="启动时只显示组件及托盘")
    args = parser.parse_args()
    from .ui import run

    return run(args.data_dir.resolve(), args.background)


if __name__ == "__main__":
    raise SystemExit(main())
