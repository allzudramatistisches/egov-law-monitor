#!/usr/bin/env python3
"""Cost-controlled, resumable LIBRA v3 demonstration pipeline."""
import datetime as dt
import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.openai.com/v1/responses"
JST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(JST).date()
TOPIC = "豪雪地帯対策特別措置法の一部を改正する法律（令和8年法律第95号）"
OUT = Path("artifacts/libra-v3-demo.json")
STATE = Path(".libra_v3_state")
CHECKPOINTS = STATE / "checkpoints" / "v5" / hashlib.sha256(TOPIC.encode()).hexdigest()[:16]
BUDGET_FILE = STATE / "budget.json"
MODELS = {
    "research": os.getenv("LIBRA_RESEARCH_MODEL", "gpt-6.1-terra"),
    "analysis": os.getenv("LIBRA_ANALYSIS_MODEL", "gpt-6.2-sol"),
    "draft": os.getenv("LIBRA_DRAFT_MODEL", "gpt-6-luna"),
    "review": os.getenv("LIBRA_REVIEW_MODEL", "gpt-6.1-terra"),
}
# Standard USD prices per million tokens. Input is charged at the uncached
# rate for conservative estimates; update this table when official rates change.
RATES = {
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6-luna": (0.10, 0.50),
}
WEB_SEARCH_CALL_USD = 0.01 / 1000
MONTHLY_BUDGET_USD = float(os.getenv("LIBRA_MONTHLY_BUDGET_USD", "6.00"))
RUN_BUDGET_USD = float(os.getenv("LIBRA_RUN_BUDGET_USD", "0.50"))
INITIAL_SPENT_USD = float(os.getenv("LIBRA_INITIAL_SPENT_USD", "0.00"))
RESERVE_MULTIPLIER = 1.25

def obj(properties):
    return {"type": "object", "additionalProperties": False,
            "properties": properties, "required": list(properties.keys())}

def arr(item):
    return {"type": "array", "items": item}

S = {"type": "string"}
source = obj({"label": S, "url": S, "source_type": S, "supports": S})
research_schema = obj({
    "confirmed_facts": arr(S), "amendment_before_after": arr(S),
    "legislative_background": arr(S), "diet_deliberation": arr(S),
    "legal_framework": arr(S), "municipal_implications": arr(S),
    "uncertainties": arr(S), "sources": arr(source),
})
concept = obj({
    "concept": S, "meaning": S, "legal_basis": S,
    "requirements_and_effects": S, "relationship_to_other_concepts": S,
    "why_distinction_matters": S, "municipal_practical_significance": S,
})
step = obj({"step": S, "legal_or_administrative_basis": S, "effect": S})
analysis_schema = obj({
    "central_legal_issue": S, "legal_analysis": arr(S),
    "relationship_to_other_laws": arr(S), "legislative_fact_assessment": S,
    "municipal_practice_assessment": S, "concepts_to_distinguish": arr(concept),
    "mechanism_steps": arr(step), "problems_addressed_by_amendment": arr(S),
    "problems_not_resolved_by_amendment": arr(S),
    "counterpoints_and_limits": arr(S), "open_questions": arr(S),
})
outline = obj({
    "section": S, "reader_question": S, "key_explanation": S,
    "evidence_to_use": arr(S), "transition_to_next_section": S,
})
plan_schema = obj({
    "target_reader": S, "article_thesis": S, "editorial_angle": S,
    "opening_problem": S, "explanatory_sequence": arr(outline),
    "outline": arr(S), "concepts_to_distinguish": arr(concept),
    "why_distinction_matters": arr(S), "practical_implications": arr(S),
    "must_explain": arr(S), "exclude_or_qualify": arr(S),
    "target_body_chars": S,
})
article_schema = obj({
    "title": S, "lead": S, "body": S, "ending": S,
    "sources": arr(source), "verification_note": S,
})
review_schema = obj({
    "article": article_schema, "score": {"type": "integer"},
    "pass": {"type": "boolean"}, "fact_check": arr(S),
    "readability_checks": arr(S), "conceptual_explanation_checks": arr(S),
    "municipal_practice_checks": arr(S), "editorial_critique": arr(S),
    "remaining_uncertainties": arr(S), "review_summary": S,
})

def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except (OSError, json.JSONDecodeError):
        return None

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def load_budget():
    month = TODAY.strftime("%Y-%m")
    data = read_json(BUDGET_FILE)
    if not data or data.get("month") != month:
        # Bootstrap the current month from the already-visible Platform
        # analytics total. The seed applies only to December 2026.
        seed = INITIAL_SPENT_USD if month == "2026-12" else 0.0
        data = {"month": month, "monthly_budget_usd": MONTHLY_BUDGET_USD,
                "spent_usd": seed, "runs": [],
                "bootstrap_note": "December 2026 seeded from user-provided Platform analytics."}
        write_json(BUDGET_FILE, data)
    return data

budget = load_budget()
run_spend = 0.0
run_usage = []

def estimate_reserve(model, chars, max_output, search_calls):
    if model not in RATES:
        raise RuntimeError("No verified pricing entry for model: " + model)
    inp, out = RATES[model]
    # Japanese prompts are conservatively estimated at one token per character.
    raw = chars * inp / 1_000_000 + max_output * out / 1_000_000
    raw += search_calls * WEB_SEARCH_CALL_USD
    return raw * RESERVE_MULTIPLIER

def record_usage(stage, model, response):
    global run_spend
    inp_rate, out_rate = RATES[model]
    usage = response.get("usage") or {}
    input_tokens = int(usage.get("input_tokens", 0) or 0)
    output_tokens = int(usage.get("output_tokens", 0) or 0)
    searches = sum(1 for x in response.get("output", []) if x.get("type") == "web_search_call")
    # Charge input at 1.25x standard to conservatively cover cache writes;
    # this avoids understating cost when cache-write usage is reported separately.
    cost = input_tokens * inp_rate * 1.25 / 1_000_000
    cost += output_tokens * out_rate / 1_000_000
    cost += searches * WEB_SEARCH_CALL_USD
    run_spend += cost
    budget["spent_usd"] = round(float(budget.get("spent_usd", 0)) + cost, 8)
    budget.setdefault("runs", []).append({
        "at": dt.datetime.now(JST).isoformat(timespec="seconds"),
        "stage": stage, "model": model, "cost_usd": round(cost, 8),
        "usage": usage, "web_search_calls": searches,
    })
    budget["runs"] = budget["runs"][-100:]
    write_json(BUDGET_FILE, budget)
    run_usage.append({"stage": stage, "model": model, "cost_usd": round(cost, 6),
                      "usage": usage, "web_search_calls": searches})
    print("Usage", stage, "USD", round(cost, 5),
          "| month USD", round(budget["spent_usd"], 4),
          "| run USD", round(run_spend, 4))

def checkpoint(stage, data):
    write_json(CHECKPOINTS / (stage + ".json"), data)

def cached(stage):
    return read_json(CHECKPOINTS / (stage + ".json"))

def ask(stage, model, instructions, payload, schema, max_output,
        web_search=False, max_tool_calls=0):
    global run_spend
    serialized = json.dumps(payload, ensure_ascii=False)
    reserve = estimate_reserve(
        model, len(instructions) + len(serialized), max_output,
        max_tool_calls if web_search else 0,
    )
    month_left = MONTHLY_BUDGET_USD - float(budget.get("spent_usd", 0))
    run_left = RUN_BUDGET_USD - run_spend
    if reserve > month_left or reserve > run_left:
        raise RuntimeError(
            "Budget guard stopped before " + stage
            + ": reserve USD " + str(round(reserve, 4))
            + ", monthly remaining USD " + str(round(month_left, 4))
            + ", run remaining USD " + str(round(run_left, 4))
            + ". No API request was sent."
        )
    body = {
        "model": model, "instructions": instructions, "input": serialized,
        "reasoning": {"effort": "medium"},
        "text": {"format": {"type": "json_schema", "name": stage,
                            "strict": True, "schema": schema}},
        "max_output_tokens": max_output,
    }
    if web_search:
        body["tools"] = [{"type": "web_search", "search_context_size": "low"}]
        body["max_tool_calls"] = max_tool_calls
        body["include"] = ["web_search_call.action.sources"]
    req = urllib.request.Request(
        API, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                 "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print("OpenAI API error", stage, exc.code, detail[:5000])
        raise RuntimeError(stage + " failed with HTTP " + str(exc.code)) from exc
    record_usage(stage, model, result)
    if result.get("status") != "completed":
        print("Incomplete details:", json.dumps(result.get("incomplete_details"), ensure_ascii=False))
        print("Output statuses:", json.dumps([
            {"type": x.get("type"), "status": x.get("status")}
            for x in result.get("output", [])
        ], ensure_ascii=False))
        raise RuntimeError(stage + " incomplete: " + str(result.get("status"))\n                           + "; max_output_tokens=" + str(max_output)\n                           + "; incomplete_details=" + json.dumps(result.get("incomplete_details"), ensure_ascii=False))
    output = "".join(
        part.get("text", "")
        for item in result.get("output", []) if item.get("type") == "message"
        for part in item.get("content", []) if part.get("type") == "output_text"
    )
    if not output:
        raise RuntimeError(stage + " returned no structured output")
    return json.loads(output)

def compact_research(data):
    keys = ("confirmed_facts", "amendment_before_after", "legislative_background",
            "diet_deliberation", "legal_framework", "municipal_implications", "uncertainties")
    result = {key: data.get(key, [])[:8] for key in keys}
    result["sources"] = data.get("sources", [])[:12]
    return result

def compact_analysis(data):
    keys = ("central_legal_issue", "legal_analysis", "relationship_to_other_laws",
            "legislative_fact_assessment", "municipal_practice_assessment",
            "concepts_to_distinguish", "mechanism_steps",
            "problems_addressed_by_amendment", "problems_not_resolved_by_amendment",
            "counterpoints_and_limits", "open_questions")
    result = {key: data.get(key, "") for key in keys}
    for key in ("legal_analysis", "relationship_to_other_laws", "concepts_to_distinguish",
                "mechanism_steps", "problems_addressed_by_amendment",
                "problems_not_resolved_by_amendment", "counterpoints_and_limits",
                "open_questions"):
        result[key] = result[key][:8]
    return result

if not os.getenv("OPENAI_API_KEY"):
    raise SystemExit("OPENAI_API_KEY is not configured")

print("LIBRA v3:", TOPIC, "| models:", json.dumps(MODELS, ensure_ascii=False))
print("Budget USD", budget["spent_usd"], "/", MONTHLY_BUDGET_USD,
      "| run cap USD", RUN_BUDGET_USD)

# 1. Research: one bounded primary-source research pass.
research = cached("research")
if research:
    print("Stage 1/5 restored from checkpoint")
else:
    research = ask(
        "libra_v3_research", MODELS["research"],
        """日本法の専門調査担当者として、官報、e-Gov法令検索、国会会議録・議案情報、所管府省の一次資料を優先して調査する。公布日・施行日・改正条文・附則・経過措置、改正前後の規範、法案提出理由、国会審議、制度の対象・要件・財政措置を確認する。事実と分析を区別し、根拠のない改正理由や自治体影響を創作しない。不明点は不明とする。参照した実在URLと、それが裏付ける内容を示す。""",
        {"date": TODAY.isoformat(), "topic": TOPIC,
         "questions": ["公布・施行・条文・附則・経過措置",
                       "改正前後の制度、対象経費、対象自治体",
                       "地方財政法等との関係",
                       "提出理由、国会審議、政策課題",
                       "自治体の予算・起債・後年度負担",
                       "制度の限界と未確定事項"]},
        research_schema, 6000, True, 4,
    )
    checkpoint("research", research)
print("Stage 1/5 completed")

# 2. Legal analysis: keep the analytical output separate from editorial planning.
analysis = cached("legal_analysis")
if analysis:
    print("Stage 2/5 restored from checkpoint")
else:
    analysis = ask(
        "libra_v3_legal_analysis", MODELS["analysis"],
        """自治体法務・地方財政法制の専門家として法制度分析のみを行う。編集企画や記事構成は作成しない。
改正前後の規範、原則と例外、対象・要件・手続・効果、費用・責任の帰属、関連法令との関係を分析する。概念を区別する場合は意味・根拠・要件・効果・相互関係に加え、区別する実益と自治体実務上の意味を示す。制度の作動順序を、誰がいつ何をし、どの法的効果が生じるかに沿って整理する。改正で解決する問題と残る問題、反対評価・限界も検討する。事実・法的評価・推測を区別し、資料にない内容を補わない。不明点は明示する。""",
        {"topic": TOPIC, "research": compact_research(research)},
        analysis_schema, 8000,
    )
    checkpoint("legal_analysis", analysis)
print("Stage 2/5 completed")

# 3. Editorial planning: a separate call receives the completed legal analysis.
plan = cached("editorial_plan")
if plan:
    print("Stage 3/5 restored from checkpoint")
else:
    plan = ask(
        "libra_v3_editorial_plan", MODELS["analysis"],
        """専門メディアの編集長として編集企画のみを作成する。新たな法的事実を調査・創作せず、提示された一次資料調査と法制度分析に基づく。
読者は自治体職員・法務担当者・政策関心層。中心命題を一つ定め、改正前の制度や行政需要から問題提起し、背景、従前制度、条文変更、法体系との関係、自治体実務、限界へ自然につなぐ。各節について読者の問い、説明の要点、使用する根拠、次節への接続を設計する。
概念を区別する場合は、各概念の意味・法的根拠・要件・効果・相互関係を説明したうえで、区別する理由と読者の理解・実務判断にとっての実益を明示する。制度の目的・対象・要件・手続・効果・費用負担・責任帰属を混同しない。記事本文は1,800～2,500字を目安とする。""",
        {"topic": TOPIC, "research": compact_research(research),
         "legal_analysis": compact_analysis(analysis)},
        plan_schema, 3000,
    )
    checkpoint("editorial_plan", plan)
print("Stage 3/5 completed")

# 4. Draft with the low-cost model, using only the relevant evidence and plan.
draft = cached("draft")
if draft:
    print("Stage 4/5 restored from checkpoint")
else:
    draft = ask(
        "libra_v3_article_draft", MODELS["draft"],
        """法制度・政治・行政を扱う専門新聞の記者として完成記事を書く。1,800～2,500字を目標に、具体的な問題提起を含むリード、意味のある小見出し、論理的な段落、制度の意義と限界を示す結びを備える。行政文書調や箇条書きの羅列を避ける。
改正前の問題、改正の契機、従前制度、条文変更と法的効果、既存法令との関係、自治体実務、改正で解決されない課題を自然な順序で説明する。概念を区別するときは各概念の意味・根拠・要件・効果・相互関係と区別の実益を説明する。制度の流れは誰がいつ何をし、どの効果が生じるか順序立てる。法令上の効果と実務上の示唆、確認済み事実と分析・評価を混同しない。資料にない内容を創作しない。""",
        {"topic": TOPIC, "research": compact_research(research),
         "analysis": compact_analysis(analysis), "editorial_plan": plan},
        article_schema, 5000,
    )
    checkpoint("draft", draft)
print("Stage 4/5 completed")

# 5. Independent review with a strict two-call web-search ceiling.
review = cached("review")
if review:
    print("Stage 5/5 restored from checkpoint")
else:
    review = ask(
        "libra_v3_independent_review", MODELS["review"],
        """執筆者とは独立した法令ファクトチェッカー兼編集審査者。調査資料と記事を照合し、必要な点だけ一次資料を再確認する。Web検索は最大2回。法令名・法律番号・公布日・施行日・条文・改正前後・附則・経過措置・対象・関連法令・出典URLを確認する。
誤り・根拠不足・出典不整合は修正し、確認できない主張は削除または限定する。中心命題、読者の理解順序、制度説明、概念の意味・相互関係・区別の実益、自治体実務との接続、冗長さも審査する。必要な説明を削って短く要約し直さず、修正後の記事全文を返す。scoreは100点満点。重大な法的誤り・根拠のない断定・出典不整合があればpass=false。掲載基準は80点以上かつ重大な問題なし。""",
        {"topic": TOPIC, "research": compact_research(research),
         "analysis_summary": compact_analysis(analysis), "draft_article": draft},
        review_schema, 5000, True, 2,
    )
    checkpoint("review", review)
print("Stage 5/5 completed")

article = review["article"]
body_chars = len(article.get("body", ""))
if body_chars < 1200:
    review["pass"] = False
    review["editorial_critique"].append(
        "本文が" + str(body_chars) + "字で、最低目安1,200字に達していない。"
    )
if not article.get("sources"):
    review["pass"] = False
    review["editorial_critique"].append("出典がないため掲載不可。")

result = {
    "project": "LIBRA v3", "pipeline_version": "cost-controlled-5stage",
    "demo": True, "published": False, "topic": TOPIC,
    "generated_at": dt.datetime.now(JST).isoformat(timespec="seconds"),
    "models": MODELS,
    "pipeline": ["research", "legal_analysis", "editorial_plan", "draft", "independent_review"],
    "research_dossier": research, "legal_analysis": analysis,
    "editorial_plan": plan, "draft_article": draft, "review": review,
    "final_article": article, "body_characters": body_chars,
    "status": "PASS" if review.get("pass") else "REVISION_READY",
    "publication_decision": "APPROVED" if review.get("pass") else "HUMAN_REVIEW_REQUIRED",
    "cost_control": {
        "monthly_budget_usd": MONTHLY_BUDGET_USD,
        "monthly_spent_estimate_usd": round(budget["spent_usd"], 6),
        "run_budget_usd": RUN_BUDGET_USD,
        "run_spent_estimate_usd": round(run_spend, 6),
        "requests": run_usage,
        "pricing_basis": "Standard token rates; input charged at 1.25x to conservatively cover cache writes.",
    },
}
write_json(OUT, result)
print("LIBRA result", result["status"], "score", review.get("score"),
      "body chars", body_chars)
print("Estimated run USD", round(run_spend, 5),
      "| monthly USD", round(budget["spent_usd"], 5), "/", MONTHLY_BUDGET_USD)
print("Saved non-public demo artifact:", OUT)
