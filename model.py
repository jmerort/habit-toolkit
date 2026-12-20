"""Data model: the areas of your life and the habits that make them up.

It knows nothing about the interface or how data is stored, so both the GUI
and the terminal can use it as is.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

# Records by (date, area): whether each habit was done, by name.
Records = dict[tuple[date, str], dict[str, bool]]

# Own names, so they don't depend on the system language.
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def short_date(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1][:3]}"


def parse_days(text: str) -> frozenset[int] | None:
    """Turn "Mon-Thu" or "Mon, Wed" into weekday numbers (0 = Monday); None if it is all seven."""
    days: set[int] = set()
    try:
        for part in text.replace(",", " ").split():
            ends = [WEEKDAYS.index(name[:3].capitalize()) for name in part.split("-")]
            first, last = ends if len(ends) == 2 else ends * 2
            days.update((first + n) % 7 for n in range((last - first) % 7 + 1))
    except ValueError:
        days.clear()
    if not days:
        raise ValueError("Write the days as Mon, Tue, Wed..., for example Mon-Thu or Mon, Wed.")
    return None if len(days) == 7 else frozenset(days)


def format_days(days: frozenset[int]) -> str:
    """The inverse of parse_days: "Mon-Thu" if they are consecutive, otherwise "Mon, Wed"."""
    ordered = sorted(days)
    names = [WEEKDAYS[d] for d in ordered]
    if len(ordered) > 2 and ordered[-1] - ordered[0] == len(ordered) - 1:
        return f"{names[0]}-{names[-1]}"
    return ", ".join(names)


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


@dataclass
class Habit:
    name: str
    weight: float = 1.0  # Relative: a habit with weight 2 counts twice as much as one with weight 1.
    times_per_week: int | None = None  # Weekly goal (Monday to Sunday); None = daily.
    days: frozenset[int] | None = None  # Weekdays when it is due; None = all.

    def is_due(self, day: date) -> bool:
        return self.days is None or day.weekday() in self.days

    @property
    def frequency(self) -> str:
        if self.days is not None:
            return format_days(self.days)
        return "daily" if self.times_per_week is None else f"{self.times_per_week}×/week"


@dataclass
class Area:
    name: str
    habits: list[Habit] = field(default_factory=list)
    days: frozenset[int] | None = None  # Weekdays when it is due; None = all.

    def is_due(self, day: date) -> bool:
        """Whether the area is due that day and, if it has habits, at least one of them is."""
        return ((self.days is None or day.weekday() in self.days)
                and (not self.habits or any(h.is_due(day) for h in self.habits)))

    def share(self, habit: Habit) -> str:
        """How much the habit weighs in the area; a range if it depends on the weekday."""
        values = {
            round(100 * habit.weight / sum(h.weight for h in self.habits if h.days is None or d in h.days))
            for d in habit.days or range(7)
        }
        low, high = min(values), max(values)
        return f"{low}%" if low == high else f"{low}–{high}%"

    def find_habit(self, name: str) -> Habit | None:
        return next((h for h in self.habits if h.name == name), None)

    def add_habit(self, name: str, weight: float = 1.0, times_per_week: int | None = None,
                  days: frozenset[int] | None = None) -> None:
        if self.find_habit(name):
            raise ValueError(f"The habit “{name}” already exists in “{self.name}”.")
        if weight <= 0:
            raise ValueError("The weight must be greater than 0.")
        if times_per_week is not None and not 1 <= times_per_week <= 7:
            raise ValueError("Times per week must be between 1 and 7.")
        if times_per_week is not None and days is not None:
            raise ValueError("Choose either specific days or times per week, not both.")
        if times_per_week == 7:
            times_per_week = None  # 7 times per week is a daily habit.
        self.habits.append(Habit(name, weight, times_per_week, days))

    def remove_habit(self, name: str) -> None:
        habit = self.find_habit(name)
        if habit is None:
            raise ValueError(f"The habit “{name}” does not exist in “{self.name}”.")
        self.habits.remove(habit)

    # --- Scoring a day ---
    # `records` is what Log.habits_between returns; it must include the week
    # of `day` from Monday on, because of the weekly habits.

    def done_before(self, habit: Habit, day: date, records: Records) -> int:
        """Times the habit was done that week, from Monday to the day before `day`."""
        days = (day - timedelta(days=n) for n in range(1, day.weekday() + 1))
        return sum(records.get((d, self.name), {}).get(habit.name, False) for d in days)

    def due_habits(self, day: date, records: Records) -> list[Habit]:
        """Habits to ask about: all those due, except weekly ones whose goal is already met.

        An empty list if the area is not due that day.

        Those already answered that day are always included, so they can be corrected.
        """
        answers = records.get((day, self.name), {})
        return [
            h for h in self.habits
            if h.name in answers
            or self.is_due(day) and h.is_due(day)
            and (h.times_per_week is None or self.done_before(h, day, records) < h.times_per_week)
        ]

    def _counts(self, habit: Habit, day: date, records: Records) -> bool:
        """Whether the habit counts towards that day's score.

        One that is not due that day does not count, unless it was done.

        A weekly habit left undone only counts (as missed) once there are not
        enough days left in the week to reach the goal. That way, each session
        still missing at the end of the week counts as a single miss.
        """
        if records.get((day, self.name), {}).get(habit.name):
            return True
        if not habit.is_due(day):
            return False
        if habit.times_per_week is None:
            return True
        missing = habit.times_per_week - self.done_before(habit, day, records)
        days_left = 6 - day.weekday()
        return missing > days_left

    def missed(self, day: date, records: Records) -> list[Habit]:
        """Undone habits that lower that day's score."""
        answers = records.get((day, self.name), {})
        return [h for h in self.habits
                if not answers.get(h.name) and self._counts(h, day, records)]

    def score(self, day: date, records: Records) -> float | None:
        """The area's score for a day, between 0 and 1.

        Returns None if no habit of the area was logged that day, to tell
        "not logged" from "logged and not done", or if none of its habits
        count that day.
        """
        answers = records.get((day, self.name), {})
        if not any(h.name in answers for h in self.habits):
            return None
        total = sum(h.weight for h in self.habits if self._counts(h, day, records))
        if not total:
            return None
        return sum(h.weight for h in self.habits if answers.get(h.name)) / total


def weekly_progress(area: Area, habit: Habit, day: date, records: Records) -> str:
    """Text like "1 of 2 this week · 3 days left"; empty if the habit is daily."""
    if habit.times_per_week is None:
        return ""
    done = area.done_before(habit, day, records)
    days = 7 - day.weekday()
    left = "last day" if days == 1 else f"{days} days left, including this one"
    return f"{done} of {habit.times_per_week} this week · {left}"


def mean_score(scores: list[float | None]) -> float | None:
    """Mean of the scores, ignoring whatever was not logged."""
    valid = [s for s in scores if s is not None]
    return sum(valid) / len(valid) if valid else None


# --- Review of the last 7 days ---

REVIEW_DAYS = 7
GOOD_THRESHOLD = 0.8  # From this mean on, the review says the area is "going well".


def day_range(first: date, last: date) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


@dataclass
class AreaReview:
    area: Area
    mean: float | None  # None if no day was logged.
    misses: list[tuple[str, int]]  # (habit, days missed), most missed first.
    notes: list[tuple[date, str]]

    @property
    def going_well(self) -> bool:
        return self.mean is not None and self.mean >= GOOD_THRESHOLD


def area_mean(area: Area, days: list[date], records: Records) -> float | None:
    return mean_score([area.score(d, records) for d in days])


def review(areas: list[Area], days: list[date], records: Records,
           notes: list[tuple[date, str, str]]) -> list[AreaReview]:
    """Analyse each area over those days; worst first, and those without data last."""
    reviews = []
    for area in areas:
        misses: dict[str, int] = {}
        for day in days:
            if area.score(day, records) is None:
                continue
            for h in area.missed(day, records):
                misses[h.name] = misses.get(h.name, 0) + 1
        reviews.append(AreaReview(
            area,
            area_mean(area, days, records),
            sorted(misses.items(), key=lambda m: -m[1]),
            [(day, text) for day, name, text in notes if name == area.name],
        ))
    return sorted(reviews, key=lambda r: (r.mean is None, r.mean or 0))


# --- Tactics ---

TRIAL_DAYS = 7
MIN_IMPROVEMENT = 0.10  # Rise in the mean (10 points) needed to call a tactic effective.

ACTIVE, REPERTOIRE, ARCHIVE = "active", "repertoire", "archive"


@dataclass
class Tactic:
    """A concrete action tried out for 7 days to improve an area."""
    id: int
    area: str
    text: str
    start: date
    status: str = ACTIVE
    # Result of the trial, once evaluated.
    before: float | None = None
    during: float | None = None

    @property
    def end(self) -> date:
        return self.start + timedelta(days=TRIAL_DAYS - 1)

    @property
    def days(self) -> list[date]:
        return day_range(self.start, self.end)

    @property
    def previous_days(self) -> list[date]:
        """The 7 days before the trial, which it is compared with."""
        return day_range(self.start - timedelta(days=TRIAL_DAYS), self.start - timedelta(days=1))

    def is_over(self, today: date) -> bool:
        return today > self.end

    def is_due(self, area: Area, day: date) -> bool:
        """Whether to ask about it that day when filling in the area."""
        return (self.area == area.name and self.start <= day <= self.end
                and area.is_due(day))


@dataclass
class Evaluation:
    before: float | None
    during: float | None
    days_used: int
    days_answered: int

    @property
    def used(self) -> bool:
        return self.days_used > 0

    @property
    def improvement(self) -> float | None:
        if self.before is None or self.during is None:
            return None
        return self.during - self.before

    @property
    def effective(self) -> bool | None:
        """Whether the mean rose enough, or up to 100%; None if there is no data to compare."""
        if self.improvement is None:
            return None
        # Rounding keeps 0.6 - 0.5 from ending up as 0.0999...
        return round(self.improvement, 6) >= MIN_IMPROVEMENT or (self.improvement > 0 and self.during == 1)


def evaluate(tactic: Tactic, area: Area, records: Records, uses: dict[date, bool]) -> Evaluation:
    """Compare the area's mean during the trial with that of the 7 days before."""
    return Evaluation(
        area_mean(area, tactic.previous_days, records),
        area_mean(area, tactic.days, records),
        sum(uses.values()),
        len(uses),
    )
