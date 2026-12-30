"""Explicit local demonstration only. No MCP tool writes files."""
import argparse
import json
from pathlib import Path

from .engine import calculate


def export(target: Path):
    cases = json.loads(Path(__file__).with_name("cases.json").read_text("utf-8"))
    results = {k: calculate(k, v) for k, v in cases.items()}
    target.mkdir(parents=True, exist_ok=False)
    for tool, record in results.items():
        folder = target / tool
        folder.mkdir()
        for name in ("provenance.json", "confidence.json", "extraction_log.md"):
            value = record[name]
            body = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
            (folder / name).write_text(body + "\n", encoding="utf8")
        (folder / "result.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        print(tool, json.dumps(record["result"], ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="只导出内置合成样例到新文件夹")
    parser.add_argument("new_folder", type=Path)
    args = parser.parse_args()
    if args.new_folder.exists():
        parser.error("输出目录已存在，请使用新目录")
    export(args.new_folder)


if __name__ == "__main__":
    main()
