#!/usr/bin/env python3
"""Three-stage researched newspaper-style weekly law reform article pipeline."""
import datetime as dt, hashlib, json, os, re, urllib.request, urllib.error
from pathlib import Path

API="https://api.openai.com/v1/responses"
MODEL=os.getenv("OPENAI_MODEL","gpt-6.2-sol")
JST=dt.timezone(dt.timedelta(hours=9))
today=dt.datetime.now(JST).date()
if os.getenv("GITHUB_EVENT_NAME")=="schedule" and (os.getenv("GITHUB_EVENT_SCHEDULE")!="0 0 * * 3" or today.weekday()!=2):
    print("Not the Wednesday weekly slot; skip."); raise SystemExit(0)
if os.getenv("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.getenv("FORCE_WEEKLY","").lower()!="true":
    print("Manual run without generate_weekly=true; skip."); raise SystemExit(0)
if not os.getenv("OPENAI_API_KEY"): raise SystemExit("OPENAI_API_KEY is not configured")

source=json.loads(Path("data/updates.json").read_text(encoding="utf-8"))
start7=today-dt.timedelta(days=6); start30=today-dt.timedelta(days=29)
groups={}
for x in source.get("items",[]):
    try: day=dt.datetime.strptime(str(x.get("update_date","")),"%Y%m%d").date()
    except ValueError: continue
    if not start30<=day<=today or not (x.get("amend_name") or x.get("amend_promulgation_date") or x.get("promulgation_date")): continue
    c={"update_date":x.get("update_date",""),"within_seven_days":day>=start7,"law_type":x.get("law_type",""),"law_no":x.get("law_no",""),"law_name":x.get("law_name",""),"amend_name":x.get("amend_name",""),"amend_no":x.get("amend_no",""),"promulgation_date":x.get("amend_promulgation_date") or x.get("promulgation_date",""),"enforcement_date":x.get("enforcement_date",""),"enforcement_comment":x.get("enforcement_comment",""),"law_id":x.get("law_id",""),"law_url":x.get("law_url","")}
    key=(c["amend_name"],c["amend_no"]) if c["amend_name"] or c["amend_no"] else (c["law_name"],c["law_no"])
    if key not in groups: groups[key]=dict(c,affected_laws=[])
    affected={"law_name":c["law_name"],"law_no":c["law_no"],"law_id":c["law_id"],"law_url":c["law_url"]}
    if affected not in groups[key]["affected_laws"]: groups[key]["affected_laws"].append(affected)
candidates=list(groups.values())
candidates.sort(key=lambda x:x["promulgation_date"],reverse=True)
candidates.sort(key=lambda x:not x["within_seven_days"])
candidates=candidates[:40]
if not candidates: print("No candidates in 30-day window; archive unchanged."); raise SystemExit(0)

TAGS=["地方自治・地方行政","行政手続・行政救済","社会保障・福祉","税・財政","情報・個人情報","公務員・労務","防災・危機管理","こども・教育","環境・都市政策","経済・産業","刑事・司法","その他"]
source_item={"type":"object","additionalProperties":False,"properties":{"label":{"type":"string"},"url":{"type":"string"}},"required":["label","url"]}
article={"type":"object","additionalProperties":False,"properties":{
"story_type":{"type":"string","enum":["NEWS","COLUMN"]},"title":{"type":"string"},"importance":{"type":"string","enum":["高","中"]},
"tags":{"type":"array","items":{"type":"string","enum":TAGS},"minItems":1},
"law_name":{"type":"string"},"amendment_name":{"type":"string"},"amendment_url":{"type":"string"},
"promulgation_date":{"type":"string"},"enforcement_date":{"type":"string"},
"lead":{"type":"string"},"body":{"type":"string"},"ending":{"type":"string"},
"sources":{"type":"array","items":source_item},"verification_note":{"type":"string"}},
"required":["story_type","title","importance","tags","law_name","amendment_name","amendment_url","promulgation_date","enforcement_date","lead","body","ending","sources","verification_note"]}
research_schema={"type":"object","additionalProperties":False,"properties":{
"period":{"type":"string"},"editorial_note":{"type":"string"},
"selected_stories":{"type":"array","maxItems":3,"items":{"type":"object","additionalProperties":False,"properties":{
"story_type":{"type":"string","enum":["NEWS","COLUMN"]},"importance":{"type":"string","enum":["高","中"]},"tags":{"type":"array","items":{"type":"string","enum":TAGS},"minItems":1},
"headline_angle":{"type":"string"},"law_name":{"type":"string"},"amendment_name":{"type":"string"},"amendment_url":{"type":"string"},
"promulgation_date":{"type":"string"},"enforcement_date":{"type":"string"},"facts":{"type":"array","items":{"type":"string"}},
"background":{"type":"string"},"legal_effect":{"type":"string"},"public_or_local_impact":{"type":"string"},
"unknowns":{"type":"array","items":{"type":"string"}},"sources":{"type":"array","items":source_item}},
"required":["story_type","importance","tags","headline_angle","law_name","amendment_name","amendment_url","promulgation_date","enforcement_date","facts","background","legal_effect","public_or_local_impact","unknowns","sources"]}}},
"required":["period","editorial_note","selected_stories"]}
draft_schema={"type":"object","additionalProperties":False,"properties":{"articles":{"type":"array","maxItems":3,"items":article}},"required":["articles"]}
audit_schema={"type":"object","additionalProperties":False,"properties":{
"findings":{"type":"array","items":{"type":"object","additionalProperties":False,"properties":{
"article_index":{"type":"integer"},"severity":{"type":"string","enum":["critical","major","recommended"]},
"location":{"type":"string"},"original_text":{"type":"string"},"issue_type":{"type":"string"},
"finding":{"type":"string"},"verification":{"type":"string"},"source_url":{"type":"string"},
"proposed_revision":{"type":"string"},"uncertainty":{"type":"string"}},
"required":["article_index","severity","location","original_text","issue_type","finding","verification","source_url","proposed_revision","uncertainty"]}},
"audit_summary":{"type":"string"}},
"required":["findings","audit_summary"]}
revision_schema={"type":"object","additionalProperties":False,"properties":{
"articles":{"type":"array","maxItems":3,"items":article},
"revision_summary":{"type":"string"},"unresolved_critical":{"type":"array","items":{"type":"string"}}},
"required":["articles","revision_summary","unresolved_critical"]}

def ask(name,instructions,input_data,schema,search=True):
    p={"model":MODEL,"instructions":instructions,"input":input_data,"reasoning":{"effort":"high"},
       "text":{"format":{"type":"json_schema","name":name,"strict":True,"schema":schema}},"max_output_tokens":16000}
    if search: p["tools"]=[{"type":"web_search"}]; p["include"]=["web_search_call.action.sources"]
    req=urllib.request.Request(API,data=json.dumps(p,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+os.environ["OPENAI_API_KEY"],"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=240) as r:
            result=json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:
        detail=exc.read().decode("utf-8",errors="replace")
        print(f"OpenAI API error in stage {name}: HTTP {exc.code}: {detail[:12000]}")
        raise RuntimeError(f"OpenAI API request failed in stage {name} with HTTP {exc.code}") from exc
    if result.get("status")!="completed": raise RuntimeError(name+" incomplete: "+str(result.get("status")))
    out="".join(part.get("text","") for item in result.get("output",[]) if item.get("type")=="message" for part in item.get("content",[]) if part.get("type")=="output_text")
    if not out: raise RuntimeError(name+" returned no output")
    return json.loads(out)

research_prompt="""あなたは日本法・立法過程・自治体実務を専門とするニュース編集デスク。候補はe-Gov更新情報であり、更新情報だけで内容を確定しない。Web検索で官報、e-Gov法令検索、内閣法制局、国会、所管府省の一次資料を調査する。直近7日以内に公布された法律を優先し、不足時は直近30日まで拡張。原則、法律（新法・改正法）をニュース対象とし、政省令は重要な制度変更に不可欠な場合に限る。最大3件を選び、弱い候補で数合わせしない。3件未満なら不足数と理由をeditorial_noteに記し、未調査コラムを捏造しない。同じテーマの過去記事を繰り返さず、新しい施行段階・制度運用の動きがある場合だけ再掲。公布日・施行日・更新日、改正対象法令・改正法令を混同せず、段階施行を区別。公式に確認できた背景、条文上の効果、分析を区別。URLは実在・内容一致を確認し、参照した一次資料だけを出力。日本語で。"""
research=ask("editorial_research",research_prompt,
"基準日："+today.isoformat()+"\n直近7日："+start7.isoformat()+"～"+today.isoformat()+"\n拡張30日："+start30.isoformat()+"～"+today.isoformat()+"\n既掲載記事："+json.dumps([a.get("title","") for issue in json.loads(Path("data/columns/index.json").read_text(encoding="utf-8")).get("issues",[]) for a in issue.get("articles",[])][:100] if Path("data/columns/index.json").exists() else [],ensure_ascii=False)+"\n候補データ："+json.dumps(candidates,ensure_ascii=False),research_schema)
if not research["selected_stories"]: print("No publishable stories; archive unchanged."); raise SystemExit(0)

draft_prompt="""あなたは日本の法令・政治・行政を扱う新聞記者であり、専門的な制度を一般の読者にも理解できるように説明する編集者である。調査資料に記載された確認済み情報だけを基礎に、見出し・リード・本文・結びを備えた自然で読みやすい新聞記事を書く。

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

【説明の順序と肯定形】
法令改正の内容や法的効果は、原則として肯定形で、何が可能になるのか、誰にどのような権限・義務・効果が生じるのかを先に説明する。「～ではない」「～を義務づけるものではない」「～が交付されるわけではない」などの否定形を、制度説明の中心に置かない。
否定形による説明は、読者が誤解しやすい具体的な点を正すために必要な場合に限る。その場合も、まず制度が認める仕組み・法的効果を肯定形で説明し、その後に適用範囲、要件、例外、裁量の範囲などを具体的に示す。
単に「AではなくB」「Aとは異なる」と述べて説明を終えず、Bの仕組み・役割・効果を直接説明する。制度上存在しない義務や効果をわざわざ否定することで、読者に不要な疑問や誤解を生じさせない。
ただし、法令上の適用除外、禁止、義務の不存在、権限の限界など、正確性のために必要な否定表現は削除しない。肯定形を優先することを理由に、法的な限定や例外を曖昧にしてはならない。

【事実と分析】
確認済みの事実、資料に基づく説明、記者としての分析・評価を混同しない。改正理由は公式資料で確認できる範囲に限る。条文上の効果と政策的な期待・将来予測を区別する。調査資料にない事実、数値、制度運用、効果、URLを創作しない。不明点は推測で埋めず、記事の理解に必要な場合に限り、何が確認できていないかを簡潔に示す。
改正前後の比較では、対象となる条文・制度の変更点を正確に示し、関連法令や附則・経過措置を見落とさない。複数の施行日や段階施行がある場合は混同しない。

【文章・編集】
行政文書や論文の文体、見出しだけの羅列、箇条書きの連続は避ける。専門性を保ちながら、自然な新聞記事の文章で説明する。重要な情報から順に配置し、段落ごとに一つの論点を扱い、段落間の論理的なつながりを明確にする。説明を省略して読者に推測させない一方、同じ内容を繰り返して冗長にしない。
本文は概ね700～1,200字を目安とする。ただし、制度の複雑さと重要性に応じて必要な説明量を確保し、字数を満たすための水増しはしない。重要性が低い改正は簡潔に扱ってよい。
出力は指定されたJSON Schemaに厳密に従い、見出し・リード・本文・結びを備える。資料にないURLを創作しない。日本語で執筆する。"""
draft=ask("newspaper_draft",draft_prompt,json.dumps(research,ensure_ascii=False),draft_schema,False)

audit_prompt="""あなたは独立した日本法ファクトチェッカーであり、記事の監査だけを担当する。調査資料と初稿を突き合わせ、法令名・番号・公布日・施行日・条項・経過措置・改正前後・改正理由・自治体への影響・出典URLをWeb検索で再確認する。官報、e-Gov法令検索、国会、所管府省等の一次資料を優先する。
重要：記事本文を修正・書き換えない。記事の完成稿も出力しない。問題点と修正案を、指定されたfindingsに構造化して記録する。問題がない場合はfindingsを空配列にする。
各指摘には、対象記事の0始まりのarticle_index、severity、location、original_text、issue_type、finding、verification、source_url、proposed_revision、uncertaintyを記載する。source_urlは実際に確認したURLのみ。根拠を確認できない場合はその旨を明示し、推測で埋めない。重大な法的誤り、法令・条項・日付の誤り、法的効果の誤認はcriticalとする。読者の理解や説明の不足はmajor又はrecommendedとする。
肯定形の説明を優先しつつ、適用除外・禁止・義務や権限の限界など法的正確性に必要な否定表現は維持すべきものとして扱う。段階施行、附則、経過措置、複数法令の改正を特に確認する。audit_summaryには監査の範囲と全体評価を簡潔に記載する。日本語で。"""
audit=ask("independent_legal_audit",audit_prompt,json.dumps({"research":research,"draft":draft},ensure_ascii=False),audit_schema)
revision_prompt="""あなたは日本の法令・政治・行政を扱う新聞編集者兼法令実務の専門家である。調査資料、初稿、独立監査報告を読み、記事を最終稿に改訂する。
監査報告の各指摘を個別に検討する。根拠と整合する指摘は修正し、根拠が不十分な指摘は機械的に採用しない。修正できないcriticalな指摘が残る場合は、unresolved_criticalに具体的な内容を記載する。重大な誤りを解消できたと確認できない場合、記事を公開可能と扱わない。監査報告にない事実やURLを新たに作らない。改訂は調査資料と監査で確認された根拠の範囲内で行う。
法令名・番号・公布日・施行日・条項・附則・経過措置・改正前後・法的効果を正確にする。複数の施行日を混同しない。法的効果は原則として肯定形で先に説明するが、適用除外・禁止・義務や権限の限界など必要な否定表現は維持する。
新聞記事として自然で読みやすい文章を維持し、行政文書調や箇条書きの連続を避ける。記事の基本構成、制度説明、自治体実務への接続、事実と分析の区別は初稿の編集方針を引き継ぐ。本文は概ね700～1,200字を目安とし、水増ししない。
verification_noteには、監査報告を踏まえて確認・修正した点と、なお残る不確実性を簡潔に記載する。sourcesには確認済みURLだけを残す。出力は指定JSON Schemaに厳密に従う。日本語で。"""
revised=ask("final_article_revision",revision_prompt,json.dumps({"research":research,"draft":draft,"audit":audit},ensure_ascii=False),revision_schema,False)
if revised.get("unresolved_critical"):
    print("Critical audit findings remain unresolved; archive unchanged.")
    print(json.dumps({"audit_summary":audit.get("audit_summary",""),"unresolved_critical":revised["unresolved_critical"]},ensure_ascii=False,indent=2))
    raise SystemExit(0)
checked={"articles":revised.get("articles",[]),"review_summary":revised.get("revision_summary","")} 
articles=[]
for a in checked.get("articles",[]):
    a["sources"]=[s for s in a.get("sources",[]) if isinstance(s.get("url"),str) and s["url"].startswith("https://")]
    if not a.get("amendment_url","").startswith("https://laws.e-gov.go.jp/law/"): a["amendment_url"]=""
    a["tags"]=[t for t in a.get("tags",[]) if t in TAGS] or ["その他"]
    a["story_type"]="COLUMN" if a.get("story_type")=="COLUMN" else "NEWS"
    a["article_id"]=hashlib.sha256((a.get("amendment_name") or a.get("title","")).encode()).hexdigest()[:16]
    a["ai_generated"]=True
    a["disclaimer"]="本記事はAIによる自動生成記事です。記載内容の正確性・完全性を保証するものではありません。法令の適用や実務上の判断に当たっては、必ず法令本文、官報及び関係機関の公表資料を確認してください。"
    articles.append(a)
out=Path("data/columns/index.json"); archive=[]
if out.exists():
    try: archive=json.loads(out.read_text(encoding="utf-8")).get("issues",[])
    except Exception: archive=[]
# Fill any remaining weekly slots only from previously researched, unused stock columns.
pool_path=Path("data/columns/pool.json")
if len(articles)<3 and pool_path.exists():
    try: pool=json.loads(pool_path.read_text(encoding="utf-8")).get("columns",[])
    except Exception: pool=[]
    used={a.get("article_id") for issue0 in archive for a in issue0.get("articles",[])}
    for col in pool:
        if len(articles)>=3: break
        if col.get("article_id") in used or col.get("article_id") in {a.get("article_id") for a in articles}: continue
        if col.get("story_type")!="COLUMN" or not col.get("title") or not col.get("lead") or not col.get("body"): continue
        articles.append(dict(col))
if not articles: raise RuntimeError("No publishable news or verified stock columns.")
issue={"id":today.isoformat(),"period":research.get("period") or (start7.isoformat()+"～"+today.isoformat()),
"generated_at":dt.datetime.now(JST).isoformat(timespec="seconds"),"editorial_note":research.get("editorial_note","")+" ／ "+checked.get("review_summary",""),
"articles":articles,"source_candidates":len(candidates),"model":MODEL,"pipeline":"research-draft-audit-revision-v3"}
archive=[x for x in archive if x.get("id")!=issue["id"]]; archive.insert(0,issue)
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps({"updated_at":issue["generated_at"],"issues":archive[:52]},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Published",issue["id"],"articles",len(articles),"pipeline",issue["pipeline"])
