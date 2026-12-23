"""Core document parsing, query normalization, intent detection, and execution.

This module is intentionally headless and must not import tkinter or customtkinter.
"""

from __future__ import annotations

from collections import Counter
import os
import re
from typing import Iterable, Optional

import pandas as pd
import pdfplumber
from spellchecker import SpellChecker

SUPPORTED_PDF_EXTENSIONS = (".pdf",)
SUPPORTED_SPREADSHEET_EXTENSIONS = (".csv", ".xls", ".xlsx")
SUPPORTED_EXTENSIONS = SUPPORTED_PDF_EXTENSIONS + SUPPORTED_SPREADSHEET_EXTENSIONS

_SPELL: Optional[SpellChecker] = None

# Ordered by priority: more specific intents come before general Search.
_INTENT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Summary", ("summarize", "summarise", "summary", "gist", "tldr", "tl;dr", "overview")),
    ("Count", ("count", "how many", "total number", "number of")),
    ("Sorting", ("sort", "arrange", "order", "highest", "lowest", "top", "bottom", "ascending", "descending")),
    ("Aggregation", ("average", "avg", "mean", "median", "sum", "total", "max", "maximum", "min", "minimum")),
    ("Filter", ("filter", "condition")),
    ("Analytics", ("analyze", "analyse", "analytics", "trend", "trends", "insight", "insights")),
    ("Search", ("find", "search", "where", "show", "list")),
)

_COMPARISON_WORD_PATTERN = re.compile(
    r"(>=|<=|==|!=|>|<|=|\b(?:"
    r"greater\s+than(?:\s+or\s+equal(?:\s+to)?)?|"
    r"less\s+than(?:\s+or\s+equal(?:\s+to)?)?|"
    r"more\s+than|"
    r"at\s+least|"
    r"at\s+most|"
    r"above|"
    r"below|"
    r"over|"
    r"under|"
    r"equal(?:\s+to)?|"
    r"equals"
    r")\b)"
)

_NUMERIC_FILTER_PATTERN = re.compile(
    r"(>=|<=|==|!=|>|<|=|\b(?:"
    r"greater\s+than(?:\s+or\s+equal(?:\s+to)?)?|"
    r"less\s+than(?:\s+or\s+equal(?:\s+to)?)?|"
    r"more\s+than|"
    r"at\s+least|"
    r"at\s+most|"
    r"above|"
    r"below|"
    r"over|"
    r"under|"
    r"equal(?:\s+to)?|"
    r"equals"
    r")\b)\s*(-?\d+(?:\.\d+)?)"
)

_NUMBER_PATTERN = re.compile(r"-?\d+(?:\.\d+)?")
_OPERATOR_TOKEN_PATTERN = re.compile(r"^(?:>=|<=|==|!=|>|<|=)$")

_COMMON_STOPWORDS = frozenset({
    "find", "search", "show", "list", "all", "the", "from", "filter", "where",
    "are", "is", "was", "were", "and", "or", "for", "with", "that", "this",
    "these", "those", "have", "has", "had", "into", "about", "what", "which",
    "who", "give", "get", "rows", "row", "items", "item", "records", "record",
    "data", "file", "document", "pdf", "csv", "excel", "spreadsheet", "please",
    "can", "you", "me", "of", "in", "on", "at", "by", "to", "an", "as", "be",
})

_DOMAIN_WORDS = frozenset({
    "csv", "pdf", "xls", "xlsx", "tldr", "avg", "asc", "desc",
    "min", "max", "sum", "sql", "api", "gui", "ocr", "llm", "llms",
})

_MAX_PROTECTED_TOKENS = 5000


def _build_protected_words(data: object) -> set[str]:
    """Collect document vocabulary so spellcheck preserves real terms/names."""
    tokens: set[str] = set()
    if isinstance(data, pd.DataFrame):
        for col in data.columns:
            for part in re.split(r"[^A-Za-z0-9]+", str(col).lower()):
                if len(part) >= 2:
                    tokens.add(part)
        for col in data.columns:
            if pd.api.types.is_numeric_dtype(data[col]):
                continue
            for val in data[col].dropna().astype(str).unique():
                for part in re.split(r"[^A-Za-z0-9]+", val.lower()):
                    if len(part) >= 2:
                        tokens.add(part)
                        if len(tokens) >= _MAX_PROTECTED_TOKENS:
                            return tokens
    elif isinstance(data, str):
        for part in re.split(r"[^A-Za-z0-9]+", data.lower()):
            if len(part) >= 2:
                tokens.add(part)
                if len(tokens) >= _MAX_PROTECTED_TOKENS:
                    return tokens
    return tokens


def _get_spellchecker() -> SpellChecker:
    global _SPELL
    if _SPELL is None:
        _SPELL = SpellChecker()
    return _SPELL


def _compile_word_pattern(phrase: str) -> re.Pattern[str]:
    escaped = re.escape(phrase.lower()).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<!\w){escaped}(?!\w)")


_COMPILED_INTENT_RULES: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = tuple(
    (intent, tuple(_compile_word_pattern(p) for p in phrases))
    for intent, phrases in _INTENT_KEYWORDS
)


def clean_text(q: Optional[str], protected_words: Optional[Iterable[str]] = None) -> str:
    """Normalize whitespace/case and apply cautious spell correction.

    Preserves numbers, comparison operators, alphanumeric tokens, and any
    protected words (such as spreadsheet column names).
    """
    if not q or not str(q).strip():
        return ""

    spell = _get_spellchecker()
    protected = set(_DOMAIN_WORDS)
    if protected_words:
        for item in protected_words:
            for part in re.split(r"[\s_/-]+", str(item).strip().lower()):
                if part:
                    protected.add(part)

    # Space out comparison operators stuck to adjacent words/numbers (e.g. "price>5000")
    normalized = re.sub(r"(>=|<=|==|!=|>|<|=)", r" \1 ", str(q))
    tokens = normalized.split()
    corrected: list[str] = []

    for token in tokens:
        if _OPERATOR_TOKEN_PATTERN.match(token) or _NUMBER_PATTERN.fullmatch(token):
            corrected.append(token)
            continue

        stripped = token.strip("?,;:!\"'()[]{}")
        if not stripped:
            continue

        lower = stripped.lower()
        # Only spell-check pure alphabetic words not protected and not already known.
        if (
            stripped.isalpha()
            and len(stripped) >= 3
            and lower not in protected
            and lower not in spell
            and not _looks_like_proper_noun(stripped)
        ):
            suggestion = spell.correction(lower)
            corrected.append(suggestion.lower() if suggestion else lower)
        else:
            corrected.append(lower)

    return " ".join(corrected)


def _looks_like_proper_noun(token: str) -> bool:
    """Avoid rewriting capitalized brand/product/person names mid-query."""
    # All-caps acronyms (e.g. AI, IBM, AWS) or CamelCase/TitleCase (MacBook, ThinkPad, Samsung)
    if token.isupper() and len(token) <= 6:
        return True
    if any(ch.isupper() for ch in token[1:]):
        return True
    return False


def get_intent(q: str) -> str:
    """Detect user intent using word-boundary rule matching."""
    q_norm = (q or "").strip().lower()
    if not q_norm:
        return "Empty"

    # Explicit numeric filter expressions (e.g. "price > 5000", "rating above 4.5")
    has_summary = any(p.search(q_norm) for p in _COMPILED_INTENT_RULES[0][1])
    if has_summary:
        return "Summary"

    has_count = any(p.search(q_norm) for p in _COMPILED_INTENT_RULES[1][1])
    if has_count:
        return "Count"

    if _NUMERIC_FILTER_PATTERN.search(q_norm):
        return "Filter"

    for intent, patterns in _COMPILED_INTENT_RULES[2:]:
        if any(p.search(q_norm) for p in patterns):
            return intent

    if _COMPARISON_WORD_PATTERN.search(q_norm) and _NUMBER_PATTERN.search(q_norm):
        return "Filter"

    return "Search"


def find_matching_column(columns: Iterable[object], query: str) -> Optional[str]:
    """Return the best matching column name using word boundaries."""
    q_norm = (query or "").lower()
    if not q_norm:
        return None

    col_list = [str(c) for c in columns]
    # Prefer longer column names first to avoid partial shadowing (e.g., "unit price" vs "price").
    for col in sorted(col_list, key=len, reverse=True):
        col_lower = col.strip().lower()
        if not col_lower:
            continue
        # Match exact name or underscore/space interchangeable form.
        variants = {col_lower}
        if "_" in col_lower:
            variants.add(col_lower.replace("_", " "))
        for variant in variants:
            pattern = _compile_word_pattern(variant)
            if pattern.search(q_norm):
                return col
    return None


def parse_spreadsheet(path: str) -> pd.DataFrame:
    """Load a CSV or Excel spreadsheet into a DataFrame.

    Raises:
        FileNotFoundError: If path does not exist.
        ValueError: If extension is unsupported or legacy .xls lacks xlrd.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")

    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            df = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            df = pd.read_csv(path, encoding="latin-1")
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
    elif ext == ".xlsx":
        df = pd.read_excel(path, engine="openpyxl")
    elif ext == ".xls":
        try:
            df = pd.read_excel(path)
        except ImportError as exc:
            raise ValueError(
                "Legacy .xls files require the optional 'xlrd' package. "
                "Convert the file to .xlsx or install xlrd."
            ) from exc
    else:
        raise ValueError(f"Unsupported spreadsheet format: '{ext}'")

    df.columns = [str(c).strip() for c in df.columns]
    return df


def parse_pdf(path: str) -> str:
    """Extract text from a PDF file while preserving original casing.

    Raises:
        FileNotFoundError: If path does not exist.
        ValueError: If extension is not .pdf.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")

    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_PDF_EXTENSIONS:
        raise ValueError(f"Unsupported PDF format: '{ext}'")

    pages: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text and text.strip():
                pages.append(text.strip())
    return "\n".join(pages)


def _format_number(value: float | int, is_integer_series: bool = False) -> str:
    if pd.isna(value):
        return "N/A"
    num = float(value)
    if is_integer_series and num.is_integer():
        return str(int(num))
    if num.is_integer():
        return str(int(num))
    return f"{num:.2f}"


def _extract_keywords(q_clean: str) -> list[str]:
    keywords: list[str] = []
    for raw in q_clean.split():
        token = raw.strip("?,;:!\"'()[]{}").lower()
        if not token or _OPERATOR_TOKEN_PATTERN.match(token):
            continue
        if token in _COMMON_STOPWORDS:
            continue
        if len(token) >= 2 or token.isdigit():
            keywords.append(token)
    return keywords


def _normalize_operator(op_text: str) -> str:
    norm = re.sub(r"\s+", " ", op_text.strip().lower())
    if norm in (">=", "at least", "greater than or equal", "greater than or equal to"):
        return ">="
    if norm in ("<=", "at most", "less than or equal", "less than or equal to"):
        return "<="
    if norm in (">", "above", "greater", "greater than", "more than", "over"):
        return ">"
    if norm in ("<", "below", "less", "less than", "under"):
        return "<"
    if norm in ("==", "=", "equal", "equal to", "equals"):
        return "=="
    if norm == "!=":
        return "!="
    return ""


def _execute_spreadsheet_action(data: pd.DataFrame, intent: str, q_clean: str) -> str:
    if len(data.columns) == 0:
        return "Spreadsheet empty or unreadable."
    if data.empty:
        headers = ", ".join(str(c) for c in data.columns)
        return f"Spreadsheet has headers ({headers}) but contains no data rows."

    if intent == "Summary":
        headers = ", ".join(str(c) for c in data.columns)
        return f"Summary: {len(data)} rows, {len(data.columns)} columns. Headers: {headers}"

    if intent == "Count":
        return f"Total rows: {len(data)}"

    if intent == "Sorting":
        col = find_matching_column(data.columns, q_clean)
        if col is None:
            available = ", ".join(str(c) for c in data.columns)
            return f"Could not determine which column to sort by. Available columns: {available}"

        ascending = bool(re.search(r"(?<!\w)(?:lowest|bottom|ascending|asc)(?!\w)", q_clean))
        limit_match = re.search(r"(?<!\w)(?:top|bottom)\s+(\d+)(?!\w)", q_clean)
        limit = max(1, int(limit_match.group(1))) if limit_match else 10

        try:
            res = data.sort_values(by=col, ascending=ascending, na_position="last")
        except TypeError:
            return f"Column '{col}' contains mixed types and cannot be sorted."

        direction = "ascending" if ascending else "descending"
        return f"Sorted by {col} ({direction}):\n{res.head(limit).to_string()}"

    if intent == "Aggregation":
        col = find_matching_column(data.columns, q_clean)
        if col is None:
            numeric_cols = [str(c) for c in data.select_dtypes(include="number").columns]
            hint = ", ".join(numeric_cols) if numeric_cols else "none"
            return f"Could not determine aggregation column. Available numeric columns: {hint}"

        series = data[col]
        if not pd.api.types.is_numeric_dtype(series):
            return f"Column '{col}' is not numeric and cannot be aggregated."

        non_null = series.dropna()
        if non_null.empty:
            return f"Column '{col}' contains no numeric values."

        is_int = pd.api.types.is_integer_dtype(series)
        if re.search(r"(?<!\w)(?:average|avg|mean)(?!\w)", q_clean):
            return f"Average of {col}: {_format_number(non_null.mean())}"
        if re.search(r"(?<!\w)median(?!\w)", q_clean):
            return f"Median of {col}: {_format_number(non_null.median())}"
        if re.search(r"(?<!\w)(?:sum|total)(?!\w)", q_clean):
            return f"Total sum of {col}: {_format_number(non_null.sum(), is_integer_series=is_int)}"
        if re.search(r"(?<!\w)(?:max|maximum|highest)(?!\w)", q_clean):
            return f"Maximum {col}: {_format_number(non_null.max(), is_integer_series=is_int)}"
        if re.search(r"(?<!\w)(?:min|minimum|lowest)(?!\w)", q_clean):
            return f"Minimum {col}: {_format_number(non_null.min(), is_integer_series=is_int)}"

        return (
            f"Could not determine aggregation operation for column '{col}'. "
            "Try: average, mean, median, sum, total, max, or min."
        )

    if intent == "Analytics":
        numeric_df = data.select_dtypes(include="number")
        lines = [f"Analytics overview: {len(data)} rows, {len(data.columns)} columns."]
        missing = int(data.isna().sum().sum())
        lines.append(f"Missing values: {missing}")
        if not numeric_df.empty:
            stats = numeric_df.describe().round(2).to_string()
            lines.append("\nNumeric summary:\n" + stats)
        else:
            first_col = data.columns[0]
            top_vals = data[first_col].astype(str).value_counts().head(5).to_string()
            lines.append(f"\nTop values for '{first_col}':\n{top_vals}")
        return "\n".join(lines)

    if intent == "Filter":
        match = _NUMERIC_FILTER_PATTERN.search(q_clean)
        col = find_matching_column(data.columns, q_clean)
        if match and col is not None:
            if not pd.api.types.is_numeric_dtype(data[col]):
                return f"Column '{col}' is not numeric and cannot be filtered numerically."

            op = _normalize_operator(match.group(1))
            num = float(match.group(2))
            if op == ">":
                res = data[data[col] > num]
            elif op == "<":
                res = data[data[col] < num]
            elif op == ">=":
                res = data[data[col] >= num]
            elif op == "<=":
                res = data[data[col] <= num]
            elif op == "==":
                res = data[data[col] == num]
            elif op == "!=":
                res = data[data[col] != num]
            else:
                res = pd.DataFrame()

            num_display = _format_number(num)
            if res.empty:
                return f"Found 0 matching rows for {col} {op} {num_display}."
            return f"Found {len(res)} matching rows for {col} {op} {num_display}:\n{res.head(10).to_string()}"

        keywords = _extract_keywords(q_clean)
        if not keywords:
            return f"Preview:\n{data.head(5).to_string()}"

        pattern = "|".join(re.escape(k) for k in keywords)
        row_text = data.astype(str).agg(" ".join, axis=1)
        res = data[row_text.str.contains(pattern, case=False, na=False, regex=True)]
        if res.empty:
            return "Filtered 0 matches."
        return f"Filtered {len(res)} matches.\n{res.head(10).to_string()}"

    # Default: Search
    keywords = _extract_keywords(q_clean)
    if not keywords:
        return f"Preview:\n{data.head(5).to_string()}"

    pattern = "|".join(re.escape(k) for k in keywords)
    row_text = data.astype(str).agg(" ".join, axis=1)
    res = data[row_text.str.contains(pattern, case=False, na=False, regex=True)]
    if res.empty:
        return "Found 0 matches."
    return f"Found {len(res)} matches.\n{res.head(10).to_string()}"


def _execute_pdf_action(data: str, intent: str, q_clean: str) -> str:
    if not data or not data.strip():
        return "PDF empty or contains no extractable text."

    text = data.strip()
    if intent == "Summary":
        flat = re.sub(r"\s+", " ", text)
        if len(flat) > 400:
            return flat[:400].rstrip() + "... [Truncated]"
        return flat

    if intent == "Count":
        words = len(text.split())
        return f"Total characters: {len(text)} | Total words: {words}"

    if intent == "Analytics":
        words_raw = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]*", text.lower())
        filtered = [w for w in words_raw if len(w) > 2 and w not in _COMMON_STOPWORDS]
        top_terms = ", ".join(f"{term} ({count})" for term, count in Counter(filtered).most_common(5))
        lines = [ln for ln in text.splitlines() if ln.strip()]
        return (
            f"PDF analytics: {len(text)} characters, {len(text.split())} words, {len(lines)} lines.\n"
            f"Top terms: {top_terms if top_terms else 'N/A'}"
        )

    keywords = _extract_keywords(q_clean)
    if not keywords:
        flat = re.sub(r"\s+", " ", text)
        preview = flat[:300].rstrip() + ("... [Truncated]" if len(flat) > 300 else "")
        return f"Preview:\n{preview}"

    segments = [seg.strip() for seg in re.split(r"(?<=[.!?])\s+|\n+", text) if seg.strip()]
    matches = [seg for seg in segments if any(k in seg.lower() for k in keywords)]
    if not matches:
        return "No matches found."
    return "Matches found:\n- " + "\n- ".join(matches[:5])


def execute_action(data: object, intent: str, q_clean: str) -> str:
    """Execute a detected intent against loaded spreadsheet or PDF data."""
    if not q_clean or not str(q_clean).strip():
        return "Please enter a non-empty query."

    q_norm = str(q_clean).strip().lower()
    if isinstance(data, pd.DataFrame):
        return _execute_spreadsheet_action(data, intent, q_norm)
    if isinstance(data, str):
        return _execute_pdf_action(data, intent, q_norm)
    return "Unsupported data type."


def process_document(file_path: str, raw_query: str) -> dict[str, str]:
    """Load a document, normalize query, detect intent, and execute it.

    Returns a dictionary with keys:
    File Type, Original Query, Corrected Query, Detected Intent, Result.
    """
    original_query = "" if raw_query is None else str(raw_query)
    if not original_query.strip():
        return {
            "File Type": "Unknown",
            "Original Query": original_query,
            "Corrected Query": "",
            "Detected Intent": "Empty",
            "Result": "Please enter a non-empty query.",
        }

    if not file_path:
        raise ValueError("No file path provided.")

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()
    if ext in SUPPORTED_PDF_EXTENSIONS:
        data: object = parse_pdf(file_path)
        f_type = "PDF"
    elif ext in SUPPORTED_SPREADSHEET_EXTENSIONS:
        data = parse_spreadsheet(file_path)
        f_type = "Spreadsheet"
    else:
        supported = ", ".join(SUPPORTED_EXTENSIONS)
        raise ValueError(f"Unsupported file format '{ext}'. Supported formats: {supported}")

    protected_words = _build_protected_words(data)
    q_clean = clean_text(original_query, protected_words=protected_words)
    intent = get_intent(q_clean)
    result = execute_action(data, intent, q_clean)

    return {
        "File Type": f_type,
        "Original Query": original_query,
        "Corrected Query": q_clean,
        "Detected Intent": intent,
        "Result": result,
    }
