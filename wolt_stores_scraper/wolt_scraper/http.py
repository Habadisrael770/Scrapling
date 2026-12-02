"""Polite HTTP client for the public Wolt consumer endpoints.

Rules enforced here (mandatory, per the project brief):
  * single client / single IP, no proxy rotation, no cookies games;
  * an honest, identifying User-Agent;
  * randomized 2-5 s delay before every request;
  * exponential backoff on 5xx and transport errors;
  * STOP the run on 429 / 403 (honouring a short Retry-After once).

Nothing here evades bot protection or fakes a browser fingerprint.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass

import httpx

from . import __version__

log = logging.getLogger("wolt_scraper.http")

DEFAULT_USER_AGENT = (
    f"wolt-stores-scraper/{__version__} "
    "(+https://github.com/Habadisrael770/Scrapling; B2B research; polite, low-rate)"
)


class StopScraping(Exception):
    """Raised when the server asks us to back off (429/403). The run stops."""


@dataclass
class HttpConfig:
    user_agent: str = DEFAULT_USER_AGENT
    min_delay: float = 2.0
    max_delay: float = 5.0
    max_retries: int = 4
    backoff_base: float = 2.0
    timeout: float = 30.0
    # Honour a Retry-After this many seconds at most; longer => stop.
    max_retry_after: float = 120.0


class PoliteClient:
    """A thin wrapper over httpx.Client that paces and retries requests.

    Use as a context manager so the underlying connection pool is closed::

        with PoliteClient() as client:
            data = client.get_json(url)
    """

    def __init__(self, config: HttpConfig | None = None, *, sleep=time.sleep):
        self.config = config or HttpConfig()
        self._sleep = sleep
        self._client = httpx.Client(
            headers={
                "User-Agent": self.config.user_agent,
                "Accept": "application/json",
                "Accept-Language": "he,en;q=0.8",
            },
            timeout=self.config.timeout,
            follow_redirects=True,
        )
        self._first_request = True

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _pace(self) -> None:
        # Delay before every request except the very first one.
        if self._first_request:
            self._first_request = False
            return
        delay = random.uniform(self.config.min_delay, self.config.max_delay)
        log.debug("sleeping %.1fs before next request", delay)
        self._sleep(delay)

    def get_json(self, url: str, *, params: dict | None = None) -> dict:
        """GET a URL and return parsed JSON, pacing and retrying politely.

        Raises StopScraping on 429/403, or httpx/ValueError after retries
        are exhausted.
        """
        self._pace()
        attempt = 0
        throttle_waited = False
        while True:
            attempt += 1
            try:
                resp = self._client.get(url, params=params)
            except httpx.TransportError as exc:
                if attempt > self.config.max_retries:
                    raise
                wait = self.config.backoff_base ** attempt
                log.warning("transport error %s; retry %d in %.0fs", exc, attempt, wait)
                self._sleep(wait)
                continue

            status = resp.status_code
            if status in (429, 403):
                # Honour a short Retry-After at most once per request; a
                # second throttle (or a long/absent Retry-After) stops the run.
                self._handle_throttle(resp, already_waited=throttle_waited)
                throttle_waited = True
                continue
            if status >= 500:
                if attempt > self.config.max_retries:
                    resp.raise_for_status()
                wait = self.config.backoff_base ** attempt
                log.warning("server %d on %s; retry %d in %.0fs", status, url, attempt, wait)
                self._sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json()

    def _handle_throttle(self, resp: httpx.Response, *, already_waited: bool) -> None:
        """React to a 429/403. Wait a short Retry-After once, else stop."""
        retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
        if (
            not already_waited
            and retry_after is not None
            and retry_after <= self.config.max_retry_after
        ):
            log.warning(
                "HTTP %d with Retry-After=%.0fs; waiting once before resuming",
                resp.status_code,
                retry_after,
            )
            self._sleep(retry_after)
            return
        raise StopScraping(
            f"Wolt returned HTTP {resp.status_code} for {resp.request.url}. "
            "Stopping the run to stay polite (no retry storms, no evasion)."
        )


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None
