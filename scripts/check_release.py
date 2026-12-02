"""Check publishable Git files/history and release archives without printing secrets."""

import argparse
import re
import subprocess
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_PARTS = {".local-data", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
PRIVATE_NAMES = {"state.json", "state.backup.json", "tokens.bin", "application.lock", "hosts.yml"}
TOKEN = re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})")
CALENDAR = re.compile(r"https://outlook\.(?:live|office365|office)\.com/owa/calendar/[^\s\"\'<>]+")


def check(name, content):
    path = Path(name.replace("\\", "/"))
    if PRIVATE_PARTS.intersection(path.parts) or path.name in PRIVATE_NAMES:
        raise ValueError(f"Private file included: {name}")
    if path.name.startswith(".env") and path.name != ".env.example":
        raise ValueError(f"Environment file included: {name}")
    if path.suffix.lower() in {".lnk", ".log", ".bin"}:
        raise ValueError(f"Local/generated file included: {name}")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return
    if TOKEN.search(text):
        raise ValueError(f"Possible credential in {name}")
    for match in CALENDAR.finditer(text):
        if not any(marker in match.group() for marker in ("/test/", "/example/", "/sample/")):
            raise ValueError(f"Private calendar link in {name}")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--dist-dir", type=Path)
    args = parser.parse_args()
    paths = git("ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")
    count = 0
    for name in sorted(set(paths) - {""}):
        path = ROOT / name
        if path.is_file():
            check(name, path.read_bytes())
            count += 1
    revisions = git("rev-list", "--all").decode().splitlines() if args.history else []
    for revision in revisions:
        names = git("ls-tree", "-r", "--name-only", "-z", revision).decode().split("\0")
        for name in filter(None, names):
            check(name, git("show", f"{revision}:{name}"))
    archives = []
    if args.dist_dir:
        archives = sorted(args.dist_dir.glob("*.whl")) + sorted(args.dist_dir.glob("*.tar.gz"))
        if not archives:
            raise ValueError("No release archives found")
        for archive in archives:
            if archive.suffix == ".whl":
                with zipfile.ZipFile(archive) as handle:
                    for name in handle.namelist():
                        if not name.endswith("/"):
                            check(name, handle.read(name))
            else:
                with tarfile.open(archive) as handle:
                    for item in handle.getmembers():
                        if item.isfile():
                            check(item.name, handle.extractfile(item).read())
    print(
        f"Release content checked: {count} files, "
        f"{len(revisions)} commits, {len(archives)} archives"
    )


if __name__ == "__main__":
    main()
