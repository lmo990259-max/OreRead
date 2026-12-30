"""Exercise the installed console program, including MCP validation errors."""
import json
from pathlib import Path
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CASES = json.loads((Path(__file__).resolve().parents[1] / "examples/cases.json").read_text("utf8"))


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        path = Path(sys.executable).with_name("orecalc-mcp.exe" if sys.platform == "win32" else "orecalc-mcp")
        async with stdio_client(StdioServerParameters(command=str(path))) as (r, w):
            async with ClientSession(r, w) as session:
                init = await session.initialize()
                self.assertEqual(init.serverInfo.name, "OreCalc")
                tools = (await session.list_tools()).tools
                self.assertEqual({t.name for t in tools}, set(CASES))
                for t in tools:
                    self.assertTrue(t.annotations.readOnlyHint)
                    self.assertFalse(t.annotations.openWorldHint)
                    out = await session.call_tool(t.name, {"data": CASES[t.name]})
                    self.assertFalse(out.isError, str(out.content)[:300])
                    self.assertTrue(out.structuredContent["result"])
                    self.assertFalse(out.structuredContent["training_allowed"])
                    print("OK", t.name, out.structuredContent["result"])
                bad = dict(CASES["solution_decrease"], final_volume={"value": 10, "unit": "g"})
                for args in [{}, {"data": bad}, {"data": dict(CASES["solution_decrease"], run="")}]:
                    failure = await session.call_tool("solution_decrease", args)
                    self.assertTrue(failure.isError)
                good = await session.call_tool("solution_decrease", {"data": CASES["solution_decrease"]})
                self.assertAlmostEqual(good.structuredContent["result"]["decrease_pct"], 80)
