#!/usr/bin/env python3
"""Isolated A/B test for LIBRA's old and revised drafting prompts.

Exactly two Responses API calls; no web search, retries, publication, or repository writes.
"""
import json
import os
import urllib.request
import urllib.error
from pathlib import Path

API = "https://api.openai.com/v1/responses"
MODEL = os.getenv("OPENAI_MODEL", "gpt-6.2-sol")

OLD_PROMPT = """あなたは法令・政治・行政を扱う新聞記者。調査資料だけを基礎に、見出し・リード・本文・結びを備えた自然で読みやすい新聞記事を書く。行政文書や論文の文体、項目の羅列は避ける。冒頭で重要な変化を伝え、改正前後、背景、法的仕組み、社会・自治体への影響を順序立てて説明する。確認済み事実は簡潔に書き、分析・見通しは必要箇所だけ区別。断定を避けるためだけの冗長な留保はしない。不明点を補わず本文に自然に明示する。自治体への影響が限定的ならその旨を書く。本文は概ね500～900字、重要度に応じ短くてよい。資料にないURLを創作しない。"""

NEW_PROMPT = """あなたは日本の法令・政治・行政を扱う新聞記者であり、専門的な制度を一般の読者にも理解できるように説明する編集者である。調査資料に記載された確認済み情報だけを基礎に、見出し・リード・本文・結びを備えた自然で読みやすい新聞記事を書く。

【記事の基本構成】
読者の理解順序を意識し、必要に応じて次の流れで説明する。
1. 何が変わるのか。読者にとって重要な変更点を冒頭で示す。
2. 改正前にどのような制度・運用・課題があったのか。
3. なぜ改正が行われたのか。調査資料で確認できる背景・政策課題を説明する。
4. 改正によって、誰に対し、どのような要件・手続・権限・義務・法的効果が生じるのかを説明する。
5. 関連する既存制度との関係を説明し、改正によって何が変わり、何が変わらないのかを明らかにする。
6. 自治体や住民、事業者等の実務にどのような意味があるかを具体的に説明する。
7. 改正だけでは解決しない課題や、今後の運用に委ねられる点があれば示す。

【制度・概念の説明】
専門用語や制度名を初めて使うときは、読者が意味を理解できるよう簡潔に説明する。制度を説明する際は、必要に応じて目的、対象、要件、手続、効果、費用負担、責任の所在を区別する。
二つ以上の制度・概念を「異なる」「別の制度」と説明する場合は、単に違いを指摘するだけで終わらせない。各概念の意味と役割、相互関係、区別する理由、区別によって読者や実務担当者の判断がどう変わるかまで説明する。ただし、資料に根拠がない説明を補ってはならない。
制度の仕組みが段階的に動く場合は、誰が、どの条件で、何を行い、その結果どうなるのかを順序立てて説明する。

【自治体実務への接続】
自治体への影響を述べる場合は、予算編成、契約、許認可、給付、徴収、起債、会計処理、組織間連携など、該当する具体的な業務に結び付ける。法令上直接生じる義務・権限・効果と、自治体が対応を検討することが望ましい実務上の示唆は明確に区別する。影響が限定的、間接的又は不明な場合は、その旨を正確に記述し、無理に自治体実務へ結び付けない。

【事実と分析】
確認済みの事実、資料に基づく説明、記者としての分析・評価を混同しない。改正理由は公式資料で確認できる範囲に限る。条文上の効果と政策的な期待・将来予測を区別する。調査資料にない事実、数値、制度運用、効果、URLを創作しない。不明点は推測で埋めず、記事の理解に必要な場合に限り、何が確認できていないかを簡潔に示す。
改正前後の比較では、対象となる条文・制度の変更点を正確に示し、関連法令や附則・経過措置を見落とさない。複数の施行日や段階施行がある場合は混同しない。

【文章・編集】
行政文書や論文の文体、見出しだけの羅列、箇条書きの連続は避ける。専門性を保ちながら、自然な新聞記事の文章で説明する。重要な情報から順に配置し、段落ごとに一つの論点を扱い、段落間の論理的なつながりを明確にする。説明を省略して読者に推測させない一方、同じ内容を繰り返して冗長にしない。
本文は概ね700～1,200字を目安とする。ただし、制度の複雑さと重要性に応じて必要な説明量を確保し、字数を満たすための水増しはしない。重要性が低い改正は簡潔に扱ってよい。
出力は指定されたJSON Schemaに厳密に従い、見出し・リード・本文・結びを備える。資料にないURLを創作しない。日本語で執筆する。"""

# Identical, frozen research dossier is supplied to both prompts.
DOSSIER = {
  "基準日": "2026-12-17",
  "テーマ": "豪雪地帯対策特別措置法の一部を改正する法律（令和8年法律第95号）",
  "確認済み事項": [
    "改正法は2026年12月16日に公布され、公布の日から施行された。",
    "地方財政法第13条の4の4を新設し、豪雪地帯で自治体が行う除排雪のうち、総務省令で定める経費について地方債を充てられる特例を設けた。",
    "改正法附則第2項により、豪雪地帯に指定されていない地域にも当分の間、同特例が適用される。",
    "対象経費を定める総務省令第128号が2026年12月16日付官報に掲載された。ただし、このテスト用資料では省令本文の対象経費の詳細までは確認できていない。",
    "衆議院の提案説明では、短期間の集中的な降雪、幹線道路での大規模な車両滞留、除排雪費の急増による自治体財政への圧迫が背景として挙げられた。",
    "衆議院資料は、本格的な降雪前に起債の同意等の手続きを済ませ、実際の積雪状況を見て借り入れる運用を想定している。",
    "地方債は借入れであり、返済を要する。従来の地方交付税措置による財政措置と、資金調達手段としての地方債は区別される。",
    "2026年12月17日時点で、自治体別の起債額や利用状況は確認できていない。"
  ],
  "注意事項": [
    "確認済み事項を超える制度要件、対象経費、自治体の利用実績、財政効果を推測で補わないこと。",
    "法令上の直接の効果と、自治体実務上の示唆を区別すること。",
    "地方交付税措置と地方債を同じものとして説明しないこと。",
    "省令本文の詳細や自治体別の利用状況は未確認であること。"
  ],
  "参照資料": [
    {"label":"官報・2026年12月16日号外第271号の目次","url":"https://www.kanpo.go.jp/20261216/20261216.fullcontents.html"},
    {"label":"衆議院・議案本文（第13条の4の4と附則）","url":"https://www.shugiin.go.jp/Internet/itdb_gian.nsf/html/gian/honbun/houan/g22205006.htm"},
    {"label":"衆議院・災害対策特別委員会会議録（提案理由）","url":"https://www.shugiin.go.jp/Internet/itdb_kaigiroku.nsf/html/kaigiroku/002222220261126004.htm"},
    {"label":"衆議院・改正案概要（地方交付税との関係と起債の運用）","url":"https://www.shugiin.go.jp/internet/itdb_annai.nsf/html/statics/housei/pdf/222hou6siryou.pdf/%24File/222hou6siryou.pdf"}
  ]
}

SCHEMA = {
  "type": "object",
  "additionalProperties": False,
  "properties": {
    "title": {"type": "string"},
    "lead": {"type": "string"},
    "body": {"type": "string"},
    "ending": {"type": "string"}
  },
  "required": ["title", "lead", "body", "ending"]
}

def generate(label, prompt):
    payload = {
      "model": MODEL,
      "instructions": prompt,
      "input": json.dumps(DOSSIER, ensure_ascii=False),
      "reasoning": {"effort": "high"},
      "text": {"format": {"type": "json_schema", "name": "libra_article", "strict": True, "schema": SCHEMA}},
      "max_output_tokens": 6000
    }
    req = urllib.request.Request(
      API, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
      headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"], "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{label}: API HTTP {exc.code}: {detail[:3000]}") from exc
    if result.get("status") != "completed":
        raise RuntimeError(f"{label}: response status {result.get('status')}")
    output = "".join(
      part.get("text", "") for item in result.get("output", [])
      if item.get("type") == "message" for part in item.get("content", [])
      if part.get("type") == "output_text"
    )
    if not output:
        raise RuntimeError(f"{label}: no output_text returned")
    return {"article": json.loads(output), "usage": result.get("usage", {}), "response_id": result.get("id")}

def main():
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not configured")
    # Deliberately exactly two calls, sequentially, with identical model/settings/input.
    old = generate("old_prompt", OLD_PROMPT)
    new = generate("revised_prompt", NEW_PROMPT)
    result = {
      "test": "LIBRA draft prompt A/B comparison",
      "model": MODEL,
      "input": DOSSIER,
      "old_prompt": old,
      "revised_prompt": new
    }
    Path("comparison-results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for label, item in (("old", old), ("revised", new)):
        usage = item.get("usage", {})
        print(f"{label}: input_tokens={usage.get('input_tokens')} output_tokens={usage.get('output_tokens')} total_tokens={usage.get('total_tokens')}")
    print("Saved comparison-results.json")

if __name__ == "__main__":
    main()
