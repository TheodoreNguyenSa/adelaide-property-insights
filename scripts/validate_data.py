#!/usr/bin/env python3
"""Schema + anomaly guards for the daily data update.

Run AFTER the scrapers have overwritten the working tree and BEFORE
charts/build/commit. The previous (last good) snapshot is read from
``git show HEAD:<path>`` so anomalies are judged against what is
currently published, not against the new scrape itself.

Serious problems are ERRORS: this script exits 1, the workflow step
fails, and no later step (charts, email, commit, deploy) runs -- the
last good snapshot stays published. Warnings are printed for issues
that are labelled/handled on the site (e.g. historical auction data)
and do not block. Warnings alone must never be the response to a
serious problem; if in doubt, make it an error.

Thresholds are deliberately coarse: they catch a broken/partial
scrape (empty, truncated, stale, corrupted prices), not normal
day-to-day market movement.
"""
import datetime
import json
import pathlib
import statistics
import subprocess
import sys

BASE = pathlib.Path(__file__).resolve().parent.parent
TODAY = datetime.date.today()  # runner is UTC; staleness windows are wide

errors = []
warnings = []


def err(msg):
    errors.append(msg)
    print(f"::error::{msg}")


def warn(msg):
    warnings.append(msg)
    print(f"::warning::{msg}")


def load_working(rel):
    try:
        return json.loads((BASE / rel).read_text(encoding="utf-8"))
    except Exception as e:  # missing/corrupt new data is serious
        err(f"{rel}: cannot read/parse new data ({e})")
        return None


def load_previous(rel):
    """Last committed snapshot, or None on first run / no git history."""
    try:
        out = subprocess.run(
            ["git", "show", f"HEAD:{rel}"], cwd=BASE,
            capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            return None
        return json.loads(out.stdout)
    except Exception:
        return None


def median_price(rows):
    prices = [r["price_val"] for r in rows if r.get("price_val")]
    return statistics.median(prices) if prices else None


def check_sold():
    rel = "data/recently_sold_properties.json"
    data = load_working(rel)
    if data is None:
        return
    rows = data.get("listings") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        err(f"{rel}: listings empty/missing -- refusing to overwrite last good snapshot")
        return

    # --- schema ---
    bad_required = 0
    bad_dates = 0
    future_dates = 0
    bad_prices = 0
    odd_prices = 0
    bad_rooms = 0
    ids = []
    latest = ""
    for r in rows:
        if not isinstance(r, dict) or not r.get("address") or not r.get("suburb"):
            bad_required += 1
            continue
        ids.append(r.get("id"))
        d = str(r.get("sold_date") or "")
        try:
            parsed = datetime.date.fromisoformat(d[:10])
        except ValueError:
            bad_dates += 1
            continue
        if parsed > TODAY + datetime.timedelta(days=2):
            future_dates += 1
        latest = max(latest, d[:10])
        price = r.get("price_val")
        if price is not None:
            if not isinstance(price, (int, float)) or price < 10_000 or price > 100_000_000:
                bad_prices += 1  # clear corruption, not a market price
            elif price < 50_000 or price > 20_000_000:
                odd_prices += 1
        # bedrooms/bathrooms/carspaces may legitimately be None (Unknown);
        # if present they must be plausible integers.
        for k in ("bedrooms", "bathrooms", "carspaces"):
            v = r.get(k)
            if v is not None and (not isinstance(v, int) or not 0 <= v <= 30):
                bad_rooms += 1
    if bad_required:
        err(f"sold schema: {bad_required} rows missing address/suburb")
    if bad_dates:
        err(f"sold schema: {bad_dates} rows with unparseable sold_date")
    if future_dates:
        err(f"sold schema: {future_dates} rows sold in the future")
    if bad_prices:
        err(f"sold prices: {bad_prices} corrupted price_val (<$10k or >$100m)")
    if odd_prices:
        warn(f"sold prices: {odd_prices} outside $50k-$20m (kept, review manually)")
    if bad_rooms:
        err(f"sold schema: {bad_rooms} implausible room counts")
    dup_ids = len(ids) - len(set(ids))
    if dup_ids > max(10, len(rows) // 100):
        err(f"sold schema: {dup_ids} duplicate ids")
    elif dup_ids:
        warn(f"sold schema: {dup_ids} duplicate ids")

    # --- staleness of the source itself ---
    if latest:
        age = (TODAY - datetime.date.fromisoformat(latest)).days
        if age > 21:
            err(f"sold data stale: latest sold_date {latest} is {age} days old")
        elif age > 10:
            warn(f"sold data ageing: latest sold_date {latest} is {age} days old")

    # --- anomaly vs previous published snapshot ---
    prev = load_previous(rel)
    prev_rows = prev.get("listings") if isinstance(prev, dict) else None
    if not prev_rows:
        warn("sold: no previous snapshot in HEAD; anomaly checks skipped")
        return
    if len(rows) < 0.8 * len(prev_rows):
        err(f"sold anomaly: record count {len(prev_rows)} -> {len(rows)} "
            f"(>20% drop; likely partial scrape)")
    prev_subs = {r.get("suburb") for r in prev_rows}
    subs = {r.get("suburb") for r in rows}
    if len(subs) < 0.7 * len(prev_subs):
        err(f"sold anomaly: suburb coverage {len(prev_subs)} -> {len(subs)} (>30% drop)")
    prev_latest = max((str(r.get("sold_date") or "") for r in prev_rows), default="")
    if latest and prev_latest and latest < prev_latest:
        err(f"sold anomaly: latest sold_date regressed {prev_latest} -> {latest}")
    priced_share = sum(1 for r in rows if r.get("price_val")) / len(rows)
    prev_priced_share = sum(1 for r in prev_rows if r.get("price_val")) / len(prev_rows)
    if priced_share < prev_priced_share - 0.20:
        err(f"sold anomaly: disclosed-price share {prev_priced_share:.0%} -> "
            f"{priced_share:.0%} (>20pp drop)")
    med, prev_med = median_price(rows), median_price(prev_rows)
    if med and prev_med and abs(med - prev_med) / prev_med > 0.25:
        err(f"sold anomaly: median disclosed price ${prev_med:,.0f} -> ${med:,.0f} "
            f"(>25% move in one run)")
    print(f"sold OK: {len(rows)} rows (prev {len(prev_rows)}), "
          f"{len(subs)} suburbs, latest {latest}, median ${med:,.0f}" if med
          else f"sold OK: {len(rows)} rows, latest {latest}")


def check_listings(rel, label):
    data = load_working(rel)
    if data is None:
        return
    rows = data if isinstance(data, list) else data.get("listings")
    if not isinstance(rows, list) or not rows:
        err(f"{label}: empty/missing -- refusing to overwrite last good snapshot")
        return
    bad = sum(1 for r in rows if not isinstance(r, dict)
              or not r.get("address") or not r.get("suburb"))
    if bad:
        err(f"{label} schema: {bad} rows missing address/suburb")
    prev = load_previous(rel)
    prev_rows = prev if isinstance(prev, list) else (
        prev.get("listings") if isinstance(prev, dict) else None)
    if prev_rows and len(rows) < 0.5 * len(prev_rows):
        err(f"{label} anomaly: record count {len(prev_rows)} -> {len(rows)} "
            f"(>50% drop; likely partial scrape)")
    print(f"{label} OK: {len(rows)} rows"
          + (f" (prev {len(prev_rows)})" if prev_rows else ""))


def check_auction():
    rel = "data/domain_weekly_auction_results.json"
    data = load_working(rel)
    if data is None:
        return
    if not isinstance(data, dict) or not data.get("listings"):
        # Auction panel is labelled historical on the site; an empty file
        # is serious for that panel but must not block the whole update
        # unless it also replaced a previously good file with nothing.
        prev = load_previous(rel)
        if isinstance(prev, dict) and prev.get("listings"):
            err("auction: new file empty but previous snapshot had listings")
        else:
            warn("auction: no listings (panel shows historical/empty state)")
        return
    adate = str(data.get("auction_date") or "")[:10]
    try:
        age = (TODAY - datetime.date.fromisoformat(adate)).days
    except ValueError:
        warn(f"auction: unparseable auction_date {adate!r}")
        return
    if age > 21:
        warn(f"auction data historical: {adate} ({age} days) -- labelled "
             f"historical on site, not hidden")
    print(f"auction OK: {len(data['listings'])} listings, date {adate}")


def main():
    check_sold()
    check_listings("data/expanded_safe_listings_under_1.2m.json", "expanded listings")
    check_auction()
    if errors:
        print(f"\nVALIDATION FAILED: {len(errors)} serious error(s), "
              f"{len(warnings)} warning(s). Workflow must stop here; "
              f"last good snapshot remains published.")
        return 1
    print(f"\nValidation passed ({len(warnings)} warning(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
