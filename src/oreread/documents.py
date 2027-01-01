"""Read bounded local PDF snapshots. Nothing is written back to the input folder."""
import hashlib
import io
import os
import re
from pathlib import Path, PureWindowsPath
import stat

import pdfplumber

from .extraction import doses, analyze
from .quantities import table_doses
from .dose_columns import grid_doses
from .passages import passages
from .process import process_table
from .grids import tables
from .continuation import attach_header

MAX_BYTES = 40 * 1024 * 1024
MAX_PAGES = 400
MAX_TEXT = 12000


class Library:
    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)
        if not self.root.is_dir() or self.root == self.root.parent:
            raise ValueError("选择存放待核 PDF 的专用文件夹")

    def snapshot(self, file: str):
        if (not file or len(file) > 200 or any(c in file for c in '/\\:<>|"*?')
                or not file.lower().endswith(".pdf") or file.strip() != file
                or any(ord(c) < 32 for c in file) or PureWindowsPath(file).is_reserved()):
            raise ValueError("仅接受指定目录下直接存放的 PDF 文件名")
        path = self.root / file
        try:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or path.resolve().parent != self.root or info.st_size > MAX_BYTES):
                raise ValueError("文件不是普通 PDF、存在链接或超过 40 MiB")
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            with os.fdopen(os.open(path, flags), "rb") as stream:
                if not os.path.samestat(info, os.fstat(stream.fileno())):
                    raise ValueError("文件已变化，请重试")
                data = stream.read(MAX_BYTES + 1)
        except OSError:
            raise ValueError("指定目录中没有可读的该文件") from None
        if not data.startswith(b"%PDF-") or len(data) > MAX_BYTES:
            raise ValueError("PDF 文件头无效或文件过大")
        return data

    def read(self, file, start_page, page_count, mode, *, include_previous_header=False):
        if start_page < 1 or not 1 <= page_count <= 5:
            raise ValueError("起始页从 1 开始，每次查看 1 至 5 页")
        data = self.snapshot(file)
        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                n = len(pdf.pages)
                if n > MAX_PAGES or start_page > n:
                    raise IndexError
                result = []
                stop = min(n, start_page + page_count - 1)
                for page in pdf.pages[start_page-1:stop]:
                    entry = dict(page=page.page_number, warnings=[])
                    try:
                        within = page.page_number > start_page
                        lookback = include_previous_header and page.page_number > 1
                        previous = pdf.pages[page.page_number-2] if within or lookback else None
                        self.process(page, entry, mode, previous=previous)
                    except Exception:
                        entry["warnings"].append("本页处理失败，请直接核对原页")
                    result.append(entry)
                meta = {k: str(pdf.metadata[k])[:500] for k in ("Title","Author")
                        if pdf.metadata.get(k)}
        except IndexError:
            raise ValueError("起始页超出范围或原文超过 400 页") from None
        except Exception:
            raise ValueError("无法读取 PDF，请核对文件是否损坏或加密") from None
        return dict(file=file, sha256=hashlib.sha256(data).hexdigest(), total_pages=n,
                    metadata=meta, pages=result, next_page=stop+1 if stop < n else None)

    @staticmethod
    def process(page, entry, mode, *, previous=None):
        text = page.extract_text() or ""
        notes = entry["warnings"]
        if not text.strip():
            notes.append("无可读文字层，可能是扫描页。未执行 OCR")
        if len(text) > MAX_TEXT:
            notes.append("本页文本超长，正文及药剂检索仅含前 12000 个字符")
        text = text[:MAX_TEXT]
        if mode == "text":
            entry["text"] = text
            return
        if mode in ("passages", "evidence"):
            parts = passages(text)
            entry["passages"] = parts[:80]
            if len(parts)>80:
                notes.append("仅显示前 80 个正文或图表标题片段")
            if any(len(line)>2000 for line in text.splitlines()):
                notes.append("正文中超过 2000 字的长行未执行条件提取")
            if mode=="passages":
                return
        if mode in ("reagents", "summary", "evidence"):
            items = doses(text)
            # Some embedded fonts collapse English word spaces at PDF defaults.
            # Only recover explicitly labelled dosage statements on a second pass.
            if "dosage" in text.casefold() or "dose" in text.casefold():
                try:
                    tighter = (page.extract_text(x_tolerance=1) or "")[:MAX_TEXT]
                    if tighter != text:
                        seen = {(x["reagent"], x["value"], x["unit"]) for x in items}
                        for x in doses(tighter):
                            if ((x["reagent"], x["value"], x["unit"]) not in seen
                                    and re.search(r"\b(?:dosage|dose)\b", x["evidence"], re.I)):
                                items.append(dict(x, method="text_tight"))
                except Exception:
                    notes.append("未能按较窄字距复查英文加药语句。")
        from .observations import measured, proportions
        found = tables(page)
        if proportions(text):
            notes.append("检测到溢流与底流的比例列，需核对粒级和单位。不能将比例自动视为金属回收率。")
        header_status = attach_header(page, found, previous, notes)
        if mode == "evidence" and (not text.strip() or len(found)>8 or header_status is False):
            entry["product_scope_limited"] = True
        analyses = [analyze(t["rows"], t.get("spans", []), header_source=t.get("header_source"),
                             summaries=t.get("summary_rows", ()), disputed=t.get("disputed_rows", ()))
                    if mode != "tables" else None
                    for t in found[:8]]
        # A loose alignment cannot establish which wrapped condition belongs to a product.
        for table,analysis in zip(found,analyses):
            if analysis and table.get("evidence_only"):
                analysis.update(experiments=[],partial=[],headers=[],issues=[dict(row=1,reason=table["evidence_only"])])
            if (analysis and table["method"]=="alignment" and
                    any(x.get("product_from_header") for x in analysis["experiments"]+analysis["partial"])):
                analysis.update(experiments=[],partial=[],issues=[dict(row=1,reason="条件行边界不明确，仅保留原表")])
        if mode in ("reagents", "summary", "evidence"):
            items.extend(table_doses(found))
            items.extend(grid_doses(found, analyses))
            entry["reagent_count"] = len(items)
            if mode != "summary":
                entry["reagents"] = items[:50]
                if len(items) > 50:
                    notes.append("仅显示前 50 条药剂记录")
            if mode == "reagents":
                if not items:
                    notes.append("未识别明确的药剂用量。表格或跨行信息需另查")
                return
        entry["table_count"] = len(found)
        if not found:
            notes.append("未定位可信表格，不能据此判断原页没有表格")
        if len(found) > 8:
            notes.append("仅处理本页前 8 个候选表")
        visible = []
        for number, table in enumerate(found[:8], 1):
            rows = table.pop("rows")
            item = dict(index=number, row_count=len(rows), **table)
            if mode in ("tables","evidence"):
                item["rows"] = [[None if cell is None else cell[:240] for cell in row[:32]]
                                for row in rows[:60]]
                if len(rows) > 60 or any(len(row) > 32 or any(len(c or "") > 240 for c in row)
                                         for row in rows):
                    notes.append(f"候选表 {number} 的行、列或文本已截断")
            if mode != "tables":
                data = analyses[number-1]
                process = None if data["headers"] or table.get("evidence_only") else process_table(rows,table.get("spans",[]))
                if table["method"]=="observed_runs":
                    process=measured(rows,table.get("caption"))
                if process:
                    data["issues"]=process["issues"]
                    item["process_count"]=len(process["process"])
                pairs = data["experiments"]
                item["candidate_count"] = len(pairs)
                if mode in ("experiments","evidence"):
                    if process:
                        item["process"]=process["process"][:80]
                        if len(process["process"])>80:
                            notes.append(f"候选表 {number} 条件记录仅返回前 80 条")
                    item["headers"] = data["headers"]
                    item["partial"] = data["partial"][:80]
                    item["issues"] = data["issues"][:80]
                    if len(data["partial"])>80 or len(data["issues"])>80:
                        notes.append(f"候选表 {number} 部分待核项超过 80 条，需核查原件")
                    if len(pairs)>80 or len(data["partial"])>80:
                        entry["product_scope_limited"] = True
                    item["experiments"] = pairs[:80]
                    if not pairs and not item.get("process"):
                        notes.append(f"候选表 {number} 未建立完整关联，请查看 extract_tables")
                    if len(pairs) > 80:
                        notes.append(f"候选表 {number} 仅返回前 80 条")
            visible.append(item)
        if mode == "summary":
            entry["preview"] = text[:240]
            entry["candidate_count"] = sum(x["candidate_count"] for x in visible)
        else:
            entry["tables"] = visible
