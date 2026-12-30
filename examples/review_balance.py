"""A complete local MCP example, using only the included synthetic PDF and a declared feed assay."""
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    root = Path(__file__).resolve().parent
    params = StdioServerParameters(command=sys.executable, args=[
        "-I", "-B", "-m", "oremind", "--root", str(root), "--image-root", str(root/"vision")])
    async with stdio_client(params) as (reader,writer):
        async with ClientSession(reader,writer) as session:
            init=await session.initialize()
            print(init.serverInfo.name, init.serverInfo.version)
            filename = "OreRead-demo.pdf"
            review=await session.call_tool("review_evidence",{"file":filename,"page":1})
            if review.isError:
                raise RuntimeError(review.content[0].text)
            rows=[r for r in review.structuredContent["records"] if r["kind"]=="product"
                  and r["values"].get("condition.Test")=="A" and r["values"]["element"]=="Au"]
            if len(rows)!=2:
                raise ValueError("Unexpected demo evidence. Stop and review the PDF.")
            # The 3 g/t assay is a separate synthetic input, not extracted from this product table.
            selected = {"file":filename,"page":1,"record_ids":[r["id"] for r in rows],
                        "analyte":"Au","stage":"synthetic test A","complete":True,
                        "feed_grade":{"value":3,"unit":"g/t","source":"illustrative feed assay A"}}
            check=await session.call_tool("verify_pdf_balance",{"data":selected})
            if check.isError:
                raise RuntimeError(check.content[0].text)
            result=check.structuredContent
            print(json.dumps({k:result[k] for k in ("result","warnings","training_allowed")},
                             ensure_ascii=False,indent=2))


if __name__=="__main__":
    asyncio.run(main())
