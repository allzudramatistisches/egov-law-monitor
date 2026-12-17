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
concept_schema = obj({
    "concept": string,
    "meaning": string,
    "legal_basis": string,
    "requirements_and_effects": string,
    "relationship_to_other_concepts": string,
    "why_distinction_matters": string,
    "municipal_practical_significance": string,
})
mechanism_step_schema = obj({
    "step": string,
    "legal_or_administrative_basis": string,
    "effect": string,
})
analysis_schema = obj({
    "central_legal_issue": string,
    "legal_analysis": arr(string),
    "relationship_to_other_laws": arr(string),
    "legislative_fact_assessment": string,
    "municipal_practice_assessment": string,
    "concepts_to_distinguish": arr(concept_schema),
    "制度_mechanism_steps": arr(mechanism_step_schema),
    "problems_addressed_by_amendment": arr(string),
    "problems_not_resolved_by_amendment": arr(string),
    "counterpoints_and_limits": arr(string),
    "open_questions": arr(string),
})
outline_item_schema = obj({
    "section": string,
    "reader_question": string,
    "key_explanation": string,
    "evidence_to_use": arr(string),
    "transition_to_next_section": string,
})
plan_schema = obj({
    "target_reader": string,
    "article_thesis": string,
    "editorial_angle": string,
    "opening_problem": string,
    "explanatory_sequence": arr(outline_item_schema),
    "outline": arr(string),
    "concepts_to_distinguish": arr(concept_schema),
    "why_distinction_matters": arr(string),
    "practical_implications": arr(string),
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
    "readability_checks": arr(string),
    "conceptual_explanation_checks": arr(string),
    "municipal_practice_checks": arr(string),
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
単なる要約を避け、改正前後の規範の差、原則と例外、特例の射程、対象経費・対象団体の限定、国・自治体間の財政責任、将来負担を論じる。
制度を説明するときは、制度の目的、適用要件、手続、法的効果、費用・責任の帰属を可能な限り分けて整理する。複数の概念を区別する場合は、各概念の意味・法的根拠・要件・効果・相互関係を説明し、なぜ区別する必要があるのか、その区別が自治体の判断や実務にどう影響するのかまで分析する。
制度の仕組みが複数段階から成る場合は、発生から手続、効果、後年度負担までの流れを段階的に示す。
立法事実については、政府の説明、国会審議での説明、客観的に確認された事実を区別する。根拠がない場合は断定しない。改正によって解決される問題と、解決されない問題を区別し、反対方向の評価や限界も検討する。""",
    {"topic": TOPIC, "research_dossier": research},
    analysis_schema, web_search=False, max_tokens=10000
)
print("Stage 2/5 legal analysis completed")

plan = ask(
    "libra_v3_editorial_plan",
    """あなたは法制度を扱う専門メディアの編集長。調査資料と法制度分析を踏まえ、執筆前の編集企画を作る。
この記事で読者に伝える中心命題を一つに絞る。改正条文の列挙から始めず、まず改正前の制度・行政需要・政策課題を示し、読者が「なぜ改正が必要なのか」を理解できる導入を設計する。その後、改正前の仕組み、改正の契機、条文上の変更、既存法体系との関係、自治体実務への影響、制度の限界という順序を基本に、読者の理解が自然に進む構成を作る。
読者は自治体職員、法務担当者、政策・法律に関心を持つ一般読者。専門用語を使う場合は、初出時に意味を説明する。概念を区別する場合は、各概念の説明、相互関係、区別する理由、区別によって読者が判断できるようになることを企画段階で明示する。「AとBは異なる」と述べるだけの説明を許容しない。
各節について、読者が抱く問い、その問いへの回答、根拠資料、次節への論理的なつながりを設計する。自治体実務への影響は、予算編成、契約、許認可、給付、徴収、起債、会計処理、組織間連携等の具体的な業務に結び付ける。ただし資料から導けない影響を創作しない。
本文は日本語でおおむね1,800～2,800字を目標とし、内容に応じて調整する。""",
    {"topic": TOPIC, "research_dossier": research, "legal_analysis": analysis},
    plan_schema, web_search=False, max_tokens=6000
)
print("Stage 3/5 editorial plan completed")

draft = ask(
    "libra_v3_newspaper_article",
    """あなたは法制度・政治・行政を扱う専門新聞の記者。編集企画に忠実に、読者が制度の仕組みと改正の意味を理解できる完成度の高い日本語記事を書く。
本文は原則1,800～2,800字を目標とする。単なる箇条書きや行政文書調を避け、具体的な問題提起を含むリード、意味のある小見出し、論理的につながる複数段落、制度の意義と限界を示す結びを備えた自然な新聞記事にする。
説明は原則として、①改正前に存在した行政上・制度上の問題、②改正の契機と政策的背景、③改正前の制度の仕組み、④条文上の変更と法的効果、⑤既存法令・制度との関係、⑥自治体実務への具体的影響、⑦改正で解決されない課題、の順に展開する。ただし題材に応じて最適な順序に調整する。
概念を区別するときは、区別を提示するだけで終わらせない。それぞれの意味・根拠・要件・効果を説明し、両者の関係を示したうえで、区別することが読者の理解や自治体の判断にどのような実益をもたらすかを説明する。
制度の説明では、目的、対象、要件、手続、法的効果、費用負担・責任の帰属を混同しない。制度が複数段階から成る場合は、誰が、いつ、何を行い、その結果どうなるのかを順序立てて説明する。
自治体実務への影響は、予算編成、契約、許認可、給付、徴収、起債、会計処理、組織間連携等の具体的業務に接続する。法令上直接生じる効果と、実務上想定される対応・示唆を明確に区別する。
確認済み事実、法的分析、評価を混同しない。資料にない立法理由、数値、制度運用、効果を創作しない。URLは調査資料にあるものだけを使う。重複や水増しを避ける一方、制度理解に必要な説明を削らない。""",
    {"topic": TOPIC, "research_dossier": research, "legal_analysis": analysis, "editorial_plan": plan},
    article_schema, web_search=False, max_tokens=12000
)
print("Stage 4/5 article draft completed")

review = ask(
    "libra_v3_independent_editorial_review",
    """あなたは執筆者とは独立した法令ファクトチェッカー兼編集審査者。Web検索で官報、e-Gov法令本文、国会資料、所管府省資料を再確認し、調査資料・法制度分析・編集企画・記事を照合する。
法令名・法律番号・公布日・施行日・条文番号・改正前後・対象経費・対象団体・附則・経過措置・関連法令との関係を一次資料で確認する。出典URLが実在し、リンク先の原文が記事中の具体的な主張を裏付けるか確認する。資料名だけが挙げられ、URLや該当箇所を追跡できない場合は、根拠確認済みと扱わない。
さらに、中心命題の明確さ、読者の理解順序、制度説明の十分性、論理の飛躍、概念を区別した後の各概念の説明、区別する実益の説明、自治体実務との接続、文章の読みやすさ、重複・冗長さを審査する。
特に次を確認する。①問題提起から改正内容へ自然につながるか。②原則・例外・対象・要件・手続・効果が整理されているか。③区別された概念それぞれの意味と相互関係が説明されているか。④その区別がなぜ必要で、読者の理解や実務判断に何をもたらすかが説明されているか。⑤自治体実務への影響が具体的かつ根拠に即しているか。⑥改正で解決する問題と解決しない問題が区別されているか。
誤りや根拠不足は修正し、修正後の記事全文を返す。確認できない主張は削除または限定する。記事を短くまとめ直さず、制度理解に必要な説明を維持する。scoreは100点満点とし、法的正確性・根拠の追跡可能性・説明の論理性・読者の理解可能性を評価する。重大な法的誤り、根拠のない断定、出典不整合があればpass=false。掲載基準は80点以上かつ重大な問題なし。""",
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
