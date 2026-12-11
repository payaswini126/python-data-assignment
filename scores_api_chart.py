#!/usr/bin/env python3
"""Problem 1.2 - fetch student test scores from an API, compute averages with pandas, draw a bar chart.

By default the script starts the bundled mock API (mock_scores_api.py) on a free local port and
fetches from it over real HTTP. Point --url at any endpoint that returns the same JSON shape:
    {"records": [{"student_id": 1, "name": "Aarav", "subject": "Physics", "score": 78}, ...]}

Examples:
    python scores_api_chart.py                       # mock API, chart per student
    python scores_api_chart.py --by subject
    python scores_api_chart.py --url http://127.0.0.1:8765/api/scores
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: render straight to PNG
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from http_utils import ApiError, build_session, get_json  # noqa: E402

log = logging.getLogger("scores")
REQUIRED = {"name", "subject", "score"}


def fetch_scores(url: str, session=None) -> pd.DataFrame:
    """GET the scores endpoint and return a validated DataFrame (name, subject, score)."""
    payload = get_json(session or build_session(), url)
    records = payload.get("records") if isinstance(payload, dict) else payload
    if not isinstance(records, list) or not records:
        raise ApiError("Response has no score records")
    df = pd.DataFrame(records)
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ApiError(f"Records are missing fields: {sorted(missing)}")
    df["score"] = pd.to_numeric(df["score"], errors="coerce")
    bad = df["score"].isna() | ~df["score"].between(0, 100)
    if bad.any():
        log.warning("Dropping %d rows with missing or out-of-range scores", int(bad.sum()))
    return df.loc[~bad, ["name", "subject", "score"]].reset_index(drop=True)


def summarise(df: pd.DataFrame, by: str = "name") -> tuple[float, pd.DataFrame]:
    """Return (overall average, per-group stats sorted by mean desc)."""
    overall = round(float(df["score"].mean()), 2)
    stats = (
        df.groupby(by)["score"]
        .agg(average="mean", highest="max", lowest="min", tests="count")
        .round({"average": 2})
        .sort_values("average", ascending=False)
    )
    return overall, stats


def plot(stats: pd.DataFrame, overall: float, by: str, out: Path) -> Path:
    label = "Student" if by == "name" else "Subject"
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=150)
    colors = ["#2E7D32" if v >= overall else "#C62828" for v in stats["average"]]
    bars = ax.bar(stats.index, stats["average"], color=colors, edgecolor="#263238", linewidth=0.6)
    ax.bar_label(bars, fmt="%.2f", padding=3, fontsize=9)
    ax.axhline(overall, color="#1565C0", linestyle="--", linewidth=1.6, label=f"Overall average = {overall:.2f}")
    ax.set_title(f"Average test score by {label.lower()}", fontsize=14, weight="bold")
    ax.set_xlabel(label)
    ax.set_ylabel("Average score (out of 100)")
    ax.set_ylim(0, 110)
    ax.grid(axis="y", alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="upper right", framealpha=0.95)
    plt.xticks(rotation=20 if by == "name" else 0)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch student scores from an API, average them and chart them.")
    ap.add_argument("--url", help="scores endpoint; if omitted, the bundled mock API is started locally")
    ap.add_argument("--by", choices=["name", "subject"], default="name", help="group bars by (default: name)")
    ap.add_argument("--out", type=Path, default=Path("output/scores_chart.png"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    server = None
    url = args.url
    if not url:
        from mock_scores_api import start_background

        server, base = start_background()
        url = f"{base}/api/scores"
        log.info("Started bundled mock API at %s", url)
    try:
        df = fetch_scores(url)
    except ApiError as exc:
        log.error("%s", exc)
        return 1
    finally:
        if server:
            server.shutdown()

    overall, stats = summarise(df, args.by)
    print(f"Fetched {len(df)} scores for {df['name'].nunique()} students across {df['subject'].nunique()} subjects")
    print(f"Overall average score: {overall:.2f}\n")
    print(stats.to_string())
    if args.by == "name":
        _, by_subject = summarise(df, "subject")
        print("\nAverage by subject:\n" + by_subject["average"].to_string())
    print(f"\nChart saved to {plot(stats, overall, args.by, args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
