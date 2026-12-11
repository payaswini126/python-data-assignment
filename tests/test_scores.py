"""Tests for scores_api_chart: unit tests mock HTTP; one test uses the in-repo mock server on localhost."""
from unittest.mock import MagicMock

import pytest

import scores_api_chart as scores
from http_utils import ApiError
from mock_scores_api import start_background

RECORDS = {"records": [
    {"name": "A", "subject": "Math", "score": 80},
    {"name": "A", "subject": "English", "score": 60},
    {"name": "B", "subject": "Math", "score": 90},
    {"name": "B", "subject": "English", "score": "bad"},
    {"name": "C", "subject": "Math", "score": 140},
]}


def session_returning(payload):
    s = MagicMock()
    s.get.return_value.json.return_value = payload
    s.get.return_value.raise_for_status.return_value = None
    return s


def test_fetch_scores_drops_invalid_rows():
    df = scores.fetch_scores("http://x/api/scores", session=session_returning(RECORDS))
    assert len(df) == 3 and df["score"].between(0, 100).all()


def test_fetch_scores_requires_fields():
    with pytest.raises(ApiError):
        scores.fetch_scores("http://x", session=session_returning({"records": [{"name": "A"}]}))
    with pytest.raises(ApiError):
        scores.fetch_scores("http://x", session=session_returning({"records": []}))


def test_summarise_average_and_groups():
    df = scores.fetch_scores("http://x", session=session_returning(RECORDS))
    overall, stats = scores.summarise(df, "name")
    assert overall == pytest.approx((80 + 60 + 90) / 3, abs=0.01)
    assert list(stats.index) == ["B", "A"]
    assert stats.loc["A", "average"] == 70


def test_plot_writes_png(tmp_path):
    df = scores.fetch_scores("http://x", session=session_returning(RECORDS))
    overall, stats = scores.summarise(df, "subject")
    out = scores.plot(stats, overall, "subject", tmp_path / "c.png")
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_against_bundled_mock_server(tmp_path):
    server, base = start_background()
    try:
        df = scores.fetch_scores(f"{base}/api/scores")
    finally:
        server.shutdown()
    assert len(df) == 40 and df["name"].nunique() == 10


def test_main_runs_with_bundled_mock(tmp_path, capsys):
    out = tmp_path / "chart.png"
    assert scores.main(["--out", str(out)]) == 0
    assert out.exists() and "Overall average score" in capsys.readouterr().out
