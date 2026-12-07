"""
JARVIS UI extras (Nihar Sahu): the live ACTIVITY TIMELINE and the Ctrl+K COMMAND PALETTE.

ActivityTimeline — every skill JARVIS runs shows up as a card with a live status (running / done / failed /
waiting for you), how long it took, and, for agents, each step and thought as it happens. Long jobs no longer
hide in a wall of log text: you can see what it is doing, and what it is waiting for.

CommandPalette — Ctrl+K opens a quick launcher over the HUD: type a few letters, pick a skill or one of your
recent commands with the arrow keys, Enter runs it. Deterministic picks for things you know you want, the AI
for everything else.

Both are plain PyQt6 widgets; all public methods must be called on the Qt thread (MainWindow uses signals).
"""
from __future__ import annotations

import json
import time
from difflib import SequenceMatcher
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

_STATUS = {
    "run":  ("◌", "#00f0ff", "RUNNING"),
    "ok":   ("✓", "#00ff9d", "DONE"),
    "fail": ("✕", "#ff2a5f", "FAILED"),
    "wait": ("⏸", "#ffb020", "NEEDS YOU"),
}
_SPIN = "◐◓◑◒"


def _fmt_secs(s: float) -> str:
    return f"{s:.1f}s" if s < 60 else f"{int(s // 60)}m {int(s % 60):02d}s"


class _TaskCard(QFrame):
    def __init__(self, title: str, palette, parent=None):
        super().__init__(parent)
        self.P = palette
        self.t0 = time.monotonic()
        self.t1: float | None = None
        self.status = "run"
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.icon = QLabel("◌")
        self.icon.setFont(QFont("Segoe UI Symbol", 10, QFont.Weight.Bold))
        self.icon.setFixedWidth(16)
        self.title = QLabel(title)
        self.title.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.title.setWordWrap(True)
        self.time = QLabel("0.0s")
        self.time.setFont(QFont("Consolas", 7))
        self.time.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.title, 1)
        top.addWidget(self.time, 0)
        lay.addLayout(top)
        self.steps = QLabel("")
        self.steps.setFont(QFont("Segoe UI", 7))
        self.steps.setWordWrap(True)
        self.steps.setTextFormat(Qt.TextFormat.PlainText)
        self.steps.hide()
        lay.addWidget(self.steps)
        self.summary = QLabel("")
        self.summary.setFont(QFont("Segoe UI", 7))
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.hide()
        lay.addWidget(self.summary)
        self._lines: list[str] = []
        self.restyle()

    def restyle(self):
        sym, col, _ = _STATUS[self.status]
        P = self.P()
        self.setStyleSheet(f"""
            QFrame#card {{ background: {P['PANEL']}; border: 1px solid {P['BORDER']};
                           border-left: 3px solid {col}; border-radius: 5px; }}
            QLabel {{ background: transparent; border: none; }}""")
        self.icon.setStyleSheet(f"color: {col};")
        self.title.setStyleSheet(f"color: {P['TEXT']};")
        self.time.setStyleSheet(f"color: {P['TEXT_DIM']};")
        self.steps.setStyleSheet(f"color: {P['TEXT_MED']};")
        self.summary.setStyleSheet(f"color: {col};")
        if self.status != "run":
            self.icon.setText(sym)

    def add_step(self, text: str):
        self._lines.append(text.strip()[:170])
        self.steps.setText("\n".join(self._lines[-6:]))
        self.steps.show()

    def finish(self, status: str, summary: str):
        self.status = status if status in _STATUS else "ok"
        self.t1 = time.monotonic()
        if summary:
            self.summary.setText(summary.strip()[:260])
            self.summary.show()
        self.restyle()
        self.tick(0)

    def tick(self, frame: int):
        end = self.t1 if self.t1 is not None else time.monotonic()
        self.time.setText(_fmt_secs(end - self.t0))
        if self.status == "run":
            self.icon.setText(_SPIN[frame % 4])


class ActivityTimeline(QWidget):
    """Newest task on top. Keeps the last 40 cards."""

    def __init__(self, palette, parent=None):
        super().__init__(parent)
        self.P = palette
        self.cards: dict[str, _TaskCard] = {}
        self._frame = 0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)
        head = QHBoxLayout()
        self.counter = QLabel("No tasks yet")
        self.counter.setFont(QFont("Segoe UI", 7))
        head.addWidget(self.counter, 1)
        self.clear_btn = QPushButton("CLEAR")
        self.clear_btn.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_done)
        head.addWidget(self.clear_btn)
        outer.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.box = QWidget()
        self.col = QVBoxLayout(self.box)
        self.col.setContentsMargins(0, 0, 4, 0)
        self.col.setSpacing(5)
        self.col.addStretch(1)
        self.scroll.setWidget(self.box)
        outer.addWidget(self.scroll, 1)
        self.restyle()
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._tick)
        self._tmr.start(250)

    def restyle(self):
        P = self.P()
        self.setStyleSheet("background: transparent;")
        self.counter.setStyleSheet(f"color: {P['TEXT_DIM']}; background: transparent;")
        self.clear_btn.setStyleSheet(f"""QPushButton {{ color: {P['TEXT_DIM']}; background: transparent; border: none; }}
                                         QPushButton:hover {{ color: {P['PRI']}; }}""")
        self.scroll.setStyleSheet(f"""QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; }}
            QScrollBar::handle:vertical {{ background: {P['BORDER']}; border-radius: 3px; min-height: 20px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}""")
        self.box.setStyleSheet("background: transparent;")
        for c in self.cards.values():
            c.restyle()

    # public API -------------------------------------------------------------
    def start(self, task_id: str, title: str):
        old = self.cards.pop(task_id, None)
        if old:
            old.setParent(None)
            old.deleteLater()
        card = _TaskCard(title, self.P)
        self.cards[task_id] = card
        self.col.insertWidget(0, card)
        while len(self.cards) > 40:
            k = next(iter(self.cards))
            c = self.cards.pop(k)
            c.setParent(None)
            c.deleteLater()
        self.scroll.verticalScrollBar().setValue(0)
        self._count()

    def step(self, task_id: str, text: str):
        c = self.cards.get(task_id)
        if c is None:
            self.start(task_id, "Task")
            c = self.cards[task_id]
        c.add_step(text)

    def end(self, task_id: str, status: str, summary: str):
        c = self.cards.get(task_id)
        if c is None:
            self.start(task_id, summary[:60] or "Task")
            c = self.cards[task_id]
        c.finish(status, summary)
        self._count()

    def clear_done(self):
        for k in [k for k, c in self.cards.items() if c.status in ("ok", "fail")]:
            c = self.cards.pop(k)
            c.setParent(None)
            c.deleteLater()
        self._count()

    def _count(self):
        run = sum(c.status == "run" for c in self.cards.values())
        wait = sum(c.status == "wait" for c in self.cards.values())
        done = sum(c.status in ("ok", "fail") for c in self.cards.values())
        parts = [f"{run} running"] if run else []
        if wait:
            parts.append(f"{wait} need you")
        parts.append(f"{done} finished")
        self.counter.setText(" · ".join(parts) if self.cards else "No tasks yet")

    def _tick(self):
        self._frame += 1
        for c in self.cards.values():
            if c.status == "run":
                c.tick(self._frame)


# ── command palette ──────────────────────────────────────────────────────────
_RECENT_FILE = Path(__file__).resolve().parent / "memory" / "palette_recent.json"

QUICK = [
    ("🌐", "Web agent", "Research or do a job on websites by itself", "Use the web agent to "),
    ("📈", "Trading Desk: analyze", "Desk call, analysts and stop/target for a stock", "Trading desk analysis of "),
    ("📊", "Trading Desk: scan India", "Strongest and weakest Indian stocks", "Scan Indian stocks on the trading desk"),
    ("🧭", "Trading Desk: NIFTY", "Latest NIFTY 50 price", "What is NIFTY at right now on the trading desk?"),
    ("🖥️", "What's on my screen?", "Look at the screen and explain it", "Look at my screen and tell me what you see"),
    ("📝", "Summarise clipboard", "Summarise the copied text", "Summarise what I copied"),
    ("↩️", "Undo", "Take back the last change JARVIS made", "Undo the last thing you did"),
    ("⏹", "Stop the web agent", "Stop a running web job", "Stop the web agent"),
    ("💡", "System status", "CPU, RAM, battery, temperature", "Give me a system status report"),
]


def _score(q: str, hay: str) -> float:
    q, hay = q.lower().strip(), hay.lower()
    if not q:
        return 1.0
    if hay.startswith(q):
        return 3.0
    if q in hay:
        return 2.0 + 1.0 / (1 + hay.index(q))
    words = q.split()
    if all(w in hay for w in words):
        return 1.5
    return SequenceMatcher(None, q, hay[: max(len(q) * 2, 12)]).ratio()


class CommandPalette(QWidget):
    """Overlay launcher. Emits `run(text)` with the command to send to the assistant."""
    run = pyqtSignal(str)

    def __init__(self, palette, get_skills, parent=None):
        super().__init__(parent)
        self.P = palette
        self.get_skills = get_skills        # () -> list[(name, description)]
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.hide()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 10)
        lay.setSpacing(8)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Type a command, a skill, or a question…   (Enter to run, Esc to close)")
        self.edit.setFont(QFont("Segoe UI", 11))
        self.edit.textChanged.connect(self._filter)
        self.edit.returnPressed.connect(self._accept)
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit)
        self.list = QListWidget()
        self.list.setFont(QFont("Segoe UI", 9))
        self.list.itemActivated.connect(lambda _: self._accept())
        lay.addWidget(self.list, 1)
        self.hint = QLabel("↑↓ choose · Enter run · Tab fill · Esc close")
        self.hint.setFont(QFont("Segoe UI", 7))
        lay.addWidget(self.hint)
        self._items: list[tuple] = []
        self.restyle()

    def restyle(self):
        P = self.P()
        self.setStyleSheet(f"""
            CommandPalette, QWidget#pal {{ background: {P['PANEL']}; }}
            QLineEdit {{ background: {P['DARK']}; color: {P['WHITE']}; border: 1px solid {P['PRI']};
                         border-radius: 6px; padding: 8px 10px; }}
            QListWidget {{ background: transparent; color: {P['TEXT']}; border: none; outline: none; }}
            QListWidget::item {{ padding: 6px 8px; border-radius: 5px; }}
            QListWidget::item:selected {{ background: {P['PRI_GHO']}; color: {P['WHITE']};
                                          border: 1px solid {P['PRI_DIM']}; }}
            QLabel {{ color: {P['TEXT_DIM']}; background: transparent; }}""")
        self.setObjectName("pal")
        self.setStyleSheet(self.styleSheet() + f"\nQWidget#pal {{ border: 1px solid {P['PRI_DIM']}; border-radius: 10px; }}")

    # data ---------------------------------------------------------------------
    def _recent(self) -> list[str]:
        try:
            return json.loads(_RECENT_FILE.read_text(encoding="utf-8"))[:30]
        except Exception:
            return []

    def remember(self, text: str):
        r = [x for x in self._recent() if x.lower() != text.lower()]
        r.insert(0, text)
        try:
            _RECENT_FILE.parent.mkdir(parents=True, exist_ok=True)
            _RECENT_FILE.write_text(json.dumps(r[:30], ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def _all(self) -> list[tuple]:
        items = [("🕘", t, "Recent", t) for t in self._recent()[:8]]
        items += list(QUICK)
        try:
            for name, desc in self.get_skills():
                items.append(("🧩", name.replace("_", " "), (desc or "")[:90], f"Use {name.replace('_', ' ')}: "))
        except Exception:
            pass
        return items

    def _filter(self, q: str = ""):
        q = self.edit.text()
        scored = sorted(((max(_score(q, it[1]), _score(q, it[2]) * 0.8), i, it) for i, it in enumerate(self._all())),
                        key=lambda x: (-x[0], x[1]))
        self._items = [it for s, _, it in scored if s > 0.45][:40]
        self.list.clear()
        if q.strip():
            self._items.insert(0, ("✨", f"Ask: {q.strip()}", "Send to the assistant as typed", q.strip()))
        for icon, title, desc, _ in self._items:
            it = QListWidgetItem(f"{icon}  {title}\n      {desc}")
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    # behaviour ----------------------------------------------------------------
    def open(self):
        p = self.parentWidget()
        if p:
            w = min(640, p.width() - 40)
            h = min(440, p.height() - 80)
            self.setGeometry((p.width() - w) // 2, 70, w, h)
        self.edit.clear()
        self._filter()
        self.show()
        self.raise_()
        self.edit.setFocus()

    def _accept(self):
        row = self.list.currentRow()
        typed = self.edit.text().strip()
        if 0 <= row < len(self._items):
            cmd = self._items[row][3]
            if cmd.endswith((" ", ": ")):                  # a template: let the user finish it
                self.edit.setText(cmd)
                self.edit.setFocus()
                self.list.clear()
                self._items = []
                return
        else:
            cmd = typed
        if not cmd:
            return
        self.remember(cmd)
        self.hide()
        self.run.emit(cmd)

    def eventFilter(self, obj, ev):
        from PyQt6.QtCore import QEvent
        if obj is self.edit and ev.type() == QEvent.Type.KeyPress:
            k = ev.key()
            if k == Qt.Key.Key_Escape:
                self.hide()
                return True
            if k in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.list.count():
                r = self.list.currentRow() + (1 if k == Qt.Key.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(self.list.count() - 1, r)))
                return True
            if k == Qt.Key.Key_Tab and 0 <= self.list.currentRow() < len(self._items):
                self.edit.setText(self._items[self.list.currentRow()][3])
                return True
        return super().eventFilter(obj, ev)
