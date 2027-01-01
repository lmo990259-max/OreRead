"""Run the four electrochemical review tools over stdio using synthetic data only."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def demo():
    root = Path(__file__).resolve().parent
    calls = json.loads((root / "electro.json").read_text(encoding="utf-8"))
    params = StdioServerParameters(command=sys.executable, args=[
        "-I", "-B", "-m", "oremind", "--modules", "vision,electro",
        "--image-root", str(root / "vision")])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            init = await session.initialize()

            async def call(name, payload):
                response = await session.call_tool(name, payload)
                if response.isError:
                    raise RuntimeError(str(response.content)[:300])
                result = response.structuredContent
                if result["status"] != "review" or result["training_allowed"]:
                    raise RuntimeError(f"Check the source and inputs for {name}")
                return result

            results = {}
            for name, payload in calls.items():
                if name == "electro_review_points":
                    frame = payload["data"]["frame"]
                    calibrated = await call("calibrated_points", {"data":frame})
                    if calibrated["provenance.json"]["sha256"] != payload["data"]["sha256"]:
                        raise RuntimeError("Synthetic figure changed. Stop and review calibration.")
                results[name] = await call(name, payload)
    return dict(version=init.serverInfo.version, synthetic=True, tools=results)


def summary(output):
    print("OreMind", output["version"], "· 电化学 MCP 演示（合成数据）")
    results = output["tools"]
    branches = results["electro_sweep"]["result"]["branches"]
    for branch in branches:
        leg = "电位升高" if branch["direction"] == "increasing" else "电位降低"
        for p in branch["extrema"]:
            print(f"CV {leg}段 · 第 {p['index']} 点  {p['potential_V']:g} V  {p['current']:g} mA")
    q = results["electro_charge"]["result"]["charge_C"]
    print(f"计时电流 · 正向 {q['positive']:g} C  负向 {q['negative']:g} C  净电量 {q['net']:g} C")
    z = results["electro_nyquist"]["result"]["points"][1]
    print(f"阻抗 · {z['frequency_Hz']:g} Hz  模值 {z['magnitude']:g} Ω  相角 {z['phase_deg']:.2f}°")
    point = results["electro_review_points"]["result"]["points"][2]
    print(f"图谱复核 · 第 3 点实部 {point['re']:g} Ω  虚部 {point['im']:g} Ω  无频率标注")
    print("以上均为待复核读数。极值不能直接确定反应，净电量不能直接确定金属回收量。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print the complete structured results.")
    args = parser.parse_args()
    output = asyncio.run(demo())
    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        summary(output)
