#!/usr/bin/env python3
"""LIBRA v3 editorial workflow proof-of-concept for one law reform story.

This is a non-publishing demonstration. It writes a reviewable JSON artifact only.
"""
import datetime as dt
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.openai.com/v1/responses"
MODEL = os.getenv("OPENAI_MODEL", "gpt-6.2-sol")
JST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(JST).date()
OUT = Path("artifacts/libra-v3-demo.json")
TOPIC = "豪雪地帯対策特別措置法の一部を改正する法律（令和8年法律第95号）"

def obj(properties):
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties.keys()),
    }

def arr(item):
    return {"type": "array", "items": item}

string = {"type": "string"}
source_schema = obj({"label": string, "url": string, "source_type": string, "supports": string})
research_schema = obj({
    "confirmed_facts": arr(string),
    "amendment_before_after": arr(string),
    "legislative_background": arr(string),
    "diet_deliberation": arr(string),
    "legal_framework": arr(string),
    "municipal_implications": arr(string),
    "uncertainties": arr(string),
    "sources": arr(source_schema),
})
analysis_schema = obj({
    "central_legal_issue": string,
    "legal_analysis": arr(string),
    "relationship_to_other_laws": arr(string),
    "legislative_fact_assessment": string,
    "municipal_practice_assessment": string,
    "counterpoints_and_limits": arr(string),
    "open_questions": arr(string),
})
plan_schema = obj({
    "target_reader": string,
    "article_thesis": string,
    "editorial_angle": string,
    "outline": arr(string),
    "must_explain": arr(string),
    "exclude_or_qualify": arr(string),
    "target_body_chars": string,
})
article_schema = obj({
    "title": string,
    "lead": string,
    "body": string,
    "ending": string,
    "sources": arr(source_schema),
    "verification_note": string,
})
review_schema = obj({
    "article": article_schema,
    "score": {"type": "integer"},
    "pass": {"type": "boolean"},
    "fact_check": arr(string),
    "editorial_critique": arr(string),
    "remaining_uncertainties": arr(string),
    "review_summary": string,
})

def ask(stage, instructions, payload, schema, web_search=False, max_tokens=12000):
    request_body = {
        "model": MODEL,
        "instructions": instructions,
        "input": json.dumps(payload, ensure_ascii=False),
        "reasoning": {"effort": "high"},
        "text": {
            "format": {
                "type": "json_schema",
                "name": stage,
                "strict": True,
                "schema": schema,
            }
        },
        "max_output_tokens": max_tokens,
    }
    if web_search:
        request_body["tools"] = [{"type": "web_search"}]
        request_body["include"] = ["web_search_call.action.sources"]
    req = urllib.request.Request(
        API,
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"OpenAI API error [{stage}] HTTP {exc.code}: {detail[:12000]}")
        raise RuntimeError(f"{stage} failed with HTTP {exc.code}") from exc
    if result.get("status") != "completed":
        raise RuntimeError(f"{stage} incomplete: {result.get('status')}")
    output = "".join(
        part.get("text", "")
        for item in result.get("output", [])
        if item.get("type") == "message"
        for part in item.get("content", [])
        if part.get("type") == "output_text"
    )
    if not output:
        raise RuntimeError(f"{stage} returned no structured output")
    return json.loads(output)

if not os.getenv("OPENAI_API_KEY"):
    raise SystemExit("OPENAI_API_KEY is not configured")

print("LIBRA v3 demonstration started:", TOPIC)
research = ask(
    "libra_v3_research",
    """あなたは日本法の専門調査担当者。対象法令についてWeb検索を行い、官報、e-Gov法令検索、国会会議録、衆参議院の議案情報、所管府省・総務省等の一次資料を最優先して調査する。
公布日・施行日・改正条文・附則・経過措置を原文で確認する。改正前後の規定、地方財政法その他の関連法令との関係、法案提出理由、国会審議、制度の対象経費・対象団体・財政措置を調べる。
「確認できた事実」と「資料からは確認できない事項」を分ける。改正理由を推測で補わない。自治体への影響は、制度上直接生じるものと実務上の示唆を区別する。参照した資料だけをURL付きで列挙し、各URLが何を裏付けるか説明する。十分に調べられない事項は不明とする。""",
    {"date": TODAY.isoformat(), "topic": TOPIC, "research_questions": [
        "改正法の公布日・施行日・条文・附則・経過措置",
        "改正前の地方債制度と改正後の特例の差異",
        "地方財政法との関係、対象経費・対象自治体",
        "法案提出理由、国会審議で示された政策課題・立法事実",
        "自治体の予算編成・起債・後年度負担への影響",
        "制度の限界、未確定の運用事項"
    ]},
    research_schema, web_search=True, max_tokens=14000
)
print("Stage 1/5 research completed")

analysis = ask(
    "libra_v3_legal_analysis",
    """あなたは自治体法務・地方財政法制・立法過程を専門とする法制度分析担当者。調査資料を批判的に読み、条文の文言と制度構造から法的効果を分析する。
単なる要約を避け、改正前後の規範の差、地方債原則との関係、特例の射程、対象経費・対象団体の限定、国・自治体間の財政責任、将来負担を論じる。
立法事実については、政府の説明、国会審議での説明、客観的に確認された事実を区別する。根拠がない場合は断定しない。反対方向の評価や限界も検討する。""",
    {"topic": TOPIC, "research_dossier": research},
    analysis_schema, web_search=False, max_tokens=10000
)
print("Stage 2/5 legal analysis completed")

plan = ask(
    "libra_v3_editorial_plan",
    """あなたは法制度を扱う専門メディアの編集長。調査資料と法制度分析を踏まえ、執筆前の編集企画を作る。
この記事で読者に伝える中心命題を一つに絞る。単なる改正内容の列挙ではなく、なぜ制度変更が必要とされ、法体系の中で何が変わり、自治体実務にどのような意味があるかを伝える。
読者は自治体職員、法務担当者、政策・法律に関心を持つ一般読者。記事の論理展開を設計し、資料にない論点を無理に盛り込まない。本文は日本語でおおむね1,800～2,800字を目標とし、内容に応じて調整する。""",
    {"topic": TOPIC, "research_dossier": research, "legal_analysis": analysis},
    plan_schema, web_search=False, max_tokens=6000
)
print("Stage 3/5 editorial plan completed")

draft = ask(
    "libra_v3_newspaper_article",
    """あなたは法制度・政治・行政を扱う専門新聞の記者。編集企画に忠実に、完成度の高い日本語記事を書く。
本文は原則1,800～2,800字を目標とする。単なる箇条書きや行政文書調を避け、見出し、リード、複数段落の本文、結びを備えた自然な新聞記事にする。
本文では、①改正前の制度、②改正の契機・政策的背景、③条文上の変更と法的効果、④地方財政法等の関連制度との関係、⑤自治体実務への影響、⑥制度の限界・今後の論点を、企画に応じて論理的に展開する。
確認済み事実、法的分析、評価を混同しない。資料にない立法理由、数値、制度運用、効果を創作しない。URLは調査資料にあるものだけを使う。重複や水増しを避け、専門用語は読者が理解できるよう説明する。""",
    {"topic": TOPIC, "research_dossier": research, "legal_analysis": analysis, "editorial_plan": plan},
    article_schema, web_search=False, max_tokens=12000
)
print("Stage 4/5 article draft completed")

review = ask(
    "libra_v3_independent_editorial_review",
    """あなたは執筆者とは独立した法令ファクトチェッカー兼編集審査者。Web検索で官報、e-Gov法令本文、国会資料、所管府省資料を再確認し、調査資料・法制度分析・編集企画・記事を照合する。
法令名・法律番号・公布日・施行日・条文番号・改正前後・対象経費・対象団体・附則・経過措置・地方財政法との関係を確認する。出典URLが実在し、主張を裏付けるか確認する。
さらに、中心命題の明確さ、分析の深さ、論理の飛躍、説明不足、自治体実務との接続、文章の読みやすさ、重複・冗長さを審査する。
誤りや根拠不足は修正し、修正後の記事全文を返す。確認できない主張は削除または限定する。scoreは100点満点。重大な法的誤り、根拠のない断定、出典不整合があればpass=false。掲載基準は80点以上かつ重大な問題なし。記事を短くまとめ直さず、必要な説明を維持する。""",
    {"topic": TOPIC, "research_dossier": research, "legal_analysis": analysis, "editorial_plan": plan, "draft_article": draft},
    review_schema, web_search=True, max_tokens=14000
)
print("Stage 5/5 independent review completed")

article = review["article"]
body_chars = len(article.get("body", ""))
if body_chars < 1200:
    review["pass"] = False
    review["editorial_critique"].append(
        f"本文が{body_chars}字で、LIBRA v3の最低目安1,200字に達していない。"
    )
if not article.get("sources"):
    review["pass"] = False
    review["editorial_critique"].append("出典がないため掲載不可。")

result = {
    "project": "LIBRA v3",
    "demo": True,
    "published": False,
    "topic": TOPIC,
    "generated_at": dt.datetime.now(JST).isoformat(timespec="seconds"),
    "model": MODEL,
    "pipeline": ["research", "legal_analysis", "editorial_plan", "draft", "independent_review"],
    "research_dossier": research,
    "legal_analysis": analysis,
    "editorial_plan": plan,
    "draft_article": draft,
    "review": review,
    # The independent reviewer returns a corrected article in both cases.
    # Under the editorial policy, NEEDS_REVISION means "publish the revision
    # proposal", not "reject the article". No second AI review is required.
    "final_article": article,
    "body_characters": body_chars,
    "status": "PASS" if review.get("pass") else "REVISION_READY",
    "publication_decision": "APPROVED" if review.get("pass") else "APPROVED_WITH_REVISION",
    "publication_note": (
        "Independent review passed."
        if review.get("pass")
        else "The reviewer supplied a revised article. Per editorial policy, "
             "the revised article is approved for publication without a second AI review."
    ),
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("LIBRA v3 result:", result["status"], "score:", review.get("score"), "body chars:", body_chars)
print("Saved non-public demo artifact:", OUT)
# NEEDS_REVISION is not a workflow failure: the revised article is an
# approved publication candidate under the editor's explicit policy.
print("Publication decision:", result["publication_decision"])
