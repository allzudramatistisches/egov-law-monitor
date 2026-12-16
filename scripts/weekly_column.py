#!/usr/bin/env python3
"""Generate a weekly AI law-reform digest from e-Gov update metadata and official sources."""
import datetime as dt
import hashlib
import json
import os
import urllib.request
from pathlib import Path

API_URL = "https://api.openai.com/v1/responses"
MODEL = os.getenv("OPENAI_MODEL", "gpt-6.2-sol")
UPDATES = Path("data/updates.json")
OUT = Path("data/columns/index.json")
JST = dt.timezone(dt.timedelta(hours=9))
today = dt.datetime.now(JST).date()
if os.getenv("GITHUB_EVENT_NAME") == "schedule" and os.getenv("GITHUB_EVENT_SCHEDULE") != "0 0 * * 3":
    print("Scheduled run is not the Wednesday 09:00 JST weekly slot; skipping column generation.")
    raise SystemExit(0)
if os.getenv("GITHUB_EVENT_NAME") == "schedule" and today.weekday() != 2:
    print("Weekly column runs on Wednesdays only; skipping.")
    raise SystemExit(0)
if os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch" and os.getenv("FORCE_WEEKLY", "").lower() != "true":
    print("Manual run requested without generate_weekly=true; skipping.")
    raise SystemExit(0)
start = today - dt.timedelta(days=6)

if not os.getenv("OPENAI_API_KEY"):
    raise SystemExit("OPENAI_API_KEY is not configured")

payload = json.loads(UPDATES.read_text(encoding="utf-8"))
candidates = []
for item in payload.get("items", []):
    raw = str(item.get("update_date", ""))
    try:
        day = dt.datetime.strptime(raw, "%Y%m%d").date()
    except ValueError:
        continue
    if not (start <= day <= today):
        continue
    # Prefer records that identify an amending law or promulgation date.
    if not (item.get("amend_name") or item.get("amend_promulgation_date")):
        continue
    candidates.append({
        "update_date": raw,
        "law_type": item.get("law_type", ""),
        "law_no": item.get("law_no", ""),
        "law_name": item.get("law_name", ""),
        "amend_name": item.get("amend_name", ""),
        "amend_no": item.get("amend_no", ""),
        "promulgation_date": item.get("amend_promulgation_date") or item.get("promulgation_date", ""),
        "enforcement_date": item.get("enforcement_date", ""),
        "enforcement_comment": item.get("enforcement_comment", ""),
        "law_id": item.get("law_id", ""),
        "law_url": item.get("law_url") or ("https://laws.e-gov.go.jp/law/" + item.get("law_id", "") if item.get("law_id") else ""),
    })

# One news item per promulgated amending instrument; aggregate affected laws.
groups = {}
for c in candidates:
    key = (c["amend_name"], c["amend_no"]) if (c["amend_name"] or c["amend_no"]) else (c["law_name"], c["law_no"])
    if key not in groups:
        groups[key] = dict(c)
        groups[key]["affected_laws"] = []
    affected = {"law_name": c["law_name"], "law_no": c["law_no"], "law_id": c["law_id"], "law_url": c["law_url"]}
    if affected not in groups[key]["affected_laws"]:
        groups[key]["affected_laws"].append(affected)
candidates = sorted(groups.values(), key=lambda x: (x["promulgation_date"], x["amend_name"]), reverse=True)[:25]

if not candidates:
    print("No substantive-looking update candidates in the last seven days; keeping existing archive.")
    raise SystemExit(0)

schema = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "period": {"type": "string"},
        "editorial_note": {"type": "string"},
        "articles": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string"},
                    "importance": {"type": "string", "enum": ["高", "中"]},
                    "tags": {"type": "array", "items": {"type": "string", "enum": ["地方自治・地方行政","行政手続・行政救済","社会保障・福祉","税・財政","情報・個人情報","公務員・労務","防災・危機管理","こども・教育","環境・都市政策","経済・産業","刑事・司法","その他"]}, "minItems": 1, "uniqueItems": True},
                    "law_name": {"type": "string"},
                    "amendment_name": {"type": "string"},
                    "amendment_url": {"type": "string"},
                    "promulgation_date": {"type": "string"},
                    "enforcement_date": {"type": "string"},
                    "overview": {"type": "string"},
                    "background": {"type": "string"},
                    "legal_effect": {"type": "string"},
                    "local_government_impact": {"type": "string"},
                    "checks": {"type": "array", "items": {"type": "string"}},
                    "fact_status": {"type": "string"},
                    "analysis_caveat": {"type": "string"},
                    "sources": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "label": {"type": "string"},
                                "url": {"type": "string"}
                            },
                            "required": ["label", "url"]
                        }
                    }
                },
                "required": ["title", "importance", "tags", "law_name", "amendment_name", "amendment_url", "promulgation_date", "enforcement_date", "overview", "background", "legal_effect", "local_government_impact", "checks", "fact_status", "analysis_caveat", "sources"]
            }
        }
    },
    "required": ["period", "editorial_note", "articles"]
}

instructions = """あなたは日本法・地方自治体実務を専門とする法令改正ウォッチ編集者です。
入力された候補はe-Gov法令APIの更新情報です。更新情報だけでは実質改正の内容や改正理由を確定できません。
必ずWeb検索で官報、e-Gov法令検索、所管府省、国会の一次資料を優先して確認してください。
一次資料で裏付けられない事項は断定せず「確認できない」と記載してください。
更新日と公布日を混同しないでください。公布日・施行日が空欄なら「API掲載情報では確認できない」としてください。
候補の中から法的・政策的重要性と自治体実務への影響を評価し、重要なものを最大5件選んでください。該当が少なければ無理に5件にしないでください。重要な改正がなければarticlesを空配列にしてください。原則として公布された改正法令1件につきニュース1件とし、同じ改正法令が複数法令を改正する場合も分割せず1件にまとめてください。候補データのaffected_lawsを参照してください。
各記事には次の固定分野タグから1つ以上を選びtagsに設定してください：地方自治・地方行政、行政手続・行政救済、社会保障・福祉、税・財政、情報・個人情報、公務員・労務、防災・危機管理、こども・教育、環境・都市政策、経済・産業、刑事・司法、その他。自由記述タグは禁止し、重要度とは独立して分類してください。各記事では、確認できた事実、改正趣旨（公的資料に記載がある場合のみ）、法的分析、自治体実務への示唆を区別してください。
法令本文を確認できない場合、法的効果を創作せず、その旨を明示してください。
sourcesには実際に参照した一次資料URLのみを記載してください。URLを推測・捏造しないでください。
各記事のamendment_urlには、改正法令そのもののe-Gov法令検索の個別法令ページURLを必ず設定してください。必ずWeb検索で法令名・法令番号を照合し、URLが実在し対象法令と一致することを確認してください。URLは https://laws.e-gov.go.jp/law/ で始まる個別法令ページに限ります。確認できない場合は空文字列にしてください。官報PDFや改正対象法令のURLを代用してはいけません。
出力は日本語。過度に長くせず、自治体職員向けに正確で実務的な文章にしてください。
これはAIによる自動生成記事です。法律相談・個別案件への法的助言ではない旨を踏まえてください。"""

request_body = {
    "model": MODEL,
    "instructions": instructions,
    "input": "対象期間（e-Gov更新日ベース）: " + start.isoformat() + " ～ " + today.isoformat() +
             "\n候補法令データ:\n" + json.dumps(candidates, ensure_ascii=False),
    "tools": [{"type": "web_search"}],
    "include": ["web_search_call.action.sources"],
    "text": {"format": {"type": "json_schema", "name": "weekly_law_digest", "strict": True, "schema": schema}},
    "max_output_tokens": 10000
}
req = urllib.request.Request(
    API_URL,
    data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
    headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"], "Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=180) as response:
    result = json.loads(response.read().decode("utf-8"))

if result.get("status") != "completed":
    raise RuntimeError("OpenAI response did not complete: " + str(result.get("status")))

output_text = ""
for item in result.get("output", []):
    if item.get("type") == "message":
        for part in item.get("content", []):
            if part.get("type") == "output_text":
                output_text += part.get("text", "")
if not output_text:
    raise RuntimeError("OpenAI returned no output_text")

generated = json.loads(output_text)
# Reject malformed article structures and sources without absolute HTTP(S) URLs.
for article in generated.get("articles", []):
    valid_sources = []
    for source in article.get("sources", []):
        url = source.get("url", "")
        if url.startswith("https://") or url.startswith("http://"):
            valid_sources.append(source)
    article["sources"] = valid_sources
    amendment_url = article.get("amendment_url", "")
    if not (isinstance(amendment_url, str) and amendment_url.startswith("https://laws.e-gov.go.jp/law/")):
        amendment_url = ""
    article["amendment_url"] = amendment_url
    basis = article.get("amendment_name") or article.get("amendment_url") or article.get("title", "")
    article["article_id"] = hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]
    article["tags"] = [tag for tag in article.get("tags", []) if tag in ["地方自治・地方行政","行政手続・行政救済","社会保障・福祉","税・財政","情報・個人情報","公務員・労務","防災・危機管理","こども・教育","環境・都市政策","経済・産業","刑事・司法","その他"]] or ["その他"]
    article["ai_generated"] = True
    article["disclaimer"] = "本記事はAIが公的資料等を基に自動生成した参考情報です。法令本文・官報・所管府省の資料を必ず確認してください。"

OUT.parent.mkdir(parents=True, exist_ok=True)
archive = []
if OUT.exists():
    try:
        archive = json.loads(OUT.read_text(encoding="utf-8")).get("issues", [])
    except Exception:
        archive = []
issue = {
    "id": today.isoformat(),
    "period": generated.get("period") or (start.isoformat() + " ～ " + today.isoformat()),
    "generated_at": dt.datetime.now(JST).isoformat(timespec="seconds"),
    "editorial_note": generated.get("editorial_note", ""),
    "articles": generated.get("articles", []),
    "source_candidates": len(candidates),
    "model": MODEL,
}
archive = [x for x in archive if x.get("id") != issue["id"]]
archive.insert(0, issue)
OUT.write_text(json.dumps({"updated_at": issue["generated_at"], "issues": archive[:52]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Published weekly issue", issue["id"], "articles:", len(issue["articles"]))
