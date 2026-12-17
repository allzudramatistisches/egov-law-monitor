#!/usr/bin/env python3
"""Three-stage researched newspaper-style weekly law reform article pipeline."""
import datetime as dt, hashlib, json, os, re, urllib.request, urllib.error
from pathlib import Path

API="https://api.openai.com/v1/responses"
RESEARCH_MODEL=os.getenv("LIBRA_RESEARCH_MODEL","gpt-6.1-terra")
DRAFT_MODEL=os.getenv("LIBRA_DRAFT_MODEL","gpt-6-luna")
REVIEW_MODEL=os.getenv("LIBRA_REVIEW_MODEL","gpt-6.1-terra")
RATES={"gpt-6.2-sol":(2.00,10.00),"gpt-6.1-terra":(1.00,5.00),"gpt-6-luna":(0.10,0.50)}
STATE=Path(".libra_v3_state")
BUDGET_FILE=STATE/"budget.json"
MONTHLY_BUDGET_USD=float(os.getenv("LIBRA_MONTHLY_BUDGET_USD","6.00"))
RUN_BUDGET_USD=float(os.getenv("LIBRA_RUN_BUDGET_USD","0.50"))
INITIAL_SPENT_USD=float(os.getenv("LIBRA_INITIAL_SPENT_USD","0.00"))
WEB_SEARCH_CALL_USD=0.01/1000
RESERVE_MULTIPLIER=1.25
run_spend=0.0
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
review_schema={"type":"object","additionalProperties":False,"properties":{"articles":{"type":"array","maxItems":3,"items":article},"review_summary":{"type":"string"}},"required":["articles","review_summary"]}

def load_budget():
    month=today.strftime("%Y-%m")
    try: data=json.loads(BUDGET_FILE.read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError): data=None
    if not data or data.get("month")!=month:
        seed=INITIAL_SPENT_USD if month=="2026-12" else 0.0
        data={"month":month,"monthly_budget_usd":MONTHLY_BUDGET_USD,"spent_usd":seed,"runs":[]}
        BUDGET_FILE.parent.mkdir(parents=True,exist_ok=True)
        BUDGET_FILE.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return data

budget=load_budget()

def ask(name,instructions,input_data,schema,model,max_output_tokens,search=False,max_tool_calls=0):
    global run_spend
    if model not in RATES: raise RuntimeError("No pricing entry for model "+model)
    input_text=input_data if isinstance(input_data,str) else json.dumps(input_data,ensure_ascii=False)
    input_rate,output_rate=RATES[model]
    reserve=(len(instructions)+len(input_text))*input_rate*1.25/1_000_000
    reserve+=max_output_tokens*output_rate/1_000_000
    if search: reserve+=max_tool_calls*WEB_SEARCH_CALL_USD
    reserve*=RESERVE_MULTIPLIER
    month_left=MONTHLY_BUDGET_USD-float(budget.get("spent_usd",0))
    run_left=RUN_BUDGET_USD-run_spend
    if reserve>month_left or reserve>run_left:
        raise RuntimeError("Budget guard stopped before "+name+": reserve USD "+str(round(reserve,4))+
            ", month left USD "+str(round(month_left,4))+", run left USD "+str(round(run_left,4)))
    p={"model":model,"instructions":instructions,"input":input_text,
       "reasoning":{"effort":"medium"},
       "text":{"format":{"type":"json_schema","name":name,"strict":True,"schema":schema}},
       "max_output_tokens":max_output_tokens}
    if search:
        p["tools"]=[{"type":"web_search","search_context_size":"low"}]
        p["max_tool_calls"]=max_tool_calls
        p["include"]=["web_search_call.action.sources"]
    req=urllib.request.Request(API,data=json.dumps(p,ensure_ascii=False).encode(),
       headers={"Authorization":"Bearer "+os.environ["OPENAI_API_KEY"],"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=240) as r: result=json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:
        detail=exc.read().decode("utf-8",errors="replace")
        print("OpenAI API error",name,exc.code,detail[:5000])
        raise RuntimeError(name+" failed with HTTP "+str(exc.code)) from exc
    usage=result.get("usage") or {}
    input_tokens=int(usage.get("input_tokens",0) or 0)
    output_tokens=int(usage.get("output_tokens",0) or 0)
    searches=sum(1 for x in result.get("output",[]) if x.get("type")=="web_search_call")
    cost=input_tokens*input_rate*1.25/1_000_000+output_tokens*output_rate/1_000_000+searches*WEB_SEARCH_CALL_USD
    run_spend+=cost
    budget["spent_usd"]=round(float(budget.get("spent_usd",0))+cost,8)
    budget.setdefault("runs",[]).append({"at":dt.datetime.now(JST).isoformat(timespec="seconds"),
        "stage":name,"model":model,"cost_usd":round(cost,8),"usage":usage,"web_search_calls":searches})
    budget["runs"]=budget["runs"][-100:]
    BUDGET_FILE.parent.mkdir(parents=True,exist_ok=True)
    BUDGET_FILE.write_text(json.dumps(budget,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Usage",name,"USD",round(cost,5),"month",round(budget["spent_usd"],4),"/",MONTHLY_BUDGET_USD)
    if result.get("status")!="completed":
        print("Incomplete details:",json.dumps(result.get("incomplete_details"),ensure_ascii=False))
        raise RuntimeError(name+" incomplete: "+str(result.get("status")))
    out="".join(part.get("text","") for item in result.get("output",[]) if item.get("type")=="message" for part in item.get("content",[]) if part.get("type")=="output_text")
    if not out: raise RuntimeError(name+" returned no output")
    return json.loads(out)

research_prompt="""あなたは日本法・立法過程・自治体実務を専門とするニュース編集デスク。候補はe-Gov更新情報であり、更新情報だけで内容を確定しない。Web検索で官報、e-Gov法令検索、内閣法制局、国会、所管府省の一次資料を調査する。直近7日以内に公布された法律を優先し、不足時は直近30日まで拡張。原則、法律（新法・改正法）をニュース対象とし、政省令は重要な制度変更に不可欠な場合に限る。最大3件を選び、弱い候補で数合わせしない。3件未満なら不足数と理由をeditorial_noteに記し、未調査コラムを捏造しない。同じテーマの過去記事を繰り返さず、新しい施行段階・制度運用の動きがある場合だけ再掲。公布日・施行日・更新日、改正対象法令・改正法令を混同せず、段階施行を区別。公式に確認できた背景、条文上の効果、分析を区別。URLは実在・内容一致を確認し、参照した一次資料だけを出力。日本語で。"""
research=ask("editorial_research",research_prompt,
"基準日："+today.isoformat()+"\n直近7日："+start7.isoformat()+"～"+today.isoformat()+"\n拡張30日："+start30.isoformat()+"～"+today.isoformat()+"\n既掲載記事："+json.dumps([a.get("title","") for issue in json.loads(Path("data/columns/index.json").read_text(encoding="utf-8")).get("issues",[]) for a in issue.get("articles",[])][:100] if Path("data/columns/index.json").exists() else [],ensure_ascii=False)+"\n候補データ："+json.dumps(candidates,ensure_ascii=False),research_schema,RESEARCH_MODEL,9000,True,4)
if not research["selected_stories"]: print("No publishable stories; archive unchanged."); raise SystemExit(0)

draft_prompt="""あなたは法令・政治・行政を扱う新聞記者。調査資料だけを基礎に、見出し・リード・本文・結びを備えた自然で読みやすい新聞記事を書く。行政文書や論文の文体、項目の羅列は避ける。冒頭で重要な変化を伝え、改正前後、背景、法的仕組み、社会・自治体への影響を順序立てて説明する。確認済み事実は簡潔に書き、分析・見通しは必要箇所だけ区別。断定を避けるためだけの冗長な留保はしない。不明点を補わず本文に自然に明示する。自治体への影響が限定的ならその旨を書く。本文は概ね500～900字、重要度に応じ短くてよい。資料にないURLを創作しない。"""
draft=ask("newspaper_draft",draft_prompt,json.dumps(research,ensure_ascii=False),draft_schema,DRAFT_MODEL,7000,False)

review_prompt="""あなたは独立した法令ファクトチェッカー。調査資料と記事を突き合わせ、法令名・番号・公布日・施行日・条項・経過措置・改正前後・改正理由・自治体への影響・出典URLをWeb検索も用いて再確認する。誤りは修正し、根拠のない記述は削除するか未確認と明記。参照して確認できたURLだけを残す。複数の施行日を一つにまとめない。文体は新聞記事の読みやすさを維持し、行政文書調にしない。verification_noteに確認範囲と残る不確実性を簡潔に記載。"""
checked=ask("independent_fact_review",review_prompt,json.dumps({"research":research,"draft":draft},ensure_ascii=False),review_schema,REVIEW_MODEL,7000,True,2)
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
"articles":articles,"source_candidates":len(candidates),"model":"mixed-tier","models":{"research":RESEARCH_MODEL,"draft":DRAFT_MODEL,"review":REVIEW_MODEL},"pipeline":"research-draft-review-v2"}
archive=[x for x in archive if x.get("id")!=issue["id"]]; archive.insert(0,issue)
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps({"updated_at":issue["generated_at"],"issues":archive[:52]},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Published",issue["id"],"articles",len(articles),"pipeline",issue["pipeline"])
