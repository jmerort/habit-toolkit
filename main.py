"""Entry point of habit-toolkit: chooses which interface to open.

    python main.py              → graphical interface (gui.py)
    python main.py --terminal   → terminal menu (terminal.py)
    python main.py --demo       → either of them, on made-up data instead of yours

If PySide6 is not installed, it says so and opens the terminal.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

APP_FOLDER = Path(__file__).resolve().parent
DEMO_FOLDER = APP_FOLDER / "demo-data"


def use_demo_data() -> None:
    """Point storage at demo-data/, creating it the first time.

    It must run before anything imports storage, which reads the variable on import.
    """
    if not (DEMO_FOLDER / "log.db").exists():
        subprocess.run([sys.executable, str(APP_FOLDER / "demo" / "make_demo.py"), str(DEMO_FOLDER)],
                       check=True)
    os.environ["HABIT_TOOLKIT_DATA"] = str(DEMO_FOLDER)
    print(f"Using made-up data in {DEMO_FOLDER} (python demo/make_demo.py resets it).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily habit log.")
    parser.add_argument("-t", "--terminal", action="store_true", help="use the terminal menu")
    parser.add_argument("--demo", action="store_true",
                        help="open on made-up data (demo-data/), leaving yours untouched")
    args = parser.parse_args()

    if args.demo:
        use_demo_data()

    if not args.terminal:
        try:
            import gui
        except ImportError as e:
            print(f"Cannot open the graphical interface ({e}).")
            print("Install PySide6 (pip install PySide6) or use --terminal. Opening the terminal...\n")
        else:
            gui.run()
            return

    import terminal
    terminal.run()


if __name__ == "__main__":
    main()
