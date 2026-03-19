from __future__ import annotations

import subprocess
import sys


def _run(cmd: list[str]) -> None:
    print(f"$ {' '.join(cmd)}")
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if completed.stdout:
        print(completed.stdout, end="" if completed.stdout.endswith("\n") else "\n")
    if completed.stderr:
        print(completed.stderr, end="" if completed.stderr.endswith("\n") else "\n")
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def main() -> None:
    commands = [
        [sys.executable, "-m", "scripts.run_backtest", "--dataset", "full"],
        [sys.executable, "-m", "scripts.run_backtest", "--dataset", "full", "--spread_add_pips", "0.5"],
        [sys.executable, "-m", "scripts.run_backtest", "--dataset", "full", "--spread_add_pips", "1.0"],
        [sys.executable, "-m", "scripts.run_backtest", "--dataset", "full", "--spread_add_pips", "1.5"],
        [sys.executable, "-m", "scripts.run_backtest", "--dataset", "full", "--spread_add_pips", "2.0"],
    ]
    for command in commands:
        _run(command)



if __name__ == "__main__":
    main()
