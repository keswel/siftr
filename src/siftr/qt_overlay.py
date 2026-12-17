"""A passive Qt overlay for a Windows desktop listener."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget


class Preview(QFrame):
    changed = Signal(str, object)

    def __init__(self):
        super().__init__(
            None,
            Qt.ToolTip
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.visible = False
        self.setStyleSheet(
            "QFrame { background: #13283c; border-radius: 7px; } QLabel { color: #f4f8fc; font: 10pt 'Segoe UI'; }"
        )
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(14, 12, 14, 12)
        self.changed.connect(self._apply, Qt.QueuedConnection)

    def show(self, text="Ready", rows=(), footer=""):
        self.visible = True
        self.changed.emit("show", (text, rows, footer))

    def update_text(self, text, rows=(), footer=""):
        self.changed.emit("update", (text, rows, footer))

    def hide(self):
        self.visible = False
        self.changed.emit("hide", ())

    def _apply(self, op, args):
        if op == "hide":
            super().hide()
            return
        while self.box.count():
            old = self.box.takeAt(0).widget()
            old.hide()
            old.deleteLater()

        def label(text, color="overlay_text"):
            item = QLabel()
            item.setTextFormat(Qt.PlainText)
            item.setText(str(text))
            palette = {"warning": "#ffce75", "muted": "#adc6d9"}
            item.setStyleSheet("color:" + palette.get(color, "#f4f8fc"))
            return item

        text, rows, footer = args
        self.box.addWidget(label(text))
        if rows:
            table = QWidget()
            grid = QGridLayout(table)
            grid.setContentsMargins(0, 4, 0, 4)
            for i, (row, color) in enumerate(rows):
                for j, value in enumerate(row):
                    grid.addWidget(label(value, color), i, j)
            self.box.addWidget(table)
        if footer:
            self.box.addWidget(label(footer, "muted"))
        self.adjustSize()
        pos = QCursor.pos()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(
            max(area.left(), min(pos.x() + 12, area.right() - self.width())),
            max(area.top(), min(pos.y() + 12, area.bottom() - self.height())),
        )
        if op == "show":
            super().show()
