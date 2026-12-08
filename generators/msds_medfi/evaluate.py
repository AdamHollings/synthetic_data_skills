"""Evaluation script for MSDS medium-fidelity synthetic dataset.

Runs L0-L3 checks, fairness checks, writes evaluation_results.json,
and prints results with RAG ratings. Constraint-driven: loads definitions
from constraints.py so the same bounds are used for generation and validation.
"""

import csv
import json
import math
import os
import sys
from collections import defaultdict, namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from generators.msds_medfi import config
from generators.msds_medfi.constraints import (
    CROSS_FIELD_RULES, DISTRIBUTION_TARGETS, FK_CONSTRAINTS,
    MISSINGNESS_TARGETS, RANGE_CONSTRAINTS, RANGE_BY_FIELD,
)
from generators.msds_medfi.ethnicity import (
    DELIVERY_METHOD_BY_GROUP, ETHNIC_GROUP_5, ETHNICITY_WEIGHTS,
    STILLBIRTH_RATE_BY_GROUP,
)
from generators.msds_medfi import clinical_coding_checks


ValidationResult = namedtuple("ValidationResult", [
    "constraint_id",
    "level",
    "scope",
    "test_description",
    "metric_name",
    "metric_value",
    "rag",
    "evidence",
    "source",
])

RAG_EMOJI = {"GREEN": "\U0001f7e2", "AMBER": "\U0001f7e1", "RED": "\U0001f534", "NOT_RUN": "⚪"}


def load_schema():
    with open(config.SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def hellinger_distance(p, q):
    all_keys = set(p) | set(q)
    h_sq = 0.0
    for k in all_keys:
        h_sq += (math.sqrt(p.get(k, 0.0)) - math.sqrt(q.get(k, 0.0))) ** 2
    return math.sqrt(h_sq / 2.0)


def cramers_v(contingency):
    rows = sorted(set(r for r, c in contingency))
    cols = sorted(set(c for r, c in contingency))
    n = sum(contingency.values())
    if n == 0:
        return 0.0
    row_totals = {r: sum(contingency.get((r, c), 0) for c in cols) for r in rows}
    col_totals = {c: sum(contingency.get((r, c), 0) for r in rows) for c in cols}
    chi2 = 0.0
    for r in rows:
        for c in cols:
            observed = contingency.get((r, c), 0)
            expected = row_totals[r] * col_totals[c] / n if n > 0 else 0
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
    k = min(len(rows), len(cols))
    if k <= 1 or n <= 1:
        return 0.0
    return math.sqrt(chi2 / (n * (k - 1)))


def rag_band(value, bands):
    if bands == "hellinger":
        if value < 0.1:
            return "GREEN"
        elif value <= 0.3:
            return "AMBER"
        return "RED"
    elif bands == "disparity":
        if value <= 0.20:
            return "GREEN"
        elif value <= 0.50:
            return "AMBER"
        return "RED"
    elif bands == "missingness":
        if value <= 5:
            return "GREEN"
        elif value <= 15:
            return "AMBER"
        return "RED"
    return "?"


# ============================================================
# L0 — Schema Conformance
# ============================================================

def check_l0(schema, data_dir):
    results = []
    excluded = {"MSD601", "MSD602"}

    col_pass = 0
    col_fail = 0
    m_pass = 0
    m_fail = 0
    col_details = []

    for table_id in sorted(schema["tables"]):
        if table_id in excluded:
            continue
        table_spec = schema["tables"][table_id]
        expected_fields = list(table_spec["fields"].keys())
        csv_path = data_dir / f"{table_id}.csv"
        if not csv_path.exists():
            col_fail += 1
            col_details.append(f"{table_id}: MISSING CSV file")
            continue

        rows = load_csv(csv_path)
        actual_fields = set(rows[0].keys()) if rows else set()
        missing = set(expected_fields) - actual_fields
        if missing:
            col_fail += 1
            col_details.append(f"{table_id}: MISSING columns: {sorted(missing)[:10]}")
        else:
            col_pass += 1

        m_fields = [f for f, spec in table_spec["fields"].items()
                     if spec.get("mandation") == "M"]
        m_null_count = 0
        for row in rows:
            for mf in m_fields:
                val = row.get(mf, "")
                if val is None or val.strip() == "":
                    m_null_count += 1
        if m_null_count > 0:
            m_fail += 1
            col_details.append(f"{table_id}: {m_null_count} NULL values in M fields")
        elif m_fields:
            m_pass += 1

    total_checks = col_pass + col_fail + m_pass + m_fail
    total_pass = col_pass + m_pass
    l0_rag = "GREEN" if (col_fail == 0 and m_fail == 0) else "RED"
    evidence = f"{total_pass}/{total_checks} pass"
    if col_details:
        evidence += f"; issues: {'; '.join(col_details[:3])}"

    results.append(ValidationResult(
        constraint_id="L0-SCHEMA",
        level="L0",
        scope="Schema conformance",
        test_description="All 30 tables have columns matching TOS v2.0.31; all M-fields non-null",
        metric_name="schema_check",
        metric_value=total_pass,
        rag=l0_rag,
        evidence=evidence,
        source="TOS v2.0.31 schema",
    ))
    return results


# ============================================================
# L0b — Cross-table FK checks (constraint-driven)
# ============================================================

def check_fk(data_dir):
    results = []

    fk_pass = 0
    fk_fail = 0
    fk_details = []

    def column(table, field):
        with open(data_dir / f"{table}.csv", encoding="utf-8") as f:
            return [r[field] for r in csv.DictReader(f)]

    for fk in FK_CONSTRAINTS:
        child_path = data_dir / f"{fk['child_table']}.csv"
        parent_path = data_dir / f"{fk['parent_table']}.csv"
        if not child_path.exists() or not parent_path.exists():
            fk_fail += 1
            fk_details.append(f"{fk['id']}: missing CSV")
            continue

        parent_keys = set(column(fk["parent_table"], fk["parent_field"]))
        child_keys = column(fk["child_table"], fk["child_field"])
        orphan_rows = sum(1 for k in child_keys if k not in parent_keys)

        if orphan_rows:
            fk_fail += 1
            fk_details.append(f"{fk['id']} {fk['child_table']}->{fk['parent_table']}: "
                              f"{orphan_rows:,}/{len(child_keys):,} orphan rows")
        else:
            fk_pass += 1

    total_fk = fk_pass + fk_fail
    fk_rag = "GREEN" if fk_fail == 0 else "RED"
    evidence = f"{fk_pass}/{total_fk} links pass"
    if fk_details:
        evidence += f"; {'; '.join(fk_details)}"

    results.append(ValidationResult(
        constraint_id="L0-FK",
        level="L0",
        scope="Cross-table FK",
        test_description=f"All {len(FK_CONSTRAINTS)} parent-child links resolve (no orphan rows)",
        metric_name="fk_check",
        metric_value=fk_pass,
        rag=fk_rag,
        evidence=evidence,
        source="TOS v2.0.31 schema",
    ))
    return results


# ============================================================
# L1 — Univariate (constraint-driven)
# ============================================================

def check_l1(data_dir):
    results = []

    # --- Distribution targets ---
    for dt in DISTRIBUTION_TARGETS:
        csv_path = data_dir / f"{dt['table']}.csv"
        if not csv_path.exists():
            results.append(ValidationResult(
                constraint_id=dt["id"], level="L1", scope=f"Univariate: {dt['field']}",
                test_description=dt["test_description"], metric_name="hellinger",
                metric_value=None, rag="NOT_RUN",
                evidence=f"{dt['table']}.csv not found", source=dt["source"],
            ))
            continue

        rows = load_csv(csv_path)
        counts = defaultdict(int)
        for r in rows:
            val = r.get(dt["field"], "")
            if val:
                counts[val] += 1
        total = sum(counts.values())
        synth_dist = {k: v / total for k, v in counts.items()} if total > 0 else {}

        if dt.get("target"):
            pub_dist = dt["target"]
        elif dt.get("target_ref") == "ETHNICITY_WEIGHTS":
            pub_dist = dict(ETHNICITY_WEIGHTS)
            pub_total = sum(pub_dist.values())
            pub_dist = {k: v / pub_total for k, v in pub_dist.items()}
        elif dt.get("target_ref") == "computed_weighted_average":
            pub_dm = defaultdict(float)
            for group, weight in [("White", 0.73), ("Asian", 0.12), ("Black", 0.055),
                                   ("Mixed", 0.03), ("Other", 0.065)]:
                gw = DELIVERY_METHOD_BY_GROUP.get(group, {})
                for code, w in gw.items():
                    pub_dm[code] += weight * w
            pub_total = sum(pub_dm.values())
            pub_dist = {k: v / pub_total for k, v in pub_dm.items()}
        else:
            continue

        h = hellinger_distance(synth_dist, pub_dist)
        r_val = rag_band(h, "hellinger")
        results.append(ValidationResult(
            constraint_id=dt["id"], level="L1",
            scope=f"Univariate: {dt['field']}",
            test_description=dt["test_description"],
            metric_name="hellinger", metric_value=round(h, 4), rag=r_val,
            evidence=f"H = {h:.4f}", source=dt["source"],
        ))

    # --- Missingness targets ---
    for mt in MISSINGNESS_TARGETS:
        csv_path = data_dir / f"{mt['table']}.csv"
        if not csv_path.exists():
            results.append(ValidationResult(
                constraint_id=mt["id"], level="L1", scope=f"Missingness: {mt['field']}",
                test_description=mt["test_description"], metric_name="missingness_pp",
                metric_value=None, rag="NOT_RUN",
                evidence=f"{mt['table']}.csv not found", source=mt["source"],
            ))
            continue

        rows = load_csv(csv_path)
        total_r = len(rows)
        missing_r = sum(1 for r in rows if not r.get(mt["field"], "").strip())
        pct = missing_r / total_r * 100 if total_r > 0 else 0
        diff_pp = abs(pct - mt["published_rate_pct"])
        m_rag = rag_band(diff_pp, "missingness")
        results.append(ValidationResult(
            constraint_id=mt["id"], level="L1",
            scope=f"Missingness: {mt['field']}",
            test_description=mt["test_description"],
            metric_name="missingness_pp", metric_value=round(diff_pp, 1), rag=m_rag,
            evidence=f"{pct:.1f}% (published ~{mt['published_rate_pct']}%, diff {diff_pp:.1f}pp)",
            source=mt["source"],
        ))

    return results


# ============================================================
# L2 — Multivariate
# ============================================================

def check_l2(data_dir):
    results = []

    msd001 = load_csv(data_dir / "MSD001.csv")
    mother_eth = {}
    for r in msd001:
        lpid = r.get("LPIDMother", "")
        eth = r.get("EthnicCategoryMother", "")
        if lpid and eth:
            mother_eth[lpid] = ETHNIC_GROUP_5.get(eth, "Unknown")

    msd401 = load_csv(data_dir / "MSD401.csv")

    # Ethnicity x Delivery Method
    contingency = defaultdict(int)
    for r in msd401:
        lab_id = r.get("LabourDeliveryID", "")
        mid = lab_id.replace("LD", "LP") if lab_id.startswith("LD") else ""
        group = mother_eth.get(mid, "")
        dm = r.get("DeliveryMethodCode", "")
        if group and dm:
            contingency[(group, dm)] += 1

    cv_eth_dm = cramers_v(contingency)
    cv_rag = "GREEN" if cv_eth_dm > 0.01 else ("AMBER" if cv_eth_dm > 0 else "RED")
    results.append(ValidationResult(
        constraint_id="L2-ETH-DM", level="L2",
        scope="Multivariate: ethnicity x delivery",
        test_description="Cramer's V for EthnicCategoryMother x DeliveryMethodCode > 0 (expected association)",
        metric_name="cramers_v", metric_value=round(cv_eth_dm, 4), rag=cv_rag,
        evidence=f"V = {cv_eth_dm:.4f}", source="Conditional sampling chain",
    ))

    # Presentation x Delivery Method
    contingency2 = defaultdict(int)
    for r in msd401:
        pres = r.get("FetusPresentation", "")
        dm = r.get("DeliveryMethodCode", "")
        if pres and dm:
            contingency2[(pres, dm)] += 1
    cv_pres_dm = cramers_v(contingency2)
    cv2_rag = "GREEN" if cv_pres_dm > 0.05 else ("AMBER" if cv_pres_dm > 0 else "RED")
    results.append(ValidationResult(
        constraint_id="L2-PRES-DM", level="L2",
        scope="Multivariate: presentation x delivery",
        test_description="Cramer's V for FetusPresentation x DeliveryMethodCode > 0.05 (strong expected association)",
        metric_name="cramers_v", metric_value=round(cv_pres_dm, 4), rag=cv2_rag,
        evidence=f"V = {cv_pres_dm:.4f}", source="Conditional sampling chain",
    ))

    # Provider completeness variance
    msd109 = load_csv(data_dir / "MSD109.csv")
    prov_miss = defaultdict(lambda: [0, 0])
    for r in msd109:
        if not r.get("ObsCode"):  # finding rows have no ObsValue by design
            continue
        org = r.get("OrgCodeProvider", "")
        obs_val = r.get("ObsValue", "")
        prov_miss[org][1] += 1
        if not obs_val.strip():
            prov_miss[org][0] += 1

    if len(prov_miss) > 1:
        miss_rates = [m / t * 100 if t > 0 else 0 for m, t in prov_miss.values()]
        mean_miss = sum(miss_rates) / len(miss_rates)
        variance = sum((r - mean_miss) ** 2 for r in miss_rates) / len(miss_rates)
        prov_rag = "GREEN" if variance > 0 else "RED"
        evidence = f"{len(miss_rates)} providers, mean {mean_miss:.1f}%, var {variance:.1f}"
    else:
        variance = 0
        prov_rag = "RED"
        evidence = "insufficient providers"

    results.append(ValidationResult(
        constraint_id="L2-PROV", level="L2",
        scope="Provider completeness variance",
        test_description="Per-provider missingness variance > 0 (heterogeneous completeness)",
        metric_name="variance", metric_value=round(variance, 1), rag=prov_rag,
        evidence=evidence, source="Provider-level missingness model",
    ))

    return results


# ============================================================
# L3 — Clinical Plausibility (constraint-driven)
# ============================================================

def check_l3(data_dir):
    results = []

    msd401 = load_csv(data_dir / "MSD401.csv")
    msd301 = load_csv(data_dir / "MSD301.csv")
    msd101 = load_csv(data_dir / "MSD101.csv")
    msd001 = load_csv(data_dir / "MSD001.csv")
    msd501 = load_csv(data_dir / "MSD501.csv")

    ld_onset = {}
    for r in msd301:
        ld_onset[r.get("LabourDeliveryID", "")] = r.get("LabourOnsetMethod", "")

    # --- Range constraints that have output_field ---
    for rc in RANGE_CONSTRAINTS:
        if not rc.get("output_field") or not rc.get("table"):
            continue
        csv_path = data_dir / f"{rc['table']}.csv"
        if not csv_path.exists():
            results.append(ValidationResult(
                constraint_id=rc["id"], level="L3", scope=f"Clinical: {rc['field']}",
                test_description=rc["test_description"], metric_name="range_check",
                metric_value=None, rag="NOT_RUN",
                evidence=f"{rc['table']}.csv not found", source=rc["source"],
            ))
            continue

        rows = load_csv(csv_path)
        violations = 0
        for r in rows:
            val = r.get(rc["output_field"], "")
            if val:
                try:
                    v = float(val)
                    if v < rc["min"] or v > rc["max"]:
                        violations += 1
                except ValueError:
                    violations += 1

        rc_rag = "GREEN" if violations == 0 else "RED"
        total = len(rows)
        pct = violations / total * 100 if total > 0 else 0
        results.append(ValidationResult(
            constraint_id=rc["id"], level="L3",
            scope=f"Clinical: {rc['field']}",
            test_description=rc["test_description"],
            metric_name="range_check", metric_value=violations, rag=rc_rag,
            evidence=f"{violations} violations ({pct:.1f}%)" if violations else "0 violations",
            source=rc["source"],
        ))

    # --- Cross-field rules ---
    # XR01: Stillbirth -> death date present
    xr = next(c for c in CROSS_FIELD_RULES if c["id"] == "XR01")
    sb_violations = 0
    for r in msd401:
        outcome = r.get("PregOutcome", "")
        if outcome in ("02", "03", "04"):
            death_date = r.get("PersonDeathDateBaby", "")
            if not death_date:
                sb_violations += 1
    results.append(ValidationResult(
        constraint_id=xr["id"], level="L3", scope="Clinical: stillbirth-death date",
        test_description=xr["test_description"], metric_name="rule_pass",
        metric_value=sb_violations, rag="GREEN" if sb_violations == 0 else "RED",
        evidence=f"{sb_violations} violations" if sb_violations else "PASS",
        source="Clinical logic",
    ))

    # XR02: No-labour onset -> CS delivery
    xr = next(c for c in CROSS_FIELD_RULES if c["id"] == "XR02")
    onset_violations = 0
    for r in msd401:
        ldid = r.get("LabourDeliveryID", "")
        onset = ld_onset.get(ldid, "")
        dm = r.get("DeliveryMethodCode", "")
        if onset == "2" and dm in ("0", "1", "2", "3", "4"):
            onset_violations += 1
    results.append(ValidationResult(
        constraint_id=xr["id"], level="L3", scope="Clinical: onset-delivery",
        test_description=xr["test_description"], metric_name="rule_pass",
        metric_value=onset_violations, rag="GREEN" if onset_violations == 0 else "RED",
        evidence=f"{onset_violations} violations" if onset_violations else "PASS",
        source="Clinical logic",
    ))

    # XR03: Booking date < delivery date
    xr = next(c for c in CROSS_FIELD_RULES if c["id"] == "XR03")
    booking_dates = {}
    for r in msd101:
        pid = r.get("PregnancyID", "")
        bdate = r.get("AntenatalAppDate", "")
        booking_dates[pid] = bdate

    delivery_dates = {}
    ld_to_preg = {r.get("LabourDeliveryID", ""): r.get("PregnancyID", "") for r in msd301}
    for r in msd401:
        ldid = r.get("LabourDeliveryID", "")
        pid = ld_to_preg.get(ldid, "")
        if pid:
            delivery_dates[pid] = r.get("PersonBirthDateBaby", "")

    date_violations = 0
    for pid, bdate in booking_dates.items():
        ddate = delivery_dates.get(pid, "")
        if bdate and ddate and bdate > ddate:
            date_violations += 1
    results.append(ValidationResult(
        constraint_id=xr["id"], level="L3", scope="Clinical: booking < delivery",
        test_description=xr["test_description"], metric_name="rule_pass",
        metric_value=date_violations, rag="GREEN" if date_violations == 0 else "RED",
        evidence=f"{date_violations} violations" if date_violations else "PASS",
        source="Clinical logic",
    ))

    # XR04: Discharge >= admission
    xr = next(c for c in CROSS_FIELD_RULES if c["id"] == "XR04")
    disch_violations = 0
    for r in msd501:
        adm = r.get("StartDateHospProvSpell", "")
        disch = r.get("DischDateHospProvSpell", "")
        if adm and disch and disch < adm:
            disch_violations += 1
    results.append(ValidationResult(
        constraint_id=xr["id"], level="L3", scope="Clinical: discharge >= admission",
        test_description=xr["test_description"], metric_name="rule_pass",
        metric_value=disch_violations, rag="GREEN" if disch_violations == 0 else "RED",
        evidence=f"{disch_violations} violations" if disch_violations else "PASS",
        source="Clinical logic",
    ))

    # XR05: BirthsPerLabandDel matches actual count
    xr = next(c for c in CROSS_FIELD_RULES if c["id"] == "XR05")
    ld_counts = defaultdict(int)
    for r in msd401:
        ldid = r.get("LabourDeliveryID", "")
        if ldid:
            ld_counts[ldid] += 1
    births_violations = 0
    for r in msd301:
        ldid = r.get("LabourDeliveryID", "")
        declared = r.get("BirthsPerLabandDel", "")
        actual = ld_counts.get(ldid, 0)
        if declared and str(actual) != declared:
            births_violations += 1
    results.append(ValidationResult(
        constraint_id=xr["id"], level="L3", scope="Clinical: births count",
        test_description=xr["test_description"], metric_name="rule_pass",
        metric_value=births_violations, rag="GREEN" if births_violations == 0 else "RED",
        evidence=f"{births_violations} mismatches" if births_violations else "PASS",
        source="Clinical logic",
    ))

    # XR06: NHS numbers in 999 range
    xr = next(c for c in CROSS_FIELD_RULES if c["id"] == "XR06")
    nhs_violations = 0
    for r in msd001:
        nhs = r.get("NHSNumberMother", "")
        if nhs and not nhs.startswith("999"):
            nhs_violations += 1
    results.append(ValidationResult(
        constraint_id=xr["id"], level="L3", scope="Clinical: NHS number range",
        test_description=xr["test_description"], metric_name="rule_pass",
        metric_value=nhs_violations, rag="GREEN" if nhs_violations == 0 else "RED",
        evidence=f"{nhs_violations} violations" if nhs_violations else "PASS",
        source="NHS test range requirement",
    ))

    # XR07: maternal death recorded consistently across MSD001, MSD301 and MSD501
    xr = next(c for c in CROSS_FIELD_RULES if c["id"] == "XR07")
    dead_mothers = {m["LPIDMother"] for m in msd001 if m.get("PersonDeathDateMother")}
    dead = {r["PregnancyID"] for r in load_csv(data_dir / "MSD101.csv") if r["LPIDMother"] in dead_mothers}
    died_301 = {r["PregnancyID"] for r in load_csv(data_dir / "MSD301.csv")
                if r.get("DischMethCodeMothPostDelHospProvSpell") == "4"}
    died_501 = {r["PregnancyID"] for r in load_csv(data_dir / "MSD501.csv")
                if r.get("DischMethCodeHospProvSpell") == "4"}
    mismatches = len(dead ^ died_301) + len(dead ^ died_501)
    results.append(ValidationResult(
        constraint_id=xr["id"], level="L3", scope="Clinical: maternal death",
        test_description=xr["test_description"], metric_name="rule_pass",
        metric_value=mismatches, rag="GREEN" if mismatches == 0 else "RED",
        evidence=(f"{mismatches} mismatches" if mismatches
                  else f"PASS ({len(dead)} maternal death(s), consistent in all three tables)"),
        source="TOS discharge method code 4 = patient died",
    ))

    return results


# ============================================================
# Fairness
# ============================================================

def check_fairness(data_dir):
    results = []

    msd001 = load_csv(data_dir / "MSD001.csv")
    eth_counts = defaultdict(int)
    for r in msd001:
        code = r.get("EthnicCategoryMother", "")
        if code:
            group = ETHNIC_GROUP_5.get(code, "Unknown")
            eth_counts[group] += 1
    total = sum(eth_counts.values())
    synth_groups = {k: v / total for k, v in eth_counts.items()} if total > 0 else {}
    pub_groups = {"White": 0.73, "Asian": 0.12, "Black": 0.055, "Mixed": 0.03, "Other": 0.065}

    h_rep = hellinger_distance(synth_groups, pub_groups)
    r_rep = rag_band(h_rep, "hellinger")
    results.append(ValidationResult(
        constraint_id="FAIR-REP", level="Fairness", scope="Representation",
        test_description="5-group Hellinger vs census (Green < 0.1, Amber 0.1-0.3, Red > 0.3)",
        metric_name="hellinger", metric_value=round(h_rep, 4), rag=r_rep,
        evidence=f"H = {h_rep:.4f}", source="NHS Maternity Statistics 2022-23",
    ))

    # CS disparity
    msd401 = load_csv(data_dir / "MSD401.csv")
    mother_eth = {}
    for r in msd001:
        lpid = r.get("LPIDMother", "")
        eth = r.get("EthnicCategoryMother", "")
        if lpid and eth:
            mother_eth[lpid] = ETHNIC_GROUP_5.get(eth, "Unknown")

    group_cs = defaultdict(lambda: [0, 0])
    for r in msd401:
        ldid = r.get("LabourDeliveryID", "")
        mid = ldid.replace("LD", "LP") if ldid.startswith("LD") else ""
        group = mother_eth.get(mid, "")
        dm = r.get("DeliveryMethodCode", "")
        if group and dm:
            group_cs[group][1] += 1
            if dm in ("7", "8"):
                group_cs[group][0] += 1

    pub_cs = {"White": 0.29, "Asian": 0.32, "Black": 0.34, "Mixed": 0.31, "Other": 0.33}
    worst_disp = 0
    for g in ["White", "Asian", "Black", "Mixed", "Other"]:
        cs, total_g = group_cs.get(g, [0, 0])
        synth_rate = cs / total_g if total_g > 0 else 0
        pub_rate = pub_cs.get(g, 0.30)
        if pub_rate > 0:
            ratio_dev = abs(synth_rate - pub_rate) / pub_rate
        else:
            ratio_dev = 0
        worst_disp = max(worst_disp, ratio_dev)

    r_disp = rag_band(worst_disp, "disparity")
    results.append(ValidationResult(
        constraint_id="FAIR-CS", level="Fairness", scope="CS disparity",
        test_description="Per-group CS rate within 20% of NMPA published rate (Green < 20%, Amber 20-50%, Red > 50%)",
        metric_name="disparity_deviation", metric_value=round(worst_disp, 4), rag=r_disp,
        evidence=f"Worst deviation: {worst_disp:.1%}", source="NMPA Clinical Report 2023",
    ))

    # Intersectional coverage
    msd101 = load_csv(data_dir / "MSD101.csv")
    booking_ages = {}
    for r in msd101:
        pid = r.get("PregnancyID", "")
        age = r.get("AgeAtBookingMother", "")
        if pid and age:
            try:
                a = int(age)
                if a < 20:
                    band = "<20"
                elif a < 25:
                    band = "20-24"
                elif a < 30:
                    band = "25-29"
                elif a < 35:
                    band = "30-34"
                elif a < 40:
                    band = "35-39"
                else:
                    band = "40+"
                booking_ages[pid] = band
            except ValueError:
                pass

    preg_eth = {}
    for r in msd001:
        lpid = r.get("LPIDMother", "")
        eth = r.get("EthnicCategoryMother", "")
        if lpid and eth:
            preg_eth[lpid] = ETHNIC_GROUP_5.get(eth, "Unknown")
    preg_to_lpid = {}
    for r in msd101:
        pid = r.get("PregnancyID", "")
        lpid = r.get("LPIDMother", "")
        if pid and lpid:
            preg_to_lpid[pid] = lpid

    intersection_counts = defaultdict(int)
    for pid, age_band in booking_ages.items():
        lpid = preg_to_lpid.get(pid, "")
        group = preg_eth.get(lpid, "")
        if group and age_band:
            intersection_counts[(group, age_band)] += 1

    empty = 0
    for g in ["White", "Asian", "Black", "Mixed", "Other"]:
        for ab in ["<20", "20-24", "25-29", "30-34", "35-39", "40+"]:
            if intersection_counts.get((g, ab), 0) == 0:
                empty += 1

    int_rag = "GREEN" if empty == 0 else ("AMBER" if empty <= 3 else "RED")
    results.append(ValidationResult(
        constraint_id="FAIR-INT", level="Fairness", scope="Intersectional coverage",
        test_description="All 30 ethnicity x age-band intersections populated",
        metric_name="empty_intersections", metric_value=empty, rag=int_rag,
        evidence=f"{empty} empty intersections" if empty else "All 30 populated",
        source="Fairness: intersectional coverage",
    ))

    return results


# ============================================================
# Output
# ============================================================

def write_results_json(results, path):
    out = []
    for r in results:
        out.append({
            "constraint_id": r.constraint_id,
            "level": r.level,
            "scope": r.scope,
            "test_description": r.test_description,
            "metric_name": r.metric_name,
            "metric_value": r.metric_value,
            "rag": r.rag,
            "evidence": r.evidence,
            "source": r.source,
        })
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\nWrote {len(out)} results to {path}")


def _safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"))


def print_rag_summary(results):
    _safe_print("\n" + "=" * 70)
    _safe_print("RAG SUMMARY")
    _safe_print("=" * 70)
    rag_text = {"GREEN": "GREEN", "AMBER": "AMBER", "RED": "RED  ", "NOT_RUN": "N/RUN"}
    for r in results:
        label = rag_text.get(r.rag, r.rag)
        _safe_print(f"  {label:5s} {r.level:10s} | {r.scope:40s} | {r.evidence}")

    reds = [r for r in results if r.rag == "RED"]
    ambers = [r for r in results if r.rag == "AMBER"]
    greens = [r for r in results if r.rag == "GREEN"]
    _safe_print(f"\n  Totals: {len(greens)} GREEN, {len(ambers)} AMBER, {len(reds)} RED")
    if reds:
        _safe_print("\n  RED results requiring correction:")
        for r in reds:
            _safe_print(f"    {r.constraint_id}: {r.test_description} -- {r.evidence}")


# ============================================================
# Main
# ============================================================

def main():
    data_dir = config.OUTPUT_DIR
    schema = load_schema()

    print("MSDS Medium-Fidelity Synthetic Dataset — Evaluation")
    print(f"Data: {data_dir}")
    print()

    all_results = []
    all_results.extend(check_l0(schema, data_dir))
    all_results.extend(check_fk(data_dir))
    all_results.extend(check_l1(data_dir))
    all_results.extend(check_l2(data_dir))
    all_results.extend(check_l3(data_dir))
    all_results.extend(check_fairness(data_dir))

    clinical_coding_checks.init(ValidationResult)
    all_results.extend(clinical_coding_checks.check_all_clinical_coding(data_dir, schema))

    json_path = data_dir / "evaluation_results.json"
    write_results_json(all_results, json_path)
    print_rag_summary(all_results)

    return all_results


if __name__ == "__main__":
    main()
