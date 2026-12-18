# siftr

Use siftr to fill Excel worksheets and desktop forms from CSV files or PDF invoices on Windows. Review the data, map fields to the destination's Tab order and press a hotkey to type. Python developers can build plugins and test the exact keystrokes without touching the keyboard.

**[Download siftr for Windows](https://github.com/keswel/siftr/releases/download/v0.3.0/siftr-windows.zip)** · [Search the guides](https://keswel.github.io/siftr/) · [Python package](https://pypi.org/project/siftr/) · [Examples](https://github.com/keswel/siftr/tree/main/examples)

![siftr types item names into A and quantities into C, preserving existing categories in B.](https://raw.githubusercontent.com/keswel/siftr/main/docs/inventory.gif)

## Try CSV to Excel in the Windows app

1. Extract the ZIP and open `siftr.exe`. The download includes the examples and needs no Python setup.
2. In a disposable desktop Excel workbook, put `Stationery` in B1 and `Paper` in B2. Leave A and C blank.
3. Choose **Open CSV** and select `examples/inventory.csv`. Choose **Excel rows**. Set `item` to position 1 and `quantity` to 3. The gap skips column B. Set a field to 0 to omit it.
4. Enter a distinctive part of the workbook title. Choose **Preview**. Check that the first line moves past B before entering 12.
5. Choose **Arm hotkeys**, switch to the workbook and select A1. Press **Left Ctrl + Left Shift**. When typing finishes, choose **Disarm**.

Check that Pencil and Notebook appear in A, 12 and 3 in C, and the two categories stay in B. If Enter moves differently in your workbook, adjust its navigation settings before using a larger batch.

**Press Esc during playback to stop.** Inspect the current row before retrying. The app cannot undo text already entered. A title match identifies a window, but the operator must select the correct worksheet and starting cell. Use trusted files and check how Excel treats formulas, dates and leading zeros.

[Follow the Excel guide](https://keswel.github.io/siftr/csv-to-excel.html) · [Reproduce the recorded inventory example](https://keswel.github.io/siftr/case-study.html)

## Review a PDF invoice

Windows OCR is on by default. Choose **Open invoice** and select `examples/invoice.pdf`. To read embedded PDF text instead, clear **Use local OCR** before opening the file. Recognition uses Windows language support. Check the original PDF against each proposed value, correct mistakes and finish mapping the fields before ticking the review checkbox.

The parser looks for English field labels and a positive USD total. Check the vendor, invoice number, issue date, due date and total. In the sample, the invoice number is `INV-2048` and the total is `324.00`. The first line of `examples/invoice.csv` shows the expected values.

[Review an invoice step by step](https://keswel.github.io/siftr/invoice-pdf.html)

## Fill a legacy form

Open `examples/legacy_form.csv` and choose **Form**. Map the ticket, device and issue to the order you reach them with Tab. Each hotkey press fills one record and leaves the last field active. Check the form, submit it yourself and focus the first field of a new form before continuing.

[Map a form by Tab order](https://keswel.github.io/siftr/forms.html)

## Run the desktop app from Python

On Windows, install the studio extra and start the app.

```sh
python -m pip install "siftr[studio]"
python -m siftr.studio
```

The Python files in the [examples folder](https://github.com/keswel/siftr/tree/main/examples) read their adjacent sample CSVs. Run these commands from the extracted ZIP or a checkout with siftr installed. All three previews print the keys instead of sending them.

```sh
python examples/inventory.py
python examples/invoice.py
python examples/legacy_form.py
```

## Preview two inventory rows

Use Python 3.10 or later. This preview records the keystrokes without
typing into any open window.

```sh
python -m pip install siftr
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

Each row ends with Enter. Set `end=None` to omit it, or import `NextRow`
from `siftr` and use `end=NextRow(back=2)` to send two Shift+Tab combinations after Enter.
Check how your spreadsheet moves the selection when you press Enter.

The layout prepares the whole batch in memory before typing. A missing key
or an ASCII control character in a field stops the batch before any key is sent.
Split large inputs into smaller batches.

## Use a desktop keyboard

Install the optional adapter with `python -m pip install "siftr[keyboard]"`.
Import `DesktopKeyboard` from `siftr.desktop` and pass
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

## Queue a CSV for Excel on Windows

Save the following rows as a UTF-8 file named `stock.csv`.

```csv
item,quantity
Pencil,12
Notebook,3
```

Install the keyboard extra and preview the file before enabling hotkeys.

```sh
python -m pip install "siftr[keyboard]>=0.2.0"
python -m siftr.example stock.csv
python -m siftr.example stock.csv --excel "Stock.xlsx"
```

Open the target workbook in desktop Excel. Select the first empty cell
in column A. Hold left Ctrl to preview the queue. Press left Shift while
holding left Ctrl to paste. Left Ctrl + left Alt + Backspace clears the queue.
Return to the terminal and press Enter to stop listening.

The example checks the Excel window class and a case-insensitive part of
the title. Use a unique workbook name. The check cannot verify which sheet
or cell you selected. If focus changes during a paste, check the current row
before retrying. The queue keeps the unfinished row and those that follow.
The listener blocks physical input during playback. Press Esc to stop.

## Fill one form at a time

Run `python -m siftr.forms_example` and enter `R1 R2 R1`. Choose whether to
keep the repeated ticket. The example previews two or three independent
forms and leaves submission to the operator.

Use `Layout(..., end=None)` for this pattern. Each call to `PasteQueue.paste`
takes one record when the layout has no row terminator. With a `NextRow`
terminator, it takes all rows available when the paste starts.

## Connect an ID-based data source

Implement `Plugin.fetch(record_id, session)` and set the layout. The plugin
can override `login(ui)` and use `ui.ask(prompt, secret=True)` for a password.
Use `checks.repeated` for identifiers. Add `checks.outside_sequence` only for
decimal sequences. Review the list before fetching any records.

```python
from siftr import BatchRunner, PasteQueue, TerminalUI
from siftr.forms_example import Repairs
from siftr.testing import RecordingKeyboard

plugin = Repairs()
ui = TerminalUI()
queue = PasteQueue(plugin.layout, report=ui.report)
runner = BatchRunner(plugin, ui, plugin.login(ui), queue)
accepted = plugin.review(["R1", "R2"], ui)
if accepted:
    runner.run(accepted)
    while queue:
        keyboard = RecordingKeyboard()
        queue.paste(keyboard, delay=0)
        print(keyboard.events)
```

Raise `SessionExpired` to request a fresh session. The runner retries that
record once. Returning `None` from `renew` stops the rest of the batch.
Use `prepare_record(record, flagged, ui)` to enrich a record or return
`None` to skip it. The runner leaves previously queued rows intact.

For a Windows application, wrap your input loop in
`with listen(queue, target=WindowTarget("Work orders")):` after importing
`listen` and `WindowTarget` from `siftr`. Always specify a target for live
input. The default Windows listener uses Tk and the keyboard extra.
Tests and recording work without a desktop.

A plugin can describe editable data with
`Table("parts", columns=["sku", "kind"], key="sku", choices={"kind": ["tool", "supply"]})`.
Set `tables` to a tuple of these declarations. Each declaration describes
the schema and allowed choices. Storage and editing belong to the application.

## Test a local checkout

From the repository root, install with `python -m pip install -e .`.
For desktop input, use `python -m pip install -e ".[keyboard]"` instead.
Run `python -m unittest discover -s tests` to check the installation.
To rebuild the animated preview, install Pillow
with `python -m pip install Pillow` and run `python tools/render-demo.py`.

### Verify desktop behavior

On Windows, run `python tools/check-windows.py` on an unlocked desktop.
Run `tools/check-excel.ps1` from PowerShell with desktop Excel installed.
It opens a temporary workbook, targets that worksheet with recorded events,
checks the values and selection, and closes without saving.

## Observe completed rows

Pass a callable as `PasteQueue(layout, on_pasted=record_completion)`.
The queue calls it once per completed row, after the last key release.
The callback receives the original record. Keep it short and handle storage
errors in the callback. A failed keystroke leaves the incomplete row queued.

For a Qt desktop, install `siftr[keyboard,qt]`. Create a
`siftr.qt_overlay.Preview` on the Qt application thread, assign it to
`queue.overlay`, and pass `show_overlay=False` to `listen`. The preview
receives worker updates through queued signals without taking keyboard focus.
