"""Best-effort live price lookup with a bundled reference fallback.

Hardware prices are fetched from a price-comparison site when possible.
Sites change markup and often block cloud IPs, so every lookup is fully
guarded: on any failure the app falls back to the reference prices in
``data.py`` and labels them as such. Lookups are cached per session and
after the first failure live mode is switched off for the rest of the run.
"""

from __future__ import annotations

import re
import threading
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from data import REF_CPU_PRICES, REF_GPU_PRICES

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": UA,
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    }
)

_LOCK = threading.Lock()
_CACHE: dict[str, dict | None] = {}
_LIVE_ON = True


def _parse_amount(text: str) -> float | None:
    if not text:
        return None
    m = re.search(r"(\d{1,3}(?:[.,]\d{2})?)\s*(?:€|EUR)", text)
    if not m:
        return None
    return float(m.group(1).replace(",", "."))


def _geizhals_price(name: str) -> float | None:
    """Cheapest first result on Geizhals.eu (EUR), or None."""
    url = f"https://geizhals.eu/?fs={quote(name)}&hloc=eu"
    resp = SESSION.get(url, timeout=8)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    rows = soup.select(
        "table.listview tr, .listview .plid, .product, div[class*='listview'] tr"
    )
    if not rows:
        rows = [soup]
    for row in rows:
        price_el = row.select_one(".price") or row.select_one("[class*='price']")
        if price_el is None:
            continue
        text = price_el.get_text(" ", strip=True)
        amount = _parse_amount(text)
        if amount:
            return round(amount, 2)
    return None


def get_price(name: str, kind: str) -> dict:
    """Return {'price', 'source'} for a CPU/GPU name.

    Live price from Geizhals.eu when available, otherwise the bundled
    reference price (clearly labelled).
    """
    global _LIVE_ON

    with _LOCK:
        cached = _CACHE.get(name)
        if cached is not None:
            return cached

    result = None
    if _LIVE_ON:
        try:
            amount = _geizhals_price(name)
            if amount:
                result = {"price": amount, "source": "Geizhals.eu (live)"}
        except Exception:
            pass
        if result is None:
            with _LOCK:
                _LIVE_ON = False

    if result is None:
        table = REF_CPU_PRICES if kind == "cpu" else REF_GPU_PRICES
        ref = table.get(name)
        if ref:
            result = {"price": ref, "source": "reference price"}
        else:
            result = {"price": None, "source": "unknown"}

    with _LOCK:
        _CACHE[name] = result
    return result
