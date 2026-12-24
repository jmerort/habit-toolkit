"""Storage: the area settings (JSON) and the daily log (SQLite)."""

import json
import os
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from model import (
    ACTIVE, REVIEW_DAYS, Area, AreaReview, Evaluation, Habit, Records, Tactic,
    day_range, evaluate, format_days, monday_of, parse_days, review,
)

APP_FOLDER = Path(__file__).resolve().parent
DATA_ENV = "HABIT_TOOLKIT_DATA"
DATA_FILES = ("config.json", "log.db")


def _move_old_data(folder: Path) -> None:
    """Older versions kept the data next to the code: move it to the data folder once."""
    for name in DATA_FILES:
        old, new = APP_FOLDER / name, folder / name
        if old.exists() and not new.exists():
            shutil.move(old, new)
            print(f"Moved {old} to {new}")


def data_folder() -> Path:
    """Where config.json and log.db live.

    $HABIT_TOOLKIT_DATA if set (e.g. a test or demo folder); otherwise
    $XDG_DATA_HOME/habit-toolkit, usually ~/.local/share/habit-toolkit.
    """
    custom = os.environ.get(DATA_ENV)
    if custom:
        folder = Path(custom).expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    folder = Path(os.environ.get("XDG_DATA_HOME") or "~/.local/share").expanduser() / "habit-toolkit"
    folder.mkdir(parents=True, exist_ok=True)
    _move_old_data(folder)
    return folder


FOLDER = data_folder()
CONFIG_PATH = FOLDER / "config.json"
DB_PATH = FOLDER / "log.db"


def _days_from(data: dict) -> frozenset[int] | None:
    return parse_days(data["days"]) if "days" in data else None


def load_areas(path: Path = CONFIG_PATH) -> list[Area]:
    """The saved areas; none if nothing has been set up yet."""
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        Area(a["name"], [Habit(h["name"], h.get("weight", 1.0), h.get("times_per_week"), _days_from(h))
                         for h in a["habits"]], _days_from(a))
        for a in data["areas"]
    ]


def _habit_to_dict(h: Habit) -> dict:
    data = {"name": h.name, "weight": h.weight}
    if h.times_per_week is not None:
        data["times_per_week"] = h.times_per_week
    if h.days is not None:
        data["days"] = format_days(h.days)
    return data


def _area_to_dict(a: Area) -> dict:
    data = {"name": a.name}
    if a.days is not None:
        data["days"] = format_days(a.days)
    data["habits"] = [_habit_to_dict(h) for h in a.habits]
    return data


def save_areas(areas: list[Area], path: Path = CONFIG_PATH) -> None:
    data = {"areas": [_area_to_dict(a) for a in areas]}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class Log:
    """Habits done and notes for each day, plus the tactics."""

    def __init__(self, path: Path = DB_PATH):
        self.con = sqlite3.connect(path)
        self.con.executescript(
            """
            CREATE TABLE IF NOT EXISTS habit_log (
                date  TEXT    NOT NULL,
                area  TEXT    NOT NULL,
                habit TEXT    NOT NULL,
                done  INTEGER NOT NULL,
                PRIMARY KEY (date, area, habit)
            );
            CREATE TABLE IF NOT EXISTS notes (
                date TEXT NOT NULL,
                area TEXT NOT NULL,
                text TEXT NOT NULL,
                PRIMARY KEY (date, area)
            );
            CREATE TABLE IF NOT EXISTS days_off (
                date TEXT NOT NULL,
                area TEXT NOT NULL,
                PRIMARY KEY (date, area)
            );
            CREATE TABLE IF NOT EXISTS tactics (
                id           INTEGER PRIMARY KEY,
                area         TEXT NOT NULL,
                text         TEXT NOT NULL,
                start        TEXT NOT NULL,
                status       TEXT NOT NULL,
                score_before REAL,
                score_during REAL
            );
            CREATE TABLE IF NOT EXISTS tactic_days (
                tactic INTEGER NOT NULL,
                date   TEXT    NOT NULL,
                used   INTEGER NOT NULL,
                PRIMARY KEY (tactic, date)
            );
            """
        )

    def close(self) -> None:
        self.con.close()

    # --- Habits ---

    def save_habit(self, day: date, area: str, habit: str, done: bool) -> None:
        """Save the answer; if the day was marked as off, it no longer is."""
        with self.con:
            self.con.execute("DELETE FROM days_off WHERE date = ? AND area = ?",
                             (day.isoformat(), area))
            self.con.execute(
                """INSERT INTO habit_log VALUES (?, ?, ?, ?)
                   ON CONFLICT (date, area, habit) DO UPDATE SET done = excluded.done""",
                (day.isoformat(), area, habit, int(done)),
            )

    def clear_habit(self, day: date, area: str, habit: str) -> None:
        """Leave the habit unanswered that day."""
        with self.con:
            self.con.execute("DELETE FROM habit_log WHERE date = ? AND area = ? AND habit = ?",
                             (day.isoformat(), area, habit))

    def habits_on(self, day: date, area: str) -> dict[str, bool]:
        rows = self.con.execute(
            "SELECT habit, done FROM habit_log WHERE date = ? AND area = ?",
            (day.isoformat(), area),
        )
        return {habit: bool(done) for habit, done in rows}

    def habits_between(self, first: date, last: date) -> Records:
        """All habits logged between two dates (inclusive), by (date, area)."""
        result: Records = {}
        rows = self.con.execute(
            "SELECT date, area, habit, done FROM habit_log WHERE date BETWEEN ? AND ?",
            (first.isoformat(), last.isoformat()),
        )
        for day, area, habit, done in rows:
            result.setdefault((date.fromisoformat(day), area), {})[habit] = bool(done)
        return result

    def week_until(self, day: date) -> Records:
        """Records from that week's Monday until `day`: what is needed to score the day."""
        return self.habits_between(monday_of(day), day)

    def delete_day(self, day: date) -> None:
        """Forget everything logged that day: answers, notes, days off and tactic uses."""
        with self.con:
            for table in ("habit_log", "notes", "days_off", "tactic_days"):
                self.con.execute(f"DELETE FROM {table} WHERE date = ?", (day.isoformat(),))

    # --- Days off (holidays...) ---

    def mark_off(self, day: date, area: str) -> None:
        """Mark that the area was not due that day, and delete any answers it had."""
        key = (day.isoformat(), area)
        with self.con:
            self.con.execute("DELETE FROM habit_log WHERE date = ? AND area = ?", key)
            self.con.execute(
                """DELETE FROM tactic_days WHERE date = ?
                   AND tactic IN (SELECT id FROM tactics WHERE area = ?)""", key)
            self.con.execute("INSERT OR IGNORE INTO days_off VALUES (?, ?)", key)

    def is_off(self, day: date, area: str) -> bool:
        return (day, area) in self.off_between(day, day)

    def off_between(self, first: date, last: date) -> set[tuple[date, str]]:
        rows = self.con.execute(
            "SELECT date, area FROM days_off WHERE date BETWEEN ? AND ?",
            (first.isoformat(), last.isoformat()),
        )
        return {(date.fromisoformat(d), a) for d, a in rows}

    # --- Notes ---

    def save_note(self, day: date, area: str, text: str) -> None:
        """Save the area's note for that day; an empty text deletes it."""
        with self.con:
            if text.strip():
                self.con.execute(
                    """INSERT INTO notes VALUES (?, ?, ?)
                       ON CONFLICT (date, area) DO UPDATE SET text = excluded.text""",
                    (day.isoformat(), area, text.strip()),
                )
            else:
                self.con.execute(
                    "DELETE FROM notes WHERE date = ? AND area = ?", (day.isoformat(), area)
                )

    def note(self, day: date, area: str) -> str | None:
        row = self.con.execute(
            "SELECT text FROM notes WHERE date = ? AND area = ?", (day.isoformat(), area)
        ).fetchone()
        return row[0] if row else None

    def notes_between(self, first: date, last: date) -> list[tuple[date, str, str]]:
        rows = self.con.execute(
            "SELECT date, area, text FROM notes WHERE date BETWEEN ? AND ? ORDER BY date, area",
            (first.isoformat(), last.isoformat()),
        )
        return [(date.fromisoformat(d), a, t) for d, a, t in rows]

    # --- Review ---

    def review_week(self, areas: list[Area], today: date) -> tuple[list[date], list[AreaReview]]:
        """The 7 full days before today and the analysis of each area, from worst to best."""
        days = day_range(today - timedelta(days=REVIEW_DAYS), today - timedelta(days=1))
        records = self.habits_between(monday_of(days[0]), days[-1])
        return days, review(areas, days, records, self.notes_between(days[0], days[-1]))

    # --- Tactics ---

    def tactics(self, status: str) -> list[Tactic]:
        rows = self.con.execute(
            """SELECT id, area, text, start, status, score_before, score_during FROM tactics
               WHERE status = ? ORDER BY area, start""", (status,))
        return [Tactic(id_, area, text, date.fromisoformat(start), st, before, during)
                for id_, area, text, start, st, before, during in rows]

    def active_tactic(self) -> Tactic | None:
        return next(iter(self.tactics(ACTIVE)), None)

    def create_tactic(self, area: str, text: str, start: date) -> None:
        """Start trying out a tactic. To retry a saved one, an identical one is created:
        that way, cancelling the trial does not lose the saved one."""
        if not text.strip():
            raise ValueError("Write the tactic.")
        if self.active_tactic():
            raise ValueError("There is already a tactic on trial.")
        with self.con:
            self.con.execute("INSERT INTO tactics (area, text, start, status) VALUES (?, ?, ?, ?)",
                             (area, text.strip(), start.isoformat(), ACTIVE))

    def file_tactic(self, tactic: Tactic, status: str, evaluation: Evaluation) -> None:
        """Move it to the repertoire or the archive, replacing the same tactic if already there."""
        repeated = [t for t in self.tactics(status)
                    if (t.area, t.text) == (tactic.area, tactic.text)]
        with self.con:
            for t in repeated:
                self._delete_tactic(t)
            self.con.execute("UPDATE tactics SET status = ?, score_before = ?, score_during = ? WHERE id = ?",
                             (status, evaluation.before, evaluation.during, tactic.id))

    def delete_tactic(self, tactic: Tactic) -> None:
        with self.con:
            self._delete_tactic(tactic)

    def _delete_tactic(self, tactic: Tactic) -> None:
        self.con.execute("DELETE FROM tactic_days WHERE tactic = ?", (tactic.id,))
        self.con.execute("DELETE FROM tactics WHERE id = ?", (tactic.id,))

    def save_use(self, tactic: Tactic, day: date, used: bool) -> None:
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO tactic_days VALUES (?, ?, ?)",
                             (tactic.id, day.isoformat(), int(used)))

    def clear_use(self, tactic: Tactic, day: date) -> None:
        """Leave unanswered whether the tactic was used that day."""
        with self.con:
            self.con.execute("DELETE FROM tactic_days WHERE tactic = ? AND date = ?",
                             (tactic.id, day.isoformat()))

    def uses(self, tactic: Tactic) -> dict[date, bool]:
        rows = self.con.execute("SELECT date, used FROM tactic_days WHERE tactic = ?", (tactic.id,))
        return {date.fromisoformat(d): bool(u) for d, u in rows}

    def unanswered_days(self, tactic: Tactic, area: Area) -> list[date]:
        """Trial days when the area was due and it is not known whether the tactic was used."""
        uses = self.uses(tactic)
        return [d for d in tactic.days
                if tactic.is_due(area, d) and d not in uses and not self.is_off(d, area.name)]

    def evaluate_tactic(self, tactic: Tactic, area: Area) -> Evaluation:
        records = self.habits_between(monday_of(tactic.previous_days[0]), tactic.end)
        return evaluate(tactic, area, records, self.uses(tactic))
