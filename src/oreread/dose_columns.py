"""Explicit reagent column headers. A g/t unit alone is never a dosage label."""
import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple

from .quantities import CHEM, METALS


class DoseColumn(NamedTuple):
    agent: str
    stage: str
    unit: str


STAGES = {
    "rougher": ("rougher", "roughing", "粗选"),
    "scavenger": ("scavenger", "scavenging", "扫选"),
    "cleaner": ("cleaner", "cleaning", "精选"),
}
PHASE = re.compile("|".join(v for terms in STAGES.values() for v in terms), re.I)
CHEMICAL = re.compile(CHEM.replace(" ", ""), re.I)
METAL = re.compile(rf"(?:{METALS}|As|Mn|Mo|Cd|Cr|S|Sn|Li|Si|Al|Ti|Mg|Ca|Pb|Pt|Pd|Bi|U|Te|Se)", re.I)
UNITS = {"g/t":"g/t", "kg/t":"kg/t", "mg/l":"mg/L"}
LABEL = re.compile(r"(.+?)[/,]?(?:\((kg/t|g/t|mg/l)\)|\[(kg/t|g/t|mg/l)\]|(kg/t|g/t|mg/l))", re.I)
READING = re.compile(r"([0-9]{1,8}(?:\.[0-9]{1,10})?|\.[0-9]{1,10})\s*(kg/t|g/t|mg/l)?", re.I)


def phase_name(label):
    return next((k for k,v in STAGES.items() if label.casefold() in v), "")


def normalized(value):
    text = unicodedata.normalize("NFKC", str(value or "")).replace("–","-")
    return re.sub(r"g[·⋅.]?t(?:\^)?[−-]1", "g/t", re.sub(r"\s+", "", text), flags=re.I)


@lru_cache(maxsize=256)
def dose_column(header):
    """Identify a named reagent, an explicit dosage, or an explicit reagent class."""
    if not header or len(header)>100:
        return None
    match = LABEL.fullmatch(normalized(header))
    if not match:
        return None
    unit = UNITS[next(x for x in match.groups()[1:] if x).casefold()]
    stem = match[1]
    phase = PHASE.match(stem)
    stage = phase[0] if phase else ""
    stem = stem[len(stage):]
    if re.fullmatch(r"dosage|dose|reagentdosage|剂量|药剂用量|用量", stem, re.I):
        return DoseColumn("", stage, unit)
    agent = re.sub(r"^(?:dose|dosage)of|(?:dose|dosage|用量|剂量)$", "", stem, flags=re.I)
    if not agent or METAL.fullmatch(agent):
        return None
    # Unknown codes need an explicit dose label and a numeric identifier.
    if CHEMICAL.fullmatch(agent) or (agent != stem and re.fullmatch(r"[A-Z]{1,6}-?[0-9]{1,5}[A-Z]?",agent)):
        return DoseColumn(agent, stage, unit)
    return None


def dose_value(text, column):
    """Preserve printed precision and reject conflicting units and composites."""
    value = unicodedata.normalize("NFKC", str("" if text is None else text)).strip()
    match = READING.fullmatch(value)
    if match and (not match[2] or match[2].casefold() == column.unit.casefold()):
        return match[1]
    return None


def grid_doses(tables, analyses):
    """One occurrence per source cell, even when a cell spans products or metals."""
    for number, (table, data) in enumerate(zip(tables, analyses), 1):
        if table["method"] != "grid" or not data:
            continue
        cells = {}
        for record in data["experiments"] + data["partial"]:
            for label, ref in record["condition_sources"].items():
                spec = dose_column(label)
                if not spec or not spec.agent:
                    continue
                row, col = ref["row"], ref["column"]
                raw = table["rows"][row-1][col-1]
                value = dose_value(raw, spec)
                if value is None:
                    continue
                header = record["header_row"]
                heading = next(h for h in data["headers"] if h["row"] == header)
                source = table.get("header_source")
                header_rows = source["rows"] if source else table["rows"][header-1:header-1+heading["depth"]]
                parts = [str(r[col-1] or "").strip() for r in header_rows]
                title = " ".join(x for x in parts if x)
                start = len(title) + 3
                cells[row, col] = dict(
                    reagent=spec.agent, value=value, unit=spec.unit, line=None,
                    stage=spec.stage or None, part=None, qualifier="", expression=None,
                    evidence=title+" | "+str(raw).strip(), span=[start,start+len(value)],
                    table=number, row=row, column=col, header_row=header, bbox=table["bbox"],
                    printed_table=table.get("printed_table"), caption=table.get("caption"),
                    method="dose_column", **({"header_page":source["page"]} if source else {}))
        for key in sorted(cells):
            yield cells[key]
