# Python Data Assignment: APIs, SQLite, pandas and charts

Three small, tested Python 3 command-line tools for **Problem Statement 1** of a take-home assignment, by **Payaswini N**.

| # | Task | Script | Data source |
|---|------|--------|-------------|
| 1.1 | Fetch books from a REST API, store them in SQLite, display them | [`books_api_sqlite.py`](books_api_sqlite.py) | Live [Open Library Search API](https://openlibrary.org/dev/docs/api/search) |
| 1.2 | Fetch student test scores from an API, average them, draw a bar chart | [`scores_api_chart.py`](scores_api_chart.py) | Bundled local mock API ([`mock_scores_api.py`](mock_scores_api.py)) serving **synthetic** data |
| 1.3 | Import users from a CSV file into SQLite | [`csv_to_sqlite.py`](csv_to_sqlite.py) | [`data/users.csv`](data/users.csv) (sample, `example.com` emails) |

## Quick start

```bash
git clone https://github.com/payaswini126/python-data-assignment.git
cd python-data-assignment
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -v                                     # 24 offline tests
```

Python 3.10+ is required.

## Design notes

* **Resilient HTTP** ([`http_utils.py`](http_utils.py)): one `requests.Session` with connect/read timeouts, automatic retries with exponential backoff on connection errors, 429 and 5xx (honouring `Retry-After`), and every failure turned into a single `ApiError` so the CLIs exit cleanly with code 1.
* **Safe SQL**: only parameterised queries; the one dynamic `ORDER BY` comes from a whitelist, never from user text.
* **Idempotent loads**: books use a `UNIQUE(source_key)` constraint and `INSERT ... ON CONFLICT DO UPDATE` (upsert), so re-running refreshes rows instead of duplicating them. Users use a `UNIQUE COLLATE NOCASE` email.
* **Transactions**: each batch is written with `executemany` inside `with conn:`, so it commits all rows or none (a test forces a failure and checks for the rollback).
* **Offline tests**: the HTTP layer is mocked with `unittest.mock`; the scores tests also exercise the real local mock server on `127.0.0.1`.

---

## 1.1 Books: Open Library API to SQLite

```bash
python books_api_sqlite.py --query "python programming" --limit 15
python books_api_sqlite.py --show-only --order-by author    # print what is stored, no API call
python books_api_sqlite.py --help
```

Each Open Library search result is mapped to `title`, `author` (all `author_name` values joined) and `publication_year` (`first_publish_year`). Records without a key or title are skipped, and duplicates are removed. Rows are upserted into `books.db`:

```sql
CREATE TABLE books (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    source_key       TEXT    NOT NULL UNIQUE,     -- Open Library work id
    title            TEXT    NOT NULL,
    author           TEXT    NOT NULL,
    publication_year INTEGER CHECK (publication_year IS NULL OR publication_year BETWEEN 0 AND 2100),
    fetched_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);
```

Sample output (live API run on 11 Dec 2026, results change as the catalogue changes):

```text
INFO Fetched 15 books (2568 reported by API)
INFO Upserted 15 rows into books.db
+----+-------------------------------------------+----------------------------------+------+
| #  | Title                                     | Author                           | Year |
+====+===========================================+==================================+======+
| 1  | Learning Python                           | Mark Lutz, David Ascher          | 1999 |
| 2  | Python programming                        | John M. Zelle                    | 2003 |
| 3  | Core Python programming                   | Wesley Chun                      | 2006 |
| 4  | Python programming in context             | Bradley N. Miller                | 2009 |
| 5  | Black Hat Python                          | Justin Seitz, Tim Arnold         | 2014 |
| 6  | Core Python Programming                   | R. Nageswara Rao                 | 2016 |
| 7  | Murach's Python Programming (2nd Edition) | Joel Murach, Michael Urban       | 2016 |
| 8  | Python Programming                        | Adam Stewart                     | 2016 |
| 9  | Python                                    | Joshua Welsh                     | 2017 |
| 10 | Python Programming                        | Naveen ,Kumar and Taneja Sheetal | 2017 |
| 11 | Fundamentals of Python Programming        | Richard L. Halterman             | 2018 |
| 12 | Introduction to Python Programming        | Gowrishankar S, Veena A          | 2018 |
| 13 | Python Programming                        | Reema Thareja                    | 2019 |
| 14 | Python Programming                        | Sarah Stewart                    | 2019 |
| 15 | Python Programming Crash Course           | Alex Jaxson                      | 2022 |
+----+-------------------------------------------+----------------------------------+------+
15 books stored in books.db
```

## 1.2 Student scores: API to pandas to bar chart

There is no standard public "student test scores" API, so this repo ships a tiny standard-library REST API, [`mock_scores_api.py`](mock_scores_api.py), that serves [`data/student_scores.json`](data/student_scores.json). The data is **synthetic** (10 made-up students x 4 subjects, generated with `random.seed(42)`). By default the script starts that server on a free local port and fetches from it over real HTTP. To use another endpoint with the same JSON shape, pass `--url`.

```bash
python scores_api_chart.py                       # per-student chart -> output/scores_chart.png
python scores_api_chart.py --by subject --out output/scores_by_subject.png
# or run the API yourself:
python mock_scores_api.py --port 8765 &
python scores_api_chart.py --url http://127.0.0.1:8765/api/scores
```

The script validates the records (required fields, numeric scores from 0 to 100), computes the overall average, and computes the mean, max and min for each student and each subject with pandas `groupby().agg()`. It then draws a matplotlib bar chart with a dashed overall-average line. Bars above the average are green and bars below it are red.

![Average score by student](output/scores_chart.png)

```text
INFO Started bundled mock API at http://127.0.0.1:<free port>/api/scores
Fetched 40 scores for 10 students across 4 subjects
Overall average score: 64.55

        average  highest  lowest  tests
name                                   
Sneha     78.25       89      70      4
Meera     77.75       84      73      4
Isha      74.00       77      71      4
Diya      66.75       77      57      4
Arjun     66.00       73      63      4
Vihaan    59.00       65      45      4
Rohan     57.25       63      47      4
Ananya    57.00       64      51      4
Aarav     56.50       70      47      4
Kabir     53.00       63      45      4

Average by subject:
subject
Physics        66.0
Mathematics    64.4
English        64.2
Chemistry      63.6

Chart saved to output/scores_chart.png
```

![Average score by subject](output/scores_by_subject.png)

## 1.3 CSV to SQLite

```bash
python csv_to_sqlite.py data/users.csv --db users.db
```

* Requires the `name` and `email` columns (case-insensitive headers, BOM-safe); `city` is optional.
* Trims whitespace, lower-cases emails, and validates them with a pragmatic regex (no spaces, no `..`, a dotted domain with a TLD).
* Skips duplicates within the file and against rows already in the database, so re-running the import is safe.
* Inserts all valid rows in one transaction with `executemany` and reports the inserted, skipped and invalid counts with line numbers.

```text
  - line 5: invalid email 'ananya.rao@example'
  - line 8: invalid email ''
  - line 9: invalid email 'isha nair@example.com'
  - line 12: duplicate email diya.patel@example.com
  - line 13: missing name
  - line 15: invalid email 'priya..das@example.com'
rows read: 14 | inserted: 8 | skipped (duplicates): 1 | invalid: 5
users table now holds 8 rows (users.db)
```

## Project layout

```
books_api_sqlite.py     1.1  Open Library -> SQLite -> table
scores_api_chart.py     1.2  scores API -> pandas -> matplotlib PNG
mock_scores_api.py      1.2  local mock REST API (stdlib http.server)
csv_to_sqlite.py        1.3  CSV -> validated, de-duplicated SQLite import
http_utils.py           shared Session with timeouts + retries
data/                   users.csv, student_scores.json (synthetic)
output/                 generated charts, captured terminal output (txt + png)
tests/                  pytest suite (offline)
tools/render_terminal.py  renders captured output as PNG screenshots
```

## License

MIT, © 2026 Payaswini N
