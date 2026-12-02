"""Generator configuration for MSDS medium-fidelity synthetic dataset."""

from pathlib import Path

SEED = 20261126
N_MOTHERS = 20_000
N_PROVIDERS = 50

REPORTING_PERIOD_START = "2024-04-01"
REPORTING_PERIOD_END = "2025-03-31"

SUBMISSION_ID = "SYNTH-MSDS-MEDFI-001"
TOS_VERSION = "2.0.31"

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_PATH = ROOT / "schemas" / "msds_v2.0.31.json"
OUTPUT_DIR = ROOT / "data" / "msds_medfi"

TWIN_RATE = 0.025
TRIPLET_RATE = 0.001

EFFECTIVE_FROM = "2025-04-15T09:00:00"
