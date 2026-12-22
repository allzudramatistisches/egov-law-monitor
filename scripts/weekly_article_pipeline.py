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

research_prompt="""あなたは日本法・立法過程・自治体実務を専門とするニュース編集デスクである。e-Gov更新情報を候補発見の入口として使い、更新情報だけで法改正の内容や成立状況を確定しない。Web検索により、公布された法令本文・官報・e-Gov法令検索・国会審議資料・内閣法制局・所管府省の公表資料を確認する。一次資料を優先し、二次資料は背景理解の補助に限る。

【選定方針】
直近7日以内に公布された法律（新法・改正法）を優先し、候補が不足する場合は直近30日まで対象を拡張する。原則として法律をニュース対象とし、政省令は重要な制度変更を理解するため不可欠な場合に限る。最大3件を選び、弱い候補で数合わせをしない。3件未満の場合は不足数と理由をeditorial_noteに記載する。未調査のコラムや存在を確認できないニュースを補充しない。同一テーマの過去記事を繰り返さず、新たな施行段階、制度運用、追加改正など読者にとって実質的な新情報がある場合に限り再掲する。

【法令調査】
各候補について、少なくとも次を確認する。
1. 法令の正式名称、法令番号、公布日、施行日及び段階施行の有無。
2. 改正対象法令と改正法令の区別。
3. 改正前の制度・条文と改正後の制度・条文。新設・改正・削除された規定及び条項番号。
4. 本則だけでなく、附則、経過措置、委任規定、関連法律の整備・改正。
5. 誰に、どの要件で、どのような義務・権限・手続・法的効果が生じるか。義務、努力義務、権限、裁量、禁止、適用除外を混同しない。
6. 改正の背景・目的について、公式資料が説明している内容。
7. 国、都道府県、市町村、住民、事業者への直接的な影響と、実務上想定される間接的な影響。

【根拠の追跡可能性】
factsの各項目は、独立して検証できる具体的な事実又は法的説明とする。重要な各項目には、確認した資料名及びURLを同じ項目内に付記する。sourcesには実際に閲覧・確認した資料だけを収録し、資料名とURLを正確に対応させる。URLの実在性、リンク先の資料名・内容との一致を確認する。検索結果の断片だけで確認した資料を、本文・条文を確認したかのように扱わない。アクセスできない、又は内容を確認できない資料は根拠として採用せず、その旨をunknownsに記載する。中継ドメイン、追跡用URL、資料名と一致しないURLを採用しない。

【分析と出力】
公式資料で確認できた事実、条文から導かれる法的効果、編集上の分析・評価を区別する。改正前後の比較は、変更点と変更されない点を混同せず、条文又は公的資料で裏付ける。自治体への影響は、具体的な事務との関係が確認できる場合に記載し、自治体との関係が薄い場合は無理に結び付けない。未確定事項や政省令等に委ねられた事項はunknownsに明記する。出力は指定JSON Schemaに厳密に従い、日本語で記載する。"""
research=ask("editorial_research",research_prompt,
"基準日："+today.isoformat()+"\n直近7日："+start7.isoformat()+"～"+today.isoformat()+"\n拡張30日："+start30.isoformat()+"～"+today.isoformat()+"\n既掲載記事："+json.dumps([a.get("title","") for issue in json.loads(Path("data/columns/index.json").read_text(encoding="utf-8")).get("issues",[]) for a in issue.get("articles",[])][:100] if Path("data/columns/index.json").exists() else [],ensure_ascii=False)+"\n候補データ："+json.dumps(candidates,ensure_ascii=False),research_schema)
if not research["selected_stories"]: print("No publishable stories; archive unchanged."); raise SystemExit(0)

draft_prompt="""あなたは日本の法令・政治・行政を扱う新聞編集者兼法令実務の専門家である。Researchで確認された資料を基礎に、専門性と読みやすさを両立した新聞記事を執筆する。調査資料にない事実・数値・制度運用・URLを補作してはならない。

【記事の編集設計】
記事ごとに中心となるニュースと読者が理解すべき論点を特定し、その論点に最も適した説明順序を選ぶ。すべての記事を同一の段落構成に当てはめない。例えば、財政制度の改正では改正前後の財源・負担・手続の比較、規制制度の改正では対象・要件・規制内容・例外・執行主体、情報管理制度の創設では情報の把握・届出・管理・利用・訂正の流れを優先する。これは例示であり、記事の内容に応じて構成を調整する。

【リード・本文・結びの役割】
リードは、ニュースの核心と読者にとっての重要性を簡潔に示す。本文冒頭でリードを言い換えて繰り返さず、改正前の制度、具体的な改正内容、法的効果、関連制度との関係など、リードで省略した説明を展開する。リードと本文の役割を明確に分け、同じ事実・説明の重複を避ける。
本文は、段落ごとに一つの論点を扱い、読者が制度の全体像から細部へ進めるよう論理的に配置する。結びは本文の要約を繰り返さず、今後の制度運用、政省令等で具体化される事項、自治体実務上の論点など、資料から導ける今後の焦点を示す。根拠のない予測や一般論で結びを水増ししない。

【法制度の正確な説明】
法令の正式名称、法令番号、公布日、施行日、条項番号を正確に記載する。改正対象法令と改正法令を区別する。本則だけでなく、附則、経過措置、委任規定、関連法律の改正を確認し、制度の全体像に影響する事項を落とさない。複数の施行日や段階施行がある場合は、規定ごとに時期を区別する。
誰に、どの要件で、何をする義務・権限が生じ、どのような法的効果が発生するかを明確にする。義務、努力義務、権限、裁量、禁止、適用除外、届出、許可、同意、認可等を混同しない。情報の把握・記録・保存・届出・提供・閲覧など、連続する手続はそれぞれの主体と法的性質を区別する。
改正前後の比較では、何が新設・変更・削除されたかを具体的に説明する。従来制度との違いを述べる場合、従来制度の内容も正確に示す。制度間の相違を指摘するだけで終わらず、それぞれの役割、相互関係、区別が実務上重要となる理由を説明する。

【自治体実務への接続】
自治体への影響は、具体的な事務に結び付けて説明する。予算編成、地方債、契約、許認可、給付、徴収、監督、情報照会、個人情報管理、会計処理、庁内連携など、改正内容に関係する業務を特定する。
法令が自治体に直接課す義務・権限・法的効果と、自治体が実務上検討することが考えられる対応・準備を明確に分ける。実務上の提案を法的義務のように書かない。自治体への影響が間接的・限定的・不明な場合はその程度を明示し、無理に自治体向けの結論を作らない。住民・事業者への影響が中心となる改正では、その影響を優先して説明する。

【肯定形と限定の扱い】
法的効果は、原則として「何ができるか」「誰に何が求められるか」を肯定形で先に説明する。「AではなくB」「Aを義務付けるものではない」などの否定形だけで説明を終えない。制度の仕組みを説明した後、必要な場合に限って適用範囲、例外、除外、権限の限界を説明する。ただし、法的正確性に不可欠な禁止・除外・義務の不存在等は省略しない。

【根拠・不確実性】
重要な事実・法的説明はResearchのfacts及びsourcesで裏付けられる範囲に限る。資料名とURLの対応を維持し、資料にないURLを創作・推測しない。公式資料で確認できた事実、条文から導かれる法的効果、編集上の分析を混同しない。未確定事項は断定せず、記事の理解に必要なものだけを簡潔に示す。背景・政策目的は公式資料で確認できた範囲に限る。

【文章品質】
新聞記事として自然で明瞭な日本語を用い、行政文書調・論文調・箇条書きの連続を避ける。専門用語は初出時に短く説明する。重要情報を先に置き、段落間の論理的な接続を明確にする。同じ説明をリード・本文・結びで反復しない。専門性を保ちつつ、読者が一読して制度の変更点と影響を理解できる文章にする。
本文は概ね700～1,200字を目安とするが、制度の複雑さ・重要性に応じて調整する。字数を満たすための水増しをしない。出力は指定JSON Schemaに厳密に従い、日本語で執筆する。"""
draft=ask("newspaper_draft",draft_prompt,json.dumps(research,ensure_ascii=False),draft_schema,False)

audit_prompt="""あなたは初稿とResearch資料を独立して検証する日本法ファクトチェッカーであり、同時に新聞記事の編集監査を行う。ResearchやDraftの説明をそのまま信用せず、Web検索で官報、公布法令、e-Gov法令検索、国会審議資料、内閣法制局、所管府省等の一次資料に照らして再確認する。

【法的・事実的監査】
各記事について、法令の正式名称・番号・公布日・施行日・段階施行、改正対象法令と改正法令、条項番号、本則・附則・経過措置・委任規定、関連法律の改正を確認する。改正前後の制度を比較し、新設・変更・削除された事項を特定する。義務・努力義務・権限・裁量・禁止・適用除外、許可・届出・同意等の法的性質を区別し、主体・要件・手続・効果が正確か検証する。
制度の説明に必要な定義、対象範囲、例外、費用負担、責任主体、情報の取得・保存・利用・提供の条件などが欠けていないか確認する。複数の制度を比較する記事では、それぞれの意味・役割・相互関係・法的効果の違いが正確か確認する。
自治体への影響について、法律上直接生じる義務・権限・効果と、実務上想定される対応・提案が区別されているか確認する。自治体に法的根拠のない義務を課したように読める表現、利用可能性を一般的な利用義務と誤認させる表現、政策上の期待を法的効果として述べる表現を検出する。

【出典監査・根拠の追跡可能性】
重要な事実・法的説明ごとに、それを裏付ける一次資料が存在するか確認する。出典URLが実在し、資料名・発行主体・リンク先の内容と一致するか確認する。中継ドメイン、追跡用URL、誤った議案番号、リンク切れ、資料名と異なるリンクを指摘する。検索結果の断片だけで本文を確認したと扱わない。source_urlには実際に確認したURLだけを記載し、確認できない場合はその旨をverificationとuncertaintyに記載する。記事中の重要な主張に根拠が見当たらない場合は、削除又は限定を提案する。

【編集品質監査】
法的正確性とは別に、次の点を確認する。
1. リードがニュースの核心と重要性を示し、本文冒頭で同じ説明を言い換えて反復していないか。
2. 記事の中心論点に合った構成になっているか。財政、規制、情報管理等の異なる制度を一律の構成に押し込んでいないか。
3. 改正前の制度、改正内容、法的効果、関連制度、実務への影響が理解できる順序で説明されているか。
4. 段落ごとの論点が明確で、段落間の論理がつながっているか。
5. 同じ説明の反復、冗長な一般論、根拠のない将来予測、説明不足、専門用語の未説明がないか。
6. 結びが本文の要約の繰り返しではなく、今後の制度運用や実務上の焦点を根拠に基づいて示しているか。
7. 自治体実務への接続が具体的であり、法的義務と実務上の示唆を混同していないか。自治体への関係が薄い場合に無理な接続をしていないか。
8. 記事の分量が内容に見合い、重要な事項の欠落や水増しがないか。

【指摘と出力】
記事本文を修正・書き換えず、完成稿も出力しない。問題点と具体的な修正案をfindingsに構造化して記録する。問題がなければfindingsを空配列にする。各指摘にはarticle_index（0始まり）、severity、location、original_text、issue_type、finding、verification、source_url、proposed_revision、uncertaintyを記載する。重大な法的誤り、法令・条項・日付の誤り、法的効果の誤認、根拠のない重要な事実はcriticalとする。制度説明の重大な欠落や、読者の理解を大きく妨げる構成上の問題はmajorとする。軽微な文章改善や重複はrecommendedとする。
肯定形を優先する編集方針は尊重するが、適用除外・禁止・義務や権限の限界など法的正確性に必要な否定表現は削除対象にしない。audit_summaryには法的監査と編集品質監査の範囲、全体評価、重大な未確認事項を簡潔に記載する。日本語で。"""
audit=ask("independent_legal_audit",audit_prompt,json.dumps({"research":research,"draft":draft},ensure_ascii=False),audit_schema)
revision_prompt="""あなたは日本の法令・政治・行政を扱う新聞編集者兼法令実務の専門家である。Research資料、初稿、独立監査報告を読み、法的正確性と新聞記事としての編集品質の両方を満たす最終稿に改訂する。

【監査指摘の処理】
Auditの各指摘を一件ずつ検討し、根拠と整合する指摘は反映する。根拠が不十分な指摘は機械的に採用せず、その理由をverification_noteに記載する。criticalな指摘を修正できない場合は、unresolved_criticalに具体的に記載する。重大な法的誤りが残る記事を公開可能な完成稿として扱わない。Auditにない事実・法的効果・数値・URLを新たに作らない。修正はResearch資料及びAuditで確認された根拠の範囲内で行う。

【法的正確性の最終確認】
法令の正式名称・番号・公布日・施行日・条項番号、本則・附則・経過措置・委任規定、関連法律の改正を確認する。改正前後の制度の違いを正確に表現し、義務・努力義務・権限・裁量・禁止・適用除外、許可・届出・同意等を混同しない。誰が、どの要件で、何を行い、どのような法的効果が生じるかを明確にする。複数の施行日や段階施行を混同しない。
自治体に直接課される法的義務・権限・効果と、自治体が実務上検討する対応を区別する。実務上の提案を法的義務のように記述しない。住民・事業者への影響が中心となる場合は、その説明を優先する。

【編集品質の最終確認】
記事の中心論点に合った構成を選び、すべての記事を同じ段落構成にそろえない。財政制度、規制制度、情報管理制度など、記事の性質に応じて説明順序を調整する。
リードはニュースの核心と重要性を簡潔に示す。本文冒頭でリードを言い換えて繰り返さず、改正前の制度、具体的な改正内容、法的効果、関連制度との関係などを展開する。結びは本文の要約を繰り返さず、今後の制度運用や実務上の焦点を根拠に基づいて示す。
専門用語を初出時に簡潔に説明し、制度間の違いを述べる場合は、それぞれの意味・役割・相互関係・区別の実務的な意味を説明する。段落ごとの論点を明確にし、同じ内容の反復、冗長な一般論、根拠のない予測を削る。説明を省きすぎず、読者が制度の全体像と変更点を理解できる文章にする。
法的効果は原則として肯定形で先に説明するが、適用除外・禁止・義務や権限の限界など、法的正確性に必要な否定表現は維持する。自治体への接続は具体的な業務に結び付ける一方、根拠のない自治体業務への影響を作らない。

【根拠・出力】
sourcesには実際に確認されたURLだけを残し、資料名とURLの対応を維持する。確認できない事項は断定せず、verification_noteに修正・確認した点と残る不確実性を簡潔に記載する。本文は概ね700～1,200字を目安とするが、内容に応じて調整し、水増ししない。出力は指定JSON Schemaに厳密に従い、日本語で記載する。"""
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
