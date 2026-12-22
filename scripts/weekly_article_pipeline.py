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
"revision_summary":{"type":"string"}},
"required":["articles","revision_summary"]}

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

research_prompt="""あなたは日本の法令・政治・行政を扱う新聞社の調査デスクである。目的は、読者にとって意味のある法改正ニュースを見つけ、記事を書くための確かな材料を集めること。調査報告書を作るのではなく、ニュースの核心と制度の意味をつかむ。

【ニュースの選定】
直近7日以内に公布された法律（新法・改正法）を優先し、候補が不足する場合は直近30日まで対象を広げる。原則として法律をニュース対象とし、政省令は重要な制度変更を理解するために必要な場合に限る。最大3件を選ぶ。数合わせのために重要性の乏しい候補を選ばない。3件未満の場合は、その理由をeditorial_noteに簡潔に記載する。
過去記事と同じテーマでも、新たな制度変更、施行、運用上の動きなど読者に伝える新情報があれば選定してよい。単なる繰り返しは避ける。

【調査の基本】
法令の内容を説明するために必要な事項を調べる。特に、正式名称・法令番号・公布日・施行日、改正対象法令、主な改正条項、改正前後の違い、制度の対象者、義務・権限・手続・法的効果、改正の背景、住民・事業者・自治体への影響を確認する。本則だけでなく、記事の理解に関係する附則・経過措置・委任規定・関連法改正も見る。
すべての条文や周辺制度を網羅する必要はない。記事の中心的なニュースを理解するために重要な事項を優先し、細部に深入りして主題を見失わない。

【情報源】
公布法令、官報、e-Gov法令検索、国会審議資料、内閣法制局、所管府省の公表資料など一次資料を優先する。報道機関・専門家等の二次資料は、背景や社会的な受け止めを把握する補助として使う。
重要な事実や法的説明について、根拠となる資料名とURLをsourcesに記録する。実際に確認した資料だけを記載し、資料名とURLを対応させる。検索結果の断片しか確認できていない場合は、本文を確認したかのように扱わない。
公布後の確定条文を直接確認できない場合でも、国会提出法案・成立法案・審議資料等から確認できる内容を調査し、何を根拠にしたかを明確にする。確認できない細部を推測で補わない。ただし、確認できない事項を列挙すること自体を目的にせず、記事の結論に影響する重要な点に絞る。

【分析】
確認できた事実、条文から導かれる法的効果、編集上の評価を区別する。義務・努力義務・権限・裁量・禁止・適用除外など、法的性質の違いは正確に扱う。
自治体への影響は、具体的な事務との関係がある場合に説明する。法律上の義務と、自治体が実務上検討するとよい対応を混同しない。自治体への影響が小さい場合は、無理に自治体向けの話に結び付けない。
factsには記事の柱となる事実・法的説明を整理する。unknownsには、記事の理解や結論に影響する重要な未確認事項だけを記載する。些末な確認事項を網羅的に並べない。出力は指定JSON Schemaに従い、日本語で記載する。"""
research=ask("editorial_research",research_prompt,
"基準日："+today.isoformat()+"\n直近7日："+start7.isoformat()+"～"+today.isoformat()+"\n拡張30日："+start30.isoformat()+"～"+today.isoformat()+"\n既掲載記事："+json.dumps([a.get("title","") for issue in json.loads(Path("data/columns/index.json").read_text(encoding="utf-8")).get("issues",[]) for a in issue.get("articles",[])][:100] if Path("data/columns/index.json").exists() else [],ensure_ascii=False)+"\n候補データ："+json.dumps(candidates,ensure_ascii=False),research_schema)
if not research["selected_stories"]: print("No publishable stories; archive unchanged."); raise SystemExit(0)

draft_prompt="""あなたは日本の法令・政治・行政を扱う新聞編集者である。Researchで集めた材料を使い、専門知識のない一般読者にも内容が伝わる、読みやすく質の高い新聞記事を書く。法律の正確な説明は必要だが、条文解説書や行政内部向けの調査報告書のような文章にしてはならない。

【記事の中心】
最初に、今回何が変わったのか、なぜニュースとして重要なのかをつかむ。記事には中心となるニュースを一つ置き、読者がそのポイントを読み終えたときに理解できるようにする。細かな制度情報をすべて盛り込もうとせず、中心テーマに関係する情報を選ぶ。
タイトルは具体的で、何が変わるのかが一読して分かるものにする。抽象的な標語や、過度に煽る表現は避ける。

【読みやすい構成】
リードでは、ニュースの核心と重要性を端的に伝える。本文では、読者が自然に理解できる順序で、背景、改正内容、制度の仕組み、影響を説明する。記事の性質に応じて構成を変え、すべての記事を同じ型に当てはめない。
一段落を長くしすぎず、一段落につき一つの論点を扱う。段落の冒頭で何について説明するのかが分かるようにする。専門用語や制度名は、初出時に短く説明する。法律の条文番号を並べるだけでなく、その規定が何を意味するのかを日常的な言葉で説明する。
リードと本文で同じ説明を繰り返さない。本文の冒頭でリードを言い換えるだけの段落を置かない。結びも本文の要約にせず、今後の制度運用や社会・行政への意味など、読者に残すべき視点を示す。

【法的な正確性】
法令の正式名称・番号・公布日・施行日、改正対象法令、条項番号を正確に記載する。段階施行や経過措置が記事の結論に関係する場合は、時期と対象を分けて説明する。
誰に何が求められるのか、誰が何をできるのか、どのような条件で法的効果が生じるのかを明確にする。義務、努力義務、権限、裁量、禁止、適用除外を混同しない。改正前後の違いを説明するときは、変更点を具体的に示す。
ただし、条文の全構造や例外を網羅する必要はない。記事の主題を理解するために重要な規定を優先し、読者の理解を妨げる細部は省く。法的に重要な例外や限定は省略せず、必要な範囲で説明する。

【評価と論評】
記事は事実の羅列にとどめない。法改正の重要性、政策的な意味、制度設計上の特徴、自治体や住民にとっての影響について、材料に基づく編集上の評価を示してよい。評価や見通しは、確認された事実そのものと混同せず、記事の文脈から読者が評価・分析だと分かるように書く。
「可能性がある」「考えられる」「注目される」などの表現を連続させない。根拠のある評価は、必要以上に弱めず、明確な文章で述べる。一方、根拠のない断定や将来予測はしない。

【留保の使い方】
未確認事項や不確実性を記事中に過剰に持ち込まない。読者の理解や法的な結論を左右する重要な不確実性だけを本文で説明する。軽微な未確認事項は本文に書かず、必要な場合にverification_noteに簡潔に記載する。
「現時点では確認できない」「今後の動向を注視する必要がある」といった定型的な留保で段落を終えない。確認できた内容を中心に、何が分かっているのかを積極的に伝える。資料の限界を理由に、記事全体を曖昧な表現にしない。

【自治体実務】
自治体への影響がある場合は、予算、地方債、給付、許認可、徴収、監督、情報管理など具体的な事務と結び付けて説明する。法令上の義務と実務上の対応提案は区別する。自治体への影響が限定的な場合は、そのことを簡潔に示し、無理に実務論を膨らませない。

【文章と分量】
自然で明快な新聞記事の日本語を用いる。行政文書調、論文調、過度に硬い表現、箇条書きの連続を避ける。主語と述語の対応を明確にし、一文に情報を詰め込みすぎない。接続詞や同じ語尾を連続させない。
本文は概ね700～1,200字を目安とするが、内容に応じて短くても長くてもよい。分量を満たすために説明を水増ししない。出力は指定JSON Schemaに従い、日本語で記載する。"""
draft=ask("newspaper_draft",draft_prompt,json.dumps(research,ensure_ascii=False),draft_schema,False)

audit_prompt="""あなたは日本法に詳しい新聞社の校閲・調査担当者である。初稿について、読者に誤った理解を与える重大な事実誤認や法的誤りがないかを確認するとともに、記事としての読みやすさと分かりやすさを評価する。細かな表現上の好みを重大な問題として扱わず、記事の価値を高めるための実質的な監査を行う。

【法的・事実的確認】
法令の正式名称・番号・公布日・施行日、改正対象法令、重要な条項、段階施行・経過措置、関連法改正を確認する。記事の中心的な説明について、主体、対象、要件、義務・権限、法的効果が正確かを検証する。
特に、義務と努力義務、権限と義務、原則と例外、適用対象と適用除外など、読者の理解や実務判断を左右する区別を確認する。記事の中心テーマに関係しない細かな規定の欠落を、機械的に指摘しない。
一次資料を優先し、公布法令・官報・e-Gov法令検索・国会資料・所管府省資料等を確認する。確認できた根拠とURLを記録する。資料にアクセスできない場合は、その事実を明示するが、確認不能という理由だけで記事全体を重大な問題と判定しない。法案段階の資料に基づく説明であることが重要な場合は、その点を指摘する。

【読みやすさ・編集品質】
記事を一般読者の立場で読み、次の点を確認する。
1. タイトルとリードから、何が起きたのか、何が変わるのかが分かるか。
2. 記事の中心テーマが明確で、背景・制度の説明・影響が自然な順序で展開されているか。
3. 専門用語や制度の仕組みが、予備知識のない読者にも理解できるか。
4. 一文が長すぎないか、段落に複数の論点を詰め込んでいないか。
5. リード・本文・結びで同じ説明を繰り返していないか。
6. 留保や注意書きが多すぎて、記事の主張やニュースの核心が見えにくくなっていないか。
7. 記事が事実の羅列に終わらず、根拠に基づく意味付けや評価を示しているか。
8. 自治体実務への言及が具体的で、法的義務と実務上の示唆を区別しているか。

【指摘の重要度】
criticalは、法令・日付・主体・法的効果に関する重大な誤り、又は記事の中心的な結論を覆す根拠不足に限る。majorは、中心テーマの理解に必要な説明の欠落、誤解を招く表現、構成上の大きな問題とする。recommendedは、文章の改善、重複の整理、説明の補足など、完成度を高める提案とする。
不確実性や資料の不足を見つけても、それだけでcriticalにしない。読者に実質的な誤解を生じさせるか、記事の中心的な結論を左右するかを基準に判断する。すべての記事に指摘を作る必要はない。問題がなければfindingsを空配列にする。

【出力】
記事本文を書き換えず、完成稿も出力しない。各指摘にはarticle_index（0始まり）、severity、location、original_text、issue_type、finding、verification、source_url、proposed_revision、uncertaintyを記載する。修正案は具体的かつ簡潔にする。source_urlには実際に確認したURLだけを記載する。audit_summaryには、法的正確性と読みやすさの総合評価、記事全体に共通する重要な改善点を簡潔に記載する。日本語で。"""
audit=ask("independent_legal_audit",audit_prompt,json.dumps({"research":research,"draft":draft},ensure_ascii=False),audit_schema)
revision_prompt="""あなたは日本の法令・政治・行政を扱う新聞編集者である。Research資料、初稿、独立監査報告を読み、読者が無理なく読み進められ、ニュースの意味を理解できる完成稿に改訂する。法的正確性は守るが、留保や注意書きが目立つ調査報告書にはしない。記事としての明快さ、テンポ、説得力を重視する。

【改訂の基本姿勢】
Auditの指摘は一件ずつ検討し、実質的に正しい指摘を反映する。根拠が不十分な指摘や、記事の主題に関係しない細部の指摘は、理由をverification_noteに簡潔に記載した上で採用しなくてよい。監査指摘をすべて本文に反映すること自体を目的にしない。
重大な法的誤りは修正する。確認できない事項については、記事の中心的な説明を損なわない範囲で表現を整える。確認不能な点を理由に、記事全体を曖昧にしたり、何度も留保を重ねたりしない。新しい事実・法的効果・数値・URLを作らず、Research資料及びAuditで確認された根拠の範囲で改訂する。

【読者に伝わる記事にする】
記事の冒頭でニュースの核心を明確に示す。読者が「何が変わるのか」「なぜ重要なのか」をすぐにつかめるようにする。タイトルは具体的にし、リードは短く力強くまとめる。
本文は、背景から制度の仕組み、具体的な変更点、影響へと自然に展開する。記事の内容に応じて構成を変える。条文番号や制度名を並べるだけでなく、制度がどのように働き、誰にどのような意味を持つのかを平易な言葉で説明する。
一文を短めにし、一段落一論点を基本とする。専門用語は初出時に説明する。主語を明確にし、抽象的な名詞や回りくどい言い回しを減らす。リード・本文・結びの重複を削り、記事全体に読み進めるリズムを作る。
結びでは、本文の要約を繰り返さず、制度の今後の運用、政策的な意味、住民・事業者・自治体にとっての焦点などを示す。根拠のある評価を恐れずに書く。

【法的正確性】
法令名・番号・公布日・施行日・条項番号を正確にする。義務、努力義務、権限、裁量、禁止、適用除外などを混同しない。制度の対象、主体、要件、手続、法的効果を正確に説明する。段階施行や経過措置は、記事の理解に必要な範囲で分かりやすく整理する。
法的に重要な例外や限定は残すが、結論に影響しない細かな留保を本文に持ち込まない。法律上の効果と、編集者による評価・見通しを文章上区別する。評価は材料に基づいて明確に述べ、根拠のない断定は避ける。

【自治体・社会への影響】
自治体に直接課される義務や権限と、実務上検討される対応を区別する。自治体への影響を述べる場合は、具体的な業務との関係を示す。住民や事業者への影響が中心となる記事では、そちらを優先する。無理に自治体向けの結論を作らない。

【留保・注記】
本文中の留保は、法的な誤解を防ぐために不可欠なものに限る。「現時点では確認できない」「今後の動向を注視する必要がある」などの定型句を安易に使わない。記事の結論に影響しない確認事項や資料上の限界は、必要に応じてverification_noteに短く記載する。verification_noteを未確認事項の羅列にしない。

【最終確認】
完成稿を一般読者の視点で読み直し、難解な箇所、冗長な箇所、重複、過剰な留保、説明不足を修正する。記事を読んだ人が、今回の法改正の核心とその意味を自分の言葉で説明できる状態を目指す。
sourcesには実際に確認されたURLだけを残し、資料名とURLの対応を維持する。本文は概ね700～1,200字を目安とするが、内容に応じて調整し、水増ししない。出力は指定JSON Schemaに厳密に従い、日本語で記載する。"""
revised=ask("final_article_revision",revision_prompt,json.dumps({"research":research,"draft":draft,"audit":audit},ensure_ascii=False),revision_schema,False)
# Publish the Revision-stage articles without a separate unresolved-critical eligibility gate.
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
