# siftr

Turn Python records into spreadsheet keystrokes. Define the columns once, then
preview the exact keys before sending anything to a desktop application.

## Preview two inventory rows

Use Python 3.10 or later. From a checkout, run the following commands.

```sh
python -m pip install .
python -m siftr.example
```

The CSV example prints each item in column A and its quantity in column C.
Two Tab presses leave column B untouched.

```text
Pencil<Tab><Tab>12<Enter>
Notebook<Tab><Tab>3<Enter>
```

## Define a layout

```python
from siftr import Field, Layout, Skip
from siftr.testing import RecordingKeyboard

layout = Layout(Field("item"), Skip(1), Field("quantity", tab=False))
keyboard = RecordingKeyboard()
layout.write([{"item": "Pen", "quantity": 4}], keyboard, delay=0)
print(keyboard.events)
```

Each field reads a mapping key or an object attribute. By default it types
the value and presses Tab. Use `tab=False` to stay in the cell.
`None` sends no text, so existing cell contents remain.
A formatter such as `Field("price", fmt=lambda value, row: f"{value:.2f}")`
can use the whole record.

Each row ends with Enter. Set `end=None` to omit it, or use
`end=NextRow(back=2)` to send two Shift+Tab combinations after Enter.
Check how your spreadsheet moves the selection when you press Enter.

The layout prepares the whole batch in memory before typing. A missing key
or an ASCII control character in a field stops the batch before any key is sent.
Split large inputs into smaller batches.

## Use a desktop keyboard

Install the optional adapter with `python -m pip install ".[keyboard]"`
from the checkout. Import `DesktopKeyboard` from `siftr.desktop` and pass
`DesktopKeyboard()` to `layout.write` when your target cell has focus.

**Desktop input goes to whichever window has focus.** The adapter does
not verify the target or undo partial writes. Use trusted data only.
Spreadsheets can interpret cell text as formulas. Test on a disposable
workbook first. The recording keyboard needs no desktop or extra packages.

## Write a plugin

Subclass `Plugin`, give it a `layout`, and implement `records()` to yield rows.
The included `Inventory` plugin reads a CSV stream with item and quantity headers.

```python
from io import StringIO
from siftr.example import Inventory
from siftr.testing import RecordingKeyboard

inventory = Inventory(StringIO("item,quantity\nPen,4\n"))
keyboard = RecordingKeyboard()
inventory.write(keyboard, delay=0)
print(keyboard.events)
```

Run the tests with `python -m unittest discover -s tests` after installation.
