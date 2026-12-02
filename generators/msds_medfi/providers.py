"""Synthetic NHS trust provider generation with completeness profiles.

Each provider gets a correlated missingness profile drawn from beta distributions,
calibrated so the national mean matches published MSDS DQ dashboard rates.
"""

import random
from collections import namedtuple

Provider = namedtuple("Provider", [
    "org_code", "name", "site_code", "region", "size",
    "completeness",  # dict: cluster_name -> float [0, 1]
])

REGIONS = [
    "Y56", "Y58", "Y59", "Y60", "Y61", "Y62", "Y63",
]

TRUST_PREFIXES = ["R", "RX", "RW", "RT", "RV", "RA", "RB", "RC", "RD",
                   "RE", "RF", "RG", "RH", "RJ", "RK", "RL", "RM", "RN"]

# Missingness clusters: fields that correlate in provider DQ
# National completeness is the target mean across all providers
MISSINGNESS_CLUSTERS = {
    "patient_reported": {
        "national_completeness": 0.90,
        "beta_alpha": 9.0,
        "beta_beta": 1.0,
        "fields": [
            "EthnicCategoryMother", "EthnicCategoryBaby",
        ],
    },
    "booking_clinical": {
        "national_completeness": 0.92,
        "beta_alpha": 11.5,
        "beta_beta": 1.0,
        "fields": [
            "LastMenstrualPeriodDate", "EDDMethodAgreed",
            "PreviousLiveBirths", "PreviousStillBirths",
            "PreviousLossesLessThan24Weeks", "FolicAcidSupplement",
        ],
    },
    "observations": {
        "national_completeness": 0.85,
        "beta_alpha": 5.67,
        "beta_beta": 1.0,
        "fields": [],  # Applied to MSD109 observation rows
    },
    "contact_detail": {
        "national_completeness": 0.88,
        "beta_alpha": 7.33,
        "beta_beta": 1.0,
        "fields": [
            "Medium", "AttendCode", "LocCode",
        ],
    },
    "clinical_coding": {
        "national_completeness": 0.87,
        "beta_alpha": 6.69,
        "beta_beta": 1.0,
        "fields": [],  # Applied to diagnosis/procedure table rows
    },
    "baby_detail": {
        "national_completeness": 0.82,
        "beta_alpha": 4.56,
        "beta_beta": 1.0,
        "fields": [
            "BabyFirstFeedIndCode", "SkinToSkinContact1HourInd",
            "BabyFirstFeedDate", "BabyFirstFeedTime",
        ],
    },
}


def generate_providers(n, seed):
    rng = random.Random(seed)
    providers = []

    for i in range(n):
        prefix = TRUST_PREFIXES[i % len(TRUST_PREFIXES)]
        suffix = f"{i:02d}"
        org_code = f"{prefix}{suffix}"[:5]
        site_code = f"{org_code}1"[:5]
        region = REGIONS[i % len(REGIONS)]

        if i < n * 0.2:
            size = "large"
        elif i < n * 0.6:
            size = "medium"
        else:
            size = "small"

        name = f"Synthetic NHS Trust {org_code}"

        completeness = {}
        base_quality = rng.betavariate(8, 2)

        for cluster_name, cluster in MISSINGNESS_CLUSTERS.items():
            raw = rng.betavariate(cluster["beta_alpha"], cluster["beta_beta"])
            correlated = 0.6 * base_quality + 0.4 * raw
            completeness[cluster_name] = max(0.5, min(1.0, correlated))

        providers.append(Provider(
            org_code=org_code,
            name=name,
            site_code=site_code,
            region=region,
            size=size,
            completeness=completeness,
        ))

    return providers


def assign_providers(n_mothers, providers, rng):
    """Assign mothers to providers weighted by size."""
    size_weights = {"large": 3.0, "medium": 2.0, "small": 1.0}
    weights = [size_weights[p.size] for p in providers]
    total = sum(weights)
    cum = []
    s = 0.0
    for w in weights:
        s += w / total
        cum.append(s)

    assignments = []
    for _ in range(n_mothers):
        r = rng.random()
        for idx, c in enumerate(cum):
            if r <= c:
                assignments.append(providers[idx])
                break
        else:
            assignments.append(providers[-1])

    return assignments
