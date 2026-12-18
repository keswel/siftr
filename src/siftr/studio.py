"""Local, review-first desktop data entry."""

import json
import sys
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

if sys.platform == "win32":
    # Load six.moves before Qt installs its module introspection hook.
    try:
        import pynput.keyboard  # noqa: F401
    except ImportError:
        pass

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import PasteQueue, WindowTarget, invoice, listen
from .mapping import read_csv, validate_rows
from .qt_overlay import Preview
from .testing import RecordingKeyboard


def button(text, action, primary=False):
    control = QPushButton(text)
    control.setProperty("primary", primary)
    control.clicked.connect(action)
    return control


def caption(text, kind=""):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setObjectName(kind)
    label.setWordWrap(True)
    return label


def card(parent):
    widget = QFrame()
    widget.setObjectName("card")
    parent.addWidget(widget)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    return layout


class Studio(QMainWindow):
    loaded = Signal(object)
    message = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("siftr   /   Data entry")
        self.resize(1120, 740)
        self.setMinimumSize(890, 610)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.loading = False
        self.queue = None
        self.session = ExitStack()
        self.overlay = Preview()
        self.names = []
        self.is_invoice = False
        self.source = None
        self.completed = deque()
        self.loaded.connect(self.finish_load)
        self.setStyleSheet("""
            QWidget {font: 10pt 'Segoe UI'; color:#182c42;}
            QMainWindow, QWidget#root {background:#eff3f6;}
            QFrame#card {background:white; border:1px solid #d7e0e6; border-radius:10px;}
            QLabel#logo {font: bold 23pt 'Segoe UI'; color:#146252;}
            QLabel#section {font: 600 13pt 'Segoe UI';}
            QLabel#muted {color:#50677c;}
            QLabel#status {background:#183348;color:white;padding:10px;border-radius:6px;}
            QPushButton {padding:8px 13px; border:1px solid #c6d3dd; border-radius:6px;background:white;font-weight:600;}
            QPushButton:hover {background:#e0efeb;}
            QPushButton[primary="true"] {background:#116b59;color:white;border:1px solid #116b59;}
            QPushButton[primary="true"]:hover {background:#085847;}
            QPushButton:disabled {color:#7d8f9c;background:#e9edf0;border-color:#e0e4ea;}
            QLineEdit,QComboBox,QSpinBox {background:white;border:1px solid #beced8;border-radius:5px;padding:6px;}
            QTableWidget {border:1px solid #dae3ea;gridline-color:#e2e9ee;alternate-background-color:#f6f9fa;background:white;selection-background-color:#c5e9dd;selection-color:#132d34;}
            QHeaderView::section {background:#ecf2f5;border:none;padding:7px;font-weight:600;}
        """)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        box = QVBoxLayout(root)
        box.setContentsMargins(24, 16, 24, 18)
        box.setSpacing(12)
        bar = QHBoxLayout()
        box.addLayout(bar)
        bar.addWidget(caption("siftr", "logo"))
        bar.addWidget(caption("   /   Data entry", "muted"))
        bar.addStretch()
        self.ocr = QCheckBox("Use local OCR")
        self.ocr.setChecked(sys.platform == "win32")
        self.ocr.setVisible(sys.platform == "win32")
        self.ocr.setToolTip(
            "Use Windows OCR for the next invoice. Uncheck for embedded PDF text."
        )
        self.open_pdf = button("Open invoice", lambda: self.choose(True), True)
        self.open_csv = button("Open CSV", lambda: self.choose(False))
        self.demo = button("Try sample", self.sample)
        for w in (self.demo, self.open_csv, self.ocr, self.open_pdf):
            bar.addWidget(w)
        split = QSplitter()
        box.addWidget(split, 1)
        left = card(split)
        self.source_label = caption("1   Review records", "section")
        left.addWidget(self.source_label)
        self.notes = caption(
            "Open a CSV or a PDF invoice. All processing stays on this computer.",
            "muted",
        )
        left.addWidget(self.notes)
        self.grid = QTableWidget()
        self.grid.setAlternatingRowColors(True)
        self.grid.horizontalHeader().setMinimumSectionSize(112)
        self.grid.horizontalHeader().setStretchLastSection(True)
        self.grid.itemChanged.connect(self.invalidate)
        left.addWidget(self.grid, 3)
        self.review = QCheckBox("I checked the invoice fields against the original PDF")
        self.review.hide()
        left.addWidget(self.review)
        self.trace = caption("Preview the keys before enabling desktop input.", "muted")
        self.trace.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left.addWidget(self.trace)
        right = card(split)
        right.addWidget(caption("2   Map fields", "section"))
        right.addWidget(
            caption(
                "Positions start at 1. Leave gaps to skip cells. Set 0 to omit a field.",
                "muted",
            )
        )
        self.mapping = QTableWidget(0, 2)
        self.mapping.setHorizontalHeaderLabels(["Source field", "Position"])
        self.mapping.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.mapping.verticalHeader().hide()
        self.mapping.verticalHeader().setDefaultSectionSize(39)
        self.mapping.setEditTriggers(QAbstractItemView.NoEditTriggers)
        right.addWidget(self.mapping, 1)
        profiles = QHBoxLayout()
        right.addLayout(profiles)
        self.save = button("Save mapping", lambda: self.profile(True))
        self.load = button("Load mapping", lambda: self.profile(False))
        profiles.addWidget(self.save)
        profiles.addWidget(self.load)
        right.addWidget(caption("3   Choose destination", "section"))
        self.mode = QComboBox()
        self.mode.addItems(["Excel rows", "Form"])
        self.mode.currentIndexChanged.connect(self.invalidate)
        right.addWidget(self.mode)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Unique part of the window title")
        self.title.textChanged.connect(self.invalidate)
        right.addWidget(self.title)
        controls = QGridLayout()
        self.preview = button("Preview", self.preview_keys)
        self.arm = button("Arm hotkeys", self.activate, True)
        self.stop = button("Disarm", self.disarm)
        for i, w in enumerate((self.preview, self.arm, self.stop)):
            controls.addWidget(w, 0, i)
        right.addLayout(controls)
        split.setSizes([670, 390])
        self.status = caption(
            "Ready   /   Start with Try sample to explore without typing.", "status"
        )
        box.addWidget(self.status)
        self.message.connect(self.status.setText)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(150)
        self.update_controls()

    def update_controls(self):
        free = self.queue is None and not self.loading
        for w in (self.demo, self.ocr, self.open_csv, self.open_pdf):
            w.setEnabled(free)
        for w in (
            self.save,
            self.load,
            self.arm,
            self.preview,
            self.grid,
            self.mapping,
            self.title,
            self.mode,
            self.review,
        ):
            w.setEnabled(free and bool(self.names))
        self.stop.setEnabled(self.queue is not None)

    def invalidate(self, *_):
        self.trace.setText("Preview the current mapping before typing.")
        self.review.setChecked(False)

    def sample(self):
        self.set_rows(
            [
                {"Item": "Pencil", "Quantity": "12"},
                {"Item": "Notebook", "Quantity": "3"},
            ],
            "Sample inventory",
        )
        self.mapping.cellWidget(1, 1).setValue(3)
        self.preview_keys()

    def choose(self, pdf):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open data", "", "PDF (*.pdf)" if pdf else "CSV (*.csv)"
        )
        if path:
            self.open_file(Path(path), pdf)

    def open_file(self, path, pdf):
        self.loading = True
        self.update_controls()
        self.status.setText("Reading locally...")
        ocr = self.ocr.isChecked()

        def read():
            if pdf:
                row, warnings = invoice.extract(path, ocr=ocr)
                return (
                    [row],
                    path.name,
                    ("Windows OCR" if ocr else "Embedded text"),
                    warnings,
                )
            return read_csv(path), path.name, "", []

        self.pool.submit(read).add_done_callback(self.loaded.emit)

    def finish_load(self, future):
        self.loading = False
        self.update_controls()
        if (error := future.exception()) is not None:
            self.status.setText(f"Import failed. Previous table unchanged. {error}")
            return
        self.set_rows(*future.result())

    def set_rows(self, rows, name, method="", warnings=()):
        self.names = list(rows[0])
        self.is_invoice = bool(method)
        self.source_label.setText(f"1   {name}   /   {len(rows)} record(s)")
        self.notes.setText(
            "   ".join([method, *warnings])
            if method
            else "Double-click a cell to edit. Preview shows the first pending row."
        )
        self.review.setVisible(self.is_invoice)
        self.grid.clear()
        self.grid.setColumnCount(len(self.names))
        self.grid.setHorizontalHeaderLabels(self.names)
        self.grid.setRowCount(len(rows))
        self.mapping.setRowCount(len(self.names))
        for j, key in enumerate(self.names):
            self.mapping.setItem(j, 0, QTableWidgetItem(key))
            pos = QSpinBox()
            pos.setRange(0, 128)
            pos.setValue(j + 1)
            pos.valueChanged.connect(self.invalidate)
            self.mapping.setCellWidget(j, 1, pos)
            for i, row in enumerate(rows):
                self.grid.setItem(i, j, QTableWidgetItem(row[key]))
        self.grid.resizeColumnsToContents()
        self.title.clear()
        self.mode.setCurrentIndex(0)
        self.invalidate()
        self.update_controls()
        self.status.setText(
            "Review the values and destination positions. No keys have been sent."
        )

    def positions(self):
        return {
            key: self.mapping.cellWidget(i, 1).value()
            for i, key in enumerate(self.names)
        }

    def profile(self, save):
        picker = QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        name, _ = picker(self, "Mapping", "", "JSON (*.json)")
        if not name:
            return
        try:
            path = Path(name)
            if save:
                path.write_text(
                    json.dumps(
                        {
                            "positions": self.positions(),
                            "mode": self.mode.currentText(),
                            "target": self.title.text(),
                        },
                        indent=2,
                    ),
                    encoding="utf8",
                )
            else:
                self.apply_profile(json.loads(path.read_text(encoding="utf8")))
            self.status.setText(
                "Mapping saved without row values."
                if save
                else "Loaded mapping. Check the target title."
            )
        except (ValueError, OSError, KeyError, TypeError) as error:
            self.status.setText(f"Mapping error: {error}")

    def apply_profile(self, data):
        pos = data["positions"]
        if (
            not isinstance(pos, dict)
            or set(pos) != set(self.names)
            or data["mode"] not in ("Excel rows", "Form")
            or not isinstance(data["target"], str)
        ):
            raise ValueError("The mapping must match this table.")
        from .mapping import make_layout

        make_layout(pos, data["mode"] == "Excel rows")
        self.mode.setCurrentText(data["mode"])
        self.title.setText(data["target"])
        for i, key in enumerate(self.names):
            self.mapping.cellWidget(i, 1).setValue(pos[key])

    def plan(self):
        rows = [
            {key: self.grid.item(i, j).text() for j, key in enumerate(self.names)}
            for i in range(self.grid.rowCount())
        ]
        if not rows:
            raise ValueError("Open new records to continue.")
        if self.is_invoice and (issues := invoice.validate(rows[0])):
            raise ValueError(" ".join(issues))
        layout = validate_rows(rows, self.positions(), self.mode.currentIndex() == 0)
        keyboard = RecordingKeyboard()
        layout.write(rows[:1], keyboard, delay=0)
        text = "".join(
            v if k == "char" else f"  [{v[4:]}]  "
            for k, v in keyboard.events
            if k != "release"
        )
        self.trace.setText("First row   /   " + text[:450])
        return rows, layout

    def preview_keys(self):
        try:
            self.plan()
            self.status.setText("Preview only. No keyboard input sent.")
        except ValueError as error:
            self.status.setText(str(error))

    def activate(self):
        try:
            rows, layout = self.plan()
            if self.is_invoice and not self.review.isChecked():
                raise ValueError(
                    "Check the fields against the invoice and tick the review box."
                )
            target = WindowTarget(
                self.title.text().strip(), "XLMAIN" if layout.end else None
            )
            queue = PasteQueue(layout, report=self.message.emit, on_pasted=self.done)
            queue.overlay = self.overlay
            for row in rows:
                queue.enqueue(row)
            self.session.enter_context(listen(queue, target=target, show_overlay=False))
        except (ValueError, ImportError, OSError, RuntimeError) as error:
            self.status.setText(str(error))
            return
        self.queue = queue
        self.update_controls()
        self.status.setText(
            "Armed   /   Focus the first cell or field. Left Ctrl + left Shift types "
            + ("all rows." if layout.end else "one form.")
            + " Esc interrupts."
        )

    def done(self, _):
        self.completed.append(True)

    def poll(self):
        if self.queue is None:
            return
        while self.completed:
            self.grid.removeRow(0)
            self.completed.popleft()
            self.status.setText(f"Typed a record. {self.grid.rowCount()} left.")
        if not len(self.queue):
            self.disarm()

    def disarm(self):
        self.session.close()
        self.queue = None
        self.overlay.hide()
        while self.completed:
            self.grid.removeRow(0)
            self.completed.popleft()
        if not self.grid.rowCount():
            self.names = []
        self.invalidate()
        self.update_controls()
        self.status.setText(
            f"Disarmed   /   {self.grid.rowCount()} untyped records remain."
        )

    def closeEvent(self, event):
        if self.loading:
            event.ignore()
            return
        self.disarm()
        self.pool.shutdown()
        self.overlay.close()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = Studio()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
