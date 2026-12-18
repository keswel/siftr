import sys
from pathlib import Path
from time import monotonic, sleep

from siftr.mapping import read_csv
from siftr.studio import QApplication, Studio, invoice, main


def check():
    app = QApplication([])
    window = Studio()
    window.sample()
    window.plan()
    window.title.setText("siftr smoke test destination")
    window.activate()
    if window.queue is None:
        return 3
    window.disarm()
    path = Path(sys.executable).parent / "examples" / "invoice.pdf"
    for mode in (window.ocr.isChecked(), False):
        window.ocr.setChecked(mode)
        window.open_file(path, True)
        deadline = monotonic() + 30
        while window.loading and monotonic() < deadline:
            app.processEvents()
            sleep(0.01)
        if (
            window.loading
            or not window.is_invoice
            or mode != ("Windows OCR" in window.notes.text())
        ):
            return 2
        rows, _ = window.plan()
        row = rows[0]
        if row != read_csv(path.with_suffix(".csv"))[0] or invoice.validate(row):
            return 1
    window.close()
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(check() if sys.argv[1:] == ["--check"] else main())
