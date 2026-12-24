"""Create a folder of made-up data, for screenshots and for trying out changes.

    python demo/make_demo.py                 → creates demo-data/ (replacing it)
    python demo/make_demo.py some/folder     → creates it there instead

Then open the app on it:

    HABIT_TOOLKIT_DATA=demo-data python main.py

The log covers the last six weeks up to yesterday, so the review and the
tactics always look recent. Today is left empty, to be filled in on screen.
"""

import os
import random
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
folder = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "demo-data").resolve()

# Before importing storage, so it never touches the real data.
os.environ["HABIT_TOOLKIT_DATA"] = str(folder)
sys.path.insert(0, str(ROOT))

from model import ARCHIVE, REPERTOIRE, Area, Habit, day_range, parse_days  # noqa: E402
from storage import CONFIG_PATH, DB_PATH, Log, save_areas  # noqa: E402

WEEKS = 6

AREAS = [
    Area("Sleep", [Habit("In bed by 23:00", 1), Habit("Up by 7:30", 2)]),
    Area("Food", [Habit("Cook breakfast", 1), Habit("Home-cooked lunch", 1),
                  Habit("No snacks after dinner", 1)]),
    Area("Exercise", [Habit("Stretch for 10 minutes", 1), Habit("Run", 1, times_per_week=2),
                      Habit("Gym", 1, times_per_week=2)]),
    Area("Focus", [Habit("Plan the day", 1), Habit("90-minute deep work block", 2)],
         parse_days("Mon-Fri")),
    Area("Learning", [Habit("Read 20 pages", 1),
                      Habit("Practise Spanish (15 min)", 1, days=parse_days("Mon-Fri")),
                      Habit("Practise Spanish (45 min)", 1, days=parse_days("Sat-Sun"))]),
    Area("Screens", [Habit("No phone in bed", 1), Habit("No social media before noon", 1)]),
    Area("Home", [Habit("Do at least one chore", 1)]),
]

# How likely each habit is to be done on an ordinary day.
CHANCE = {
    "In bed by 23:00": 0.45, "Up by 7:30": 0.5,
    "Cook breakfast": 0.8, "Home-cooked lunch": 0.75, "No snacks after dinner": 0.6,
    "Stretch for 10 minutes": 0.7, "Run": 0.45, "Gym": 0.4,
    "Plan the day": 0.85, "90-minute deep work block": 0.65,
    "Read 20 pages": 0.6, "Practise Spanish (15 min)": 0.7, "Practise Spanish (45 min)": 0.5,
    "No phone in bed": 0.4, "No social media before noon": 0.55,
    "Do at least one chore": 0.85,
}

NOTES = {
    "Sleep": ["Watched one episode too many.", "Late dinner with friends.",
              "Couldn't fall asleep, too much coffee in the afternoon.",
              "Snoozed the alarm three times."],
    "Food": ["Long meeting, grabbed a sandwich.", "Nothing in the fridge.",
             "Bored in the evening, ate crisps."],
    "Exercise": ["Rainy all day.", "Sore legs from Saturday.", "Gym was packed, went home."],
    "Focus": ["Too many interruptions on Slack.", "Started with email and never stopped.",
              "Tired after a bad night."],
    "Learning": ["Busy evening, skipped it.", "Fell asleep after two pages."],
    "Screens": ["Checked the news first thing.", "Phone was on the nightstand again."],
    "Home": ["Guests over, no time."],
}

TACTICS = [
    # (area, text, days before today it started, what to do with it, boost while on trial)
    ("Screens", "Leave the phone charging in the hall", 30, ARCHIVE, 0.0),
    ("Sleep", "Alarm at 22:30 to start winding down", 20, REPERTOIRE, 0.25),
    ("Focus", "Close Slack during the deep work block", 3, None, 0.25),
]


def main() -> None:
    random.seed(7)
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)

    save_areas(AREAS, CONFIG_PATH)
    log = Log(DB_PATH)
    today = date.today()
    days = day_range(today - timedelta(weeks=WEEKS), today - timedelta(days=1))
    trials = [(area, today - timedelta(days=ago), boost) for area, _, ago, _, boost in TACTICS]

    # A public holiday: Focus is not due that day.
    holiday = next(d for d in reversed(days[:-7]) if d.weekday() < 5)

    for day in days:
        for area in AREAS:
            if area.name == "Focus" and day == holiday:
                log.mark_off(day, area.name)
                continue
            boost = sum(b for a, start, b in trials
                        if a == area.name and start <= day < start + timedelta(days=7))
            # Things get slowly better over the weeks, as tactics would have it.
            trend = 0.15 * days.index(day) / len(days)
            missed = False
            for habit in area.due_habits(day, log.week_until(day)):
                done = random.random() < min(0.97, CHANCE[habit.name] + trend + boost)
                log.save_habit(day, area.name, habit.name, done)
                missed |= not done
            if missed and random.random() < 0.3:
                log.save_note(day, area.name, random.choice(NOTES[area.name]))

    for area_name, text, ago, status, _ in TACTICS:
        start = today - timedelta(days=ago)
        log.create_tactic(area_name, text, start)
        tactic = log.active_tactic()
        area = next(a for a in AREAS if a.name == area_name)
        for day in tactic.days:
            if day < today and area.is_due(day):
                log.save_use(tactic, day, random.random() < 0.8)
        if status:
            log.file_tactic(tactic, status, log.evaluate_tactic(tactic, area))

    log.close()
    print(f"Demo data written to {folder}")


if __name__ == "__main__":
    main()
