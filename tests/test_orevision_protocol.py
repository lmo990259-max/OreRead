import sys
from pathlib import Path
import tempfile
import unittest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from samples import fixtures, examples


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_transport(self):
        with tempfile.TemporaryDirectory() as root:
            fixtures(Path(root))
            exe = Path(sys.executable).with_name("orevision-mcp.exe" if sys.platform=="win32" else "orevision-mcp")
            async with stdio_client(StdioServerParameters(command=str(exe),args=["--root",root])) as (r,w):
                async with ClientSession(r,w) as c:
                    self.assertEqual((await c.initialize()).serverInfo.name,"OreVision")
                    tools = (await c.list_tools()).tools
                    self.assertEqual(set(t.name for t in tools),set(examples()))
                    for t in tools:
                        self.assertTrue(t.annotations.readOnlyHint)
                        result = await c.call_tool(t.name,{"data":examples()[t.name]})
                        self.assertFalse(result.isError,str(result.content)[:140])
                        self.assertFalse(result.structuredContent["training_allowed"])
                        self.assertEqual(result.structuredContent["status"],"review")
                        print("PASS",t.name)
                    invalid = dict(examples()["digitize_curve"],file="../test.png")
                    self.assertTrue((await c.call_tool("digitize_curve",{"data":invalid})).isError)
                    self.assertEqual(len(list(Path(root).iterdir())),7)
