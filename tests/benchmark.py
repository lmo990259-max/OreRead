"""Visible analytic test set. Never a blind benchmark."""
import json
from pathlib import Path
import tempfile
import math
from PIL import Image, ImageDraw
from orevision.core import evaluate


def benchmark():
    cases=[]
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        for w,h in [(300,180),(640,320),(1000,480)]:
            for ext in ["png","jpg"]:
                for kind in ("saturation","wave"):
                    def model(v):
                        return 15+70*(1-math.exp(-4*v)) if kind=="saturation" else 52+28*math.sin(2*math.pi*v)
                    im = Image.new("RGB",(w+80,h+90),"white")
                    draw=ImageDraw.Draw(im)
                    for y in range(6):
                        yy=30+h-round(h*y/5)
                        draw.line((50,yy,50+w,yy),fill="#cccccc")
                        draw.text((22,yy-6),str(y*20),fill="black")
                    for x in range(6):
                        xx=50+round(w*x/5)
                        draw.text((xx-4,h+40),str(x*2),fill="black")
                    draw.text((53,6),"OreVision   /   synthetic  "+kind+"   /   %",fill="black")
                    draw.line((50,30,50,h+30,w+50,h+30),fill="black",width=1)
                    draw.line((50,35,w+50,h+25),fill="#df582f",width=2)
                    draw.line([(50+i,h+30-round(h*model(i/w)/100)) for i in range(w+1)],fill="#1064a5",width=3)
                    file=kind+"."+ext
                    im.save(root/file,quality=90)
                    args=dict(file=file,source="Synthetic / "+kind,left=50,right=50+w,top=30,bottom=30+h,
                              x=dict(start=0,end=10,unit="min"),y=dict(start=0,end=100,unit="%"),
                              color="#1064a5",tolerance=40,samples=81)
                    r=evaluate("digitize_curve",args,root)
                    err=[abs(p["y"]-model(p["x"]/10)) for p in r["result"]["points"] if p["y"] is not None]
                    cases.append(dict(width=w,height=h,format=ext,kind=kind,requested=81,valid=len(err),
                                      sum_absolute_pp=sum(err),max_pp=max(err,default=None)))
    valid=sum(v["valid"] for v in cases)
    return dict(cases=cases,requested=sum(v["requested"] for v in cases),valid=valid,
                mae_pp=sum(v["sum_absolute_pp"] for v in cases)/valid if valid else None,
                max_pp=max((v["max_pp"] for v in cases if v["valid"]),default=None))


if __name__=="__main__":
    print(json.dumps(benchmark(),indent=2))
