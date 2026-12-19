#!/usr/bin/env python3
"""Run the Rightmove Rent & Price Change Monitor Apify Actor and format change alerts.

Standard library only. Used by the GitHub Action and usable as a CLI.
State and cross-run change detection live in the Actor's named Key-Value Store,
keyed by monitorId, so this runner does not keep a local snapshot file.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~rightmove-price-monitor/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/rightmove-price-monitor"
SOURCE_NAME = "Rightmove Rent & Price Change Monitor"
DEFAULT_LOCATIONS = "Manchester"
DEFAULT_SEARCH_URLS = ""
DEFAULT_LISTING_TYPE = "rent"
DEFAULT_MAX_LISTINGS = 50
DEFAULT_MIN_PRICE = 0
DEFAULT_MAX_PRICE = 2500
DEFAULT_MIN_BEDS = 2
DEFAULT_MAX_BEDS = 0
DEFAULT_MONITOR_ID = "manchester-2bed-rent"
DEFAULT_EVENT_TYPES = "new,price_drop,removed"
DEFAULT_MIN_PRICE_DROP_PCT = 5.0
DEFAULT_FIRST_RUN_MODE = "seedOnly"
VALID_EVENT_TYPES = ("new", "price_drop", "price_increase", "removed")
VALID_LISTING_TYPES = ("rent", "sale")
VALID_SORT_OPTIONS = ("newest", "price_asc", "price_desc")
VALID_FIRST_RUN_MODES = ("emitAll", "seedOnly")
MAX_LOCATIONS = 20
MAX_SEARCH_URLS = 20
MAX_LISTINGS_LIMIT = 2000
MAX_PRICE = 100_000_000
MAX_BEDS = 10
MAX_MONITOR_ID = 80
EVENT_PRIORITY = {"price_drop": 0, "new": 1, "price_increase": 2, "removed": 3}
EVENT_PLURALS = {
    "price_drop": ("price drop", "price drops"),
    "new": ("new", "new"),
    "price_increase": ("price increase", "price increases"),
    "removed": ("removed", "removed"),
}
CURRENCY_SYMBOLS = {"GBP": "£", "USD": "$", "EUR": "€"}


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be a number, got {raw!r}") from exc


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    lowered = raw.strip().lower()
    if lowered in ("true", "1", "yes"):
        return True
    if lowered in ("false", "0", "no"):
        return False
    raise SystemExit(f"{name} must be true or false, got {raw!r}")


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def to_int_or_none(value: object) -> int | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return int(number)


def to_num_or_none(value: object) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def to_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return clean(value).lower() in ("true", "1", "yes")


def as_list(value: object) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in (clean(entry) for entry in value) if item]


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def _parse_int(value: object, label: str, lo: int, hi: int, default: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer between {lo} and {hi}")
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer between {lo} and {hi}") from exc
    if not lo <= number <= hi:
        raise ValueError(f"{label} must be an integer between {lo} and {hi}")
    return number


def _parse_float(value: object, label: str, lo: float, hi: float, default: float) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number between {lo} and {hi}")
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number between {lo} and {hi}") from exc
    if not math.isfinite(number) or not lo <= number <= hi:
        raise ValueError(f"{label} must be a number between {lo} and {hi}")
    return number


def _parse_bool(value: object, label: str, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or clean(value) == "":
        return default
    lowered = clean(value).lower()
    if lowered in ("true", "1", "yes"):
        return True
    if lowered in ("false", "0", "no"):
        return False
    raise ValueError(f"{label} must be true or false")


def parse_event_types(value: object) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item).lower() for item in value if clean(item)]
    elif isinstance(value, str):
        parts = [part.lower() for part in re.split(r"[\s,;]+", value) if part.strip()]
    else:
        raise ValueError("eventTypes must be a comma-separated string or a list")
    if not parts:
        raise ValueError("at least one event type is required")
    for part in parts:
        if part not in VALID_EVENT_TYPES:
            raise ValueError(f"unknown event type: {part}")
    wanted = set(parts)
    return [event for event in VALID_EVENT_TYPES if event in wanted]


def build_input(
    *,
    locations: object = DEFAULT_LOCATIONS,
    search_urls: object = DEFAULT_SEARCH_URLS,
    listing_type: object = DEFAULT_LISTING_TYPE,
    max_listings: object = DEFAULT_MAX_LISTINGS,
    min_price: object = DEFAULT_MIN_PRICE,
    max_price: object = DEFAULT_MAX_PRICE,
    min_beds: object = DEFAULT_MIN_BEDS,
    max_beds: object = DEFAULT_MAX_BEDS,
    monitor_id: object = DEFAULT_MONITOR_ID,
    event_types: object = DEFAULT_EVENT_TYPES,
    min_price_drop_pct: object = DEFAULT_MIN_PRICE_DROP_PCT,
    track_removed: object = True,
    first_run_mode: object = DEFAULT_FIRST_RUN_MODE,
    sort_by: object = "newest",
) -> dict:
    if isinstance(locations, (list, tuple)):
        raw_locations = [clean(item) for item in locations if clean(item)]
    elif isinstance(locations, str):
        raw_locations = [part.strip() for part in re.split(r"[\n,;]", locations) if part.strip()]
    else:
        raise ValueError("locations must be a string or a list")
    locs = _dedupe(raw_locations)
    if len(locs) > MAX_LOCATIONS:
        raise ValueError(f"at most {MAX_LOCATIONS} locations per run")

    if isinstance(search_urls, (list, tuple)):
        raw_urls = [clean(item) for item in search_urls if clean(item)]
    elif isinstance(search_urls, str):
        raw_urls = [part.strip() for part in re.split(r"[\n;]", search_urls) if part.strip()]
    else:
        raise ValueError("searchUrls must be a string or a list")
    urls = _dedupe(raw_urls)
    if len(urls) > MAX_SEARCH_URLS:
        raise ValueError(f"at most {MAX_SEARCH_URLS} search URLs per run")
    for url in urls:
        if not re.match(r"^https?://", url, re.IGNORECASE) or "rightmove.co.uk" not in url.lower():
            raise ValueError(f"searchUrls must be rightmove.co.uk URLs, got: {url}")
    if not locs and not urls:
        raise ValueError("at least one location or search URL is required")

    ltype = clean(listing_type or DEFAULT_LISTING_TYPE).lower()
    if ltype not in VALID_LISTING_TYPES:
        raise ValueError("listingType must be rent or sale")
    sort_value = clean(sort_by or "newest").lower()
    if sort_value not in VALID_SORT_OPTIONS:
        raise ValueError("sortBy must be newest, price_asc or price_desc")

    limit = _parse_int(max_listings, "maxListings", 1, MAX_LISTINGS_LIMIT, DEFAULT_MAX_LISTINGS)
    min_p = _parse_int(min_price, "minPrice", 0, MAX_PRICE, DEFAULT_MIN_PRICE)
    max_p = _parse_int(max_price, "maxPrice", 0, MAX_PRICE, DEFAULT_MAX_PRICE)
    min_b = _parse_int(min_beds, "minBeds", 0, MAX_BEDS, DEFAULT_MIN_BEDS)
    max_b = _parse_int(max_beds, "maxBeds", 0, MAX_BEDS, DEFAULT_MAX_BEDS)
    if max_p > 0 and max_p < min_p:
        raise ValueError("maxPrice must be 0 or greater than or equal to minPrice")
    if max_b > 0 and max_b < min_b:
        raise ValueError("maxBeds must be 0 or greater than or equal to minBeds")

    mid = clean(monitor_id)
    if len(mid) > MAX_MONITOR_ID:
        raise ValueError(f"monitorId must be {MAX_MONITOR_ID} characters or fewer")

    events = parse_event_types(event_types)
    drop_pct = _parse_float(min_price_drop_pct, "minPriceDropPct", 0.0, 99.0, DEFAULT_MIN_PRICE_DROP_PCT)
    removed = _parse_bool(track_removed, "trackRemoved", True)
    raw_first = clean(first_run_mode or DEFAULT_FIRST_RUN_MODE)
    first_mode = {
        "emital": "emitAll",
        "seedonly": "seedOnly",
    }.get(raw_first.lower(), raw_first)
    if first_mode not in VALID_FIRST_RUN_MODES:
        raise ValueError("firstRunMode must be emitAll or seedOnly")

    actor_input = {
        "locations": locs,
        "searchUrls": urls,
        "listingType": ltype,
        "sortBy": sort_value,
        "maxListings": limit,
        "minPrice": min_p,
        "maxPrice": max_p,
        "minBeds": min_b,
        "maxBeds": max_b,
        "monitorId": mid,
        "onlyChanges": True,
        "firstRunMode": first_mode,
        "eventTypes": events,
        "minPriceDropPct": drop_pct,
        "trackRemoved": removed,
    }
    return {
        "actor_input": actor_input,
        "monitor_id": mid,
        "listing_type": ltype,
        "event_types": events,
    }


def normalize_listing(row: dict) -> dict:
    event_type = clean(row.get("event_type")).lower() or "new"
    return {
        "listing_id": clean(row.get("listing_id")),
        "event_type": event_type,
        "address": clean(row.get("address")),
        "price": to_num_or_none(row.get("price")),
        "previous_price": to_num_or_none(row.get("previous_price")),
        "price_change": to_num_or_none(row.get("price_change")),
        "price_change_pct": to_num_or_none(row.get("price_change_pct")),
        "price_currency": clean(row.get("price_currency")) or "GBP",
        "price_display": clean(row.get("price_display")),
        "price_display_secondary": clean(row.get("price_display_secondary")),
        "price_frequency": clean(row.get("price_frequency")),
        "price_qualifier": clean(row.get("price_qualifier")),
        "beds": to_int_or_none(row.get("beds")),
        "baths": to_int_or_none(row.get("baths")),
        "property_type": clean(row.get("property_type")),
        "availability": clean(row.get("availability")),
        "let_available_date": clean(row.get("let_available_date")),
        "days_on_market": to_int_or_none(row.get("days_on_market")),
        "first_visible_date": clean(row.get("first_visible_date")),
        "listing_update_reason": clean(row.get("listing_update_reason")),
        "listing_update_date": clean(row.get("listing_update_date")),
        "added_or_reduced": clean(row.get("added_or_reduced")),
        "url": clean(row.get("url")),
        "agent": clean(row.get("agent")),
        "agent_phone": clean(row.get("agent_phone")),
        "latitude": to_num_or_none(row.get("latitude")),
        "longitude": to_num_or_none(row.get("longitude")),
        "image": clean(row.get("image")),
        "num_images": to_int_or_none(row.get("num_images")),
        "listing_type": clean(row.get("listing_type")),
        "search_location": clean(row.get("search_location")),
        "changed_fields": as_list(row.get("changed_fields")),
        "first_seen_at": clean(row.get("first_seen_at")),
        "last_seen_at": clean(row.get("last_seen_at")),
        "detected_at": clean(row.get("detected_at")),
        "monitor_id": clean(row.get("monitor_id")),
        "source": clean(row.get("source")) or SOURCE_NAME,
    }


def change_sort_key(row: dict) -> tuple:
    event = row.get("event_type") or "new"
    priority = EVENT_PRIORITY.get(event, 9)
    pct = row.get("price_change_pct") if event == "price_drop" else None
    pct_value = float(pct) if isinstance(pct, (int, float)) else 0.0
    price = row.get("price")
    price_value = float(price) if isinstance(price, (int, float)) else float("inf")
    return (
        priority,
        pct_value,
        price_value,
        clean(row.get("address")).lower(),
        clean(row.get("listing_id")),
    )


def parse_listings(response: object) -> list[dict]:
    """Accept the dataset JSON array, a single item, a wrapped items or data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        listing = normalize_listing(row)
        if listing["event_type"] not in EVENT_PRIORITY:
            continue
        if not listing["listing_id"] and not listing["url"]:
            continue
        key = listing["listing_id"] or listing["url"]
        if key in seen:
            continue
        seen.add(key)
        out.append(listing)
    out.sort(key=change_sort_key)
    return out


def format_money(currency: str, value: object, frequency: str = "") -> str:
    if value is None:
        return "?"
    code = (currency or "GBP").upper()
    symbol = CURRENCY_SYMBOLS.get(code, code + " ")
    number = float(value)
    if number.is_integer():
        text = f"{int(number):,}"
    else:
        text = f"{number:,.2f}"
    freq = (frequency or "").lower()
    suffix = " pcm" if freq == "monthly" else (" pw" if freq == "weekly" else "")
    return f"{symbol}{text}{suffix}"


def _listing_label(changes: list[dict], listing_type: str | None = None) -> str:
    if listing_type:
        candidate = clean(listing_type).lower()
        if candidate in VALID_LISTING_TYPES:
            return candidate
    if changes:
        candidate = clean(changes[0].get("listing_type")).lower()
        if candidate in VALID_LISTING_TYPES:
            return candidate
    return "rent"


def format_subject(changes: list[dict], *, listing_type: str | None = None) -> str:
    label = _listing_label(changes, listing_type)
    if not changes:
        return f"Rightmove {label} watch: no changes"
    counts = {event: 0 for event in VALID_EVENT_TYPES}
    for row in changes:
        event = row.get("event_type")
        if event in counts:
            counts[event] += 1
    parts: list[str] = []
    for event in ("price_drop", "new", "price_increase", "removed"):
        count = counts[event]
        if not count:
            continue
        singular, plural = EVENT_PLURALS[event]
        parts.append(f"{count} {singular if count == 1 else plural}")
    return f"Rightmove {label} watch: " + ", ".join(parts)


def _event_line(row: dict) -> str:
    event = row.get("event_type") or "new"
    currency = row.get("price_currency") or "GBP"
    frequency = row.get("price_frequency") or ""
    if event in ("price_drop", "price_increase"):
        previous = format_money(currency, row.get("previous_price"), frequency)
        current = format_money(currency, row.get("price"), frequency)
        extras: list[str] = []
        change = row.get("price_change")
        if isinstance(change, (int, float)):
            sign = "-" if change < 0 else "+"
            extras.append(f"{sign}{format_money(currency, abs(change))}")
        pct = row.get("price_change_pct")
        if isinstance(pct, (int, float)):
            extras.append(f"{pct:+.2f}%")
        status = f"{event}: {previous} -> {current}"
        if extras:
            status += " (" + ", ".join(extras) + ")"
        return status
    if event == "removed":
        last = row.get("previous_price")
        if last is None:
            last = row.get("price")
        return f"removed: last price {format_money(currency, last, frequency)}"
    return f"new: {format_money(currency, row.get('price'), frequency)}"


def format_digest(changes: list[dict], *, listing_type: str | None = None) -> str:
    subject = format_subject(changes, listing_type=listing_type)
    if not changes:
        return subject
    blocks: list[str] = []
    for index, row in enumerate(changes, start=1):
        title = row.get("address") or f"Listing {row.get('listing_id') or 'unknown'}"
        lines = [f"{index}. {title} ({_event_line(row)})"]
        meta: list[str] = []
        if row.get("property_type"):
            meta.append(str(row["property_type"]))
        if row.get("beds") is not None:
            meta.append(f"{row['beds']} bed")
        if row.get("baths") is not None:
            meta.append(f"{row['baths']} bath")
        if row.get("availability"):
            meta.append(str(row["availability"]))
        if row.get("days_on_market") is not None:
            meta.append(f"{row['days_on_market']} days on market")
        if row.get("agent"):
            meta.append(f"agent {row['agent']}")
        if row.get("search_location"):
            meta.append(str(row["search_location"]))
        if meta:
            lines.append(" | ".join(meta))
        changed = [field for field in as_list(row.get("changed_fields")) if field != "price"]
        if changed:
            lines.append("changed: " + ", ".join(changed))
        if row.get("url"):
            lines.append(str(row["url"]))
        blocks.append("\n".join(lines))
    return subject + "\n\n" + "\n\n".join(blocks) + f"\n\nPowered by {ACTOR_URL}"


def request_listings(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "rightmove-price-monitor-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<RIGHTMOVE_EOF\n{value}\nRIGHTMOVE_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the Rightmove Rent & Price Change Monitor Actor and save change alerts."
    )
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("RIGHTMOVE_APIFY_TOKEN"))
    parser.add_argument("--locations", default=os.environ.get("RIGHTMOVE_LOCATIONS", DEFAULT_LOCATIONS))
    parser.add_argument("--search-urls", default=os.environ.get("RIGHTMOVE_SEARCH_URLS", DEFAULT_SEARCH_URLS))
    parser.add_argument("--listing-type", default=os.environ.get("RIGHTMOVE_LISTING_TYPE", DEFAULT_LISTING_TYPE))
    parser.add_argument("--max-listings", type=int, default=env_int("RIGHTMOVE_MAX_LISTINGS", DEFAULT_MAX_LISTINGS))
    parser.add_argument("--min-price", type=int, default=env_int("RIGHTMOVE_MIN_PRICE", DEFAULT_MIN_PRICE))
    parser.add_argument("--max-price", type=int, default=env_int("RIGHTMOVE_MAX_PRICE", DEFAULT_MAX_PRICE))
    parser.add_argument("--min-beds", type=int, default=env_int("RIGHTMOVE_MIN_BEDS", DEFAULT_MIN_BEDS))
    parser.add_argument("--max-beds", type=int, default=env_int("RIGHTMOVE_MAX_BEDS", DEFAULT_MAX_BEDS))
    parser.add_argument("--monitor-id", default=os.environ.get("RIGHTMOVE_MONITOR_ID", DEFAULT_MONITOR_ID))
    parser.add_argument("--event-types", default=os.environ.get("RIGHTMOVE_EVENT_TYPES", DEFAULT_EVENT_TYPES))
    parser.add_argument(
        "--min-price-drop-pct",
        type=float,
        default=env_float("RIGHTMOVE_MIN_PRICE_DROP_PCT", DEFAULT_MIN_PRICE_DROP_PCT),
    )
    parser.add_argument("--track-removed", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--first-run-mode", default=os.environ.get("RIGHTMOVE_FIRST_RUN_MODE", DEFAULT_FIRST_RUN_MODE))
    parser.add_argument("--output", default=os.environ.get("RIGHTMOVE_OUTPUT_PATH", "rightmove-listings.json"))
    parser.add_argument("--digest-output", default=os.environ.get("RIGHTMOVE_DIGEST_PATH", ""))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("RIGHTMOVE_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and exit without a request")
    args = parser.parse_args(argv)

    track_removed = args.track_removed
    if track_removed is None:
        track_removed = env_bool("RIGHTMOVE_TRACK_REMOVED", True)

    try:
        payload = build_input(
            locations=args.locations,
            search_urls=args.search_urls,
            listing_type=args.listing_type,
            max_listings=args.max_listings,
            min_price=args.min_price,
            max_price=args.max_price,
            min_beds=args.min_beds,
            max_beds=args.max_beds,
            monitor_id=args.monitor_id,
            event_types=args.event_types,
            min_price_drop_pct=args.min_price_drop_pct,
            track_removed=track_removed,
            first_run_mode=args.first_run_mode,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(
            json.dumps(
                {
                    "endpoint": args.endpoint,
                    "actor_input": payload["actor_input"],
                    "monitor_id": payload["monitor_id"],
                    "listing_type": payload["listing_type"],
                },
                indent=2,
            )
        )
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_listings(args.endpoint, payload["actor_input"], args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    changes = parse_listings(response)
    listing_type = payload["listing_type"]
    digest = format_digest(changes, listing_type=listing_type)
    subject = format_subject(changes, listing_type=listing_type)
    counts = {event: 0 for event in VALID_EVENT_TYPES}
    for row in changes:
        event = row.get("event_type")
        if event in counts:
            counts[event] += 1

    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(changes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.digest_output:
        digest_path = pathlib.Path(args.digest_output)
        if digest_path.parent and not digest_path.parent.exists():
            digest_path.parent.mkdir(parents=True, exist_ok=True)
        digest_path.write_text(digest + "\n", encoding="utf-8")

    print(digest)
    print(f"\nSaved {len(changes)} change rows to {output_path}")
    if args.github_output:
        outputs = {
            "count": str(len(changes)),
            "price_drop_count": str(counts["price_drop"]),
            "new_count": str(counts["new"]),
            "price_increase_count": str(counts["price_increase"]),
            "removed_count": str(counts["removed"]),
            "subject": subject,
            "digest": digest,
            "output_path": str(output_path),
        }
        if args.digest_output:
            outputs["digest_path"] = str(args.digest_output)
        write_github_output(args.github_output, outputs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
