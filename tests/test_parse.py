import json
from pathlib import Path

from bmw_mini_uc_mcp import geo, parse

FX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FX / name).read_text("utf-8"))


def test_extract_config():
    cfg = parse.extract_data_service_config((FX / "page_config_excerpt.html").read_text("utf-8"))
    assert cfg == {
        "baseUrl": "https://stolo-data-service.prod.stolo.eu-central-1.aws.bmw.cloud",
        "apiKey": "7f665f5b3cb8fe8e83293052367c575f666078b87570d5557f02f248ec98",
        "locale": "nl-be",
        "instanceName": "vehiclefinder_uc",
    }


def test_extract_config_rejects_foreign_host():
    page = '{"dataService":{"baseUrl":"https://evil.example.com","apiKey":"0123456789abcdef0123","locale":"nl-be","instanceName":"x"}}'
    assert parse.extract_data_service_config(page) is None


def test_extract_config_missing():
    assert parse.extract_data_service_config("<html></html>") is None


def test_summarize_mini():
    c = parse.summarize(load("mini_aceman_e.json"))
    assert c["brand"] == "MINI"
    assert c["model"] == "MINI Aceman E"
    assert c["fuel"] == "ELECTRIC"
    assert c["price_eur"] == 33500
    assert c["km"] == 12500
    assert c["year"] == 2025
    assert c["warranty_months"] == 24
    assert c["programme"] == "MINI Used Car Next"
    assert c["battery_soh_pct"] == 98
    assert c["wltp_range_km"] == 303
    assert c["dealer"]["name"] == "Ottevaere"
    assert c["dealer"]["postcode"] == "3191"
    assert c["url"] == "https://www.mini.be/nl-be/sl/vehicle_finder#/details/01913275-9961-79f6-b237-94b2f1296dab/05662"


def test_summarize_bmw_petrol():
    c = parse.summarize(load("bmw_x1_used.json"))
    assert c["brand"] == "BMW"
    assert c["fuel"] == "GASOLINE"
    assert c["price_eur"] == 26595
    assert c["programme"] == "BMW Premium Selection"
    assert c["wltp_range_km"] is None
    assert c["url"].startswith("https://www.bmw.be/nl-be/sl/vehiclefinder_uc#/details/01a182a3-")


def test_detail_url_without_buno():
    assert parse.detail_url("BMW", "abc", None) == "https://www.bmw.be/nl-be/sl/vehiclefinder_uc#/details/abc"
    assert parse.detail_url("MINI", None, "1") is None


def test_detail_flags_mini():
    d = parse.detail(load("mini_aceman_e.json"))
    f = d["flags"]
    assert f["camera_360"]["value"] == "yes"
    assert "Parking Assistant Pack Plus" in f["camera_360"]["evidence"]
    assert f["heat_pump"]["value"] == "not listed"
    assert f["tow_hitch"]["value"] == "not listed"
    assert d["warranty"] == {"programme": "MINI Used Car Next", "type": "MUCN", "months": 24}
    names = {e["name"] for e in d["equipment"]}
    assert "MINI Head-Up Display" in names
    assert "Interne code" not in names  # hidden codes are dropped
    assert d["car_pass_url"].startswith("https://public.car-pass.be/")


def test_flags_from_free_text():
    f = parse.flags([], "Trekhaak afneembaar\nWarmtepomp")
    assert f["tow_hitch"]["value"] == "yes"
    assert f["heat_pump"]["value"] == "yes"


def test_offer_price_fallback_to_min():
    v = {"ordering": {"retailData": {"buNo": "1"}}, "offering": {"offerPrices": {"2": {"offerGrossPrice": 30000}, "3": {"offerGrossPrice": 29000}}}}
    assert parse.offer_price(v) == 29000
    assert parse.offer_price({}) is None


def test_match_dealer():
    dealers = load("dealers_mini.json")["includedDealers"]
    loc = parse.location(load("mini_aceman_e.json"))
    d = parse.match_dealer(loc, dealers)
    assert d is not None and d["postalCode"] == "3191"
    dist = geo.haversine_km(51.1176, 4.6584, d["lat"], d["lng"])
    assert 10 < dist < 25
    assert parse.match_dealer({"postcode": "9999", "street": "x"}, dealers) is None


def test_geo_lookup():
    assert geo.lookup("2590")[0] == "Berlaar"
    assert geo.lookup("abcd") is None


def test_extract_config_incomplete():
    page = '{"dataService":{"baseUrl":"https://x.bmw.cloud","apiKey":"0123456789abcdef0123","locale":"nl-be"}}'
    assert parse.extract_data_service_config(page) is None


def test_equipment_skips_unnamed_and_hidden():
    v = {"vehicleSpecification": {"modelAndOption": {"equipments": {
        "A": {"name": {}},
        "B": {"displayType": "IN_MARKET_NOT_VISIBLE", "name": {"nl_BE": "x"}},
        "C": "junk",
        "D": {"name": {"default_BE": "Trekhaak"}},
    }}}}
    assert [e["code"] for e in parse.equipment(v)] == ["D"]
    assert parse.equipment({}) == []


def test_match_dealer_street_variants():
    a = {"postalCode": "2000", "street": "Kerkstraat 1", "lat": 1.0, "lng": 1.0}
    b = {"postalCode": "2000", "street": "Leien 5", "lat": 2.0, "lng": 2.0}
    c = {"postalCode": "2000", "street": None, "lat": 3.0, "lng": 3.0}
    assert parse.match_dealer({"postcode": "2000", "street": "Leien 99"}, [c, a, b]) is b
    assert parse.match_dealer({"postcode": "2000", "street": "Elders 1"}, [a, b]) is a
    assert parse.match_dealer({"postcode": "2000", "street": None}, [b, a]) is b


def test_geo_fallback_to_lower_code():
    assert geo.lookup("1001") == geo.lookup("1000")
    assert geo.lookup("5250") is None  # whole hundred missing


def test_tow_hitch_preparation_is_not_a_hitch():
    f = parse.flags([{"name": "Trekhaakvoorbereiding"}], None)
    assert f["tow_hitch"]["value"] == "prepared"
    f = parse.flags([{"name": "Trekhaakvoorbereiding"}, {"name": "Aanhangwagenkoppeling (semi-elektrisch wegklapbaar)"}], None)
    assert f["tow_hitch"]["value"] == "yes"
    assert f["tow_hitch"]["evidence"] == ["Aanhangwagenkoppeling (semi-elektrisch wegklapbaar)"]


def test_heat_pump_option_name():
    assert parse.flags([{"name": "Warmtepomp"}], None)["heat_pump"]["value"] == "yes"


def test_towing_capacity_from_raw_data():
    d = parse.detail(load("mini_aceman_e.json"))
    assert d["technical"]["towing_braked_kg"] == 750
    assert d["technical"]["towing_unbraked_kg"] == 750
    assert parse.towing({}) == (None, None)
    raw = {"vehicleSpecification": {"technicalAndEmission": {"technicalData": {"otdRawData": [
        {"key": "B_AHLAST_8", "value": "1600"}, {"key": "B_AHLAST_12", "value": "1500"}, {"key": "B_AHLAST_UB", "value": "x"}, "junk"]}}}}
    assert parse.towing(raw) == (1600, None)


def test_camera_from_parking_assistant_pack_professional():
    f = parse.flags([{"name": "Parking Assistant Pack Professional"}], None)
    assert f["camera_360"]["value"] == "yes"
    assert parse.flags([{"name": "Parking Assistant Pack"}], None)["camera_360"]["value"] == "not listed"


def test_battery_kwh_from_raw_data():
    v = load("mini_aceman_e.json")
    assert parse.summarize(v)["battery_net_kwh"] == 38.5
    t = parse.detail(v)["technical"]
    assert (t["battery_net_kwh"], t["battery_gross_kwh"]) == (38.5, 42.5)


def test_battery_kwh_older_keys_and_missing():
    old = {"vehicleSpecification": {"technicalAndEmission": {"technicalData": {"otdRawData": [
        {"key": "G_BAT_NETTO", "value": "28.9"}, {"key": "G_BAT_BRUTTO", "value": "32.64"}]}}}}
    assert parse.battery_kwh(old) == (28.9, 32.64)
    gross_only = {"vehicleSpecification": {"technicalAndEmission": {"technicalData": {"otdRawData": [
        {"key": "BAT_REESS_ENERINH_BRUT", "value": "32.6"}, {"key": "BAT_REESS_ENERINH_NET", "value": "n/a"}]}}}}
    assert parse.battery_kwh(gross_only) == (None, 32.6)
    assert parse.battery_kwh({}) == (None, None)
