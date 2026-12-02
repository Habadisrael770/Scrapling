import httpx
import pytest

from wolt_scraper.http import HttpConfig, PoliteClient, StopScraping


def _client(handler, **cfg):
    sleeps = []
    client = PoliteClient(HttpConfig(**cfg), sleep=sleeps.append)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sleeps


def test_get_json_success():
    def handler(request):
        return httpx.Response(200, json={"ok": True})

    client, _ = _client(handler)
    assert client.get_json("https://x/")["ok"] is True


def test_429_raises_stop_without_retry_after():
    def handler(request):
        return httpx.Response(429)

    client, _ = _client(handler)
    with pytest.raises(StopScraping):
        client.get_json("https://x/")


def test_403_raises_stop():
    def handler(request):
        return httpx.Response(403)

    client, _ = _client(handler)
    with pytest.raises(StopScraping):
        client.get_json("https://x/")


def test_429_honours_short_retry_after_once_then_stops():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "5"})

    client, sleeps = _client(handler, max_retry_after=120)
    with pytest.raises(StopScraping):
        client.get_json("https://x/")
    # waited once (5s) then the second 429 stopped the run
    assert 5 in sleeps
    assert calls["n"] == 2


def test_long_retry_after_stops_immediately():
    def handler(request):
        return httpx.Response(429, headers={"Retry-After": "3600"})

    client, sleeps = _client(handler, max_retry_after=120)
    with pytest.raises(StopScraping):
        client.get_json("https://x/")
    assert 3600 not in sleeps


def test_5xx_backs_off_then_succeeds():
    state = {"n": 0}

    def handler(request):
        state["n"] += 1
        if state["n"] < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True})

    client, sleeps = _client(handler, max_retries=4, backoff_base=2)
    assert client.get_json("https://x/")["ok"] is True
    assert state["n"] == 3
    assert sleeps  # backed off between attempts


def test_5xx_exhausts_retries_and_raises():
    def handler(request):
        return httpx.Response(503)

    client, _ = _client(handler, max_retries=2, backoff_base=2)
    with pytest.raises(httpx.HTTPStatusError):
        client.get_json("https://x/")
