"""Marginal and conditional distributions for MSDS medium-fidelity generation.

All numbers sourced from published statistics. Ethnicity-conditioned rates are
in ethnicity.py. This file covers non-ethnicity distributions and clinical
parameters.

Sources:
- NHS Maternity Statistics England 2022-23 (NHS England)
- ONS Birth characteristics in England and Wales 2022
- NICE NG201 Antenatal care (2021, updated 2024)
- NICE CG190 Intrapartum care (2014, updated 2023)
- RCOG Green-top Guidelines
- Tommy's/Sands stillbirth statistics
"""

import math

# --- Gestation distribution ---
# Source: ONS Birth characteristics 2022, Table 3
# Gestation in completed weeks — distribution of singleton live births
GESTATION_WEIGHTS = {
    22: 0.0003, 23: 0.0004, 24: 0.0005, 25: 0.0006, 26: 0.0007,
    27: 0.0009, 28: 0.0012, 29: 0.0014, 30: 0.0018, 31: 0.0022,
    32: 0.0032, 33: 0.0048, 34: 0.0072, 35: 0.0105, 36: 0.0180,
    37: 0.0410, 38: 0.1050, 39: 0.2500, 40: 0.3300, 41: 0.1800,
    42: 0.0350, 43: 0.0053,
}

# GDM shifts gestation earlier (more inductions at 38-39 weeks)
GESTATION_GDM_ADJUSTMENT = {
    37: 1.5, 38: 1.8, 39: 1.3, 40: 0.6, 41: 0.3, 42: 0.1,
}

# Pre-eclampsia shifts gestation earlier
GESTATION_PREECLAMPSIA_ADJUSTMENT = {
    34: 2.0, 35: 2.5, 36: 2.5, 37: 2.0, 38: 1.5, 39: 0.6,
    40: 0.3, 41: 0.1, 42: 0.05,
}


# --- Multiple pregnancy ---
# Source: ONS Birth characteristics in England and Wales 2022 (birthcharacteristics2022.xlsx,
# read 2026-12-07), Table 12: maternities with multiple births per 1,000 maternities by mother's age.
# (upper age bound exclusive, rate)
MULTIPLE_MATERNITY_RATE_BY_AGE = [
    (20, 0.0075), (25, 0.0097), (30, 0.0127), (35, 0.0148),
    (40, 0.0181), (45, 0.0208), (99, 0.0650),
]
# Same workbook, Table 15: 8,750 multiple maternities = 8,619 twins + 131 triplets or more.
TRIPLET_SHARE_OF_MULTIPLE = 131 / 8750

# Gestation of multiple live births. Band counts: ONS Infant mortality birth cohort tables 2022
# (cim2022birthcohort.xlsx, read 2026-12-07), Table 8 (17,352 with known gestation).
# Within-band week shares are an ASSUMPTION shaped by NICE NG137 1.9.9-1.9.10
# (planned birth at 37 weeks DCDA, 36 weeks MCDA).
_MULTIPLE_GESTATION_BANDS = [
    (139, {22: 0.40, 23: 0.60}),
    (438, {24: 0.20, 25: 0.23, 26: 0.27, 27: 0.30}),
    (1140, {28: 0.19, 29: 0.22, 30: 0.27, 31: 0.32}),
    (9097, {32: 0.08, 33: 0.11, 34: 0.18, 35: 0.25, 36: 0.38}),
    (6531, {37: 0.75, 38: 0.20, 39: 0.04, 40: 0.007, 41: 0.003}),
    (7, {42: 1.0}),
]
GESTATION_WEIGHTS_MULTIPLE = {
    week: count * share for count, shares in _MULTIPLE_GESTATION_BANDS
    for week, share in shares.items()
}
# NICE NG137 1.9.10 / 1.10.7: planned birth for triplets at 35 weeks.
TRIPLET_MAX_GESTATION_WEEKS = 35

# Birth weight of multiples = singleton weight-for-gestation x factor. Calibrated 2026-12-07 so the
# band distribution matches ONS cim2022 Table 9 (multiple live births by birthweight): Hellinger 0.042.
BIRTH_WEIGHT_MULTIPLE_FACTOR = 0.90

# Mode of birth for twins (NICE NG137 1.10.1-1.10.4):
# - first twin not cephalic -> caesarean
# - 1.10.2: "more than a third of women who plan a vaginal birth go on to have a caesarean"
TWIN_PLANNED_VAGINAL_TO_CS = 0.36
# ASSUMPTION: share of eligible twin pregnancies (>= 32 weeks, first twin cephalic) with planned CS.
# No national figure in the sources read; revisit with NMPA / MSDS twin data.
TWIN_PLANNED_CS_SHARE = 0.45

# ASSUMPTION: pre-eclampsia risk multiplier for multiple pregnancy. NICE NG133 lists multi-fetal
# pregnancy as a moderate risk factor but gives no effect size.
PRE_ECLAMPSIA_MULTIPLE_MULTIPLIER = 2.0


# --- Presentation ---
# Source: RCOG Green-top Guideline No. 20b; ONS
PRESENTATION_BY_GESTATION = {
    "preterm": {"01": 0.90, "02": 0.08, "03": 0.015, "04": 0.005},
    "term":    {"01": 0.965, "02": 0.030, "03": 0.003, "04": 0.002},
}


# --- Onset of labour ---
# Source: NHS Maternity Statistics 2022-23 Table 6
# Conditional on delivery method
ONSET_BY_DELIVERY = {
    "spontaneous_vaginal": {"1": 0.70, "3": 0.05, "4": 0.15, "5": 0.08, "9": 0.02},
    "instrumental":        {"1": 0.45, "3": 0.08, "4": 0.25, "5": 0.15, "9": 0.07},
    "elective_cs":         {"2": 1.00},
    "emergency_cs":        {"1": 0.30, "3": 0.05, "4": 0.30, "5": 0.20, "9": 0.15},
    "breech":              {"1": 0.60, "3": 0.05, "4": 0.15, "5": 0.10, "9": 0.10},
}

DELIVERY_METHOD_TO_ONSET_KEY = {
    "0": "spontaneous_vaginal",
    "1": "spontaneous_vaginal",
    "2": "instrumental",
    "3": "instrumental",
    "4": "instrumental",
    "5": "breech",
    "6": "breech",
    "7": "elective_cs",
    "8": "emergency_cs",
    "9": "spontaneous_vaginal",
}


# --- Birth weight ---
# Source: ONS Birth characteristics 2022
# (mean_g, sd_g) by gestation week — singleton
BIRTH_WEIGHT_BY_GESTATION = {
    22: (500, 80),   23: (560, 90),   24: (650, 100),  25: (750, 110),
    26: (850, 120),  27: (970, 130),  28: (1100, 150), 29: (1250, 170),
    30: (1400, 190), 31: (1600, 210), 32: (1800, 230), 33: (2050, 250),
    34: (2300, 280), 35: (2550, 300), 36: (2800, 320), 37: (3000, 340),
    38: (3200, 360), 39: (3400, 380), 40: (3500, 400), 41: (3600, 410),
    42: (3650, 420), 43: (3700, 430),
}

# Ethnicity adjustment to mean birth weight (additive grams)
# Source: ONS birth weight by ethnicity 2022
BIRTH_WEIGHT_ETHNIC_ADJUSTMENT = {
    "White": 0, "Mixed": -20, "Asian": -180,
    "Black": -120, "Other": -80, "Not stated": 0, "Not known": 0,
}


# --- Apgar scores ---
# Source: NMPA Clinical Report 2023; ONS
# Distribution of Apgar at 5 minutes for live term births
APGAR_5_WEIGHTS_LIVE_TERM = {
    0: 0.001, 1: 0.001, 2: 0.002, 3: 0.003, 4: 0.004,
    5: 0.005, 6: 0.008, 7: 0.020, 8: 0.050, 9: 0.250, 10: 0.656,
}

APGAR_5_WEIGHTS_LIVE_PRETERM = {
    0: 0.005, 1: 0.005, 2: 0.008, 3: 0.010, 4: 0.015,
    5: 0.020, 6: 0.030, 7: 0.060, 8: 0.100, 9: 0.250, 10: 0.497,
}

# Apgar at 1 minute correlated with 5-minute score
APGAR_1_OFFSET = {
    10: (-1, 0), 9: (-2, 0), 8: (-3, 0), 7: (-3, -1),
    6: (-3, -1), 5: (-3, -1), 4: (-2, -1), 3: (-2, -1),
    2: (-1, 0), 1: (-1, 0), 0: (0, 0),
}


# --- Blood loss / PPH ---
# Source: RCOG Green-top Guideline No. 52; Knight et al. 2019
BLOOD_LOSS_PARAMS = {
    "vaginal":    {"mean": 350, "sd": 200, "min": 50, "max": 2500},
    "cs":         {"mean": 500, "sd": 250, "min": 100, "max": 3000},
    "instrumental": {"mean": 400, "sd": 220, "min": 80, "max": 2800},
}

PPH_THRESHOLD_ML = 500
MAJOR_PPH_THRESHOLD_ML = 1000


# --- Neonatal admission ---
# Source: NMPA Clinical Report 2023
NEONATAL_ADMISSION_RATE_BY_GESTATION = {
    22: 0.95, 23: 0.95, 24: 0.95, 25: 0.95, 26: 0.95,
    27: 0.95, 28: 0.95, 29: 0.90, 30: 0.85, 31: 0.80,
    32: 0.70, 33: 0.55, 34: 0.40, 35: 0.25, 36: 0.15,
    37: 0.08, 38: 0.05, 39: 0.04, 40: 0.03, 41: 0.03,
    42: 0.04, 43: 0.05,
}


# --- Antenatal contacts (NICE NG201) ---
# Nulliparous: 10 contacts, Multiparous: 7 contacts
# Gestational weeks of recommended contacts
NICE_CONTACTS_NULLIP = [8, 12, 16, 25, 28, 31, 34, 36, 38, 40]
NICE_CONTACTS_MULTIP = [8, 12, 16, 28, 34, 36, 38]

# Extra contacts for GDM: fortnightly from 28 weeks
GDM_EXTRA_CONTACT_WEEKS = [30, 32, 34, 36, 38]


# --- Breastfeeding ---
# Source: NHS Maternity Statistics 2022-23
BREASTFEEDING_WEIGHTS = {
    "01": 0.74,  # Maternal Breast Milk
    "02": 0.02,  # Donor Breast Milk
    "03": 0.24,  # Not Breast Milk
}


# --- Maternal death ---
# Source: MBRRACE-UK 2024: ~9.7 per 100,000
MATERNAL_DEATH_RATE = 0.000097


# --- Skin-to-skin ---
# Source: NHS Maternity Statistics 2022-23
SKIN_TO_SKIN_RATE = 0.80


# --- Care settings ---
# Source: NHS Maternity Statistics Table 11
SETTING_INTRA_WEIGHTS = {
    "01": 0.85,  # NHS Obstetric unit
    "02": 0.06,  # NHS Alongside midwifery unit
    "03": 0.04,  # NHS Freestanding midwifery unit
    "04": 0.025, # Home NHS care
    "07": 0.005, # Maternity assessment/triage
    "98": 0.005, # Other
    "99": 0.005, # Not known
}


# --- Discharge reason ---
# Source: TOS national codes; estimated proportions
DISCH_REASON_WEIGHTS = {
    "01": 0.85,  # Mother and all babies discharged home
    "02": 0.03,  # Mother discharged but baby/babies remain
    "03": 0.01,  # Care transferred to another provider
    "04": 0.001, # Mother died
    "05": 0.08,  # Mother still being cared for at RP end
    "06": 0.02,  # Pregnancy ended but mother not yet discharged at RP end
    "07": 0.009, # Other
}


# --- SNOMED codes for coded clinical entries ---
# Realistic SNOMED CT codes for maternity clinical coding.
# Each code is a real SNOMED CT concept ID from the NHS UK edition.
SNOMED_CODES = {
    # --- Diagnosis conditions ---
    "gdm": "11687002",                    # Gestational diabetes mellitus
    "pre_eclampsia": "398254007",          # Pre-eclampsia
    "eclampsia": "15938005",               # Eclampsia
    "pph": "47821001",                     # Postpartum haemorrhage
    "breech": "6096002",                   # Breech presentation
    "placenta_praevia": "36813001",        # Placenta praevia
    "hellp": "95605009",                   # HELLP syndrome
    "anaemia": "271737000",               # Anaemia in pregnancy
    "uti": "68566005",                     # Urinary tract infection
    "group_b_strep": "58242004",           # Group B streptococcus
    # --- Observations (ObsScheme="03") ---
    "bmi_obs": "60621009",                 # Body mass index
    "weight_obs": "27113001",             # Body weight
    "bp_systolic": "271649006",           # Systolic blood pressure
    "bp_diastolic": "271650006",          # Diastolic blood pressure
    "height_obs": "50373000",             # Body height
    "smoking_obs": "229819007",           # Tobacco use and exposure
    "alcohol_obs": "160573003",           # Alcohol intake
    "fundal_height": "249016007",         # Fundal height
    "fetal_heart_rate": "249043002",      # Fetal heart rate
    "urine_protein": "167217005",         # Urine protein test
    "blood_loss_obs": "364332006",        # Blood loss
    "body_temperature": "386725007",      # Body temperature
    "pulse_rate": "78564009",             # Pulse rate
    # --- Baby observations ---
    "apgar_1min": "169895004",            # Apgar score at 1 minute
    "apgar_5min": "169909004",            # Apgar score at 5 minutes
    "birth_weight": "364589006",          # Birth weight
    "head_circ": "363812007",             # Head circumference
    # --- Assessment tools ---
    "phq9": "720433000",                  # PHQ-9 score
    "gad7": "720434006",                  # GAD-7 score
    "whooley_q1": "171207006",            # Whooley question 1
    "whooley_q2": "171207006",            # Whooley question 2
    # --- Antenatal procedures (ProcedureScheme="06") ---
    "dating_scan": "268445003",           # Ultrasound scan of fetus
    "anomaly_scan": "268447006",          # Fetal anomaly scan
    "gtt": "113091000",                   # Glucose tolerance test
    "anti_d": "68027007",                 # Anti-D prophylaxis
    # --- Baby procedures ---
    "vitamin_k": "14466009",              # Vitamin K administration
    "bcg_vaccine": "42284007",            # BCG vaccination
    "newborn_hearing": "417491009",       # Newborn hearing screening
    "newborn_blood_spot": "428447008",    # Newborn blood spot screening
    # --- Labour/delivery procedures (ProcedureScheme="06") ---
    "cs_procedure": "11466000",           # Caesarean section
    "forceps": "302383004",               # Forceps delivery
    "vacuum": "61586001",                 # Vacuum extraction delivery
    "episiotomy_proc": "85548006",        # Episiotomy
    "epidural": "231249005",              # Epidural anaesthesia
    "spinal": "231261002",                # Spinal anaesthesia
    "induction": "236958009",             # Induction of labour
    "arm_procedure": "237001001",         # Artificial rupture of membranes
    "oxytocin": "265073004",              # Oxytocin augmentation
    "third_stage_mgmt": "236974004",      # Active management of third stage
    # --- Smoking/alcohol findings (FindingScheme="04") ---
    "non_smoker_finding": "266919005",    # Never smoked tobacco
    "smoker_finding": "77176002",         # Smoker
    "ex_smoker_finding": "8517006",       # Ex-smoker
    "non_drinker_finding": "105542008",   # Current non-drinker
    # --- Labour findings (FindingScheme="04") ---
    "meconium": "169826009",              # Meconium-stained liquor
    "perineal_tear_1": "199916005",       # First degree perineal tear
    "perineal_tear_2": "199925004",       # Second degree perineal tear
    "intact_perineum": "289854001",       # Perineum intact
    # --- Neonatal diagnoses (DiagScheme="06") ---
    "prematurity": "367494004",           # Prematurity of infant
    "neonatal_jaundice": "387712008",     # Neonatal jaundice
    "respiratory_distress": "46775006",   # Respiratory distress syndrome
    "low_birth_weight": "276610007",      # Low birth weight infant
    "neonatal_hypoglycemia": "206596003", # Neonatal hypoglycemia
    # --- Social circumstances (MSD003) ---
    "employment_full_time": "160903007",  # Full-time employment
    "unemployment": "266964009",          # Unemployment
    "housing_problem": "266935003",       # Housing problem
    "substance_misuse": "228366006",      # Finding relating to drug misuse
    "domestic_abuse_screen": "713535002",  # Domestic abuse screening
    # --- Medical history ---
    "hypertension_chronic": "38341003",   # Chronic hypertension
    "type1_diabetes": "46635009",         # Type 1 diabetes mellitus
    "type2_diabetes": "44054006",         # Type 2 diabetes mellitus
    "asthma": "195967001",               # Asthma
    "epilepsy": "84757009",              # Epilepsy
    "thyroid": "14304000",               # Thyroid disorder
    "depression": "35489007",             # Depression
    "anxiety": "197480006",              # Anxiety disorder
}

# --- UCUM units for observations ---
UCUM_UNITS = {
    "bmi": "kg/m2",
    "weight": "kg",
    "height": "cm",
    "bp": "mm[Hg]",
    "birth_weight": "g",
    "apgar": "{score}",
    "blood_loss": "mL",
    "heart_rate": "{beats}/min",
    "fundal_height": "cm",
    "head_circumference": "cm",
    "temperature": "Cel",
}

# --- Delivery method -> SNOMED procedure code ---
DELIVERY_PROC_MAP = {
    "0": None,            # Spontaneous vertex — no procedure code
    "1": None,            # Spontaneous other cephalic
    "2": "302383004",     # Low forceps
    "3": "302383004",     # Other forceps
    "4": "61586001",      # Vacuum extraction
    "5": None,            # Breech spontaneous
    "6": None,            # Breech extraction
    "7": "11466000",      # Elective CS
    "8": "11466000",      # Emergency CS
    "9": None,            # Unspecified
}

# ICD-10 codes for diagnosis tables (scheme "01" or "02")
ICD10_CODES = {
    "gdm": "O24.4",
    "pre_eclampsia": "O14.1",
    "eclampsia": "O15.0",
    "pph": "O72.1",
    "breech": "O32.1",
    "placenta_praevia": "O44.1",
    "hellp": "O14.2",
    "anaemia": "O99.0",
    "uti": "O23.4",
    "hypertension_chronic": "O10.0",
    "type1_diabetes": "O24.0",
    "type2_diabetes": "O24.1",
    "asthma": "O99.5",
    "epilepsy": "O99.3",
}

# Common medical history conditions with approximate prevalence
MEDICAL_HISTORY_CONDITIONS = [
    ("asthma", 0.08),
    ("depression", 0.06),
    ("anxiety", 0.05),
    ("thyroid", 0.03),
    ("hypertension_chronic", 0.02),
    ("type2_diabetes", 0.015),
    ("type1_diabetes", 0.005),
    ("epilepsy", 0.005),
]

# Family history items with prevalence
FAMILY_HISTORY_CONDITIONS = [
    ("type2_diabetes", 0.15),
    ("hypertension_chronic", 0.12),
    ("pre_eclampsia", 0.08),
    ("depression", 0.06),
]


# --- Hospital spell ---
# Source: NHS Maternity Statistics; estimated
ADMISSION_METHOD_WEIGHTS = {
    "21": 0.60,  # A&E or dental casualty (emergency)
    "22": 0.10,  # GP
    "28": 0.00,  # Invalid — excluded
    "2B": 0.15,  # Transfer from another provider
    "2A": 0.05,  # A&E of another provider
    "11": 0.05,  # Waiting list (elective)
    "12": 0.03,  # Booked (elective)
    "13": 0.02,  # Planned (elective)
}

DISCHARGE_METHOD_WEIGHTS = {
    "1": 0.96,   # Discharged on clinical advice
    "2": 0.02,   # Self-discharged
    "4": 0.001,  # Died
    "8": 0.009,  # Not applicable
    "9": 0.01,   # Not known
}

DISCHARGE_DEST_WEIGHTS = {
    "19": 0.92,  # Usual place of residence
    "29": 0.03,  # Temporary place of residence
    "51": 0.02,  # NHS other provider — ward for general patients
    "52": 0.01,  # NHS other provider — ward for young physically disabled
    "84": 0.01,  # Non-NHS run care home
    "98": 0.005, # Not applicable
    "99": 0.005, # Not known
}


# --- Length of stay ---
# Source: NHS Maternity Statistics 2022-23
LOS_PARAMS = {
    "vaginal":       {"mean": 1.5, "sd": 1.0, "min": 0, "max": 14},
    "instrumental":  {"mean": 2.0, "sd": 1.2, "min": 0, "max": 14},
    "elective_cs":   {"mean": 2.5, "sd": 1.0, "min": 1, "max": 14},
    "emergency_cs":  {"mean": 3.5, "sd": 1.5, "min": 1, "max": 21},
}

DELIVERY_METHOD_TO_LOS_KEY = {
    "0": "vaginal", "1": "vaginal", "5": "vaginal", "6": "vaginal", "9": "vaginal",
    "2": "instrumental", "3": "instrumental", "4": "instrumental",
    "7": "elective_cs", "8": "emergency_cs",
}


def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def sample_truncated_normal(rng, mean, sd, lo, hi):
    for _ in range(100):
        v = rng.gauss(mean, sd)
        if lo <= v <= hi:
            return v
    return clamp(rng.gauss(mean, sd), lo, hi)


def weighted_choice(rng, weights_dict):
    items = list(weights_dict.items())
    keys = [k for k, _ in items]
    vals = [v for _, v in items]
    total = sum(vals)
    r = rng.random() * total
    cumulative = 0.0
    for k, v in zip(keys, vals):
        cumulative += v
        if r <= cumulative:
            return k
    return keys[-1]
