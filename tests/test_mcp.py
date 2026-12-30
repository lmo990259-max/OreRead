"""End-to-end test via the official Python client, including actual stdio transport."""
import asyncio
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from reportlab.pdfgen.canvas import Canvas

TOOLS = {"extract_passages", "review_evidence", "read_paper", "extract_tables", "extract_experiments", "extract_reagents",
         "batch_process", "check_mass_balance", "check_metal_balance"}


def synthetic(file):
    page = Canvas(str(file), pagesize=(620,800))
    page.drawString(40,755,"OreRead teaching sample. Au grade 6 g/t.")
    page.drawString(40,730,"Rougher PAX 30 g/t; Scavenger PAX 10 g/t")
    rows = [
        ["Test","Product","Yield %","Cu grade %","Cu recovery %"],
        ["A","Concentrate","4","24","80"],
        ["A","Tailings","96","0.25","20"],
    ]
    for j in range(4):
        page.line(40,660-30*j,580,660-30*j)
    for i in range(6):
        page.line(40+108*i,660,40+108*i,570)
    for j,row in enumerate(rows):
        for i,cell in enumerate(row):
            page.drawString(44+108*i,640-30*j,cell)
    page.showPage()
    page.rect(120,400,80,70)
    page.showPage()
    page.save()


async def verify(executable=None):
    with TemporaryDirectory(prefix="ore test ") as tmp:
        folder = Path(tmp)
        pdf = folder/"试验 A.pdf"
        synthetic(pdf)
        (folder/"copy.pdf").write_bytes(pdf.read_bytes())
        (folder/"broken.pdf").write_bytes(b"%PDF-not-a-real-file")
        prefix = [] if executable else ["-m","oreread.server"]
        params = StdioServerParameters(command=str(executable or sys.executable),
            args=[*prefix,"--root",str(folder)])
        async with stdio_client(params) as (stdin, stdout):
            async with ClientSession(stdin, stdout) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == TOOLS
                assert all(t.annotations.readOnlyHint for t in tools)

                async def call(name, **fields):
                    r = await client.call_tool(name, fields)
                    assert not r.isError, str(r.content)[:220]
                    assert r.structuredContent is not None
                    d = r.structuredContent
                    assert d["review_required"] and d["training_allowed"] is False
                    return d

                x = await call("read_paper", file=pdf.name, page_count=1)
                assert x["next_page"] == 2 and "OreRead" in x["pages"][0]["text"]
                x = await call("read_paper", file=pdf.name, start_page=2)
                assert x["next_page"] is None and x["pages"][0]["warnings"]
                x = await call("extract_passages",file=pdf.name)
                assert x["pages"][0]["passages"][0]["measurements"][0]["value"] == "6"
                x = await call("review_evidence",file=pdf.name,page=1,limit=1)
                assert x["next_record"] == 2 and x["records"][0]["id"] in x["provenance"]
                more = await call("review_evidence",file=pdf.name,page=1,start_record=2)
                assert more["total_records"] == len(more["records"])+1
                assert more["next_record"] is None and more["sha256"]==x["sha256"]
                x = await call("extract_tables", file=pdf.name)
                assert x["pages"][0]["tables"][0]["rows"][1][3] == "24"
                x = await call("extract_experiments", file=pdf.name)
                pairs = x["pages"][0]["tables"][0]["experiments"]
                assert [p["recovery_pct"] for p in pairs] == ["80","20"]
                x = await call("extract_reagents", file=pdf.name)
                assert [p["value"] for p in x["pages"][0]["reagents"]] == ["30","10"]
                products = [dict(product="铜精矿", yield_pct=4), dict(product="尾矿", yield_pct=96)]
                x = await call("check_mass_balance", products=products)
                assert x["within_tolerance"] and x["yield_sum_pct"] == 100
                x = await call("check_metal_balance", test="A",stage="全流程",element="Cu",unit="%",
                    feed_grade=1.2,products=[dict(products[0],grade=24,recovery_pct=80),
                                           dict(products[1],grade=0.25,recovery_pct=20)])
                assert x["calculated_sum_pct"] == "100.0000" and not x["warnings"]
                x = await call("batch_process", files=[pdf.name,"copy.pdf","broken.pdf","../secret.pdf"])
                assert x["failures"] == 2 and x["unique_files"] == 1
                assert x["documents"][1]["duplicate_of"] == pdf.name
                for kwargs in [dict(file="../outside.pdf"),dict(file=pdf.name,start_page=0),
                               dict(file=pdf.name,page_count=6),dict(file=pdf.name,start_page=3),
                               dict(file=str(pdf))]:
                    assert (await client.call_tool("read_paper",kwargs)).isError
                assert not (folder/"outputs").exists()


class TestStdio(unittest.TestCase):
    def test_all_tools(self):
        asyncio.run(asyncio.wait_for(verify(), timeout=60))


if __name__=="__main__":
    asyncio.run(asyncio.wait_for(verify(sys.argv[1] if len(sys.argv)>1 else None), timeout=60))
    print("PASS: all nine tools over stdio")
