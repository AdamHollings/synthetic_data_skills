"""D-field computation functions for MSDS.

Handles:
- Boilerplate IDs (MSDxxx_ID, RecordNumber, Person_ID, etc.)
- Age derivations (from DOB + event date)
- Gestational age derivations (from LMP/EDD + event date)
- Date decompositions (year, month, day-of-week, meridian)
- Validation flags (NHS number mod-11, postcode)
- PostcodeDistrict extraction
- BirthsPerLabandDel count
"""

import hashlib
import re
from datetime import date, datetime

from . import config


def person_id(nhs_number):
    """Derive Person_ID as a pseudo-hash of NHS number."""
    h = hashlib.sha256(nhs_number.encode()).hexdigest()[:16]
    return h.upper()


def valid_nhs_number(nhs_number):
    """Check NHS number validity using modulus 11."""
    if not nhs_number or len(nhs_number) != 10 or not nhs_number.isdigit():
        return "N"
    weights = [10, 9, 8, 7, 6, 5, 4, 3, 2]
    total = sum(int(d) * w for d, w in zip(nhs_number, weights))
    remainder = total % 11
    check = 11 - remainder
    if check == 11:
        check = 0
    if check == 10:
        return "N"
    return "Y" if int(nhs_number[9]) == check else "N"


def valid_postcode(postcode):
    """Basic UK postcode format validation."""
    if not postcode:
        return "N"
    pattern = r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$"
    return "Y" if re.match(pattern, postcode.upper().strip()) else "N"


def postcode_district(postcode):
    """Extract postcode district (outward code) from full postcode."""
    if not postcode:
        return None
    pc = postcode.strip().upper().replace(" ", "")
    if len(pc) < 5:
        return None
    return pc[:-3].strip()


def age_at_event(dob, event_date):
    """Calculate age in years at an event date."""
    if not dob or not event_date:
        return None
    if isinstance(event_date, str):
        event_date = date.fromisoformat(event_date)
    if isinstance(event_date, datetime):
        event_date = event_date.date()
    if isinstance(dob, str):
        dob = date.fromisoformat(dob)
    if isinstance(dob, datetime):
        dob = dob.date()
    years = event_date.year - dob.year
    if (event_date.month, event_date.day) < (dob.month, dob.day):
        years -= 1
    return max(0, years)


def age_in_hours(birth_dt, death_dt):
    """Calculate age in hours between birth and death datetimes."""
    if not birth_dt or not death_dt:
        return None
    if isinstance(birth_dt, date) and not isinstance(birth_dt, datetime):
        birth_dt = datetime(birth_dt.year, birth_dt.month, birth_dt.day)
    if isinstance(death_dt, date) and not isinstance(death_dt, datetime):
        death_dt = datetime(death_dt.year, death_dt.month, death_dt.day)
    diff = death_dt - birth_dt
    return max(0, int(diff.total_seconds() / 3600))


def gestational_age_days(lmp, event_date):
    """Calculate gestational age in days from LMP to event date."""
    if not lmp or not event_date:
        return None
    if isinstance(event_date, datetime):
        event_date = event_date.date()
    if isinstance(lmp, datetime):
        lmp = lmp.date()
    return max(0, (event_date - lmp).days)


def year_of(dt):
    """Extract year from date/datetime."""
    if not dt:
        return None
    if isinstance(dt, datetime):
        return dt.year
    return dt.year


def month_of(dt):
    """Extract month as 2-digit string (01-12)."""
    if not dt:
        return None
    if isinstance(dt, datetime):
        return f"{dt.month:02d}"
    return f"{dt.month:02d}"


def day_of_week(dt):
    """Day of week as national code: 01=Monday through 07=Sunday."""
    if not dt:
        return None
    if isinstance(dt, datetime):
        d = dt.date()
    else:
        d = dt
    dow = d.isoweekday()
    return f"{dow:02d}"


def meridian(dt):
    """AM/PM as national code: 01=AM, 02=PM."""
    if not dt:
        return None
    if isinstance(dt, datetime):
        return "01" if dt.hour < 12 else "02"
    return None


MOTHER_LEVEL_TABLES = {"MSD001", "MSD002", "MSD003", "MSD004"}


def boilerplate_d_fields(table_id, row_id, state, record_number=None):
    """Generate the standard boilerplate D fields present in every table."""
    nhs_num = state.get("nhs_number", "")
    provider = state.get("provider")
    org_code = provider.org_code if provider else "RSYNTH"

    pid = person_id(nhs_num)
    preg_id_raw = f"{nhs_num}-{state['booking_date'].isoformat()}"
    uniq_preg_id = hashlib.sha256(preg_id_raw.encode()).hexdigest()[:16].upper()

    fields = {
        f"{table_id}_ID": str(row_id),
        "OrgCodeProvider": org_code,
        "RecordNumber": str(record_number if record_number is not None else row_id),
        "UniqSubmissionID": config.SUBMISSION_ID,
        "Person_ID_Mother": pid,
        "UniqPregID": uniq_preg_id,
        "RPStartDate": config.REPORTING_PERIOD_START,
        "RPEndDate": config.REPORTING_PERIOD_END,
        "Effective_From": config.EFFECTIVE_FROM,
    }
    if table_id in MOTHER_LEVEL_TABLES:  # person-level tables have no pregnancy key
        del fields["UniqPregID"]
    return fields


def baby_boilerplate_d_fields(table_id, row_id, state, baby, record_number=None):
    """Generate boilerplate D fields for baby tables."""
    provider = state.get("provider")
    org_code = provider.org_code if provider else "RSYNTH"

    baby_nhs = f"999{baby['baby_id']:07d}"[:10]
    mother_pid = person_id(state.get("nhs_number", ""))
    baby_pid = person_id(baby_nhs)

    preg_id_raw = f"{state['nhs_number']}-{state['booking_date'].isoformat()}"
    uniq_preg_id = hashlib.sha256(preg_id_raw.encode()).hexdigest()[:16].upper()

    return {
        f"{table_id}_ID": str(row_id),
        "OrgCodeProvider": org_code,
        "RecordNumber": str(record_number if record_number is not None else row_id),
        "UniqSubmissionID": config.SUBMISSION_ID,
        "Person_ID_Mother": mother_pid,
        "Person_ID_Baby": baby_pid,
        "UniqPregID": uniq_preg_id,
        "RPStartDate": config.REPORTING_PERIOD_START,
        "RPEndDate": config.REPORTING_PERIOD_END,
        "Effective_From": config.EFFECTIVE_FROM,
    }
