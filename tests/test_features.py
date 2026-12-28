"""BDD scenarios (features/*.feature) run against the in-memory fake service."""

import asyncio

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from bmw_mini_uc_mcp import client as client_mod
from bmw_mini_uc_mcp import server
from bmw_mini_uc_mcp.client import Client

from .fake_service import VALID_KEY, FakeService, make_vehicle

scenarios("search.feature", "details.feature", "api_key.feature")


@pytest.fixture
def ctx(monkeypatch):
    monkeypatch.setattr(client_mod, "MIN_INTERVAL_S", 0.0)
    monkeypatch.setattr(server, "_vehicles", {})
    return {}


@given("the stock contains the MINI Aceman E at Ottevaere Hever and a petrol BMW X1 in Turnhout")
def stock(ctx, monkeypatch):
    ctx["svc"] = FakeService()
    monkeypatch.setattr(server, "client", Client(transport=ctx["svc"].transport()))


@given(parsers.parse('the stock contains a MINI with only the option "{option}"'))
def mini_with_option(ctx, monkeypatch, option):
    v = make_vehicle("mini_aceman_e.json", "00000000-0000-0000-0000-000000000099")
    v["vehicleSpecification"]["modelAndOption"]["equipments"] = {"S08SL": {"name": {"nl_BE": option}}}
    ctx["svc"] = FakeService([v])
    monkeypatch.setattr(server, "client", Client(transport=ctx["svc"].transport()))


@given("the MINI finder also lists a young used MINI at BMW Belgium Luxembourg in Bornem")
def mini_finder_young_used(ctx):
    ctx["svc"].mini_vehicles = [make_vehicle(
        "mini_aceman_e.json", "00000000-0000-0000-0000-0000000b0e00", name="BMW Belgium Luxembourg NV/SA",
        postcode="2880", town="Bornem", street="Lodderstraat 16", reg="2026-06-29")]


@given("the server has already used the old key")
def used_old_key(ctx):
    asyncio.run(server.client.config())


@given("the vehicle-finder page is down")
def page_down(ctx):
    ctx["svc"].page_status = 503


@given("the MINI vehicle-finder page is down")
def mini_page_down(ctx):
    ctx["svc"].mini_page_status = 503


@when("BMW rotates the key on the page")
def rotate(ctx):
    svc = ctx["svc"]
    svc.key = "rotatedkey0123456789abcdef"
    svc.page_html = svc.page_html.replace(VALID_KEY, svc.key)


@when(parsers.parse('I search for "{fuel}" cars within {km:d} km of postcode "{pc}"'))
def search_near(ctx, fuel, km, pc):
    ctx["res"] = asyncio.run(server.search_cars(fuel=fuel, postcode=pc, radius_km=km))


@when(parsers.parse('I search for "{fuel}" cars without a location'))
def search_any(ctx, fuel):
    ctx["res"] = asyncio.run(server.search_cars(fuel=fuel))


@when(parsers.parse('I open car "{car}"'))
def open_car(ctx, car):
    ctx["car"] = asyncio.run(server.get_car(car))


@then(parsers.re(r"I get (?P<n>\d+) cars?"))
def count(ctx, n):
    assert ctx["res"]["count"] == int(n)


@then(parsers.parse('the first car is a "{model}" at "{dealer}" about {km:d} km away'))
def first_car_at(ctx, model, dealer, km):
    c = ctx["res"]["cars"][0]
    assert c["model"] == model and c["dealer"]["name"] == dealer
    assert abs(c["distance_km"] - km) <= 1


@then(parsers.parse('the first car is a "{model}" from brand "{brand}"'))
def first_car_brand(ctx, model, brand):
    c = ctx["res"]["cars"][0]
    assert c["model"] == model and c["brand"] == brand


@then(parsers.parse('one car comes from "{source}" at "{dealer}"'))
def car_from_source(ctx, source, dealer):
    assert [c for c in ctx["res"]["cars"] if c["source"] == source and c["dealer"]["name"] == dealer]


@then(parsers.parse('its detail URL opens on "{prefix}"'))
def url_prefix(ctx, prefix):
    assert ctx["res"]["cars"][0]["url"].startswith(prefix)


@then(parsers.parse('flag "{flag}" is "{value}" because of "{evidence}"'))
def flag_with_evidence(ctx, flag, value, evidence):
    f = ctx["car"]["flags"][flag]
    assert f["value"] == value and evidence in f["evidence"]


@then(parsers.parse('flag "{flag}" is "{value}"'))
def flag_value(ctx, flag, value):
    assert ctx["car"]["flags"][flag]["value"] == value


@then(parsers.parse('the warranty is {months:d} months of "{programme}"'))
def warranty(ctx, months, programme):
    assert ctx["car"]["warranty"]["months"] == months
    assert ctx["car"]["warranty"]["programme"] == programme


@then(parsers.parse("the braked towing capacity is {kg:d} kg"))
def towing(ctx, kg):
    assert ctx["car"]["technical"]["towing_braked_kg"] == kg


@then("the server uses the new key")
def new_key(ctx):
    assert server.client._config["apiKey"] == ctx["svc"].key


@then(parsers.parse('the key source is "{src}"'))
def key_source(ctx, src):
    assert ctx["res"]["key_source"] == src
