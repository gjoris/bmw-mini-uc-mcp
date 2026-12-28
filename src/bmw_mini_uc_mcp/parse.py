"""Pure parsing helpers. Input is untrusted JSON/HTML from bmw.be; nothing is executed."""

from __future__ import annotations

import html
import re
import unicodedata
from typing import Any

# Checked in headless Chrome on 2026-12-28: a MINI only opens on mini.be, a BMW on bmw.be.
DETAIL_URLS = {
    "BMW": "https://www.bmw.be/nl-be/sl/vehiclefinder_uc#/details/{vss_id}/{buno}",
    "MINI": "https://www.mini.be/nl-be/sl/vehicle_finder#/details/{vss_id}/{buno}",
}


def detail_url(brand: str | None, vss_id: str | None, buno: str | None) -> str | None:
    if not vss_id:
        return None
    tpl = DETAIL_URLS.get(str(brand or "").upper(), DETAIL_URLS["BMW"])
    return tpl.format(vss_id=vss_id, buno=buno or "").rstrip("/")

FUELS = {
    "elektrisch": "ELECTRIC", "electric": "ELECTRIC", "ev": "ELECTRIC", "bev": "ELECTRIC",
    "benzine": "GASOLINE", "petrol": "GASOLINE", "gasoline": "GASOLINE",
    "diesel": "DIESEL",
    "phev": "PHEV", "plug-in hybride": "PHEV", "plug-in hybrid": "PHEV", "hybride": "PHEV",
}

# Equipment flags. Matched case-insensitively against option names and the
# dealer's free text. "not listed" never means "absent": the site often omits
# standard equipment.
FLAG_PATTERNS = {
    "heat_pump": re.compile(r"warmtepomp|heat ?pump|w[äa]rmepumpe|pompe [àa] chaleur", re.I),
    "tow_hitch": re.compile(r"trekhaak|aanhangwagen|tow ?(bar|hitch)|anh[äa]ngerkupplung|attelage", re.I),
    "camera_360": re.compile(
        r"360|surround ?view|top ?view|parking assistant (pack )?(plus|professional)",
        re.I,
    ),
}
TOW_PREPARATION = re.compile(r"voorbereiding|preparation|vorbereitung|pr[ée]paration|prepared", re.I)
FLAG_NOTES = {
    "camera_360": "derived: BMW/MINI 'Parking Assistant (Pack) Plus/Professional' include Surround/Top View",
    "heat_pump": (
        "only listed as option S04T9 'Warmtepomp' (seen on the MINI Cooper SE F56); for other models "
        "'not listed' does not mean absent: check with the dealer"
    ),
    "tow_hitch": (
        "listed as option (e.g. S03AC/S0235 'Aanhangwagenkoppeling'); 'prepared' = only the preparation "
        "(S08SL); see technical.towing_braked_kg for the homologated towing capacity"
    ),
}


def norm(s: Any) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def g(o: Any, path: str, default: Any = None) -> Any:
    for part in path.split("."):
        if isinstance(o, dict) and part in o:
            o = o[part]
        else:
            return default
    return o


def extract_data_service_config(page: str) -> dict[str, str] | None:
    """Find general.dataService {baseUrl, apiKey, locale, instanceName} in the page config."""
    text = html.unescape(page)
    i = text.find('"dataService"')
    if i < 0:
        return None
    window = text[i : i + 1500]
    out: dict[str, str] = {}
    for field, pat in {
        "baseUrl": r'"baseUrl"\s*:\s*"(https://[A-Za-z0-9.\-]+(?:/[A-Za-z0-9._\-/]*)?)"',
        "apiKey": r'"apiKey"\s*:\s*"([A-Za-z0-9\-_]{16,128})"',
        "locale": r'"locale"\s*:\s*"([a-z]{2}-[a-z]{2})"',
        "instanceName": r'"instanceName"\s*:\s*"([A-Za-z0-9_\-]{1,64})"',
    }.items():
        m = re.search(pat, window)
        if not m:
            return None
        out[field] = m.group(1)
    # Only talk to BMW-owned hosts, whatever the page says.
    host = out["baseUrl"].split("/")[2]
    if not (host.endswith(".bmw.cloud") or host.endswith(".bmw.com") or host.endswith(".bmwgroup.com")):
        return None
    return out


def _num(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _int(x: Any) -> int | None:
    n = _num(x)
    return int(round(n)) if n is not None else None


def offer_price(v: dict[str, Any]) -> int | None:
    """Asking price incl. VAT for the selling dealer (offerPrices[buNo].offerGrossPrice)."""
    prices = g(v, "offering.offerPrices", {}) or {}
    buno = g(v, "ordering.retailData.buNo")
    p = prices.get(buno) if isinstance(prices, dict) else None
    if isinstance(p, dict) and _num(p.get("offerGrossPrice")) is not None:
        return _int(p["offerGrossPrice"])
    vals = [_num(x.get("offerGrossPrice")) for x in prices.values() if isinstance(x, dict)] if isinstance(prices, dict) else []
    vals = [x for x in vals if x is not None]
    return _int(min(vals)) if vals else None


def location(v: dict[str, Any]) -> dict[str, Any]:
    r = g(v, "ordering.retailData", {}) or {}
    a = r.get("locationOutletAddress") or {}
    return {
        "name": r.get("locationOutletName"),
        "street": a.get("street"),
        "postcode": a.get("postalCode"),
        "town": a.get("town"),
        "buno": r.get("buNo"),
    }


def summarize(v: dict[str, Any]) -> dict[str, Any]:
    m = g(v, "vehicleSpecification.modelAndOption", {}) or {}
    t = g(v, "vehicleSpecification.technicalAndEmission.technicalData", {}) or {}
    e = g(v, "vehicleSpecification.technicalAndEmission.emissionData", {}) or {}
    lc = v.get("vehicleLifeCycle") or {}
    reg = g(v, "ordering.retailData.initialRegistrationDate")
    loc = location(v)
    vss = v.get("vssId")
    return {
        "id": vss,
        "document_id": v.get("documentId"),
        "brand": m.get("brand"),
        "model": g(m, "model.modelName"),
        "model_range": g(m, "modelRange.description.nl_BE") or g(m, "modelRange.name"),
        "body": g(m, "bodyTypeDescription.nl_BE"),
        "fuel": t.get("degreeOfElectrificationBasedFuelType"),
        "price_eur": offer_price(v),
        "new_list_price_eur": _int(g(v, "price.grossListPrice")),
        "km": _int(g(lc, "mileage.km")),
        "first_registration": reg,
        "year": int(reg[:4]) if isinstance(reg, str) and reg[:4].isdigit() else None,
        "power_kw": _int(g(t, "power.kW")),
        "wltp_range_km": _int(g(e, "wltpPureElectricRange.km.combined") or g(e, "wltpAllElectricRange.km.combined")),
        "battery_net_kwh": battery_kwh(v)[0],
        "battery_soh_pct": _int(lc.get("batteryStateOfHealth")),
        "colour": g(m, "color.clusterFine"),
        "programme": lc.get("usedCarProgram"),
        "warranty_months": _int(g(lc, "warrantyInfo.duration")),
        "usage_state": g(v, "ordering.orderData.usageState"),
        "sales_state": g(v, "salesProcess.type"),
        "dealer": loc,
        "url": detail_url(m.get("brand"), vss, loc["buno"]),
    }


def equipment(v: dict[str, Any]) -> list[dict[str, Any]]:
    eq = g(v, "vehicleSpecification.modelAndOption.equipments", {}) or {}
    out = []
    for code, e in eq.items() if isinstance(eq, dict) else []:
        if not isinstance(e, dict) or e.get("displayType") == "IN_MARKET_NOT_VISIBLE":
            continue
        name = g(e, "name.nl_BE") or g(e, "name.default_BE")
        if not name:
            continue
        groups = g(e, "translatedSalesGroups.nl_BE") or []
        out.append({
            "code": code,
            "name": str(name),
            "group": groups[0] if isinstance(groups, list) and groups else None,
            "standard": bool(e.get("standard")),
        })
    out.sort(key=lambda x: (x["group"] or "~", x["name"]))
    return out


def flags(eq: list[dict[str, Any]], free_text: str | None) -> dict[str, Any]:
    lines = [x["name"] for x in eq] + [ln.strip() for ln in (free_text or "").splitlines() if ln.strip()]
    out: dict[str, Any] = {}
    for key, pat in FLAG_PATTERNS.items():
        hits = sorted({ln for ln in lines if pat.search(ln)})
        value = "yes" if hits else "not listed"
        if key == "tow_hitch" and hits:
            fitted = [ln for ln in hits if not TOW_PREPARATION.search(ln)]
            value, hits = ("yes", fitted) if fitted else ("prepared", hits)
        out[key] = {"value": value, "evidence": hits[:5], "note": FLAG_NOTES[key]}
    return out


def raw_data(v: dict[str, Any]) -> dict[str, float]:
    """Numeric values of technicalData.otdRawData (homologation data), by key."""
    raw = g(v, "vehicleSpecification.technicalAndEmission.technicalData.otdRawData", []) or []
    out: dict[str, float] = {}
    for kv in raw:
        n = _num(kv.get("value")) if isinstance(kv, dict) else None
        if n is not None:
            out[str(kv.get("key"))] = n
    return out


def battery_kwh(v: dict[str, Any]) -> tuple[float | None, float | None]:
    """Battery energy (net, gross) in kWh; older cars use the G_BAT_* keys."""
    d = raw_data(v)
    net = d.get("BAT_REESS_ENERINH_NET", d.get("G_BAT_NETTO"))
    gross = d.get("BAT_REESS_ENERINH_BRUT", d.get("G_BAT_BRUTTO"))
    return net, gross


def towing(v: dict[str, Any]) -> tuple[int | None, int | None]:
    """Homologated towing capacity (braked, unbraked) in kg from the raw technical data."""
    vals = {k: int(x) for k, x in raw_data(v).items()}
    braked = [vals[k] for k in ("B_AHLAST_12", "B_AHLAST_12_GEN", "B_AHLAST_8") if k in vals]
    return (max(braked) if braked else None), vals.get("B_AHLAST_UB")


def detail(v: dict[str, Any]) -> dict[str, Any]:
    t = g(v, "vehicleSpecification.technicalAndEmission.technicalData", {}) or {}
    e = g(v, "vehicleSpecification.technicalAndEmission.emissionData", {}) or {}
    lc = v.get("vehicleLifeCycle") or {}
    eq = equipment(v)
    free = lc.get("freeText")
    out = summarize(v)
    out.update({
        "flags": flags(eq, free),
        "warranty": {
            "programme": lc.get("usedCarProgram"),
            "type": g(lc, "warrantyInfo.type"),
            "months": _int(g(lc, "warrantyInfo.duration")),
        },
        "previous_owners": _int(lc.get("numberOfPreviousOwners")),
        "car_pass_url": lc.get("additionalLegalDocumentUrl"),
        "vin7": g(v, "ordering.productionData.vin7"),
        "production_date": g(v, "ordering.productionData.productionDate"),
        "drive": g(v, "vehicleSpecification.modelAndOption.marketingDriveType"),
        "technical": {
            "battery_net_kwh": battery_kwh(v)[0],
            "battery_gross_kwh": battery_kwh(v)[1],
            "battery_ah": _num(g(t, "electricBatteryCapacity.Ah")),
            "consumption_kwh_100km": _num(g(e, "wltpElectricConsumption.kWh/100km.combined")),
            "wltp_range_km_city": _int(g(e, "wltpPureElectricRange.km.city")),
            "ac_charge_time": t.get("chargingTimeAC30100"),
            "dc_charge_time_10_80": t.get("chargingTimeDC31080"),
            "zero_to_100_s": _num(g(t, "timeFrom0To100Kmh.s")),
            "seats": _int(t.get("seatCount")),
            "doors": _int(t.get("doorCount")),
            "curb_weight_eu_kg": _int(t.get("curbWeightEU")),
            "max_total_weight_kg": _int(g(t, "maxTotalWeight.kg")),
            "towing_braked_kg": towing(v)[0],
            "towing_unbraked_kg": towing(v)[1],
        },
        "equipment": eq,
        "dealer_free_text": free,
        "updated_at": g(v, "internal.updatedAt"),
    })
    return out


def match_dealer(loc: dict[str, Any], dealers: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Find dealer coordinates for a car's physical location (same postcode, best street match)."""
    pc = str(loc.get("postcode") or "")
    same = [d for d in dealers if str(d.get("postalCode") or "") == pc and d.get("lat") is not None]
    if not same:
        return None
    street = norm(loc.get("street"))
    for d in same:
        if street and norm(d.get("street")) == street:
            return d
    for d in same:
        ds = norm(d.get("street"))
        if street and ds and (ds.split(" ")[0] == street.split(" ")[0]):
            return d
    return same[0]
