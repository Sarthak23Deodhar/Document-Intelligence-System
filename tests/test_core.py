import sys
from pathlib import Path

import pandas as pd
import pytest

import core

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV = str(REPO_ROOT / "sample.csv")
SAMPLE_PDF = str(REPO_ROOT / "sample.pdf")


class TestHeadlessImport:
    def test_core_does_not_import_gui_libraries(self):
        assert "tkinter" not in sys.modules
        assert "customtkinter" not in sys.modules


class TestSpellCorrection:
    def test_corrects_common_typos(self):
        assert core.clean_text("summrize this document") == "summarize this document"
        assert core.clean_text("avarage of prce") == "average of price"
        assert core.clean_text("filtr heighest rating") == "filter highest rating"
        assert core.clean_text("serch laptops") == "search laptops"

    def test_preserves_numbers_and_operators(self):
        assert core.clean_text("price>5000") == "price > 5000"
        assert core.clean_text("rating >= 4.5") == "rating >= 4.5"
        assert core.clean_text("stock<=10") == "stock <= 10"

    def test_preserves_protected_words_and_domain_tokens(self):
        assert core.clean_text("tldr?") == "tldr"
        assert core.clean_text("find lenovo", protected_words=["lenovo"]) == "find lenovo"
        assert core.clean_text("find macbook", protected_words=["macbook"]) == "find macbook"

    def test_empty_and_none_input(self):
        assert core.clean_text("") == ""
        assert core.clean_text("   ") == ""
        assert core.clean_text(None) == ""


class TestIntentDetection:
    @pytest.mark.parametrize(
        ("query", "expected"),
        [
            ("summarize this document", "Summary"),
            ("give me a tldr", "Summary"),
            ("overview of data", "Summary"),
            ("how many rows are there", "Count"),
            ("count items", "Count"),
            ("sort by stock lowest", "Sorting"),
            ("top 5 highest price", "Sorting"),
            ("average of price", "Aggregation"),
            ("total stock", "Aggregation"),
            ("max price", "Aggregation"),
            ("minimum rating", "Aggregation"),
            ("median price", "Aggregation"),
            ("filter electronics", "Filter"),
            ("price > 50000", "Filter"),
            ("rating above 4.7", "Filter"),
            ("analyze this spreadsheet", "Analytics"),
            ("find samsung", "Search"),
            ("find gaming mouse", "Search"),
            ("find laptop", "Search"),
            ("account details", "Search"),
            ("", "Empty"),
        ],
    )
    def test_intent_rules(self, query, expected):
        assert core.get_intent(query) == expected


class TestColumnMatching:
    def test_word_boundary_avoids_id_false_positive(self):
        cols = ["ID", "Product", "Price", "Rating"]
        assert core.find_matching_column(cols, "find highest price") == "Price"
        assert core.find_matching_column(cols, "provide overview") is None
        assert core.find_matching_column(cols, "sort by id") == "ID"

    def test_prefers_longer_column_name(self):
        cols = ["Price", "Unit Price"]
        assert core.find_matching_column(cols, "average unit price") == "Unit Price"


class TestSpreadsheetOperations:
    def test_summary(self):
        res = core.process_document(SAMPLE_CSV, "summarize this file")
        assert res["File Type"] == "Spreadsheet"
        assert res["Detected Intent"] == "Summary"
        assert "25 rows, 7 columns" in res["Result"]
        assert "Product" in res["Result"]

    def test_count(self):
        res = core.process_document(SAMPLE_CSV, "how many rows")
        assert res["Detected Intent"] == "Count"
        assert res["Result"] == "Total rows: 25"

    def test_sort_ascending_and_descending(self):
        asc = core.process_document(SAMPLE_CSV, "sort by stock lowest")
        assert asc["Detected Intent"] == "Sorting"
        assert "ascending" in asc["Result"]

        desc = core.process_document(SAMPLE_CSV, "top 3 highest price")
        assert desc["Detected Intent"] == "Sorting"
        assert "descending" in desc["Result"]
        assert "Ergonomic Office Chair" in desc["Result"]
        assert "MacBook Air M2" in desc["Result"]

    def test_sort_missing_column(self):
        res = core.process_document(SAMPLE_CSV, "sort by nonexistent")
        assert res["Detected Intent"] == "Sorting"
        assert "Could not determine which column" in res["Result"]
        assert "Available columns:" in res["Result"]

    def test_aggregations(self):
        avg = core.process_document(SAMPLE_CSV, "average of price")
        assert avg["Detected Intent"] == "Aggregation"
        df = pd.read_csv(SAMPLE_CSV)
        assert avg["Result"] == f"Average of Price: {int(df['Price'].mean())}"

        avg_rating = core.process_document(SAMPLE_CSV, "average of rating")
        assert avg_rating["Result"] == f"Average of Rating: {df['Rating'].mean():.2f}"

        total = core.process_document(SAMPLE_CSV, "sum of stock")
        assert f"Total sum of Stock: {int(df['Stock'].sum())}" == total["Result"]

        maximum = core.process_document(SAMPLE_CSV, "max price")
        assert f"Maximum Price: {int(df['Price'].max())}" == maximum["Result"]

        minimum = core.process_document(SAMPLE_CSV, "minimum rating")
        assert f"Minimum Rating: {df['Rating'].min():.2f}" == minimum["Result"]

    def test_aggregation_non_numeric_column(self):
        res = core.process_document(SAMPLE_CSV, "average of brand")
        assert res["Detected Intent"] == "Aggregation"
        assert "not numeric" in res["Result"]

    def test_numeric_filters_including_decimals(self):
        above = core.process_document(SAMPLE_CSV, "filter price > 80000")
        assert above["Detected Intent"] == "Filter"
        assert "Found 4 matching rows for Price > 80000:" in above["Result"]

        decimal_filter = core.process_document(SAMPLE_CSV, "rating >= 4.9")
        assert decimal_filter["Detected Intent"] == "Filter"
        assert "Found 2 matching rows for Rating >= 4.90:" in decimal_filter["Result"]
        assert "MacBook Air M2" in decimal_filter["Result"]
        assert "iPad Pro 11-inch" in decimal_filter["Result"]

        below = core.process_document(SAMPLE_CSV, "price below 2000")
        assert below["Detected Intent"] == "Filter"
        assert "Water Bottle Stainless Steel" in below["Result"]
        assert "Notebook A5" in below["Result"]

    def test_filter_non_numeric_column_with_comparison(self):
        res = core.process_document(SAMPLE_CSV, "filter brand > 10")
        assert "not numeric" in res["Result"]

    def test_keyword_filter_and_search_preserve_brands(self):
        samsung = core.process_document(SAMPLE_CSV, "find samsung")
        assert samsung["Detected Intent"] == "Search"
        assert "Found 2 matches." in samsung["Result"]
        assert "Samsung" in samsung["Result"]

        lenovo = core.process_document(SAMPLE_CSV, "find lenovo")
        assert lenovo["Corrected Query"] == "find lenovo"
        assert "ThinkPad T14" in lenovo["Result"]

        macbook = core.process_document(SAMPLE_CSV, "find macbook")
        assert macbook["Corrected Query"] == "find macbook"
        assert "MacBook Air M2" in macbook["Result"]

    def test_regex_metacharacters_do_not_crash(self):
        res = core.process_document(SAMPLE_CSV, "find (monitor) [4k]+ *test?")
        assert res["Detected Intent"] == "Search"
        assert "4K Monitor" in res["Result"]

    def test_analytics(self):
        res = core.process_document(SAMPLE_CSV, "analyze this spreadsheet")
        assert res["Detected Intent"] == "Analytics"
        assert "Numeric summary:" in res["Result"]
        assert "Price" in res["Result"]

    def test_typo_end_to_end(self):
        res = core.process_document(SAMPLE_CSV, "avarage of prce")
        assert res["Corrected Query"] == "average of price"
        assert res["Detected Intent"] == "Aggregation"
        assert "Average of Price:" in res["Result"]


class TestPdfOperations:
    def test_pdf_summary(self):
        res = core.process_document(SAMPLE_PDF, "summarize this document")
        assert res["File Type"] == "PDF"
        assert res["Detected Intent"] == "Summary"
        assert len(res["Result"]) > 0
        assert "[Truncated]" in res["Result"]

    def test_pdf_short_summary_not_truncated(self):
        result = core.execute_action("Short document text.", "Summary", "summarize")
        assert result == "Short document text."
        assert "[Truncated]" not in result

    def test_pdf_count(self):
        res = core.process_document(SAMPLE_PDF, "count characters")
        assert res["Detected Intent"] == "Count"
        assert "Total characters:" in res["Result"]
        assert "Total words:" in res["Result"]

    def test_pdf_search_preserves_domain_terms_and_casing(self):
        res = core.process_document(SAMPLE_PDF, "find hackathon")
        assert res["Corrected Query"] == "find hackathon"
        assert res["Detected Intent"] == "Search"
        assert "Matches found:" in res["Result"]
        assert "Hackathon" in res["Result"]

    def test_pdf_analytics(self):
        res = core.process_document(SAMPLE_PDF, "analyze this pdf")
        assert res["Detected Intent"] == "Analytics"
        assert "PDF analytics:" in res["Result"]
        assert "Top terms:" in res["Result"]

    def test_pdf_empty_text(self):
        assert "empty" in core.execute_action("", "Summary", "summarize").lower()


class TestEdgeCases:
    def test_empty_query(self):
        res = core.process_document(SAMPLE_CSV, "   ")
        assert res["Detected Intent"] == "Empty"
        assert "non-empty" in res["Result"].lower()

    def test_missing_file_raises(self):
        with pytest.raises(FileNotFoundError):
            core.process_document(str(REPO_ROOT / "does_not_exist.csv"), "summarize")

    def test_unsupported_extension_raises(self, tmp_path):
        txt_file = tmp_path / "notes.txt"
        txt_file.write_text("hello world", encoding="utf-8")
        with pytest.raises(ValueError, match="Unsupported file format"):
            core.process_document(str(txt_file), "summarize")

    def test_empty_csv_file(self, tmp_path):
        empty_csv = tmp_path / "empty.csv"
        empty_csv.write_text("", encoding="utf-8")
        res = core.process_document(str(empty_csv), "summarize")
        assert "empty" in res["Result"].lower()

    def test_headers_only_csv(self, tmp_path):
        headers_csv = tmp_path / "headers.csv"
        headers_csv.write_text("A,B,C\n", encoding="utf-8")
        res = core.process_document(str(headers_csv), "summarize")
        assert "no data rows" in res["Result"].lower()

    def test_latin1_csv_encoding(self, tmp_path):
        latin_csv = tmp_path / "latin.csv"
        latin_csv.write_bytes("Name,Price\nCaf\xe9 Mug,500\n".encode("latin-1"))
        res = core.process_document(str(latin_csv), "count rows")
        assert res["Result"] == "Total rows: 1"

    def test_uppercase_csv_extension(self, tmp_path):
        upper_csv = tmp_path / "DATA.CSV"
        upper_csv.write_text("Name,Price\nPen,10\n", encoding="utf-8")
        res = core.process_document(str(upper_csv), "count rows")
        assert res["Result"] == "Total rows: 1"

    def test_xlsx_file(self, tmp_path):
        xlsx_path = tmp_path / "items.xlsx"
        pd.DataFrame({"Item": ["A", "B"], "Price": [10, 20]}).to_excel(xlsx_path, index=False)
        res = core.process_document(str(xlsx_path), "average price")
        assert res["Result"] == "Average of Price: 15"
