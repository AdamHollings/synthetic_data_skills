"""Constraints for MSDS medium-fidelity synthetic dataset.

Enforced during generation (state_builder.py uses these to clamp/reject).
Validated during evaluation (evaluate.py checks these same bounds).
Rendered in REPORT.md (each constraint = one RAG table row with test description).
"""

# ---------------------------------------------------------------------------
# Value range constraints
# ---------------------------------------------------------------------------
# Enforced at generation time via clamp() or sample_truncated_normal().
# Checked post-generation in L3 clinical plausibility.
RANGE_CONSTRAINTS = [
    {
        "id": "RC01",
        "field": "gestation_days",
        "output_field": "GestationLengthBirth",
        "table": "MSD401",
        "min": 154,
        "max": 301,
        "unit": "days",
        "action": "clamp",
        "source": "ONS Birth Statistics 2022; clinical viability threshold",
        "test_description": "All GestationLengthBirth values in 154-301 days (22-43 weeks)",
    },
    {
        "id": "RC02",
        "field": "bmi",
        "output_field": None,
        "table": None,
        "min": 15.0,
        "max": 55.0,
        "unit": "kg/m2",
        "action": "clamp",
        "source": "WHO extreme ranges; clinical plausibility",
        "test_description": "BMI values within 15.0-55.0 kg/m2",
    },
    {
        "id": "RC03",
        "field": "apgar_1",
        "output_field": None,
        "table": None,
        "min": 0,
        "max": 10,
        "unit": "score",
        "action": "clamp",
        "source": "Apgar scoring definition",
        "test_description": "Apgar 1-minute scores within 0-10",
    },
    {
        "id": "RC04",
        "field": "apgar_5",
        "output_field": None,
        "table": None,
        "min": 0,
        "max": 10,
        "unit": "score",
        "action": "clamp",
        "source": "Apgar scoring definition",
        "test_description": "Apgar 5-minute scores within 0-10",
    },
    {
        "id": "RC05",
        "field": "weight_g",
        "output_field": None,
        "table": None,
        "min": 200,
        "max": 6000,
        "unit": "grams",
        "action": "clamp",
        "source": "ONS Birth characteristics 2022; clinical extremes",
        "test_description": "Birth weight within 200-6000g",
    },
    {
        "id": "RC06",
        "field": "blood_loss_ml",
        "output_field": None,
        "table": None,
        "min": 50,
        "max": 5000,
        "unit": "ml",
        "action": "clamp",
        "source": "Clinical plausibility",
        "test_description": "Blood loss within 50-5000ml",
    },
    {
        "id": "RC07",
        "field": "age",
        "output_field": None,
        "table": None,
        "min": 13,
        "max": 55,
        "unit": "years",
        "action": "clamp",
        "source": "NHS Maternity Statistics 2022-23; clinical plausibility",
        "test_description": "Maternal age at booking within 13-55 years",
    },
    {
        "id": "RC08",
        "field": "head_circumference",
        "output_field": None,
        "table": None,
        "min": 24.0,
        "max": 42.0,
        "unit": "cm",
        "action": "clamp",
        "source": "WHO newborn measurement standards",
        "test_description": "Head circumference within 24.0-42.0cm",
    },
]

# ---------------------------------------------------------------------------
# Cross-field rules
# ---------------------------------------------------------------------------
# Checked during generation (cascade logic) and validated post-generation.
CROSS_FIELD_RULES = [
    {
        "id": "XR01",
        "description": "Stillbirth implies death date present on baby record",
        "level": "L3",
        "test_description": "Stillbirth (PregOutcome 02-04) -> PersonDeathDateBaby populated",
    },
    {
        "id": "XR02",
        "description": "No-labour onset (code 2) implies CS delivery, not vaginal",
        "level": "L3",
        "test_description": "LabourOnsetMethod=2 -> DeliveryMethodCode not in {0,1,2,3,4}",
    },
    {
        "id": "XR03",
        "description": "Booking date must precede delivery date",
        "level": "L3",
        "test_description": "AntenatalAppDate < PersonBirthDateBaby for all pregnancies",
    },
    {
        "id": "XR04",
        "description": "Discharge date >= admission date",
        "level": "L3",
        "test_description": "DischDateHospProvSpell >= StartDateHospProvSpell",
    },
    {
        "id": "XR05",
        "description": "BirthsPerLabandDel matches actual baby count per LabourDeliveryID",
        "level": "L3",
        "test_description": "MSD301.BirthsPerLabandDel == count(MSD401 rows) per LabourDeliveryID",
    },
    {
        "id": "XR06",
        "description": "All NHS numbers in 999 test range",
        "level": "L3",
        "test_description": "NHSNumberMother starts with '999' (synthetic test range)",
    },
]

# ---------------------------------------------------------------------------
# Distribution targets
# ---------------------------------------------------------------------------
# Used by evaluation to check synthetic output vs published statistics.
DISTRIBUTION_TARGETS = [
    {
        "id": "DT01",
        "field": "EthnicCategoryMother",
        "table": "MSD001",
        "metric": "hellinger",
        "target_ref": "ETHNICITY_WEIGHTS",
        "source": "NHS Maternity Statistics 2022-23",
        "test_description": (
            "Hellinger distance of EthnicCategoryMother vs NHS Maternity "
            "Statistics 2022-23 (Green < 0.1, Amber 0.1-0.3, Red > 0.3)"
        ),
    },
    {
        "id": "DT02",
        "field": "DeliveryMethodCode",
        "table": "MSD401",
        "metric": "hellinger",
        "target_ref": "computed_weighted_average",
        "source": "NMPA Clinical Report 2023",
        "test_description": (
            "Hellinger distance of DeliveryMethodCode vs NMPA 2023 weighted "
            "average (Green < 0.1, Amber 0.1-0.3, Red > 0.3)"
        ),
    },
    {
        "id": "DT03",
        "field": "PregOutcome",
        "table": "MSD401",
        "metric": "hellinger",
        "target": {"01": 0.995, "02": 0.0017, "03": 0.0017, "04": 0.0016},
        "source": "ONS stillbirth statistics 2022",
        "test_description": (
            "Hellinger distance of PregOutcome vs ONS 2022 "
            "(Green < 0.1, Amber 0.1-0.3, Red > 0.3)"
        ),
    },
]

# ---------------------------------------------------------------------------
# Missingness targets
# ---------------------------------------------------------------------------
MISSINGNESS_TARGETS = [
    {
        "id": "MT01",
        "table": "MSD001",
        "field": "EthnicCategoryMother",
        "published_rate_pct": 10,
        "source": "MSDS DQ Dashboard",
        "test_description": (
            "EthnicCategoryMother missingness within 5pp of 10% "
            "(Green < 5pp, Amber 5-15pp, Red > 15pp)"
        ),
    },
    {
        "id": "MT02",
        "table": "MSD401",
        "field": "BabyFirstFeedIndCode",
        "published_rate_pct": 15,
        "source": "MSDS DQ Dashboard",
        "test_description": (
            "BabyFirstFeedIndCode missingness within 5pp of 15% "
            "(Green < 5pp, Amber 5-15pp, Red > 15pp)"
        ),
    },
    {
        "id": "MT03",
        "table": "MSD401",
        "field": "SkinToSkinContact1HourInd",
        "published_rate_pct": 15,
        "source": "MSDS DQ Dashboard",
        "test_description": (
            "SkinToSkinContact1HourInd missingness within 5pp of 15% "
            "(Green < 5pp, Amber 5-15pp, Red > 15pp)"
        ),
    },
    {
        "id": "MT04",
        "table": "MSD101",
        "field": "LastMenstrualPeriodDate",
        "published_rate_pct": 5,
        "source": "MSDS DQ Dashboard",
        "test_description": (
            "LastMenstrualPeriodDate missingness within 5pp of 5% "
            "(Green < 5pp, Amber 5-15pp, Red > 15pp)"
        ),
    },
    {
        "id": "MT05",
        "table": "MSD101",
        "field": "FolicAcidSupplement",
        "published_rate_pct": 8,
        "source": "MSDS DQ Dashboard",
        "test_description": (
            "FolicAcidSupplement missingness within 5pp of 8% "
            "(Green < 5pp, Amber 5-15pp, Red > 15pp)"
        ),
    },
]

# ---------------------------------------------------------------------------
# FK constraints
# ---------------------------------------------------------------------------
FK_CONSTRAINTS = [
    {
        "id": "FK01",
        "child_table": "MSD101",
        "child_field": "LPIDMother",
        "parent_table": "MSD001",
        "parent_field": "LPIDMother",
        "test_description": "MSD101.LPIDMother -> MSD001.LPIDMother (no orphans)",
    },
    {
        "id": "FK02",
        "child_table": "MSD301",
        "child_field": "PregnancyID",
        "parent_table": "MSD101",
        "parent_field": "PregnancyID",
        "test_description": "MSD301.PregnancyID -> MSD101.PregnancyID (no orphans)",
    },
    {
        "id": "FK03",
        "child_table": "MSD401",
        "child_field": "LabourDeliveryID",
        "parent_table": "MSD301",
        "parent_field": "LabourDeliveryID",
        "test_description": "MSD401.LabourDeliveryID -> MSD301.LabourDeliveryID (no orphans)",
    },
    {
        "id": "FK04",
        "child_table": "MSD501",
        "child_field": "PregnancyID",
        "parent_table": "MSD101",
        "parent_field": "PregnancyID",
        "test_description": "MSD501.PregnancyID -> MSD101.PregnancyID (no orphans)",
    },
]


# ---------------------------------------------------------------------------
# Clinical coding constraints
# ---------------------------------------------------------------------------
CLINICAL_CODING_CONSTRAINTS = [
    {
        "id": "CC01",
        "description": "Tables with coded clinical entry fields have non-empty coded values",
        "level": "L3",
        "test_description": "Coded field population rate >90% for activity tables",
    },
    {
        "id": "CC02",
        "description": "Scheme and code fields are mutually consistent",
        "level": "L3",
        "test_description": "No rows with scheme set but code empty, or vice versa",
    },
    {
        "id": "CC03",
        "description": "Numeric observations have UCUMUnit populated",
        "level": "L3",
        "test_description": "All observation rows with numeric ObsValue have non-empty UCUMUnit",
    },
    {
        "id": "CC04",
        "description": "All SNOMED codes validated against NHS ontology FHIR API",
        "level": "L0",
        "test_description": "Each unique SNOMED code is active in NHS UK edition",
    },
    {
        "id": "CC05",
        "description": "Coded fields use multiple distinct codes",
        "level": "L3",
        "test_description": "Each coded field in activity tables uses >=3 distinct codes",
    },
    {
        "id": "CC06",
        "description": "Clinical coherence: coded entry frequencies match patient state",
        "level": "L3",
        "test_description": "CS procedure count matches CS delivery count (+-5%); condition findings match prevalence (+-30%)",
    },
    {
        "id": "CC07",
        "description": "MasterSnomedCT* populated when scheme=SNOMED",
        "level": "L3",
        "test_description": "D-field MasterSnomedCT* copies source code when scheme indicates SNOMED CT",
    },
    {
        "id": "CC08",
        "description": "MSD108 SituationScheme = '04' (SNOMED CT)",
        "level": "L3",
        "test_description": "All MSD108 rows use SituationScheme '04'",
    },
]

# ---------------------------------------------------------------------------
# Helpers — constraint lookup by field
# ---------------------------------------------------------------------------
RANGE_BY_FIELD = {c["field"]: c for c in RANGE_CONSTRAINTS}
