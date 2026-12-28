import httpx
import pytest

from bmw_mini_uc_mcp import client as client_mod
from bmw_mini_uc_mcp.client import ApiError, Client

from .fake_service import VALID_KEY, FakeService


@pytest.fixture(autouse=True)
def no_throttle(monkeypatch):
    monkeypatch.setattr(client_mod, "MIN_INTERVAL_S", 0.0)


def make(svc=None):
    svc = svc or FakeService()
    return svc, Client(transport=svc.transport())


async def test_reads_key_from_page():
    svc, c = make()
    cfg = await c.config()
    assert cfg["apiKey"] == VALID_KEY
    assert c.config_source == "page"
    # browser-like headers, otherwise the bmw.be CDN resets the connection
    assert svc.requests[0].headers["sec-fetch-mode"] == "navigate"
    await c.config()
    assert len(svc.requests) == 1  # cached


async def test_mini_page_when_bmw_page_fails():
    svc, c = make()
    svc.page_status = 503
    svc.key = "minikey0123456789abcdef"
    svc.mini_page_html = svc.mini_page_html.replace(VALID_KEY, svc.key)
    cfg = await c.config()
    assert c.config_source == "mini page"
    assert cfg["apiKey"] == svc.key
    assert cfg["instanceName"] == "vehiclefinder_uc"  # the MINI page's own instance is not used


async def test_fallback_when_both_pages_fail():
    svc, c = make()
    svc.page_status = 503
    svc.mini_page_status = 503
    cfg = await c.config()
    assert c.config_source == "fallback"
    assert cfg["apiKey"] == client_mod.FALLBACK_CONFIG["apiKey"]


async def test_fallback_on_network_error_and_missing_config():
    svc, c = make()
    svc.page_error = httpx.ConnectError("reset")
    svc.mini_page_status = 500
    await c.config()
    assert c.config_source == "fallback"
    svc.page_error = None
    svc.page_html = svc.mini_page_html = "<html>no config</html>"
    await c.config(force=True)
    assert c.config_source == "fallback"


async def test_keeps_previous_config_when_refresh_fails(monkeypatch):
    svc, c = make()
    await c.config()
    monkeypatch.setattr(client_mod, "LONG_TTL_S", -1)  # expire
    svc.page_status = svc.mini_page_status = 500
    cfg = await c.config()
    assert c.config_source == "page" and cfg["apiKey"] == VALID_KEY


async def test_page_too_large(monkeypatch):
    svc, c = make()
    monkeypatch.setattr(client_mod, "MAX_BYTES", 10)
    await c.config()
    assert c.config_source == "fallback"


async def test_search_page_and_cache():
    svc, c = make()
    data = await c.search_page({"brands": {"value": ["MINI"]}}, 0)
    assert data["metadata"]["totalCount"] == 1
    again = await c.search_page({"brands": {"value": ["MINI"]}}, 0)
    assert again == data
    posts = [r for r in svc.requests if r.method == "POST"]
    assert len(posts) == 1
    assert "maxResults=12&startIndex=0" in str(posts[0].url)


async def test_refreshes_rotated_key():
    svc, c = make()
    await c.config()
    svc.key = "rotatedkey0123456789abcdef"
    svc.page_html = svc.page_html.replace(VALID_KEY, svc.key)
    data = await c.search_page({"brands": {"value": ["BMW"]}}, 0)
    assert data["metadata"]["totalCount"] == 1
    assert c._config["apiKey"] == svc.key


async def test_rejected_key_after_refresh():
    svc, c = make()
    svc.key = "nobody-has-this-key-000"
    with pytest.raises(ApiError, match="rejected the API key"):
        await c.search_page({}, 0)


async def test_http_error_and_network_error():
    svc, c = make()
    svc.search_status = 500
    with pytest.raises(ApiError, match="HTTP 500"):
        await c.search_page({}, 0)
    svc.search_status = None
    svc.search_error = httpx.ReadTimeout("slow")
    with pytest.raises(ApiError, match="network error"):
        await c.search_page({}, 12)


async def test_response_too_large(monkeypatch):
    svc, c = make()
    await c.config()
    monkeypatch.setattr(client_mod, "MAX_BYTES", 100)
    with pytest.raises(ApiError, match="too large"):
        await c.search_page({"brands": {"value": ["MINI"]}}, 0)


async def test_dealers():
    svc, c = make()
    mini = await c.dealers("MI")
    assert {d["postalCode"] for d in mini} == {"3191", "2590", "8500"}
    svc.dealers["XX"] = []  # not a dict
    assert await c.dealers("XX") == []


async def test_throttle_waits(monkeypatch):
    svc, c = make()
    monkeypatch.setattr(client_mod, "MIN_INTERVAL_S", 0.05)
    slept = []
    real_sleep = client_mod.asyncio.sleep

    async def fake_sleep(s):
        slept.append(s)
        await real_sleep(0)

    monkeypatch.setattr(client_mod.asyncio, "sleep", fake_sleep)
    await c.config()
    await c.dealers("MI")
    assert slept and 0 < slept[0] <= 0.05


async def test_default_http_client_is_created():
    c = Client()
    http = c._client()
    assert isinstance(http, httpx.AsyncClient) and c._client() is http
    await http.aclose()
