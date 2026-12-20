"""Entry point of habit-toolkit: chooses which interface to open.

    python main.py              → graphical interface (gui.py)
    python main.py --terminal   → terminal menu (terminal.py)

If PySide6 is not installed, it says so and opens the terminal.
"""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily habit log.")
    parser.add_argument("-t", "--terminal", action="store_true", help="use the terminal menu")
    args = parser.parse_args()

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
