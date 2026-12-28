"""In-memory stand-in for bmw.be and the stock-locator data service (httpx.MockTransport)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx

FX = Path(__file__).parent / "fixtures"
VALID_KEY = "7f665f5b3cb8fe8e83293052367c575f666078b87570d5557f02f248ec98"
SEARCH_PATH = "/vehiclesearch/search/nl-be/vehiclefinder_uc"
MINI_SEARCH_PATH = "/vehiclesearch/search/nl-be/vehicle_finder"


def load(name: str) -> Any:
    return json.loads((FX / name).read_text("utf-8"))


def make_vehicle(
    base: str,
    vss: str,
    *,
    price: int | None = None,
    km: int | None = None,
    reg: str | None = None,
    postcode: str | None = None,
    town: str | None = None,
    street: str | None = None,
    name: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    v = copy.deepcopy(load(base))
    v["vssId"] = vss
    v["documentId"] = "D-" + vss
    r = v["ordering"]["retailData"]
    if price is not None:
        v["offering"]["offerPrices"] = {r["buNo"]: {"offerGrossPrice": price}}
    if km is not None:
        v["vehicleLifeCycle"]["mileage"]["km"] = km
    if reg is not None:
        r["initialRegistrationDate"] = reg
    a = r["locationOutletAddress"]
    if postcode is not None:
        a["postalCode"] = postcode
    if town is not None:
        a["town"] = town
    if street is not None:
        a["street"] = street
    if name is not None:
        r["locationOutletName"] = name
    if model is not None:
        v["vehicleSpecification"]["modelAndOption"]["model"]["modelName"] = model
    return v


def _price(v: dict[str, Any]) -> int | None:
    from bmw_mini_uc_mcp.parse import offer_price

    return offer_price(v)


class FakeService:
    def __init__(self, vehicles: list[dict[str, Any]] | None = None) -> None:
        self.vehicles = vehicles if vehicles is not None else [load("mini_aceman_e.json"), load("bmw_x1_used.json")]
        self.key = VALID_KEY
        self.page_status = 200
        self.page_html = (FX / "page_config_excerpt.html").read_text("utf-8")
        self.page_error: Exception | None = None
        self.mini_page_status = 200
        self.mini_page_html = self.page_html.replace("vehiclefinder_uc", "vehicle_finder")
        self.search_error: Exception | None = None
        self.search_status: int | None = None
        self.dealers = {"MI": load("dealers_mini.json"), "BM": {"includedDealers": []}}
        self.mini_vehicles: list[dict[str, Any]] = []  # stock of the MINI vehicle finder (mini.be)
        self.ignore_range_filters = False  # simulate a service that silently drops filters
        self.requests: list[httpx.Request] = []
        self.bodies: list[dict[str, Any]] = []
        self.mini_bodies: list[dict[str, Any]] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = request.url
        if url.host == "www.mini.be":
            return httpx.Response(self.mini_page_status, text=self.mini_page_html)
        if url.host == "www.bmw.be":
            if self.page_error:
                raise self.page_error
            return httpx.Response(self.page_status, text=self.page_html)
        if request.headers.get("x-api-key") != self.key:
            return httpx.Response(401, json={"message": "Unauthorized"})
        if url.path == "/dealer/showAll":
            cat = parse_qs(url.query.decode())["category"][0]
            return httpx.Response(200, json=self.dealers.get(cat, {}))
        if url.path == MINI_SEARCH_PATH:
            if parse_qs(url.query.decode()).get("brand") != ["MINI"]:
                return httpx.Response(404, json={"message": "unknown instance"})
            self.mini_bodies.append(json.loads(request.content))
            return self.search(request, self.mini_vehicles)
        if url.path == SEARCH_PATH:
            if self.search_error:
                raise self.search_error
            if self.search_status:
                return httpx.Response(self.search_status, text="boom")
            self.bodies.append(json.loads(request.content))
            return self.search(request)
        return httpx.Response(404, text="not found")

    def search(self, request: httpx.Request, stock: list[dict[str, Any]] | None = None) -> httpx.Response:
        q = parse_qs(request.url.query.decode())
        n, start = int(q["maxResults"][0]), int(q["startIndex"][0])
        if not 1 <= n <= 12:
            return httpx.Response(400, json={"message": "maxResults must be above or equal to 1 and below or equal to 12"})
        body = json.loads(request.content)
        ctx = body["searchContext"][0]
        brands = ctx.get("brands", {}).get("value", ["BMW"])
        stock = self.vehicles if stock is None else stock
        hits = [v for v in stock if v["vehicleSpecification"]["modelAndOption"]["brand"] in brands]
        fuel = ctx.get("degreeOfElectrificationBasedFuelType", {}).get("value")
        if fuel:
            hits = [
                v for v in hits
                if v["vehicleSpecification"]["technicalAndEmission"]["technicalData"]["degreeOfElectrificationBasedFuelType"] in fuel
            ]
        if "vssIds" in ctx:
            hits = [v for v in hits if v["vssId"] in ctx["vssIds"]["value"]]
        if "documentIds" in ctx:
            hits = [v for v in hits if v["documentId"] in ctx["documentIds"]["value"]]
        if self.ignore_range_filters:
            ctx = {k: x for k, x in ctx.items() if k not in ("price", "usedCarData", "initialRegistrationDateRanges")}
        for rng in ctx.get("price", []):
            lo = rng.get("minValue", {}).get("amount", 0)
            hi = rng.get("maxValue", {}).get("amount", 10**9)
            hits = [v for v in hits if lo <= (_price(v) or -1) <= hi]
        for rng in ctx.get("usedCarData", {}).get("mileageRanges", []):
            hits = [v for v in hits if (v["vehicleLifeCycle"].get("mileage", {}).get("km") or 10**9) <= rng["maxValue"]]
        for rng in ctx.get("initialRegistrationDateRanges", []):
            hits = [v for v in hits if (v["ordering"]["retailData"].get("initialRegistrationDate") or "") >= rng["minValue"]]
        page = hits[start : start + n]
        return httpx.Response(201, json={"metadata": {"totalCount": len(hits)}, "hits": [{"score": 0, "vehicle": v} for v in page]})
