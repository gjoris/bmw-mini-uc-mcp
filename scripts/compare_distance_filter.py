"""Compare the service's dealerDistance filter with a full scan (issue #7).

Usage: uv run python scripts/compare_distance_filter.py [postcode] [radius_km]
Fetches all electric BMW/MINI cars (~60 calls, about a minute) plus the filtered sets.
"""

import sys

import asyncio
import json
from bmw_mini_uc_mcp import server, geo, parse
from bmw_mini_uc_mcp.client import Client

PC = sys.argv[1] if len(sys.argv) > 1 else "2590"
RADIUS = float(sys.argv[2]) if len(sys.argv) > 2 else 50


async def main():
    o = geo.lookup(PC)
    base = {"brands": {"value": ["BMW", "MINI"]}, "degreeOfElectrificationBasedFuelType": {"value": ["ELECTRIC"]}}
    allv, total, _ = await server._fetch_all(base)
    dealers = await server._dealer_index()
    def d(v):
        xy = server._coords(parse.location(v), dealers)
        return round(geo.haversine_km(o[1], o[2], xy[0], xy[1]), 1) if xy else None
    ours = {v["vssId"]: d(v) for v in allv}
    out = {"total": total, "fetched": len(allv)}
    for r in (RADIUS, RADIUS + 20):
        ctx = {**base, "dealerDistance": {"value": {"latitude": o[1], "longitude": o[2]}, "maxDistance": {"distance": r, "unit": "km"}}}
        sv, st, _ = await server._fetch_all(ctx)
        ids = {v["vssId"] for v in sv}
        inside = {k for k, x in ours.items() if x is not None and x <= RADIUS}
        out[r] = {"server_count": st, "missing_inside_radius": sorted((ours[k], k) for k in inside - ids),
                  "max_our_dist_in_server_set": max(ours.get(k) or 0 for k in ids),
                  "server_but_ours_gt_r": sum(1 for k in ids if (ours.get(k) or 0) > r)}
        miss = [v for v in allv if v["vssId"] in inside - ids]
        out[r]["missing_details"] = [(parse.location(v), ours[v["vssId"]]) for v in miss[:10]]
    out["none_dist"] = sum(1 for x in ours.values() if x is None)
    print(json.dumps(out, indent=1, default=str))

asyncio.run(main())
