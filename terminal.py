"""Terminal interface of habit-toolkit (opened with `python main.py --terminal`).

It only asks and shows: the logic is in model.py and the data in storage.py.
"""

import calendar
from datetime import date, timedelta

from model import (
    ARCHIVE, MONTHS, REPERTOIRE, TRIAL_DAYS, WEEKDAYS, Area, AreaReview, Tactic,
    format_days, mean_score, monday_of, parse_days, short_date, weekly_progress,
)
from storage import Log, load_areas, save_areas


# --- Input helpers ---

def ask_yes_no(question: str, current: bool | None = None) -> bool:
    if current is None:
        options = "[y/n]"
    else:
        options = "[Y/n]" if current else "[y/N]"
    while True:
        r = input(f"  {question} {options}: ").strip().lower()
        if not r and current is not None:
            return current
        if r in ("y", "yes"):
            return True
        if r in ("n", "no"):
            return False
        print("  Answer y or n.")


def ask_date() -> date:
    while True:
        r = input("Date (Enter = today, \"yesterday\" or YYYY-MM-DD): ").strip().lower()
        if not r:
            return date.today()
        if r == "yesterday":
            return date.today() - timedelta(days=1)
        try:
            return date.fromisoformat(r)
        except ValueError:
            print("Invalid date.")


def ask_month() -> tuple[int, int]:
    today = date.today()
    while True:
        r = input("Month (Enter = this month, or YYYY-MM): ").strip()
        if not r:
            return today.year, today.month
        try:
            year, month = (int(x) for x in r.split("-"))
            if 1 <= month <= 12:
                return year, month
        except ValueError:
            pass
        print("Invalid month.")


def choose(title: str, options: list[str]) -> int | None:
    """Show a numbered list and return the chosen index, or None if cancelled."""
    if not options:
        print("There is nothing to choose from.")
        return None
    print(title)
    for i, o in enumerate(options, 1):
        print(f"  {i} - {o}")
    r = input("Number (Enter = cancel): ").strip()
    if r.isdigit() and 1 <= int(r) <= len(options):
        return int(r) - 1
    return None


# --- 1. Fill in habits ---

def fill_in(areas: list[Area], log: Log) -> None:
    if not any(a.habits for a in areas):
        print("You have no habits yet: add them in Settings.")
        return
    day = ask_date()
    print(f"\nHabits for {short_date(day)} {day.year}")
    tactic = log.active_tactic()
    for area in areas:
        records = log.week_until(day)
        habits = area.due_habits(day, records)
        tactic_due = tactic is not None and tactic.is_due(area, day)
        if not habits and not tactic_due:
            continue
        print(f"\n{area.name}")
        if area.days and not ask_yes_no("Is it due this day?", not log.is_off(day, area.name)):
            log.mark_off(day, area.name)
            continue
        previous = log.habits_on(day, area.name)
        for habit in habits:
            progress = weekly_progress(area, habit, day, records)
            question = f"{habit.name} ({progress})" if progress else habit.name
            done = ask_yes_no(question, previous.get(habit.name))
            log.save_habit(day, area.name, habit.name, done)
        if tactic_due:
            used = ask_yes_no(f"Did you use your tactic? “{tactic.text}”",
                              log.uses(tactic).get(day))
            log.save_use(tactic, day, used)

        print(f"  → Score: {format_pct(area.score(day, log.week_until(day)))}")

        note = log.note(day, area.name)
        if note:
            print(f"  Current note: {note}")
            text = input("  Note (Enter = keep, \"-\" = delete): ").strip()
            if text == "-":
                log.save_note(day, area.name, "")
            elif text:
                log.save_note(day, area.name, text)
        else:
            text = input("  Note about what happened (Enter = none): ").strip()
            if text:
                log.save_note(day, area.name, text)
    print("\nSaved.")


# --- 2. View the month ---

def format_pct(s: float | None) -> str:
    return "—" if s is None else f"{round(s * 100)}%"


def symbol(s: float | None) -> str:
    if s is None:
        return "·"
    if s == 0:
        return "○"
    if s < 0.5:
        return "░"
    if s < 1:
        return "▓"
    return "█"


def view_month(areas: list[Area], log: Log) -> None:
    year, month = ask_month()
    n_days = calendar.monthrange(year, month)[1]
    days = [date(year, month, d) for d in range(1, n_days + 1)]
    records = log.habits_between(monday_of(days[0]), days[-1])

    # Score of each area on each day.
    table = {
        a.name: [a.score(d, records) for d in days] for a in areas
    }
    table["TOTAL"] = [mean_score([table[a.name][i] for a in areas]) for i in range(n_days)]

    off = log.off_between(days[0], days[-1])
    not_due = {(d, a.name) for a in areas for d in days if not a.is_due(d)} | off

    width = max(len(n) for n in table) + 2
    print(f"\n{MONTHS[month - 1]} {year}\n")
    print(" " * width + "".join(f"{d.day:>3}" for d in days) + "    Mean")
    print(" " * width + "".join(f"{WEEKDAYS[d.weekday()][0]:>3}" for d in days))
    for name, scores in table.items():
        if name == "TOTAL":
            print(" " * width + "─" * (3 * n_days))
        cells = "".join(
            f"{' ' if s is None and (d, name) in not_due else symbol(s):>3}"
            for d, s in zip(days, scores))
        print(f"{name:<{width}}{cells}   {format_pct(mean_score(scores)):>5}")
    print("\nKey: █ 100%   ▓ 50–99%   ░ 1–49%   ○ 0%   · not logged   (empty) not due")

    notes = log.notes_between(days[0], days[-1])
    if notes:
        print("\nNotes:")
        for day, area, text in notes:
            print(f"  {short_date(day)} [{area}] {text}")


# --- 3. Review ---

def review(areas: list[Area], log: Log) -> None:
    tactic = log.active_tactic()
    if tactic and not _follow_up(tactic, areas, log):
        return

    days, reviews = log.review_week(areas, date.today())
    print(f"\nYour last 7 days ({short_date(days[0])} – {short_date(days[-1])})")
    for title, group in (
        ("Where you can improve (worst to best)",
         [r for r in reviews if r.mean is not None and not r.going_well]),
        ("Going well", [r for r in reversed(reviews) if r.going_well]),
        ("No data", [r for r in reviews if r.mean is None]),
    ):
        if group:
            print(f"\n{title}:")
            for r in group:
                _show_review(r)

    while True:
        print("\nReview:")
        print("  1 - Create a tactic")
        print("  2 - Repertoire")
        print("  3 - Archive (didn't work)")
        print("  4 - Cancel the tactic on trial")
        print("  5 - Back")
        op = input("Option: ").strip()
        if op == "1":
            if log.active_tactic():
                print("There is already a tactic on trial.")
                continue
            i = choose("Which area do you want to improve?",
                       [f"{r.area.name} ({format_pct(r.mean)})" for r in reviews])
            if i is None:
                continue
            text = input("Tactic, a concrete action (Enter = cancel): ").strip()
            if text:
                _start_tactic(reviews[i].area.name, text, log)
        elif op == "2":
            _view_saved("Repertoire", REPERTOIRE, areas, log)
        elif op == "3":
            _view_saved("Archive", ARCHIVE, areas, log)
        elif op == "4":
            tactic = log.active_tactic()
            if tactic is None:
                print("There is no tactic on trial.")
            elif ask_yes_no(f"Cancel “{tactic.text}”?"):
                log.delete_tactic(tactic)
        elif op == "5":
            return
        else:
            print("Invalid option.")


def _show_review(r: AreaReview) -> None:
    print(f"  {r.area.name}: {format_pct(r.mean)}")
    for habit, n in r.misses:
        print(f"    ✗ {habit}: {n} {'day' if n == 1 else 'days'}")
    for day, text in r.notes:
        print(f"    ✎ {short_date(day)} {text}")


def _start_tactic(area: str, text: str, log: Log) -> None:
    try:
        log.create_tactic(area, text, date.today() + timedelta(days=1))
    except ValueError as e:
        print(e)
        return
    print(f"You start tomorrow and try it out for {TRIAL_DAYS} days.")


def _follow_up(tactic: Tactic, areas: list[Area], log: Log) -> bool:
    """Show the progress of the tactic on trial or, if it is over, evaluate it.

    Returns False if the user leaves the decision for later.
    """
    print(f"\nTactic on trial [{tactic.area}]: {tactic.text}")
    area = next((a for a in areas if a.name == tactic.area), None)
    if area is None:
        print("Its area no longer exists, so it cannot be evaluated.")
        if ask_yes_no("Delete the tactic?"):
            log.delete_tactic(tactic)
        return True
    if not tactic.is_over(date.today()):
        print(f"From {short_date(tactic.start)} to {short_date(tactic.end)}"
              f" · days used so far: {sum(log.uses(tactic).values())}")
        return True

    for day in log.unanswered_days(tactic, area):
        log.save_use(tactic, day, ask_yes_no(f"{short_date(day)}: did you use the tactic?"))
    ev = log.evaluate_tactic(tactic, area)
    print(f"Used {ev.days_used} of {ev.days_answered} days")
    if not ev.used:
        print("You didn't use it, so there is no way to know whether it works.")
        options = [("Delete it", None)]
    else:
        print(f"{tactic.area}: {format_pct(ev.before)} → {format_pct(ev.during)}")
        if ev.effective is None:
            print("There are not enough records to compare the two weeks: you decide.")
            options = [("Add it to the repertoire", REPERTOIRE), ("Keep it in the archive", ARCHIVE)]
        elif ev.effective:
            print("It worked!")
            options = [("Add it to the repertoire", REPERTOIRE)]
        else:
            print("There was no clear improvement.")
            options = [("Keep it in the archive", ARCHIVE)]
        options.append(("Delete it", None))
    i = choose("What do you want to do with it?", [text for text, _ in options])
    if i is None:
        return False
    status = options[i][1]
    if status is None:
        log.delete_tactic(tactic)
    else:
        log.file_tactic(tactic, status, ev)
    return True


def _view_saved(title: str, status: str, areas: list[Area], log: Log) -> None:
    tactics = log.tactics(status)
    if not tactics:
        print(f"{title}: empty.")
        return
    i = choose(f"{title}:", [f"[{t.area}] {t.text} "
                             f"({format_pct(t.before)} → {format_pct(t.during)})" for t in tactics])
    if i is None:
        return
    j = choose(f"“{tactics[i].text}”", ["Try it again", "Delete it"])
    if j == 0:
        if any(a.name == tactics[i].area for a in areas):
            _start_tactic(tactics[i].area, tactics[i].text, log)
        else:
            print("Its area no longer exists.")
    elif j == 1:
        log.delete_tactic(tactics[i])


# --- 4. Settings ---

def settings(areas: list[Area]) -> None:
    while True:
        print("\nSettings:")
        print("  1 - View areas and habits")
        print("  2 - Add area")
        print("  3 - Add habit")
        print("  4 - Delete habit")
        print("  5 - Delete area")
        print("  6 - Back")
        op = input("Option: ").strip()
        try:
            if op == "1":
                for a in areas:
                    print(f"\n{a.name}" + (f" ({format_days(a.days)})" if a.days else ""))
                    for h in a.habits:
                        print(f"  - {h.name} ({h.frequency}, weight {h.weight:g}, {a.share(h)})")
                continue
            elif op == "2":
                name = input("Area name: ").strip()
                if not name or any(a.name == name for a in areas):
                    print("Empty name, or it already exists.")
                    continue
                areas.append(Area(name))
            elif op == "3":
                i = choose("In which area?", [a.name for a in areas])
                if i is None:
                    continue
                name = input("Habit name: ").strip()
                if not name:
                    continue
                weight = input("Weight (Enter = 1): ").strip().replace(",", ".")
                when = input("Times per week (1 to 7) or specific days, e.g. Mon-Thu "
                             "(Enter = every day): ").strip()
                by_times = when.isdigit()
                areas[i].add_habit(name, float(weight) if weight else 1.0,
                                   int(when) if by_times else None,
                                   parse_days(when) if when and not by_times else None)
            elif op == "4":
                i = choose("From which area?", [a.name for a in areas])
                if i is None:
                    continue
                j = choose("Which habit?", [h.name for h in areas[i].habits])
                if j is None:
                    continue
                areas[i].remove_habit(areas[i].habits[j].name)
            elif op == "5":
                i = choose("Which area?", [a.name for a in areas])
                if i is None or not ask_yes_no(f"Delete “{areas[i].name}”?"):
                    continue
                del areas[i]
            elif op == "6":
                return
            else:
                print("Invalid option.")
                continue
            save_areas(areas)
            print("Saved. (Old records are kept in the database.)")
        except ValueError as e:
            print(e)


# --- Main menu ---

def run() -> None:
    areas = load_areas()
    log = Log()
    try:
        while True:
            print("\nMenu:")
            print("  1 - Fill in a day's habits")
            print("  2 - View the month's scores and notes")
            print("  3 - Review and tactics")
            print("  4 - Settings")
            print("  5 - Quit (or q)")
            op = input("Option: ").strip()
            if op == "1":
                fill_in(areas, log)
            elif op == "2":
                view_month(areas, log)
            elif op == "3":
                review(areas, log)
            elif op == "4":
                settings(areas)
            elif op.lower() in ("5", "q"):
                break
            else:
                print("Invalid option.")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        log.close()
