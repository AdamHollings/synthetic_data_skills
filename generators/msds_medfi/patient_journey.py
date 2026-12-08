"""Trace example pregnancies through every MSDS table and render an interactive network (HTML).

Usage: python generators/msds_medfi/patient_journey.py [--examples 3] [--pregnancy PG00003706]
Picks up to N real pregnancies per clinical scenario (delivery route, complication, outcome,
ethnic group); the page offers a scenario dropdown and cycles through the examples.
Also counts dataset-wide orphan rows for every parent-child link.
"""

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from generators.msds_medfi import config
from generators.msds_medfi.constraints import TABLE_LINKS
from generators.msds_medfi.distributions import SNOMED_CODES
from generators.msds_medfi.ethnicity import ETHNIC_GROUP_5

# Display only: name, group, expected cardinality. Links come from constraints.TABLE_LINKS.
DISPLAY = {
    "MSD001": ("Mother demographics", "Mother", ""),
    "MSD002": ("GP practice registration", "Mother", "1 : 1..N"),
    "MSD003": ("Social & personal circumstances", "Mother", "1 : 0..N"),
    "MSD004": ("Overseas visitor status", "Mother", "1 : 0..N"),
    "MSD101": ("Pregnancy & booking", "Pregnancy", "1 : 1..N"),
    "MSD102": ("Maternity care plan", "Pregnancy", "1 : 0..N"),
    "MSD103": ("Dating scan", "Pregnancy", "1 : 0..N"),
    "MSD104": ("Scored assessment (booking)", "Pregnancy", "1 : 0..N"),
    "MSD105": ("Provisional diagnosis", "Pregnancy", "1 : 0..N"),
    "MSD106": ("Diagnosis", "Pregnancy", "1 : 0..N"),
    "MSD107": ("Medical history", "Pregnancy", "1 : 0..N"),
    "MSD108": ("Family history", "Pregnancy", "1 : 0..N"),
    "MSD109": ("Findings & observations", "Pregnancy", "1 : 0..N"),
    "MSD201": ("Antenatal care contact", "Antenatal", "1 : 0..N"),
    "MSD202": ("Care activity (pregnancy)", "Antenatal", "1 : 0..N"),
    "MSD203": ("Scored assessment (contact)", "Antenatal", "1 : 0..N"),
    "MSD301": ("Labour & delivery", "Labour", "1 : 0..1"),
    "MSD302": ("Care activity (labour)", "Labour", "1 : 0..N"),
    "MSD401": ("Baby demographics", "Baby", "1 : 1..N"),
    "MSD402": ("Neonatal admission", "Baby", "1 : 0..N"),
    "MSD403": ("Provisional diagnosis (neonatal)", "Baby", "1 : 0..N"),
    "MSD404": ("Diagnosis (neonatal)", "Baby", "1 : 0..N"),
    "MSD405": ("Care activity (baby)", "Baby", "1 : 0..N"),
    "MSD406": ("Scored assessment (baby)", "Baby", "1 : 0..N"),
    "MSD501": ("Hospital provider spell", "Hospital", "1 : 0..N"),
    "MSD502": ("Spell commissioner", "Hospital", "1 : 1..N"),
    "MSD503": ("Ward stay", "Hospital", "1 : 1..N"),
    "MSD504": ("Assigned care professional", "Hospital", "1 : 0..N"),
}

# table: (parent, FK, own key used by children, name, group, rule), in parent-first order
LINKS = {"MSD001": (None, "LPIDMother", "LPIDMother", *DISPLAY["MSD001"])}
for child, parent, key in TABLE_LINKS:
    own = next((k for c, p, k in TABLE_LINKS if p == child), None)
    LINKS[child] = (parent, key, own, *DISPLAY[child])
BABY_TABLES = {"MSD402", "MSD403", "MSD404", "MSD405", "MSD406"}
BOILERPLATE = {"OrgCodeProvider", "RecordNumber", "UniqSubmissionID", "RPStartDate", "RPEndDate",
               "Effective_From", "Person_ID_Mother", "Person_ID_Baby", "UniqPregID"}
CODED_FIELDS = ["ProcedureCode", "FindingCode", "ObsCode", "Diag", "ProvDiag", "PrevDiag",
                "SocPerSNOMED", "Situation", "ToolTypeSNOMED"]
DELIVERY = {"0": "spontaneous vertex", "1": "spontaneous other cephalic", "2": "low forceps",
            "3": "other forceps", "4": "ventouse", "5": "breech", "6": "breech extraction",
            "7": "elective caesarean", "8": "emergency caesarean", "9": "other"}
LABELS = {code: key.replace("_", " ") for key, code in SNOMED_CODES.items()}


def read(table):
    with open(config.OUTPUT_DIR / f"{table}.csv", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def profiles():
    """Per-pregnancy facts used to match scenarios."""
    ld_preg = {r["LabourDeliveryID"]: r["PregnancyID"] for r in read("MSD301")}
    mother_eth, mother_died = {}, set()
    for r in read("MSD001"):
        mother_eth[r["LPIDMother"]] = ETHNIC_GROUP_5.get(r["EthnicCategoryMother"])
        if r["PersonDeathDateMother"]:
            mother_died.add(r["LPIDMother"])
    admitted = {r["LPIDBaby"] for r in read("MSD402")}
    findings = defaultdict(set)
    for r in read("MSD109"):
        if r.get("FindingCode"):
            findings[r["PregnancyID"]].add(r["FindingCode"])
    pph = {r["PregnancyID"] for t in ("MSD105", "MSD106") for r in read(t)
           if SNOMED_CODES["pph"] in (r.get("Diag"), r.get("ProvDiag"))}
    prof = {}
    for r in read("MSD101"):
        p = r["PregnancyID"]
        prof[p] = {"eth": mother_eth.get(r["LPIDMother"]), "pph": p in pph,
                   "died": r["LPIDMother"] in mother_died,
                   "prev_cs": (r.get("PreviousCaesareanSections") or "0") != "0",
                   "gdm": SNOMED_CODES["gdm"] in findings[p],
                   "pe": SNOMED_CODES["pre_eclampsia"] in findings[p],
                   "n": 0, "live": True, "admitted": False}
    for r in read("MSD401"):
        p = prof[ld_preg[r["LabourDeliveryID"]]]
        p["n"] += 1
        p["method"] = r["DeliveryMethodCode"]
        p["gest"] = int(r["GestationLengthBirth"]) // 7
        p["live"] &= r["PregOutcome"] == "01"
        p["admitted"] |= r["LPIDBaby"] in admitted
    return prof


def _typical(p):
    return p["n"] == 1 and p["live"] and not p["gdm"] and not p["pe"]


def _ethnic(group):
    return lambda p: p["n"] == 1 and p["live"] and p["eth"] == group


# (id, group, label, predicate on a pregnancy profile)
SCENARIOS = [
    ("svd", "Delivery routes", "Spontaneous vaginal birth", lambda p: _typical(p) and p["method"] in ("0", "1")),
    ("instrumental", "Delivery routes", "Instrumental birth (forceps / ventouse)",
     lambda p: _typical(p) and p["method"] in ("2", "3", "4")),
    ("elective_cs", "Delivery routes", "Elective caesarean", lambda p: _typical(p) and p["method"] == "7"),
    ("emergency_cs", "Delivery routes", "Emergency caesarean", lambda p: _typical(p) and p["method"] == "8"),
    ("pre_eclampsia", "Complications", "Pre-eclampsia", lambda p: p["pe"]),
    ("gdm", "Complications", "Gestational diabetes", lambda p: p["gdm"]),
    ("preterm", "Complications", "Preterm birth (< 37 weeks)", lambda p: p["n"] == 1 and p["gest"] < 37),
    ("pph", "Complications", "Postpartum haemorrhage", lambda p: p["pph"]),
    ("prev_cs", "Complications", "Previous caesarean", lambda p: p["prev_cs"]),
    ("twins", "Babies & outcomes", "Twins", lambda p: p["n"] == 2),
    ("triplets", "Babies & outcomes", "Triplets", lambda p: p["n"] == 3),
    ("neonatal", "Babies & outcomes", "Neonatal admission", lambda p: p["admitted"]),
    ("stillbirth", "Babies & outcomes", "Stillbirth", lambda p: not p["live"]),
    ("maternal_death", "Babies & outcomes", "Maternal death", lambda p: p["died"]),
    *[(f"eth_{g.lower()}", "Ethnic groups", g, _ethnic(g)) for g in ("White", "Asian", "Black", "Mixed", "Other")],
]


def pick_scenarios(prof, k):
    rng = random.Random(config.SEED)
    out = []
    for sid, group, label, pred in SCENARIOS:
        matches = sorted(p for p, v in prof.items() if v["n"] and pred(v))
        if matches:
            out.append({"id": sid, "group": group, "label": label, "matches": len(matches),
                        "pregs": rng.sample(matches, min(k, len(matches)))})
        else:
            print(f"  scenario '{label}': no matching pregnancies, omitted")
    return out


def clean(row):
    out = {}
    for k, v in row.items():
        if not v or k in BOILERPLATE or k.endswith("_ID"):
            continue
        out[k] = f"{v} ({LABELS[v]})" if v.isdigit() and v in LABELS else v
    return out


def is_coded(row):
    return any(row.get(f) for f in CODED_FIELDS)


def trace_many(preg_ids):
    """One pass per table: rows belonging to each pregnancy, plus dataset-wide orphan counts."""
    mother_preg = {r["LPIDMother"]: r["PregnancyID"] for r in read("MSD101")
                   if r["PregnancyID"] in preg_ids}
    owner = {}  # table -> {own key value: PregnancyID}, for rows of the traced pregnancies
    all_keys, kept, orphans, totals = {}, defaultdict(lambda: defaultdict(list)), {}, {}
    for table, (parent, fk, pk, *_ ) in LINKS.items():
        lookup = mother_preg if parent is None else owner[parent]
        parent_set = all_keys.get(parent)
        keys, own, orph, total = set(), {}, 0, 0
        for r in read(table):
            total += 1
            v = r.get(fk, "")
            if parent_set is not None and v not in parent_set:
                orph += 1
            preg = r["PregnancyID"] if table == "MSD101" else lookup.get(v)
            if preg in preg_ids:
                kept[preg][table].append(r)
                if pk:
                    own[r[pk]] = preg
            if pk:
                keys.add(r[pk])
        all_keys[table], owner[table] = keys, own
        orphans[table], totals[table] = orph, total
    return kept, orphans, totals


def build_nodes(kept):
    nodes = []

    def add(nid, table, parent_id, rows, extra=""):
        parent, fk, _, name, group, rule = LINKS[table]
        nodes.append({
            "id": nid, "table": table, "name": name, "group": group, "parent": parent_id,
            "parentTable": parent, "fk": fk, "rule": rule, "extra": extra,
            "n": len(rows), "coded": sum(is_coded(r) for r in rows),
            "rows": [clean(r) for r in rows],
        })

    babies = [r["LPIDBaby"] for r in kept["MSD401"]]
    act_to_baby = {r["CareActIDBaby"]: r["LPIDBaby"] for r in kept["MSD405"]}
    for table, (parent, *_ ) in LINKS.items():
        if table == "MSD401":
            for i, b in enumerate(babies, 1):
                add(f"MSD401@{b}", table, "MSD301",
                    [r for r in kept[table] if r["LPIDBaby"] == b], f"baby {i} of {len(babies)}")
        elif table in BABY_TABLES:
            for b in babies:
                rows = [r for r in kept[table]
                        if (r.get("LPIDBaby") or act_to_baby.get(r.get("CareActIDBaby"))) == b]
                pid = f"MSD405@{b}" if parent == "MSD405" else f"MSD401@{b}"
                add(f"{table}@{b}", table, pid, rows)
        else:
            add(table, table, parent, kept[table])
    return nodes


def story(kept):
    m, p = kept["MSD001"][0], kept["MSD101"][0]
    b = kept["MSD401"]
    age = int(p["AntenatalAppDate"][:4]) - int(m["PersonBirthDateMother"][:4])
    gest = int(b[0]["GestationLengthBirth"])
    adm = len({r["LPIDBaby"] for r in kept["MSD402"]})
    stillborn = sum(r["PregOutcome"] != "01" for r in b)
    death = (f" The mother died on {m['PersonDeathDateMother']} (a deliberately included synthetic case)."
             if m["PersonDeathDateMother"] else "")
    return (f"Mother aged ~{age} at booking, {p.get('PreviousLiveBirths') or '?'} previous live birth(s), "
            f"booked {p['AntenatalAppDate']}. {len(kept['MSD201'])} antenatal contacts. "
            f"{len(b)} baby(ies) by {DELIVERY.get(b[0]['DeliveryMethodCode'], '?')} at "
            f"{gest // 7}+{gest % 7} weeks; "
            + (f"{stillborn} stillborn; " if stillborn else "")
            + f"{adm} admitted to neonatal care." + death)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pregnancy", help="render just this PregnancyID")
    ap.add_argument("--examples", type=int, default=3, help="example pregnancies per scenario")
    args = ap.parse_args()
    if args.pregnancy:
        scenarios = [{"id": "selected", "group": "Selected", "label": f"Pregnancy {args.pregnancy}",
                      "matches": 1, "pregs": [args.pregnancy]}]
    else:
        scenarios = pick_scenarios(profiles(), args.examples)

    preg_ids = list(dict.fromkeys(p for s in scenarios for p in s["pregs"]))
    kept, orphans, totals = trace_many(set(preg_ids))
    index = {p: i for i, p in enumerate(preg_ids)}
    for s in scenarios:
        s["journeys"] = [index[p] for p in s.pop("pregs")]
    journeys = [{
        "pregnancy": p, "mother": kept[p]["MSD101"][0]["LPIDMother"], "story": story(kept[p]),
        "scenarios": [s["label"] for s in scenarios if index[p] in s["journeys"]],
        "nodes": build_nodes(kept[p]),
    } for p in preg_ids]
    data = {"scenarios": scenarios, "journeys": journeys,
            "linkIntegrity": {t: {"orphans": orphans[t], "total": totals[t]} for t in LINKS}}

    payload = json.dumps(data).replace("</", "<\\/")
    out = config.OUTPUT_DIR / "patient_journey.html"
    out.write_text(TEMPLATE.replace("__DATA__", payload), encoding="utf-8")
    print(f"{len(journeys)} journeys in {len(scenarios)} scenarios -> {out} "
          f"({out.stat().st_size / 1e6:.1f} MB)")
    for s in scenarios:
        print(f"  {s['group']:17s} {s['label']:40s} {s['matches']:>6,} match: "
              + ", ".join(preg_ids[i] for i in s["journeys"]))
    for t in LINKS:
        if orphans[t]:
            print(f"  FK orphans {t}.{LINKS[t][1]} -> {LINKS[t][0]}: {orphans[t]:,}/{totals[t]:,}")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>MSDS patient journey</title>
<style>
.viz-root{color-scheme:light;--page:#f9f9f9;--surface:#ffffff;--ink:#191919;--ink2:#666666;
 --ring:rgba(11,11,11,0.10);--axis:#c2c2c2;--grid:#e7e7e7;--critical:#dc3c3d;
 --g-Mother:#257de0;--g-Pregnancy:#f47230;--g-Antenatal:#00b894;--g-Labour:#f2a600;--g-Baby:#ee7fac;--g-Hospital:#008a17;}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;
 --ring:rgba(255,255,255,0.10);--axis:#474747;--grid:#303030;--critical:#dc3c3d;
 --g-Mother:#338ced;--g-Pregnancy:#e76624;--g-Antenatal:#00a888;--g-Labour:#d28e05;--g-Baby:#e24d8b;--g-Hospital:#0aac23;}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;
 --ring:rgba(255,255,255,0.10);--axis:#474747;--grid:#303030;
 --g-Mother:#338ced;--g-Pregnancy:#e76624;--g-Antenatal:#00a888;--g-Labour:#d28e05;--g-Baby:#e24d8b;--g-Hospital:#0aac23;}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif;background:var(--page);color:var(--ink);padding:2rem;line-height:1.45}
h1{font-size:1.5rem;font-weight:600}
.sub{color:var(--ink2);font-size:.875rem;margin:.25rem 0 1.5rem;max-width:900px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1rem;margin-bottom:1.5rem;max-width:1100px}
.tile{background:var(--surface);box-shadow:0 0 0 1px var(--ring);border-radius:8px;padding:.9rem 1.1rem}
.tile .l{font-size:.7rem;color:var(--ink2);text-transform:uppercase;letter-spacing:.04em}
.tile .v{font-size:1.6rem;font-weight:600;line-height:1.2}
.tile .d{font-size:.72rem;color:var(--ink2)}
.legend{display:flex;flex-wrap:wrap;gap:1.1rem;font-size:.75rem;color:var(--ink2);margin-bottom:1rem;align-items:center}
.legend span{display:inline-flex;align-items:center;gap:6px}
.sw{width:12px;height:12px;border-radius:2px;display:inline-block}
.ln{width:22px;height:2px;display:inline-block;background:var(--axis)}
.scroll{overflow:auto;background:var(--surface);box-shadow:0 0 0 1px var(--ring);border-radius:8px;padding:24px}
.net{position:relative}
.net svg{position:absolute;left:0;top:0;overflow:visible}
.node{position:absolute;width:230px;height:58px;background:var(--surface);border-radius:6px;box-shadow:0 0 0 1px var(--ring);
 display:flex;cursor:pointer;overflow:hidden}
.node:hover,.node:focus-visible{box-shadow:0 0 0 2px var(--ink2);outline:none}
.node .bar{width:5px;flex-shrink:0}
.node .body{padding:6px 10px;flex:1;min-width:0}
.node .top{display:flex;justify-content:space-between;font-size:.8rem}
.node .top b{font-weight:600}
.node .top .n{font-variant-numeric:tabular-nums;font-weight:600}
.node .nm{font-size:.72rem;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.node .cd{font-size:.68rem;color:var(--ink2)}
.node.empty{opacity:.55}
.node.broken{box-shadow:0 0 0 2px var(--critical)}
.elab{font-size:11px;fill:var(--ink2)}
.elab.warn{fill:var(--ink)}
.warnicon{fill:var(--critical)}
h2{font-size:1rem;font-weight:600;margin:2rem 0 .75rem}
table{border-collapse:collapse;font-size:.78rem;width:100%}
th{text-align:left;font-size:.68rem;text-transform:uppercase;letter-spacing:.04em;color:var(--ink2);padding:.45rem .6rem;border-bottom:2px solid var(--grid)}
td{padding:.4rem .6rem;border-bottom:1px solid var(--grid);vertical-align:top}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.summary{background:var(--surface);box-shadow:0 0 0 1px var(--ring);border-radius:8px;padding:12px;max-width:1300px}
.drawer{position:fixed;top:0;right:0;height:100vh;width:min(640px,95vw);background:var(--surface);box-shadow:-4px 0 24px rgba(0,0,0,.18);
 padding:1.25rem 1.25rem 2rem;overflow:auto;transform:translateX(105%);transition:transform .18s ease;z-index:20}
.drawer.open{transform:none}
.drawer h3{font-size:1.05rem;font-weight:600;margin-right:2rem}
.drawer .meta{font-size:.78rem;color:var(--ink2);margin:.35rem 0 1rem}
.drawer button{position:absolute;top:1rem;right:1rem;background:none;border:1px solid var(--grid);color:var(--ink);border-radius:6px;padding:.2rem .55rem;cursor:pointer}
.drawer .tw{overflow-x:auto}
.drawer td{white-space:nowrap}
.tip{position:fixed;display:none;background:var(--surface);color:var(--ink);box-shadow:0 0 0 1px var(--ring),0 2px 8px rgba(0,0,0,.15);
 border-radius:6px;padding:.45rem .65rem;font-size:.75rem;pointer-events:none;z-index:30;max-width:300px}
.tip b{font-weight:600}
.tip div{color:var(--ink2)}
.controls{display:flex;flex-wrap:wrap;gap:.75rem;align-items:center;margin:.75rem 0 .5rem}
.controls label{font-size:.75rem;color:var(--ink2)}
.controls select,.controls button{font:inherit;font-size:.85rem;color:var(--ink);background:var(--surface);
 border:1px solid var(--axis);border-radius:6px;padding:.35rem .6rem}
.controls select{min-width:300px}
.controls button{cursor:pointer}
.controls button:disabled{cursor:default;opacity:.5}
.controls select:focus-visible,.controls button:focus-visible{outline:2px solid var(--ink2);outline-offset:1px}
.also{font-size:.78rem;color:var(--ink2)}
</style></head>
<body class="viz-root">
<h1>Patient journeys through the MSDS v2.0 tables</h1>
<div class="controls">
  <label for="scenario">Scenario</label><select id="scenario"></select>
  <button id="another" type="button">Show another example</button>
  <span class="also" id="also"></span>
</div>
<p class="sub" id="story"></p>
<div class="kpis" id="kpis"></div>
<div class="legend" id="legend"></div>
<div class="scroll"><div class="net" id="net"><svg id="edges"></svg></div></div>
<h2>Table view</h2>
<div class="summary"><table id="sumtab"><thead><tr>
<th>Table</th><th>Name</th><th>Child of</th><th>Link key</th><th>Expected</th>
<th class="num">Rows (this pregnancy)</th><th class="num">Coded rows</th><th>Link integrity (whole dataset)</th></tr></thead><tbody></tbody></table></div>
<aside class="drawer" id="drawer" aria-live="polite"><button id="close" aria-label="Close">Close</button>
<h3 id="dt"></h3><div class="meta" id="dm"></div><div class="tw"><table id="dtab"></table></div></aside>
<div class="tip" id="tip"></div>
<script>
const D = __DATA__;
const CW=230, CH=58, COL=350, ROW=68;
const GROUPS=["Mother","Pregnancy","Antenatal","Labour","Baby","Hospital"];
const fmt=n=>n.toLocaleString("en-GB");
const el=(tag,props={},kids=[])=>{const e=document.createElement(tag);Object.assign(e,props);kids.forEach(k=>e.append(k));return e;};
const NS="http://www.w3.org/2000/svg";
const sv=(tag,attrs,text)=>{const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);if(text!=null)e.textContent=text;return e;};
const LI=D.linkIntegrity;
const orph=n=>n.parentTable?LI[n.table].orphans:0, total=n=>LI[n.table].total;
const WARN="⚠", TIMES="×", CHECK="✓", DOT="·";

const net=document.getElementById("net"), svg=document.getElementById("edges");
const tip=document.getElementById("tip"), drawer=document.getElementById("drawer");
const sel=document.getElementById("scenario"), another=document.getElementById("another");

const lg=document.getElementById("legend");
GROUPS.forEach(g=>lg.append(el("span",{},[el("i",{className:"sw",style:`background:var(--g-${g})`}),document.createTextNode(g)])));
lg.append(el("span",{},[el("i",{className:"ln"}),document.createTextNode("link, labelled expected cardinality and rows here")]));
lg.append(el("span",{},[el("i",{className:"ln",style:"background:var(--critical)"}),document.createTextNode(WARN+" link with orphan rows in the dataset")]));

function showTip(e,n){tip.replaceChildren(el("b",{textContent:`${fmt(n.n)} rows ${DOT} ${fmt(n.coded)} coded`}),
  el("div",{textContent:`${n.table} ${n.name}${n.extra?" ("+n.extra+")":""}`}),
  el("div",{textContent:n.parentTable?`${n.rule} per ${n.parentTable} row, via ${n.fk}`:"root: one mother"}),
  ...(orph(n)?[el("div",{textContent:`${WARN} ${fmt(orph(n))} of ${fmt(total(n))} rows dataset-wide have no parent`})]:[]));
  tip.style.display="block";const r=tip.getBoundingClientRect();
  tip.style.left=Math.min(e.clientX+14,innerWidth-r.width-10)+"px";tip.style.top=Math.min(e.clientY+12,innerHeight-r.height-10)+"px";}

function openDrawer(n){
  document.getElementById("dt").textContent=`${n.table} ${DOT} ${n.name}${n.extra?" ("+n.extra+")":""}`;
  document.getElementById("dm").textContent=(n.parentTable?`Child of ${n.parentTable} via ${n.fk}; expected ${n.rule}. `:"")+
    `${n.n} row(s) for this pregnancy. `+(!n.parentTable?"":orph(n)?`${WARN} ${fmt(orph(n))} of ${fmt(total(n))} rows in the dataset have no matching parent.`:`All ${fmt(total(n))} dataset rows link to a parent.`);
  const t=document.getElementById("dtab");t.replaceChildren();
  if(!n.rows.length){t.append(el("tr",{},[el("td",{textContent:"No records."})]));}
  else{const cols=[];n.rows.forEach(r=>Object.keys(r).forEach(k=>{if(!cols.includes(k))cols.push(k);}));
    t.append(el("thead",{},[el("tr",{},cols.map(c=>el("th",{textContent:c})))]));
    t.append(el("tbody",{},n.rows.map(r=>el("tr",{},cols.map(c=>el("td",{textContent:r[c]||""}))))));}
  drawer.classList.add("open");document.getElementById("close").focus();
}
document.getElementById("close").addEventListener("click",()=>drawer.classList.remove("open"));
document.addEventListener("keydown",e=>{if(e.key==="Escape")drawer.classList.remove("open");});

const tile=(l,v,d)=>el("div",{className:"tile"},[el("div",{className:"l",textContent:l}),el("div",{className:"v",textContent:v}),el("div",{className:"d",textContent:d})]);

function renderJourney(J){
  drawer.classList.remove("open"); tip.style.display="none";
  const nodes=J.nodes.map(n=>({...n})), byId={}, kids={};
  nodes.forEach(n=>{byId[n.id]=n;(kids[n.parent]=kids[n.parent]||[]).push(n);});
  let leaf=0, maxDepth=0;
  (function lay(n,d){maxDepth=Math.max(maxDepth,d);const c=kids[n.id]||[];
    if(!c.length){n.y=leaf++*ROW;}else{c.forEach(k=>lay(k,d+1));n.y=(c[0].y+c[c.length-1].y)/2;}
    n.x=d*COL;})(nodes.find(n=>!n.parent),0);

  document.getElementById("story").textContent=`${J.pregnancy} (mother ${J.mother}). ${J.story} Click any table to see its records.`;

  const tablesWithRows=new Set(nodes.filter(n=>n.n>0).map(n=>n.table)).size;
  const totalRows=nodes.reduce((s,n)=>s+n.n,0), coded=nodes.reduce((s,n)=>s+n.coded,0);
  const broken=[...new Set(nodes.filter(n=>orph(n)>0).map(n=>n.table))];
  const contacts=byId["MSD201"]?byId["MSD201"].n:0, babies=nodes.filter(n=>n.table==="MSD401").length;
  document.getElementById("kpis").replaceChildren(
    tile("Records",fmt(totalRows),`across ${tablesWithRows} of 28 linked tables`),
    tile("Antenatal contacts",String(contacts),`${byId["MSD202"].n} care activities`),
    tile("Babies",String(babies),"one MSD401 row each"),
    tile("Coded clinical rows",fmt(coded),"SNOMED-coded entries"),
    tile("Broken links",String(broken.length),broken.length?broken.join(", ")+" orphaned":"all links resolve"));

  const W=maxDepth*COL+CW+10, H=leaf*ROW;
  net.querySelectorAll(".node").forEach(c=>c.remove()); svg.replaceChildren();
  net.style.width=W+"px"; net.style.height=H+"px"; svg.setAttribute("width",W); svg.setAttribute("height",H);

  nodes.forEach(n=>{
    if(!n.parent)return;
    const p=byId[n.parent], x1=p.x+CW, y1=p.y+CH/2, x2=n.x, y2=n.y+CH/2, mx=(x1+x2)/2;
    const bad=orph(n)>0;
    svg.append(sv("path",{d:`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`,fill:"none",
      stroke:bad?"var(--critical)":"var(--axis)","stroke-width":bad?2:1.5,"stroke-linecap":"round"}));
    svg.append(sv("text",{x:x2-10,y:y2-6,"text-anchor":"end",class:"elab"},`${n.rule} ${DOT} ${TIMES}${n.n}`+(n.extra?` ${DOT} ${n.extra}`:"")));
    if(bad){const t=sv("text",{x:x2-10,y:y2+14,"text-anchor":"end",class:"elab warn"});
      t.append(sv("tspan",{class:"warnicon"},WARN+" "));t.append(sv("tspan",{},fmt(orph(n))+" orphans"));svg.append(t);}
  });

  nodes.forEach(n=>{
    const bad=orph(n)>0;
    const card=el("div",{className:"node"+(n.n?"":" empty")+(bad?" broken":""),tabIndex:0,role:"button"});
    card.setAttribute("aria-label",`${n.table} ${n.name}, ${n.n} rows`);
    card.style.left=n.x+"px";card.style.top=n.y+"px";
    card.append(el("div",{className:"bar",style:`background:var(--g-${n.group})`}),
      el("div",{className:"body"},[
        el("div",{className:"top"},[el("b",{textContent:n.table}),el("span",{className:"n",textContent:fmt(n.n)+(n.n===1?" row":" rows")})]),
        el("div",{className:"nm",textContent:n.name+(n.extra?` ${DOT} `+n.extra:"")}),
        el("div",{className:"cd",textContent:n.coded?`${n.coded} coded`:(bad?WARN+" no linked rows":" ")})]));
    card.addEventListener("pointermove",e=>showTip(e,n));
    card.addEventListener("pointerleave",()=>tip.style.display="none");
    card.addEventListener("click",()=>openDrawer(n));
    card.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();openDrawer(n);}});
    net.append(card);
  });

  const tb=document.querySelector("#sumtab tbody"); tb.replaceChildren();
  nodes.forEach(n=>tb.append(el("tr",{},[
    el("td",{textContent:n.table}),el("td",{textContent:n.name+(n.extra?" ("+n.extra+")":"")}),
    el("td",{textContent:n.parentTable||"-"}),el("td",{textContent:n.parentTable?n.fk:"-"}),el("td",{textContent:n.rule||"-"}),
    el("td",{className:"num",textContent:fmt(n.n)}),el("td",{className:"num",textContent:fmt(n.coded)}),
    el("td",{textContent:!n.parentTable?"-":orph(n)?`${WARN} ${fmt(orph(n))} / ${fmt(total(n))} orphaned`:`${CHECK} no orphans`})])));
}

// Scenario picker: grouped dropdown; "another" cycles the examples; state lives in the URL hash.
let groupEl=null, lastGroup=null;
D.scenarios.forEach(s=>{
  if(s.group!==lastGroup){groupEl=el("optgroup",{label:s.group});sel.append(groupEl);lastGroup=s.group;}
  groupEl.append(el("option",{value:s.id,textContent:`${s.label} (${fmt(s.matches)} in dataset)`}));
});
const byScenario=Object.fromEntries(D.scenarios.map(s=>[s.id,s]));

function readHash(){
  const h=new URLSearchParams(location.hash.slice(1));
  const s=byScenario[h.get("scenario")]||D.scenarios[0];
  const i=Math.min(Math.max((parseInt(h.get("i")||"1",10)||1)-1,0),s.journeys.length-1);
  return [s,i];
}
function show(){
  const [s,i]=readHash(), J=D.journeys[s.journeys[i]];
  sel.value=s.id;
  another.disabled=s.journeys.length<2;
  another.textContent=s.journeys.length<2?"Only one example":`Show another example (${i+1} of ${s.journeys.length})`;
  const others=J.scenarios.filter(l=>l!==s.label);
  document.getElementById("also").textContent=others.length?`Also matches: ${others.join(", ")}`:"";
  renderJourney(J);
}
sel.addEventListener("change",()=>{location.hash=`scenario=${sel.value}&i=1`;});
another.addEventListener("click",()=>{const [s,i]=readHash();location.hash=`scenario=${s.id}&i=${(i+1)%s.journeys.length+1}`;});
window.addEventListener("hashchange",show);
show();
</script></body></html>
"""

if __name__ == "__main__":
    main()
