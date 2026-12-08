"""Main orchestrator for MSDS medium-fidelity synthetic data generation.

Usage:
    python -m generators.msds_medfi.generate
    python -m generators.msds_medfi.generate --n-mothers 1000  # smaller test run
"""

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from tqdm import tqdm

from . import config
from .missingness import (MANDATORY_FIELDS, ROW_DROP_TABLES, apply_missingness,
                          drop_activity_rows)
from .distributions import MAJOR_PPH_THRESHOLD_ML
from .providers import assign_providers, generate_providers
from .state_builder import build_state
from .table_builders import (
    TABLE_BUILDERS, build_msd000, build_msd901, reset_counters,
)


def load_schema():
    """Load the TOS JSON schema and build field lookup."""
    with open(config.SCHEMA_PATH, encoding="utf-8") as f:
        schema = json.load(f)
    return schema


def get_table_fields(schema, table_id):
    """Get ordered list of field names for a table from the schema."""
    table = schema["tables"].get(table_id)
    if not table:
        return []
    return list(table["fields"].keys())


def ensure_all_columns(rows, field_names):
    """Ensure every row has every column from the schema, filling missing with ''."""
    for row in rows:
        for field in field_names:
            if field not in row:
                row[field] = ""
    return rows


def check_unknown_keys(table_data, schema):
    """Fail if any builder wrote a key that is not a TOS column (DictWriter would drop it silently)."""
    problems = []
    for table_id, rows in table_data.items():
        allowed = set(get_table_fields(schema, table_id) or [])
        unknown = set().union(*rows) - allowed if rows else set()
        if unknown:
            problems.append(f"  {table_id}: {sorted(unknown)}")
    if problems:
        raise ValueError("Row keys not in TOS schema:\n" + "\n".join(problems))


def write_csv(path, rows, field_names):
    """Write rows to CSV with schema-defined column order."""
    if not rows:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=field_names, extrasaction="ignore")
            writer.writeheader()
        return 0

    rows = ensure_all_columns(rows, field_names)

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=field_names, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def validate_summary(table_data, schema):
    """Print validation summary: row counts, column counts vs schema."""
    print("\n--- Validation Summary ---")
    total_rows = 0
    issues = []

    for table_id in sorted(table_data.keys()):
        rows = table_data[table_id]
        n_rows = len(rows)
        total_rows += n_rows

        expected_fields = get_table_fields(schema, table_id)
        n_expected = len(expected_fields)

        if rows:
            actual_fields = set(rows[0].keys())
            missing = set(expected_fields) - actual_fields
            extra = actual_fields - set(expected_fields)
            if missing:
                issues.append(f"  {table_id}: MISSING columns: {sorted(missing)[:5]}...")
            if extra:
                issues.append(f"  {table_id}: EXTRA columns (ignored): {sorted(extra)[:5]}...")
            n_actual = len(set(expected_fields) & actual_fields)
        else:
            n_actual = 0

        print(f"  {table_id}: {n_rows:>8,} rows, {n_actual}/{n_expected} columns")

    print(f"\n  Total rows across all tables: {total_rows:,}")

    if issues:
        print("\n  Column issues:")
        for issue in issues:
            print(issue)
    else:
        print("\n  All column counts match schema.")


def distribution_spot_check(table_data):
    """Quick distribution checks on key analysis fields."""
    print("\n--- Distribution Spot Checks ---")

    # Ethnicity distribution from MSD001
    if "MSD001" in table_data and table_data["MSD001"]:
        eth_counts = defaultdict(int)
        for row in table_data["MSD001"]:
            code = row.get("EthnicCategoryMother", "")
            if code:
                eth_counts[code] += 1
        total = sum(eth_counts.values())
        print(f"\n  Ethnicity (MSD001, n={total}):")
        for code in sorted(eth_counts.keys()):
            pct = eth_counts[code] / total * 100
            print(f"    {code}: {eth_counts[code]:>6,} ({pct:5.1f}%)")

    # Delivery method from MSD401
    if "MSD401" in table_data and table_data["MSD401"]:
        del_counts = defaultdict(int)
        for row in table_data["MSD401"]:
            code = row.get("DeliveryMethodCode", "")
            if code:
                del_counts[code] += 1
        total = sum(del_counts.values())
        print(f"\n  Delivery method (MSD401, n={total}):")
        method_names = {
            "0": "Spont vertex", "1": "Spont other", "2": "Low forceps",
            "3": "Other forceps", "4": "Ventouse", "5": "Breech",
            "6": "Breech extr", "7": "Elective CS", "8": "Emergency CS",
            "9": "Other",
        }
        cs_total = del_counts.get("7", 0) + del_counts.get("8", 0)
        for code in sorted(del_counts.keys()):
            pct = del_counts[code] / total * 100
            name = method_names.get(code, code)
            print(f"    {code} ({name:15s}): {del_counts[code]:>6,} ({pct:5.1f}%)")
        print(f"    Total CS rate: {cs_total/total*100:.1f}%")

    # CS rate by ethnicity
    if "MSD401" in table_data and "MSD001" in table_data:
        mother_eth = {}
        for row in table_data["MSD001"]:
            lpid = row.get("LPIDMother", "")
            eth = row.get("EthnicCategoryMother", "")
            if lpid and eth:
                mother_eth[lpid] = eth

        from .ethnicity import ETHNIC_GROUP_5
        group_cs = defaultdict(lambda: [0, 0])
        for row in table_data["MSD401"]:
            lab_id = row.get("LabourDeliveryID", "")
            mid = lab_id.replace("LD", "LP") if lab_id.startswith("LD") else ""
            eth_code = mother_eth.get(mid, "")
            group = ETHNIC_GROUP_5.get(eth_code, "Unknown")
            dm = row.get("DeliveryMethodCode", "")
            if dm:
                group_cs[group][1] += 1
                if dm in ("7", "8"):
                    group_cs[group][0] += 1

        print(f"\n  CS rate by ethnic group:")
        for group in ["White", "Asian", "Black", "Mixed", "Other"]:
            cs, total = group_cs.get(group, [0, 0])
            if total > 0:
                print(f"    {group:12s}: {cs/total*100:5.1f}% ({cs}/{total})")

    # Outcome distribution
    if "MSD401" in table_data and table_data["MSD401"]:
        outcome_counts = defaultdict(int)
        for row in table_data["MSD401"]:
            code = row.get("PregOutcome", "")
            if code:
                outcome_counts[code] += 1
        total = sum(outcome_counts.values())
        print(f"\n  Pregnancy outcome (MSD401, n={total}):")
        outcome_names = {
            "01": "Live birth", "02": "Antepartum SB", "03": "Intrapartum SB",
            "04": "SB timing unknown", "05": "Termination",
        }
        for code in sorted(outcome_counts.keys()):
            pct = outcome_counts[code] / total * 100
            name = outcome_names.get(code, code)
            print(f"    {code} ({name:20s}): {outcome_counts[code]:>6,} ({pct:5.2f}%)")


def main():
    parser = argparse.ArgumentParser(description="Generate MSDS medium-fidelity synthetic data")
    parser.add_argument("--n-mothers", type=int, default=config.N_MOTHERS,
                        help=f"Number of mothers (default: {config.N_MOTHERS})")
    parser.add_argument("--seed", type=int, default=config.SEED,
                        help=f"Master seed (default: {config.SEED})")
    parser.add_argument("--output-dir", type=str, default=None,
                        help=f"Output directory (default: {config.OUTPUT_DIR})")
    args = parser.parse_args()

    n_mothers = args.n_mothers
    seed = args.seed
    output_dir = Path(args.output_dir) if args.output_dir else config.OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"MSDS Medium-Fidelity Synthetic Data Generator")
    print(f"  Mothers: {n_mothers:,}")
    print(f"  Seed: {seed}")
    print(f"  Output: {output_dir}")
    print(f"  Reporting period: {config.REPORTING_PERIOD_START} to {config.REPORTING_PERIOD_END}")
    print()

    # 1. Load schema
    print("Loading TOS schema...")
    schema = load_schema()

    # 2. Generate providers
    print(f"Generating {config.N_PROVIDERS} synthetic providers...")
    providers = generate_providers(config.N_PROVIDERS, seed)

    # 3. Assign mothers to providers
    master_rng = random.Random(seed)
    provider_assignments = assign_providers(n_mothers, providers, master_rng)

    # 4. Reset counters
    reset_counters()

    # 5. Build all states and table rows
    table_data = defaultdict(list)

    forced_start = random.Random(seed + 1).randrange(n_mothers)
    forced_left, forced_ids = config.FORCED_MATERNAL_DEATHS, []

    print(f"Building {n_mothers:,} mother records...")
    for mother_id in tqdm(range(n_mothers), desc="Mothers", unit="rec"):
        provider = provider_assignments[mother_id]
        state = build_state(mother_id, provider, seed)
        if (forced_left and mother_id >= forced_start and not state["maternal_death"]
                and state["blood_loss_ml"] >= MAJOR_PPH_THRESHOLD_ML):
            state = build_state(mother_id, provider, seed, force_death=True)
            forced_left -= 1
            forced_ids.append(mother_id)
        state["built"] = {}

        for table_id, builder in TABLE_BUILDERS.items():
            rows = builder(state)
            if table_id in ROW_DROP_TABLES:
                rows = drop_activity_rows(rows, provider, state["rng"])
            state["built"][table_id] = rows
            if rows:
                apply_missingness(rows, provider, state["rng"],
                                  excluded_fields=MANDATORY_FIELDS)
                table_data[table_id].extend(rows)

    if forced_left:
        print(f"WARNING: only {len(forced_ids)} of {config.FORCED_MATERNAL_DEATHS} forced maternal deaths placed")
    print("Forced maternal deaths (deliberate inclusion): "
          + ", ".join(f"LP{m:08d}" for m in forced_ids))

    # 6. MSD000 header
    print("Building MSD000 header...")
    table_data["MSD000"] = build_msd000(
        [{"provider": providers[0]}] if providers else []
    )

    # 7. MSD901 staff
    print("Building MSD901 staff records...")
    table_data["MSD901"] = build_msd901(providers, seed)

    # 8. Write CSVs
    check_unknown_keys(table_data, schema)
    print(f"\nWriting CSVs to {output_dir}/...")
    tables_to_write = sorted(set(list(table_data.keys()) +
                                  [t for t in schema["tables"] if t not in ("MSD601", "MSD602")]))

    for table_id in tables_to_write:
        field_names = get_table_fields(schema, table_id)
        if not field_names:
            continue
        rows = table_data.get(table_id, [])
        path = output_dir / f"{table_id}.csv"
        n_written = write_csv(path, rows, field_names)
        if n_written > 0:
            tqdm.write(f"  {table_id}: {n_written:>8,} rows")

    # 10. Validate
    validate_summary(table_data, schema)
    distribution_spot_check(table_data)

    print(f"\nGeneration complete. {len(tables_to_write)} CSV files written to {output_dir}/")


if __name__ == "__main__":
    main()
