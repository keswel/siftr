"""Recreate the inventory case study using only the installed siftr package."""

from collections import Counter
from pathlib import Path

from siftr.example import Inventory
from siftr.testing import RecordingKeyboard


def run():
    csv_path = Path(__file__).resolve().parents[1] / "examples" / "inventory.csv"
    keyboard = RecordingKeyboard()
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        Inventory(stream).write(keyboard, delay=0)

    # Model an Excel sheet where Enter returns to the first column after Tab.
    grid = [["", "Stationery", ""], ["", "Paper", ""]]
    row = column = 0
    counts = Counter()
    for event, value in keyboard.events:
        counts[event] += 1
        if event == "char":
            grid[row][column] += value
        elif event == "press":
            counts[value] += 1
            if value == "Key.tab":
                column += 1
            elif value == "Key.enter":
                row += 1
                column = 0
            else:
                raise AssertionError(f"Unexpected key {value}")

    if grid != [["Pencil", "Stationery", "12"], ["Notebook", "Paper", "3"]]:
        raise AssertionError(f"Unexpected cells: {grid}")
    if (row, column) != (2, 0):
        raise AssertionError(f"Unexpected cursor: {(row, column)}")
    for cells in grid:
        print(" | ".join(cells))
    print("Next cell: A3")
    print(
        f"{counts['char']} characters, {counts['Key.tab']} Tabs, {counts['Key.enter']} Enters"
    )
    print(f"{counts['press']} key presses, {counts['release']} key releases")
    print(f"{len(keyboard.events)} recorded events")


if __name__ == "__main__":
    run()
