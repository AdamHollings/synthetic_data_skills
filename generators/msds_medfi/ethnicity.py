"""NHS 16-group ethnic categories and ethnicity-conditioned clinical rates.

Sources:
- NHS Maternity Statistics 2022-23, Table 10 (ethnicity of mothers)
- ONS Birth characteristics 2022
- MBRRACE-UK Perinatal Mortality Surveillance Report 2024
- NMPA Clinical Report 2023 (CS rates by ethnicity)
- Falconer et al. BMJ 2024 (GDM prevalence by ethnicity)
- Heslehurst et al. 2010 (BMI distribution by ethnicity in UK maternity)
"""

ETHNIC_CODES = {
    "A": "White - British",
    "B": "White - Irish",
    "C": "White - Any other White background",
    "D": "Mixed - White and Black Caribbean",
    "E": "Mixed - White and Black African",
    "F": "Mixed - White and Asian",
    "G": "Mixed - Any other mixed background",
    "H": "Indian",
    "J": "Pakistani",
    "K": "Bangladeshi",
    "L": "Any other Asian background",
    "M": "Black or Black British - Caribbean",
    "N": "Black or Black British - African",
    "P": "Any other Black background",
    "R": "Chinese",
    "S": "Any other ethnic group",
    "Z": "Not stated",
    "99": "Not known",
}

ETHNIC_GROUP_5 = {
    "A": "White", "B": "White", "C": "White",
    "D": "Mixed", "E": "Mixed", "F": "Mixed", "G": "Mixed",
    "H": "Asian", "J": "Asian", "K": "Asian", "L": "Asian",
    "M": "Black", "N": "Black", "P": "Black",
    "R": "Other", "S": "Other",
    "Z": "Not stated", "99": "Not known",
}

# Source: NHS Maternity Statistics 2022-23, Table 10; ONS birth registrations 2022
ETHNICITY_WEIGHTS = {
    "A": 0.620,
    "B": 0.010,
    "C": 0.085,
    "D": 0.010,
    "E": 0.005,
    "F": 0.005,
    "G": 0.010,
    "H": 0.035,
    "J": 0.045,
    "K": 0.015,
    "L": 0.025,
    "M": 0.015,
    "N": 0.035,
    "P": 0.005,
    "R": 0.008,
    "S": 0.022,
    "Z": 0.040,
    "99": 0.010,
}

# Source: NHS Maternity Statistics 2022-23, Table 7 (age by ethnicity)
# Age distribution shifts by broad ethnic group
AGE_WEIGHTS_BY_GROUP = {
    "White": {
        (15, 19): 0.03, (20, 24): 0.11, (25, 29): 0.26,
        (30, 34): 0.34, (35, 39): 0.21, (40, 49): 0.05,
    },
    "Asian": {
        (15, 19): 0.02, (20, 24): 0.10, (25, 29): 0.28,
        (30, 34): 0.34, (35, 39): 0.21, (40, 49): 0.05,
    },
    "Black": {
        (15, 19): 0.04, (20, 24): 0.12, (25, 29): 0.25,
        (30, 34): 0.32, (35, 39): 0.21, (40, 49): 0.06,
    },
    "Mixed": {
        (15, 19): 0.05, (20, 24): 0.14, (25, 29): 0.27,
        (30, 34): 0.30, (35, 39): 0.19, (40, 49): 0.05,
    },
    "Other": {
        (15, 19): 0.02, (20, 24): 0.08, (25, 29): 0.24,
        (30, 34): 0.34, (35, 39): 0.25, (40, 49): 0.07,
    },
    "Not stated": {
        (15, 19): 0.03, (20, 24): 0.11, (25, 29): 0.26,
        (30, 34): 0.33, (35, 39): 0.22, (40, 49): 0.05,
    },
    "Not known": {
        (15, 19): 0.03, (20, 24): 0.11, (25, 29): 0.26,
        (30, 34): 0.33, (35, 39): 0.22, (40, 49): 0.05,
    },
}

# Source: Heslehurst et al. 2010; NHS Maternity Statistics; NMPA 2023
# BMI distribution (mean, sd) by broad ethnic group — truncated normal
BMI_PARAMS_BY_GROUP = {
    "White":      {"mean": 26.0, "sd": 5.5},
    "Asian":      {"mean": 24.5, "sd": 4.8},
    "Black":      {"mean": 28.5, "sd": 6.0},
    "Mixed":      {"mean": 26.5, "sd": 5.5},
    "Other":      {"mean": 25.5, "sd": 5.2},
    "Not stated": {"mean": 26.0, "sd": 5.5},
    "Not known":  {"mean": 26.0, "sd": 5.5},
}

# Source: Falconer et al. BMJ 2024; NICE NG3; NHS Maternity Statistics
# GDM prevalence by broad ethnic group (adjusted for BMI effects separately)
GDM_RATE_BY_GROUP = {
    "White": 0.04,
    "Asian": 0.11,
    "Black": 0.06,
    "Mixed": 0.05,
    "Other": 0.06,
    "Not stated": 0.05,
    "Not known": 0.05,
}

# Source: NMPA Clinical Report 2023; NHS Maternity Statistics 2022-23
# Delivery method weights by broad ethnic group
# Codes: 0=Spont vertex, 1=Spont other cephalic, 2=Low forceps,
#        3=Other forceps, 4=Ventouse, 5=Breech, 6=Breech extraction,
#        7=Elective CS, 8=Emergency CS, 9=Other
DELIVERY_METHOD_BY_GROUP = {
    "White": {
        "0": 0.590, "1": 0.016, "2": 0.033, "3": 0.033, "4": 0.082,
        "5": 0.005, "6": 0.002, "7": 0.090, "8": 0.135, "9": 0.014,
    },
    "Asian": {
        "0": 0.555, "1": 0.013, "2": 0.027, "3": 0.027, "4": 0.071,
        "5": 0.005, "6": 0.002, "7": 0.105, "8": 0.183, "9": 0.012,
    },
    # CS weights (7, 8) scaled by 0.88 on 2026-12-07: conditional adjustments pushed Black singleton
    # CS to 37.2% vs NMPA 34%; state-only simulation put 0.88 at 34.3%.
    "Black": {
        "0": 0.530, "1": 0.013, "2": 0.022, "3": 0.022, "4": 0.060,
        "5": 0.005, "6": 0.002, "7": 0.088, "8": 0.207, "9": 0.011,
    },
    "Mixed": {
        "0": 0.575, "1": 0.015, "2": 0.031, "3": 0.031, "4": 0.077,
        "5": 0.005, "6": 0.002, "7": 0.095, "8": 0.155, "9": 0.014,
    },
    "Other": {
        "0": 0.565, "1": 0.014, "2": 0.027, "3": 0.027, "4": 0.071,
        "5": 0.005, "6": 0.002, "7": 0.100, "8": 0.173, "9": 0.016,
    },
    "Not stated": {
        "0": 0.575, "1": 0.015, "2": 0.031, "3": 0.031, "4": 0.077,
        "5": 0.005, "6": 0.002, "7": 0.095, "8": 0.155, "9": 0.014,
    },
    "Not known": {
        "0": 0.575, "1": 0.015, "2": 0.031, "3": 0.031, "4": 0.077,
        "5": 0.005, "6": 0.002, "7": 0.095, "8": 0.155, "9": 0.014,
    },
}

# Source: MBRRACE-UK Perinatal Mortality Surveillance Report 2024
# Stillbirth rate per 1000 births by broad ethnic group
STILLBIRTH_RATE_BY_GROUP = {
    "White": 0.0035,
    "Asian": 0.0055,
    "Black": 0.0080,
    "Mixed": 0.0045,
    "Other": 0.0050,
    "Not stated": 0.0040,
    "Not known": 0.0040,
}

# Source: MBRRACE-UK 2024
NEONATAL_DEATH_RATE_BY_GROUP = {
    "White": 0.0010,
    "Asian": 0.0018,
    "Black": 0.0022,
    "Mixed": 0.0014,
    "Other": 0.0015,
    "Not stated": 0.0012,
    "Not known": 0.0012,
}

# Source: ONS Birth characteristics 2022; NMPA 2023
# Pre-eclampsia rate by group
PRE_ECLAMPSIA_RATE_BY_GROUP = {
    "White": 0.025,
    "Asian": 0.030,
    "Black": 0.040,
    "Mixed": 0.030,
    "Other": 0.030,
    "Not stated": 0.028,
    "Not known": 0.028,
}

# Source: NHS Maternity Statistics 2022-23; ONS
# Parity distribution (overall — conditioned on age in state builder)
PARITY_WEIGHTS = {
    0: 0.43,
    1: 0.33,
    2: 0.15,
    3: 0.06,
    4: 0.02,
    5: 0.01,
}

# Parity adjustment by age band — younger mothers more likely nulliparous
PARITY_AGE_ADJUSTMENT = {
    (15, 19): {0: 0.85, 1: 0.12, 2: 0.02, 3: 0.01, 4: 0.00, 5: 0.00},
    (20, 24): {0: 0.60, 1: 0.28, 2: 0.08, 3: 0.03, 4: 0.01, 5: 0.00},
    (25, 29): {0: 0.48, 1: 0.32, 2: 0.13, 3: 0.05, 4: 0.01, 5: 0.01},
    (30, 34): {0: 0.38, 1: 0.36, 2: 0.17, 3: 0.06, 4: 0.02, 5: 0.01},
    (35, 39): {0: 0.32, 1: 0.34, 2: 0.20, 3: 0.08, 4: 0.04, 5: 0.02},
    (40, 49): {0: 0.28, 1: 0.30, 2: 0.22, 3: 0.11, 4: 0.05, 5: 0.04},
}

# Source: NHS Maternity Statistics 2022-23 Table 2
SMOKING_WEIGHTS = {
    "current": 0.09,
    "ex": 0.06,
    "never": 0.80,
    "not_stated": 0.05,
}
