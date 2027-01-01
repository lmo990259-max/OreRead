"""Run the four optional OreLab tools over a local stdio connection."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def demo():
    path = Path(__file__).resolve().with_name("lab.json")
    calls = json.loads(path.read_text(encoding="utf-8"))
    params = StdioServerParameters(command=sys.executable, args=[
        "-I", "-B", "-m", "oremind", "--modules", "lab"])
    async with stdio_client(params) as (reader,writer):
        async with ClientSession(reader,writer) as session:
            init = await session.initialize()

            async def call(tool, payload, expected="review"):
                response = await session.call_tool(tool,payload)
                if response.isError:
                    raise RuntimeError(str(response.content)[:300])
                answer = response.structuredContent
                if answer["status"] != expected or answer["training_allowed"]:
                    raise RuntimeError(f"Unexpected result for {tool}")
                return answer

            results = {}
            for tool,payload in calls.items():
                results[tool] = await call(tool,payload)
            # Check that repeating instrument readings cannot create independent units.
            unreplicated = dict(calls["lab_range"]["data"],independent=True)
            results["unreplicated"] = await call("lab_anova",{"data":unreplicated},"insufficient")
    return dict(version=init.serverInfo.version,synthetic=True,results=results)


def summary(output):
    print("OreMind",output["version"],"· OreLab 试验设计与分析（合成数据）")
    results = output["results"]
    runs = results["lab_design"]["result"]["runs"]
    print("A 组 · L9 正交表，共",len(runs),"次试验。建议执行顺序如下。")
    print("顺序  编号       PAX(g/t)  pH  时间(min)  MIBC(g/t)")
    for row in runs:
        x = row["settings"]
        print(f"{row['order']:>3}   {row['id']}   {x['PAX']:>5g}    {x['pH']:>2g}    {x['Time']:>4g}       {x['MIBC']:>3g}")
    levels = results["lab_range"]["result"]["factors"]
    print("铜回收率极差（百分点）", "  ".join(f"{k} {v['range']:g}" for k,v in levels.items()))
    print("每个组合只做一次，无法估计纯误差。F 值和 p 值留空。")
    stats = results["lab_anova"]["result"]
    f = stats["factors"]["PAX"]
    print("\nB 组 · 单因素试验，每个用量有 3 个独立重复。")
    print(f"F({f['df']}, {stats['pure_error']['df']}) = {f['f']:g}，原始 p 值 {f['p_raw']:.8f}")
    comp = results["lab_compare"]["result"]
    for code,row in comp["treatments"].items():
        means = row["means"]
        print(f"{code} · PAX {row['settings']['PAX']:g} g/t，平均铜回收率 {means['Cu recovery']:g}%，"
              f"平均铜品位 {means['Cu grade']:g}%，" + ("达到门槛" if row["eligible"] else "未达到门槛"))
    print("铜品位均值至少 20% 时，保留", "、".join(comp["pareto"]), "供复核。")
    print("以上为教学算例。实际筛选需核对试验独立性、品位约束和工艺条件。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json",action="store_true",help="Print all requests and results.")
    args = parser.parse_args()
    output = asyncio.run(demo())
    if args.json:
        print(json.dumps(output,ensure_ascii=False,indent=2))
    else:
        summary(output)
