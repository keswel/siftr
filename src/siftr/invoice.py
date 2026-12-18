"""Read labeled fields on English-language USD invoices, entirely offline."""

import re
import sys
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from threading import Lock

FIELDS = ("vendor", "invoice_number", "invoice_date", "due_date", "total")
_PDFIUM_LOCK = Lock()

_LABEL = re.compile(
    r"^(?:(?P<vendor>vendor|supplier|from)"
    r"|(?P<invoice_number>invoice\s*(?:number|no\.?|#|id))"
    r"|(?P<invoice_date>invoice date|date issued|issue date)"
    r"|(?P<due_date>due date|payment due)"
    r"|(?P<total>(?:grand |invoice )?total(?: due)?|amount due|balance due))"
    r"(?=[:\s]|$)\s*:?\s*",
    re.IGNORECASE,
)
_MONEY = re.compile(
    r"(?:USD\s*)?\$?\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{2})?)",
    re.IGNORECASE,
)


def _problem(key, value):
    label = key.replace("_", " ").capitalize()
    if not value.strip():
        return f"{label} is missing."
    if not value.isprintable() or value.lstrip().startswith(("=", "+", "-", "@")):
        return f"{label} must be plain text."
    if key.endswith("_date"):
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            return f"{label} must be a valid YYYY-MM-DD date."
    if key == "total" and (
        not re.fullmatch(r"[0-9]+\.[0-9]{2}", value) or not value.strip("0.")
    ):
        return "Total must be a positive USD amount with two decimal places."
    return None


def validate(record: dict[str, str]) -> list[str]:
    """Check the edited values before they go to a keyboard."""
    errors = [
        problem for key in FIELDS if (problem := _problem(key, record.get(key, "")))
    ]
    if not errors and record["due_date"] < record["invoice_date"]:
        errors.append("Due date precedes the invoice date.")
    return errors


def _normalize(key, raw):
    if key == "total":
        match = _MONEY.fullmatch(raw)
        if match:
            amount = match[1].replace(",", "")
            return amount if "." in amount else amount + ".00"
    if key.endswith("_date"):
        for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y"):
            try:
                return datetime.strptime(raw, fmt).date().isoformat()
            except ValueError:
                continue
    return raw


def parse(text: str) -> tuple[dict[str, str], list[str]]:
    """Only use labeled values. Different candidates require manual review."""
    candidates = {k: set() for k in FIELDS}
    for line in text.splitlines():
        line = line.strip()
        match = _LABEL.match(line)
        if match:
            key = match.lastgroup
            candidates[key].add(_normalize(key, line[match.end() :].strip()))
    record = dict.fromkeys(FIELDS, "")
    warnings = []
    for key, values in candidates.items():
        if len(values) > 1:
            warnings.append(
                f"Conflicting values for {key.replace('_', ' ')}. Enter the correct value manually."
            )
            continue
        value = next(iter(values), "")
        problem = _problem(key, value)
        if problem:
            warnings.append(problem)
        else:
            record[key] = value
    if record["due_date"] and record["due_date"] < record["invoice_date"]:
        warnings.append("Due date precedes the invoice date.")
    return record, warnings


def _ocr_lines(result):
    # Windows can split right-aligned amounts into a separate column.
    lines = [
        (line.text, line.words[0].bounding_rect) for line in result.lines if line.words
    ]
    for text, box in lines:
        if _LABEL.fullmatch(text.strip()):
            neighbors = [
                other
                for other, rect in lines
                if rect.x > box.x
                and abs(rect.y + rect.height / 2 - box.y - box.height / 2)
                < box.height / 2
            ]
            if len(neighbors) == 1:
                text += " " + neighbors[0]
        yield text


def _recognize(path):
    if sys.platform != "win32":
        raise ValueError("Local OCR requires Windows.")
    try:
        import pypdfium2 as pdf
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
    except ImportError as exc:
        raise ValueError("Install siftr[studio] for Windows OCR.") from exc

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise ValueError("Install Windows OCR for your preferred language.")
    with _PDFIUM_LOCK, pdf.PdfDocument(path) as document:
        for i in range(len(document)):
            with closing(document[i]) as page:
                scale = min(2, 3000 / max(page.get_size()))
                with closing(page.render(scale=scale, grayscale=True)) as bitmap:
                    with closing(DataWriter()) as writer:
                        writer.write_bytes(bytes(bitmap.buffer))
                        image = SoftwareBitmap.create_copy_from_buffer(
                            writer.detach_buffer(),
                            BitmapPixelFormat.GRAY8,
                            bitmap.width,
                            bitmap.height,
                        )
                    with closing(image):
                        yield from _ocr_lines(engine.recognize_async(image).get())


def extract(path, *, ocr=sys.platform == "win32") -> tuple[dict[str, str], list[str]]:
    """Use local Windows OCR by default on Windows. Set ocr=False for PDF text."""
    path = Path(path)
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError as exc:
        raise ValueError("Install siftr[studio] to read PDF invoices.") from exc

    try:
        if ocr:
            record, warnings = parse("\n".join(_recognize(path)))
            warnings.insert(
                0, "Windows OCR was used. Check each value against the original."
            )
            return record, warnings
        with path.open("rb") as source:
            reader = PdfReader(source)
            if reader.is_encrypted:
                raise ValueError("Open an unencrypted copy of the invoice.")
            text = "\n".join(page.extract_text() for page in reader.pages)
    except (
        PyPdfError,
        OSError,
        RuntimeError,
        IndexError,
        KeyError,
        ZeroDivisionError,
    ) as exc:
        raise ValueError(
            "Could not read this PDF. Check the file and try again."
        ) from exc
    record, warnings = parse(text)
    if not text.strip():
        warnings.insert(
            0, "No text found. Try local Windows OCR or enter values manually."
        )
    return record, warnings
