"""Local loopback-only workbench. The API reuses the same cores as the MCP service."""
import argparse
from pathlib import Path
import json
import shutil
import tempfile
import threading
import webbrowser
from typing import Literal

from fastapi import FastAPI, UploadFile, Form, Query, Request
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
import uvicorn

from orecalc.engine import calculate
from orecalc import __file__ as calc_file
from orevision.core import evaluate, SCHEMAS
from oreread.documents import MAX_BYTES
from .bench import public_benchmark, DEMO
from .library import LibraryIndex
from .knowledge import KnowledgeRequest
from . import __version__

STATIC=Path(__file__).with_name("static")


class PageRef(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    id:str=Field(pattern=r"^[0-9a-f]{64}$")
    page:int=Field(ge=1,le=400)


class ReviewRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,allow_inf_nan=False)
    ids:list[str]=Field(min_length=1,max_length=30)
    stage:str
    analyte:str
    value:float=Field(gt=0)
    feed_text:str|None=Field(default=None,pattern=r"^[0-9]{1,12}(?:[.][0-9]{1,12})?$")
    unit:Literal["%","g/t","mg/kg"]
    source:str
    complete:bool


def create_app(directory):
    index=LibraryIndex(Path(directory))
    app=FastAPI(openapi_url=None,docs_url=None,redoc_url=None)

    @app.middleware("http")
    async def local(request:Request,call_next):
        host=request.headers.get("host","")
        origin=request.headers.get("origin")
        if (host.split(":")[0] not in ("localhost","127.0.0.1")
                or (origin is not None and origin!="http://"+host)
                or (request.url.path.startswith("/api/") and request.headers.get("X-OreMind")!="local")):
            return Response(status_code=403)
        if request.method=="POST":
            size=request.headers.get("content-length","")
            if not size.isdecimal() or int(size)>MAX_BYTES+1048576:
                return JSONResponse({"detail":"文件或请求过大"},413)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Content-Security-Policy"]=("default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' blob: data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        return response

    @app.exception_handler(ValueError)
    def bad(_,err):
        return JSONResponse({"detail":str(err)[:450]},422)

    @app.get("/api/papers")
    def papers():
        return index.papers()

    @app.post("/api/papers")
    def upload(file:UploadFile):
        return index.import_pdf(file.filename,file.file.read(MAX_BYTES+1))

    @app.post("/api/sample")
    def sample():
        return index.import_pdf("OreRead-demo.pdf",(DEMO/"OreRead-demo.pdf").read_bytes())

    @app.get("/api/papers/{key}/{page}")
    def evidence(key:str,page:int):
        return index.page(key,page)

    @app.get("/api/papers/{key}/{page}/preview")
    def preview(key:str,page:int):
        return Response(index.preview(key,page),media_type="image/png")

    @app.post("/api/papers/{key}/{page}/verify")
    def verify(key:str,page:int,data:ReviewRequest):
        return index.verify(key,page,data)

    @app.post("/api/knowledge")
    def knowledge(data: KnowledgeRequest):
        return index.knowledge(data)

    @app.post("/api/papers/{key}/workbook")
    def spreadsheet(key: str):
        if len(key) != 64 or not all(c in "0123456789abcdef" for c in key):
            raise ValueError("文献编号无效。")
        return Response(index.spreadsheet(key),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="OreMind-{key[:12]}.xlsx"'})

    @app.get("/api/search")
    def search(q:str=Query(max_length=100)):
        return index.search(q.strip())

    @app.post("/api/compare")
    def compare(pages:list[PageRef]):
        if not 2<=len(pages)<=4 or len({(p.id,p.page) for p in pages})!=len(pages):
            raise ValueError("请选择 2 至 4 个不同页面")
        return index.compare(pages)

    @app.get("/api/cases")
    def cases():
        return json.loads(Path(calc_file).with_name("cases.json").read_text("utf8"))

    @app.post("/api/calc/{name}")
    def calc(name:str,data:dict):
        return calculate(name,data)

    @app.post("/api/vision/{name}")
    def vision(name:str,file:UploadFile,params:str=Form()):
        if name not in SCHEMAS:
            raise ValueError("未知图谱类型")
        data=json.loads(params)
        raw=file.file.read(20_000_001)
        if not isinstance(data,dict) or len(raw)>20_000_000:
            raise ValueError("图谱输入不合规")
        with tempfile.TemporaryDirectory(dir=index.base) as folder:
            p=Path(folder)/"input.png"
            p.write_bytes(raw)
            data["file"]=p.name
            return evaluate(name,data,p.parent)

    @app.get("/api/bench")
    def bench():
        return public_benchmark()

    @app.get("/")
    def homepage():
        return FileResponse(STATIC/"index.html")

    app.mount("/assets",StaticFiles(directory=STATIC/"assets",check_dir=False))
    return app


def main():
    parser=argparse.ArgumentParser(description="OreMind local workbench")
    parser.add_argument("--data",type=Path,default=Path.cwd()/"OreMind-local")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    if not 1024<=args.port<=65535:
        parser.error("端口应为 1024 到 65535")
    app=create_app(args.data)
    url=f"http://127.0.0.1:{args.port}/"
    print("OreMind",__version__,url,flush=True)
    if not args.no_browser:
        @app.on_event("startup")
        async def open_browser():
            threading.Timer(.7,webbrowser.open,args=[url]).start()
    uvicorn.run(app,host="127.0.0.1",port=args.port,access_log=False)


if __name__=="__main__":
    main()
