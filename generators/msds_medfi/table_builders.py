"""Per-table CSV row builders for all 30 MSDS tables.

Each function takes a patient state dict and returns a list of dicts
(one dict per row). Column names match TOS xml_element_name exactly.

Tables excluded: MSD601, MSD602 (anonymous self-assessment).
"""

import random  # noqa: E402

from datetime import datetime, timedelta

from . import config
from .derived_fields import (
    age_at_event, age_in_hours, baby_boilerplate_d_fields,
    boilerplate_d_fields, day_of_week, gestational_age_days,
    meridian, month_of, person_id, postcode_district,
    valid_nhs_number, valid_postcode, year_of,
)
from .distributions import (
    ADMISSION_METHOD_WEIGHTS, DELIVERY_PROC_MAP, DISCHARGE_DEST_WEIGHTS,
    DISCHARGE_METHOD_WEIGHTS, ICD10_CODES, SNOMED_CODES, UCUM_UNITS,
    weighted_choice,
)


def _fmt_date(d):
    if d is None:
        return ""
    if isinstance(d, datetime):
        return d.strftime("%Y-%m-%d")
    return d.isoformat()


def _fmt_time(d):
    if d is None:
        return ""
    if isinstance(d, datetime):
        return d.strftime("%H:%M:%S")
    return ""


def _fmt_datetime(d):
    if d is None:
        return ""
    if isinstance(d, datetime):
        return d.strftime("%Y-%m-%dT%H:%M:%S")
    return d.isoformat()


_counters = {}


def _next_id(table_id):
    _counters.setdefault(table_id, 0)
    _counters[table_id] += 1
    return _counters[table_id]


def reset_counters():
    _counters.clear()


# ---------------------------------------------------------------------------
# Clinical coding helpers
# ---------------------------------------------------------------------------

def _obs(code_key, value, ucum_key):
    """Build an observation activity dict."""
    return {
        "obs_scheme": "03", "obs_code": SNOMED_CODES[code_key],
        "obs_value": str(value), "ucum": UCUM_UNITS.get(ucum_key, ""),
    }


def _finding(code_key):
    """Build a finding activity dict."""
    return {"find_scheme": "04", "find_code": SNOMED_CODES[code_key]}


def _procedure(code_key):
    """Build a procedure activity dict."""
    return {"proc_scheme": "06", "proc_code": SNOMED_CODES[code_key]}


def _procedure_raw(snomed_code):
    """Build a procedure activity dict from a raw SNOMED code."""
    return {"proc_scheme": "06", "proc_code": snomed_code}


def _set_master_snomed(row, act):
    """Populate MasterSnomedCT* when scheme indicates SNOMED CT."""
    if act.get("obs_scheme") == "03":
        row["MasterSnomedCTObsCode"] = act.get("obs_code", "")
    if act.get("find_scheme") == "04":
        row["MasterSnomedCTFindCode"] = act.get("find_code", "")
    if act.get("proc_scheme") == "06":
        row["MasterSnomedCTProcCode"] = act.get("proc_code", "")


def _bp_at_contact(rng, state, gest_weeks):
    """Realistic BP trajectory through pregnancy."""
    base_sys = 115 + rng.gauss(0, 5)
    base_dia = 72 + rng.gauss(0, 4)
    if 14 <= gest_weeks <= 26:
        base_sys -= 5
        base_dia -= 3
    elif gest_weeks > 36:
        base_sys += 3
        base_dia += 2
    if state["pre_eclampsia"] and gest_weeks >= 28:
        base_sys += 20 + rng.gauss(0, 5)
        base_dia += 12 + rng.gauss(0, 3)
    return max(80, min(200, int(round(base_sys)))), max(50, min(130, int(round(base_dia))))


def _weight_at_contact(rng, state, gest_weeks):
    """Weight gain ~11-16kg over pregnancy, mostly T2/T3."""
    booking_weight = state["weight_kg"]
    weeks_since_booking = max(0, gest_weeks - 10)
    gain = weeks_since_booking * 0.4 * (0.8 + 0.4 * rng.random())
    return round(booking_weight + gain, 1)


def _antenatal_activities(state, contact):
    """Generate coded clinical entries for one antenatal contact."""
    s = state
    rng = s["rng"]
    gw = contact["gest_weeks"]
    acts = []

    sys_bp, dia_bp = _bp_at_contact(rng, s, gw)
    acts.append(_obs("bp_systolic", sys_bp, "bp"))
    acts.append(_obs("bp_diastolic", dia_bp, "bp"))

    weight = _weight_at_contact(rng, s, gw)
    acts.append(_obs("weight_obs", weight, "weight"))

    if gw >= 24:
        fh = round(gw + rng.gauss(0, 2))
        acts.append(_obs("fundal_height", max(16, fh), "fundal_height"))

    if gw >= 12:
        fhr = rng.randint(110, 160)
        acts.append(_obs("fetal_heart_rate", fhr, "heart_rate"))

    if contact["type"] == "booking" or (gw % 12 < 4 and rng.random() < 0.4):
        smoking = s["smoking_status"]
        if smoking == "never":
            acts.append(_finding("non_smoker_finding"))
        elif smoking == "current":
            acts.append(_finding("smoker_finding"))
        else:
            acts.append(_finding("ex_smoker_finding"))

    if contact["type"] == "dating_scan" or (10 <= gw <= 14 and rng.random() < 0.3):
        acts.append(_procedure("dating_scan"))

    if 18 <= gw <= 22 and rng.random() < 0.5:
        acts.append(_procedure("anomaly_scan"))

    if 26 <= gw <= 30 and s["gdm"] and rng.random() < 0.5:
        acts.append(_procedure("gtt"))

    return acts


def build_msd000(states):
    """MSD000 Header — one row per submission batch."""
    row = {
        "Version": config.TOS_VERSION,
        "OrgIDProvider": states[0]["provider"].org_code if states else "RSYNTH",
        "OrgIDSubmit": states[0]["provider"].org_code if states else "RSYNTH",
        "PrimSystemInUse": "SYNTH01",
        "RPStartDate": config.REPORTING_PERIOD_START,
        "RPEndDate": config.REPORTING_PERIOD_END,
        "FileCreationDate": "2025-04-15",
        "FileCreationTime": "09:00:00",
    }
    bp = {
        "MSD000_ID": "1",
        "OrgCodeProvider": row["OrgIDProvider"],
        "RecordNumber": "1",
        "UniqSubmissionID": config.SUBMISSION_ID,
        "Effective_From": config.EFFECTIVE_FROM,
        "RPStartDate": config.REPORTING_PERIOD_START,
        "RPEndDate": config.REPORTING_PERIOD_END,
    }
    row.update(bp)

    for tid in ["MSD001", "MSD002", "MSD003", "MSD004", "MSD101", "MSD102",
                "MSD103", "MSD104", "MSD105", "MSD106", "MSD107", "MSD108",
                "MSD109", "MSD201", "MSD202", "MSD203", "MSD301", "MSD302",
                "MSD401", "MSD402", "MSD403", "MSD404", "MSD405", "MSD406",
                "MSD501", "MSD502", "MSD503", "MSD504", "MSD901"]:
        row[f"RowCount{tid}"] = ""
    return [row]


def build_msd001(state):
    """MSD001 Mother's Demographics."""
    s = state
    row_id = _next_id("MSD001")
    bp = boilerplate_d_fields("MSD001", row_id, s)

    death_date = None
    death_time = None
    if s["maternal_death"]:
        death_date = s["delivery_date"] + timedelta(days=s["rng"].randint(0, 7))
        death_time = death_date

    row = {
        "LPIDMother": f"LP{s['mother_id']:08d}",
        "OrgIDLPID": s["provider"].org_code,
        "PersonBirthDateMother": _fmt_date(s["dob"]),
        "OrgIDResidenceResp": s["provider"].region,
        "NHSNumberMother": s["nhs_number"],
        "NHSNumberStatusMother": "01",
        "Postcode": s["postcode"],
        "EthnicCategoryMother": s["ethnicity_code"],
        "PersonDeathDateMother": _fmt_date(death_date),
        "PersonDeathTimeMother": _fmt_time(death_time),
    }
    row.update(bp)

    row["ValidNHSNoFlagMother"] = valid_nhs_number(s["nhs_number"])
    row["ValidPostcodeFlag"] = valid_postcode(s["postcode"])
    row["PostcodeDistrictMother"] = postcode_district(s["postcode"]) or ""
    row["AgeRPEndDate"] = age_at_event(s["dob"], config.REPORTING_PERIOD_END) or ""

    row["LSOAMother2011"] = ""
    row["LAD_UAMother"] = ""
    row["CCGResidenceMother"] = ""
    row["CountyMother"] = ""
    row["ElectoralWardMother"] = ""
    row["Rank_IMD_Decile_2015"] = ""
    row["DefaultPostcode"] = ""
    row["OrgIDSubICBLocResidence"] = ""
    row["OrgIDICBRes"] = ""

    if death_date:
        row["AgeAtDeathMother"] = age_at_event(s["dob"], death_date) or ""
        row["YearOfDeathMother"] = year_of(death_date) or ""
        row["MonthOfDeathMother"] = month_of(death_date) or ""
        row["DayOfWeekOfDeathMother"] = day_of_week(death_date) or ""
        row["MeridianOfDeathMother"] = meridian(death_time) or ""
    else:
        row["AgeAtDeathMother"] = ""
        row["YearOfDeathMother"] = ""
        row["MonthOfDeathMother"] = ""
        row["DayOfWeekOfDeathMother"] = ""
        row["MeridianOfDeathMother"] = ""

    return [row]


def build_msd002(state):
    """MSD002 GP Practice Registration."""
    s = state
    row_id = _next_id("MSD002")
    bp = boilerplate_d_fields("MSD002", row_id, s)

    row = {
        "LPIDMother": f"LP{s['mother_id']:08d}",
        "OrgCodeGMPMother": s["gp_code"],
        "StartDateGMPReg": _fmt_date(s["dob"] + timedelta(days=30)),
        "EndDateGMPReg": "",
        "OrgIDGPPrac": s["provider"].org_code,
    }
    row.update(bp)

    row["OrgIDCCGGPPractice"] = ""
    row["OrgIDSubICBLocGPPractice"] = ""
    row["OrgIDICBGPPractice"] = ""
    return [row]


def build_msd003(state):
    """MSD003 Social and Personal Circumstances — one row per circumstance."""
    s = state
    rows = []
    for circ_key in s["social_circumstances"]:
        row_id = _next_id("MSD003")
        bp = boilerplate_d_fields("MSD003", row_id, s)
        row = {
            "LPIDMother": f"LP{s['mother_id']:08d}",
            "SocPerSNOMED": SNOMED_CODES.get(circ_key, ""),
            "SocPerDate": _fmt_date(s["booking_date"]),
        }
        row.update(bp)
        rows.append(row)
    return rows


def build_msd004(state):
    """MSD004 Overseas Visitor Charging Category — rare, ~1%."""
    s = state
    if s["rng"].random() > 0.01:
        return []

    row_id = _next_id("MSD004")
    bp = boilerplate_d_fields("MSD004", row_id, s)

    row = {
        "LPIDMother": f"LP{s['mother_id']:08d}",
        "OvsVisChCat": s["rng"].choice(["A", "B", "C", "D", "E", "F", "P", "9"]),
        "OvsVisChCatAppDate": _fmt_date(s["booking_date"]),
    }
    row.update(bp)
    return [row]


def build_msd101(state):
    """MSD101 Pregnancy and Booking Details."""
    s = state
    row_id = _next_id("MSD101")
    bp = boilerplate_d_fields("MSD101", row_id, s)

    row = {
        "PregnancyID": f"PG{s['mother_id']:08d}",
        "LPIDMother": f"LP{s['mother_id']:08d}",
        "OrgIDComm": s["provider"].region,
        "AntenatalAppDate": _fmt_date(s["booking_date"]),
        "PregFirstConDate": _fmt_date(s["booking_date"] - timedelta(days=s["rng"].randint(0, 14))),
        "EDDAgreed": _fmt_date(s["edd"]),
        "OrgSiteIDBooking": s["provider"].site_code,
        "EDDMethodAgreed": s["rng"].choice(["01", "02", "03"]),
        "SourceRefMat": s["rng"].choice(["01", "02", "03", "04", "05"]),
        "OrgIDProvOrigin": s["provider"].org_code,
        "OrgIDRecv": s["provider"].org_code,
        "ReasonLateBooking": "" if (s["booking_date"] - s["lmp"]).days <= 84 else "01",
        "PregFirstContactCareProfType": s["rng"].choice(["01", "02", "03"]),
        "LastMenstrualPeriodDate": _fmt_date(s["lmp"]),
        "DisabilityIndMother": s["rng"].choice(["Y", "N", "N", "N", "N"]),
        "LangCode": "",
        "MHPredictionDetectionIndMother": s["rng"].choice(["Y", "N", "N", "N"]),
        "ComplexSocialFactorsInd": s["rng"].choice(["Y", "N", "N", "N", "N", "N"]),
        "EmploymentStatusMother": s["rng"].choice(["01", "02", "03", "04", "05", "06"]),
        "SupportStatusIndMother": s["rng"].choice(["Y", "N", "Z"]),
        "EmploymentStatusPartner": s["rng"].choice(["01", "02", "03", "04", "ZZ"]),
        "PreviousCaesareanSections": str(s["previous_cs_count"]),
        "PreviousLiveBirths": str(max(0, s["parity"] - s["previous_cs_count"])),
        "PreviousStillBirths": str(s["rng"].choice([0, 0, 0, 0, 0, 0, 0, 0, 0, 1])),
        "PreviousLossesLessThan24Weeks": str(s["rng"].choice([0, 0, 0, 0, 0, 0, 1, 1, 2])),
        "FolicAcidSupplement": s["rng"].choice(["01", "02", "03"]),
        "DischargeDateMatService": _fmt_date(s["discharge_date"]),
        "DischReason": s["disch_reason"],
    }
    row.update(bp)

    row["AgeAtBookingMother"] = age_at_event(s["dob"], s["booking_date"]) or ""
    row["GestAgeBooking"] = gestational_age_days(s["lmp"], s["booking_date"]) or ""

    row["LeadAnteProvider"] = ""
    row["AntePathLevel"] = ""
    row["AlcoholUnitsBooking"] = ""
    row["CigarettesPerDayBand"] = ""
    row["AlcoholUnitsPerWeekBand"] = ""

    row["OrgCodeAPLC"] = ""
    row["SmokingStatusBooking"] = ""
    row["SmokingStatusDelivery"] = ""
    row["SmokingStatusDischarge"] = ""
    row["PersonBMIBooking"] = ""
    row["PersonBMIBand"] = ""
    row["OrgIDAntPathSubICBLoc"] = ""
    row["OrgIDAntPathICB"] = ""

    return [row]


def build_msd102(state):
    """MSD102 Maternity Care Plan."""
    s = state
    row_id = _next_id("MSD102")
    bp = boilerplate_d_fields("MSD102", row_id, s)

    setting = "01" if s["setting_intra"] in ("01", "02") else s["rng"].choice(["01", "02", "03", "04"])

    row = {
        "PregnancyID": f"PG{s['mother_id']:08d}",
        "CarePlanDate": _fmt_date(s["booking_date"]),
        "CarePlanType": s["rng"].choice(["05", "06", "07"]),
        "MatPersCarePlanInd": s["rng"].choice(["Y", "N"]),
        "ContCarePathInd": s["rng"].choice(["Y", "N"]),
        "CareProfLID": f"STAFF{s['rng'].randint(1, 100):04d}",
        "TeamLocalID": f"TEAM{s['rng'].randint(1, 20):03d}",
        "OrgSiteIDPlannedDelivery": s["provider"].site_code,
        "PlannedDeliverySetting": setting,
        "ReasonChangeDelSettingAnt": "98",
    }
    row.update(bp)
    return [row]


def build_msd103(state):
    """MSD103 Dating Scan Procedure — ~90% have one."""
    s = state
    if s["rng"].random() > 0.90:
        return []

    row_id = _next_id("MSD103")
    bp = boilerplate_d_fields("MSD103", row_id, s)

    scan_date = s["lmp"] + timedelta(weeks=12, days=s["rng"].randint(-7, 7))
    del_date = s["delivery_date"].date() if isinstance(s["delivery_date"], datetime) else s["delivery_date"]
    if scan_date > del_date:
        scan_date = s["booking_date"] + timedelta(days=7)

    offer_date = scan_date - timedelta(days=s["rng"].randint(7, 28))

    row = {
        "PregnancyID": f"PG{s['mother_id']:08d}",
        "ActivityOfferDateUltrasound": _fmt_date(offer_date),
        "OfferStatusDatingUltrasound": "01",
        "ProcedureDateDatingUltrasound": _fmt_date(scan_date),
        "GestationDatingUltrasound": str(gestational_age_days(s["lmp"], scan_date) or ""),
        "NoFetusesDatingUltrasound": str(s["n_babies"]),
        "LocalFetalID": f"FT{s['mother_id']:08d}0",
        "FetalOrder": "1",
        "AbnormalityDatingUltrasound": s["rng"].choice(["Y", "N", "N", "N", "N", "N", "N", "N"]),
        "OrgIDDatingUltrasound": s["provider"].org_code,
    }
    row.update(bp)

    row["GestAgeDatingScan"] = gestational_age_days(s["lmp"], scan_date) or ""
    return [row]


def build_msd104(state):
    """MSD104 Coded Scored Assessment (Pregnancy) — PHQ-9, GAD-7, Whooley."""
    s = state
    rows = []
    assessments = [
        (SNOMED_CODES["phq9"], s["rng"].randint(0, 27)),
        (SNOMED_CODES["gad7"], s["rng"].randint(0, 21)),
    ]
    if s["rng"].random() < 0.7:
        assessments.append((SNOMED_CODES["whooley_q1"], s["rng"].choice([0, 1])))

    for snomed, score in assessments:
        row_id = _next_id("MSD104")
        bp = boilerplate_d_fields("MSD104", row_id, s)
        row = {
            "PregnancyID": f"PG{s['mother_id']:08d}",
            "ToolTypeSNOMED": snomed,
            "Score": str(score),
            "CompDate": _fmt_date(s["booking_date"]),
        }
        row.update(bp)
        rows.append(row)
    return rows


def _build_diagnosis_rows(state, table_id, conditions, is_provisional=True):
    """Shared builder for MSD105/106 diagnosis tables."""
    s = state
    rows = []
    for cond_key in conditions:
        row_id = _next_id(table_id)
        bp = boilerplate_d_fields(table_id, row_id, s)

        snomed = SNOMED_CODES.get(cond_key, "")
        icd10 = ICD10_CODES.get(cond_key, "")

        diag_date = _fmt_date(s["booking_date"] + timedelta(days=s["rng"].randint(0, 60)))

        if is_provisional:
            row = {
                "PregnancyID": f"PG{s['mother_id']:08d}",
                "ProvDiag": snomed,
                "DiagScheme": "06",
                "ProvDiagDate": diag_date,
                "LocalFetalID": f"FT{s['mother_id']:08d}0",
                "FetalOrder": "1",
            }
        else:
            row = {
                "PregnancyID": f"PG{s['mother_id']:08d}",
                "Diag": snomed,
                "DiagScheme": "06",
                "DiagDate": diag_date,
                "ComplicatingDiagInd": "Y",
                "LocalFetalID": f"FT{s['mother_id']:08d}0",
                "FetalOrder": "1",
            }
        row.update(bp)

        for null_field in ["MasterSnomedCTDiagCode", "MapICD10Code",
                           "MasterICD10DiagCode", "MapSnomedCTCode",
                           "MasterOPCS4ProcCode", "MapOPCS4ProcCode"]:
            row[null_field] = ""

        rows.append(row)
    return rows


def build_msd105(state):
    """MSD105 Provisional Diagnosis (Pregnancy)."""
    return _build_diagnosis_rows(state, "MSD105", state["pregnancy_conditions"], True)


def build_msd106(state):
    """MSD106 Diagnosis (Pregnancy)."""
    return _build_diagnosis_rows(state, "MSD106", state["pregnancy_conditions"], False)


def build_msd107(state):
    """MSD107 Medical History (Previous Diagnosis)."""
    s = state
    rows = []
    for cond_key in s["medical_history"]:
        row_id = _next_id("MSD107")
        bp = boilerplate_d_fields("MSD107", row_id, s)
        row = {
            "PregnancyID": f"PG{s['mother_id']:08d}",
            "PrevDiag": SNOMED_CODES.get(cond_key, ""),
            "DiagScheme": "06",
            "DiagDate": _fmt_date(s["booking_date"] - timedelta(days=s["rng"].randint(30, 3650))),
        }
        row.update(bp)
        for null_field in ["MasterSnomedCTDiagCode", "MapICD10Code",
                           "MasterICD10DiagCode", "MapSnomedCTCode",
                           "MasterOPCS4ProcCode", "MapOPCS4ProcCode"]:
            row[null_field] = ""
        rows.append(row)
    return rows


def build_msd108(state):
    """MSD108 Family History at Booking."""
    s = state
    rows = []
    for cond_key in s["family_history"]:
        row_id = _next_id("MSD108")
        bp = boilerplate_d_fields("MSD108", row_id, s)
        row = {
            "PregnancyID": f"PG{s['mother_id']:08d}",
            "Situation": SNOMED_CODES.get(cond_key, ""),
            "SituationScheme": "04",
        }
        row.update(bp)
        row["MasterSnomedCTSitCode"] = SNOMED_CODES.get(cond_key, "")
        for null_field in ["MapICD10SitCode", "MasterICD10SitCode",
                           "MapSnomedCTSitCode", "MasterOPCS4SitCode",
                           "MapOPCS4SitCode"]:
            row[null_field] = ""
        rows.append(row)
    return rows


def build_msd109(state):
    """MSD109 Finding and Observation (Mother) — booking observations + findings."""
    s = state
    rows = []
    obs_date = _fmt_date(s["booking_date"])

    sys_bp, dia_bp = _bp_at_contact(s["rng"], s, 10)
    observations = [
        ("bmi_obs", str(s["bmi"]), "bmi"),
        ("weight_obs", str(s["weight_kg"]), "weight"),
        ("height_obs", str(s["height_cm"]), "height"),
        ("bp_systolic", str(sys_bp), "bp"),
        ("bp_diastolic", str(dia_bp), "bp"),
        ("smoking_obs",
         SNOMED_CODES["non_smoker_finding"] if s["smoking_status"] == "never"
         else SNOMED_CODES["smoker_finding"], ""),
    ]

    for code_key, value, ucum_key in observations:
        row_id = _next_id("MSD109")
        bp = boilerplate_d_fields("MSD109", row_id, s)
        act = _obs(code_key, value, ucum_key)
        row = {
            "PregnancyID": f"PG{s['mother_id']:08d}",
            "LocalFetalID": f"FT{s['mother_id']:08d}0",
            "FetalOrder": "1",
            "FindingDate": "",
            "FindingScheme": "",
            "FindingCode": "",
            "ObsDate": obs_date,
            "ObsScheme": act["obs_scheme"],
            "ObsCode": act["obs_code"],
            "ObsValue": act["obs_value"],
            "UCUMUnit": act.get("ucum", ""),
        }
        row.update(bp)
        for null_field in ["MasterSnomedCTObsCode", "MapICD10ObsCode",
                           "MasterICD10ObsCode", "MapSnomedCTObsCode",
                           "MasterSnomedCTFindCode", "MapICD10FindCode",
                           "MasterICD10FindCode", "MapSnomedCTFindCode"]:
            row[null_field] = ""
        _set_master_snomed(row, act)
        row["GestAgeCContactDate"] = gestational_age_days(s["lmp"], s["booking_date"]) or ""
        rows.append(row)

    findings = []
    if s["pre_eclampsia"]:
        findings.append("pre_eclampsia")
    if s["gdm"]:
        findings.append("gdm")

    for cond_key in findings:
        row_id = _next_id("MSD109")
        bp = boilerplate_d_fields("MSD109", row_id, s)
        act = _finding(cond_key)
        find_date = _fmt_date(s["booking_date"] + timedelta(days=s["rng"].randint(14, 120)))
        row = {
            "PregnancyID": f"PG{s['mother_id']:08d}",
            "LocalFetalID": f"FT{s['mother_id']:08d}0",
            "FetalOrder": "1",
            "FindingDate": find_date,
            "FindingScheme": act["find_scheme"],
            "FindingCode": act["find_code"],
            "ObsDate": "",
            "ObsScheme": "",
            "ObsCode": "",
            "ObsValue": "",
            "UCUMUnit": "",
        }
        row.update(bp)
        for null_field in ["MasterSnomedCTObsCode", "MapICD10ObsCode",
                           "MasterICD10ObsCode", "MapSnomedCTObsCode",
                           "MasterSnomedCTFindCode", "MapICD10FindCode",
                           "MasterICD10FindCode", "MapSnomedCTFindCode"]:
            row[null_field] = ""
        _set_master_snomed(row, act)
        row["GestAgeCContactDate"] = ""
        rows.append(row)

    return rows


def build_msd201(state):
    """MSD201 Care Contact (Pregnancy) — antenatal contacts per NICE NG201."""
    s = state
    rows = []
    for i, contact in enumerate(s["antenatal_contacts"]):
        row_id = _next_id("MSD201")
        bp = boilerplate_d_fields("MSD201", row_id, s)

        row = {
            "CareConID": f"CC{s['mother_id']:08d}{i:03d}",
            "PregnancyID": f"PG{s['mother_id']:08d}",
            "CContactDate": _fmt_date(contact["date"]),
            "CContactTime": f"{s['rng'].randint(8, 17):02d}:{s['rng'].randint(0, 59):02d}:00",
            "OrgIDComm": s["provider"].region,
            "AdminCatCode": "01",
            "ContactDuration": str(s["rng"].randint(15, 60)),
            "ConsultType": "01",
            "CCSubject": "01",
            "Medium": s["rng"].choice(["01", "01", "01", "02"]),
            "LocCode": s["rng"].choice(["E01015", "E01030", "E01040"]),
            "OrgSiteIDOfTreat": s["provider"].site_code,
            "GPTherapyInd": "N",
            "AttendCode": s["rng"].choice(["5", "5", "5", "6"]),
            "CancelDate": "",
            "CancelReason": "",
            "ReplApptOffDate": "",
            "ReplApptDate": "",
        }
        row.update(bp)

        row["GestAgeCContactDate"] = gestational_age_days(s["lmp"], contact["date"]) or ""
        row["DerivedBMI"] = ""

        rows.append(row)

    return rows


def build_msd202(state):
    """MSD202 Care Activity (Pregnancy) — multiple coded entries per contact."""
    s = state
    rows = []
    staff = f"STAFF{s['rng'].randint(1, 100):04d}"
    team = f"TEAM{s['rng'].randint(1, 20):03d}"

    for i, contact in enumerate(s["antenatal_contacts"]):
        activities = _antenatal_activities(s, contact)
        con_id = f"CC{s['mother_id']:08d}{i:03d}"

        for act in activities:
            row_id = _next_id("MSD202")
            bp = boilerplate_d_fields("MSD202", row_id, s)

            row = {
                "CareActIDMother": f"CA{s['mother_id']:08d}{row_id:05d}",
                "CareConID": con_id,
                "CareProfLID": staff,
                "TeamLocalID": team,
                "ActivityDuration": str(s["rng"].randint(5, 15)),
                "LocalFetalID": f"FT{s['mother_id']:08d}0",
                "FetalOrder": "1",
                "ProcedureScheme": act.get("proc_scheme", ""),
                "ProcedureCode": act.get("proc_code", ""),
                "FindingScheme": act.get("find_scheme", ""),
                "FindingCode": act.get("find_code", ""),
                "ObsScheme": act.get("obs_scheme", ""),
                "ObsCode": act.get("obs_code", ""),
                "ObsValue": act.get("obs_value", ""),
                "UCUMUnit": act.get("ucum", ""),
            }
            row.update(bp)

            for null_field in ["MasterSnomedCTProcCode", "MapICD10ProcCode",
                               "MasterICD10ProcCode", "MapSnomedCTProcCode",
                               "MasterOPCS4ProcCode", "MapOPCS4ProcCode",
                               "MasterSnomedCTFindCode", "MapICD10FindCode",
                               "MasterICD10FindCode", "MapSnomedCTFindCode",
                               "MasterSnomedCTObsCode", "MapICD10ObsCode",
                               "MasterICD10ObsCode", "MapSnomedCTObsCode",
                               "SmokingStatusContact"]:
                row[null_field] = ""
            _set_master_snomed(row, act)
            rows.append(row)

    return rows


def build_msd203(state):
    """MSD203 Coded Scored Assessment (Contact)."""
    s = state
    rows = []
    contact_count = len(s["antenatal_contacts"])
    if contact_count == 0:
        return rows

    for ci in range(min(2, contact_count)):
        if s["rng"].random() < 0.3:
            continue
        row_id = _next_id("MSD203")
        bp = boilerplate_d_fields("MSD203", row_id, s)
        row = {
            "CareActIDMother": f"CA{s['mother_id']:08d}{ci:03d}",
            "ToolTypeSNOMED": SNOMED_CODES["phq9"],
            "Score": str(s["rng"].randint(0, 15)),
        }
        row.update(bp)
        rows.append(row)
    return rows


def build_msd301(state):
    """MSD301 Labour and Delivery — THE KEY TABLE for CS analysis."""
    s = state
    row_id = _next_id("MSD301")
    bp = boilerplate_d_fields("MSD301", row_id, s)

    del_date = s["delivery_date"]
    onset_date = del_date - timedelta(hours=s["rng"].randint(0, 24)) if s["onset"] != "2" else del_date

    cs_date = _fmt_date(del_date) if s["delivery_method"] in ("7", "8") else ""
    cs_time = _fmt_time(del_date) if s["delivery_method"] in ("7", "8") else ""

    decision_date = ""
    decision_time = ""
    if s["delivery_method"] == "7":
        decision_dt = del_date - timedelta(days=s["rng"].randint(1, 14))
        decision_date = _fmt_date(decision_dt)
        decision_time = _fmt_time(decision_dt)
    elif s["delivery_method"] == "8":
        decision_dt = del_date - timedelta(hours=s["rng"].randint(0, 6))
        decision_date = _fmt_date(decision_dt)
        decision_time = _fmt_time(decision_dt)

    setting_change = "98"
    if s["setting_intra"] in ("02", "03", "04"):
        if s["delivery_method"] in ("7", "8"):
            setting_change = s["rng"].choice(["03", "04"])

    disch_meth = "1"
    if s["maternal_death"]:
        disch_meth = "4"
    elif s["outcome"] == "stillbirth" and s["n_babies"] == 1:
        disch_meth = "5"

    row = {
        "LabourDeliveryID": f"LD{s['mother_id']:08d}",
        "PregnancyID": f"PG{s['mother_id']:08d}",
        "OrgSiteIDIntra": s["provider"].site_code if s["setting_intra"] != "04" else "ZZ201",
        "SettingIntraCare": s["setting_intra"],
        "ReasonChangeDelSettingLab": setting_change,
        "LabourOnsetMethod": s["onset"],
        "LabourOnsetDate": _fmt_date(onset_date),
        "LabourOnsetTime": _fmt_time(onset_date),
        "CaesareanDate": cs_date,
        "CaesareanTime": cs_time,
        "StartDateMotherDeliveryHospProvSpell": _fmt_date(s["admission_date"]),
        "StartTimeMotherDeliveryHospProvSpell": _fmt_time(datetime(
            s["admission_date"].year, s["admission_date"].month,
            s["admission_date"].day, s["rng"].randint(0, 23), s["rng"].randint(0, 59)
        )),
        "DecisionToDeliverDate": decision_date,
        "DecisionToDeliverTime": decision_time,
        "AdmMethCodeMothDelHospProvSpell": weighted_choice(s["rng"], ADMISSION_METHOD_WEIGHTS),
        "DischargeDateMotherHosp": _fmt_date(s["discharge_date"]),
        "DischargeTimeMotherHosp": f"{s['rng'].randint(10, 18):02d}:{s['rng'].randint(0, 59):02d}:00",
        "DischMethCodeMothPostDelHospProvSpell": disch_meth,
        "DischDestCodeMothPostDelHospProvSpell": weighted_choice(s["rng"], DISCHARGE_DEST_WEIGHTS),
        "OrgIDPostnatalPathLeadProvider": s["provider"].org_code,
    }
    row.update(bp)

    row["AgeAtLabourMother"] = age_at_event(s["dob"], del_date) or ""
    row["BirthsPerLabandDel"] = str(s["n_babies"])
    row["LeadPostProvider"] = ""
    row["PostPathLevel"] = ""

    row["OrgCodePPLC"] = ""
    row["RobsonGroup"] = ""
    row["OrgIDPostPathSubICBLoc"] = ""
    row["OrgIDPostPathICB"] = ""

    return [row]


def _labour_activities(state):
    """Generate coded clinical entries for labour/delivery."""
    s = state
    rng = s["rng"]
    acts = []

    del_proc = DELIVERY_PROC_MAP.get(s["delivery_method"])
    if del_proc:
        acts.append(_procedure_raw(del_proc))

    if s["epidural"]:
        acts.append(_procedure("epidural"))
    elif s["delivery_method"] in ("7", "8"):
        acts.append(_procedure("spinal"))

    if s["episiotomy"]:
        acts.append(_procedure("episiotomy_proc"))

    if s["onset"] == "1":
        acts.append(_procedure("induction"))
        if rng.random() < 0.40:
            acts.append(_procedure("arm_procedure"))

    if rng.random() < 0.30 and s["delivery_method"] not in ("7",):
        acts.append(_procedure("oxytocin"))

    acts.append(_procedure("third_stage_mgmt"))

    acts.append(_obs("blood_loss_obs", s["blood_loss_ml"], "blood_loss"))

    if s["delivery_method"] not in ("7", "8"):
        po = s["perineal_outcome"]
        if po == "tear_1":
            acts.append(_finding("perineal_tear_1"))
        elif po == "tear_2":
            acts.append(_finding("perineal_tear_2"))
        elif po == "intact":
            acts.append(_finding("intact_perineum"))

    return acts


def build_msd302(state):
    """MSD302 Care Activity (Labour and Delivery) — coded clinical entries."""
    s = state
    rows = []
    activities = _labour_activities(s)
    staff = f"STAFF{s['rng'].randint(1, 100):04d}"
    team = f"TEAM{s['rng'].randint(1, 20):03d}"

    for act in activities:
        row_id = _next_id("MSD302")
        bp = boilerplate_d_fields("MSD302", row_id, s)

        row = {
            "LabourDeliveryID": f"LD{s['mother_id']:08d}",
            "ClinInterDateMother": _fmt_date(s["delivery_date"]),
            "ClinInterTimeMother": _fmt_time(s["delivery_date"]),
            "ActivityDuration": str(s["rng"].randint(10, 120)),
            "CareProfLID": staff,
            "TeamLocalID": team,
            "LocalFetalID": f"FT{s['mother_id']:08d}0",
            "FetalOrder": "1",
            "MatCritInd": "N",
            "ProcedureScheme": act.get("proc_scheme", ""),
            "ProcedureCode": act.get("proc_code", ""),
            "FindingScheme": act.get("find_scheme", ""),
            "FindingCode": act.get("find_code", ""),
            "ObsScheme": act.get("obs_scheme", ""),
            "ObsCode": act.get("obs_code", ""),
            "ObsValue": act.get("obs_value", ""),
            "UCUMUnit": act.get("ucum", ""),
        }
        row.update(bp)

        for null_field in [
            "MasterSnomedCTProcCode", "MapICD10ProcCode",
            "MasterICD10ProcCode", "MapSnomedCTProcCode",
            "MasterOPCS4ProcCode", "MapOPCS4ProcCode",
            "MasterSnomedCTFindCode", "MapICD10FindCode",
            "MasterICD10FindCode", "MapSnomedCTFindCode",
            "MasterSnomedCTObsCode", "MapICD10ObsCode",
            "MasterICD10ObsCode", "MapSnomedCTObsCode",
            "Episiotomy", "LabourAnaesthesiaType",
            "LabourInductionMethod", "MCIType",
            "AROM", "OxytocinAdministeredInd",
            "PostpartumBloodLoss",
        ]:
            row[null_field] = ""
        _set_master_snomed(row, act)
        rows.append(row)

    return rows


def build_msd401(state):
    """MSD401 Baby's Demographics and Birth Details — weight, Apgar, outcome."""
    s = state
    rows = []

    for birth_order, baby in enumerate(s["babies"], 1):
        row_id = _next_id("MSD401")
        bp = baby_boilerplate_d_fields("MSD401", row_id, s, baby)

        baby_nhs = f"999{baby['baby_id']:07d}"[:10]
        del_date = s["delivery_date"]

        death_date = None
        death_time = None
        if baby["outcome"] == "stillbirth":
            death_date = del_date
            death_time = del_date
        elif baby["outcome"] == "neonatal_death" and baby["neonatal_death_days"] is not None:
            death_date = del_date + timedelta(days=baby["neonatal_death_days"])
            death_time = death_date

        outcome_code = "01"
        if baby["outcome"] == "stillbirth":
            outcome_code = s["rng"].choice(["02", "03", "04"])

        delivery_site = s["provider"].site_code
        if s["setting_intra"] == "04":
            delivery_site = "ZZ201"

        baby_discharge = s["discharge_date"]
        if baby["neonatal_admission"]:
            baby_discharge = s["discharge_date"] + timedelta(days=s["rng"].randint(1, 14))

        row = {
            "LPIDBaby": f"LB{baby['baby_id']:08d}",
            "LabourDeliveryID": f"LD{s['mother_id']:08d}",
            "OrgIDLocalPatientIdBaby": s["provider"].org_code,
            "PersonBirthDateBaby": _fmt_date(del_date),
            "PersonBirthTimeBaby": _fmt_time(del_date),
            "PregOutcome": outcome_code,
            "PersonPhenSex": baby["sex"],
            "EthnicCategoryBaby": s["ethnicity_code"],
            "NHSNumberBaby": baby_nhs,
            "NHSNumberStatusBaby": "01",
            "LocalFetalID": f"FT{baby['baby_id']:08d}",
            "BirthOrderMaternitySUS": str(birth_order),
            "PersonDeathDateBaby": _fmt_date(death_date) if death_date else "",
            "PersonDeathTimeBaby": _fmt_time(death_time) if death_time else "",
            "FetusPresentation": s["presentation"],
            "GestationLengthBirth": str(s["gestation_days"]),
            "DeliveryMethodCode": s["delivery_method"],
            "WaterDeliveryInd": "N",
            "OrgSiteIDActualDelivery": delivery_site,
            "CareProfLIDDel": f"STAFF{s['rng'].randint(1, 100):04d}",
            "SettingPlaceBirth": s["setting_intra"],
            "BabyFirstFeedDate": _fmt_date(del_date) if baby["outcome"] != "stillbirth" else "",
            "BabyFirstFeedTime": _fmt_time(del_date) if baby["outcome"] != "stillbirth" else "",
            "BabyFirstFeedIndCode": baby["breastfeeding"] or "",
            "SkinToSkinContact1HourInd": baby["skin_to_skin"] or "",
            "DischargeDateBabyHosp": _fmt_date(baby_discharge) if baby["outcome"] != "stillbirth" else "",
            "DischargeTimeBabyHosp": f"{s['rng'].randint(10, 18):02d}:00:00" if baby["outcome"] != "stillbirth" else "",
        }
        row.update(bp)

        row["YearOfBirthBaby"] = year_of(del_date) or ""
        row["MonthOfBirthBaby"] = month_of(del_date) or ""
        row["DayOfBirthBaby"] = day_of_week(del_date) or ""
        row["MerOfBirthBaby"] = meridian(del_date) or ""
        row["AgeAtBirthMother"] = age_at_event(s["dob"], del_date) or ""
        row["ValidNHSNoFlagBaby"] = valid_nhs_number(baby_nhs)

        if death_date:
            row["AgeAtDeathBaby"] = age_in_hours(del_date, death_date) or ""
            row["YearOfDeathBaby"] = year_of(death_date) or ""
            row["MonthOfDeathBaby"] = month_of(death_date) or ""
            row["DayOfDeathBaby"] = day_of_week(death_date) or ""
            row["MeridianOfDeathBaby"] = meridian(death_time) or ""
        else:
            row["AgeAtDeathBaby"] = ""
            row["YearOfDeathBaby"] = ""
            row["MonthOfDeathBaby"] = ""
            row["DayOfDeathBaby"] = ""
            row["MeridianOfDeathBaby"] = ""

        rows.append(row)

    return rows


def build_msd402(state):
    """MSD402 Neonatal Admission."""
    s = state
    rows = []
    for baby in s["babies"]:
        if not baby["neonatal_admission"]:
            continue
        row_id = _next_id("MSD402")
        bp = baby_boilerplate_d_fields("MSD402", row_id, s, baby)

        adm_date = s["delivery_date"]
        row = {
            "LPIDBaby": f"LB{baby['baby_id']:08d}",
            "NeonatalTransferStartDate": _fmt_date(adm_date),
            "NeonatalTransferStartTime": _fmt_time(adm_date),
            "OrgSiteIDAdmittingNeonatal": s["provider"].site_code,
            "NeoCritCareInd": s["rng"].choice(["Y", "N"]),
        }
        row.update(bp)
        rows.append(row)
    return rows


def _neo_diagnoses(state, baby):
    """Determine neonatal diagnoses based on baby/mother state."""
    diags = []
    gest = state["gestation_weeks"]
    if gest < 37:
        diags.append("prematurity")
    if baby["weight_g"] < 2500:
        diags.append("low_birth_weight")
    if gest < 34:
        if state["rng"].random() < 0.40:
            diags.append("respiratory_distress")
    if state.get("gdm") and state["rng"].random() < 0.15:
        diags.append("neonatal_hypoglycemia")
    if state["rng"].random() < 0.60:
        diags.append("neonatal_jaundice")
    return diags if diags else ["neonatal_jaundice"]


def _build_neo_diag_rows(state, table_id, is_provisional=True):
    """Shared builder for MSD403/MSD404 neonatal diagnosis tables."""
    s = state
    rows = []
    for baby in s["babies"]:
        if not baby["neonatal_admission"]:
            continue

        diags = _neo_diagnoses(s, baby)
        for diag_key in diags:
            row_id = _next_id(table_id)
            bp = baby_boilerplate_d_fields(table_id, row_id, s, baby)
            diag_date = _fmt_date(s["delivery_date"] + timedelta(days=s["rng"].randint(0, 3)))
            code = SNOMED_CODES.get(diag_key, "")

            if is_provisional:
                row = {
                    "LPIDBaby": f"LB{baby['baby_id']:08d}",
                    "ProvDiag": code,
                    "DiagScheme": "06",
                    "ProvDiagDate": diag_date,
                }
            else:
                row = {
                    "LPIDBaby": f"LB{baby['baby_id']:08d}",
                    "Diag": code,
                    "DiagScheme": "06",
                    "DiagDate": diag_date,
                }
            row.update(bp)
            row["MasterSnomedCTDiagCode"] = code
            for null_field in ["MapICD10Code", "MasterICD10DiagCode",
                               "MapSnomedCTCode", "MasterOPCS4ProcCode",
                               "MapOPCS4ProcCode"]:
                row[null_field] = ""
            rows.append(row)
    return rows


def build_msd403(state):
    """MSD403 Provisional Diagnosis (Neonatal)."""
    return _build_neo_diag_rows(state, "MSD403", True)


def build_msd404(state):
    """MSD404 Diagnosis (Neonatal)."""
    return _build_neo_diag_rows(state, "MSD404", False)


def build_msd405(state):
    """MSD405 Care Activity (Baby) — observations and procedures with UCUM units."""
    s = state
    rows = []

    for baby in s["babies"]:
        acts = [
            _obs("apgar_1min", baby["apgar_1"], "apgar"),
            _obs("apgar_5min", baby["apgar_5"], "apgar"),
            _obs("birth_weight", baby["weight_g"], "birth_weight"),
        ]

        if baby["outcome"] != "stillbirth":
            if baby["head_circ"]:
                acts.append(_obs("head_circ", baby["head_circ"], "head_circumference"))
            if s["rng"].random() < 0.95:
                acts.append(_procedure("vitamin_k"))
            if s["rng"].random() < 0.80:
                acts.append(_procedure("newborn_blood_spot"))
            if s["rng"].random() < 0.98:
                acts.append(_procedure("newborn_hearing"))

        for act in acts:
            row_id = _next_id("MSD405")
            bp = baby_boilerplate_d_fields("MSD405", row_id, s, baby)

            row = {
                "CareActIDBaby": f"CAB{baby['baby_id']:08d}{row_id:04d}",
                "LPIDBaby": f"LB{baby['baby_id']:08d}",
                "ClinInterDateBaby": _fmt_date(s["delivery_date"]),
                "ClinInterTimeBaby": _fmt_time(s["delivery_date"]),
                "ActivityDuration": str(s["rng"].randint(5, 30)),
                "CareProfLID": f"STAFF{s['rng'].randint(1, 100):04d}",
                "TeamLocalID": f"TEAM{s['rng'].randint(1, 20):03d}",
                "NNCritIncInd": "N",
                "ProcedureScheme": act.get("proc_scheme", ""),
                "ProcedureCode": act.get("proc_code", ""),
                "FindingScheme": act.get("find_scheme", ""),
                "FindingCode": act.get("find_code", ""),
                "ObsScheme": act.get("obs_scheme", ""),
                "ObsCode": act.get("obs_code", ""),
                "ObsValue": act.get("obs_value", ""),
                "UCUMUnit": act.get("ucum", ""),
                "OrgIDBloodScreeningLab": "",
            }
            row.update(bp)

            for null_field in [
                "MasterSnomedCTProcCode", "MapICD10ProcCode",
                "MasterICD10ProcCode", "MapSnomedCTProcCode",
                "MasterOPCS4ProcCode", "MapOPCS4ProcCode",
                "MasterSnomedCTFindCode", "MapICD10FindCode",
                "MasterICD10FindCode", "MapSnomedCTFindCode",
                "MasterSnomedCTObsCode", "MapICD10ObsCode",
                "MasterICD10ObsCode", "MapSnomedCTObsCode",
                "BirthWeight",
            ]:
                row[null_field] = ""
            _set_master_snomed(row, act)
            rows.append(row)

    return rows


def build_msd406(state):
    """MSD406 Coded Scored Assessment (Baby)."""
    s = state
    rows = []
    for baby in s["babies"]:
        if baby["outcome"] == "stillbirth":
            continue
        if s["rng"].random() > 0.4:
            continue

        row_id = _next_id("MSD406")
        bp = baby_boilerplate_d_fields("MSD406", row_id, s, baby)
        row = {
            "CareActIDBaby": f"CAB{baby['baby_id']:08d}{row_id:04d}",
            "ToolTypeSNOMED": SNOMED_CODES["newborn_hearing"],
            "Score": "1",
        }
        row.update(bp)
        rows.append(row)
    return rows


def build_msd501(state):
    """MSD501 Hospital Provider Spell."""
    s = state
    row_id = _next_id("MSD501")
    bp = boilerplate_d_fields("MSD501", row_id, s)

    adm_dt = datetime(s["admission_date"].year, s["admission_date"].month,
                       s["admission_date"].day, s["rng"].randint(0, 23),
                       s["rng"].randint(0, 59))

    row = {
        "HospProvSpellNum": f"HS{s['mother_id']:08d}",
        "PregnancyID": f"PG{s['mother_id']:08d}",
        "StartDateHospProvSpell": _fmt_date(s["admission_date"]),
        "StartTimeHospProvSpell": _fmt_time(adm_dt),
        "SourceAdmCodeHospProvSpell": "19",
        "PatientClassCode": "1",
        "AdmMethCodeHospProvSpell": weighted_choice(s["rng"], ADMISSION_METHOD_WEIGHTS),
        "DischDateHospProvSpell": _fmt_date(s["discharge_date"]),
        "DischTimeHospProvSpell": f"{s['rng'].randint(10, 18):02d}:{s['rng'].randint(0, 59):02d}:00",
        "DischMethCodeHospProvSpell": weighted_choice(s["rng"], DISCHARGE_METHOD_WEIGHTS),
        "DischDestCodeHospProvSpell": weighted_choice(s["rng"], DISCHARGE_DEST_WEIGHTS),
    }
    row.update(bp)
    return [row]


def build_msd502(state):
    """MSD502 Hospital Spell Commissioner."""
    s = state
    row_id = _next_id("MSD502")
    bp = boilerplate_d_fields("MSD502", row_id, s)

    row = {
        "HospProvSpellNum": f"HS{s['mother_id']:08d}",
        "OrgIDComm": s["provider"].region,
        "StartDateOrgCodeComm": _fmt_date(s["admission_date"]),
        "EndDateOrgCodeComm": _fmt_date(s["discharge_date"]),
    }
    row.update(bp)
    return [row]


def build_msd503(state):
    """MSD503 Ward Stay."""
    s = state
    rows = []
    n_wards = 1
    if s["los_days"] > 3:
        n_wards = s["rng"].randint(1, 3)

    stay_start = s["admission_date"]
    for i in range(n_wards):
        row_id = _next_id("MSD503")
        bp = boilerplate_d_fields("MSD503", row_id, s)

        if i < n_wards - 1:
            stay_days = max(1, s["los_days"] // n_wards)
            stay_end = stay_start + timedelta(days=stay_days)
        else:
            stay_end = s["discharge_date"]

        row = {
            "HospProvSpellNum": f"HS{s['mother_id']:08d}",
            "StartDateWardStay": _fmt_date(stay_start),
            "StartTimeWardStay": f"{s['rng'].randint(0, 23):02d}:{s['rng'].randint(0, 59):02d}:00",
            "EndDateWardStay": _fmt_date(stay_end),
            "EndTimeWardStay": f"{s['rng'].randint(0, 23):02d}:{s['rng'].randint(0, 59):02d}:00",
            "OrgSiteIDOfTreat": s["provider"].site_code,
            "WardCode": f"W{s['rng'].randint(1, 20):03d}",
        }
        row.update(bp)
        rows.append(row)
        stay_start = stay_end

    return rows


def build_msd504(state):
    """MSD504 Assigned Care Professional."""
    s = state
    rows = []
    n_profs = s["rng"].randint(1, 3)

    for i in range(n_profs):
        row_id = _next_id("MSD504")
        bp = boilerplate_d_fields("MSD504", row_id, s)

        func_code = s["rng"].choice(["501", "502", "560"])

        row = {
            "HospProvSpellNum": f"HS{s['mother_id']:08d}",
            "CareProfLID": f"STAFF{s['rng'].randint(1, 200):04d}",
            "StartDateAssCareProf": _fmt_date(s["admission_date"]),
            "TeamLocalID": f"TEAM{s['rng'].randint(1, 20):03d}",
            "EndDateAssCareProf": _fmt_date(s["discharge_date"]),
            "TreatFuncCodeMat": func_code,
        }
        row.update(bp)
        rows.append(row)

    return rows


def build_msd901(providers, seed):
    """MSD901 Staff Details — shared, not per-mother."""
    rng = random.Random(seed)
    rows = []
    staff_id = 0

    reg_codes = ["01", "02", "03", "04", "05", "06"]
    staff_groups = ["01", "02", "03", "04", "05", "06"]

    for provider in providers:
        n_staff = rng.randint(10, 30)
        for _ in range(n_staff):
            staff_id += 1
            row = {
                "MSD901_ID": str(staff_id),
                "OrgCodeProvider": provider.org_code,
                "RecordNumber": str(staff_id),
                "UniqSubmissionID": config.SUBMISSION_ID,
                "RPStartDate": config.REPORTING_PERIOD_START,
                "RPEndDate": config.REPORTING_PERIOD_END,
                "Effective_From": config.EFFECTIVE_FROM,
                "CareProfLID": f"STAFF{staff_id:04d}",
                "ProfRegID": f"REG{rng.randint(100000, 999999)}",
                "ProfRegCode": rng.choice(reg_codes),
                "StaffGroup": rng.choice(staff_groups),
                "OccupationCode": rng.choice(["N0100", "N0200", "N0300", "N0400"]),
                "JobRoleCode": rng.choice(["01", "02", "03", "04", "05"]),
            }
            rows.append(row)

    return rows


TABLE_BUILDERS = {
    "MSD001": build_msd001,
    "MSD002": build_msd002,
    "MSD003": build_msd003,
    "MSD004": build_msd004,
    "MSD101": build_msd101,
    "MSD102": build_msd102,
    "MSD103": build_msd103,
    "MSD104": build_msd104,
    "MSD105": build_msd105,
    "MSD106": build_msd106,
    "MSD107": build_msd107,
    "MSD108": build_msd108,
    "MSD109": build_msd109,
    "MSD201": build_msd201,
    "MSD202": build_msd202,
    "MSD203": build_msd203,
    "MSD301": build_msd301,
    "MSD302": build_msd302,
    "MSD401": build_msd401,
    "MSD402": build_msd402,
    "MSD403": build_msd403,
    "MSD404": build_msd404,
    "MSD405": build_msd405,
    "MSD406": build_msd406,
    "MSD501": build_msd501,
    "MSD502": build_msd502,
    "MSD503": build_msd503,
    "MSD504": build_msd504,
}
