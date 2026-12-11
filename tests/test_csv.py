"""Tests for csv_to_sqlite using temp files and an in-memory database."""
import sqlite3
from pathlib import Path

import pytest

import csv_to_sqlite as importer

CSV = """name,email,city
Asha, Asha@Example.com ,Bengaluru
Ravi,ravi@example.com,Pune
Asha Dup,asha@example.com,Bengaluru
Bad Email,not-an-email,Delhi
,nobody@example.com,Goa
Space,has space@example.com,Goa
"""


@pytest.mark.parametrize("email,ok", [
    ("a.b@example.co.in", True), ("x+tag@example.com", True),
    ("no-at.example.com", False), ("a@b", False), ("a..b@example.com", False), ("a b@example.com", False),
])
def test_email_validation(email, ok):
    assert importer.is_valid_email(email) is ok


def test_import_counts_and_normalises(tmp_path):
    path = tmp_path / "u.csv"
    path.write_text(CSV)
    conn = importer.connect(":memory:")
    report = importer.import_csv(path, conn)
    assert (report.read, report.inserted, report.skipped_duplicates, report.invalid) == (6, 2, 1, 3)
    emails = [r[0] for r in conn.execute("SELECT email FROM users ORDER BY email")]
    assert emails == ["asha@example.com", "ravi@example.com"]


def test_reimport_skips_existing(tmp_path):
    path = tmp_path / "u.csv"
    path.write_text(CSV)
    conn = importer.connect(":memory:")
    importer.import_csv(path, conn)
    again = importer.import_csv(path, conn)
    assert again.inserted == 0 and again.skipped_duplicates == 3


def test_missing_column_raises(tmp_path):
    path = tmp_path / "u.csv"
    path.write_text("full_name,mail\nA,a@example.com\n")
    with pytest.raises(ValueError):
        importer.import_csv(path, importer.connect(":memory:"))


def test_transaction_rolls_back_on_db_error(tmp_path, monkeypatch):
    path = tmp_path / "u.csv"
    path.write_text(CSV)
    conn = importer.connect(":memory:")
    monkeypatch.setattr(importer, "INSERT_SQL", "INSERT INTO users (name, email, city, nope) VALUES (?, ?, ?)")
    with pytest.raises(sqlite3.DatabaseError):
        importer.import_csv(path, conn)
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_sample_file_imports(tmp_path, capsys):
    db = tmp_path / "users.db"
    assert importer.main([str(Path(__file__).resolve().parents[1] / "data" / "users.csv"), "--db", str(db)]) == 0
    assert "inserted: 8" in capsys.readouterr().out
