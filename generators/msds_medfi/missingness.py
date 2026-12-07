"""Provider-level correlated missingness injection.

Applies missingness to R fields based on each provider's completeness profile.
M fields are never missing. Spec-mandated NULL D-fields are structural, not
missingness — they are handled in table_builders.py.
"""

from .providers import MISSINGNESS_CLUSTERS

# Fields in each cluster that can receive missingness.
# Only R-mandation fields — M fields must never be missing.
CLUSTER_FIELD_MAP = {
    "patient_reported": {
        "EthnicCategoryMother", "EthnicCategoryBaby",
    },
    "booking_clinical": {
        "LastMenstrualPeriodDate", "EDDMethodAgreed",
        "PreviousLiveBirths", "PreviousStillBirths",
        "PreviousLossesLessThan24Weeks", "FolicAcidSupplement",
        "PreviousCaesareanSections", "DisabilityIndMother",
        "EmploymentStatusMother", "EmploymentStatusPartner",
        "SupportStatusIndMother",
    },
    "contact_detail": {
        "Medium", "AttendCode", "LocCode",
        "ConsultType", "CCSubject",
    },
    "baby_detail": {
        "BabyFirstFeedIndCode", "SkinToSkinContact1HourInd",
        "BabyFirstFeedDate", "BabyFirstFeedTime",
        "WaterDeliveryInd",
    },
}


def _field_to_cluster(field_name):
    """Find which cluster a field belongs to, if any."""
    for cluster_name, fields in CLUSTER_FIELD_MAP.items():
        if field_name in fields:
            return cluster_name
    return None


def apply_missingness(rows, provider, rng, excluded_fields=None):
    """Apply provider-level correlated missingness to a list of row dicts.

    Args:
        rows: list of dicts (one per CSV row)
        provider: Provider namedtuple with completeness profile
        rng: seeded random.Random instance
        excluded_fields: set of field names that must never be nullified
            (M-mandation fields, IDs, dates critical for joins)

    Returns:
        rows modified in place (fields set to None/empty string)
    """
    if excluded_fields is None:
        excluded_fields = set()

    obs_completeness = provider.completeness.get("observations", 1.0)
    for row in rows:
        for field_name in list(row.keys()):
            if field_name in excluded_fields:
                continue

            cluster = _field_to_cluster(field_name)
            if cluster is None:
                continue

            completeness = provider.completeness.get(cluster, 1.0)
            if rng.random() > completeness:
                row[field_name] = ""

        # A coded entry's code and scheme are never blanked; value and unit go missing together.
        if row.get("ObsValue") and rng.random() > obs_completeness:
            row["ObsValue"] = ""
            row["UCUMUnit"] = ""

    return rows


ROW_DROP_TABLES = {"MSD202", "MSD405"}


def drop_activity_rows(rows, provider, rng):
    """Drop whole coded activity rows to model under-recording."""
    keep = provider.completeness.get("clinical_coding", 1.0)
    return [r for r in rows if rng.random() <= keep]


# M-mandation fields that must NEVER be missing (across all tables)
MANDATORY_FIELDS = {
    "LPIDMother", "OrgIDLPID", "PersonBirthDateMother",
    "PregnancyID", "OrgIDComm", "AntenatalAppDate",
    "LabourDeliveryID",
    "LPIDBaby", "OrgIDLocalPatientIdBaby",
    "PersonBirthDateBaby", "PersonBirthTimeBaby",
    "PregOutcome", "PersonPhenSex",
    "CareConID", "CareActIDMother", "CareActIDBaby",
    "HospProvSpellNum",
    "OrgCodeGMPMother", "SocPerSNOMED", "SocPerDate",
    "OvsVisChCat", "CarePlanDate",
    "ActivityOfferDateUltrasound", "ToolTypeSNOMED", "Score",
    "DiagScheme", "ProvDiag", "Diag", "PrevDiag",
    "SituationScheme", "Situation",
    "ClinInterDateMother", "ClinInterDateBaby",
    "NeonatalTransferStartDate",
    "StartDateHospProvSpell", "StartDateOrgCodeComm",
    "StartDateWardStay", "CareProfLID", "StartDateAssCareProf",
    "CContactDate",
    "Version", "OrgIDProvider", "OrgIDSubmit", "PrimSystemInUse",
    "RPStartDate", "RPEndDate", "FileCreationDate", "FileCreationTime",
}
