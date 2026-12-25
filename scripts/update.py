#!/usr/bin/env python3
"""Fetch e-Gov Law API v1 daily update lists and refresh the v2 law catalogue."""
import datetime as dt
import json
import os
import time
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://laws.e-gov.go.jp/api/1/updatelawlists/"
OUT = Path("data/updates.json")
JST = ZoneInfo("Asia/Tokyo")
NOW_JST = dt.datetime.now(JST)
TODAY = NOW_JST.date()
RANGE_DAYS = 30
START = TODAY - dt.timedelta(days=RANGE_DAYS - 1)
items = {}
for offset in range((TODAY - START).days + 1):
    day = START + dt.timedelta(days=offset)
    url = BASE + day.strftime("%Y%m%d")
    req = urllib.request.Request(url, headers={"User-Agent": "egov-law-monitor/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=40) as response:
            root = ET.fromstring(response.read())
        code = root.findtext("./Result/Code")
        if code != "0":
            raise RuntimeError(
                f"e-Gov API returned nonzero code for {day}: "
                f"{code} {root.findtext('./Result/Message')}"
            )
        for node in root.findall(".//LawNameListInfo"):
            def val(tag):
                el = node.find(tag)
                return (el.text or "").strip() if el is not None else ""

            law_id = val("LawId")
            record = {
                "update_date": day.strftime("%Y%m%d"),
                "law_type": val("LawTypeName"),
                "law_no": val("LawNo"),
                "law_name": val("LawName"),
                "law_name_kana": val("LawNameKana"),
                "old_law_name": val("OldLawName"),
                "promulgation_date": val("PromulgationDate"),
                "amend_name": val("AmendName"),
                "amend_no": val("AmendNo"),
                "amend_promulgation_date": val("AmendPromulgationDate"),
                "enforcement_date": val("EnforcementDate"),
                "enforcement_comment": val("EnforcementComment"),
                "law_id": law_id,
                "law_url": val("LawUrl"),
                "enforcement_flag": val("EnforcementFlg"),
                "auth_flag": val("AuthFlg"),
            }
            key = (record["update_date"], law_id or record["law_no"] + record["law_name"])
            items[key] = record
        print("Fetched", day)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print("No update record", day)
            continue
        print("Fetch failed", day, repr(exc))
        raise
    except Exception as exc:
        print("Fetch failed", day, repr(exc))
        raise

OUT.parent.mkdir(parents=True, exist_ok=True)
payload = {
    "fetched_at": NOW_JST.isoformat(timespec="seconds"),
    "timezone": "Asia/Tokyo",
    "range_days": RANGE_DAYS,
    "source": "e-Gov 法令API Version 1 更新法令一覧取得API",
    "range_start": START.strftime("%Y-%m-%d"),
    "range_end": TODAY.strftime("%Y-%m-%d"),
    "items": sorted(items.values(), key=lambda x: (x["update_date"], x["law_name"]), reverse=True),
}
OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Wrote", len(payload["items"]), "update records to", OUT)

# Refresh the complete catalogue from e-Gov API v2. A catalogue failure is
# non-fatal: daily update records above remain usable and an existing catalogue
# is preserved rather than replaced by an incomplete result.
import urllib.parse

API2 = "https://laws.e-gov.go.jp/api/2/laws"
CATALOG_OUT = Path("data/laws.json")
catalog = []
offset = 0
limit = 50
total_count = None
type_names = {
    "Constitution": "憲法",
    "Act": "法律",
    "CabinetOrder": "政令",
    "ImperialOrder": "勅令",
    "MinisterialOrdinance": "府省令",
    "Rule": "規則",
    "Misc": "その他",
}


def fetch_catalogue_page(url, page_offset):
    # e-Gov may intermittently return an empty/non-JSON response while the
    # large catalogue is being paginated. Retry with progressively longer
    # delays instead of abandoning the entire catalogue after three attempts.
    delays = (3, 8, 15, 25, 40, 60)
    last_error = None
    for attempt, delay in enumerate(delays, start=1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "LIBRA-law-monitor/1.1 (catalogue refresh)",
                "Accept": "application/json",
            })
            with urllib.request.urlopen(req, timeout=120) as response:
                body = response.read()
            if not body or not body.strip():
                raise ValueError("e-Gov returned an empty response body")
            return json.loads(body.decode("utf-8"))
        except (TimeoutError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            print(
                f"Catalogue page offset={page_offset} failed "
                f"(attempt {attempt}/{len(delays)}): {exc!r}"
            )
            if attempt < len(delays):
                time.sleep(delay)
    raise RuntimeError(
        f"Could not fetch catalogue page at offset={page_offset} "
        f"after {len(delays)} attempts"
    ) from last_error


try:
    while True:
        query = urllib.parse.urlencode({
            "limit": limit,
            "offset": offset,
            "response_format": "json",
        })
        data = fetch_catalogue_page(API2 + "?" + query, offset)
        if total_count is None:
            total_count = int(data.get("total_count", 0))
            print("e-Gov catalogue total:", total_count)

        batch = data.get("laws") or []
        if not batch:
            if total_count and len(catalog) < total_count:
                raise RuntimeError(
                    f"Catalogue ended early: fetched {len(catalog)} of {total_count}"
                )
            break

        for entry in batch:
            li = entry.get("law_info") or {}
            ri = entry.get("current_revision_info") or entry.get("revision_info") or {}
            law_id = li.get("law_id") or ""
            status = ri.get("current_revision_status") or ""
            catalog.append({
                "law_id": law_id,
                "law_name": ri.get("law_title") or li.get("law_title") or "",
                "law_no": li.get("law_num") or "",
                "law_type": type_names.get(
                    li.get("law_type") or "", li.get("law_type") or "種別不明"
                ),
                "promulgation_date": li.get("promulgation_date") or "",
                "enforcement_date": ri.get("amendment_enforcement_date") or "",
                "enforcement_status": status,
                "repeal_status": ri.get("repeal_status") or "",
                "law_url": "https://laws.e-gov.go.jp/law/" + law_id if law_id else "",
            })

        print("Fetched catalogue:", len(catalog), "/", total_count)
        # Keep a modest gap between requests to reduce transient API failures.
        time.sleep(0.2)
        next_offset = data.get("next_offset")
        if next_offset is None:
            if total_count and len(catalog) < total_count:
                raise RuntimeError(
                    f"Catalogue pagination ended early: fetched {len(catalog)} of {total_count}"
                )
            break
        offset = int(next_offset)

    catalog.sort(key=lambda x: (x["law_type"], x["law_no"], x["law_name"]))
    CATALOG_OUT.write_text(json.dumps({
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "source": "e-Gov法令API Version 2 /laws",
        "total_count": total_count,
        "count": len(catalog),
        "items": catalog,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Wrote complete catalogue:", len(catalog), "records")

except Exception as exc:
    print("WARNING: e-Gov law catalogue refresh failed; preserving existing data/laws.json.")
    print("WARNING:", repr(exc))
    if not CATALOG_OUT.exists():
        raise RuntimeError(
            "No previous data/laws.json exists. Refusing to publish a site "
            "that cannot load the complete law catalogue."
        ) from exc
