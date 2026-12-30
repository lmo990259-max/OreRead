"""Score frozen output against a separately prepared, explicitly scoped human reference."""
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import re

from .extraction import clean
from .export import verify,sha


def number(v,limit):
    s=clean(v)
    if not re.fullmatch(r"(?:\d{1,7}(?:\.\d{1,20})?|\.\d{1,20})",s) or Decimal(s)>limit:
        raise ValueError("标注值无效，须提供明确的非负数并检查单位")
    return format(Decimal(s).normalize(),"f")


def key(page,printed,x):
    keys={"conditions","product","element","grade","unit","recovery_pct","yield_pct","basis"}
    if not isinstance(x,dict) or set(x)!=keys or x["unit"] not in ("%","g/t"):
        raise ValueError("产品标注字段或品位单位无效")
    if x["basis"] not in ("unspecified","stage","overall"):
        raise ValueError("回收率口径无效")
    if not isinstance(x["conditions"],dict):
        raise ValueError("conditions 应为对象")
    for v in [x["product"],x["element"],*x["conditions"].keys(),*x["conditions"].values()]:
        if not isinstance(v,str) or not clean(v):
            raise ValueError("产品名、条件与组分须为非空字符串")
    return json.dumps(dict(page=page,printed_table=printed,product=clean(x["product"]),element=clean(x["element"]),
               conditions={clean(k):clean(v) for k,v in x["conditions"].items()},
               grade=number(x["grade"],100 if x["unit"]=="%" else 1e6),unit=x["unit"],
               recovery_pct=number(x["recovery_pct"],100),yield_pct=number(x["yield_pct"],100),
               basis=x["basis"]),sort_keys=True,ensure_ascii=False)


def score(data,gold):
    if (gold.get("schema")!="oreread.gold/1" or
        gold.get("source_sha256")!=data["source"]["sha256"] or not isinstance(gold.get("scope"),list)):
        raise ValueError("原始文档摘要、范围或标注版本不符")
    targets=set()
    wanted=Counter()
    actual=Counter()
    outside=0
    for table in gold["scope"]:
        p,n=table.get("page"),table.get("printed_table")
        if (type(p)!=int or p not in data["source"]["pages"] or not isinstance(n,str)
                or not n.strip() or (p,n) in targets or not isinstance(table.get("expected"),list)):
            raise ValueError("请使用已导出物理页、唯一的印刷表号及预期记录列表")
        targets.add((p,n))
        for x in table["expected"]:
            wanted[key(p,n,x)]+=1
    if not wanted:
        raise ValueError("至少需要一条人工标注的完整关系")
    for r in data["records"]:
        if r["kind"]!="product":
            continue
        p,n=r["page"],data["provenance"][r["id"]]["printed_table"]
        if (p,n) not in targets:
            outside+=1
            continue
        v=r["values"]
        values={k:v[k] for k in ("product","element","grade","recovery_pct","yield_pct","basis")}
        values.update(unit=r["units"]["grade"],conditions={k[10:]:z for k,z in v.items() if k.startswith("condition.")})
        actual[key(p,n,values)]+=1
    hits=(wanted&actual).total()
    expected=wanted.total()
    predicted=actual.total()
    return dict(metric="oreread.product-exact/1",source_sha256=gold["source_sha256"],evaluated_tables=len(targets),
                expected=expected,predicted=predicted,hits=hits,extra=predicted-hits,out_of_scope=outside,
                precision=hits/predicted if predicted else None,recall=hits/expected,f1=2*hits/(expected+predicted),
                missing=[json.loads(v) for v in (wanted-actual).elements()],
                unmatched_predictions=[json.loads(v) for v in (actual-wanted).elements()],
                training_allowed=False)


def evaluate(folder,gold_path):
    folder,gold_path=Path(folder),Path(gold_path)
    verify(folder)
    data=json.loads((folder/"records.json").read_text(encoding="utf8"))
    evidence=json.loads((folder/"provenance.json").read_text(encoding="utf8"))
    if data["source"]!=evidence["source"]:
        raise ValueError("记录与证据来源不一致")
    data["provenance"]=evidence["provenance"]
    report=score(data,json.loads(gold_path.read_text(encoding="utf-8-sig")))
    report.update(gold_sha256=sha(gold_path),manifest_sha256=sha(folder/"manifest.json"),version=data["version"])
    return report
