"""Temporary review journal and read-only MCP. Only bundled synthetic inputs are used."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from oremind.data.local import prepare
from oremind.data.store import Store


async def demo():
    examples = Path(__file__).resolve().parent
    inputs = json.loads((examples/"data.json").read_text("utf8"))
    with tempfile.TemporaryDirectory() as tmp:
        db = Store(tmp)
        db.initialize()
        # These writes belong to this disposable local demonstration, never to MCP.
        rows = {k:prepare(k,inputs,examples) for k in ("paper","lab")}
        for items in rows.values():
            db.stage(items)
        repeated = db.stage(rows["lab"])
        changed = sum(r["changed"] for r in repeated)
        if changed:
            raise RuntimeError("Duplicate batch created new records")
        args = ["-I","-B","-m","oremind","--modules","data,read,lab",
                "--root",str(examples),"--data-root",tmp]
        params = StdioServerParameters(command=sys.executable,args=args)
        async with stdio_client(params) as (reader,writer):
            async with ClientSession(reader,writer) as client:
                init = await client.initialize()

                async def call(name, data):
                    out = await client.call_tool(name,{"data":data})
                    if out.isError or out.structuredContent["training_allowed"]:
                        raise RuntimeError(name)
                    return out.structuredContent

                counts = {}
                for origin,tool in [("paper","data_from_pdf"),("lab","data_from_lab")]:
                    preview = await call(tool,inputs[origin])
                    listing = await call("data_list",dict(origin=origin,state="pending"))
                    counts[origin] = listing["total"]
                    if len(preview["candidates"])!=counts[origin]:
                        raise RuntimeError("Unexpected preview count")
                key = rows["paper"][0]["id"]
                history = await call("data_history",dict(origin="paper",id=key))
                entry = history["versions"][0]
                selection = dict(origin="paper",selection={key:1})
                blocked = await client.call_tool("data_export",{"data":selection})
                if not blocked.isError:
                    raise RuntimeError("Unreviewed record exported")
    return dict(version=init.serverInfo.version,synthetic=True,pending=counts,duplicate_changes=changed,
                example=entry,unreviewed_export_blocked=True,training_allowed=False)


def summary(d):
    print("OreMind",d["version"],"· OreData 本机复核演示（合成数据）")
    print("待审论文产品",d["pending"]["paper"],"条，自主试验",d["pending"]["lab"],"条。")
    print("再次导入相同试验后，新增或修订",d["duplicate_changes"],"条。")
    row = d["example"]["record"]
    grade = row["measurements"]["grade"]
    print(f"原文第 {row['locator']['page']} 页表 {row['locator']['printed_table']}，"
          f"金品位 {grade['raw']} {grade['unit']}，折合 {grade['grade_pct']:g}%。")
    print("原表未声明回收率口径，保留待核提示。")
    print("未通过人工复核的记录已阻止导出。演示用临时资料库已关闭并清理。")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json",action="store_true")
    args = parser.parse_args()
    output = asyncio.run(demo())
    if args.json:
        print(json.dumps(output,ensure_ascii=False,indent=2))
    else:
        summary(output)
