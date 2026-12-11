"""Offline tests for books_api_sqlite: the HTTP layer is mocked, SQLite runs in memory."""
from unittest.mock import MagicMock

import pytest
import requests

import books_api_sqlite as books
from http_utils import ApiError

SAMPLE = {
    "numFound": 3,
    "docs": [
        {"key": "/works/OL1W", "title": "Fluent Python", "author_name": ["Luciano Ramalho"], "first_publish_year": 2014},
        {"key": "/works/OL2W", "title": "Untitled-ish", "author_name": [], "first_publish_year": None},
        {"key": "/works/OL1W", "title": "Fluent Python", "author_name": ["Luciano Ramalho"], "first_publish_year": 2014},
        {"title": "No key, must be skipped"},
    ],
}


def fake_session(payload=None, exc=None):
    session = MagicMock()
    if exc:
        session.get.side_effect = exc
    else:
        resp = MagicMock()
        resp.json.return_value = payload
        resp.raise_for_status.return_value = None
        session.get.return_value = resp
    return session


def test_parse_book_maps_fields():
    b = books.parse_book({"key": "/works/X", "title": " T ", "author_name": ["A", "B"], "first_publish_year": 1999})
    assert b == books.Book("/works/X", "T", "A, B", 1999)
    assert books.parse_book({"key": "/works/X"}) is None


def test_fetch_books_dedupes_and_sends_params():
    session = fake_session(SAMPLE)
    result = books.fetch_books("python", 5, session=session)
    assert [b.source_key for b in result] == ["/works/OL1W", "/works/OL2W"]
    assert result[1].author == "Unknown" and result[1].publication_year is None
    _, kwargs = session.get.call_args
    assert kwargs["params"]["q"] == "python" and kwargs["params"]["limit"] == 5
    assert kwargs["timeout"]  # a timeout is always set


def test_fetch_books_wraps_network_errors():
    with pytest.raises(ApiError):
        books.fetch_books("x", 1, session=fake_session(exc=requests.ConnectionError("down")))


def test_fetch_books_rejects_bad_shape():
    with pytest.raises(ApiError):
        books.fetch_books("x", 1, session=fake_session({"unexpected": True}))


def test_upsert_is_idempotent_and_updates():
    conn = books.connect(":memory:")
    b = books.Book("/works/OL1W", "Fluent Python", "Luciano Ramalho", 2014)
    books.upsert_books(conn, [b])
    books.upsert_books(conn, [books.Book("/works/OL1W", "Fluent Python, 2nd ed.", "Luciano Ramalho", 2022)])
    rows = books.load_books(conn)
    assert len(rows) == 1
    assert rows[0]["title"] == "Fluent Python, 2nd ed." and rows[0]["publication_year"] == 2022


def test_main_end_to_end_with_mocked_api(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(books, "build_session", lambda: fake_session(SAMPLE))
    db = tmp_path / "b.db"
    assert books.main(["--query", "python", "--limit", "5", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "Fluent Python" in out and "2 books stored" in out


def test_format_table_handles_empty():
    assert "Title" in books.format_table([])
