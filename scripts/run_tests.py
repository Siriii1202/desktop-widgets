"""Run GUI cases in isolated processes so native Qt state cannot leak between cases."""

import subprocess
import sys


def main():
    command = [sys.executable, "-m", "pytest"]
    collection = subprocess.run(
        [*command, "tests/test_ui.py", "--collect-only", "-q"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    cases = [
        line.strip()
        for line in collection.stdout.splitlines()
        if line.startswith("tests/test_ui.py::")
    ]
    if not cases:
        raise RuntimeError("No GUI tests collected")
    subprocess.run([*command, "--ignore=tests/test_ui.py", "-q"], check=True)
    for case in cases:
        print(f"Isolated GUI test: {case}", flush=True)
        subprocess.run([*command, case, "-q"], check=True)
    print(f"All non-GUI tests and {len(cases)} isolated GUI cases passed.")


if __name__ == "__main__":
    main()
