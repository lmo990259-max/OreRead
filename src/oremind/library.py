"""Private local index. A digest names the exact bytes used to make every record."""
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
from threading import RLock
import pdfplumber
from oreread.documents import Library, MAX_BYTES, MAX_PAGES
from oreread.review import page_records
from orecalc.engine import rounding_range
from .bridge import Selection, link_products
from .knowledge import INDEX_VERSION, interpret, scan, lookup
from . import __version__

RENDER_LOCK=RLock()


class LibraryIndex:
    def __init__(self, folder: Path):
        self.base=folder.resolve()
        self.base.mkdir(parents=True,exist_ok=True)
        if self.base==self.base.parent:
            raise ValueError("专用资料夹不能是磁盘根目录")
        self.lock=RLock()
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS papers(
              id TEXT PRIMARY KEY,name TEXT,title TEXT,author TEXT,total INTEGER,created TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS knowledge(
              doc TEXT PRIMARY KEY,version TEXT NOT NULL,payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS pages(
              doc TEXT,page INTEGER,text TEXT,payload TEXT,PRIMARY KEY(doc,page));
            """)

    @contextmanager
    def db(self):
        conn=sqlite3.connect(self.base/"library.sqlite3",timeout=10)
        conn.row_factory=sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def papers(self):
        with self.db() as db:
            return [dict(row) for row in db.execute("SELECT * FROM papers ORDER BY rowid DESC")]

    def import_pdf(self,name,raw):
        if (not re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]{1,180}\.pdf',name or "",re.I)
                or not raw.startswith(b"%PDF-") or len(raw)>MAX_BYTES):
            raise ValueError("请选择 40 MiB 以内的普通 PDF 文件")
        key=hashlib.sha256(raw).hexdigest()
        with self.lock,self.db() as db:
            known=db.execute("SELECT id FROM papers WHERE id=?",(key,)).fetchone()
            if known:
                return dict(id=key,duplicate=True)
            try:
                with pdfplumber.open(io.BytesIO(raw)) as pdf:
                    total=len(pdf.pages)
                    if not 1<=total<=MAX_PAGES:
                        raise ValueError("文档页数超限")
                    meta=pdf.metadata or {}
                    title=str(meta.get("Title") or name)[:400]
                    author=str(meta.get("Author") or "")[:280]
                    entries=[]
                    for p in pdf.pages:
                        try:
                            txt=(p.extract_text() or "")[:40000]
                        except Exception:
                            txt=""
                        entries.append((key,p.page_number,txt))
                        p.close()
            except Exception:
                raise ValueError("无法读取原件，请检查 PDF、密码或页数限制") from None
            path=self.base/(key+".pdf")
            if not path.exists():
                with path.open("xb") as file:
                    file.write(raw)
            self.snapshot(key)
            db.execute("INSERT INTO papers(id,name,title,author,total) VALUES(?,?,?,?,?)",
                       (key,name,title,author,total))
            db.executemany("INSERT INTO pages(doc,page,text) VALUES(?,?,?)",entries)
        return dict(id=key,duplicate=False)

    def snapshot(self,key):
        if not re.fullmatch("[0-9a-f]{64}",key):
            raise ValueError("无此文献")
        raw=Library(self.base).snapshot(key+".pdf")
        if hashlib.sha256(raw).hexdigest()!=key:
            raise ValueError("本地原件已变化，停止复核")
        return raw

    def search(self,term):
        if not term.strip():
            return []
        with self.db() as db:
            rows=db.execute("""SELECT doc AS id,page,title,text FROM pages JOIN papers ON doc=id
                WHERE instr(lower(text),lower(?))>0 OR (page=1 AND instr(lower(title),lower(?))>0)
                ORDER BY title,page LIMIT 80""",(term,term))
            matches=[]
            for row in rows:
                text=row["text"]
                i=max(0,text.lower().find(term.lower())-60)
                matches.append(dict(id=row["id"],page=row["page"],title=row["title"],excerpt=text[i:i+185]))
            return matches

    def page(self,key,num,*,refresh=False):
        raw=self.snapshot(key)
        with self.lock,self.db() as db:
            row=db.execute("SELECT text,payload FROM pages WHERE doc=? AND page=?",(key,num)).fetchone()
            if not row:
                raise ValueError("物理页码超出范围")
            if row["payload"] and not refresh:
                cached=json.loads(row["payload"])
                if cached.get("engine")==__version__:
                    return cached
            with pdfplumber.open(io.BytesIO(raw)) as pdf:
                p=pdf.pages[num-1]
                entry=dict(page=num,warnings=[])
                Library.process(p,entry,"evidence",previous=pdf.pages[num-2] if num > 1 else None)
                data=page_records(entry,key)
                data.update(page=num,id=key,width=p.width,height=p.height,text=row["text"][:14000],
                            tables=entry.get("tables",[]),warnings=entry["warnings"],
                            schema="oremind.page/1",engine=__version__,training_allowed=False,review_required=True)
                db.execute("UPDATE pages SET payload=? WHERE doc=? AND page=?",
                           (json.dumps(data,ensure_ascii=False),key,num))
                return data

    def evidence_index(self, key):
        version = __version__ + "/" + INDEX_VERSION
        with self.lock, self.db() as db:
            row = db.execute("SELECT name FROM papers WHERE id=?", (key,)).fetchone()
            if not row:
                raise ValueError("请选择本机文献库内的 PDF。")
            raw = self.snapshot(key)
            cached = db.execute("SELECT payload FROM knowledge WHERE doc=? AND version=?",
                                (key, version)).fetchone()
            if cached:
                return row["name"], json.loads(cached["payload"])
            result = scan(raw)
            db.execute("INSERT OR REPLACE INTO knowledge VALUES(?,?,?)",
                       (key, version, json.dumps(result, ensure_ascii=False)))
            return row["name"], result

    def knowledge(self, request):
        interpret(request)
        if len(set(request.docs)) != len(request.docs):
            raise ValueError("请勿重复选择文献。")
        return lookup((self.evidence_index(key) for key in request.docs), request)

    def spreadsheet(self, key):
        from oreread.export import workbook
        from oreread.review import collect

        with self.db() as db:
            row = db.execute("SELECT name FROM papers WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError("文献不在当前库中。")
        # collect uses one checked snapshot. Reject changed bytes before returning a workbook.
        data = collect(self.base / (key + ".pdf"))
        if data["source"]["sha256"] != key:
            raise ValueError("原件已变化，无法导出。")
        data["source"]["file"] = row["name"]
        stream = io.BytesIO()
        workbook(data, stream)
        return stream.getvalue()

    def compare(self,pages):
        """Keep each page, condition, basis and unit independent. No imputation or pooling."""
        by_id={p["id"]:p for p in self.papers()}
        out=[]
        for ref in pages:
            if ref.id not in by_id:
                raise ValueError("文献不在当前库中")
            d=self.page(ref.id,ref.page,refresh=True)
            rows=[dict(id=r["id"],values=r["values"],units=r["units"],
                       locator=d["provenance"][r["id"]],confidence=d["confidence"][r["id"]])
                  for r in d["records"] if r["kind"]=="product"]
            warnings=list(d["warnings"])
            if len(rows)>200:
                warnings.append("该页只展示并导出前 200 条产品记录。")
            out.append(dict(id=ref.id,title=by_id[ref.id]["title"],page=ref.page,
                            products=rows[:200],warnings=warnings))
        return dict(schema="oremind.comparison/1",pages=out,aggregated=False,
                    review_required=True,training_allowed=False)

    def preview(self,key,num):
        raw=self.snapshot(key)
        with RENDER_LOCK,pdfplumber.open(io.BytesIO(raw)) as pdf:
            if not 1<=num<=len(pdf.pages):
                raise ValueError("页码不在范围内")
            pg=pdf.pages[num-1]
            ratio=min(2.6,1700/pg.width,2300/pg.height)
            if ratio<.04:
                raise ValueError("页面尺寸异常")
            out=io.BytesIO()
            pg.to_image(resolution=ratio*72,antialias=True).original.save(out,"PNG")
            return out.getvalue()

    def verify(self,key,num,body):
        req=Selection(file=key+".pdf",page=num,record_ids=body.ids,stage=body.stage,
                      analyte=body.analyte,complete=body.complete,
                      feed_grade=dict(value=body.value,unit=body.unit,source=body.source))
        if body.feed_text is not None and float(body.feed_text)!=body.value:
            raise ValueError("给矿原文与输入值不一致")
        result=link_products(req,self.page(key,num,refresh=True),key)
        if body.feed_text is None:
            return result
        evidence=result["provenance.json"]
        evidence["feed_text"]=body.feed_text
        for rid,product in zip(body.ids,result["result"]["products"],strict=True):
            row=evidence["pdf"]["records"][rid]
            if row["units"]["grade"]!=body.unit:
                continue
            values=dict(row["values"],feed_grade=body.feed_text)
            keys=("feed_grade","grade","yield_pct","recovery_pct")
            if not all(re.fullmatch(r"[0-9]{1,12}(?:[.][0-9]{1,12})?",str(values[k])) for k in keys):
                continue
            bounds=rounding_range(values)
            if bounds:
                product["rounding"]=bounds
                if not bounds["compatible"]:
                    result["warnings"].append(product["name"]+" 的原报值超出末位舍入范围，请复核给矿、单位与回收率基准。")
        return result
