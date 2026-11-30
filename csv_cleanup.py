#!/usr/bin/env python3
"""Clean a messy contacts CSV: trim, normalize, validate, and dedupe."""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

EMAIL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._%+\-]*[a-z0-9])?@[a-z0-9](?:[a-z0-9.\-]*[a-z0-9])?\.[a-z]{2,}$")
PREFERRED_FIELDS = ("name", "email", "phone", "city", "notes")
NAME_SMALL = {"and", "of", "the", "de", "da", "van", "von"}


def trim(value: str | None) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\u00a0", " ")).strip()


def normalize_email(value: str) -> tuple[str, list[str]]:
    email = trim(value).lower()
    if not email:
        return "", ["missing email"]
    if not EMAIL_RE.match(email):
        return email, ["invalid email"]
    return email, []


def digits_only(value: str) -> str:
    return re.sub(r"\D", "", value)


def normalize_phone(value: str) -> tuple[str, list[str]]:
    raw = trim(value)
    if not raw:
        return "", ["missing phone"]
    digits = digits_only(raw)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        return raw, ["invalid phone"]
    formatted = f"+1 {digits[0:3]} {digits[3:6]} {digits[6:10]}"
    return formatted, []


def normalize_name(value: str) -> str:
    text = trim(value)
    if not text:
        return ""
    parts = []
    for i, token in enumerate(re.split(r"(\s+|-)", text)):
        if token in {" ", "-", ""}:
            parts.append(token)
            continue
        lower = token.lower()
        if "'" in token and len(token) > 2:
            head, tail = token.split("'", 1)
            parts.append(head[:1].upper() + head[1:].lower() + "'" + (tail[:1].upper() + tail[1:].lower()))
        elif i > 0 and lower in NAME_SMALL:
            parts.append(lower)
        else:
            parts.append(token[:1].upper() + token[1:].lower())
    return "".join(parts)


def normalize_city(value: str) -> str:
    return normalize_name(value)


@dataclass
class CleanResult:
    rows: list[dict[str, str]] = field(default_factory=list)
    dropped: list[dict[str, str]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    input_rows: int = 0
    empty_rows: int = 0
    duplicates_removed: int = 0


def _row_key(row: dict[str, str]) -> str | None:
    if row.get("email"):
        return f"email:{row['email']}"
    if row.get("phone") and row.get("name"):
        return f"phone-name:{row['phone']}|{row['name'].lower()}"
    if row.get("phone"):
        return f"phone:{row['phone']}"
    return None


def clean_rows(rows: Iterable[dict[str, str]]) -> CleanResult:
    result = CleanResult()
    seen: set[str] = set()

    for raw in rows:
        result.input_rows += 1
        if not any(trim(v) for v in raw.values()):
            result.empty_rows += 1
            continue

        issues: list[str] = []
        name = normalize_name(raw.get("name", ""))
        email, email_issues = normalize_email(raw.get("email", ""))
        phone, phone_issues = normalize_phone(raw.get("phone", ""))
        city = normalize_city(raw.get("city", ""))
        notes = trim(raw.get("notes", ""))
        issues.extend(email_issues)
        issues.extend(phone_issues)
        if not name:
            issues.append("missing name")

        cleaned = {
            "name": name,
            "email": email,
            "phone": phone,
            "city": city,
            "notes": notes,
            "issues": "; ".join(issues),
        }

        if email_issues or phone_issues or not name:
            result.dropped.append(cleaned)
            result.issues.extend(f"row {result.input_rows}: {item}" for item in issues)
            continue

        key = _row_key(cleaned)
        if key and key in seen:
            result.duplicates_removed += 1
            result.issues.append(f"row {result.input_rows}: duplicate of {key}")
            continue
        if key:
            seen.add(key)
        result.rows.append({k: cleaned[k] for k in ("name", "email", "phone", "city", "notes")})

    return result


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise SystemExit("Input CSV has no header row.")
        headers = [trim(name).lower() for name in reader.fieldnames]
        missing = [name for name in ("name", "email", "phone") if name not in headers]
        if missing:
            raise SystemExit(f"Input CSV is missing required columns: {', '.join(missing)}")
        rows = []
        for raw in reader:
            rows.append({trim(k).lower(): (v or "") for k, v in raw.items() if k})
        return rows


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def format_report(result: CleanResult) -> str:
    issue_counts = Counter(item.split(": ", 1)[-1].split(" of ")[0] for item in result.issues)
    lines = [
        "CSV cleanup report",
        f"Input rows: {result.input_rows}",
        f"Empty rows skipped: {result.empty_rows}",
        f"Clean rows written: {len(result.rows)}",
        f"Invalid rows dropped: {len(result.dropped)}",
        f"Duplicates removed: {result.duplicates_removed}",
    ]
    if issue_counts:
        lines.append("Issue counts:")
        for label, count in issue_counts.most_common():
            lines.append(f"  - {label}: {count}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Clean a messy contacts CSV (trim, normalize phone/email/case, validate, dedupe)."
    )
    parser.add_argument("input", type=Path, help="Path to the messy CSV")
    parser.add_argument("-o", "--output", type=Path, help="Where to write the cleaned CSV (default: stdout)")
    parser.add_argument("--report", type=Path, help="Write a text report to this path (also prints to stderr)")
    parser.add_argument(
        "--keep-invalid",
        action="store_true",
        help="Include invalid rows in the output with an issues column instead of dropping them",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = clean_rows(read_csv(args.input))

    if args.keep_invalid:
        output_rows = [{**row, "issues": ""} for row in result.rows]
        output_rows.extend({k: row.get(k, "") for k in ("name", "email", "phone", "city", "notes", "issues")} for row in result.dropped)
        fields = ["name", "email", "phone", "city", "notes", "issues"]
    else:
        output_rows = result.rows
        fields = ["name", "email", "phone", "city", "notes"]

    if args.output:
        write_csv(args.output, output_rows, fields)
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    report = format_report(result)
    sys.stderr.write(report)
    if args.report:
        args.report.write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
