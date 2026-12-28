"""Live smoke test over real stdio: tools/list, search_cars and get_car.

Usage: uv run python scripts/stdio_smoke.py [postcode] [radius_km]
"""

import asyncio
import json
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    pc = sys.argv[1] if len(sys.argv) > 1 else "2590"
    radius = float(sys.argv[2]) if len(sys.argv) > 2 else 50
    params = StdioServerParameters(command="uv", args=["run", "bmw-mini-uc-mcp"])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = await s.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.monotonic()
        res = await s.call_tool("search_cars", {"fuel": "elektrisch", "postcode": pc, "radius_km": radius, "limit": 500})
        data = json.loads(res.content[0].text)
        print(f"search took {time.monotonic() - t0:.0f}s; count={data['count']} fetched={data['fetched_from_service']} "
              f"service_total={data['service_total']} key={data['key_source']} warning={data.get('warning')}")
        by = {}
        for c in data["cars"]:
            by[c["brand"]] = by.get(c["brand"], 0) + 1
        print("per brand:", by)
        for c in data["cars"]:
            if "Aceman" in (c["model"] or ""):
                print(" ", c["model"], c["price_eur"], c["km"], c["dealer"]["name"], c["dealer"]["town"], c["distance_km"], c["id"])
        ace = [c for c in data["cars"] if "Aceman E" in (c["model"] or "") and "Hever" in (c["dealer"]["town"] or "")]
        if ace:
            res = await s.call_tool("get_car", {"car": ace[0]["id"]})
            d = json.loads(res.content[0].text)
            print("get_car:", d["model"], d["warranty"], {k: v["value"] for k, v in d["flags"].items()}, d["url"])


asyncio.run(main())
