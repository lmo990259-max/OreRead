"""Exercise the shared MCP using only the synthetic circuits and demo PDF."""
import argparse
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def demo():
    root = Path(__file__).resolve().parent
    calls = json.loads((root / "flow.json").read_text("utf-8"))
    params = StdioServerParameters(command=sys.executable, args=[
        "-I", "-B", "-m", "oremind", "--modules", "read,calc,flow", "--root", str(root)])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            init = await session.initialize()

            async def call(name, payload):
                response = await session.call_tool(name, payload)
                if response.isError:
                    raise RuntimeError(str(response.content)[:320])
                data = response.structuredContent
                if data["status"] != "review" or data["training_allowed"]:
                    raise RuntimeError(f"Unexpected status in {name}")
                return data

            results = {}
            for name, payload in calls.items():
                results[name] = await call(name, payload)
            changed = deepcopy(calls["flow_balance"])
            recycle = next(row for row in changed["data"]["streams"] if row["id"]=="middling")
            recycle.update(mass=28, source="Deliberate teaching error: 28 instead of 25")
            results["perturbed"] = await call("flow_balance",changed)
    return dict(version=init.serverInfo.version,synthetic=True,results=results)


def summary(output):
    print("OreMind",output["version"],"· 闭路选矿 MCP 演示（合成数据）")
    results = output["results"]
    r = results["flow_balance"]["result"]
    rougher, cleaner = r["stages"]["rougher"], r["stages"]["cleaner"]
    final = r["overall"]["outputs"]["final_conc"]
    print(f"新给矿 100 t/h，中矿返回 25 t/h，粗选实际给矿 {rougher['mass']['input']:g} t/h。")
    print(f"粗选给矿铜品位 {rougher['feed_grades']['Cu']:.2f}%，循环负荷 {r['recycle_load_pct']['middling']:g}%。")
    print(f"铜作业回收率  粗选 {rougher['outputs']['rough_conc']['recovery_pct']['Cu']:.2f}%"
          f"  精选 {cleaner['outputs']['final_conc']['recovery_pct']['Cu']:.2f}%")
    print(f"最终精矿对新给矿的回收率  铜 {final['recovery_pct']['Cu']:.2f}%"
          f"  金 {final['recovery_pct']['Au']:.2f}%")
    pred = results["flow_solve"]["result"]
    calculated = next(s["mass"] for s in pred["solved_streams"] if s["id"]=="middling")
    print(f"由固定分配比例反算，中矿返回量 {calculated:.2f} t/h。")
    bad = results["perturbed"]["result"]
    print("把返回量故意改成 28 t/h，观察物料闭合差（百分点）")
    print(f"全流程 {bad['overall']['mass']['gap_pp']:.2f}  粗选 {bad['stages']['rougher']['mass']['gap_pp']:+.2f}"
          f"  精选 {bad['stages']['cleaner']['mass']['gap_pp']:+.2f}")
    row = results["flow_verify_pdf"]["result"]["comparison"]["C"]
    print(f"另一份合成 PDF 的 A 组金精矿，原报 {row['reported_recovery_pct']:.2f}%，"
          f"流程复算 {row['circuit_recovery_pct']:.2f}%。")
    print("原表回收率口径未注明。请人工核实边界、数据来源与单位。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print full structured results.")
    args = parser.parse_args()
    data = asyncio.run(demo())
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        summary(data)
