"""Graphical interface of habit-toolkit (PySide6).

Like terminal.py, it only asks and shows: the logic is in model.py and the
data in storage.py. It has four tabs:

- Day: asks about your habits one by one (Yes/No, or the Y/N keys) and, if an
  area doesn't reach 100%, what happened. Each answer is saved right away.
  A logged day can be edited: reviewed again, or deleted.
- Month: grid of scores by area and day, with the notes.
- Review: analysis of the last 7 days and the tactic you are trying out.
- Settings: add and delete areas and habits.
"""

import calendar
import sys
from datetime import date, timedelta

from PySide6.QtCore import QDate, QEvent, QLocale, QObject, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDateEdit, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QStackedWidget, QTableWidget, QTableWidgetItem,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

import style
from model import (
    ARCHIVE, MONTHS, REPERTOIRE, TRIAL_DAYS, WEEKDAYS, Area, AreaReview, Evaluation, Habit, Tactic,
    format_days, mean_score, monday_of, parse_days, short_date, weekly_progress,
)
from storage import APP_FOLDER, FOLDER, Log, load_areas, save_areas
from style import Bar, score_color


def format_pct(s: float | None) -> str:
    return "—" if s is None else f"{round(s * 100)}%"


def make_card(highlighted: bool = False) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame(objectName="highlighted" if highlighted else "card")
    box = QVBoxLayout(frame)
    box.setContentsMargins(24, 20, 24, 20)
    box.setSpacing(12)
    return frame, box


def clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()  # deleteLater doesn't remove it until later
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


# --- Day tab: the program asks ---

class DayScreen(QWidget):
    """Goes through a day's habits as a series of questions.

    The steps are, for each area, one question per habit (except weekly ones
    that have already reached their goal that week), whether you used the tactic
    you are trying out in that area (it doesn't affect the score) and then the
    note (skipped if the area is at 100% and has no previous note).
    """

    open_settings = Signal()

    def __init__(self, areas: list[Area], log: Log):
        super().__init__()
        self.areas = areas
        self.log = log
        self.steps: list[tuple[Area, Habit | Tactic | None]] = []
        self.i = 0
        self.history: list[int] = []

        # Date bar
        self.picker = QDateEdit(calendarPopup=True)
        self.picker.setDisplayFormat("dddd, d MMMM yyyy")
        self.picker.setDate(QDate.currentDate())
        self.picker.setMinimumWidth(380)
        self.picker.setAlignment(Qt.AlignCenter)
        self.picker.dateChanged.connect(lambda _: self.load())
        previous, following, today = QPushButton("◀"), QPushButton("▶"), QPushButton("Today")
        previous.clicked.connect(lambda: self.show_date(self.day - timedelta(days=1)))
        following.clicked.connect(lambda: self.show_date(self.day + timedelta(days=1)))
        today.clicked.connect(lambda: self.show_date(date.today()))
        top = QHBoxLayout()
        top.addStretch()
        for w in (previous, self.picker, following, today):
            top.addWidget(w)
        top.addStretch()

        self.progress = Bar(color=style.PINK, height=12)
        self.progress_label = QLabel(objectName="hint", alignment=Qt.AlignCenter)

        self.pages = QStackedWidget(objectName="card")
        self.pages.addWidget(self._build_question())
        self.pages.addWidget(self._build_note())
        self.pages.addWidget(self._build_summary())
        self.pages.addWidget(self._build_welcome())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 20, 32, 28)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(self.progress)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.pages, 1)

        self.load()

    @property
    def day(self) -> date:
        return self.picker.date().toPython()

    # --- Building the pages ---

    def _build_question(self) -> QWidget:
        page = self.question_page = QWidget()
        page.setFocusPolicy(Qt.StrongFocus)
        self.area_label = QLabel(objectName="area", alignment=Qt.AlignCenter)
        self.question_label = QLabel(objectName="question", alignment=Qt.AlignCenter, wordWrap=True,
                                     textFormat=Qt.PlainText)
        self.yes_button = QPushButton("Yes  (Y)", objectName="yes", checkable=True)
        self.no_button = QPushButton("No  (N)", objectName="no", checkable=True)
        self.yes_button.clicked.connect(lambda: self.answer(True))
        self.no_button.clicked.connect(lambda: self.answer(False))
        self.hint_label = QLabel(objectName="hint", alignment=Qt.AlignCenter)
        self.off_button = QPushButton("Day off  (D)")
        self.off_button.clicked.connect(self.mark_off)
        self.blank_button = QPushButton("Leave blank  (B)")
        self.blank_button.clicked.connect(self.leave_blank)
        back, skip = QPushButton("← Back"), QPushButton("Skip →")
        back.clicked.connect(self.go_back)
        skip.clicked.connect(self.advance)  # leaves the question as it was

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.yes_button)
        buttons.addSpacing(24)
        buttons.addWidget(self.no_button)
        buttons.addStretch()

        bottom = QHBoxLayout()
        bottom.addWidget(back)
        bottom.addStretch()
        bottom.addWidget(skip)

        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addStretch()
        layout.addWidget(self.area_label)
        layout.addWidget(self.question_label)
        layout.addSpacing(28)
        layout.addLayout(buttons)
        layout.addSpacing(8)
        layout.addWidget(self.hint_label)
        layout.addSpacing(12)
        extra = QHBoxLayout()
        extra.addStretch()
        extra.addWidget(self.blank_button)
        extra.addWidget(self.off_button)
        extra.addStretch()
        layout.addLayout(extra)
        layout.addStretch()
        layout.addLayout(bottom)

        for key, action in (("Y", lambda: self.answer(True)),
                            ("N", lambda: self.answer(False)),
                            ("D", self.mark_off),
                            ("B", self.leave_blank),
                            ("Return", self.keep),
                            ("Enter", self.keep),
                            ("Backspace", self.go_back)):
            QShortcut(QKeySequence(key), page, action, context=Qt.WidgetWithChildrenShortcut)
        return page

    def _build_note(self) -> QWidget:
        page = QWidget()
        self.note_label = QLabel(objectName="question", alignment=Qt.AlignCenter, wordWrap=True)
        self.missed_label = QLabel(objectName="area", alignment=Qt.AlignCenter, wordWrap=True)
        self.note_edit = QLineEdit(objectName="note", placeholderText="What got in the way (optional)")
        self.note_edit.returnPressed.connect(self.save_note)
        back = QPushButton("← Back")
        proceed = QPushButton("Continue  (Enter)", objectName="primary")
        back.clicked.connect(self.go_back)
        proceed.clicked.connect(self.save_note)
        QShortcut(QKeySequence("Escape"), page, self.go_back, context=Qt.WidgetWithChildrenShortcut)

        bottom = QHBoxLayout()
        bottom.addWidget(back)
        bottom.addStretch()
        bottom.addWidget(proceed)

        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addStretch()
        layout.addWidget(self.note_label)
        layout.addWidget(self.missed_label)
        layout.addSpacing(16)
        layout.addWidget(self.note_edit)
        layout.addWidget(QLabel("Enter to continue · Escape to go back · empty = no note",
                                objectName="hint", alignment=Qt.AlignCenter))
        layout.addStretch()
        layout.addLayout(bottom)
        return page

    def _build_summary(self) -> QWidget:
        page = QWidget()
        self.summary = QGridLayout()
        self.summary.setColumnStretch(1, 1)
        self.summary.setHorizontalSpacing(20)
        self.summary.setVerticalSpacing(10)
        back, edit = QPushButton("← Back"), QPushButton("Edit")
        back.clicked.connect(self.go_back)
        edit.clicked.connect(self.edit)

        bottom = QHBoxLayout()
        bottom.addWidget(back)
        bottom.addStretch()
        bottom.addWidget(edit)

        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        self.summary_title = QLabel(objectName="title", alignment=Qt.AlignCenter)
        layout.addWidget(self.summary_title)
        layout.addSpacing(12)
        layout.addLayout(self.summary)
        layout.addStretch()
        layout.addLayout(bottom)
        return page

    def _build_welcome(self) -> QWidget:
        """Shown while there are no habits to ask about."""
        page = QWidget()
        button = QPushButton("Set up my habits", objectName="primary")
        button.clicked.connect(lambda: self.open_settings.emit())
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)
        layout.addStretch()
        layout.addWidget(QLabel("Welcome!", objectName="question", alignment=Qt.AlignCenter))
        layout.addWidget(QLabel("Add an area of your life you want to improve and the habits "
                                "that make it up. Each day you will be asked about them here.",
                                objectName="hint", alignment=Qt.AlignCenter, wordWrap=True))
        layout.addWidget(button, alignment=Qt.AlignCenter)
        layout.addStretch()
        return page

    # --- Flow ---

    def show_date(self, day: date) -> None:
        if day == self.day:
            self.load()
        else:
            self.picker.setDate(QDate(day.year, day.month, day.day))  # triggers load()

    def load(self) -> None:
        """Start the day: at the first unanswered question, or at the summary if there are none left."""
        records = self.log.week_until(self.day)
        tactic = self.log.active_tactic()
        self.steps = []
        for a in self.areas:
            self.steps += [(a, h) for h in a.due_habits(self.day, records)]
            if tactic and tactic.is_due(a, self.day):
                self.steps.append((a, tactic))
            self.steps.append((a, None))
        self.history = []
        start = next(
            (n for n, (a, item) in enumerate(self.steps)
             if item and self._answer_to(a, item) is None
             and not self.log.is_off(self.day, a.name)),
            len(self.steps),
        )
        self.show_step(start)

    def _answer_to(self, area: Area, item: Habit | Tactic) -> bool | None:
        """What was answered that day, or None if unanswered."""
        if isinstance(item, Tactic):
            return self.log.uses(item).get(self.day)
        return self.log.habits_on(self.day, area.name).get(item.name)

    def edit(self) -> None:
        """Choose between going over the day's answers again or deleting the day."""
        box = QMessageBox(QMessageBox.Question, "Edit",
                          f"What do you want to do with {short_date(self.day)}?", parent=self)
        review = box.addButton("Review answers", QMessageBox.AcceptRole)
        delete = box.addButton("Delete day", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(review)
        box.exec()
        if box.clickedButton() is review:
            self.go_over()
        elif box.clickedButton() is delete:
            self.delete_day()

    def go_over(self) -> None:
        self.history = []
        self.show_step(0)

    def delete_day(self) -> None:
        question = (f"Delete everything logged on {short_date(self.day)}: answers, notes, "
                    "days off and tactic uses? This can't be undone.")
        if QMessageBox.question(self, "Delete day", question) == QMessageBox.Yes:
            self.log.delete_day(self.day)
            self.load()

    def show_step(self, i: int) -> None:
        self.i = i
        self._update_progress()
        if not any(a.habits for a in self.areas):
            self.pages.setCurrentIndex(3)
            return
        if i >= len(self.steps):
            self._show_summary()
            return
        area, item = self.steps[i]
        if item is None:
            if self._needs_note(area):
                self._show_note(area)
            else:
                self.show_step(i + 1)  # skipped without going into the history
            return

        previous = self._answer_to(area, item)
        if isinstance(item, Tactic):
            self.area_label.setText(f"{area.name}  ·  Did you use your tactic?")
            self.question_label.setText(item.text)
            progress = (f"Day {(self.day - item.start).days + 1} of {TRIAL_DAYS} of the trial"
                        "  ·  doesn't affect the score")
        else:
            habits = [h for a, h in self.steps if a is area and isinstance(h, Habit)]
            self.area_label.setText(f"{area.name}  ·  {habits.index(item) + 1} of {len(habits)}")
            self.question_label.setText(f"{item.name}?")
            progress = weekly_progress(area, item, self.day, self.log.week_until(self.day))
        self.yes_button.setChecked(previous is True)
        self.no_button.setChecked(previous is False)
        hints = [progress] if progress else []
        if previous is not None:
            hints.append(f"Already answered: {'Yes' if previous else 'No'}  ·  Enter to keep it")
        if self.log.is_off(self.day, area.name):
            hints.append("Marked as a day off  ·  Enter to keep it")
        self.hint_label.setText("\n".join(hints))
        self.off_button.setVisible(area.days is not None)
        self.blank_button.setVisible(previous is not None)  # if unanswered, Skip already leaves it blank
        self.pages.setCurrentIndex(0)
        self.focus_page()

    def focus_page(self) -> None:
        index = self.pages.currentIndex()
        {0: self.question_page, 1: self.note_edit}.get(index, self.pages.currentWidget()).setFocus()

    def advance(self) -> None:
        self.history.append(self.i)
        self.show_step(self.i + 1)

    def go_back(self) -> None:
        if self.history:
            self.show_step(self.history.pop())

    def answer(self, done: bool) -> None:
        if self.pages.currentIndex() != 0:
            return
        area, item = self.steps[self.i]
        if isinstance(item, Tactic):
            self.log.save_use(item, self.day, done)
        else:
            self.log.save_habit(self.day, area.name, item.name, done)
        self.advance()

    def leave_blank(self) -> None:
        """Delete the answer, as if the question had never been asked, and go on."""
        if self.pages.currentIndex() != 0:
            return
        area, item = self.steps[self.i]
        if isinstance(item, Tactic):
            self.log.clear_use(item, self.day)
        else:
            self.log.clear_habit(self.day, area.name, item.name)
        self.advance()

    def mark_off(self) -> None:
        """The area isn't due that day (holidays...): go to the next one without scoring."""
        area, _ = self.steps[self.i]
        if area.days is None:
            return
        self.log.mark_off(self.day, area.name)
        self.history.append(self.i)
        self.show_step(next(n for n, (a, item) in enumerate(self.steps) if a is area and item is None))

    def keep(self) -> None:
        area, item = self.steps[self.i]
        if self.log.is_off(self.day, area.name):
            self.mark_off()
            return
        previous = self._answer_to(area, item)
        if previous is not None:
            self.answer(previous)

    def _needs_note(self, area: Area) -> bool:
        s = area.score(self.day, self.log.week_until(self.day))
        return (s is not None and s < 1) or self.log.note(self.day, area.name) is not None

    def _show_note(self, area: Area) -> None:
        records = self.log.week_until(self.day)
        missed = [h.name for h in area.missed(self.day, records)]
        self.note_label.setText(f"What happened with {area.name.lower()}?")
        self.missed_label.setText(
            f"Score {format_pct(area.score(self.day, records))}"
            + (f"  ·  Not done: {', '.join(missed)}" if missed else ""))
        self.note_edit.setText(self.log.note(self.day, area.name) or "")
        self.pages.setCurrentIndex(1)
        self.focus_page()

    def save_note(self) -> None:
        area, _ = self.steps[self.i]
        self.log.save_note(self.day, area.name, self.note_edit.text())
        self.advance()

    def _show_summary(self) -> None:
        clear(self.summary)
        records = self.log.week_until(self.day)
        scores = []
        for row, area in enumerate(self.areas):
            s = area.score(self.day, records)
            scores.append(s)
            not_due = not area.is_due(self.day) or self.log.is_off(self.day, area.name)
            self._summary_row(row * 2, area.name, s, "not due" if s is None and not_due else None)
            note = self.log.note(self.day, area.name)
            if note:
                self.summary.addWidget(QLabel(f"✎ {note}", objectName="hint", wordWrap=True,
                                              textFormat=Qt.PlainText),
                                       row * 2 + 1, 1, 1, 2)
        total = QLabel("TOTAL", objectName="strong")
        self._summary_row(len(self.areas) * 2, total, mean_score(scores))
        self.pages.setCurrentIndex(2)
        self.focus_page()

    def _summary_row(self, row: int, name: str | QLabel, s: float | None,
                     text: str | None = None) -> None:
        self.summary.addWidget(name if isinstance(name, QLabel) else QLabel(name), row, 0)
        self.summary.addWidget(Bar(s), row, 1)
        self.summary.addWidget(QLabel(text or format_pct(s)), row, 2)

    def _update_progress(self) -> None:
        questions = [(a, item) for a, item in self.steps
                     if item and not self.log.is_off(self.day, a.name)]
        total = len(questions)
        answered = sum(self._answer_to(a, item) is not None for a, item in questions)
        self.progress.set_value(answered / total if total else 0)
        self.progress_label.setText(f"{answered} of {total} questions answered")
        self.summary_title.setText("Day logged ✓" if answered == total else "Some questions are still unanswered")


# --- Month tab ---

class MonthScreen(QWidget):
    open_day = Signal(object)  # date

    def __init__(self, areas: list[Area], log: Log):
        super().__init__()
        self.areas = areas
        self.log = log
        today = date.today()
        self.year, self.month = today.year, today.month
        self.days: list[date] = []

        self.month_label = QLabel(objectName="title")
        previous, following, current = QPushButton("◀"), QPushButton("▶"), QPushButton("This month")
        previous.clicked.connect(lambda: self.move_by(-1))
        following.clicked.connect(lambda: self.move_by(1))
        current.clicked.connect(self.go_to_current_month)
        top = QHBoxLayout()
        top.addStretch()
        for w in (previous, self.month_label, following, current):
            top.addWidget(w)
        top.addStretch()

        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.table.cellClicked.connect(self._cell_clicked)
        self.table.viewport().installEventFilter(self)  # to keep the cells square when it is resized

        samples = "".join(
            f'<span style="background:{color}">&nbsp;&nbsp;&nbsp;&nbsp;</span>'
            f"&nbsp;{text}&nbsp;&nbsp;&nbsp;"
            for text, color in style.BANDS)
        key = QLabel(samples + "·&nbsp;not logged&nbsp;&nbsp;&nbsp;(empty)&nbsp;not due&nbsp;&nbsp;&nbsp;✎&nbsp;has a note"
                     "&nbsp;&nbsp;&nbsp;—&nbsp;&nbsp;click a day to open it", objectName="hint", wordWrap=True)
        self.notes = QListWidget()
        self.notes.setWordWrap(True)
        self.notes.itemClicked.connect(lambda it: self.open_day.emit(it.data(Qt.UserRole)))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 20, 32, 28)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(self.table)
        layout.addWidget(key)
        layout.addWidget(QLabel("Notes of the month", objectName="section"))
        layout.addWidget(self.notes, 1)

    def move_by(self, delta: int) -> None:
        m = self.year * 12 + (self.month - 1) + delta
        self.year, self.month = divmod(m, 12)
        self.month += 1
        self.load()

    def go_to_current_month(self) -> None:
        today = date.today()
        self.year, self.month = today.year, today.month
        self.load()

    def load(self) -> None:
        self.month_label.setText(f"{MONTHS[self.month - 1]} {self.year}")
        n_days = calendar.monthrange(self.year, self.month)[1]
        self.days = [date(self.year, self.month, d) for d in range(1, n_days + 1)]
        records = self.log.habits_between(monday_of(self.days[0]), self.days[-1])
        notes = self.log.notes_between(self.days[0], self.days[-1])
        not_due = {(d, a.name) for a in self.areas for d in self.days if not a.is_due(d)}
        not_due |= self.log.off_between(self.days[0], self.days[-1])
        notes_by_cell = {(d, a): text for d, a, text in notes}

        scores_by_area = {a.name: [a.score(d, records) for d in self.days]
                          for a in self.areas}
        scores_by_area["TOTAL"] = [mean_score([scores_by_area[a.name][i] for a in self.areas])
                                   for i in range(n_days)]

        t = self.table
        t.clear()
        t.setRowCount(len(scores_by_area))
        t.setColumnCount(n_days + 1)
        t.setHorizontalHeaderLabels([f"{d.day}\n{WEEKDAYS[d.weekday()][0]}" for d in self.days] + ["Mean"])
        t.setVerticalHeaderLabels(list(scores_by_area))
        bold = QFont()
        bold.setBold(True)

        for row, (name, scores) in enumerate(scores_by_area.items()):
            for col, (day, s) in enumerate(zip(self.days, scores)):
                note = notes_by_cell.get((day, name))
                off = s is None and (day, name) in not_due
                item = QTableWidgetItem("✎" if note else ("·" if s is None and not off else ""))
                item.setTextAlignment(Qt.AlignCenter)
                color = score_color(s)
                if color:
                    item.setBackground(color)
                    item.setForeground(QColor("#1b1b1b"))
                item.setToolTip(f"{short_date(day)} · {name}: {'not due' if off else format_pct(s)}"
                                + (f"\n{note}" if note else ""))
                t.setItem(row, col, item)
            mean = QTableWidgetItem(format_pct(mean_score(scores)))
            mean.setTextAlignment(Qt.AlignCenter)
            if name == "TOTAL":
                mean.setFont(bold)
            t.setItem(row, n_days, mean)

        today = date.today()
        if today in self.days:
            header = t.horizontalHeaderItem(self.days.index(today))
            header.setFont(bold)
            header.setText(header.text().replace("\n", "\n•"))
        self._fit_cells()

        self.notes.clear()
        for day, area, text in notes:
            item = QListWidgetItem(f"{short_date(day)}  [{area}]  {text}")
            item.setData(Qt.UserRole, day)
            self.notes.addItem(item)

    def _cell_clicked(self, row: int, col: int) -> None:
        if col < len(self.days):
            self.open_day.emit(self.days[col])

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.table.viewport() and event.type() == QEvent.Resize:
            self._fit_cells()
        return super().eventFilter(watched, event)

    def _fit_cells(self) -> None:
        """Make the day cells squares as wide as the table allows, and the table just tall enough."""
        t, n_days = self.table, len(self.days)
        if not n_days:
            return
        header, names = t.horizontalHeader(), t.verticalHeader()
        mean_width = max(t.sizeHintForColumn(n_days), header.sectionSizeHint(n_days))
        # Never smaller than the day numbers or the area names; below that, it scrolls sideways.
        smallest = max([header.fontMetrics().horizontalAdvance("31") + 6]
                       + [names.sectionSizeHint(r) for r in range(t.rowCount())])
        header.setMinimumSectionSize(smallest)
        names.setMinimumSectionSize(smallest)
        side = max(smallest, (t.viewport().width() - mean_width) // n_days)
        for col in range(n_days):
            header.resizeSection(col, side)
        # "Mean" takes whatever is left over, so the table fills its width exactly.
        header.resizeSection(n_days, max(mean_width, t.viewport().width() - side * n_days))
        names.setDefaultSectionSize(side)
        height = header.height() + side * t.rowCount() + 2 * t.frameWidth()
        if side * n_days + mean_width > t.viewport().width():
            height += t.horizontalScrollBar().sizeHint().height()
        t.setFixedHeight(height)


# --- Review tab ---

class ReviewScreen(QWidget):
    """Analysis of the last 7 days and follow-up of the tactic on trial.

    The content is rebuilt from scratch on each load(), depending on the moment:
    no tactic (analysis and form), on trial (progress and analysis) or trial
    over (unanswered days and evaluation).
    """
    changed = Signal()  # the tactic on trial or its answers have changed

    def __init__(self, areas: list[Area], log: Log):
        super().__init__()
        self.areas = areas
        self.log = log
        # Whatever is half-written in the form, so it isn't lost when switching tabs.
        self.draft_area: str | None = None
        self.draft_text = ""
        self.scroll = QScrollArea(widgetResizable=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)

    def load(self) -> None:
        previous = self.scroll.takeWidget()
        if previous:
            previous.deleteLater()  # not right away: it may contain the button just clicked
        content = QWidget(objectName="background")
        self.page = self.box = QVBoxLayout(content)
        self.page.setContentsMargins(32, 20, 32, 28)
        self.page.setSpacing(14)

        tactic = self.log.active_tactic()
        area = next((a for a in self.areas if tactic and a.name == tactic.area), None)
        if tactic and area is None:
            self._title("Your tactic")
            self._open_card(highlighted=True)
            self._text(tactic.text, "tactic")
            self._text(f"Its area, “{tactic.area}”, no longer exists, so it cannot be evaluated.")
            self._buttons(("Delete it", lambda: self._delete(tactic)))
        elif tactic and tactic.is_over(date.today()):
            self._evaluation(tactic, area)
        else:
            if tactic:
                self._on_trial(tactic)
            reviews = self._analysis()
            if not tactic and reviews:
                self._form(reviews)
        self._saved("Repertoire", REPERTOIRE, tactic)
        self._saved("Archive: didn't work", ARCHIVE, tactic)
        self.page.addStretch()
        self.scroll.setWidget(content)

    # --- Pieces ---
    # They are added to self.box: the open card or, after a title, the page itself.

    def _title(self, text: str) -> None:
        self.box = self.page
        if self.box.count():
            self.box.addSpacing(18)
        self.box.addWidget(QLabel(text, objectName="title"))

    def _open_card(self, highlighted: bool = False) -> None:
        frame, self.box = make_card(highlighted)
        self.page.addWidget(frame)

    def _text(self, text: str, look: str = "") -> None:
        # PlainText: notes and tactics are written by the user and must not be read as HTML.
        self.box.addWidget(QLabel(text, objectName=look, wordWrap=True, textFormat=Qt.PlainText))

    def _buttons(self, *buttons) -> None:
        """Each button is (text, action) or (text, action, look)."""
        row = QHBoxLayout()
        for text, action, *look in buttons:
            b = QPushButton(text, objectName=look[0] if look else "")
            b.clicked.connect(lambda _=False, action=action: action())
            row.addWidget(b)
        row.addStretch()
        self.box.addLayout(row)

    # --- Analysis of the week ---

    def _analysis(self) -> list[AreaReview]:
        days, reviews = self.log.review_week(self.areas, date.today())
        self._title(f"Your last 7 days  ({short_date(days[0])} – {short_date(days[-1])})")
        if not reviews:
            self._text("There is nothing to review yet: add your areas and habits in Settings.", "hint")
        for title, group in (
            ("Where you can improve, from worst to best",
             [r for r in reviews if r.mean is not None and not r.going_well]),
            ("Going well", [r for r in reversed(reviews) if r.going_well]),
            ("No data", [r for r in reviews if r.mean is None]),
        ):
            if group:
                self.page.addWidget(QLabel(title, objectName="section"))
                for r in group:
                    self._area_card(r)
        return reviews

    def _area_card(self, r: AreaReview) -> None:
        self._open_card()
        header = QHBoxLayout()
        header.setSpacing(20)
        name = QLabel(r.area.name, objectName="strong")
        name.setMinimumWidth(150)
        mean = QLabel(format_pct(r.mean), objectName="strong", alignment=Qt.AlignRight | Qt.AlignVCenter)
        mean.setMinimumWidth(70)
        header.addWidget(name)
        header.addWidget(Bar(r.mean), 1)
        header.addWidget(mean)
        self.box.addLayout(header)

        # Misses on the left and notes on the right.
        columns = QHBoxLayout()
        columns.setSpacing(28)
        for lines, width in (
            ([f"✗ {habit}: {n} {'day' if n == 1 else 'days'}" for habit, n in r.misses], 2),
            ([f"✎ {short_date(day)}  {text}" for day, text in r.notes], 3),
        ):
            if lines:
                columns.addWidget(QLabel("\n".join(lines), wordWrap=True, textFormat=Qt.PlainText,
                                         alignment=Qt.AlignTop | Qt.AlignLeft), width)
        if columns.count():
            self.box.addLayout(columns)

    # --- New tactic ---

    def _form(self, reviews: list[AreaReview]) -> None:
        self._title(f"Choose a tactic for the next {TRIAL_DAYS} days")
        self._open_card(highlighted=True)
        self._text("Look at your notes: what concrete action would make it easier? For example: "
                   "leave what you need ready the night before.", "hint")
        combo = QComboBox()
        for r in reviews:
            combo.addItem(f"{r.area.name} ({format_pct(r.mean)})", r.area.name)
        combo.setCurrentIndex(max(combo.findData(self.draft_area), 0))
        text = QLineEdit(self.draft_text, placeholderText="Your tactic")
        button = QPushButton("Start tomorrow", objectName="primary", enabled=bool(self.draft_text.strip()))

        def remember() -> None:
            self.draft_area, self.draft_text = combo.currentData(), text.text()
            button.setEnabled(bool(text.text().strip()))

        def start() -> None:
            if text.text().strip():
                self._start(combo.currentData(), text.text())

        combo.currentIndexChanged.connect(lambda _: remember())
        text.textChanged.connect(lambda _: remember())
        text.returnPressed.connect(start)
        button.clicked.connect(lambda: start())
        row = QHBoxLayout()
        row.addWidget(combo)
        row.addWidget(text, 1)
        row.addWidget(button)
        self.box.addLayout(row)

    def _start(self, area: str, text: str) -> None:
        self.log.create_tactic(area, text, date.today() + timedelta(days=1))
        self.draft_area, self.draft_text = None, ""
        self._refresh()

    # --- Tactic on trial ---

    def _on_trial(self, t: Tactic) -> None:
        self._title(f"Tactic on trial  ·  {t.area}")
        self._open_card(highlighted=True)
        self._text(t.text, "tactic")
        uses = self.log.uses(t)
        self._text(f"From {short_date(t.start)} to {short_date(t.end)}"
                   f"  ·  used {sum(uses.values())} of {len(uses)} days answered", "hint")
        self._buttons(("Cancel the trial", lambda: self._delete(t, "Cancel the trial of")))

    def _evaluation(self, t: Tactic, area: Area) -> None:
        self._title(f"Trial over  ·  {t.area}")
        self._open_card(highlighted=True)
        self._text(t.text, "tactic")
        unanswered = self.log.unanswered_days(t, area)
        if unanswered:
            self._text("Before seeing the result, did you use it on these days?")
            grid = QGridLayout()
            grid.setColumnStretch(3, 1)
            for row, day in enumerate(unanswered):
                grid.addWidget(QLabel(f"{WEEKDAYS[day.weekday()]} {short_date(day)}"), row, 0)
                for col, (text, used) in enumerate((("Yes", True), ("No", False)), 1):
                    b = QPushButton(text)
                    b.clicked.connect(lambda _=False, d=day, u=used: self._answer(t, d, u))
                    grid.addWidget(b, row, col)
            self.box.addLayout(grid)
            return

        ev = self.log.evaluate_tactic(t, area)
        self._text(f"Used {ev.days_used} of {ev.days_answered} days", "hint")
        delete = ("Delete it", lambda: self._delete(t))
        if not ev.used:
            self._text("You didn't use it, so there is no way to know whether it works.", "neutral")
            self._buttons(delete)
            return
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(20)
        for row, (text, mean) in enumerate((("Previous 7 days", ev.before), ("With the tactic", ev.during))):
            grid.addWidget(QLabel(text), row, 0)
            grid.addWidget(Bar(mean), row, 1)
            grid.addWidget(QLabel(format_pct(mean), objectName="strong"), row, 2)
        self.box.addLayout(grid)
        to_repertoire = ("Add to repertoire", lambda: self._file(t, REPERTOIRE, ev), "primary")
        to_archive = ("Keep in the archive", lambda: self._file(t, ARCHIVE, ev), "primary")
        if ev.effective is None:
            self._text("There are not enough records to compare the two weeks: you decide.", "neutral")
            self._buttons(to_repertoire, to_archive, delete)
        elif ev.effective:
            self._text("It worked!", "good")
            self._buttons(to_repertoire, delete)
        else:
            self._text("There was no clear improvement.", "fair")
            self._buttons(to_archive, delete)

    def _answer(self, t: Tactic, day: date, used: bool) -> None:
        self.log.save_use(t, day, used)
        self._refresh()

    def _file(self, t: Tactic, status: str, evaluation: Evaluation) -> None:
        self.log.file_tactic(t, status, evaluation)
        self._refresh()

    def _delete(self, t: Tactic, question: str = "Delete") -> None:
        if QMessageBox.question(self, "Tactic", f"{question} “{t.text}”?") == QMessageBox.Yes:
            self.log.delete_tactic(t)
            self._refresh()

    # --- Repertoire and archive ---

    def _saved(self, title: str, status: str, active: Tactic | None) -> None:
        tactics = self.log.tactics(status)
        if not tactics:
            return
        self._title(title)
        self._open_card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setColumnStretch(1, 1)
        existing = {a.name for a in self.areas}
        for row, t in enumerate(tactics):
            retry, delete = QPushButton("Try again"), QPushButton("Delete")
            retry.setEnabled(active is None and t.area in existing)
            retry.clicked.connect(lambda _=False, t=t: self._start(t.area, t.text))
            delete.clicked.connect(lambda _=False, t=t: self._delete(t))
            grid.addWidget(QLabel(t.area, objectName="hint"), row, 0)
            grid.addWidget(QLabel(t.text, wordWrap=True, textFormat=Qt.PlainText), row, 1)
            grid.addWidget(QLabel(f"{format_pct(t.before)} → {format_pct(t.during)}"), row, 2)
            grid.addWidget(retry, row, 3)
            grid.addWidget(delete, row, 4)
        self.box.addLayout(grid)

    def _refresh(self) -> None:
        self.load()
        self.changed.emit()


# --- Settings tab ---

class SettingsScreen(QWidget):
    changed = Signal()

    def __init__(self, areas: list[Area]):
        super().__init__()
        self.areas = areas

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Area / habit", "Frequency", "Weight", "% of the area"])
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)

        buttons = QHBoxLayout()
        for text, action, look in (("Add area", self.add_area, "primary"),
                                   ("Add habit", self.add_habit, "primary"),
                                   ("Delete selected", self.delete, "")):
            b = QPushButton(text, objectName=look)
            b.clicked.connect(action)
            buttons.addWidget(b)
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 20, 32, 28)
        layout.setSpacing(12)
        layout.addWidget(self.tree)
        layout.addLayout(buttons)
        layout.addWidget(QLabel("Old records are kept in the database "
                                "even if you delete an area or habit.", objectName="hint"))
        self.load()

    def load(self) -> None:
        self.tree.clear()
        for i, a in enumerate(self.areas):
            root = QTreeWidgetItem([a.name, format_days(a.days) if a.days else ""])
            root.setData(0, Qt.UserRole, (i, None))
            for j, h in enumerate(a.habits):
                child = QTreeWidgetItem([h.name, h.frequency, f"{h.weight:g}", a.share(h)])
                child.setData(0, Qt.UserRole, (i, j))
                root.addChild(child)
            self.tree.addTopLevelItem(root)
        self.tree.expandAll()

    def _selection(self) -> tuple[int, int | None] | None:
        item = self.tree.currentItem()
        return item.data(0, Qt.UserRole) if item else None

    def _save(self) -> None:
        save_areas(self.areas)
        self.load()
        self.changed.emit()

    def add_area(self) -> None:
        name, ok = QInputDialog.getText(self, "Add area", "Area name:")
        name = name.strip()
        if not ok or not name:
            return
        if any(a.name == name for a in self.areas):
            QMessageBox.warning(self, "Add area", f"The area “{name}” already exists.")
            return
        self.areas.append(Area(name))
        self._save()

    def add_habit(self) -> None:
        if not self.areas:
            QMessageBox.information(self, "Add habit", "Add an area first.")
            return
        sel = self._selection()
        names = [a.name for a in self.areas]
        area_name, ok = QInputDialog.getItem(
            self, "Add habit", "In which area?", names, sel[0] if sel else 0, False)
        if not ok:
            return
        area = self.areas[names.index(area_name)]
        name, ok = QInputDialog.getText(self, "Add habit", f"Habit name ({area.name}):")
        if not ok or not name.strip():
            return
        weight, ok = QInputDialog.getDouble(
            self, "Add habit", "Weight (a habit with weight 2 counts twice as much):", 1.0, 0.1, 100.0, 1)
        if not ok:
            return
        options = ["Every day", "Specific days (e.g. Monday to Thursday)",
                   "Several times per week, any day"]
        when, ok = QInputDialog.getItem(self, "Add habit", "When is it due?", options, 0, False)
        if not ok:
            return
        days, times = "", None
        if when == options[1]:
            days, ok = QInputDialog.getText(self, "Add habit", "Days (e.g. Mon-Thu or Mon, Wed):")
        elif when == options[2]:
            times, ok = QInputDialog.getInt(self, "Add habit", "Times per week:", 2, 1, 7)
        if not ok:
            return
        try:
            area.add_habit(name.strip(), weight, times, parse_days(days) if when == options[1] else None)
        except ValueError as e:
            QMessageBox.warning(self, "Add habit", str(e))
            return
        self._save()

    def delete(self) -> None:
        sel = self._selection()
        if sel is None:
            QMessageBox.information(self, "Delete", "Select an area or a habit first.")
            return
        i, j = sel
        area = self.areas[i]
        if j is None:
            question = f"Delete the area “{area.name}” and all its habits?"
        else:
            question = f"Delete the habit “{area.habits[j].name}” from “{area.name}”?"
        if QMessageBox.question(self, "Delete", question) != QMessageBox.Yes:
            return
        if j is None:
            del self.areas[i]
        else:
            area.remove_habit(area.habits[j].name)
        self._save()


# --- Window ---

class MainWindow(QMainWindow):
    def __init__(self, areas: list[Area], log: Log):
        super().__init__()
        demo = FOLDER == APP_FOLDER / "demo-data"
        self.setWindowTitle("habit-toolkit (demo data)" if demo else "habit-toolkit")
        self.day = DayScreen(areas, log)
        self.month = MonthScreen(areas, log)
        self.review = ReviewScreen(areas, log)
        self.settings = SettingsScreen(areas)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.day, "Day")
        self.tabs.addTab(self.month, "Month")
        self.tabs.addTab(self.review, "Review")
        self.tabs.addTab(self.settings, "Settings")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.setCentralWidget(self.tabs)
        # Inside a text field, Q is typed as usual.
        QShortcut(QKeySequence("Q"), self, self.close)

        self.month.open_day.connect(self._open_day)
        self.day.open_settings.connect(lambda: self.tabs.setCurrentWidget(self.settings))
        self.settings.changed.connect(self.day.load)
        self.review.changed.connect(self.day.load)

    def restore_size(self) -> None:
        """The size it was last closed with or, the first time, one that fits the screen."""
        saved = QSettings("habit-toolkit", "habit-toolkit").value("window")
        if saved is None or not self.restoreGeometry(saved):
            self.resize(QSize(1360, 940).boundedTo(self.screen().availableSize()))

    def closeEvent(self, event) -> None:
        QSettings("habit-toolkit", "habit-toolkit").setValue("window", self.saveGeometry())
        super().closeEvent(event)

    def _tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.month:
            self.month.load()  # there may be new answers
        elif self.tabs.widget(index) is self.review:
            self.review.load()
        elif self.tabs.widget(index) is self.day:
            self.day.focus_page()

    def _open_day(self, day: date) -> None:
        self.tabs.setCurrentWidget(self.day)
        self.day.show_date(day)


def run() -> None:
    app = QApplication(sys.argv)
    style.apply(app)
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom))
    log = Log()
    try:
        window = MainWindow(load_areas(), log)
        window.restore_size()
        window.show()
        window.day.focus_page()  # so you can answer with the keyboard as soon as it opens
        app.exec()
    finally:
        log.close()
