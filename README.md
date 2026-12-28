# bmw-mini-uc-mcp

[![CI](https://github.com/gjoris/bmw-mini-uc-mcp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/gjoris/bmw-mini-uc-mcp/actions/workflows/ci.yml?query=branch%3Amain)
[![Live check](https://github.com/gjoris/bmw-mini-uc-mcp/actions/workflows/live.yml/badge.svg)](https://github.com/gjoris/bmw-mini-uc-mcp/actions/workflows/live.yml)
[![Coverage](https://img.shields.io/badge/coverage-100%25-brightgreen)](https://github.com/gjoris/bmw-mini-uc-mcp/blob/main/CONTRIBUTING.md#tests-first-tdd-and-bdd)
[![Release](https://img.shields.io/github/v/release/gjoris/bmw-mini-uc-mcp)](https://github.com/gjoris/bmw-mini-uc-mcp/releases/latest)
[![License: MIT](https://img.shields.io/github/license/gjoris/bmw-mini-uc-mcp)](https://github.com/gjoris/bmw-mini-uc-mcp/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://github.com/gjoris/bmw-mini-uc-mcp/blob/main/pyproject.toml)

Read-only [MCP](https://modelcontextprotocol.io) server (stdio) for the used-car stock of
**BMW Premium Selection** and **MINI Next** in Belgium, as shown in the BMW vehicle finder at
<https://www.bmw.be/nl-be/sl/vehiclefinder_uc>.

Unofficial. Not affiliated with BMW AG or BMW Belux.

## Tools

| Tool | What it does |
|------|--------------|
| `search_cars` | Filters: `brand` (BMW/MINI/both), `model` (text, e.g. `i4`, `iX1`, `Aceman`), `fuel` (`elektrisch`, `benzine`, `diesel`, `phev`), `price_min`/`price_max` (EUR incl. VAT), `year_min` (first registration), `km_max`, `postcode` + `radius_km`. Returns price, km, registration, WLTP range, net battery kWh, battery state of health, warranty, dealer, distance and a detail URL. |
| `get_car` | One car by id (from `search_cars`), document id or detail URL: full equipment list, flags for **heat pump**, **tow hitch** (`yes`/`prepared`/`not listed`) and **360° camera** (with the option lines that triggered them), towing capacity, net/gross battery kWh, warranty programme and months, Car-Pass link, charging data. |

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
git clone https://github.com/gjoris/bmw-mini-uc-mcp.git
cd bmw-mini-uc-mcp
uv sync
```

Register it with Claude Code (user scope):

```bash
claude mcp add --scope user bmw-mini-uc -- uv run --directory /path/to/bmw-mini-uc-mcp bmw-mini-uc-mcp
```

## How it works

- The vehicle-finder page embeds a JSON config with `general.dataService` (`baseUrl`, `apiKey`,
  `locale`, `instanceName`). The server reads it from the page, so the API key is refreshed
  automatically (every 12 h, and immediately when the service answers 401/403). If the BMW page
  cannot be read, the key is taken from the MINI vehicle finder (same key, `key_source: "mini page"`);
  if that fails too, the last known key is used (`key_source: "fallback"`); override it with
  `BMWUC_API_KEY`. A weekly GitHub Actions job (`live-check`) fails when the key no longer comes from
  the BMW page.
- Search: `POST {baseUrl}/vehiclesearch/search/nl-be/vehiclefinder_uc?maxResults=12&startIndex=N`
  with `{"searchContext":[{"brands":{"value":["BMW","MINI"]}, ...}]}`. The service returns at most
  12 cars per call, so the server pages through all results.
- Brand, fuel, price, km, year and distance are filtered by the service (`brands`,
  `degreeOfElectrificationBasedFuelType`, `price`, `usedCarData.mileageRanges`,
  `initialRegistrationDateRanges`, `dealerDistance` with a 2 km margin). Price, km and year are
  checked again locally in case the service ever drops a filter. The distance filter
  works on the car's physical location: on 2026-12-28 a 50 km search around 2590 returned exactly
  the same 306 cars as a full scan with local distances (`scripts/compare_distance_filter.py`). Model and the exact radius
  are filtered locally. The distance is a straight line from the postcode
  centroid to the car's physical location (dealer coordinates from `dealer/showAll`, otherwise the
  dealer's postcode centroid).
- The BMW instance (`vehiclefinder_uc`) holds both BMW Premium Selection and MINI Next cars. For MINI
  the server also queries the MINI finder (`vehicle_finder?brand=MINI`, as on mini.be), which lists
  extra cars such as young used MINI Next cars sold by BMW Belgium Luxembourg; new cars there are
  left out with a registration-date filter. Results are merged on `vssId`; `source` says where a car
  came from. On 2026-12-28 this added 13 MINIs within 50 km of 2590 (32 → 45).
- Politeness: one request at a time, ≥1.1 s apart (`BMWUC_MIN_INTERVAL_S`), in-memory cache of 15
  min (`BMWUC_CACHE_TTL_S`), at most 60 pages (720 cars) per search (`BMWUC_MAX_PAGES`).
- Downloaded content is treated as untrusted data: it is parsed as JSON or scanned with regular
  expressions, never executed. The config's `baseUrl` is only accepted on BMW-owned hosts.

A search for all electric cars within 50 km of a postcode takes about 50 s the first time (~27
pages); adding a price, km or year limit cuts that sharply (electric, ≤ 50 km, ≤ € 35,000, 2023+:
2 calls, 3 s). Repeats within 15 minutes come from the cache.

## Fragile parts

- **API key / page config.** The key and the config shape come from the page. If BMW changes the
  markup or the CDN blocks the page request, the server tries the MINI page and then the last known
  key, which works only as long as BMW does not rotate it. The weekly `live-check` job flags this.
- **Detail URL.** BMW cars: `https://www.bmw.be/nl-be/sl/vehiclefinder_uc#/details/<vssId>/<buNo>`,
  MINI cars: `https://www.mini.be/nl-be/sl/vehicle_finder#/details/<vssId>/<buNo>` (a MINI does not
  open on bmw.be). Checked in headless Chrome on 2026-12-28; the URL scheme comes from the site's
  router and can change. Re-check with `python scripts/check_detail_url.py <url>`.
- **Bot protection.** bmw.be resets connections from clients that do not send browser-like headers.
- **Equipment flags.** A tow hitch is listed as an option (`S03AC`/`S0235` "Aanhangwagenkoppeling",
  on ~40% of the electric cars); `prepared` means only the preparation (`S08SL`). The homologated
  towing capacity comes from the raw technical data (`towing_braked_kg`, `towing_unbraked_kg`). A
  heat pump is only listed as `S04T9` "Warmtepomp" (seen on the MINI Cooper SE F56); for other models
  `not listed` does not mean absent. The 360° camera flag is derived from "Parking Assistant (Pack)
  Plus" / "Parking Assistant Pack Professional".
- **Undocumented API.** Field names (`offerPrices[buNo].offerGrossPrice`, `warrantyInfo`, …) can
  change without notice.

## Development

```bash
uv run pytest -q --cov                  # offline unit + BDD tests, 100% line/branch coverage gate
uv run python scripts/stdio_smoke.py    # live test over stdio (2590 Berlaar, 50 km, electric)
```

## Contributing and releases

See [CONTRIBUTING.md](CONTRIBUTING.md) for the TDD/BDD rules, the 100% coverage gate and the release
process, and [CHANGELOG.md](CHANGELOG.md) for what changed.

## Licence

MIT. Postcode coordinates: [GeoNames](https://www.geonames.org/) (CC BY 4.0).
