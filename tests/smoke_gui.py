from pathlib import Path
import tempfile
import tkinter as tk
from orevision.viewer import Workbench,MODES
from samples import fixtures
with tempfile.TemporaryDirectory() as folder:
    fixtures(Path(folder))
    root=tk.Tk()
    root.withdraw()
    app=Workbench(root)
    for label,tool in MODES.items():
        app.mode.set(label)
        app.reset()
        file="curve"
        app.clicks=[]
        clicks=[[20,120],[220,20],[40,102]]
        if tool=="nyquist_trace":
            file="eis"
            clicks[-1]=[120,30]
        if tool=="xrd_peaks":
            file="peaks"
            clicks[-1]=[70,35]
        if tool=="sem_lengths":
            file="sem"
            clicks=[[30,110],[130,110],[80,50],[130,50]]
        app.load(Path(folder)/(file+".png"))
        app.clicks=clicks
        app.vals["x1"].set("90" if tool=="xrd_peaks" else "10")
        app.vals["x0"].set("10" if tool=="xrd_peaks" else "0")
        app.vals["n"].set("21")
        r=app.calculate()
        root.update_idletasks()
        assert r["status"]=="review",r["status"]
        print(tool,app.note.get())
    root.destroy()
