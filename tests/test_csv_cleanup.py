from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from csv_cleanup import (  # noqa: E402
    clean_rows,
    main,
    normalize_email,
    normalize_name,
    normalize_phone,
    read_csv,
)


def test_normalize_phone_accepts_common_formats():
    expected = "+1 905 555 0148"
    assert normalize_phone("9055550148")[0] == expected
    assert normalize_phone("(905) 555-0148")[0] == expected
    assert normalize_phone("1-905-555-0148")[0] == expected
    assert normalize_phone("+1 905 555 0148")[0] == expected


def test_normalize_phone_rejects_short_numbers():
    number, issues = normalize_phone("555-0148")
    assert number == "555-0148"
    assert "invalid phone" in issues


def test_normalize_email_and_name():
    email, issues = normalize_email("  Jane.Doe@Example.COM ")
    assert email == "jane.doe@example.com"
    assert issues == []
    assert normalize_name("  john   smith ") == "John Smith"
    assert normalize_name("mary-anne o'brien") == "Mary-Anne O'Brien"
    _, invalid = normalize_email("pat.singh@")
    assert "invalid email" in invalid


def test_clean_rows_dedupes_and_drops_invalid():
    rows = [
        {"name": "jane doe", "email": "jane@example.com", "phone": "905-555-0148", "city": "burlington", "notes": ""},
        {"name": "Jane Doe", "email": "JANE@EXAMPLE.COM", "phone": "19055550148", "city": "Burlington", "notes": "dup"},
        {"name": "", "email": "nope", "phone": "555", "city": "", "notes": ""},
        {"name": "  ", "email": "  ", "phone": "  ", "city": "", "notes": ""},
    ]
    result = clean_rows(rows)
    assert result.input_rows == 4
    assert result.empty_rows == 1
    assert result.duplicates_removed == 1
    assert len(result.dropped) == 1
    assert len(result.rows) == 1
    assert result.rows[0]["name"] == "Jane Doe"
    assert result.rows[0]["email"] == "jane@example.com"
    assert result.rows[0]["phone"] == "+1 905 555 0148"
    assert result.rows[0]["city"] == "Burlington"


def test_sample_file_and_cli(tmp_path: Path):
    sample = ROOT / "sample_data" / "messy_contacts.csv"
    output = tmp_path / "cleaned.csv"
    report = tmp_path / "report.txt"
    exit_code = main([str(sample), "-o", str(output), "--report", str(report)])
    assert exit_code == 0
    cleaned = read_csv(output)
    emails = [row["email"] for row in cleaned]
    assert emails == [
        "jane.doe@example.com",
        "mary.anne@example.org",
        "alex@example.com",
        "samira.khan@example.ca",
    ]
    assert cleaned[0]["name"] == "John Smith" or cleaned[0]["email"] == "jane.doe@example.com"
    # First valid unique row is John Smith / jane.doe@example.com (header name was messy).
    assert cleaned[0]["name"] == "John Smith"
    assert "Clean rows written: 4" in report.read_text(encoding="utf-8")
