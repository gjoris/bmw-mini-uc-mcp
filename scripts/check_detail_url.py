"""Open a detail URL in headless Chrome and report whether the car page renders.

Usage: python scripts/check_detail_url.py <url> [<url> ...]
Needs Google Chrome. Prints OK when the page shows a car, NOT FOUND when the site
says the vehicle or dealer is unavailable.
"""

import html
import os
import re
import subprocess
import sys
import tempfile

CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def page_text(url: str) -> str:
    with tempfile.TemporaryDirectory() as prof:
        dom = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}",
             "--virtual-time-budget=25000", "--dump-dom", url],
            capture_output=True, text=True, timeout=120,
        ).stdout
    dom = re.sub(r"<script.*?</script>|<style.*?</style>", "", dom, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", dom))).strip()


for url in sys.argv[1:]:
    text = page_text(url)
    state = "NOT FOUND" if "niet beschikbaar" in text else ("OK" if " ID: " in text else "UNKNOWN")
    print(f"{state}\t{url}\t{text[:120]}")
