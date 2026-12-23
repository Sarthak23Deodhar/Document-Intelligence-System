# Document Intelligence System

A lightweight, local document processing tool that parses PDFs and spreadsheets (CSV/Excel) and answers natural language queries about them. Instead of simple keyword matching, it attempts to deduce user intent (summarize, count, sort, aggregate, filter) and execute the appropriate data operation.

### Tech Stack
- **Python** (Core logic)
- **pandas** (Spreadsheet analytics & filtering)
- **pdfplumber** (PDF text extraction)
- **pyspellchecker** (Query typo correction via edit distance)
- **customtkinter** (Modern GUI)

*Note: The entire system runs locally without any external LLM APIs or databases.*

### Usage

Install dependencies:
```bash
pip install -r requirements.txt
```

Launch the app:
```bash
python main.py
```
Select a document through the UI and enter your query (e.g. "average of price" or "sort by stock lowest").

### Design & Architecture
- **Spelling Correction**: I opted for `pyspellchecker` over TextBlob because it provides safer, frequency-based edit distance corrections without incorrectly altering capitalized words.
- **Intent Detection**: Built using a rule-based approach rather than ML to keep the application fast and lightweight. 
- **Data Execution**: If a spreadsheet is uploaded, pandas dynamically parses the query to find column names and executes operations like `.mean()`, `.sort_values()`, or conditional filtering.

### Limitations & Future Scope
Currently, intent matching relies on rigid keyword triggers. If a user phrases a query unexpectedly, it falls back to a generic search.
For future iterations, I plan to:
- Integrate `sentence-transformers` for local embeddings. This would allow semantic understanding of the query rather than relying on hardcoded triggers.
- Implement `pytesseract` to support OCR for scanned PDFs.