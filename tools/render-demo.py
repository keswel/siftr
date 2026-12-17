"""Render the README from the inventory plugin. Requires Pillow and siftr."""

from functools import cache
from io import StringIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from siftr.example import _SAMPLE, Inventory
from siftr.testing import RecordingKeyboard

ROOT = Path(__file__).resolve().parents[1]
INK = "#132239"
MINT = "#73efc7"
GREEN = "#007153"
MUTED = "#9cb2c9"


@cache
def font(size, style):
    for filename in {
        "regular": ("segoeui.ttf", "DejaVuSans.ttf"),
        "bold": ("segoeuib.ttf", "DejaVuSans-Bold.ttf"),
        "mono": ("consola.ttf", "DejaVuSansMono.ttf"),
    }[style]:
        try:
            return ImageFont.truetype(filename, size)
        except OSError:
            continue
    raise OSError("Install Segoe UI and Consolas or DejaVu fonts")


def render(cells, row, col, status):
    image = Image.new("RGB", (1000, 366), "#0c182b")
    draw = ImageDraw.Draw(image)

    def text(x, y, value, size, color, style="regular", anchor="lm"):
        draw.text((x, y), value, font=font(size, style), fill=color, anchor=anchor)

    text(38, 41, "siftr", 32, MINT, "bold")
    text(137, 43, "CSV to spreadsheet", 23, "white", "bold")
    text(958, 43, status, 19, MINT, "mono", "rm")

    draw.rounded_rectangle((36, 82, 332, 288), 14, fill=INK)
    text(58, 111, "stock.csv", 19, "white", "bold")
    draw.line((36, 139, 332, 139), "#354862")
    for index, line in enumerate(_SAMPLE.splitlines()):
        y = 165 + index * 48
        active = index == row + 1
        if active:
            draw.rounded_rectangle((48, y - 19, 320, y + 19), 6, "#19483f")
        text(63, y, line, 21, MINT if active else MUTED, "mono")

    draw.line((350, 187, 399, 187), MINT, 3)
    draw.line([(388, 176), (399, 187), (388, 198)], MINT, 3)
    draw.rounded_rectangle((419, 82, 964, 288), 14, "white")
    draw.rectangle((419, 140, 963, 175), "#f5f8fc")
    text(439, 111, "Stock.xlsx", 19, INK, "bold")
    edges = [463, 663, 847, 963]
    for c, title in enumerate("ABC"):
        x = (edges[c] + edges[c + 1]) // 2
        text(x, 158, title, 16, "#506078", "bold", "mm")
    for r in range(3):
        y = 176 + r * 37
        draw.line((419, y, 963, y), "#d4dce6")
        text(440, y + 18, str(r + 1), 16, "#506078", "regular", "mm")
        for c in range(3):
            x = edges[c]
            draw.line((x, 140, x, 287), "#d4dce6")
            if (r, c) == (row, col):
                draw.rectangle((x, y, edges[c + 1], y + 37), "#e5fcf2", GREEN, 3)
            text(x + 14, y + 18, cells[r][c], 19, "#506078" if c == 1 else INK)

    text(38, 326, 'Field("item")', 19, "white", "mono")
    text(200, 326, "Skip(1)", 19, MINT, "mono")
    text(325, 326, 'Field("quantity", tab=False)', 19, "white", "mono")
    text(959, 325, "Column B stays intact", 18, MUTED, "regular", "rm")
    return image


def main():
    keyboard = RecordingKeyboard()
    Inventory(StringIO(_SAMPLE)).write(keyboard, delay=0)
    cells = [["", "Stationery", ""], ["", "Paper", ""], ["", "", ""]]
    row = col = 0
    frames = [render(cells, row, col, "Ctrl + Shift")]
    times = [1100]
    for event, key in keyboard.events:
        if event == "release":
            continue
        if event == "char":
            cells[row][col] += key
            status = f"Typing {chr(65 + col)}{row + 1}"
        elif key == "Key.tab":
            col += 1
            status = "Tab"
        elif key == "Key.enter":
            row += 1
            col = 0
            status = "Enter"
        else:
            raise ValueError(key)
        frames.append(render(cells, row, col, status))
        times.append(130 if event == "char" else 450)
    assert cells[:2] == [["Pencil", "Stationery", "12"], ["Notebook", "Paper", "3"]]
    frames.append(render(cells, row, col, "2 rows pasted"))
    times.append(2400)
    path = ROOT / "docs" / "inventory.gif"
    path.parent.mkdir(exist_ok=True)
    frames[0].save(
        path, save_all=True, append_images=frames[1:], duration=times, loop=0
    )


if __name__ == "__main__":
    main()
