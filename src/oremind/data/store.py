"""Local review journal. MCP callers only receive the three read methods."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import stat

from .sources import History, Search, Selection, encoded, fingerprint, issues, quality

APP_ID = 0x4F524431
FILE = "oredata.sqlite3"
SCHEMA = """
CREATE TABLE entries(
    origin TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
    payload TEXT NOT NULL, digest TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(origin,id,revision));
CREATE TABLE events(
    event INTEGER PRIMARY KEY, origin TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
    state TEXT NOT NULL, reviewer TEXT NOT NULL, reason TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(origin,id,revision) REFERENCES entries(origin,id,revision));
CREATE INDEX log_by_id ON events(origin,id,revision,event);
"""
VERSIONS = """
SELECT e.*,COALESCE((SELECT state FROM events d WHERE
  (d.origin,d.id,d.revision)=(e.origin,e.id,e.revision)
  ORDER BY event DESC LIMIT 1),'pending') AS state FROM entries e
"""
LATEST = VERSIONS + """ WHERE e.revision=(SELECT max(b.revision) FROM entries b
    WHERE b.origin=e.origin AND b.id=e.id) """
TRANSITIONS = {"approve":("pending","approved"),"reject":("pending","rejected"),
               "revoke":("approved","revoked")}


def _record(row):
    data = json.loads(row["payload"])
    if (fingerprint(data)!=row["digest"] or row["id"]!=data["id"] or
            row["origin"]!=data["origin"] or data["training_allowed"] is not False):
        raise ValueError("记录内容与已保存的版本摘要不符")
    return data


def _current(db,origin,key):
    return db.execute(LATEST+" AND e.origin=? AND e.id=?",(origin,key)).fetchone()


def _insert(db,record,revision):
    db.execute("INSERT INTO entries(origin,id,revision,payload,digest) VALUES(?,?,?,?,?)",
               (record["origin"],record["id"],revision,encoded(record),fingerprint(record)))


class KeyNotFound(ValueError):
    pass


class Store:
    def __init__(self,folder):
        self.root = Path(folder).resolve()
        if self.root.parent==self.root:
            raise ValueError("请选择专用资料目录")
        self.path = self.root/FILE

    def _validate_path(self):
        try:
            info = self.path.lstat()
        except OSError:
            raise ValueError("请先在本机初始化 OreData 目录") from None
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or
                getattr(info,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                self.path.resolve()!=self.path):
            raise ValueError("只允许专用目录中的普通数据库文件")

    def initialize(self):
        self.root.mkdir(parents=True,exist_ok=True)
        try:
            self.path.open("xb").close()
        except FileExistsError:
            self.check()
            return
        with self._connect(write=True,create=True) as db:
            db.executescript("BEGIN IMMEDIATE; PRAGMA application_id="+str(APP_ID)+";"+SCHEMA+"COMMIT;")

    def check(self):
        with self._connect() as db:
            db.execute("SELECT id FROM entries LIMIT 1")

    @contextmanager
    def _connect(self,write=False,create=False):
        self._validate_path()
        db = None
        try:
            mode = "rw" if write else "ro"
            db = sqlite3.connect(self.path.as_uri()+"?mode="+mode,uri=True,timeout=5,isolation_level=None)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            if not write:
                db.execute("PRAGMA query_only=ON")
            if not create:
                if db.execute("PRAGMA application_id").fetchone()[0]!=APP_ID:
                    raise ValueError("该目录不是已初始化的 OreData 数据库")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except sqlite3.Error:
            raise ValueError("资料库不可用，请检查本机文件、版本或占用情况") from None
        finally:
            if db is not None:
                db.close()  # Rolls back an unfinished transaction.

    def stage(self,rows,expected=None):
        """Only the local adapters supply validated rows. Never import a review state."""
        if not rows or len({r["origin"] for r in rows})!=1 or len({r["id"] for r in rows})!=len(rows):
            raise ValueError("请按来源分别导入，不能重复提供同一条记录")
        if expected is not None and not isinstance(expected,dict):
            raise ValueError("版本清单必须为记录编号和版本号组成的对象")
        expected = expected or {}
        fields = {"schema","id","origin","locator","conditions","condition_units",
                  "measurements","flags","training_allowed"}
        for row in rows:
            if (set(row)!=fields or row["training_allowed"] is not False or
                    row["schema"]!="oremind.record/1" or row["origin"] not in {"paper","lab"}):
                raise ValueError("只允许来源适配器生成的候选数据")
        if set(expected)-{r["id"] for r in rows}:
            raise ValueError("版本清单包含批次之外的记录")
        result = []
        with self._connect(write=True) as db:
            for r in rows:
                k,origin = r["id"],r["origin"]
                old = _current(db,origin,k)
                if k in expected and (type(expected[k]) is not int or not old or expected[k]!=old["revision"]):
                    raise ValueError("已存在新版或记录缺失，请刷新后复核")
                if old and origin=="lab" and _record(old)["locator"]["plan_id"]!=r["locator"]["plan_id"]:
                    raise ValueError("试验计划、固定条件或种子已变更，请使用新的研究编号")
                if old and _record(old)==r:
                    result.append(dict(id=k,revision=old["revision"],state=old["state"],changed=False))
                    continue
                if old and k not in expected:
                    raise ValueError(f"内容变化，需要确认 {k} 的旧版本号 {old['revision']}")
                rev = old["revision"]+1 if old else 1
                _insert(db,r,rev)
                result.append(dict(id=k,revision=rev,state="pending",changed=True))
        return result

    def decide(self,origin,key,revision,action,reviewer,reason):
        Selection(origin=origin,selection={key:revision})
        if not reviewer.strip() or not reason.strip() or len(reviewer)>100 or len(reason)>500:
            raise ValueError("请填写审核人和审核理由")
        if action=="reopen":
            before,after = ("rejected","revoked"),"pending"
        elif action not in TRANSITIONS:
            raise ValueError("不支持的审核动作")
        else:
            source,after = TRANSITIONS[action]
            before = (source,)
        with self._connect(write=True) as db:
            old = _current(db,origin,key)
            if not old or revision!=old["revision"] or old["state"] not in before:
                raise ValueError("记录已经变化或审核状态不符，请刷新后重试")
            checked = _record(old)
            if action=="reopen":
                revision += 1
                _insert(db,checked,revision)
            db.execute("INSERT INTO events(origin,id,revision,state,reviewer,reason) VALUES(?,?,?,?,?,?)",
                       (origin,key,revision,after,reviewer.strip(),reason.strip()))
        return dict(id=key,revision=revision,state=after)

    def find(self,origin,state=None,term="",limit=20,offset=0,issue=None):
        q = Search(origin=origin,state=state,term=term,limit=limit,offset=offset,issue=issue)
        sql = "SELECT * FROM ("+LATEST+" AND e.origin=?) WHERE 1"
        params = [q.origin]
        if q.state:
            sql+=" AND state=?"
            params.append(q.state)
        if q.term.strip():
            sql+=" AND instr(lower(payload),lower(?))>0"
            params.append(q.term.strip())
        if issue and ((issue=="technical_mean") != (origin=="lab")):
            raise ValueError("请选择与数据来源相符的筛选条件")
        summary, matches, total = quality([]), [], 0
        fields = ("study","run_id","unit_id") if origin=="lab" else ("page","printed_table","row","element","product","sha256")
        with self._connect() as db:
            # Count the entire filtered set without returning raw records from other pages.
            for row in db.execute(sql+" ORDER BY id",params):
                data = _record(row)
                tags = issues(data)
                if issue and issue not in tags:
                    continue
                for tag in tags:
                    summary[tag] += 1
                if offset <= total < offset+limit:
                    loc = data["locator"]
                    matches.append(dict(id=row["id"],revision=row["revision"],state=row["state"],
                                        source={k:loc[k] for k in fields},flags=data["flags"]))
                total += 1
        end = offset+len(matches)
        return dict(origin=origin,total=total,items=matches,next_offset=end if end<total else None,
                    quality=summary,training_allowed=False)

    def history(self,origin,key,offset=0,private=False):
        q = History(origin=origin,id=key,offset=offset)
        versions = []
        with self._connect() as db:
            rows = db.execute(VERSIONS+" WHERE e.origin=? AND e.id=? ORDER BY revision DESC LIMIT 6 OFFSET ?",
                              (q.origin,q.id,q.offset)).fetchall()
            if not rows:
                raise KeyNotFound("找不到指定来源的记录或版本页")
            for row in rows[:5]:
                fields = "state,created,reviewer,reason" if private else "state,created"
                decisions = db.execute("SELECT "+fields+" FROM events WHERE origin=? AND id=? AND revision=? ORDER BY event",
                                       (origin,key,row["revision"])).fetchall()
                versions.append(dict(revision=row["revision"],created=row["created"],state=row["state"],
                                     decisions=[dict(d) for d in decisions],record=_record(row)))
        return dict(id=key,origin=origin,versions=versions,next_offset=offset+5 if len(rows)>5 else None,
                    training_allowed=False)

    def export(self,origin,selection):
        q = Selection(origin=origin,selection=selection)
        result = []
        with self._connect() as db:
            for key,rev in q.selection.items():
                row = _current(db,q.origin,key)
                if not row or row["revision"]!=rev or row["state"]!="approved":
                    raise ValueError("只允许选择已通过人工复核的当前版本，整批未导出")
                result.append(dict(id=key,revision=rev,digest=row["digest"],record=_record(row)))
        return dict(schema="oremind.export/1",origin=origin,records=result,
                    quality=quality(x["record"] for x in result),
                    training_allowed=False,scope="local research review")
