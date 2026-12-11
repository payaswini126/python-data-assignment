#!/usr/bin/env python3
"""Problem 1.1 - fetch books from the Open Library Search API, store them in SQLite, display them.

API docs: https://openlibrary.org/dev/docs/api/search

Example:
    python books_api_sqlite.py --query "python programming" --limit 15
    python books_api_sqlite.py --show-only            # just print what is already stored
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from http_utils import ApiError, build_session, get_json

log = logging.getLogger("books")

OPEN_LIBRARY_URL = "https://openlibrary.org/search.json"
FIELDS = "key,title,author_name,first_publish_year"

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    source_key       TEXT    NOT NULL UNIQUE,          -- Open Library work id, e.g. /works/OL123W
    title            TEXT    NOT NULL,
    author           TEXT    NOT NULL,
    publication_year INTEGER CHECK (publication_year IS NULL OR publication_year BETWEEN 0 AND 2100),
    fetched_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_books_author ON books(author);
CREATE INDEX IF NOT EXISTS idx_books_year   ON books(publication_year);
"""

UPSERT_SQL = """
INSERT INTO books (source_key, title, author, publication_year)
VALUES (:source_key, :title, :author, :publication_year)
ON CONFLICT(source_key) DO UPDATE SET
    title            = excluded.title,
    author           = excluded.author,
    publication_year = excluded.publication_year,
    fetched_at       = datetime('now')
"""


@dataclass(frozen=True)
class Book:
    source_key: str
    title: str
    author: str
    publication_year: int | None

    def as_row(self) -> dict[str, Any]:
        return self.__dict__.copy()


def parse_book(doc: dict[str, Any]) -> Book | None:
    """Map one Open Library search doc to a Book; return None if it lacks a key or title."""
    key = doc.get("key")
    title = (doc.get("title") or "").strip()
    if not key or not title:
        return None
    authors = [a.strip() for a in doc.get("author_name") or [] if a and a.strip()]
    year = doc.get("first_publish_year")
    return Book(
        source_key=str(key),
        title=title,
        author=", ".join(authors) if authors else "Unknown",
        publication_year=int(year) if isinstance(year, int) else None,
    )


def fetch_books(query: str, limit: int, session=None) -> list[Book]:
    """Call the Open Library search API and return parsed, de-duplicated books."""
    session = session or build_session()
    payload = get_json(session, OPEN_LIBRARY_URL, params={"q": query, "limit": limit, "fields": FIELDS})
    if not isinstance(payload, dict) or not isinstance(payload.get("docs"), list):
        raise ApiError("Unexpected response shape: missing 'docs' list")
    books: dict[str, Book] = {}
    for doc in payload["docs"]:
        book = parse_book(doc) if isinstance(doc, dict) else None
        if book:
            books[book.source_key] = book
    log.info("Fetched %d books (%d reported by API)", len(books), payload.get("numFound", 0))
    return list(books.values())


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_books(conn: sqlite3.Connection, books: Iterable[Book]) -> int:
    """Insert or update books in one transaction; returns the number of rows written."""
    rows = [b.as_row() for b in books]
    with conn:  # commits on success, rolls back on error
        conn.executemany(UPSERT_SQL, rows)
    return len(rows)


def load_books(conn: sqlite3.Connection, order_by: str = "year") -> list[sqlite3.Row]:
    order = {
        "year": "publication_year IS NULL, publication_year, title",
        "title": "title COLLATE NOCASE",
        "author": "author COLLATE NOCASE, title",
    }[order_by]  # whitelisted, never user text in SQL
    return conn.execute(f"SELECT title, author, publication_year FROM books ORDER BY {order}").fetchall()


def format_table(rows: list[sqlite3.Row] | list[dict], max_width: int = 45) -> str:
    headers = ["#", "Title", "Author", "Year"]
    def cut(text: str) -> str:
        return text if len(text) <= max_width else text[: max_width - 1] + "…"
    body = [
        [str(i), cut(r["title"]), cut(r["author"]), str(r["publication_year"] or "-")]
        for i, r in enumerate(rows, 1)
    ]
    widths = [max(len(h), *(len(row[c]) for row in body)) if body else len(h) for c, h in enumerate(headers)]
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    def fmt(cells):
        return "| " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |"
    return "\n".join([line, fmt(headers), line.replace("-", "=")] + [fmt(r) for r in body] + [line])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Fetch books from Open Library into SQLite and display them.")
    p.add_argument("--query", "-q", default="python programming", help="search text (default: %(default)s)")
    p.add_argument("--limit", "-n", type=int, default=15, help="max books to fetch, 1-100 (default: %(default)s)")
    p.add_argument("--db", default="books.db", help="SQLite file (default: %(default)s)")
    p.add_argument("--order-by", choices=["year", "title", "author"], default="year")
    p.add_argument("--show-only", action="store_true", help="skip the API call and print stored rows")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    if not 1 <= args.limit <= 100:
        p.error("--limit must be between 1 and 100")

    conn = connect(args.db)
    try:
        if not args.show_only:
            try:
                books = fetch_books(args.query, args.limit)
            except ApiError as exc:
                log.error("%s", exc)
                return 1
            log.info("Upserted %d rows into %s", upsert_books(conn, books), args.db)
        rows = load_books(conn, args.order_by)
        total = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        print(format_table(rows))
        print(f"{total} books stored in {args.db}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
