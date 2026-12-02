"""Price suggestion and demand vs supply, from a saved competitor check (validate.py) and money proof.

Price rule (docs/how-ranking-works.md): monthly prices are read from competitors' price hints ("$29/mo",
"from $9 per user", "$290/year" = $24 a month). With at least 2 of them, "most charge" is the middle half (25th to
75th percentile), and the three plan tiers are the 25th percentile (Starter), the median (Pro) and the 75th
percentile (Business), each rounded to a common price point. App Store prices (one-time) and Upwork budgets (to
get it built) are shown beside it, not mixed in.
"""

from __future__ import annotations

import re
import statistics

PRICE_POINTS = [5, 9, 12, 15, 19, 25, 29, 39, 49, 59, 79, 99, 129, 149, 199, 249, 299, 399, 499, 799, 999]
_AMOUNT = re.compile(r"\$\s?(\d{1,5}(?:[.,]\d{1,2})?)")
_YEAR = re.compile(r"(/|per|a)\s*(yr|year)\b", re.I)
_MONTH = re.compile(r"(/|per|a|an)\s*(mo|month|user|seat|agent|location)\b", re.I)


def monthly(hint: str) -> float | None:
    """A monthly price from one price hint, or None if it has no time unit (one-time or unclear)."""
    m = _AMOUNT.search(hint or "")
    if not m:
        return None
    value = float(m.group(1).replace(",", "."))
    if _YEAR.search(hint):
        return round(value / 12, 2)
    if _MONTH.search(hint) or hint.lower().startswith(("from ", "starting", "starts", "only ")):
        return value
    return None


def nice(price: float) -> int:
    """The nearest common price point, e.g. 27.5 -> 29."""
    return min(PRICE_POINTS, key=lambda p: (abs(p - price), p))


def _quantile(values: list[float], q: float) -> float:
    if len(values) == 1:
        return values[0]
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def suggest(check: dict | None, budgets: list[str] | None = None) -> dict:
    """The price suggestion for one idea. Empty dict when there is nothing to go on."""
    if not check and not budgets:
        return {}
    prices = []
    for c in (check or {}).get("competitors") or []:
        if c.get("kind") != "product":
            continue
        for h in c.get("prices") or []:
            v = monthly(h)
            if v and 1 <= v <= 2000:
                prices.append(v)
    app_prices = [a["price"] for a in (check or {}).get("apps") or [] if (a.get("price") or 0) > 0]
    out: dict = {"monthly_prices": sorted(prices)}
    if len(prices) >= 2:
        lo, mid, hi = (_quantile(prices, q) for q in (0.25, 0.5, 0.75))
        out["most_charge"] = f"most charge ${nice(lo)} to ${nice(hi)} a month"
        tiers = [("Starter", nice(lo)), ("Pro", nice(mid)), ("Business", nice(hi))]
        for i in range(1, 3):  # keep tiers going up
            if tiers[i][1] <= tiers[i - 1][1]:
                bigger = [p for p in PRICE_POINTS if p > tiers[i - 1][1]]
                tiers[i] = (tiers[i][0], bigger[0] if bigger else tiers[i - 1][1])
        out["tiers"] = [{"name": n, "usd_month": p} for n, p in tiers]
    elif len(prices) == 1:
        out["most_charge"] = f"one competitor charges about ${nice(prices[0])} a month"
    if app_prices:
        out["apps"] = (f"paid apps cost ${min(app_prices):g} to ${max(app_prices):g} (one-time)"
                       if len(app_prices) > 1 else f"a paid app costs ${app_prices[0]:g} (one-time)")
    if budgets:
        out["built_for"] = "people posted budgets of " + ", ".join(budgets[:3]) + " to get it built"
    if len(out) == 1 and not prices:
        return {}
    return out


def median_price(check: dict | None) -> float | None:
    vals = suggest(check).get("monthly_prices") or []
    return statistics.median(vals) if vals else None


# ---- demand vs supply ---------------------------------------------------------
BIG_APP_RATINGS = 1000  # an App Store app with this many ratings counts as a real competitor
CHEAP_MONTHLY = 20  # a median price under this is "cheap"


def supply_level(check: dict) -> int:
    """1..5 from the products found on the web plus well-rated App Store apps."""
    n = sum(1 for c in check.get("competitors") or [] if c.get("kind") == "product")
    n += sum(1 for a in check.get("apps") or [] if (a.get("ratings") or 0) >= BIG_APP_RATINGS)
    return 1 + sum(1 for step in (1, 3, 5, 8) if n >= step)


def market(demand: int, trend: str, check: dict | None) -> dict:
    """Demand vs supply for an idea with a saved competitor check ({} without one).

    Demand is the Demand rating, +1 when the idea is Growing (max 5). Sweet spot: demand 3 or more, and supply 2 or
    less, or supply 3 with a cheap median price (under $20 a month), i.e. few or cheap competitors.
    """
    if not check:
        return {}
    d = min(5, demand + (1 if trend == "Growing" else 0))
    s = supply_level(check)
    med = median_price(check)
    cheap = med is not None and med < CHEAP_MONTHLY
    sweet = d >= 3 and (s <= 2 or (s == 3 and cheap))
    found = sum(1 for c in check.get("competitors") or [] if c.get("kind") == "product") + len(check.get("apps") or [])
    return {"demand": d, "supply": s, "gap": d - s, "found": found, "median_price": med, "sweet_spot": sweet,
            "label": "Sweet spot" if sweet else ("Crowded" if s >= 4 and d <= s else "")}
