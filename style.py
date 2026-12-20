"""Look of the GUI: colours, sizes and the score bar.

White, purple (actions) and light pink (accents). Red, orange and green are
kept for telling whether something is going badly, so-so or well.
"""

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from model import GOOD_THRESHOLD

ARROW = (Path(__file__).resolve().parent / "arrow.svg").as_posix()

BACKGROUND = "#f8f5fd"
WHITE = "#ffffff"
TEXT = "#2a2140"
SOFT_TEXT = "#6a6080"
PURPLE = "#6b3fa0"
DARK_PURPLE = "#542f82"
LIGHT_PURPLE = "#eee6f9"
BORDER = "#ddd2ee"
PINK = "#f4a9cf"

RED = "#e05a4f"
LIGHT_RED = "#ee8b80"
ORANGE = "#f5ab4a"
LIGHT_GREEN = "#9fd48f"
GREEN = "#3f9d54"

# Score bands: (legend text, colour).
BANDS = (("0%", RED), ("1–49%", LIGHT_RED), (f"50–{round(GOOD_THRESHOLD * 100) - 1}%", ORANGE),
         (f"{round(GOOD_THRESHOLD * 100)}–99%", LIGHT_GREEN), ("100%", GREEN))


def score_color(p: float | None) -> QColor | None:
    if p is None:
        return None
    band = 0 if p == 0 else 1 if p < 0.5 else 2 if p < GOOD_THRESHOLD else 3 if p < 1 else 4
    return QColor(BANDS[band][1])


SHEET = f"""
QWidget {{ font-size: 17px; color: {TEXT}; }}
QMainWindow, QDialog, QWidget#background {{ background: {BACKGROUND}; }}
QToolTip {{ background: {WHITE}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px; }}

/* Text */
QLabel#title {{ font-size: 28px; font-weight: bold; color: {DARK_PURPLE}; }}
QLabel#section {{ font-size: 20px; font-weight: bold; color: {PURPLE}; }}
QLabel#area {{ font-size: 21px; font-weight: 600; color: {PURPLE}; }}
QLabel#question {{ font-size: 38px; font-weight: bold; }}
QLabel#strong {{ font-size: 20px; font-weight: bold; }}
QLabel#tactic {{ font-size: 24px; font-weight: 600; }}
QLabel#hint {{ color: {SOFT_TEXT}; }}
QLabel#good, QLabel#fair, QLabel#neutral {{
    font-size: 20px; font-weight: bold; padding: 14px 18px; border-radius: 10px;
}}
QLabel#good {{ background: #dff2df; color: #1f5f2e; }}
QLabel#fair {{ background: #fdebd0; color: #7a4600; }}
QLabel#neutral {{ background: {LIGHT_PURPLE}; color: {DARK_PURPLE}; }}

/* Cards */
QFrame#card {{ background: {WHITE}; border: 1px solid {BORDER}; border-radius: 16px; }}
QFrame#highlighted {{ background: {WHITE}; border: 2px solid {PINK}; border-radius: 16px; }}
QScrollArea {{ background: transparent; border: none; }}

/* Tabs */
QTabWidget::pane {{ border: none; background: {BACKGROUND}; }}
QTabWidget::tab-bar {{ alignment: center; }}
QTabBar::tab {{
    font-size: 19px; font-weight: 600; color: {SOFT_TEXT}; background: transparent;
    padding: 16px 30px 12px 30px; border-bottom: 4px solid transparent;
}}
QTabBar::tab:hover {{ color: {PURPLE}; border-bottom-color: {BORDER}; }}
QTabBar::tab:selected {{ color: {DARK_PURPLE}; border-bottom-color: {PINK}; }}

/* Buttons */
QPushButton {{
    background: {WHITE}; color: {PURPLE}; font-weight: 600;
    border: 2px solid {BORDER}; border-radius: 10px; padding: 9px 18px;
}}
QPushButton:hover {{ background: {LIGHT_PURPLE}; }}
QPushButton:focus {{ border-color: {PURPLE}; }}
QPushButton:disabled {{ color: #a9a0ba; background: #f3f0f8; }}
QPushButton#primary {{ background: {PURPLE}; color: {WHITE}; border-color: {PURPLE}; }}
QPushButton#primary:hover {{ background: {DARK_PURPLE}; }}
QPushButton#primary:focus {{ border-color: {PINK}; }}
QPushButton#primary:disabled {{ background: #c9b9df; border-color: #c9b9df; }}
QPushButton#yes, QPushButton#no {{
    font-size: 28px; font-weight: bold; padding: 24px 0; min-width: 230px;
    border-radius: 16px; border: 4px solid transparent;
}}
QPushButton#yes {{ background: #d3eed3; color: #1f5f2e; }}
QPushButton#yes:hover {{ background: #b9e3ba; }}
QPushButton#yes:checked {{ background: {LIGHT_GREEN}; border-color: {GREEN}; }}
QPushButton#no {{ background: #fbdcd8; color: #8c2a20; }}
QPushButton#no:hover {{ background: #f7c5bf; }}
QPushButton#no:checked {{ background: {LIGHT_RED}; border-color: {RED}; }}

/* Fields */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox {{
    background: {WHITE}; border: 2px solid {BORDER}; border-radius: 10px; padding: 9px 12px;
    selection-background-color: {PURPLE}; selection-color: {WHITE};
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {PURPLE};
}}
QComboBox::drop-down, QDateEdit::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right; width: 34px; border: none;
}}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url("{ARROW}"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {WHITE}; border: 1px solid {BORDER}; outline: none; }}
QLineEdit#note {{ font-size: 21px; padding: 14px 16px; }}

/* Tables and lists */
QTableWidget, QListWidget, QTreeWidget {{
    background: {WHITE}; border: 1px solid {BORDER}; border-radius: 12px; padding: 6px;
    gridline-color: {WHITE}; outline: none;
}}
QListWidget::item {{ padding: 8px; border-radius: 6px; }}
QTreeWidget::item {{ padding: 8px 4px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {BACKGROUND}; color: {TEXT}; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {LIGHT_PURPLE}; color: {DARK_PURPLE}; }}
QHeaderView {{ background: {WHITE}; }}
QHeaderView::section {{
    background: {WHITE}; color: {DARK_PURPLE}; border: none; padding: 6px 2px; font-size: 15px;
}}
QHeaderView::section:vertical {{ font-size: 17px; font-weight: 600; padding: 4px 12px; }}
QTreeWidget QHeaderView::section {{ font-size: 17px; font-weight: 600; padding: 8px; }}
QTableCornerButton::section {{ background: {WHITE}; border: none; }}

QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {LIGHT_PURPLE}; }}
QCalendarWidget QToolButton {{
    background: transparent; color: {DARK_PURPLE}; font-weight: 600; border: none; padding: 8px;
}}
QCalendarWidget QToolButton:hover {{ background: {WHITE}; border-radius: 6px; }}

QScrollBar:vertical {{ background: transparent; width: 14px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #c9b9df; border-radius: 5px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {PURPLE}; }}
QScrollBar:horizontal {{ background: transparent; height: 14px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #c9b9df; border-radius: 5px; min-width: 40px; }}
QScrollBar::handle:horizontal:hover {{ background: {PURPLE}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def apply(app: QApplication) -> None:
    """Own light theme, even if the desktop is in dark mode."""
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.Window, BACKGROUND), (QPalette.WindowText, TEXT), (QPalette.Base, WHITE),
        (QPalette.AlternateBase, BACKGROUND), (QPalette.Text, TEXT), (QPalette.Button, WHITE),
        (QPalette.ButtonText, TEXT), (QPalette.ToolTipBase, WHITE), (QPalette.ToolTipText, TEXT),
        (QPalette.PlaceholderText, "#8d84a0"), (QPalette.Highlight, PURPLE),
        (QPalette.HighlightedText, WHITE), (QPalette.Link, PURPLE),
        (QPalette.Light, WHITE), (QPalette.Midlight, LIGHT_PURPLE), (QPalette.Mid, BORDER),
        (QPalette.Dark, SOFT_TEXT),
    ):
        palette.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor("#a9a0ba"))
    app.setPalette(palette)
    app.setStyleSheet(SHEET)


class Bar(QWidget):
    """Rounded horizontal bar; by default, in the colour that matches the score."""

    def __init__(self, value: float | None = None, color: str | None = None, height: int = 18):
        super().__init__()
        self._value = value
        self._color = color
        self.setFixedHeight(height)
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_value(self, value: float) -> None:
        self._value = value
        self.update()

    def paintEvent(self, _) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        painter.fillPath(shape, QColor(LIGHT_PURPLE))
        if self._value:
            rect.setWidth(max(rect.width() * self._value, rect.height()))
            fill = QPainterPath()
            fill.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
            painter.setPen(Qt.NoPen)
            painter.fillPath(fill, QColor(self._color) if self._color else score_color(self._value))
