"""Ordered conditional sampling chain for MSDS medium-fidelity generation.

Sampling order:
  ethnicity -> age -> parity -> BMI -> plurality -> smoking -> GDM -> pre-eclampsia ->
  gestation -> presentation -> delivery_method -> onset_of_labour ->
  blood_loss -> outcome -> baby details -> dates -> contacts

Each stage conditions on previous stages to produce clinically coherent records.
"""

import math
import random
from datetime import date, datetime, timedelta

from faker import Faker

from . import config
from .distributions import (
    APGAR_1_OFFSET, APGAR_5_WEIGHTS_LIVE_PRETERM, APGAR_5_WEIGHTS_LIVE_TERM,
    BIRTH_WEIGHT_BY_GESTATION, BIRTH_WEIGHT_ETHNIC_ADJUSTMENT,
    BIRTH_WEIGHT_MULTIPLE_FACTOR, GESTATION_WEIGHTS_MULTIPLE,
    MULTIPLE_MATERNITY_RATE_BY_AGE, PRE_ECLAMPSIA_MULTIPLE_MULTIPLIER,
    TRIPLET_MAX_GESTATION_WEEKS, TRIPLET_SHARE_OF_MULTIPLE,
    TWIN_PLANNED_CS_SHARE, TWIN_PLANNED_VAGINAL_TO_CS,
    BLOOD_LOSS_PARAMS, BREASTFEEDING_WEIGHTS,
    DELIVERY_METHOD_TO_LOS_KEY, DELIVERY_METHOD_TO_ONSET_KEY,
    DISCH_REASON_WEIGHTS, GDM_EXTRA_CONTACT_WEEKS,
    GESTATION_GDM_ADJUSTMENT, GESTATION_PREECLAMPSIA_ADJUSTMENT,
    GESTATION_WEIGHTS, LOS_PARAMS, MATERNAL_DEATH_RATE,
    MEDICAL_HISTORY_CONDITIONS, FAMILY_HISTORY_CONDITIONS,
    NEONATAL_ADMISSION_RATE_BY_GESTATION, NICE_CONTACTS_MULTIP,
    NICE_CONTACTS_NULLIP, ONSET_BY_DELIVERY, PPH_THRESHOLD_ML,
    PRESENTATION_BY_GESTATION, SETTING_INTRA_WEIGHTS,
    SKIN_TO_SKIN_RATE, SNOMED_CODES,
    clamp, sample_truncated_normal, weighted_choice,
)
from .ethnicity import (
    AGE_WEIGHTS_BY_GROUP, BMI_PARAMS_BY_GROUP, DELIVERY_METHOD_BY_GROUP,
    ETHNIC_GROUP_5, ETHNICITY_WEIGHTS, GDM_RATE_BY_GROUP,
    NEONATAL_DEATH_RATE_BY_GROUP, PARITY_AGE_ADJUSTMENT,
    PRE_ECLAMPSIA_RATE_BY_GROUP, SMOKING_WEIGHTS,
    STILLBIRTH_RATE_BY_GROUP,
)
from .constraints import RANGE_BY_FIELD


def _nhs_number(rng):
    """Generate a valid 999-range NHS number with correct check digit."""
    prefix = 999
    body = rng.randint(0, 999999)
    partial = f"{prefix}{body:06d}"
    weights = [10, 9, 8, 7, 6, 5, 4, 3, 2]
    total = sum(int(d) * w for d, w in zip(partial, weights))
    remainder = total % 11
    check = 11 - remainder
    if check == 11:
        check = 0
    if check == 10:
        body = (body + 1) % 1000000
        return _nhs_number(rng)
    return f"{partial}{check}"


def _sample_age(rng, ethnic_group):
    """Sample maternal age conditional on ethnic group."""
    age_weights = AGE_WEIGHTS_BY_GROUP.get(ethnic_group, AGE_WEIGHTS_BY_GROUP["White"])
    age_band = weighted_choice(rng, age_weights)
    lo, hi = age_band
    return rng.randint(lo, hi)


def _sample_parity(rng, age):
    """Sample parity conditional on age."""
    for (lo, hi), weights in PARITY_AGE_ADJUSTMENT.items():
        if lo <= age <= hi:
            return int(weighted_choice(rng, weights))
    return int(weighted_choice(rng, PARITY_AGE_ADJUSTMENT[(30, 34)]))


def _sample_bmi(rng, ethnic_group):
    """Sample BMI conditional on ethnic group."""
    params = BMI_PARAMS_BY_GROUP.get(ethnic_group, BMI_PARAMS_BY_GROUP["White"])
    rc = RANGE_BY_FIELD["bmi"]
    bmi = sample_truncated_normal(rng, params["mean"], params["sd"], rc["min"], rc["max"])
    return round(bmi, 1)


def _bmi_category(bmi):
    if bmi < 18.5:
        return "underweight"
    elif bmi < 25.0:
        return "normal"
    elif bmi < 30.0:
        return "overweight"
    elif bmi < 35.0:
        return "obese_i"
    elif bmi < 40.0:
        return "obese_ii"
    else:
        return "obese_iii"


def _sample_gdm(rng, ethnic_group, bmi):
    """Sample GDM conditional on ethnic group and BMI."""
    base_rate = GDM_RATE_BY_GROUP.get(ethnic_group, 0.05)
    bmi_multiplier = 1.0
    if bmi >= 35:
        bmi_multiplier = 2.5
    elif bmi >= 30:
        bmi_multiplier = 1.8
    elif bmi >= 25:
        bmi_multiplier = 1.3
    rate = min(0.5, base_rate * bmi_multiplier)
    return rng.random() < rate


def _sample_plurality(rng, age):
    """Number of babies, conditional on maternal age (ONS 2022 multiple-maternity rates)."""
    rate = next(r for upper, r in MULTIPLE_MATERNITY_RATE_BY_AGE if age < upper)
    if rng.random() >= rate:
        return 1
    return 3 if rng.random() < TRIPLET_SHARE_OF_MULTIPLE else 2


def _sample_pre_eclampsia(rng, ethnic_group, bmi, parity, age, n_babies):
    """Sample pre-eclampsia conditional on ethnicity, BMI, parity, age, plurality."""
    base_rate = PRE_ECLAMPSIA_RATE_BY_GROUP.get(ethnic_group, 0.028)
    if n_babies > 1:
        base_rate *= PRE_ECLAMPSIA_MULTIPLE_MULTIPLIER
    if parity == 0:
        base_rate *= 1.5
    if bmi >= 35:
        base_rate *= 2.0
    elif bmi >= 30:
        base_rate *= 1.5
    if age >= 40:
        base_rate *= 1.5
    elif age >= 35:
        base_rate *= 1.2
    rate = min(0.3, base_rate)
    return rng.random() < rate


def _sample_gestation(rng, gdm, pre_eclampsia, n_babies):
    """Sample gestation in weeks, conditional on plurality, GDM and pre-eclampsia."""
    if n_babies == 1:
        weights = dict(GESTATION_WEIGHTS)
    else:
        weights = {w: v for w, v in GESTATION_WEIGHTS_MULTIPLE.items()
                   if n_babies == 2 or w <= TRIPLET_MAX_GESTATION_WEEKS}
    if gdm:
        for week, mult in GESTATION_GDM_ADJUSTMENT.items():
            if week in weights:
                weights[week] *= mult
    if pre_eclampsia:
        for week, mult in GESTATION_PREECLAMPSIA_ADJUSTMENT.items():
            if week in weights:
                weights[week] *= mult
    week = int(weighted_choice(rng, weights))
    days_in_week = rng.randint(0, 6)
    return week, days_in_week


def _sample_presentation(rng, gestation_weeks):
    """Sample fetal presentation conditional on gestation."""
    if gestation_weeks < 37:
        weights = PRESENTATION_BY_GESTATION["preterm"]
    else:
        weights = PRESENTATION_BY_GESTATION["term"]
    return weighted_choice(rng, weights)


def _sample_delivery_method_multiple(rng, n_babies, presentation, gestation_weeks, singleton_args):
    """Mode of birth for multiples per NICE NG137 section 1.10."""
    if n_babies >= 3:  # 1.10.7
        return "7" if gestation_weeks >= TRIPLET_MAX_GESTATION_WEEKS else "8"
    if presentation != "01":  # 1.10.3-1.10.4: first twin not cephalic
        return "7" if gestation_weeks >= 36 else "8"
    if gestation_weeks >= 32 and rng.random() < TWIN_PLANNED_CS_SHARE:
        # Planned birth is offered from 36-37 weeks (1.9.9-1.9.10); a CS before that is
        # an indicated early delivery, coded as emergency.
        return "7" if gestation_weeks >= 36 else "8"
    if rng.random() < TWIN_PLANNED_VAGINAL_TO_CS:  # 1.10.2
        return "8"
    return _sample_delivery_method(rng, *singleton_args, exclude_cs=True)


def _sample_delivery_method(rng, ethnic_group, presentation, parity,
                            previous_cs, pre_eclampsia, gestation_weeks, exclude_cs=False):
    """Sample delivery method conditional on multiple factors.

    Adjustments are applied additively to log-odds to prevent runaway
    multiplicative stacking that inflates CS rates.
    """
    base_weights = dict(
        DELIVERY_METHOD_BY_GROUP.get(ethnic_group, DELIVERY_METHOD_BY_GROUP["White"])
    )
    if exclude_cs:
        base_weights["7"] = base_weights["8"] = 0.0

    if presentation in ("02", "03"):
        base_weights["7"] *= 3.0
        base_weights["8"] *= 2.0
        base_weights["5"] *= 4.0
        base_weights["6"] *= 2.0
        base_weights["0"] *= 0.15
        base_weights["4"] *= 0.15
    elif previous_cs:
        base_weights["7"] *= 2.0
        base_weights["0"] *= 0.6
    elif parity == 0:
        base_weights["2"] *= 1.2
        base_weights["3"] *= 1.2
        base_weights["4"] *= 1.2
        base_weights["8"] *= 1.05

    if pre_eclampsia and presentation not in ("02", "03"):
        base_weights["7"] *= 1.2
        base_weights["8"] *= 1.3
        base_weights["0"] *= 0.85

    if gestation_weeks < 32:
        base_weights["7"] *= 1.3
        base_weights["8"] *= 1.3

    return weighted_choice(rng, base_weights)


def _sample_onset(rng, delivery_method):
    """Sample onset of labour conditional on delivery method."""
    onset_key = DELIVERY_METHOD_TO_ONSET_KEY.get(delivery_method, "spontaneous_vaginal")
    weights = ONSET_BY_DELIVERY[onset_key]
    return weighted_choice(rng, weights)


def _sample_blood_loss(rng, delivery_method):
    """Sample blood loss conditional on delivery method."""
    if delivery_method in ("7", "8"):
        params = BLOOD_LOSS_PARAMS["cs"]
    elif delivery_method in ("2", "3", "4"):
        params = BLOOD_LOSS_PARAMS["instrumental"]
    else:
        params = BLOOD_LOSS_PARAMS["vaginal"]
    ml = sample_truncated_normal(rng, params["mean"], params["sd"],
                                 params["min"], params["max"])
    return int(round(ml, -1))


def _sample_outcome(rng, ethnic_group, gestation_weeks, delivery_method):
    """Sample pregnancy outcome with ethnic disparity in stillbirth/neonatal death."""
    sb_rate = STILLBIRTH_RATE_BY_GROUP.get(ethnic_group, 0.004)
    nd_rate = NEONATAL_DEATH_RATE_BY_GROUP.get(ethnic_group, 0.001)

    if gestation_weeks < 28:
        sb_rate *= 10.0
        nd_rate *= 8.0
    elif gestation_weeks < 32:
        sb_rate *= 4.0
        nd_rate *= 4.0
    elif gestation_weeks < 37:
        sb_rate *= 2.0
        nd_rate *= 2.0

    sb_rate = min(0.5, sb_rate)
    nd_rate = min(0.3, nd_rate)

    r = rng.random()
    if r < sb_rate:
        return "stillbirth"
    elif r < sb_rate + nd_rate:
        return "neonatal_death"
    return "live_birth"


def _sample_baby(rng, baby_id, state):
    """Generate one baby record from mother state."""
    ethnic_group = state["ethnic_group"]
    gestation_weeks = state["gestation_weeks"]
    outcome = state["outcome"]

    sex = rng.choice(["1", "2"])

    params = BIRTH_WEIGHT_BY_GESTATION.get(gestation_weeks,
                                            BIRTH_WEIGHT_BY_GESTATION[40])
    factor = BIRTH_WEIGHT_MULTIPLE_FACTOR if state["n_babies"] > 1 else 1.0
    ethnic_adj = BIRTH_WEIGHT_ETHNIC_ADJUSTMENT.get(ethnic_group, 0)
    rc = RANGE_BY_FIELD["weight_g"]
    weight_g = int(sample_truncated_normal(
        rng, (params[0] + ethnic_adj) * factor, params[1] * factor, rc["min"], rc["max"]
    ))

    if outcome == "stillbirth":
        apgar_1 = 0
        apgar_5 = 0
    else:
        if gestation_weeks < 37:
            apgar_5 = int(weighted_choice(rng, APGAR_5_WEIGHTS_LIVE_PRETERM))
        else:
            apgar_5 = int(weighted_choice(rng, APGAR_5_WEIGHTS_LIVE_TERM))
        offset_range = APGAR_1_OFFSET.get(apgar_5, (-1, 0))
        rc = RANGE_BY_FIELD["apgar_1"]
        apgar_1 = clamp(apgar_5 + rng.randint(offset_range[0], offset_range[1]),
                        rc["min"], rc["max"])

    neonatal_admission = False
    if outcome == "live_birth":
        neo_rate = NEONATAL_ADMISSION_RATE_BY_GESTATION.get(gestation_weeks, 0.04)
        neonatal_admission = rng.random() < neo_rate

    breastfeeding = None
    skin_to_skin = None
    if outcome in ("live_birth", "neonatal_death"):
        breastfeeding = weighted_choice(rng, BREASTFEEDING_WEIGHTS)
        skin_to_skin = "Y" if rng.random() < SKIN_TO_SKIN_RATE else "N"
    else:
        breastfeeding = None
        skin_to_skin = "N"

    neonatal_death_days = None
    if outcome == "neonatal_death":
        neonatal_death_days = rng.randint(0, 27)

    head_circ = None
    if outcome != "stillbirth":
        rc = RANGE_BY_FIELD["head_circumference"]
        head_circ = round(sample_truncated_normal(
            rng, 34.5, 1.5, rc["min"], rc["max"]
        ), 1)

    return {
        "baby_id": baby_id,
        "sex": sex,
        "weight_g": weight_g,
        "apgar_1": apgar_1,
        "apgar_5": apgar_5,
        "neonatal_admission": neonatal_admission,
        "breastfeeding": breastfeeding,
        "skin_to_skin": skin_to_skin,
        "outcome": outcome,
        "neonatal_death_days": neonatal_death_days,
        "head_circ": head_circ,
    }


def _generate_contacts(rng, state):
    """Generate antenatal contact schedule per NICE NG201."""
    parity = state["parity"]
    gdm = state["gdm"]
    booking_date = state["booking_date"]
    delivery_date = state["delivery_date"]
    lmp = state["lmp"]

    if parity == 0:
        contact_weeks = list(NICE_CONTACTS_NULLIP)
    else:
        contact_weeks = list(NICE_CONTACTS_MULTIP)

    if gdm:
        for w in GDM_EXTRA_CONTACT_WEEKS:
            if w not in contact_weeks:
                contact_weeks.append(w)

    # Fetal anomaly scan appointment at 18+0 to 20+6 weeks (NICE NG201; NHS FASP).
    anomaly_week = rng.randint(18, 20)
    contact_weeks.append(anomaly_week)
    contact_weeks.sort()

    contacts = []
    for gest_week in contact_weeks:
        contact_date = lmp + timedelta(weeks=gest_week)
        contact_date += timedelta(days=rng.randint(-3, 3))

        if contact_date < booking_date:
            contact_date = booking_date + timedelta(days=rng.randint(0, 7))
        if contact_date >= delivery_date.date() if isinstance(delivery_date, datetime) else delivery_date:
            break

        contact_type = "antenatal"
        if gest_week <= 12:
            contact_type = "booking" if gest_week <= 10 else "dating_scan"
        elif gest_week == anomaly_week:
            contact_type = "anomaly_scan"

        contacts.append({
            "date": contact_date,
            "type": contact_type,
            "gest_weeks": gest_week,
        })

    return contacts


def _sample_medical_history(rng):
    """Sample medical history conditions."""
    conditions = []
    for cond_key, prev in MEDICAL_HISTORY_CONDITIONS:
        if rng.random() < prev:
            conditions.append(cond_key)
    return conditions


def _sample_family_history(rng):
    """Sample family history conditions."""
    conditions = []
    for cond_key, prev in FAMILY_HISTORY_CONDITIONS:
        if rng.random() < prev:
            conditions.append(cond_key)
    return conditions


def _sample_epidural(rng, delivery_method):
    if delivery_method in ("7", "8"):
        return rng.random() < 0.60
    elif delivery_method in ("2", "3", "4"):
        return rng.random() < 0.70
    else:
        return rng.random() < 0.30


def _sample_episiotomy(rng, delivery_method, parity):
    base = 0.08
    if delivery_method in ("2", "3", "4"):
        base = 0.40
    if parity == 0:
        base *= 1.5
    return rng.random() < min(base, 0.60)


def _sample_perineal_outcome(rng, delivery_method, episiotomy, parity):
    if episiotomy:
        return "episiotomy"
    if delivery_method in ("7", "8"):
        return "intact"
    r = rng.random()
    if parity == 0:
        if r < 0.15:
            return "intact"
        elif r < 0.45:
            return "tear_1"
        else:
            return "tear_2"
    else:
        if r < 0.35:
            return "intact"
        elif r < 0.65:
            return "tear_1"
        else:
            return "tear_2"


def _sample_social_circumstances(rng):
    emp = rng.choice(["employment_full_time", "unemployment", None, None, None])
    circs = []
    if emp:
        circs.append(emp)
    if rng.random() < 0.05:
        circs.append("housing_problem")
    if rng.random() < 0.02:
        circs.append("substance_misuse")
    if rng.random() < 0.80:
        circs.append("domestic_abuse_screen")
    return circs if circs else ["employment_full_time"]


def build_state(mother_id, provider, master_seed, force_death=False):
    """Build a complete patient state via ordered conditional sampling.

    force_death marks a deliberately included maternal death without changing any other draw.
    """
    seed_i = master_seed + mother_id
    rng = random.Random(seed_i)
    fake = Faker("en_GB")
    fake.seed_instance(seed_i)

    # --- Identity ---
    nhs_number = _nhs_number(rng)
    first_name = fake.first_name_female()
    last_name = fake.last_name()
    postcode = fake.postcode()
    gp_code = f"G{rng.randint(1000000, 9999999)}"

    # --- Ethnicity (ROOT of sampling chain) ---
    ethnicity_code = weighted_choice(rng, ETHNICITY_WEIGHTS)
    ethnic_group = ETHNIC_GROUP_5.get(ethnicity_code, "White")

    # --- Age (conditional on ethnicity) ---
    age = _sample_age(rng, ethnic_group)
    rp_start = date.fromisoformat(config.REPORTING_PERIOD_START)
    rp_end = date.fromisoformat(config.REPORTING_PERIOD_END)

    # Delivery date within reporting period
    delivery_offset = rng.randint(0, (rp_end - rp_start).days)
    delivery_date_only = rp_start + timedelta(days=delivery_offset)
    delivery_hour = rng.randint(0, 23)
    delivery_minute = rng.randint(0, 59)
    delivery_date = datetime(
        delivery_date_only.year, delivery_date_only.month,
        delivery_date_only.day, delivery_hour, delivery_minute
    )

    dob = date(delivery_date_only.year - age,
               rng.randint(1, 12),
               rng.randint(1, 28))

    # --- Parity (conditional on age) ---
    parity = _sample_parity(rng, age)
    previous_cs = parity > 0 and rng.random() < 0.25

    # --- BMI (conditional on ethnicity) ---
    bmi = _sample_bmi(rng, ethnic_group)
    bmi_cat = _bmi_category(bmi)

    # --- Height and weight (derived from BMI) ---
    height_cm = round(sample_truncated_normal(rng, 164.0, 7.0, 140.0, 190.0), 1)
    weight_kg = round(bmi * (height_cm / 100) ** 2, 1)

    # --- Plurality (conditional on age); shapes pre-eclampsia, gestation, mode of birth, weight ---
    n_babies = _sample_plurality(rng, age)

    # --- Smoking ---
    smoking_status = weighted_choice(rng, SMOKING_WEIGHTS)

    # --- GDM (conditional on ethnicity + BMI) ---
    gdm = _sample_gdm(rng, ethnic_group, bmi)

    # --- Pre-eclampsia (conditional on ethnicity, BMI, parity, age) ---
    pre_eclampsia = _sample_pre_eclampsia(rng, ethnic_group, bmi, parity, age, n_babies)

    # --- Gestation (conditional on plurality, GDM, pre-eclampsia) ---
    gestation_weeks, gestation_extra_days = _sample_gestation(rng, gdm, pre_eclampsia, n_babies)
    rc = RANGE_BY_FIELD["gestation_days"]
    gestation_days = clamp(gestation_weeks * 7 + gestation_extra_days, rc["min"], rc["max"])

    # --- Presentation (conditional on gestation) ---
    presentation = _sample_presentation(rng, gestation_weeks)

    # --- Delivery method (conditional on ethnicity, presentation, parity, etc.) ---
    singleton_args = (ethnic_group, presentation, parity, previous_cs, pre_eclampsia, gestation_weeks)
    if n_babies == 1:
        delivery_method = _sample_delivery_method(rng, *singleton_args)
    else:
        delivery_method = _sample_delivery_method_multiple(
            rng, n_babies, presentation, gestation_weeks, singleton_args)

    # --- Onset of labour (conditional on delivery method) ---
    onset = _sample_onset(rng, delivery_method)

    # --- Labour interventions ---
    epidural = _sample_epidural(rng, delivery_method)
    episiotomy = _sample_episiotomy(rng, delivery_method, parity)
    perineal_outcome = _sample_perineal_outcome(rng, delivery_method, episiotomy, parity)

    # --- Blood loss ---
    blood_loss_ml = _sample_blood_loss(rng, delivery_method)
    pph = blood_loss_ml >= PPH_THRESHOLD_ML

    # --- Outcome (conditional on ethnicity, gestation) ---
    outcome = _sample_outcome(rng, ethnic_group, gestation_weeks, delivery_method)

    # --- Maternal death ---
    maternal_death = rng.random() < MATERNAL_DEATH_RATE or force_death

    # --- Dates ---
    lmp = delivery_date_only - timedelta(days=gestation_days)
    edd = lmp + timedelta(days=280)
    booking_date = lmp + timedelta(days=rng.randint(42, 84))
    if booking_date >= delivery_date_only:
        booking_date = delivery_date_only - timedelta(days=rng.randint(7, 30))

    los_key = DELIVERY_METHOD_TO_LOS_KEY.get(delivery_method, "vaginal")
    los_params = LOS_PARAMS[los_key]
    los_days = int(round(sample_truncated_normal(
        rng, los_params["mean"], los_params["sd"],
        los_params["min"], los_params["max"]
    )))
    discharge_date = delivery_date_only + timedelta(days=los_days)

    # Admission date — typically delivery date or day before for elective CS
    if delivery_method == "7":
        admission_date = delivery_date_only - timedelta(days=rng.choice([0, 1]))
    else:
        admission_date = delivery_date_only

    # Care setting
    setting_intra = weighted_choice(rng, SETTING_INTRA_WEIGHTS)
    if delivery_method == "7" and setting_intra == "04":
        setting_intra = "01"
    if delivery_method == "8" and setting_intra == "04":
        setting_intra = "01"

    state = {
        "mother_id": mother_id,
        "nhs_number": nhs_number,
        "first_name": first_name,
        "last_name": last_name,
        "dob": dob,
        "postcode": postcode,
        "gp_code": gp_code,
        "provider": provider,
        "ethnicity_code": ethnicity_code,
        "ethnic_group": ethnic_group,
        "age": age,
        "parity": parity,
        "previous_cs": previous_cs,
        "previous_cs_count": rng.randint(1, min(parity, 3)) if previous_cs else 0,
        "bmi": bmi,
        "bmi_category": bmi_cat,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "smoking_status": smoking_status,
        "gdm": gdm,
        "pre_eclampsia": pre_eclampsia,
        "gestation_weeks": gestation_weeks,
        "gestation_days": gestation_days,
        "presentation": presentation,
        "delivery_method": delivery_method,
        "onset": onset,
        "epidural": epidural,
        "episiotomy": episiotomy,
        "perineal_outcome": perineal_outcome,
        "blood_loss_ml": blood_loss_ml,
        "pph": pph,
        "outcome": outcome,
        "maternal_death": maternal_death,
        "n_babies": n_babies,
        "booking_date": booking_date,
        "edd": edd,
        "lmp": lmp,
        "delivery_date": delivery_date,
        "admission_date": admission_date,
        "discharge_date": discharge_date,
        "setting_intra": setting_intra,
        "los_days": los_days,
        "medical_history": _sample_medical_history(rng),
        "family_history": _sample_family_history(rng),
        "social_circumstances": _sample_social_circumstances(rng),
        "rng": rng,
        "faker": fake,
    }

    # --- Babies ---
    baby_id_base = mother_id * 10
    babies = []
    for b in range(n_babies):
        baby = _sample_baby(rng, baby_id_base + b, state)
        babies.append(baby)
    state["babies"] = babies

    # --- Contacts ---
    state["antenatal_contacts"] = _generate_contacts(rng, state)

    # --- Diagnosis conditions for this pregnancy ---
    pregnancy_conditions = []
    if gdm:
        pregnancy_conditions.append("gdm")
    if pre_eclampsia:
        pregnancy_conditions.append("pre_eclampsia")
    if pph:
        pregnancy_conditions.append("pph")
    if presentation == "02":
        pregnancy_conditions.append("breech")
    if rng.random() < 0.05:
        pregnancy_conditions.append("anaemia")
    if rng.random() < 0.03:
        pregnancy_conditions.append("uti")
    state["pregnancy_conditions"] = pregnancy_conditions

    # Discharge reason
    if maternal_death:
        state["disch_reason"] = "04"
    elif outcome == "stillbirth" and n_babies == 1:
        state["disch_reason"] = "06"
    else:
        state["disch_reason"] = weighted_choice(rng, DISCH_REASON_WEIGHTS)
        if state["disch_reason"] == "04" and not maternal_death:
            state["disch_reason"] = "01"

    return state
