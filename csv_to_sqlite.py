#!/usr/bin/env python3
"""Problem 1.3 - import a CSV of users (name, email, ...) into SQLite.

Each row is trimmed, the email is validated and lower-cased, duplicates (inside the file and
against rows already in the database) are skipped, and every good row is inserted in ONE
transaction with executemany. A summary of inserted / skipped / invalid rows is printed.

    python csv_to_sqlite.py data/users.csv --db users.db
"""
from __future__ import annotations

import argparse
import csv
import logging
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("csv_import")

# Pragmatic email check: one @, no spaces, no consecutive dots, a dotted domain with a 2+ letter TLD.
EMAIL_RE = re.compile(r"^(?!.*\.\.)[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL CHECK (length(trim(name)) > 0),
    email       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    city        TEXT,
    imported_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""
INSERT_SQL = "INSERT OR IGNORE INTO users (name, email, city) VALUES (?, ?, ?)"


@dataclass
class ImportReport:
    read: int = 0
    inserted: int = 0
    skipped_duplicates: int = 0
    invalid: int = 0
    problems: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return (f"rows read: {self.read} | inserted: {self.inserted} | "
                f"skipped (duplicates): {self.skipped_duplicates} | invalid: {self.invalid}")


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_RE.fullmatch(email)) and len(email) <= 254


def clean_row(row: dict[str, str | None]) -> tuple[str, str, str | None]:
    def get(key: str) -> str:
        return (row.get(key) or "").strip()
    return get("name"), get("email").lower(), get("city") or None


def read_rows(csv_path: Path) -> tuple[list[dict], list[str]]:
    with csv_path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        headers = [h.strip().lower() for h in reader.fieldnames or []]
        reader.fieldnames = headers
        missing = {"name", "email"} - set(headers)
        if missing:
            raise ValueError(f"CSV is missing required column(s): {sorted(missing)}")
        return list(reader), headers


def import_csv(csv_path: Path, conn: sqlite3.Connection) -> ImportReport:
    rows, _ = read_rows(csv_path)
    report = ImportReport(read=len(rows))
    existing = {r[0] for r in conn.execute("SELECT lower(email) FROM users")}
    seen: set[str] = set()
    batch: list[tuple[str, str, str | None]] = []

    for line_no, raw in enumerate(rows, start=2):  # line 1 is the header
        name, email, city = clean_row(raw)
        if not name:
            report.invalid += 1
            report.problems.append(f"line {line_no}: missing name")
            continue
        if not is_valid_email(email):
            report.invalid += 1
            report.problems.append(f"line {line_no}: invalid email {email!r}")
            continue
        if email in seen or email in existing:
            report.skipped_duplicates += 1
            report.problems.append(f"line {line_no}: duplicate email {email}")
            continue
        seen.add(email)
        batch.append((name, email, city))

    with conn:  # single transaction: all rows or none
        before = conn.total_changes
        conn.executemany(INSERT_SQL, batch)
        report.inserted = conn.total_changes - before
    report.skipped_duplicates += len(batch) - report.inserted  # rows a concurrent writer beat us to
    return report


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    return conn


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Import users from a CSV file into SQLite.")
    ap.add_argument("csv", type=Path, nargs="?", default=Path("data/users.csv"))
    ap.add_argument("--db", default="users.db")
    ap.add_argument("--quiet", action="store_true", help="do not list individual problem rows")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.csv.is_file():
        log.error("CSV file not found: %s", args.csv)
        return 1
    conn = connect(args.db)
    try:
        report = import_csv(args.csv, conn)
    except (ValueError, csv.Error, sqlite3.DatabaseError) as exc:
        log.error("Import failed, nothing written: %s", exc)
        return 1
    finally:
        total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        conn.close()
    if not args.quiet:
        for problem in report.problems:
            print(f"  - {problem}")
    print(report)
    print(f"users table now holds {total} rows ({args.db})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
