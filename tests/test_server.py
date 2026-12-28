import httpx
import pytest

from bmw_mini_uc_mcp import client as client_mod
from bmw_mini_uc_mcp import server
from bmw_mini_uc_mcp.client import ApiError, Client

from .fake_service import FakeService, load, make_vehicle

ACEMAN = "01913275-9961-79f6-b237-94b2f1296dab"


@pytest.fixture
def svc(monkeypatch):
    monkeypatch.setattr(client_mod, "MIN_INTERVAL_S", 0.0)
    s = FakeService()
    monkeypatch.setattr(server, "client", Client(transport=s.transport()))
    monkeypatch.setattr(server, "_vehicles", {})
    return s


def minis(n, **kw):
    return [make_vehicle("mini_aceman_e.json", f"00000000-0000-0000-0000-{i:012d}", **kw) for i in range(n)]


async def test_search_near_postcode(svc):
    res = await server.search_cars(fuel="elektrisch", postcode="2590", radius_km=50)
    assert res["count"] == 1
    car = res["cars"][0]
    assert car["model"] == "MINI Aceman E" and car["distance_basis"] == "dealer"
    assert 10 < car["distance_km"] < 25
    assert res["origin"]["place"] == "Berlaar"
    ctx = svc.bodies[0]["searchContext"][0]
    assert ctx["brands"] == {"value": ["BMW", "MINI"]}
    assert ctx["degreeOfElectrificationBasedFuelType"] == {"value": ["ELECTRIC"]}
    # Measured 2026-12-28 (issue #7): the service filters on the car's physical location and matched a
    # full scan exactly, so only a small margin for coordinate differences is needed.
    assert ctx["dealerDistance"]["maxDistance"]["distance"] == 52


async def test_radius_excludes_far_cars(svc):
    res = await server.search_cars(postcode="2590", radius_km=5)
    assert res["count"] == 0


async def test_distance_from_postcode_centroid_and_unknown(svc):
    svc.vehicles = [
        make_vehicle("mini_aceman_e.json", "a-1", postcode="2800", street="Elders 1"),
        make_vehicle("mini_aceman_e.json", "a-2", postcode="0000"),
    ]
    res = await server.search_cars(brand="mini", postcode="2590")
    by = {c["id"]: c for c in res["cars"]}
    assert by["a-1"]["distance_basis"] == "postcode centroid"
    assert by["a-2"]["distance_km"] is None
    assert res["cars"][-1]["id"] == "a-2"  # unknown distance sorts last


async def test_filters(svc):
    svc.ignore_range_filters = True  # the local checks must still hold
    svc.vehicles = (
        [make_vehicle("mini_aceman_e.json", "cheap", price=20000, km=5000, reg="2024-01-01")]
        + [make_vehicle("mini_aceman_e.json", "dear", price=40000, km=80000, reg="2021-01-01", model="MINI Countryman E")]
        + [load("bmw_x1_used.json")]
    )
    r = await server.search_cars(brand="MINI", price_min=30000)
    assert [c["id"] for c in r["cars"]] == ["dear"]
    r = await server.search_cars(brand="MINI", price_max=30000)
    assert [c["id"] for c in r["cars"]] == ["cheap"]
    r = await server.search_cars(brand="MINI", year_min=2023)
    assert [c["id"] for c in r["cars"]] == ["cheap"]
    r = await server.search_cars(brand="MINI", km_max=10000)
    assert [c["id"] for c in r["cars"]] == ["cheap"]
    r = await server.search_cars(model="countryman")
    assert [c["id"] for c in r["cars"]] == ["dear"]
    r = await server.search_cars(fuel="benzine")
    assert [c["brand"] for c in r["cars"]] == ["BMW"]
    r = await server.search_cars()
    assert [c["price_eur"] for c in r["cars"]] == sorted(c["price_eur"] for c in r["cars"])
    assert "origin" not in r


async def test_missing_values_fail_filters(svc):
    v = make_vehicle("mini_aceman_e.json", "bare")
    v["offering"]["offerPrices"] = {}
    v["vehicleLifeCycle"]["mileage"] = {}
    v["ordering"]["retailData"]["initialRegistrationDate"] = None
    svc.vehicles = [v, make_vehicle("mini_aceman_e.json", "full", price=1)]
    svc.ignore_range_filters = True
    for kw in ({"price_min": 1}, {"price_max": 10**6}, {"year_min": 2000}, {"km_max": 10**6}):
        r = await server.search_cars(brand="MINI", **kw)
        assert "bare" not in [c["id"] for c in r["cars"]], kw
    r = await server.search_cars(brand="MINI")
    assert r["cars"][-1]["id"] == "bare"  # unknown price sorts last


async def test_paging_and_truncation(svc, monkeypatch):
    svc.vehicles = minis(30)
    r = await server.search_cars(brand="MINI", limit=5)
    assert r["count"] == 30 and r["returned"] == 5 and len(r["cars"]) == 5
    assert "warning" not in r
    monkeypatch.setattr(server, "MAX_PAGES", 2)
    r = await server.search_cars(brand="MINI", fuel="ev", limit=1000)
    assert r["fetched_from_service"] == 24 and "warning" in r


async def test_paging_stops_on_empty_page(svc, monkeypatch):
    svc.vehicles = minis(3)
    real = svc.search

    def lying(request, stock=None):
        resp = real(request, stock)
        data = resp.json()
        data["metadata"]["totalCount"] = 50
        if "startIndex=0" not in str(request.url):
            data["hits"] = []
        return httpx.Response(201, json=data)

    monkeypatch.setattr(svc, "search", lying)
    r = await server.search_cars(brand="MINI")
    assert r["fetched_from_service"] == 3
    posts = [q for q in svc.requests if q.method == "POST" and "vehiclefinder_uc" in str(q.url)]
    assert len(posts) == 2  # first page + one empty page, then it stops


async def test_dealer_errors_are_ignored(svc, monkeypatch):
    async def broken(cat):
        raise ApiError("down")

    monkeypatch.setattr(server.client, "dealers", broken)
    r = await server.search_cars(postcode="2590")
    assert r["cars"][0]["distance_basis"] == "postcode centroid"


@pytest.mark.parametrize(
    "kw,msg",
    [
        ({"brand": "Audi"}, "brand must be"),
        ({"fuel": "steam"}, "unknown fuel"),
        ({"radius_km": 10}, "requires postcode"),
        ({"postcode": "99999"}, "unknown Belgian postcode"),
    ],
)
async def test_search_validation(svc, kw, msg):
    with pytest.raises(ValueError, match=msg):
        await server.search_cars(**kw)


async def test_get_car_from_search_cache(svc):
    await server.search_cars(brand="MINI")
    n = len(svc.requests)
    d = await server.get_car(f"https://www.mini.be/nl-be/sl/vehicle_finder#/details/{ACEMAN}/05662")
    assert d["model"] == "MINI Aceman E" and len(svc.requests) == n


async def test_get_car_lookup_tries_brands(svc):
    d = await server.get_car(ACEMAN.upper())
    assert d["flags"]["camera_360"]["value"] == "yes"
    brands = [b["searchContext"][0]["brands"]["value"] for b in svc.bodies]
    assert brands == [["BMW"], ["MINI"]]


async def test_get_car_by_document_id(svc):
    d = await server.get_car("5751097-43419550", brand="BMW")
    assert d["brand"] == "BMW"


@pytest.mark.parametrize("car,msg", [("nonsense", "must be an id"), ("12345-67890", "not found")])
async def test_get_car_errors(svc, car, msg):
    with pytest.raises(ValueError, match=msg):
        await server.get_car(car)


def test_main_runs_stdio(monkeypatch):
    called = []
    monkeypatch.setattr(server.server, "run", lambda: called.append(True))
    server.main()
    assert called == [True]


async def test_price_km_year_are_filtered_by_the_service(svc):
    await server.search_cars(brand="MINI", price_min=10000, price_max=30000, km_max=20000, year_min=2024)
    ctx = svc.bodies[0]["searchContext"][0]
    assert ctx["price"] == [{"minValue": {"amount": 10000, "currency": "EUR"}, "maxValue": {"amount": 30000, "currency": "EUR"}}]
    assert ctx["usedCarData"] == {"mileageRanges": [{"maxValue": 20000}]}
    assert ctx["initialRegistrationDateRanges"] == [{"minValue": "2024-01-01"}]


async def test_single_sided_price_filter(svc):
    await server.search_cars(brand="MINI", price_max=30000)
    assert svc.bodies[0]["searchContext"][0]["price"] == [{"maxValue": {"amount": 30000, "currency": "EUR"}}]
    await server.search_cars(brand="MINI", price_min=5)
    assert svc.bodies[1]["searchContext"][0]["price"] == [{"minValue": {"amount": 5, "currency": "EUR"}}]


def mini_instance_stock():
    shared = load("mini_aceman_e.json")  # in both finders
    young = make_vehicle("mini_aceman_e.json", "bornem-1", name="BMW Belgium Luxembourg NV/SA",
                         postcode="2880", town="Bornem", street="Lodderstraat 16", reg="2026-06-29")
    unregistered = make_vehicle("mini_aceman_e.json", "new-1")
    unregistered["ordering"]["retailData"]["initialRegistrationDate"] = None
    return [shared, young, unregistered]


async def test_mini_cars_also_come_from_the_mini_finder(svc):
    svc.mini_vehicles = mini_instance_stock()
    r = await server.search_cars(brand="MINI", fuel="elektrisch", postcode="2590", radius_km=50)
    ids = [c["id"] for c in r["cars"]]
    assert sorted(ids) == sorted([ACEMAN, "bornem-1"])  # merged, no duplicate, no unregistered new car
    by = {c["id"]: c for c in r["cars"]}
    assert by[ACEMAN]["source"] == "bmw.be" and by["bornem-1"]["source"] == "mini.be"
    assert by["bornem-1"]["url"].startswith("https://www.mini.be/")
    ctx = svc.mini_bodies[0]["searchContext"][0]
    assert ctx["initialRegistrationDateRanges"] == [{"minValue": "2000-01-01"}]
    assert ctx["brands"] == {"value": ["MINI"]}
    assert r["service_total"] == 1 + 2


async def test_bmw_search_skips_the_mini_finder(svc):
    svc.mini_vehicles = mini_instance_stock()
    await server.search_cars(brand="BMW")
    assert not [q for q in svc.requests if "vehicle_finder?" in str(q.url)]


async def test_year_filter_replaces_the_registration_guard(svc):
    svc.mini_vehicles = mini_instance_stock()
    await server.search_cars(brand="MINI", year_min=2026)
    assert svc.mini_bodies[0]["searchContext"][0]["initialRegistrationDateRanges"] == [{"minValue": "2026-01-01"}]


async def test_mini_finder_truncation_is_reported(svc, monkeypatch):
    svc.vehicles = []
    svc.mini_vehicles = minis(30, reg="2025-01-01")
    monkeypatch.setattr(server, "MAX_PAGES", 1)
    r = await server.search_cars(brand="MINI")
    assert r["fetched_from_service"] == 12 and "warning" in r


async def test_get_car_falls_back_to_the_mini_finder(svc):
    v = make_vehicle("mini_aceman_e.json", "00000000-0000-0000-0000-00000000b0b0", reg="2026-01-01")
    svc.mini_vehicles = [v]
    d = await server.get_car("00000000-0000-0000-0000-00000000b0b0")
    assert d["source"] == "mini.be"
