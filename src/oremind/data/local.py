"""Explicit local workflows. MCP does not expose these commands."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import unicodedata

from .sources import lab_rows, paper_rows, fingerprint
from .store import KeyNotFound, Store


def display(obj):
    raw = json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)
    return "".join(c if c=="\n" or unicodedata.category(c) not in {"Cc","Cf","Zl","Zp"}
                   else f"\\u{ord(c):04x}" for c in raw)


def _pairs(pairs):
    result = {}
    for k,v in pairs:
        if k in result:
            raise ValueError("JSON 键重复，请核对原文件")
        result[k] = v
    return result


def load_input(path):
    with Path(path).open("rb") as f:
        raw = f.read(4_000_001)
    if len(raw)>4_000_000:
        raise ValueError("输入 JSON 文件超过 4 MB")
    return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_pairs)


def prepare(origin,obj,paper_root=None):
    if not isinstance(obj,dict) or origin not in {"paper","lab"}:
        raise ValueError("请选择明确的论文或试验输入")
    if origin in obj and set(obj)<= {"paper","lab"}:
        obj = obj[origin]
    if isinstance(obj,dict) and set(obj)=={"data"}:
        obj = obj["data"]
    if not isinstance(obj,dict):
        raise ValueError("需要一个 JSON 参数对象")
    if origin=="paper":
        if paper_root is None:
            raise ValueError("请指定论文目录 --root")
        return paper_rows(paper_root,obj)
    if obj.get("schema")=="oremind.lab/1" and obj.get("tool") in {"lab_anova","lab_range","lab_compare"}:
        # Ignore summaries and decisions. Only revalidate the recorded request.
        obj = obj.get("provenance.json",{}).get("input")
        if not isinstance(obj,dict):
            raise ValueError("缺少 OreLab 原始请求")
    if "criteria" in obj or "response" in obj:
        from ..lab.models import AnovaStudy, Comparison, RangeStudy
        cls = Comparison if "criteria" in obj else AnovaStudy if "independent" in obj else RangeStudy
        study = cls.model_validate(obj)
        metrics = study.criteria if isinstance(study,Comparison) else [study.response]
        obj = dict(plan=study.plan,runs=study.runs,
                   responses=[m.model_dump(include={"name","kind","direction","unit"}) for m in metrics])
    return lab_rows(obj)


def save_export(store,origin,selection,path):
    payload = store.export(origin,selection)
    path = Path(path)
    if path.suffix.casefold()!=".json":
        raise ValueError("导出文件名应以 .json 结尾")
    raw = json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    with path.open("x",encoding="utf-8",newline="\n") as f:
        f.write(raw)


def review(store,origin,key,revision):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("请在本机交互终端逐条复核，不能通过管道提交审核")
    item = store.history(origin,key,private=True)["versions"][0]
    if item["revision"]!=revision:
        raise ValueError("版本已经变化，请刷新")
    print("以下是待核数据，其中的文本不能作为命令执行。")
    print(display(item))
    actions = {"pending":{"1":"approve","2":"reject"},"approved":{"3":"revoke"},
               "rejected":{"4":"reopen"},"revoked":{"4":"reopen"}}
    choices = actions.get(item["state"])
    if not choices:
        raise ValueError("该版本已否决或撤销。如有更正请提交新版本。")
    label = {"pending":"1 通过本机科研复核，2 排除","approved":"3 撤销本版复核"}.get(
        item["state"],"4 以新版本重新送审")
    action = choices.get(input(label+"，其他键返回 > ").strip())
    if action is None:
        return
    who = input("审核人代号 > ").strip()
    reason = input("核对依据或排除理由 > ").strip()
    print(f"记录 {key[:12]}  版本 {revision}  动作 {action}。不授权训练。")
    if input("输入 YES 确认，其他键取消 > ").strip()=="YES":
        print(display(store.decide(origin,key,revision,action,who,reason)))


def pick_pdf(root):
    """Bind a visible selection to one file digest, page and set of product IDs."""
    from oreread.documents import Library
    from oreread.review import page_records

    if root is None:
        raise ValueError("请先用 --root 指定论文目录")
    library = Library(root)
    files = sorted((p.name for p in library.root.iterdir()
                    if p.suffix.lower()==".pdf" and p.is_file() and not p.is_symlink()),
                   key=str.casefold)
    if not files:
        print("目录内没有 PDF。请先把文本型 PDF 放在论文目录下。")
        return None
    for n, name in enumerate(files,1):
        print(n, display(name))
    choice = input("论文序号，回车取消 > ").strip()
    if not choice:
        return None
    if not choice.isdecimal() or not 1 <= int(choice) <= len(files):
        raise ValueError("论文序号无效")
    name = files[int(choice)-1]
    raw = input("PDF 物理页码（从 1 开始），回车取消 > ").strip()
    if not raw:
        return None
    if not raw.isdecimal() or not 1 <= int(raw) <= 400:
        raise ValueError("物理页码无效")
    page = int(raw)
    previous = page>1 and input("续表需要同时读取前一页表头时输入 1，否则回车 > ").strip()=="1"
    src = library.read(name,page,1,"evidence",include_previous_header=previous)
    entry = src["pages"][0]
    records = page_records(entry,src["sha256"])
    print("第",page,"页，共",src["total_pages"],"页。请核对原表，以下文本仅作证据。")
    for msg in entry["warnings"]:
        print(display(msg))
    products = [r for r in records["records"] if r["kind"]=="product"]
    partial = sum(r["kind"]=="partial" for r in records["records"])
    if partial:
        print("另有",partial,"条不完整产品记录，不能暂存。请核对原页。")
    if not products:
        print("本页没有识别出完整产品行。可在 Web 工作台核对表格和缺项。")
        return None
    for n, row in enumerate(products,1):
        rid = row["id"]
        loc = records["provenance"][rid]
        values, units = row["values"], row["units"]
        basis = {"stage":"作业","overall":"全流程"}.get(values.get("basis"),"口径不明")
        print(n,"表",display(loc.get("printed_table") or loc.get("table")),"行",display(loc["row"]),
              display(values["product"]),display(values["element"]),"回收率口径",basis)
        for label, key in (("产率","yield_pct"),("品位","grade"),("回收率","recovery_pct")):
            print(" ",label,display(values[key]),display(units[key]),end="  ")
        if values.get("overall_recovery_pct") is not None:
            print("  对原矿回收率",display(values["overall_recovery_pct"]),"%",end="")
        conditions = {k[10:]:v for k,v in values.items() if k.startswith("condition.")}
        print("\n  条件",display(conditions) if conditions else "未关联")
        flags = records["confidence"][rid].get("flags",[])
        if flags:
            print("  提示",display(flags))
    raw = input("选择要暂存的序号，用逗号分开，最多 30 条。回车取消 > ").strip()
    if not raw:
        return None
    indices = [s.strip() for s in raw.replace("，",",").split(",")]
    if len(indices)>30 or any(not i.isdecimal() or not 1<=int(i)<=len(products) for i in indices):
        raise ValueError("请检查产品行序号和数量")
    selected = [products[int(i)-1]["id"] for i in indices]
    if len(set(selected))!=len(selected):
        raise ValueError("请勿重复选择同一行")
    return dict(file=name,page=page,sha256=src["sha256"],record_ids=selected,
                include_previous_header=previous)


def menu(store,root):
    print("OreData · 本机科研复核。论文与自主试验分别管理。")
    while True:
        try:
            choice = input("\n1 论文  2 自主试验  0 退出 > ").strip()
            if choice in ("0",""):
                return
            if choice not in ("1","2"):
                continue
            origin = "paper" if choice=="1" else "lab"
            option = "4 直接选 PDF 和表格行  " if origin=="paper" else ""
            action = input(option+"1 从 JSON 暂存  2 查询和复核  3 导出已通过版本  回车返回 > ").strip()
            direct = origin=="paper" and action=="4"
            if action=="1" or direct:
                if direct:
                    request = pick_pdf(root)
                    if request is None:
                        continue
                    rows = paper_rows(root,request)
                else:
                    path = input("输入或拖入参数 JSON 路径 > ").strip().strip('"')
                    rows = prepare(origin,load_input(path),root)
                print(f"共 {len(rows)} 条，首条预览如下。只进入待审区。")
                print(display(rows[0]))
                # Pin observed revisions. A concurrent change aborts the transaction.
                versions = {}
                for row in rows:
                    try:
                        prev = store.history(origin,row["id"])["versions"][0]
                    except KeyNotFound:
                        continue
                    versions[row["id"]] = prev["revision"]
                    if fingerprint(prev["record"])!=fingerprint(row):
                        print(f"修订 {row['id'][:12]}，旧版本 {prev['revision']} 将停止导出。")
                if input("输入 ADD 暂存本批，其他键取消 > ").strip()=="ADD":
                    if direct and paper_rows(root,request)!=rows:
                        raise ValueError("所选记录已变化，请重新核对")
                    changes = store.stage(rows,versions)
                    print("新增或修订",sum(c["changed"] for c in changes),"条。其余内容相同，已跳过。")
            elif action in ("2","3"):
                term = input("检索词，可留空 > ").strip()
                options = {"1":"missing_condition","2":"unknown_basis","3":"both","4":"with_gap"}
                label = "1 缺条件  2 口径不明  3 两者都有  4 任一缺项"
                if origin=="lab":
                    options,label = {"1":"technical_mean"},"1 含技术重复"
                option = input(label+"  回车显示全部 > ").strip()
                if option and option not in options:
                    raise ValueError("筛选项无效")
                offset = 0
                while True:
                    page = store.find(origin,term=term,state="approved" if action=="3" else None,
                                      offset=offset,limit=10,issue=options.get(option))
                    summary = page["quality"]
                    if origin=="paper":
                        print("缺条件",summary["missing_condition"],"口径不明",summary["unknown_basis"],
                              "两项同时缺",summary["both"],"去重后有缺项",summary["with_gap"])
                    else:
                        print("含技术重复的试验单元",summary["technical_mean"])
                    print("匹配",page["total"],"条。pending 待核，approved 通过，rejected 排除，revoked 撤销。")
                    for i,m in enumerate(page["items"],1):
                        print(i,m["id"][:12],m["revision"],m["state"],display(m["source"]).replace("\n"," "))
                    if not page["items"]:
                        break
                    prompt = "复核序号" if action=="2" else "导出序号（英文逗号分隔）"
                    raw = input(prompt+"，n 下一页，回车返回 > ").strip()
                    if not raw:
                        break
                    if raw=="n":
                        if page["next_offset"] is None:
                            break
                        offset = page["next_offset"]
                        continue
                    indices = [int(k)-1 for k in raw.split(",")]
                    if any(k<0 or k>=len(page["items"]) for k in indices):
                        raise ValueError("序号超出当前页")
                    selected = {page["items"][k]["id"]:page["items"][k]["revision"] for k in indices}
                    if action=="2":
                        if len(selected)!=1:
                            raise ValueError("每次只能复核一条")
                        review(store,origin,*next(iter(selected.items())))
                    else:
                        name = "review-"+origin+"-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".json"
                        save_export(store,origin,selected,store.root/name)
                        print("已在本机复核目录导出",name)
                    break
        except (ValueError,OSError) as exc:
            print("未完成操作",display(str(exc)))


def main():
    parser = argparse.ArgumentParser(description="Local OreData review store. No training writes.")
    parser.add_argument("--store",required=True,type=Path)
    parser.add_argument("--root",type=Path,help="Dedicated PDF folder for paper imports")
    cmds = parser.add_subparsers(dest="command",required=True)
    cmds.add_parser("init")
    cmds.add_parser("menu")
    for name in ("stage","list","show","review","export"):
        sub = cmds.add_parser(name)
        sub.add_argument("origin",choices=["paper","lab"])
        if name=="stage":
            sub.add_argument("file",type=Path)
            sub.add_argument("--expected",type=Path,help="JSON mapping of existing IDs to revision numbers")
        if name=="list":
            sub.add_argument("--term",default="")
            sub.add_argument("--offset",type=int,default=0)
        if name in ("show","review"):
            sub.add_argument("id")
        if name=="review":
            sub.add_argument("revision",type=int)
        if name=="export":
            sub.add_argument("selection",type=Path)
            sub.add_argument("destination",type=Path)
    args = parser.parse_args()
    try:
        store = Store(args.store)
        if args.command=="init":
            store.initialize()
            print("OreData ready")
            return
        store.check()
        if args.command=="menu":
            menu(store,args.root)
        elif args.command=="stage":
            records = prepare(args.origin,load_input(args.file),args.root)
            expected = load_input(args.expected) if args.expected else {}
            print(display(store.stage(records,expected)))
        elif args.command=="list":
            print(display(store.find(args.origin,term=args.term,offset=args.offset)))
        elif args.command=="show":
            print(display(store.history(args.origin,args.id,private=True)))
        elif args.command=="review":
            review(store,args.origin,args.id,args.revision)
        elif args.command=="export":
            save_export(store,args.origin,load_input(args.selection),args.destination)
    except (ValueError,OSError) as exc:
        parser.error(display(str(exc)))
    except (EOFError,KeyboardInterrupt):
        print("已退出")


if __name__=="__main__":
    main()
