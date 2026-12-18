const pages = [
  [
    "index",
    "CSV and invoice data entry for Windows",
    "Review CSV rows or invoice fields, then type into desktop Excel or a form with a hotkey. Download siftr for Windows."
  ],
  [
    "csv-to-excel",
    "Map a CSV to Excel",
    "Put items in A and quantities in C. Leave the category in B untouched.",
    "CSV spreadsheet layout columns mapping preview gaps hotkeys arm disarm esc keyboard shortcut target title"
  ],
  [
    "invoice-pdf",
    "Review an invoice PDF",
    "Check extracted invoice fields against the original PDF before entering them in Excel.",
    "OCR scanned documents total review local vendor dates invoice number"
  ],
  [
    "forms",
    "Fill a form one record at a time",
    "Follow the Tab order of a desktop form and keep the final submission in your hands.",
    "legacy application mode skip fields"
  ],
  [
    "case-study",
    "Inventory entry with a skipped column",
    "Count the text and navigation events in a reproducible CSV inventory example, and verify that siftr skips the middle column.",
    "inventory case study"
  ],
  [
    "pyautogui",
    "siftr vs PyAutoGUI",
    "Compare a spreadsheet mapping with a Python script that moves the mouse or finds buttons on screen."
  ],
  [
    "autohotkey",
    "siftr vs AutoHotkey",
    "Choose between an editable data queue and custom Windows shortcuts."
  ],
  [
    "power-automate",
    "siftr vs Power Automate",
    "Compare hands-on data entry with a desktop flow that coordinates several applications."
  ]
];
const header = document.querySelector('#header');
const footer = document.querySelector('#footer');
if (!header.children.length) header.innerHTML = '<nav><a class="brand" href="index.html">siftr</a><a href="index.html#guides">Guides</a><a href="index.html#compare">Compare</a><a href="https://github.com/keswel/siftr">GitHub ↗</a><div class="search"><input aria-label="Search documentation" placeholder="Search docs" type="search" autocomplete="off" aria-controls="hits"><div id="hits" aria-live="polite"></div></div></nav>';
if (!footer.children.length) footer.innerHTML = '<nav><a class="brand" href="index.html">siftr</a><a href="case-study.html">Case study</a><a href="https://pypi.org/project/siftr/">Python package</a><a href="https://github.com/keswel/siftr/issues">Report an issue</a><a href="https://github.com/keswel/siftr">GitHub ↗</a></nav>';

const search = header.querySelector('input');
const hits = header.querySelector('#hits');
function updateResults() {
  const query = search.value.toLowerCase().trim();
  hits.replaceChildren();
  if (!query) return;
  for (const page of pages) {
    const text = page.join(' ').toLowerCase();
    if (!query.split(/\s+/).every(word => text.includes(word))) continue;
    const link = document.createElement('a');
    link.href = page[0] + '.html';
    link.textContent = page[1];
    hits.append(link);
  }
  if (!hits.children.length) {
    const empty = document.createElement('span');
    empty.textContent = 'No matches. Try CSV, PDF or forms.';
    hits.append(empty);
  }
}
search.addEventListener('input', updateResults);
search.addEventListener('focus', updateResults);
search.addEventListener('keydown', event => {
  if (event.key === 'Enter') hits.querySelector('a')?.click();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && hits.children.length) {
    search.focus();
    hits.replaceChildren();
  }
});
document.addEventListener('click', event => {
  if (!event.target.closest('.search')) hits.replaceChildren();
});
document.addEventListener('focusin', event => {
  if (!event.target.closest('.search')) hits.replaceChildren();
});
