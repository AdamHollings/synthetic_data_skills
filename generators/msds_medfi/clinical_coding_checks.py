"""Clinical coding validation checks for MSDS synthetic data.

Checks CC01-CC08: coded field population, scheme-code consistency,
UCUM presence, SNOMED API validation, code variety, clinical coherence,
MasterSnomedCT* population, and MSD108 scheme.

Returns list[ValidationResult] using the same namedtuple as evaluate.py.
"""

import csv
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from generators.msds_medfi import config
from generators.msds_medfi.distributions import SNOMED_CODES


ValidationResult = None  # set by caller via init()

SNOMED_API_BASE = "https://ontology.nhs.uk/production1/fhir"

CODED_FIELD_KEYWORDS = [
    "ProcedureCode", "FindingCode", "ObsCode", "SNOMED",
    "Diag", "Situation", "ToolTypeSNOMED", "SocPerSNOMED",
]

ACTIVITY_TABLES = {
    "MSD202": ["ProcedureCode", "FindingCode", "ObsCode"],
    "MSD302": ["ProcedureCode", "FindingCode", "ObsCode"],
    "MSD405": ["ProcedureCode", "FindingCode", "ObsCode"],
}

SCHEME_CODE_PAIRS = [
    ("ProcedureScheme", "ProcedureCode", "06"),
    ("FindingScheme", "FindingCode", "04"),
    ("ObsScheme", "ObsCode", "03"),
]

MASTER_SNOMED_MAP = {
    "ObsScheme": ("03", "MasterSnomedCTObsCode", "ObsCode"),
    "FindingScheme": ("04", "MasterSnomedCTFindingCode", "FindingCode"),
    "ProcedureScheme": ("06", "MasterSnomedCTProcedureCode", "ProcedureCode"),
}


def _load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _make_result(constraint_id, level, scope, test_desc, metric_name,
                 metric_value, rag, evidence, source):
    return ValidationResult(
        constraint_id=constraint_id,
        level=level,
        scope=scope,
        test_description=test_desc,
        metric_name=metric_name,
        metric_value=metric_value,
        rag=rag,
        evidence=evidence,
        source=source,
    )


def check_cc01_coded_population(data_dir):
    """CC01: Activity tables have coded fields populated."""
    results = []
    for table, fields in ACTIVITY_TABLES.items():
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.exists():
            continue
        rows = _load_csv(csv_path)
        if not rows:
            continue
        any_coded = 0
        for row in rows:
            if any(row.get(f, "") != "" for f in fields):
                any_coded += 1
        rate = any_coded / len(rows)
        rag = "GREEN" if rate >= 0.99 else "AMBER" if rate > 0.50 else "RED"
        results.append(_make_result(
            f"CC01_{table}", "L3", f"Coding: {table} coded rows",
            f"{table}: rows with at least one coded entry (Green >=99%)",
            "coded_population_rate", round(rate, 4), rag,
            f"{any_coded}/{len(rows)} rows ({rate:.1%})",
            "TOS v2.0.31 coded clinical entry pattern",
        ))

    for table, field in [("MSD003", "SocPerSNOMED"), ("MSD105", "ProvDiag"),
                         ("MSD106", "Diag"), ("MSD404", "Diag")]:
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.exists():
            continue
        rows = _load_csv(csv_path)
        if not rows:
            continue
        populated = sum(1 for r in rows if r.get(field, "") != "")
        rate = populated / len(rows)
        rag = "GREEN" if rate > 0.95 else "AMBER" if rate > 0.50 else "RED"
        results.append(_make_result(
            f"CC01_{table}_{field}", "L3", f"Coding: {table}.{field}",
            f"{table}.{field} population (Green >95%)",
            "field_population_rate", round(rate, 4), rag,
            f"{populated}/{len(rows)} rows ({rate:.1%})",
            "TOS v2.0.31 M-mandation",
        ))
    return results


def check_cc02_scheme_code_consistency(data_dir):
    """CC02: When scheme is set, code is non-empty and vice versa."""
    results = []
    tables_to_check = ["MSD202", "MSD302", "MSD405", "MSD109"]
    for table in tables_to_check:
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.exists():
            continue
        rows = _load_csv(csv_path)
        violations = 0
        for row in rows:
            for scheme_f, code_f, expected_scheme in SCHEME_CODE_PAIRS:
                scheme_val = row.get(scheme_f, "")
                code_val = row.get(code_f, "")
                if scheme_f not in row:
                    continue
                if (scheme_val != "" and code_val == "") or (scheme_val == "" and code_val != ""):
                    violations += 1
        rag = "GREEN" if violations == 0 else "AMBER" if violations < 10 else "RED"
        results.append(_make_result(
            f"CC02_{table}", "L3", f"Coding: {table} scheme/code",
            f"{table}: scheme-code field consistency (Green = 0 violations)",
            "violations", violations, rag,
            f"{violations} rows with scheme/code mismatch",
            "Coded clinical entry pattern",
        ))
    return results


def check_cc03_ucum_presence(data_dir):
    """CC03: Numeric observations have UCUMUnit populated."""
    results = []
    tables_to_check = ["MSD202", "MSD302", "MSD405", "MSD109"]
    for table in tables_to_check:
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.exists():
            continue
        rows = _load_csv(csv_path)
        obs_rows = [r for r in rows if r.get("ObsScheme", "") == "03"
                     and r.get("ObsValue", "") != ""]
        if not obs_rows:
            continue
        missing_ucum = sum(1 for r in obs_rows if r.get("UCUMUnit", "") == "")
        rate = 1.0 - (missing_ucum / len(obs_rows)) if obs_rows else 1.0
        rag = "GREEN" if missing_ucum == 0 else "AMBER" if missing_ucum < 10 else "RED"
        results.append(_make_result(
            f"CC03_{table}", "L3", f"Coding: {table} UCUM units",
            f"{table}: UCUM unit present for numeric observations (Green = 0 missing)",
            "ucum_coverage", round(rate, 4), rag,
            f"{missing_ucum}/{len(obs_rows)} observation rows missing UCUMUnit",
            "UCUM standard for clinical observations",
        ))
    return results


def check_cc04_snomed_api(data_dir):
    """CC04: Validate unique SNOMED codes against NHS ontology FHIR API."""
    all_codes = set()
    snomed_fields = ["ProcedureCode", "FindingCode", "ObsCode", "Diag",
                     "ProvDiag", "SocPerSNOMED", "Situation"]
    for csv_file in data_dir.glob("MSD*.csv"):
        try:
            rows = _load_csv(csv_file)
        except Exception:
            continue
        for row in rows:
            for field in snomed_fields:
                val = row.get(field, "")
                if val and val.isdigit() and len(val) >= 5:
                    all_codes.add(val)

    if not all_codes:
        return [_make_result(
            "CC04", "L0", "Coding: SNOMED validity",
            "SNOMED code validation via NHS ontology FHIR API",
            "codes_checked", 0, "AMBER",
            "No SNOMED codes found in dataset",
            "NHS SNOMED CT terminology server",
        )]

    known_codes = set(SNOMED_CODES.values())
    unknown_codes = all_codes - known_codes

    try:
        import urllib.request
        import urllib.error
        validated = 0
        invalid = []
        api_errors = 0
        codes_to_check = list(all_codes)[:50]
        for code in codes_to_check:
            try:
                url = (f"{SNOMED_API_BASE}/CodeSystem/$validate-code?"
                       f"system=http://snomed.info/sct&code={code}")
                req = urllib.request.Request(url, headers={"Accept": "application/fhir+json"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read())
                    params = {p.get("name"): p.get("valueBoolean", p.get("valueString"))
                              for p in data.get("parameter", [])}
                    if params.get("result"):
                        validated += 1
                    else:
                        invalid.append(code)
                time.sleep(0.2)
            except Exception:
                api_errors += 1

        if api_errors == len(codes_to_check):
            rag = "AMBER"
            evidence = (f"API unreachable — {len(all_codes)} unique codes not validated externally. "
                        f"{len(all_codes) - len(unknown_codes)}/{len(all_codes)} match generator lookup.")
        elif invalid:
            rag = "RED" if len(invalid) > 3 else "AMBER"
            evidence = (f"{validated}/{len(codes_to_check)} validated, "
                        f"{len(invalid)} invalid: {invalid[:5]}, {api_errors} API errors")
        else:
            rag = "GREEN"
            evidence = (f"{validated}/{len(codes_to_check)} codes validated via API "
                        f"({len(all_codes)} unique codes total, {len(all_codes) - len(unknown_codes)} from generator lookup)")
    except Exception:
        rag = "AMBER"
        evidence = (f"{len(all_codes)} unique codes found. API validation unavailable. "
                    f"{len(all_codes) - len(unknown_codes)}/{len(all_codes)} match generator lookup.")

    return [_make_result(
        "CC04", "L0", "Coding: SNOMED validity",
        "SNOMED code validation via NHS ontology FHIR API",
        "unique_codes", len(all_codes), rag,
        evidence,
        "NHS SNOMED CT terminology server",
    )]


def check_cc05_code_variety(data_dir):
    """CC05: Coded fields use multiple distinct codes."""
    results = []
    checks = [
        ("MSD202", "ProcedureCode"), ("MSD202", "FindingCode"), ("MSD202", "ObsCode"),
        ("MSD302", "ProcedureCode"), ("MSD302", "FindingCode"), ("MSD302", "ObsCode"),
        ("MSD405", "ProcedureCode"), ("MSD405", "ObsCode"),
        ("MSD404", "Diag"), ("MSD003", "SocPerSNOMED"),
    ]
    for table, field in checks:
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.exists():
            continue
        rows = _load_csv(csv_path)
        populated = [r[field] for r in rows if r.get(field, "") != ""]
        n_distinct = len(set(populated))
        rag = "GREEN" if n_distinct >= 3 else "AMBER" if n_distinct >= 2 else "RED"
        results.append(_make_result(
            f"CC05_{table}_{field}", "L3", f"Coding: {table}.{field} variety",
            f"{table}.{field} code variety (Green >= 3 distinct)",
            "distinct_codes", n_distinct, rag,
            f"{n_distinct} distinct codes in {len(populated)} populated rows",
            "Clinical coding variety expectation",
        ))
    return results


def check_cc06_clinical_coherence(data_dir):
    """CC06: Coded entry frequencies align with patient state."""
    results = []

    msd301_path = data_dir / "MSD301.csv"
    msd302_path = data_dir / "MSD302.csv"
    msd109_path = data_dir / "MSD109.csv"
    msd202_path = data_dir / "MSD202.csv"

    if msd301_path.exists() and msd302_path.exists():
        msd301 = _load_csv(msd301_path)
        msd302 = _load_csv(msd302_path)

        # Delivery method is recorded per baby (MSD401); compare per labour.
        cs_deliveries = len({r["LabourDeliveryID"] for r in _load_csv(data_dir / "MSD401.csv")
                             if r.get("DeliveryMethodCode", "") in ("7", "8")})
        cs_procedures = len({r["LabourDeliveryID"] for r in msd302
                             if r.get("ProcedureCode", "") == SNOMED_CODES["cs_procedure"]})
        if cs_deliveries > 0:
            ratio = cs_procedures / cs_deliveries
            rag = "GREEN" if 0.95 <= ratio <= 1.05 else "AMBER" if 0.80 <= ratio <= 1.20 else "RED"
            results.append(_make_result(
                "CC06_cs_match", "L3", "Coherence: CS procedures",
                "CS procedure count matches CS delivery count (Green +-5%)",
                "ratio", round(ratio, 3), rag,
                f"{cs_procedures} CS procedures vs {cs_deliveries} CS deliveries (ratio {ratio:.3f})",
                "Delivery method -> procedure code consistency",
            ))

        epidural_count = sum(1 for r in msd302
                            if r.get("ProcedureCode", "") == SNOMED_CODES.get("epidural", ""))
        total_deliveries = len(msd301)
        if total_deliveries > 0:
            epi_rate = epidural_count / total_deliveries
            rag = "GREEN" if 0.20 <= epi_rate <= 0.50 else "AMBER" if 0.10 <= epi_rate <= 0.60 else "RED"
            results.append(_make_result(
                "CC06_epidural", "L3", "Coherence: epidural rate",
                "Epidural rate plausible (Green 20-50%)",
                "epidural_rate", round(epi_rate, 3), rag,
                f"{epidural_count}/{total_deliveries} ({epi_rate:.1%})",
                "NHS Maternity Statistics ~38% epidural rate",
            ))

    msd101_path = data_dir / "MSD101.csv"
    if msd109_path.exists() and msd101_path.exists():
        msd109 = _load_csv(msd109_path)
        n_preg = len({r["PregnancyID"] for r in _load_csv(msd101_path)})
        finding_checks = [
            ("CC06_preeclampsia", "pre_eclampsia", "Coherence: pre-eclampsia rate",
             (0.015, 0.06), (0.005, 0.10), "NICE NG133 pre-eclampsia 2.5-4%"),
            ("CC06_gdm", "gdm", "Coherence: GDM rate",
             (0.03, 0.10), (0.015, 0.15), "Falconer et al. BMJ 2024; NICE NG3: 4-11% by ethnicity"),
        ]
        for cid, key, scope, green, amber, source in finding_checks:
            pregs = {r["PregnancyID"] for r in msd109
                     if r.get("FindingCode", "") == SNOMED_CODES[key]}
            rate = len(pregs) / n_preg if n_preg else 0.0
            rag = ("GREEN" if green[0] <= rate <= green[1]
                   else "AMBER" if amber[0] <= rate <= amber[1] else "RED")
            results.append(_make_result(
                cid, "L3", scope,
                f"MSD109 {key.replace('_', ' ')} finding rate per pregnancy "
                f"(Green {green[0]:.1%}-{green[1]:.0%})",
                "finding_rate", round(rate, 4), rag,
                f"{len(pregs)}/{n_preg} pregnancies ({rate:.1%})",
                source,
            ))

    if msd202_path.exists():
        msd202 = _load_csv(msd202_path)
        bp_obs = [r for r in msd202 if r.get("ObsCode", "") == SNOMED_CODES.get("bp_systolic", "")]
        if bp_obs:
            bp_values = []
            for r in bp_obs:
                try:
                    bp_values.append(float(r.get("ObsValue", "")))
                except (ValueError, TypeError):
                    pass
            if bp_values:
                out_of_range = sum(1 for v in bp_values if v < 80 or v > 200)
                rate = out_of_range / len(bp_values)
                rag = "GREEN" if rate < 0.01 else "AMBER" if rate < 0.05 else "RED"
                results.append(_make_result(
                    "CC06_bp_range", "L3", "Coherence: systolic BP range",
                    "Systolic BP values in clinical range 80-200 (Green <1% out of range)",
                    "out_of_range_rate", round(rate, 4), rag,
                    f"{out_of_range}/{len(bp_values)} out of range ({rate:.1%})",
                    "Clinical plausibility",
                ))

    return results


def check_cc07_master_snomed(data_dir):
    """CC07: MasterSnomedCT* populated when scheme=SNOMED."""
    results = []
    checks = [
        ("MSD109", MASTER_SNOMED_MAP),
        ("MSD202", MASTER_SNOMED_MAP),
        ("MSD302", MASTER_SNOMED_MAP),
        ("MSD405", MASTER_SNOMED_MAP),
    ]
    for table, mapping in checks:
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.exists():
            continue
        rows = _load_csv(csv_path)
        violations = 0
        total_checked = 0
        for row in rows:
            for scheme_field, (scheme_val, master_field, code_field) in mapping.items():
                if scheme_field not in row:
                    continue
                if row.get(scheme_field, "") == scheme_val and row.get(code_field, "") != "":
                    total_checked += 1
                    if row.get(master_field, "") == "":
                        violations += 1
        rate = 1.0 - (violations / total_checked) if total_checked > 0 else 1.0
        rag = "GREEN" if violations == 0 else "AMBER" if violations < 10 else "RED"
        results.append(_make_result(
            f"CC07_{table}", "L3", f"Coding: {table} Master*",
            f"{table}: MasterSnomedCT* populated when scheme=SNOMED (Green = 0 violations)",
            "master_snomed_rate", round(rate, 4), rag,
            f"{violations}/{total_checked} missing MasterSnomedCT* ({rate:.1%} complete)",
            "TOS derivation rule: D-field copies source code",
        ))
    return results


def check_cc08_msd108_scheme(data_dir):
    """CC08: MSD108 SituationScheme should be '04' (SNOMED CT)."""
    csv_path = data_dir / "MSD108.csv"
    if not csv_path.exists():
        return []
    rows = _load_csv(csv_path)
    wrong = sum(1 for r in rows if r.get("SituationScheme", "") != "04"
                and r.get("SituationScheme", "") != "")
    total = sum(1 for r in rows if r.get("SituationScheme", "") != "")
    rag = "GREEN" if wrong == 0 else "RED"
    return [_make_result(
        "CC08", "L3", "Coding: MSD108 scheme",
        "MSD108.SituationScheme = '04' (SNOMED CT) for all rows",
        "violations", wrong, rag,
        f"{wrong}/{total} rows with wrong scheme" if wrong else f"All {total} rows use scheme '04'",
        "TOS v2.0.31 MSD108 field definition",
    )]


def init(validation_result_cls):
    """Set the ValidationResult namedtuple (avoids circular import with evaluate.py)."""
    global ValidationResult
    ValidationResult = validation_result_cls


def check_all_clinical_coding(data_dir, schema=None):
    """Run all CC01-CC08 checks. Returns list[ValidationResult]."""
    results = []
    results.extend(check_cc01_coded_population(data_dir))
    results.extend(check_cc02_scheme_code_consistency(data_dir))
    results.extend(check_cc03_ucum_presence(data_dir))
    results.extend(check_cc04_snomed_api(data_dir))
    results.extend(check_cc05_code_variety(data_dir))
    results.extend(check_cc06_clinical_coherence(data_dir))
    results.extend(check_cc07_master_snomed(data_dir))
    results.extend(check_cc08_msd108_scheme(data_dir))
    return results
