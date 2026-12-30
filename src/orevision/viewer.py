"""Local point-and-click front end. File creation is separate from the MCP service."""
import csv
from datetime import datetime
import json
from pathlib import Path

from .core import decode, evaluate


def export_result(folder, record):
    folder = Path(folder)
    folder.mkdir(exist_ok=False)
    for name in ("provenance.json","confidence.json","extraction_log.md","result.json"):
        data = record if name == "result.json" else record[name]
        text = data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)
        (folder/name).write_text(text+"\n",encoding="utf8")
    r = record["result"]
    rows = r.get("points",r.get("peaks",r.get("segments",[])))
    fields = list(dict.fromkeys(key for row in rows for key in row))
    if not fields:
        fields = ["px","py","x","y","quality"]
    if "x_unit" in r:
        fields += ["x_unit","y_unit"]
    with (folder/"readings.csv").open("x",encoding="utf-8-sig",newline="") as h:
        writer = csv.DictWriter(h,fieldnames=fields)
        writer.writeheader()
        for row in rows:
            values = {k:row.get(k,r.get(k)) for k in fields}
            for k,v in values.items():
                if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")):
                    values[k] = "'" + v
            writer.writerow(values)


MODES = {
    "浮选或普通曲线":"digitize_curve", "手动点选或电化学回扫":"calibrated_points",
    "EIS 阻抗图":"nyquist_trace", "XRD 候选峰":"xrd_peaks", "SEM 标尺测长":"sem_lengths"
}


class Workbench:
    def __init__(self, root):
        from tkinter import ttk, StringVar, Canvas
        self.root = root
        root.title("OreVision  |  矿物加工图谱估读    0.1.0 Beta 1")
        root.geometry("1140x770")
        root.minsize(870,660)
        self.image = self.path = None
        self.clicks = []
        self.zoom = 1
        self.info = StringVar(value="先打开原图。请使用单张、未旋转的 PNG 或 JPG。")
        self.guide = StringVar()
        self.mode = StringVar(value=next(iter(MODES)))
        self.vals = {}
        toolbar = ttk.Frame(root,padding=(12,10))
        toolbar.pack(fill="x")
        for label, fn in [("打开图片",self.choose),("适应窗口",self.fit),("放大",lambda:self.resize(1.5)),
                          ("缩小",lambda:self.resize(.67)),("撤销一点",self.undo),("清空",self.clear)]:
            ttk.Button(toolbar,text=label,command=fn).pack(side="left",padx=2)
        ttk.Label(toolbar,text="  只读原图  /  结果须人工复核").pack(side="right")
        ttk.Label(root,textvariable=self.info,padding=(14,8),foreground="#165a59",wraplength=1050).pack(side="bottom",fill="x")
        panel=ttk.Frame(root,padding=(12,4))
        panel.pack(side="right",fill="y")
        ttk.Label(panel,text="01    选择任务",font=("Microsoft YaHei UI",11,"bold")).pack(anchor="w")
        box=ttk.Combobox(panel,textvariable=self.mode,state="readonly",values=list(MODES),width=28)
        box.pack(fill="x",pady=5)
        box.bind("<<ComboboxSelected>>",lambda e:self.reset())
        ttk.Label(panel,textvariable=self.guide,wraplength=305,foreground="#17675c").pack(anchor="w",pady=3)
        fields=ttk.Frame(panel)
        fields.pack(fill="x")
        for i,(key,caption,val) in enumerate([
            ("source","来源 / 图号",""), ("x0","横轴左值","0"), ("x1","横轴右值","10"),
            ("xu","横轴单位","min"), ("y0","纵轴底值","0"), ("y1","纵轴顶值","100"),
            ("yu","纵轴单位","%"), ("scale","坐标模式","线性"), ("ref","参比电极",""),
            ("sign","EIS 纵轴","-Im"),("n","采样列数","51"),("tol","颜色容差","35"),
            ("peak","XRD 最小落差","10"),("bar","SEM 标尺长","10"),("unit","SEM 单位","um")]):
            var = self.vals[key] = StringVar(value=val)
            ttk.Label(fields,text=caption).grid(row=i,column=0,sticky="w",pady=1)
            opts = {"scale":["线性","横轴对数","纵轴对数","双对数"],"sign":["-Im","Im"],"unit":["um","nm","mm"]}.get(key)
            inp = ttk.Combobox(fields,textvariable=var,values=opts,state="readonly",width=21) if opts else ttk.Entry(fields,textvariable=var,width=24)
            inp.grid(row=i,column=1,padx=(6,0),sticky="ew",pady=1)
        ttk.Label(panel,text="02    核对标定后估读",font=("Microsoft YaHei UI",11,"bold")).pack(anchor="w",pady=6)
        actions = ttk.Frame(panel)
        actions.pack(fill="x")
        ttk.Button(actions,text="预览读数",command=lambda:self.run(False)).pack(side="left",expand=True,fill="x")
        ttk.Button(actions,text="导出 CSV 和溯源",command=lambda:self.run(True)).pack(side="left",expand=True,fill="x")
        self.note = StringVar(value="")
        ttk.Label(panel,textvariable=self.note,wraplength=300).pack(anchor="w",pady=4)
        frame=ttk.Frame(root)
        frame.pack(fill="both",expand=True,padx=(12,0))
        self.canvas=Canvas(frame,background="#e1e8e7",highlightthickness=0)
        h=ttk.Scrollbar(frame,orient="horizontal",command=self.canvas.xview)
        v=ttk.Scrollbar(frame,orient="vertical",command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=h.set,yscrollcommand=v.set)
        frame.rowconfigure(0,weight=1)
        frame.columnconfigure(0,weight=1)
        self.canvas.grid(row=0,column=0,sticky="nsew")
        h.grid(row=1,column=0,sticky="ew")
        v.grid(row=0,column=1,sticky="ns")
        self.canvas.bind("<Button-1>",self.click)
        self.reset()

    @property
    def tool(self):
        return MODES[self.mode.get()]

    def reset(self):
        name=self.tool
        sem=name=="sem_lengths"
        self.guide.set("点标尺两端，再依次点每段的两个端点。只需填写来源、标尺长度与单位。" if sem else
                       "先点坐标框左下、右上，再依次点数据点。填原图刻度和单位，可沿曲线回扫。" if name=="calibrated_points" else
                       "先点坐标框左下、右上，再点目标曲线颜色。按框角对应的刻度填值。")
        units={"nyquist_trace":("ohm","ohm"),"xrd_peaks":("2theta_deg","a.u."),
               "digitize_curve":("min","%"),"calibrated_points":("V","mA")}.get(name)
        if units:
            self.vals["xu"].set(units[0])
            self.vals["yu"].set(units[1])
        self.vals["scale"].set("线性")
        self.clear()

    def choose(self):
        from tkinter import filedialog,messagebox
        p=filedialog.askopenfilename(filetypes=[("PNG / JPEG","*.png *.jpg *.jpeg")])
        if p:
            try:
                self.load(Path(p))
            except Exception as e:
                messagebox.showerror("无法打开",str(e)[:300])

    def load(self,path):
        self.image,self.sha=decode(path.parent,path.name)
        self.path=path
        self.vals["source"].set(path.stem)
        self.clicks=[]
        self.fit()
        self.info.set(f"{path.name}   ·   {self.image.width} × {self.image.height} 像素   ·   请核实默认刻度和单位，补充图号与工况。")

    def fit(self):
        if self.image:
            self.root.update_idletasks()
            w,h=self.image.size
            self.zoom=min(3,max(self.canvas.winfo_width()-4,250)/w,max(self.canvas.winfo_height()-4,250)/h)
            self.draw()

    def resize(self,factor):
        if self.image:
            self.zoom=min(8, max(.04,self.zoom*factor),math_limit(self.image))
            self.draw()

    def clear(self):
        self.clicks=[]
        self.draw()

    def undo(self):
        if self.clicks:
            self.clicks.pop()
        self.draw()

    def click(self,event):
        if self.image is None:
            return
        x=int(self.canvas.canvasx(event.x)/self.sx)
        y=int(self.canvas.canvasy(event.y)/self.sy)
        if 0<=x<self.image.width and 0<=y<self.image.height:
            if self.tool not in {"sem_lengths","calibrated_points"} and len(self.clicks)>=3:
                self.clicks.pop()
            self.clicks.append([x,y])
            self.overlay()

    def draw(self):
        if self.image is None:
            return
        from PIL import ImageTk
        w,h=self.image.size
        size=(max(1,round(w*self.zoom)),max(1,round(h*self.zoom)))
        self.sx,self.sy=size[0]/w,size[1]/h
        self.photo=ImageTk.PhotoImage(self.image.resize(size))
        self.canvas.delete("all")
        self.canvas.create_image(0,0,anchor="nw",image=self.photo)
        self.canvas.configure(scrollregion=(0,0,*size))
        self.overlay()

    def overlay(self,points=()):
        self.canvas.delete("marks")
        def pos(x,y):
            return ((x+.5)*self.sx,(y+.5)*self.sy)
        for i,(x,y) in enumerate(self.clicks):
            a,b=pos(x,y)
            self.canvas.create_oval(a-4,b-4,a+4,b+4,outline="#f04a28",width=2,tags="marks")
            if i%2==1 and self.tool=="sem_lengths":
                self.canvas.create_line(*pos(*self.clicks[i-1]),a,b,fill="#f04a28",width=2,tags="marks")
            elif i==1:
                self.canvas.create_rectangle(*pos(*self.clicks[0]),a,b,outline="#058476",width=2,tags="marks")
        for p in points:
            if p["py"] is not None:
                a,b=pos(p["px"],p["py"])
                self.canvas.create_oval(a-2,b-2,a+2,b+2,fill="#e1431d",outline="white",tags="marks")
        self.note.set(f"已选 {len(self.clicks)} 点   ·   {self.zoom:.0%}   ·   最近点 {self.clicks[-1:]}")

    def parameters(self):
        if not self.path or len(self.clicks)<3:
            raise ValueError("请先打开图片，按说明完成点选。")
        v={k:s.get().strip() for k,s in self.vals.items()}
        pts=self.clicks
        out=dict(file=self.path.name,source=v["source"])
        if self.tool=="sem_lengths":
            if len(pts)%2:
                raise ValueError("请补齐最后一段的终点")
            return dict(**out,scale=pts[:2],segments=[pts[i:i+2] for i in range(2,len(pts),2)],
                        unit=v["unit"],length=float(v["bar"]))
        def axis(k,label):
            return dict(start=float(v[k+"0"]),end=float(v[k+"1"]),unit=v[k+"u"],
                        log=v["scale"] in [label+"轴对数","双对数"])
        out.update(left=pts[0][0],bottom=pts[0][1],right=pts[1][0],top=pts[1][1],
                   x=axis("x","横"),y=axis("y","纵"),reference=v["ref"] or None)
        if self.tool=="calibrated_points":
            return dict(**out,points=pts[2:])
        color="#%02x%02x%02x"%self.image.getpixel(tuple(pts[2]))[:3]
        out.update(color=color,tolerance=int(v["tol"]),samples=int(v["n"]))
        if self.tool=="xrd_peaks":
            out.update(min_prominence=float(v["peak"]))
        if self.tool=="nyquist_trace":
            out.update(ordinate=v["sign"])
        return out

    def calculate(self):
        record=evaluate(self.tool,self.parameters(),self.path.parent)
        if record["provenance.json"]["sha256"]!=self.sha:
            raise ValueError("原图已改变，请重新载入与标定")
        r=record["result"]
        self.overlay(r.get("peaks",r.get("points",[])))
        if "segments" in r:
            val=r["segments"][0]
            summary=f"共 {len(r['segments'])} 段，第一段约 {val['length']:.5g} {val['unit']}"
        elif "peaks" in r:
            summary=f"候选峰 {len(r['peaks'])} 个   "+", ".join(f"{p['x']:.4g}°" for p in r["peaks"][:5])
        else:
            good=[p for p in r["points"] if p["y"] is not None]
            summary=f"可读 {len(good)}/{r['attempted']} 列或点"
            if good:
                summary+=f"   首点 ({good[0]['x']:.5g}, {good[0]['y']:.5g})"
        self.note.set(summary)
        self.info.set("  ".join(record["warnings"]))
        return record

    def run(self,write):
        from tkinter import filedialog,messagebox
        try:
            record=self.calculate()
            if write:
                parent=filedialog.askdirectory(title="选择保存位置，将新建独立结果目录")
                if parent:
                    target=Path(parent)/datetime.now().strftime("OreVision-%Y%m%d-%H%M%S-%f")
                    export_result(target,record)
                    self.info.set("已保存到 "+str(target))
        except Exception as exc:
            messagebox.showerror("请检查图片和参数",str(exc)[:350])


def math_limit(image):
    return (16_000_000/(image.width*image.height))**0.5


def main():
    import tkinter as tk
    root=tk.Tk()
    Workbench(root)
    root.mainloop()


if __name__=="__main__":
    main()
