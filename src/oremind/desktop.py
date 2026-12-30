"""Explicit desktop entry points. Importing this module never starts Tk or reads documents."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from . import __version__


async def doctor():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from orecalc import __file__ as calc_source
    cases = json.loads(Path(calc_source).with_name("cases.json").read_text("utf-8"))
    # Expose only a small package directory in this temporary self-test session.
    params = StdioServerParameters(command=sys.executable, args=[
        "-I", "-B", "-m", "oremind", "--root", str(Path(calc_source).parent)])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as client:
            init = await client.initialize()
            tools = (await client.list_tools()).tools
            names = {t.name for t in tools}
            if (init.serverInfo.name != "OreMind" or len(tools) != 22 or len(names) != 22
                    or not {"read_paper","verify_pdf_balance","digitize_curve","metal_balance"} <= names):
                raise RuntimeError("Unexpected OreMind server or tool list")
            res = await client.call_tool("metal_balance", {"data": cases["metal_balance"]})
            if res.isError or res.structuredContent["result"]["products"][0]["recovery_pct"] != 90:
                raise RuntimeError("Synthetic balance failed")
            print(f"OK  OreMind {__version__}  |  {len(tools)} tools  |  synthetic Cu recovery 90%")


def console_calc(operation, path):
    from orecalc.engine import calculate
    data = json.loads(path.read_text("utf-8-sig"))
    print(json.dumps(calculate(operation, data), ensure_ascii=False, indent=2, allow_nan=False))


def launch():
    import tkinter as tk
    from tkinter import ttk, messagebox
    from orecalc import __file__ as calc_source
    from orecalc.engine import calculate

    win = tk.Tk()
    win.title("OreMind   /   "+__version__)
    win.geometry("880x660")
    win.minsize(700,510)
    top = tk.Frame(win, bg="#123e41", padx=20, pady=16)
    top.pack(fill="x")
    tk.Label(top,text="OreMind    矿物加工科研工具",bg="#123e41",fg="white",
             font=("Microsoft YaHei UI",16,"bold")).pack(anchor="w")
    tk.Label(top,text="本地复核   ·   仅打开你选定的功能   ·   候选结果不进入训练库",
             bg="#123e41",fg="#b9e4d9").pack(anchor="w")
    bar = ttk.Frame(win,padding=14)
    bar.pack(fill="x")

    def open_module(*args):
        import subprocess
        try:
            subprocess.Popen([sys.executable,"-I","-B","-m",*args])
        except OSError as exc:
            messagebox.showerror("无法打开",str(exc))
    for name,args in [("论文复核",("oreread","gui")),("图谱估读",("orevision.viewer",)),
                      ("标注表质检",("oreread","seed-gui"))]:
        ttk.Button(bar,text=name,command=lambda a=args:open_module(*a)).pack(side="left",padx=5)

    labels = {"金属平衡":"metal_balance","浸渣法浸出率":"residue_leaching",
              "液相金属减少":"solution_decrease","阴极回收率":"cathode_recovery",
              "电流效率":"current_efficiency","单位电耗":"specific_energy",
              "单条记录复算":"check_oreread_row"}
    cases = json.loads(Path(calc_source).with_name("cases.json").read_text("utf8"))
    content = ttk.LabelFrame(win,text="  OreCalc   /   核算与示例  ",padding=12)
    content.pack(fill="both",expand=True,padx=20,pady=(0,18))
    line = ttk.Frame(content)
    line.pack(fill="x")
    choice = ttk.Combobox(line,values=list(labels),state="readonly",width=19)
    choice.current(0)
    choice.pack(side="left")
    ttk.Label(content,text="左侧为可编辑的合成示例，切换工具会重载示例。请同时更新数值、单位和来源。").pack(anchor="w",pady=8)
    area=ttk.Panedwindow(content,orient="horizontal")
    area.pack(fill="both",expand=True)
    def pane():
        box=ttk.Frame(area)
        area.add(box,weight=1)
        text=tk.Text(box,width=36,wrap="word",font=("Consolas",10),undo=True,padx=8,pady=8)
        scroll=ttk.Scrollbar(box,command=text.yview)
        scroll.pack(side="right",fill="y")
        text.configure(yscrollcommand=scroll.set)
        text.pack(fill="both",expand=True)
        return text
    source, output = pane(), pane()
    def display(result):
        output.configure(state="normal")
        output.delete("1.0","end")
        output.insert("1.0",result)
        output.configure(state="disabled")
    def load(_event=None):
        source.delete("1.0","end")
        source.insert("1.0",json.dumps(cases[labels[choice.get()]],ensure_ascii=False,indent=2))
        display("点击“核算”查看公式、结果和复核说明。")
    def solve():
        try:
            obj=calculate(labels[choice.get()],json.loads(source.get("1.0","end")))
            display(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
        except ValueError as exc:
            display("请检查输入\n"+str(exc)[:900])
    ttk.Button(line,text="核算",command=solve).pack(side="left",padx=10)
    ttk.Button(line,text="重载示例",command=load).pack(side="left")
    choice.bind("<<ComboboxSelected>>",load)
    load()
    win.mainloop()


def main():
    parser=argparse.ArgumentParser(description="OreMind local tools")
    parser.add_argument("--version",action="version",version="OreMind "+__version__)
    sub=parser.add_subparsers(dest="action")
    sub.add_parser("doctor",help="Verify installed MCP with synthetic inputs")
    calc=sub.add_parser("calc",help="Calculate from a local JSON object")
    calc.add_argument("operation")
    calc.add_argument("file",type=Path)
    args=parser.parse_args()
    if args.action=="doctor":
        asyncio.run(doctor())
    elif args.action=="calc":
        try:
            console_calc(args.operation,args.file)
        except (OSError,ValueError) as exc:
            parser.error(str(exc))
    else:
        launch()


if __name__=="__main__":
    main()
