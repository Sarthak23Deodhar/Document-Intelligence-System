# Document Intelligence System

An offline, rule-based desktop tool for querying PDF, CSV, and Excel (`.xlsx`) files without external APIs or LLMs.

## What It Does

- Parses spreadsheets (`pandas`, `openpyxl`) and PDF text (`pdfplumber`).
- Normalizes queries and corrects basic typos (`pyspellchecker`) while preserving numbers, comparison operators, and terms present in the loaded document.
- Detects intent via word-boundary rules: `Summary`, `Count`, `Sorting`, `Aggregation`, `Filter`, `Analytics`, and `Search`.
- Executes tabular operations (row counts, sorting, mean/median/sum/min/max, numeric and keyword filtering, descriptive stats) or text extraction/search for PDFs.
- Core logic lives in `core.py` with no GUI dependencies; `main.py` is the `customtkinter` desktop UI entrypoint.

## Installation & Running the GUI

Requires Python 3.11+.

```bash
pip install -r requirements.txt
python main.py
```

Click **Browse File**, select a `.pdf`, `.csv`, or `.xlsx` file, and submit a query (for example: `average of price`, `sort by stock lowest`, `rating >= 4.8`, or `summarize this document`).

> Legacy `.xls` files are not supported out of the box and require installing the optional `xlrd` package (or converting to `.xlsx`).

## Running Tests (Headless)

Tests import `core.py` directly and do not require `tkinter` or `customtkinter`:

```bash
pip install -r requirements-dev.txt
pytest -v
```

## Architecture

- `core.py` — headless document parsing, spell correction, intent detection, and query execution.
- `main.py` — `customtkinter` GUI wrapper calling `core.process_document`.
- `tests/test_core.py` — pytest suite covering spreadsheet/PDF intents, typo handling, and edge cases using `sample.csv` and `sample.pdf`.
- `requirements-core.txt` — shared core dependencies.
- `requirements.txt` — full GUI dependencies (`requirements-core.txt` + `customtkinter`).
- `requirements-dev.txt` — headless test dependencies (`requirements-core.txt` + `pytest`).

## Limitations

- Intent detection is strictly rule-based and keyword-driven; unexpected phrasing falls back to keyword search.
- Compound queries (for example, filtering and aggregating in one prompt, or sorting by multiple columns) are not supported.
- Keyword searches match rows/sentences using OR logic rather than semantic similarity.
- PDFs are processed as extracted text only; scanned/image-based PDFs require OCR and will return empty text.
- Summary for PDFs is a truncated text excerpt, not abstractive summarization.

## Optional: Standalone Executable (PyInstaller)

You can bundle the GUI locally with PyInstaller:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed main.py
```

Build outputs (`build/`, `dist/`, `*.spec`) are gitignored and should not be committed.
