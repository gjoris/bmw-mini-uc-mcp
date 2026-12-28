"""HTTP access to the BMW "stock locator" data service behind bmw.be.

- One request at a time, at least MIN_INTERVAL_S apart (default 1.1 s).
- Responses are cached in memory (search pages 15 min, dealers/config 12 h).
- The API key is read from the vehicle-finder page config and refreshed
  automatically when the service rejects it.

Everything downloaded here is untrusted data. It is only parsed as JSON or
scanned with regular expressions, never executed.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any

import httpx

from . import parse

PAGE_URL = os.environ.get("BMWUC_PAGE_URL", "https://www.bmw.be/nl-be/sl/vehiclefinder_uc")
MINI_PAGE_URL = "https://www.mini.be/nl-be/sl/vehicle_finder"
# The MINI finder has its own instance with extra cars, e.g. young used MINI Next cars
# sold by BMW Belgium Luxembourg (issue #3).
MINI_INSTANCE = "vehicle_finder"
# Last key seen in the page config (2026-12-28). Only used when the page
# cannot be read; a fresh key is always tried first.
FALLBACK_CONFIG = {
    "baseUrl": "https://stolo-data-service.prod.stolo.eu-central-1.aws.bmw.cloud",
    "apiKey": os.environ.get("BMWUC_API_KEY", "7f665f5b3cb8fe8e83293052367c575f666078b87570d5557f02f248ec98"),
    "locale": "nl-be",
    "instanceName": "vehiclefinder_uc",
}
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
# The bmw.be CDN resets connections from clients that do not look like a browser.
PAGE_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "nl-BE,nl;q=0.9,en;q=0.8",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Site": "none",
    "Upgrade-Insecure-Requests": "1",
}
MIN_INTERVAL_S = float(os.environ.get("BMWUC_MIN_INTERVAL_S", "1.1"))
SEARCH_TTL_S = float(os.environ.get("BMWUC_CACHE_TTL_S", "900"))
LONG_TTL_S = 12 * 3600
MAX_BYTES = 20 * 1024 * 1024
PAGE_SIZE = 12  # the service rejects maxResults > 12


class ApiError(RuntimeError):
    pass


class Client:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._http: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._cache: dict[str, tuple[float, Any]] = {}
        self._config: dict[str, str] | None = None
        self._config_at = 0.0
        self.config_source = "none"

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(
                timeout=httpx.Timeout(45.0, connect=15.0), follow_redirects=True, transport=self._transport
            )
        return self._http

    async def _request(self, method: str, url: str, **kw: Any) -> httpx.Response:
        async with self._lock:
            wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                return await self._client().request(method, url, **kw)
            finally:
                self._last = time.monotonic()

    def _cached(self, key: str, ttl: float) -> Any | None:
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
        return None

    async def _page_config(self, url: str) -> dict[str, str] | None:
        try:
            resp = await self._request("GET", url, headers=PAGE_HEADERS)
        except httpx.HTTPError:
            return None
        if resp.status_code != 200 or len(resp.content) > MAX_BYTES:
            return None
        return parse.extract_data_service_config(resp.text)

    async def config(self, force: bool = False) -> dict[str, str]:
        if self._config and not force and time.monotonic() - self._config_at < LONG_TTL_S:
            return self._config
        cfg = await self._page_config(PAGE_URL)
        source = "page"
        if not cfg:
            # The MINI vehicle finder embeds the same key; keep our own instance.
            mini = await self._page_config(MINI_PAGE_URL)
            if mini:
                cfg = {**FALLBACK_CONFIG, "baseUrl": mini["baseUrl"], "apiKey": mini["apiKey"]}
                source = "mini page"
        if not cfg:
            if self._config and not force:
                return self._config
            cfg, source = dict(FALLBACK_CONFIG), "fallback"
        self._config, self.config_source = cfg, source
        self._config_at = time.monotonic()
        return cfg

    async def _send(self, method: str, path: str, body: Any, force_config: bool) -> httpx.Response:
        cfg = await self.config(force=force_config)
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Content-Type": "application/json",
            "X-Api-Key": cfg["apiKey"],
            "Origin": "https://www.bmw.be",
            "Referer": "https://www.bmw.be/",
        }
        url = cfg["baseUrl"].rstrip("/") + path.format(locale=cfg["locale"], instance=cfg["instanceName"])
        try:
            return await self._request(method, url, headers=headers, json=body)
        except httpx.HTTPError as e:
            raise ApiError(f"network error for {url}: {e}") from None

    async def _call(self, method: str, path: str, body: Any = None, ttl: float = SEARCH_TTL_S) -> Any:
        key = f"{method} {path} {json.dumps(body, sort_keys=True) if body is not None else ''}"
        hit = self._cached(key, ttl)
        if hit is not None:
            return hit
        resp = await self._send(method, path, body, force_config=False)
        if resp.status_code in (401, 403):
            # key rotated: re-read the page config and retry once
            resp = await self._send(method, path, body, force_config=True)
            if resp.status_code in (401, 403):
                raise ApiError("data service rejected the API key, also after refreshing it")
        if resp.status_code not in (200, 201):
            raise ApiError(f"HTTP {resp.status_code} from data service: {resp.text[:200]}")
        if len(resp.content) > MAX_BYTES:
            raise ApiError("data-service response too large")
        data = resp.json()
        self._cache[key] = (time.monotonic(), data)
        return data

    async def search_page(self, context: dict[str, Any], start: int, mini: bool = False) -> dict[str, Any]:
        """One page of 12 cars from the BMW used-car finder, or from the MINI finder when mini=True."""
        instance = f"{MINI_INSTANCE}" if mini else "{instance}"
        path = f"/vehiclesearch/search/{{locale}}/{instance}?maxResults={PAGE_SIZE}&startIndex={int(start)}"
        if mini:
            path += "&brand=MINI"
        return await self._call("POST", path, {"searchContext": [context]})

    async def dealers(self, category: str) -> list[dict[str, Any]]:
        path = f"/dealer/showAll?country=BE&category={category}&clientid=66_STOCK_DLO&language=nl"
        data = await self._call("GET", path, ttl=LONG_TTL_S)
        return data.get("includedDealers", []) if isinstance(data, dict) else []
