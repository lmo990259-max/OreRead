"""Local image digitizer. All pixel coordinates use the original raster, origin top left."""
import hashlib
import io
import os
import stat
import math
from pathlib import Path
import numpy as np
from PIL import Image, UnidentifiedImageError
from .models import Axis, Trace, Nyquist, Points, Peaks, Scale

SCHEMAS = {"digitize_curve": Trace, "calibrated_points": Points, "xrd_peaks": Peaks,
           "nyquist_trace": Nyquist, "sem_lengths": Scale}


def decode(root: Path, name: str):
    base = root.resolve(strict=True)
    if (not base.is_dir() or base == base.parent or any(c in name for c in r'\/:*?"<>|')
            or Path(name).suffix.lower() not in {".jpg", ".jpeg", ".png"}
            or Path(name).is_reserved()):
        raise ValueError("只允许已授权目录中的单个 PNG 或 JPEG 文件名")
    try:
        path = base / name
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or path.resolve().parent != base):
            raise ValueError("图片不是普通文件或存在链接")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(path, flags), "rb") as fh:
            opened = os.fstat(fh.fileno())
            if not os.path.samestat(info, opened) or opened.st_nlink != 1:
                raise ValueError("图片已变化，请重新选择")
            raw = fh.read(20_000_001)
        if len(raw) > 20_000_000:
            raise ValueError("图片超过 20 MB")
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG"]) as im:
            w, h = im.size
            if w*h > 12_000_000 or max(w, h) > 12000 or getattr(im, "n_frames", 1) != 1:
                raise ValueError("仅支持不超过 1200 万像素的单帧图片")
            if im.getexif().get(274, 1) != 1:
                raise ValueError("含旋转方向标志，请先按显示方向另存普通 PNG 再标定")
            image = im.convert("RGBA")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError("图片不可读取或格式异常") from exc
    return image, hashlib.sha256(raw).hexdigest()


def convert(axis: Axis, ratio):
    lo, hi = axis.start, axis.end
    if axis.log:
        return 10 ** (math.log10(lo)*(1-ratio) + math.log10(hi)*ratio)
    return lo*(1-ratio) + hi*ratio


def coordinate(f, px, py, uncertainty=1):
    if not (f.left <= px <= f.right and f.top <= py <= f.bottom):
        raise ValueError("采样点超出标定区域，禁止外推")
    def x(v):
        return convert(f.x, (v-f.left)/(f.right-f.left))
    def y(v):
        return convert(f.y, (f.bottom-v)/(f.bottom-f.top))
    return dict(px=px, py=py, x=x(px), y=y(py), quality="read",
                x_interval=sorted([x(max(px-1,f.left)), x(min(px+1,f.right))]),
                y_interval=sorted([y(max(py-uncertainty,f.top)), y(min(py+uncertainty,f.bottom))]))


def trace(f, image, full=False):
    target = [int(f.color[i:i+2],16) for i in (1,3,5)]
    if min(target) > 225:
        raise ValueError("颜色过于接近白色背景")
    if f.samples > f.right-f.left+1:
        raise ValueError("采样数超过可用像素列")
    region = np.asarray(image.crop((f.left, f.top, f.right+1, f.bottom+1)))
    mask = region[:,:,3] >= 200
    for i, level in enumerate(target):
        mask &= np.abs(region[:,:,i].astype(np.int16)-level) <= f.tolerance
    if mask.mean() > 0.40:
        raise ValueError("颜色匹配区域过大，请核对背景或减小容差")
    idx = np.arange(mask.shape[1]) if full else np.linspace(0,mask.shape[1]-1,f.samples).round().astype(int)
    points = []
    for k in idx:
        px = int(k)+f.left
        hits = np.flatnonzero(mask[:,k])
        reason = None
        if len(hits)==0:
            reason = "missing"
        elif int(hits[-1]-hits[0])+1 != len(hits):
            reason = "ambiguous"
        elif len(hits) > f.max_thickness:
            reason = "thick"
        if reason:
            points.append(dict(px=px, x=convert(f.x, (px-f.left)/(f.right-f.left)),
                               py=None, y=None, quality=reason))
        else:
            py = f.top + (int(hits[0])+int(hits[-1]))/2
            points.append(coordinate(f, px, py, 1+(len(hits)-1)/2))
    return points


def peak_candidates(f, points):
    if f.x.unit not in {"2theta_deg","2θ°","2θ (°)"} or f.x.log or f.y.log or f.y.start >= f.y.end:
        raise ValueError("XRD 需线性 2theta_deg 横轴和向上递增的线性强度轴")
    values = [p["y"] for p in points]
    peaks = []
    i = 1
    while i < len(values)-1:
        v = values[i]
        if v is None or values[i-1] is None or v <= values[i-1]:
            i += 1
            continue
        j = i
        while j+1 < len(values) and values[j+1] == v:
            j += 1
        if j+1 < len(values) and values[j+1] is not None and v > values[j+1]:
            sides = []
            for idx, step in ((i,-1),(j,1)):
                low = v
                for k in range(1,f.window_px+1):
                    q = idx+step*k
                    if q < 0 or q >= len(values) or values[q] is None or values[q] > v:
                        break
                    low = min(low,values[q])
                sides.append(v-low)
            if min(sides) >= f.min_prominence:
                peak = dict(points[(i+j)//2], local_drop=min(sides))
                peak["x_interval"] = [min(points[i]["x_interval"]+points[j]["x_interval"]),
                                      max(points[i]["x_interval"]+points[j]["x_interval"])]
                peaks.append(peak)
        i = j+1
    if len(peaks) > 150:
        raise ValueError("候选峰过多，请缩小区域或提高阈值")
    return peaks


def lengths(f, width, height):
    def measure(seg):
        if any(x>=width or y>=height for x,y in seg):
            raise ValueError("坐标超出原图")
        return math.dist(*seg)
    span = measure(f.scale)
    err = 2*math.sqrt(2)
    if span < 10:
        raise ValueError("标尺至少需 10 像素")
    result = []
    for seg in f.segments:
        value = measure(seg)
        if value <= 0:
            raise ValueError("测量端点重合")
        result.append(dict(pixels=value, length=f.length*value/span, unit=f.unit,
                           interval=[f.length*max(0,value-err)/(span+err), f.length*(value+err)/(span-err)]))
    return dict(scale_pixels=span, segments=result)


def evaluate(name, data, root):
    if name not in SCHEMAS:
        raise ValueError("工具名无效")
    f = SCHEMAS[name].model_validate(data)
    image, sha = decode(root, f.file)
    w, h = image.size
    notes, gaps = [], {}
    if isinstance(f, Scale):
        result = lengths(f,w,h)
        notes.append("端点每个方向按 ±1 像素估算，仅代表原图平面投影，假设标尺与目标等比例。")
        status = "review"
    else:
        if f.right >= w or f.bottom >= h:
            raise ValueError("标定框超出图片")
        if (f.x.unit in {"V","mV"} or f.y.unit in {"V","mV"}) and not f.reference:
            notes.append("缺少电位参比信息，请核实电极与介质后再比较。")
        if isinstance(f, Points):
            pts = [coordinate(f,*p) for p in f.points]
            notes.append("按手选顺序保留回扫和同横坐标的多个点，未判断曲线归属。")
        else:
            pts = trace(f,image,full=isinstance(f,Peaks))
            notes.append("自动按颜色逐列读数。同色图例、轴线及完全重叠的曲线需回看原图。")
        for p in pts:
            if p["quality"] != "read":
                gaps.setdefault(p["quality"],[]).append(p["px"])
        valid = sum(p["y"] is not None for p in pts)
        status = "review" if valid else "insufficient"
        result = dict(valid=valid, attempted=len(pts), x_unit=f.x.unit, y_unit=f.y.unit)
        if isinstance(f, Peaks):
            result["peaks"] = peak_candidates(f,pts)
            notes.append("仅报告局部候选峰。断线不插值，缺峰不代表物相不存在，不做物相鉴定。")
            if not result["peaks"]:
                status = "insufficient"
        else:
            result["points"] = pts
        if isinstance(f, Nyquist):
            if f.x.unit != f.y.unit or f.x.unit not in {"ohm","kohm","Ω","kΩ","Ω·cm²","ohm*cm2"}:
                raise ValueError("阻抗单位需一致，请核对面积归一化")
            for p in pts:
                p.update(re=p["x"],im=None if p["y"] is None else (p["y"] if f.ordinate=="Im" else -p["y"]),
                         frequency_Hz=None)
            notes.append("按声明的纵轴符号换算。未推断频率、等效电路、阻值分解或反应机理。")
    labels = {"missing":"未命中颜色","ambiguous":"同列有多个色段","thick":"色段过厚"}
    counts = [f"{k} · {labels[k]}，共 {len(v)} 列" for k,v in gaps.items()]
    if isinstance(f,Peaks) and not result["peaks"]:
        counts.append("窗口内没有足够连续且超过落差阈值的峰。")
    return {"schema":"orevision.result/1","version":"0.1.0b1","tool":name,"result":result,
            "review_required":True,"training_allowed":False,"status":status,"warnings":notes,
            "provenance.json":{"sha256":sha,"size":[w,h],"input":f.model_dump(),
                               "coordinates":"原图左上原点，右下为正，单位 px"},
            "confidence.json":{"omitted_pixel_columns":gaps,"human_verified":False,
                               "limits":"区间仅估计像素选点与线宽影响，坐标轴视为精确，不含标定偏差及实验误差。"},
            "extraction_log.md":"# OreVision\n\n"+"\n".join("- "+s for s in counts+notes)}
