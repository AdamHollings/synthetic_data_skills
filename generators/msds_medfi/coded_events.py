"""Count SNOMED-coded events per clinical table and render the coded-events dashboard (HTML).

Usage: python generators/msds_medfi/coded_events.py
Writes data/msds_medfi/coded_events_analysis.html from coded_events_template.html.
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from generators.msds_medfi import config

# table: (title, description, {category: coded column})
TABLES = {
    "MSD202": ("MSD202 — Antenatal Care Activities",
               "Coded clinical entries per antenatal contact (BP, weight, fundal height, fetal HR, smoking, scans).",
               {"obs": "ObsCode", "find": "FindingCode", "proc": "ProcedureCode"}),
    "MSD302": ("MSD302 — Labour & Delivery Activities",
               "Coded procedures, findings and observations per delivery.",
               {"obs": "ObsCode", "find": "FindingCode", "proc": "ProcedureCode"}),
    "MSD109": ("MSD109 — Findings & Observations (Mother)",
               "Booking observations (BMI, weight, height, BP) plus smoking status and clinical findings.",
               {"obs": "ObsCode", "find": "FindingCode", "proc": "ProcedureCode"}),
    "MSD405": ("MSD405 — Baby Care Activities",
               "Neonatal observations (Apgar, weight, head circ) and procedures (vitamin K, hearing, blood spot).",
               {"obs": "ObsCode", "find": "FindingCode", "proc": "ProcedureCode"}),
    "MSD003": ("MSD003 — Social & Personal Circumstances",
               "SNOMED-coded social circumstances per mother (multiple rows per patient).",
               {"socper": "SocPerSNOMED"}),
    "MSD404": ("MSD404 — Neonatal Diagnoses",
               "SNOMED-coded neonatal diagnoses for admitted babies.",
               {"diag": "Diag"}),
}
CATEGORIES = ["obs", "find", "proc", "socper", "diag"]


def summarise(table, title, sub, columns):
    counts = {cat: Counter() for cat in columns}
    total = coded = 0
    with open(config.OUTPUT_DIR / f"{table}.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            total += 1
            hit = False
            for cat, col in columns.items():
                if row.get(col):
                    counts[cat][row[col]] += 1
                    hit = True
            coded += hit
    out = {"title": title, "sub": f"{sub} {total:,} rows total.", "total": total, "anyCoded": coded}
    for cat in CATEGORIES:
        out[cat] = counts[cat].most_common() if cat in counts else []
    return out


def main():
    data = {t: summarise(t, *spec) for t, spec in TABLES.items()}
    with open(config.OUTPUT_DIR / "MSD001.csv", encoding="utf-8") as f:
        n_mothers = sum(1 for _ in f) - 1
    template = (Path(__file__).parent / "coded_events_template.html").read_text(encoding="utf-8")
    html = (template.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
            .replace("__COHORT__", f"{n_mothers:,} mothers, seed {config.SEED}"))
    out = config.OUTPUT_DIR / "coded_events_analysis.html"
    out.write_text(html, encoding="utf-8")
    print(f"-> {out}")
    for t, d in data.items():
        print(f"  {t}: {d['anyCoded']:,}/{d['total']:,} coded")


if __name__ == "__main__":
    main()
