"""Command-line interface and an optional graphical file chooser."""
import argparse
from pathlib import Path
import sys
import webbrowser

from . import __version__
from .export import export, verify


def seed_gui():
    """Explicit local choices; never search the computer for archived papers."""
    import tkinter as tk
    from tkinter import filedialog, messagebox
    root=tk.Tk()
    root.withdraw()
    try:
        def choose(prompt,pattern):
            return filedialog.askopenfilename(parent=root,title=prompt,filetypes=[(pattern,pattern)])
        path=choose("选择含「标注数据」工作表的种子文件","*.xlsx")
        if not path:
            return 0
        argv=["audit-seeds",path,"--open"]
        if messagebox.askyesno("来源检查","使用本地维护备份 ZIP 检查独立来源和历史重复吗？\n跳过后全部来源显示未检查。",parent=root):
            archive=choose("选择维护备份或双目录 ZIP","*.zip")
            if not archive:
                return 0
            argv.extend(["--catalog",archive])
        if messagebox.askyesno("核查笔记","加载与此工作簿对应的核查笔记 JSON 吗？\n跳过后只检查原表。",parent=root):
            notes=choose("选择从同一批报告保存的 seed-notes.json","*.json")
            if not notes:
                return 0
            argv.extend(["--notes",notes])
        output=filedialog.askdirectory(title="选择复核报告保存目录",parent=root)
        if not output:
            return 0
        return main([*argv,"-o",output])
    finally:
        root.destroy()


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import queue
    import threading
    win=tk.Tk()
    win.title("OreMind · OreRead 文献复核  "+__version__)
    win.geometry("660x505")
    win.minsize(620,500)
    win.configure(bg="#f4f6f2")
    dark="#153f3e"
    paper=tk.StringVar()
    output=tk.StringVar(value=str(Path.cwd()/"OreMind-results"))
    start=tk.StringVar(value="1")
    end=tk.StringVar()
    preview=tk.BooleanVar(value=True)
    status=tk.StringVar(value="选择带文字层的 PDF。原文件保持不变。")
    jobs=queue.Queue()
    header=tk.Frame(win,bg=dark,padx=24,pady=16)
    header.pack(fill="x")
    tk.Label(header,text="OreRead    /    文献复核",font=("Microsoft YaHei",17,"bold"),
             bg=dark,fg="white").pack(anchor="w")
    tk.Label(header,text="中英文正文、图注和产品表    ·    本地解析    ·    输出待审核",
             bg=dark,fg="#d5eee0").pack(anchor="w")
    body=tk.Frame(win,bg="#f4f6f2",padx=26,pady=16)
    body.pack(fill="both",expand=True)
    body.columnconfigure(1,weight=1)
    def label(txt,i):
        tk.Label(body,text=txt,bg="#f4f6f2",fg=dark).grid(row=i,column=0,padx=(0,14),sticky="w")
    def browse(doc):
        path=(filedialog.askopenfilename(filetypes=[("PDF","*.pdf")]) if doc else filedialog.askdirectory())
        if path:
            (paper if doc else output).set(path)
    for i,(name,val) in enumerate([("论文文件",paper),("输出位置",output)]):
        label(name,i)
        ttk.Entry(body,textvariable=val,width=42).grid(row=i,column=1,sticky="ew",pady=9)
        ttk.Button(body,text="选择文件" if i==0 else "更改目录",command=lambda i=i:browse(i==0)).grid(row=i,column=2,padx=(10,0))
    label("物理页码",2)
    fields=tk.Frame(body,bg="#f4f6f2")
    fields.grid(row=2,column=1,columnspan=2,sticky="w",pady=10)
    ttk.Entry(fields,width=6,textvariable=start).pack(side="left")
    tk.Label(fields,text="  至  ",bg="#f4f6f2").pack(side="left")
    ttk.Entry(fields,width=6,textvariable=end).pack(side="left")
    tk.Label(fields,text="   末页留空可读至文末",bg="#f4f6f2",fg="#506864").pack(side="left")
    tk.Checkbutton(body,text="将原页预览嵌入本地 HTML，最多 16 页，注意保密",variable=preview,
                   bg="#f4f6f2",fg=dark).grid(row=3,columnspan=3,sticky="w",pady=6)
    bar=ttk.Progressbar(body,mode="determinate")
    bar.grid(row=4,columnspan=3,sticky="ew",pady=12)
    tk.Label(body,textvariable=status,bg="#f4f6f2",fg=dark,justify="left",wraplength=565).grid(row=5,columnspan=3,sticky="w")
    def worker(args):
        try:
            out=export(*args[:4],previews=args[4],progress=lambda p,total:jobs.put(("page",p,total)))
            jobs.put(("done",out))
        except Exception as exc:
            jobs.put(("error",str(exc)))
    def receive():
        while True:
            try:
                evt=jobs.get_nowait()
            except queue.Empty:
                break
            if evt[0]=="page":
                _,num,total=evt
                bar['value']=90*num/total
                status.set(f"物理页 {num} / {total}，正在解析并整理复核数据")
            else:
                run.configure(state="normal")
                if evt[0]=="error":
                    bar['value']=0
                    status.set("未能完成。请核对文件、页码及写入权限。")
                    messagebox.showerror("OreRead",evt[1])
                else:
                    bar['value']=100
                    status.set("已保存至 "+str(evt[1]))
                    webbrowser.open((evt[1]/"review.html").resolve().as_uri())
                return
        win.after(120,receive)
    def launch():
        try:
            if not paper.get().strip() or not output.get().strip():
                raise ValueError
            args=(Path(paper.get()),Path(output.get()),int(start.get() or "1"),
                  int(end.get()) if end.get().strip() else None,preview.get())
        except ValueError:
            messagebox.showwarning("OreRead","请选择文件、输出位置并检查页码。")
            return
        run.configure(state="disabled")
        status.set("正在打开文档…")
        threading.Thread(target=worker,args=(args,),daemon=False).start()
        win.after(120,receive)
    run=tk.Button(body,text="开始解析并打开复核页",command=launch,bg=dark,fg="white",relief="flat",
                  font=("Microsoft YaHei",11,"bold"),activebackground="#326963",activeforeground="white",pady=10)
    run.grid(row=6,columnspan=3,sticky="ew",pady=16)
    win.mainloop()
    return 0


def main(argv=None):
    parser=argparse.ArgumentParser(prog="oreread",description="本地科研文献复核")
    parser.add_argument("--version",action="version",version="OreRead "+__version__)
    commands=parser.add_subparsers(dest="command",required=True)
    commands.add_parser("gui",help="选择 PDF 并导出复核页")
    commands.add_parser("seed-gui",help="选择种子工作簿并打开核查报告")
    ex=commands.add_parser("export",help="每份 PDF 独立导出，不覆盖历史结果")
    ex.add_argument("pdf",type=Path,nargs="+")
    ex.add_argument("-o","--output",type=Path,default=Path("outputs"))
    ex.add_argument("--start",type=int,default=1)
    ex.add_argument("--end",type=int)
    ex.add_argument("--preview",action="store_true",help="在 HTML 内嵌最多 16 页原页预览")
    ex.add_argument("--open",action="store_true",help="打开第一份成功生成的复核页")
    ver=commands.add_parser("verify",help="对照导出清单验证文件完整性")
    ver.add_argument("folder",type=Path)
    ver.add_argument("--pdf",type=Path)
    ev=commands.add_parser("score",help="对已封存的完整产品关系按指定表评分")
    ev.add_argument("folder",type=Path)
    ev.add_argument("gold",type=Path)
    au=commands.add_parser("audit-seeds",help="只读核查种子标注表、历史来源和字段完整性")
    au.add_argument("xlsx",type=Path)
    au.add_argument("-o","--output",type=Path,default=Path("outputs"))
    au.add_argument("--catalog",type=Path,help="本地历史来源 JSON 目录或维护备份 ZIP")
    au.add_argument("--notes",type=Path,help="与工作簿摘要绑定的核查笔记 JSON")
    au.add_argument("--open",action="store_true",help="在浏览器打开本地报告")
    args=parser.parse_args(argv)
    if args.command=="audit-seeds":
        from .seed_audit import export_audit
        try:
            out=export_audit(args.xlsx,args.output,args.catalog,args.notes)
            print("复核报告",out.resolve())
            if args.open:
                webbrowser.open((out/"seed-audit.html").resolve().as_uri())
            return 0
        except (ValueError,OSError,KeyError,TypeError,IndexError,RuntimeError) as err:
            print("种子表核查失败",err,file=sys.stderr)
            return 1
    if args.command=="score":
        from .score import evaluate
        import json
        try:
            print(json.dumps(evaluate(args.folder,args.gold),ensure_ascii=False,indent=2))
            return 0
        except (ValueError,OSError,KeyError,TypeError,AttributeError) as err:
            print("评分失败",err,file=sys.stderr)
            return 1
    if args.command in ("gui","seed-gui"):
        try:
            return gui() if args.command=="gui" else seed_gui()
        except Exception as err:
            print("无法启动图形界面。请确认安装了 Tk 并有桌面环境，或使用命令行。",err,file=sys.stderr)
            return 1
    if args.command=="verify":
        try:
            verify(args.folder,args.pdf)
        except (ValueError,OSError,KeyError,TypeError) as err:
            print("校验失败",err,file=sys.stderr)
            return 1
        print("PASS · 文件与导出清单一致。内容准确性仍需人工核查。")
        return 0
    failed=False
    opened=False
    for paper in args.pdf:
        try:
            folder=export(paper,args.output,args.start,args.end,previews=args.preview)
            print(paper.name,"→",folder.resolve())
            if args.open and not opened:
                webbrowser.open((folder/"review.html").resolve().as_uri())
                opened=True
        except (ValueError,OSError) as err:
            print(paper.name,err,file=sys.stderr)
            failed=True
    return int(failed)


if __name__=="__main__":
    sys.exit(main())
