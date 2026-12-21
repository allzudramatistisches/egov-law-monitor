#!/usr/bin/env python3
"""Export the weekly LIBRA archive as self-contained, offline-readable HTML files."""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data" / "columns" / "index.json"
OUTPUT = ROOT / "exports" / "weekly"
VERSION_FILE = ROOT / "VERSION"

CSS = """
:root{color-scheme:light;--navy:#14243d;--ink:#202b3a;--muted:#667386;--line:#d9e0e8;--paper:#fff;--wash:#f3f6fa}
*{box-sizing:border-box}
html{background:#e9edf2}
body{margin:0;color:var(--ink);background:var(--paper);font-family:"Yu Gothic","Meiryo","Hiragino Kaku Gothic ProN",sans-serif;line-height:1.85}
a{color:#174f86;text-decoration:underline;overflow-wrap:anywhere}
.page{max-width:920px;margin:28px auto;background:#fff;box-shadow:0 4px 24px #17283b18}
.masthead{background:var(--navy);color:#fff;padding:30px 46px 34px}
.brand{font-family:Georgia,serif;font-size:32px;letter-spacing:.12em;font-weight:700}
.brand-sub{font-size:12px;letter-spacing:.12em;color:#c9d5e3;margin-top:2px}
.issue-label{display:inline-block;margin-top:25px;padding:4px 11px;border:1px solid #8799ae;border-radius:2px;font-size:11px;letter-spacing:.12em}
h1{font-size:27px;line-height:1.45;margin:10px 0 4px;font-weight:700}
.issue-date{font-size:13px;color:#d5deea}
.main{padding:34px 46px 40px}
.issue-meta{font-size:12px;color:var(--muted);border-bottom:1px solid var(--line);padding-bottom:17px;margin-bottom:28px}
.editorial{background:var(--wash);border-left:3px solid #526b88;padding:13px 17px;margin:0 0 30px;font-size:13px}
.article{padding:0 0 34px;margin:0 0 34px;border-bottom:1px solid var(--line);break-inside:auto}
.article:last-of-type{border-bottom:0}
.article-kicker{font-size:11px;letter-spacing:.08em;color:#536b87;font-weight:700;margin-bottom:8px}
.article h2{font-size:22px;line-height:1.55;margin:0 0 14px;color:#172b45}
.tags{font-size:11px;color:var(--muted);margin:0 0 14px}
.facts{display:grid;grid-template-columns:112px 1fr;border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin:17px 0 19px;font-size:12px}
.facts dt,.facts dd{margin:0;padding:7px 9px;border-bottom:1px solid #edf0f4}
.facts dt{font-weight:700;color:#526174;background:#f7f9fb}
.facts dd{overflow-wrap:anywhere}
.lead{font-weight:700;font-size:15px;line-height:1.9;margin:0 0 18px}
.article h3{font-size:14px;color:#314b69;margin:22px 0 6px}
.article p{margin:0 0 13px;text-align:justify}
.checks{padding-left:1.4em;margin:6px 0 16px}
.checks li{margin:4px 0}
.sources{font-size:12px;padding:13px 16px;background:#f7f9fb;margin-top:20px}
.sources strong{display:block;margin-bottom:5px;color:#3b4e66}
.sources ol{margin:0;padding-left:1.5em}
.sources li{margin:4px 0}
.note{font-size:11px;color:var(--muted);margin-top:15px}
.disclaimer{font-size:11px;color:#4c5868;background:#f4f6f8;padding:12px 15px;margin-top:18px}
.footer{border-top:1px solid var(--line);padding:17px 46px 22px;color:var(--muted);font-size:10px;display:flex;justify-content:space-between;gap:16px}
.index-list{list-style:none;margin:0;padding:0}
.index-list li{padding:15px 0;border-bottom:1px solid var(--line)}
.index-list a{font-weight:700;text-decoration:none}
.index-list .sub{font-size:12px;color:var(--muted)}
@media(max-width:640px){.page{margin:0;box-shadow:none}.masthead{padding:24px 22px}.main{padding:25px 22px}.footer{padding:16px 22px;display:block}h1{font-size:23px}.article h2{font-size:19px}.facts{grid-template-columns:90px 1fr}}
@page{size:A4;margin:15mm}
@media print{
 html,body{background:#fff!important}
 body{font-size:10pt;line-height:1.7}
 .page{max-width:none;margin:0;box-shadow:none}
 .masthead{padding:12mm 12mm 10mm;print-color-adjust:exact;-webkit-print-color-adjust:exact}
 .main{padding:9mm 12mm}
 .footer{padding:5mm 12mm}
 a{color:#172b45;text-decoration:none}
 .article{break-inside:auto}
 h2,h3,.facts,.sources,.disclaimer{break-inside:avoid}
 .editorial{print-color-adjust:exact;-webkit-print-color-adjust:exact}
}
"""

def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)

def paragraphs(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    blocks = re.split(r"\n\s*\n", text)
    return "".join(f"<p>{esc(block).replace(chr(10), '<br>')}</p>" for block in blocks if block.strip())

def source_list(sources: object) -> str:
    if not isinstance(sources, list) or not sources:
        return ""
    items = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        label = esc(source.get("label") or source.get("title") or "参照資料")
        url = str(source.get("url") or "").strip()
        parsed = urlparse(url)
        if parsed.scheme == "https" and parsed.netloc:
            shown = esc(url)
            items.append(f'<li><a href="{shown}">{label}</a><br><span>{shown}</span></li>')
        else:
            items.append(f"<li>{label}</li>")
    return '<div class="sources"><strong>出典・参照資料</strong><ol>' + "".join(items) + "</ol></div>" if items else ""

def article_html(article: dict, number: int) -> str:
    title = esc(article.get("title") or "無題")
    kind = "法令コラム" if article.get("story_type") == "COLUMN" else "法令ニュース"
    tags = article.get("tags") if isinstance(article.get("tags"), list) else []
    tag_html = " ／ ".join(esc(x) for x in tags if x)
    facts = []
    for label, key in [
        ("関連法令", "law_name"),
        ("改正法令", "amendment_name"),
        ("公布日", "promulgation_date"),
        ("施行日", "enforcement_date"),
    ]:
        if article.get(key):
            facts.append(f"<dt>{label}</dt><dd>{esc(article[key])}</dd>")
    fact_html = '<dl class="facts">' + "".join(facts) + "</dl>" if facts else ""
    lead = paragraphs(article.get("lead") or article.get("overview"))
    body_parts = []
    if article.get("body"):
        body_parts.append(paragraphs(article["body"]))
    else:
        for heading, key in [
            ("背景", "background"),
            ("制度の内容", "legal_effect"),
            ("自治体実務への影響", "local_government_impact"),
        ]:
            if article.get(key):
                body_parts.append(f"<h3>{heading}</h3>" + paragraphs(article[key]))
        checks = article.get("checks")
        if isinstance(checks, list) and checks:
            body_parts.append("<h3>実務上の確認事項</h3><ul class='checks'>" +
                              "".join(f"<li>{esc(item)}</li>" for item in checks) + "</ul>")
        for heading, key in [
            ("確認状況", "fact_status"),
            ("留意点", "analysis_caveat"),
        ]:
            if article.get(key):
                body_parts.append(f"<h3>{heading}</h3>" + paragraphs(article[key]))
    ending = paragraphs(article.get("ending"))
    note = paragraphs(article.get("verification_note"))
    disclaimer = article.get("disclaimer") or (
        "本記事はAIによる自動生成記事です。法令の適用や実務上の判断に当たっては、必ず法令本文、官報及び関係機関の公表資料を確認してください。"
        if article.get("ai_generated") else ""
    )
    return f"""
<section class="article">
  <div class="article-kicker">{number:02d}　{kind}　／　重要度：{esc(article.get("importance") or "—")}</div>
  <h2>{title}</h2>
  {f'<div class="tags">{tag_html}</div>' if tag_html else ''}
  {fact_html}
  {f'<div class="lead">{lead}</div>' if lead else ''}
  {''.join(body_parts)}
  {ending}
  {source_list(article.get("sources"))}
  {f'<div class="note"><strong>確認メモ：</strong>{note}</div>' if note else ''}
  {f'<div class="disclaimer">{esc(disclaimer)}</div>' if disclaimer else ''}
</section>"""

def issue_html(issue: dict, version: str) -> str:
    issue_id = str(issue.get("id") or "日付不明")
    articles = issue.get("articles") if isinstance(issue.get("articles"), list) else []
    article_blocks = "".join(article_html(a, i) for i, a in enumerate(articles, 1) if isinstance(a, dict))
    editorial = paragraphs(issue.get("editorial_note"))
    generated = esc(issue.get("generated_at") or "記録なし")
    period = esc(issue.get("period") or "記録なし")
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="generator" content="LIBRA weekly HTML exporter"><title>LIBRA WEEKLY {esc(issue_id)}</title>
<style>{CSS}</style></head><body>
<div class="page">
<header class="masthead">
  <div class="brand">LIBRA</div><div class="brand-sub">法令改正モニター</div>
  <div class="issue-label">WEEKLY REPORT</div>
  <h1>今週の法令改正</h1><div class="issue-date">{esc(issue_id)} 号</div>
</header>
<main class="main">
  <div class="issue-meta">対象期間：{period}<br>生成日時：{generated}　／　掲載記事：{len(articles)}本　／　LIBRA ver.{esc(version)}</div>
  {f'<div class="editorial"><strong>編集ノート</strong>{editorial}</div>' if editorial else ''}
  {article_blocks if article_blocks else '<p>この記事号には掲載記事がありません。</p>'}
</main>
<footer class="footer"><span>LIBRA 法令改正モニター</span><span>AI生成記事・参考情報 ／ ver.{esc(version)}</span></footer>
</div></body></html>
"""

def index_html(issues: list[dict], version: str) -> str:
    rows = []
    for issue in issues:
        issue_id = str(issue.get("id") or "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", issue_id):
            continue
        count = len(issue.get("articles") or [])
        rows.append(f'<li><a href="LIBRA_WEEKLY_{esc(issue_id)}.html">{esc(issue_id)} 号</a>'
                    f'<div class="sub">{count}本の記事　／　生成日時：{esc(issue.get("generated_at") or "記録なし")}</div></li>')
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LIBRA WEEKLY アーカイブ</title><style>{CSS}</style></head><body><div class="page">
<header class="masthead"><div class="brand">LIBRA</div><div class="brand-sub">法令改正モニター</div>
<div class="issue-label">WEEKLY ARCHIVE</div><h1>週刊記事アーカイブ</h1><div class="issue-date">LIBRA ver.{esc(version)}</div></header>
<main class="main"><p>各号のHTMLファイルは単独で閲覧できます。端末に保存した後は、インターネット接続なしで本文を確認できます。</p>
<ul class="index-list">{''.join(rows) if rows else '<li>アーカイブはまだありません。</li>'}</ul></main>
<footer class="footer"><span>LIBRA 法令改正モニター</span><span>Offline HTML archive</span></footer></div></body></html>"""

def main() -> None:
    if not ARCHIVE.exists():
        raise SystemExit(f"Archive not found: {ARCHIVE}")
    data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    issues = data.get("issues", [])
    if not isinstance(issues, list):
        raise SystemExit("Invalid archive: issues must be a list")
    version = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "unknown"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    valid_ids = {
        str(issue.get("id"))
        for issue in issues
        if isinstance(issue, dict) and re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", str(issue.get("id") or ""))
    }
    for stale in OUTPUT.glob("LIBRA_WEEKLY_*.html"):
        stale_id = stale.stem.removeprefix("LIBRA_WEEKLY_")
        if stale_id not in valid_ids:
            stale.unlink()
    exported = 0
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        issue_id = str(issue.get("id") or "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", issue_id):
            print(f"Skip invalid issue id: {issue_id!r}")
            continue
        target = OUTPUT / f"LIBRA_WEEKLY_{issue_id}.html"
        target.write_text(issue_html(issue, version), encoding="utf-8")
        exported += 1
    (OUTPUT / "index.html").write_text(index_html(issues, version), encoding="utf-8")
    print(f"Exported {exported} standalone weekly HTML file(s) to {OUTPUT.relative_to(ROOT)}")

if __name__ == "__main__":
    main()
