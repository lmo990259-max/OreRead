"""Original synthetic reference charts, no research data."""
from pathlib import Path
import math
from PIL import Image, ImageDraw

COLOR = "#1268bc"


def fixtures(directory):
    for key in ("curve", "gap", "twin", "peaks", "eis", "empty", "sem"):
        im = Image.new("RGB", (241, 141), "white")
        d = ImageDraw.Draw(im)
        d.rectangle((19,19,221,121),outline="#333333")
        for p in range(40,220,40):
            d.line((p,20,p,120), fill="#dedede")
        if key in ("curve","gap","twin"):
            d.line((20,110,220,30),fill=COLOR,width=3)
            d.line((20,30,220,110),fill="#d54522",width=2)
            if key=="gap":
                d.rectangle((112,20,127,120),fill="white")
            if key=="twin":
                d.line((20,45,220,45),fill=COLOR,width=2)
        if key=="peaks":
            d.line([(20+i,round(110-75*math.exp(-((i-50)/6)**2)-50*math.exp(-((i-150)/9)**2))) for i in range(201)],fill=COLOR,width=1)
        if key=="eis":
            d.arc((20,30,220,210),180,360,fill=COLOR,width=2)
        if key=="sem":
            d.line((30,110,130,110),fill="black",width=2)
            d.ellipse((80,25,130,75),outline="#333333")
        im.save(directory/(key+".png"))


def sample(file="curve.png"):
    return dict(file=file,source="合成图 1 / 样品 A",left=20,right=220,top=20,bottom=120,
                x=dict(start=0,end=10,unit="min"),y=dict(start=0,end=100,unit="%"),
                color=COLOR,tolerance=20,samples=21)


def examples():
    points=sample()
    for key in ["samples","color","tolerance"]:
        points.pop(key)
    points.update(points=[[20,110],[120,70],[120,60],[220,30]])
    xrd=sample("peaks.png")
    xrd.update(x=dict(start=10,end=90,unit="2theta_deg"),y=dict(start=0,end=100,unit="a.u."),
               min_prominence=15,window_px=27)
    eis=sample("eis.png")
    eis.update(x=dict(start=0,end=20,unit="ohm"),y=dict(start=0,end=10,unit="ohm"),ordinate="-Im")
    sem=dict(file="sem.png",source="合成图 2 / 横向量取",scale=[[30,110],[130,110]],length=10,unit="um",
             segments=[[[80,50],[130,50]]])
    return {"digitize_curve":sample(), "calibrated_points":points, "nyquist_trace":eis,
            "xrd_peaks":xrd, "sem_lengths":sem}
