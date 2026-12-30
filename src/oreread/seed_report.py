"""Self-contained, locally filterable review report, with escaped workbook fields."""
from base64 import b64encode
from collections import Counter
from html import escape
import json
from urllib.parse import urlsplit


POOLS = {"protected":"独立来源隔离","development":"历史开发已见","unmatched":"未匹配到历史来源","unchecked":"未检查历史来源"}


def esc(x):
    return escape(str(x),quote=True)


def source_link(url):
    try:
        parts = urlsplit(url)
        if (parts.scheme!="https" or not parts.hostname or parts.username or parts.password or
                "\\" in url or any(c.isspace() for c in url)):
            return ""
        return f'<a href="{esc(url)}" rel="noopener noreferrer" target="_blank">核对原文 ↗</a>'
    except ValueError:
        return ""


def status(row):
    if row["pool"]=="protected":
        return "隔离"
    return row.get("note",{}).get("status","待查")


def one_row(r):
    pool = r["pool"]
    tag = status(r)
    head = (f'<article id="row{r["row"]}" data-pool="{pool}" data-tag="{esc(tag)}">'
            f'<div class="meta"><b>{esc(r["id"] or "无编号")}</b><span>第 {r["row"]} 行</span>'
            f'<span>{r["group"]} · {POOLS[pool]}</span><span>原表 {esc(r["status"])}</span>'
            f'<strong>{esc(tag)}</strong></div>')
    if pool=="protected":
        return head+'<p>整篇文献隔离。此处仅保留定位与来源匹配信息。</p></article>'
    note = r.get("note",{})
    def measurement(key,unit="%"):
        return "—" if r[key] is None else esc(r[key])+esc(unit)
    data = (f'<section><h3>{esc(r["product"])} · {esc(r["component"])}</h3>'
            f'<div class="numbers"><span>品位 <b>{measurement("grade",r["unit"])}</b></span>'
            f'<span>回收率 <b>{measurement("recovery")}</b></span>'
            f'<span>产率 <b>{measurement("mass")}</b></span></div>'
            f'<p class="muted">{esc(r["name"])} · 原标注依据为{esc(r["evidence"])}'
            f'（{esc(r["location"])}）</p></section>')
    check = ""
    if note:
        proposals = "　".join(name+" "+esc(note[k])+"%" for k,name in
                              (("mass","产率"),("recovery","回收率")) if k in note)
        badge = f'<p class="proposal">候选补值　{proposals}</p>' if proposals else ""
        check = (f'<section class="evidence"><b>{esc(note["locator"])}</b>'
                 f'{badge}<p>{esc(note["finding"])}</p>{source_link(note["url"])}</section>')
    match = " / ".join(r["match"])
    issues = " · ".join(r["issues"]) or "请核对独立双标和仲裁记录"
    return (head+'<div class="pair">'+data+check+'</div>'
            f'<footer>{esc(issues)}{" · 匹配 "+esc(match) if match else ""}</footer></article>')


def distribution(counts):
    return "　".join(esc(k or "空白")+" "+str(n) for k,n in counts.items())


def download(data,label,filename):
    blob = json.dumps(data,ensure_ascii=False,indent=2).encode("utf-8")
    return f'<a class="button" download="{filename}" href="data:application/json;base64,{b64encode(blob).decode()}">{label}</a>'


def options(pairs):
    return "".join(f'<option value="{esc(k)}">{esc(v)}</option>' for k,v in pairs)


def render(a,notes=None):
    s = a["stats"]
    n = s["rows"]
    filled = s["filled"]
    pools = s["pools"]
    tags = Counter(status(r) for r in a["rows"])
    catalog = a["catalog"]
    catalog_text = (f'已对照 {catalog["protected"]} 条独立来源索引和 {catalog["development"]} 条开发来源索引。'
                    if catalog else "未加载历史来源目录。")
    downloads = download(a,"保存核查明细","seed-audit.json")
    if notes:
        downloads += download(notes,"保存核查笔记","seed-notes.json")
    blocks = "".join(f'<div><b>{v}</b><span>{k}</span></div>' for k,v in (
        ("非空记录",n),("来源组",s["sources"]),("三项数值齐全",s["complete"]),
        ("原表已定稿",s["status"].get("已定稿",0))))
    bars = "".join(f'<div class="bar"><span>{POOLS[k]}</span><progress max="{n}" value="{pools[k]}"></progress>'
                   f'<b>{pools[k]} 条 · {s["pool_sources"][k]} 组</b></div>' for k in POOLS if k in pools)
    warnings = "".join(f"<li>{esc(x)}</li>" for x in a["warnings"])
    notices = f'<ul>{warnings}</ul>' if warnings else ''
    outside = (f'排除独立来源后，三项数值齐全的有 <b>{s["complete_outside_protected"]}</b> 条。'
               if catalog else "")
    counts = "".join(f"<p><b>{name}</b>　{distribution(s[k])}</p>"
                     for k,name in (("status","原表状态"),("evidence","原标注依据"),("process","工艺类型"),("component","目标组分")))
    proposal_line = (f'<p class="proposal">根据原文找到候选补值，产率 {s["suggested"]["mass"]} 处，回收率 '
                     f'{s["suggested"]["recovery"]} 处。搜索“候选补值”逐条查看，尚未写回原表。</p>'
                     if any(s["suggested"].values()) else "")
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><title>OreRead · 种子数据复核</title>
<style>{STYLE}</style></head><body><main>
<header><div class="eyebrow">ORE READ　/　{esc(a['version'])}　 ·　 本地复核</div>
<h1>种子数据复核</h1><div class="filename">{esc(a["filename"])}　·　标注数据</div>
<div class="blocks">{blocks}</div></header>
<div class="overview"><section><h2>哪些文献需要隔离</h2>{bars}
<p>{catalog_text}未匹配项仍需核对别名、译名与版本。本次已查阅的来源不再用于新的独立盲测。</p>
<p>{outside}三项指品位、回收率和产率。齐全只表示有可读取的数值，无法证明提取正确。</p>
</section><section><h2>原表还缺什么</h2>
<p>品位 {filled['grade']}/{n}　回收率 {filled['recovery']}/{n}　产率 {filled['mass']}/{n}</p>
<p>物理页码 {filled['page']}/{n}　复核员 {filled['reviewed_by']}/{n}　重复 ID {s['duplicate_ids']}</p>
{counts}{notices}</section></div>
<section class="guide"><h2>逐条核对</h2>{proposal_line}
<p>下方数字来自原表，横线表示缺值或无法确认。原文核查笔记与原标注分开展示，不能直接用于评分或训练。先核对 PDF 物理页和表行，再确认作业或全流程回收率。两人独立标注有分歧时，记录仲裁依据。</p>
<p>同一产品如果按多个组分分行，汇总产率时只计一次。按原表位置和备注识别摘要、片段与新闻稿。来源判定优先隔离，按 DOI、完整规范题名、文件摘要及人工核对的别名归组。</p>
<p class="muted">{distribution(tags)}</p>
</section>
<div class="filters" hidden><input id="query" type="search" placeholder="查编号、元素、原文或问题" aria-label="搜索">
<select id="pool" aria-label="来源组"><option value="">全部来源</option>{options((k,POOLS[k]) for k in pools)}</select>
<select id="tag" aria-label="核查分类"><option value="">全部核查分类</option>{options((k,k) for k in tags)}</select>
<button id="reset">重置</button><b id="count" aria-live="polite">{n} / {n}</b></div>
<noscript>当前按原行号展示全部记录，可用浏览器搜索。</noscript>
{"".join(one_row(r) for r in a["rows"])}
<section class="end"><h2>复核记录</h2><p>工作簿 SHA-256　<code>{a["workbook_sha256"]}</code></p>
<p>明细包含非隔离行的预标注，请仅在内部使用。核查笔记仅适用于完全相同的工作簿。原文件未写入。已隔离的行不列数值。</p>
{downloads}<a class="button" href="#">返回顶部</a></section>
</main><script>{SCRIPT}</script></body></html>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f4ee;color:#173533;font:15px/1.7 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1120px;margin:auto;padding:25px 22px 62px;overflow-wrap:anywhere}
header{background:#123d39;color:white;padding:35px 38px 28px;border-radius:18px}
.eyebrow,.filename{color:#c2ded0;font-size:13px;letter-spacing:.04em}h1,h2,h3,p{margin:0 0 10px}
h1{font-size:clamp(27px,5vw,40px);margin:9px 0 0}h2{font-size:20px}h3{font-size:18px}
.blocks{display:grid;grid-template-columns:repeat(4,1fr);gap:15px;margin-top:24px}
.blocks div{border-top:1px solid #ffffff5e;padding-top:8px}.blocks b{font-size:32px;display:block;line-height:1.4}
.blocks span{font-size:14px;color:#e6f3ee}
.overview,.pair{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.overview section,.guide,.end,article{background:white;border:1px solid #dbdfda;border-radius:14px;margin-top:14px;padding:21px 24px}
.bar{display:grid;grid-template-columns:8.5em 1fr 7.3em;align-items:center;font-size:14px;gap:10px;margin:13px 0}
progress{width:100%;height:11px;accent-color:#2a7666}.bar b{text-align:right}
li{margin-bottom:4px;color:#92491f}ul{padding-left:20px;margin-bottom:0}.filters{position:sticky;top:0;z-index:2;background:#f5f4eef7;padding:12px 0;margin-top:3px;gap:10px;align-items:center;flex-wrap:wrap}
.filters:not([hidden]),.meta,.numbers{display:flex;flex-wrap:wrap;align-items:center}
input,select,button,.button{color:#163f3b;background:white;border:1px solid #b9cac4;border-radius:8px;padding:10px;font:inherit;font-size:14px}
input{flex:1;min-width:120px}button,.button{cursor:pointer;background:#15544b;color:white}.button{margin:5px 9px 0 0;display:inline-block;text-decoration:none}
.meta,.numbers{gap:7px 17px}.meta{color:#506660;font-size:13px;margin-bottom:14px}.meta b{font-size:16px;color:#183e37}
strong{margin-left:auto;color:#155c50;background:#e2f2e9;padding:3px 12px;border-radius:8px}
article[data-tag="数值冲突"] strong,article[data-tag="基准待核"] strong{color:#9a451c;background:#ffecd9}
article[data-pool="protected"]{background:#ecefeb}article[data-pool="protected"] .meta{margin-bottom:4px}
article[data-pool="protected"] p{margin:0;font-size:13px}
.numbers b{font-variant-numeric:tabular-nums}.numbers{font-size:15px}.evidence{border-left:3px solid #bb7048;padding-left:16px}
.proposal{background:#eef6ee;color:#164e42;padding:7px 10px;border-radius:7px;font-weight:600}
.evidence p{margin:5px 0}.muted,footer{font-size:13px;color:#526761}.muted{margin:10px 0 0}footer{border-top:1px solid #e4e9e6;margin-top:14px;padding-top:10px}
a{color:#086459;font-weight:600}code{font-size:12px}
@media(max-width:760px){main{padding:10px 10px 45px}header,.guide,.overview section,.end,article{padding:17px}
.overview,.pair{display:block}.blocks{grid-template-columns:repeat(2,1fr)}.evidence{margin-top:15px}.bar{font-size:12px;gap:5px}
input{flex-basis:100%}select,button,input{padding:7px}.filters{gap:5px}.filters b{font-size:12px}
.meta,.numbers{gap:6px 11px}.filters{position:static}.meta strong{margin-left:0}}
@media print{.filters,.button{display:none!important}article{break-inside:avoid}.overview,.pair{display:block}.evidence{margin-top:10px}
header{background:white;color:black}.eyebrow,.filename,.blocks span{color:#333}main{padding:0}body{font-size:11pt}}
"""
SCRIPT = """
const byId=id=>document.getElementById(id);
const rows=[...document.querySelectorAll('article')];
const inputs=['query','pool','tag'].map(byId);
function filter(){
 const [q,p,t]=inputs.map(x=>x.value.trim().toLowerCase());
 let total=0;
 for(const row of rows){
  row.hidden=!!((p&&p!==row.dataset.pool)||(t&&t!==row.dataset.tag.toLowerCase())||
    (q&&!row.textContent.toLowerCase().includes(q)));
  if(!row.hidden) total++;
 }
 byId('count').textContent=total+' / '+rows.length;
}
for(const field of inputs) field.addEventListener('input',filter);
byId('reset').addEventListener('click',()=>{for(const x of inputs)x.value='';filter()});
document.querySelector('.filters').hidden=false;
filter();
"""
