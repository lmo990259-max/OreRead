"""Read-only seed triage. No training records, reference answers or automatic approvals."""
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import tempfile
import unicodedata
from zipfile import ZipFile, BadZipFile

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from . import __version__

FIELDS = ("样本ID 文献 DOI/链接 页码 位置类型 位置描述 原矿类型 原矿主要元素及品位 工艺类型 "
          "流程描述 产品名称 目标元素 品位 品位单位 回收率(%) 产率(%) 证据类型 标注员 复核员 复核状态 备注").split()
DOI = re.compile(r"(?i)(?<![0-9])10\.\d{4,9}/[-._;()/:a-z0-9]+")
POOLS = ("protected", "development")
MAX_ROWS = 25000


def norm(value):
    return unicodedata.normalize("NFKC", str(value) if value is not None else "").strip()


def title(value):
    return re.sub(r"[\W_]", "", norm(value).casefold())


def doi(value):
    m = DOI.search(norm(value))
    if m:
        code = m[0].casefold().rstrip(".,;")
        while code.endswith(")") and code.count("(") < code.count(")"):
            code = code[:-1]
        return code


def member(z, suffix, limit):
    files = [x for x in z.infolist() if x.filename.endswith(suffix)]
    if len(files) != 1 or files[0].file_size > limit:
        raise ValueError(f"需恰好一份且大小合理的 {suffix}")
    return z.read(files[0])


def read_catalog(path):
    """Read only the two metadata files. Never unpack to disk or import archived code."""
    def identify(pool):
        return pool+"_sources.json"

    if path is None:
        return {}
    path = Path(path)
    if path.is_dir():
        sources = {p: json.loads((path/identify(p)).read_text(encoding="utf-8-sig")) for p in POOLS}
    else:
        with ZipFile(path) as outer:
            if any(n.endswith(identify("protected")) for n in outer.namelist()):
                sources = {p: json.loads(member(outer, identify(p), 16_000_000)) for p in POOLS}
            else:
                raw = member(outer, "离线版与独立首测.zip", 300_000_000)
                with ZipFile(BytesIO(raw)) as mid:
                    inner = member(mid, "refactor-source.zip", 120_000_000)
                del raw
                with ZipFile(BytesIO(inner)) as z:
                    sources = {p: json.loads(member(z, identify(p), 16_000_000)) for p in POOLS}
    for p,items in sources.items():
        if not isinstance(items,list) or not items or not all(isinstance(x,dict) for x in items):
            raise ValueError(f"{p} 来源目录缺失或格式无效")
    return sources


def _tokens(name, link, digest="", alias=""):
    tags = set()
    if (t := title(name)) and len(t) >= 8:
        tags.add("title:"+t)
    for s in (link, alias, name):
        if (d := doi(s)):
            tags.add("doi:"+d)
    if re.fullmatch("[a-f0-9]{64}", norm(digest).lower()):
        tags.add("sha256:"+norm(digest).lower())
    if link and not doi(link):
        url = re.sub(r"(?i)^https?://", "", norm(link)).split("#")[0].rstrip("/")
        if "." in url and "/" in url:
            tags.add("url:"+url)
    return tags


def group(rows, sources, aliases):
    """Join the same paper across copies, alternate identifiers and multiple sheets."""
    parents = {}
    def root(x):
        while parents[x] != x:
            parents[x] = parents[parents[x]]
            x = parents[x]
        return x

    def join(tags):
        start = min(tags)
        parents.setdefault(start,start)
        for x in tags:
            parents.setdefault(x,x)
            parents[root(x)] = root(start)
        return start

    entries = []
    for pool,items in sources.items():
        for x in items:
            keys = _tokens(x.get("title"),x.get("doi"),x.get("sha256"))
            if not keys:
                raise ValueError("来源目录含无有效标识的条目")
            entries.append((pool,join(keys)))
    keys_in_catalog = set(parents)
    starts = []
    for row in rows:
        alias = aliases.get(row["link"],"")
        keys = _tokens(row["name"],row["link"],row["pdf_hash"],alias)
        row["match"] = sorted({k.split(":")[0] for k in keys & keys_in_catalog})
        if alias:
            row["match"].append("alias")
        starts.append(join(keys or {f'empty:{row["row"]}'}))
    seen = defaultdict(set)
    for pool, start in entries:
        seen[root(start)].add(pool)
    groups = {}
    for row,start in zip(rows,starts):
        key = root(start)
        row["group"] = groups.setdefault(key, f"S{len(groups)+1:02d}")
        row["pool"] = next((p for p in POOLS if p in seen[key]), "unmatched" if sources else "unchecked")
        if not row["match"] and row["pool"] in POOLS:
            row["match"] = ["group"]


def evidence(fields):
    if "新闻稿" in fields["文献"]+fields["备注"]:
        return "新闻稿"
    if re.search("搜索片段|检索片段", fields["备注"]):
        return "搜索片段"
    return fields["位置类型"] or "未标明"


def metric(cell, name, unit, issues, coord):
    if cell is None or not norm(cell.value):
        issues.append(name+"缺失")
        return None
    fmt = cell.number_format.partition(";")[0]
    raw = norm(cell.value)
    if cell.data_type=="f" or ("%" in fmt and isinstance(cell.value,(int,float))):
        issues.append(coord+" 为公式或百分比格式，需核对原始口径")
        return None
    if unit == "%" and raw.endswith("%"):
        raw = raw[:-1].strip()
    if not re.fullmatch(r"\d{1,9}(?:\.\d{1,20})?|\.\d{1,20}",raw):
        issues.append(coord+" 数值待核")
        return None
    try:
        v = Decimal(raw)
        if not v.is_finite() or not 0 <= v <= (100 if unit=="%" else 1000000):
            issues.append(coord+" 数值超界")
            return None
        if isinstance(cell.value,(float,int)) and re.fullmatch(r"0(?:\.0+)?",fmt):
            digits = len(fmt.partition(".")[2])
            if round(v, digits) != v:
                issues.append(f"{coord} 底值 {v}，格式 {fmt} 显示为 {v:.{digits}f}")
    except InvalidOperation:
        issues.append(coord+" 需核对精度")
        return None
    return raw


def read_rows(wb):
    if "标注数据" not in wb.sheetnames:
        raise ValueError("缺少标注数据工作表")
    sheet = wb["标注数据"]
    if (sheet.max_row or 0)>MAX_ROWS+1 or (sheet.max_column or 0)>256:
        raise ValueError("请按文献拆分大表后分别检查")
    stream = sheet.iter_rows()
    headers = [norm(c.value) for c in next(stream,())]
    if any(headers.count(k)!=1 for k in FIELDS) or headers.count("PDF SHA256")>1:
        raise ValueError("首行需包含唯一的 21 个种子字段，详见 references/seed-audit.md")
    pos = {k:i for i,k in enumerate(headers) if k}
    rows = []
    for i,cells in enumerate(stream,2):
        if i>MAX_ROWS+1:
            raise ValueError("工作表过大")
        data = {k:norm(cells[pos[k]].value) for k in FIELDS}
        if not any(data.values()):
            continue
        issues = []
        if any(cells[pos[k]].data_type=="f" for k in FIELDS):
            issues.append("含公式，需查看原始值")
        raw_id = data["样本ID"]
        loc = evidence(data)
        page = data["页码"]
        if not re.fullmatch(r"[1-9]\d*",page):
            issues.append("缺 PDF 物理页")
            page = ""
        if not data["复核员"]:
            issues.append("缺复核员")
        if data["复核状态"] != "已定稿":
            issues.append(data["复核状态"] or "未标状态")
        for k in ["样本ID","文献","DOI/链接","产品名称","目标元素","位置描述","标注员"]:
            if not data[k]:
                issues.append("缺"+k)
        if loc in ("摘要","搜索片段","新闻稿"):
            issues.append(loc+"需升级证据")
        if data["证据类型"]!="原始实验":
            issues.append("非原始实验标记")
        if data["复核员"] and data["复核员"] == data["标注员"]:
            issues.append("标注和复核同名")
        if data["回收率(%)"] and re.search(r"基准.{0,24}(?:未明确|不明|不清)|口径.{0,8}不明",data["备注"]):
            issues.append("回收率基准未明确但已有数值")
        def number(k,unit):
            j = pos[k]
            return metric(cells[j], k.split("(")[0], unit, issues, get_column_letter(j+1)+str(i))
        unit = data["品位单位"]
        if unit not in ("%","g/t"):
            issues.append("品位单位待核")
        grade = number("品位",unit) if unit in ("%","g/t") else None
        recovery = number("回收率(%)","%")
        mass = number("产率(%)","%")
        rows.append(dict(row=i,id=raw_id,name=data["文献"],link=data["DOI/链接"],
                         pdf_hash=norm(cells[pos["PDF SHA256"]].value) if "PDF SHA256" in pos else "",
                         position=data["位置类型"],location=data["位置描述"],evidence=loc,
                         product=data["产品名称"],component=data["目标元素"],grade=grade,unit=unit,
                         recovery=recovery,mass=mass,process=data["工艺类型"],page=page,
                         status=data["复核状态"],reviewed_by=bool(data["复核员"]),issues=issues))
    if not rows:
        raise ValueError("没有非空标注行")
    return rows


def workbook_notes(wb, filename):
    findings = []
    if "抽样方案" in wb and "进度统计" in wb:
        a,b = wb["抽样方案"]["B3"].value, wb["进度统计"]["B6"].value
        if a!=b and isinstance(a,int) and isinstance(b,int):
            findings.append(f"目标不一致。抽样方案 B3 为 {a}，进度统计 B6 为 {b}。请统一目标再算完成率。")
    if "说明" in wb:
        v = re.search(r"(?i)v\d+", norm(wb["说明"]["A1"].value))
        if v and v[0].casefold() not in filename.casefold() and re.search(r"(?i)v\d+",filename):
            findings.append(f"说明 A1 标为 {v[0]}，与文件名版本不一致。请为本批保留唯一版本号。")
    return findings


def check_notes(notes, sha, rows):
    if notes is None:
        return {},{}
    if not isinstance(notes,dict) or notes.get("workbook_sha256")!=sha:
        raise ValueError("核查笔记与当前工作簿 SHA-256 不匹配")
    aliases, checks = notes.get("aliases",{}), notes.get("rows",{})
    if not isinstance(aliases,dict) or not isinstance(checks,dict):
        raise ValueError("核查笔记格式错误")
    links = {r["link"] for r in rows}
    for key,v in aliases.items():
        if not key or key not in links or not isinstance(v,str) or not DOI.fullmatch(v):
            raise ValueError("别名表应从原始链接指向已核对 DOI")
        if doi(key) and doi(key)!=doi(v):
            raise ValueError("不得覆盖已有 DOI")
    ids = Counter(r["id"] for r in rows)
    items = {r["id"]:r for r in rows}
    for key, note in checks.items():
        required = {"locator","finding","url","status"}
        if (not key or ids[key]!=1 or not isinstance(note,dict)
                or not required <= set(note) <= required | {"mass","recovery"} or
                any(not isinstance(v,str) for v in note.values())):
            raise ValueError("核查笔记须对应唯一的样本 ID 和四个文本字段")
        for k in ("mass","recovery"):
            missing = ("产率" if k=="mass" else "回收率")+"缺失"
            if k in note and (missing not in items[key]["issues"] or not note["url"].startswith("https://")
                              or not re.fullmatch(r"\d{1,3}(?:\.\d{1,15})?",note[k])
                              or Decimal(note[k])>100):
                raise ValueError("候选补值仅限有来源的缺失字段，须为 0 至 100 的百分数")
    return aliases,checks


def audit(path,catalog=None,notes=None):
    path = Path(path)
    if path.suffix.lower()!=".xlsx" or path.stat().st_size>32_000_000:
        raise ValueError("请选择 32 MB 以内的 .xlsx 种子表")
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    with ZipFile(BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist())>128_000_000:
            raise ValueError("解压后的工作簿超过 128 MB")
    wb = load_workbook(BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    try:
        rows = read_rows(wb)
        warnings = workbook_notes(wb,path.name)
    finally:
        wb.close()
    aliases,checks = check_notes(notes,sha,rows)
    sources = read_catalog(catalog)
    group(rows,sources,aliases)
    ids = Counter(r["id"] for r in rows if r["id"])
    sizes = Counter(r["group"] for r in rows)
    counts = Counter(r["pool"] for r in rows)
    if not sources:
        warnings.append("未提供历史来源目录，不能判断独立性。全部记录保持待查。")
    if any(n>8 for n in sizes.values()):
        warnings.append("超过每篇建议 8 条的来源组有 "+"、".join(g for g,n in sizes.items() if n>8)+"。")
    stats = dict(rows=len(rows),sources=len(sizes),duplicate_ids=sum(n-1 for n in ids.values()),
                 pools=dict(counts),pool_sources={k:len({r["group"] for r in rows if r["pool"]==k}) for k in counts},
                 complete=sum(all(r[k] is not None for k in ("grade","mass","recovery")) for r in rows),
                 complete_outside_protected=sum(r["pool"] not in ("protected","unchecked") and
                      all(r[k] is not None for k in ("grade","mass","recovery")) for r in rows),
                 **{k:dict(Counter(r[k] for r in rows)) for k in ("position","evidence","status","process","component")},
                 filled={k:sum(bool(r[k]) for r in rows) for k in ("page","reviewed_by","grade","mass","recovery")})
    for r in rows:
        if ids[r["id"]]>1:
            r["issues"].append("样本 ID 重复")
        r.pop("pdf_hash")
        if r["pool"]=="protected":
            if r["id"] in checks:
                raise ValueError("独立来源已隔离，不接收核查笔记")
            minimal = {k:r[k] for k in ("id","row","group","match","pool","status")}
            r.clear()
            r.update(minimal)
        elif r["id"] in checks:
            r["note"] = checks[r["id"]]
    stats["suggested"] = {k:sum(k in note for note in checks.values()) for k in ("mass","recovery")}
    return dict(schema="oreread.seed-audit/1", version=__version__, filename=path.name,
                workbook_sha256=sha,catalog={p:len(x) for p,x in sources.items()},stats=stats,
                warnings=warnings,training_allowed=False,review_required=True,gold_export=False,rows=rows)


def export_audit(path, output, catalog=None, notes_file=None):
    from .seed_report import render
    notes = json.loads(Path(notes_file).read_text(encoding="utf-8-sig")) if notes_file else None
    try:
        result = audit(path,catalog,notes)
    except BadZipFile as exc:
        raise ValueError("无法读取工作簿或目录压缩包") from exc
    output = Path(output)
    output.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="seeds-",dir=output))
    try:
        (folder/"seed-audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (folder/"seed-audit.html").write_text(render(result,notes),encoding="utf-8")
    except Exception:
        shutil.rmtree(folder)
        raise
    return folder
