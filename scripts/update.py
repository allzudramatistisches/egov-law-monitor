#!/usr/bin/env python3
"""Fetch e-Gov Law API v1 daily update lists and write data/updates.json."""
import datetime as dt
import json
import os
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

BASE="https://laws.e-gov.go.jp/api/1/updatelawlists/"
OUT=Path("data/updates.json")
TODAY=dt.date.today()
START=TODAY-dt.timedelta(days=29)
items={}
for offset in range((TODAY-START).days+1):
    day=START+dt.timedelta(days=offset)
    url=BASE+day.strftime("%Y%m%d")
    req=urllib.request.Request(url,headers={"User-Agent":"egov-law-monitor/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=40) as response:
            root=ET.fromstring(response.read())
        code=root.findtext("./Result/Code")
        if code!="0":
            print("API returned nonzero code:",day,code,root.findtext("./Result/Message"))
            continue
        for node in root.findall(".//LawNameListInfo"):
            def val(tag):
                el=node.find(tag)
                return (el.text or "").strip() if el is not None else ""
            law_id=val("LawId")
            record={
                "update_date":day.strftime("%Y%m%d"),
                "law_type":val("LawTypeName"),
                "law_no":val("LawNo"),
                "law_name":val("LawName"),
                "law_name_kana":val("LawNameKana"),
                "old_law_name":val("OldLawName"),
                "promulgation_date":val("PromulgationDate"),
                "amend_name":val("AmendName"),
                "amend_no":val("AmendNo"),
                "amend_promulgation_date":val("AmendPromulgationDate"),
                "enforcement_date":val("EnforcementDate"),
                "enforcement_comment":val("EnforcementComment"),
                "law_id":law_id,
                "law_url":val("LawUrl"),
                "enforcement_flag":val("EnforcementFlg"),
                "auth_flag":val("AuthFlg"),
            }
            key=(record["update_date"],law_id or record["law_no"]+record["law_name"])
            items[key]=record
        print("Fetched",day)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            # e-Gov returns 404 when no update record exists for the requested date.
            print("No update record", day)
            continue
        print("Fetch failed",day,repr(exc))
        raise
    except Exception as exc:
        print("Fetch failed",day,repr(exc))
        raise
OUT.parent.mkdir(parents=True,exist_ok=True)
payload={
 "fetched_at":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
 "source":"e-Gov 法令API Version 1 更新法令一覧取得API",
 "range_start":START.strftime("%Y-%m-%d"),
 "range_end":TODAY.strftime("%Y-%m-%d"),
 "items":sorted(items.values(),key=lambda x:(x["update_date"],x["law_name"]),reverse=True)
}
OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Wrote",len(payload["items"]),"update records to",OUT)
# Build a complete catalogue from e-Gov API v2. The API returns paginated
# law records; the full text remains fetched on demand by the browser.
import urllib.parse

API2="https://laws.e-gov.go.jp/api/2/laws"
catalog=[]
offset=0
limit=100
total_count=None
type_names={
 "Constitution":"憲法","Act":"法律","CabinetOrder":"政令",
 "ImperialOrder":"勅令","MinisterialOrdinance":"府省令",
 "Rule":"規則","Misc":"その他"
}
while True:
    query=urllib.parse.urlencode({"limit":limit,"offset":offset,"response_format":"json"})
    req=urllib.request.Request(API2+"?"+query,headers={
        "User-Agent":"egov-law-monitor/1.0",
        "Accept":"application/json"
    })
    with urllib.request.urlopen(req,timeout=60) as response:
        data=json.loads(response.read().decode("utf-8"))
    if total_count is None:
        total_count=int(data.get("total_count",0))
        print("e-Gov catalogue total:",total_count)
    batch=data.get("laws") or []
    if not batch:
        break
    for entry in batch:
        li=entry.get("law_info") or {}
        ri=entry.get("current_revision_info") or entry.get("revision_info") or {}
        law_id=li.get("law_id") or ""
        status=ri.get("current_revision_status") or ""
        catalog.append({
            "law_id":law_id,
            "law_name":ri.get("law_title") or li.get("law_title") or "",
            "law_no":li.get("law_num") or "",
            "law_type":type_names.get(li.get("law_type") or "",li.get("law_type") or "種別不明"),
            "promulgation_date":li.get("promulgation_date") or "",
            "enforcement_date":ri.get("amendment_enforcement_date") or "",
            "enforcement_status":status,
            "repeal_status":ri.get("repeal_status") or "",
            "law_url":"https://laws.e-gov.go.jp/law/"+law_id if law_id else ""
        })
    print("Fetched catalogue:",len(catalog),"/",total_count)
    next_offset=data.get("next_offset")
    if next_offset is None:
        break
    offset=int(next_offset)
catalog.sort(key=lambda x:(x["law_type"],x["law_no"],x["law_name"]))
Path("data/laws.json").write_text(json.dumps({
    "fetched_at":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    "source":"e-Gov法令API Version 2 /laws",
    "total_count":total_count,
    "count":len(catalog),
    "items":catalog
},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Wrote complete catalogue:",len(catalog),"records")

