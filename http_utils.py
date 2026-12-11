"""Shared HTTP helpers: a requests Session with timeouts and automatic retries."""
from __future__ import annotations

import logging
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT = (5, 20)  # (connect, read) seconds
USER_AGENT = "python-data-assignment/1.0 (+https://github.com/payaswini126/python-data-assignment)"


class ApiError(RuntimeError):
    """Raised when an API call fails after all retries or returns unusable data."""


def build_session(retries: int = 3, backoff: float = 0.5) -> requests.Session:
    """Return a Session that retries idempotent GETs on connection errors, 429 and 5xx."""
    retry = Retry(
        total=retries,
        connect=retries,
        read=retries,
        status=retries,
        backoff_factor=backoff,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    return session


def get_json(
    session: requests.Session,
    url: str,
    params: dict[str, Any] | None = None,
    timeout: float | tuple[float, float] = DEFAULT_TIMEOUT,
) -> Any:
    """GET a URL and decode JSON, converting every failure into ApiError."""
    try:
        response = session.get(url, params=params, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ApiError(f"GET {url} failed: {exc}") from exc
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError(f"GET {url} did not return valid JSON") from exc
