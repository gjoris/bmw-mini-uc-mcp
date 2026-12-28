"""Live check against bmw.be: is the key still read from the page, and does a search work?

Exits non-zero when the key had to come from the MINI page or the built-in fallback,
or when the search returns nothing. Run weekly in CI to notice key or markup changes.
"""

import asyncio
import sys

from bmw_mini_uc_mcp.client import Client


async def main() -> int:
    c = Client()
    cfg = await c.config()
    data = await c.search_page(
        {"brands": {"value": ["BMW", "MINI"]}, "degreeOfElectrificationBasedFuelType": {"value": ["ELECTRIC"]}}, 0
    )
    total = data.get("metadata", {}).get("totalCount", 0)
    print(f"key_source={c.config_source} instance={cfg['instanceName']} electric_total={total}")
    return 0 if c.config_source == "page" and total > 0 else 1


sys.exit(asyncio.run(main()))
