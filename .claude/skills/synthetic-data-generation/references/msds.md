# MSDS (Maternity Services Data Set)

## What this dataset is

MSDS v2.0 is the national maternity dataset collected by NHS England. It covers the full maternity
pathway from booking to postnatal discharge. Defined by a TOS (Technical Output Specification)
with 31 tables and ~500+ fields across mandation levels M, R, and D.

Related datasets sharing the TOS structure: MHSDS, CSDS, IAPT, ECDS, HES. The generic TOS
guidance in `nhs-datasets.md` applies to all of them; this file covers MSDS-specific knowledge.

## Read first

- `nhs-datasets.md` — TOS interpretation, mandation levels, D-field categories, field naming,
  National Codes, NHS 999 test range
- `from-intelligence.md` — if generating without real seed data
- `tabular.md` — tool inventory for tabular generation

## Ordered conditional sampling chain

Dependencies must be sampled in this order. Breaking the order produces incoherent records (e.g.
elective CS onset with vaginal delivery — observed at 13.5% in low-fidelity independent sampling).

```
age → parity → BMI → plurality → GDM → pre-eclampsia → gestation → presentation → delivery method → onset of labour → outcome → babies
```

Plurality must come early: it changes pre-eclampsia risk, gestation (62% of multiple live births
are preterm, ONS 2022), mode of birth (NICE NG137 1.10) and birth weight. Sampling it last, after
the babies' gestation and weight are already set, produced twins born at 39+4 weeks weighing 3.9 kg.

Each stage conditions on previous stages:
- Parity distribution shifts with age (younger mothers more likely nulliparous)
- BMI affects GDM risk
- GDM affects gestation (earlier induction)
- Presentation affects delivery method (breech → higher CS rate)
- Delivery method constrains onset (elective CS has no spontaneous onset)
- Outcome cascades to baby records (stillbirth → Apgar=0, no breastfeeding, no skin-to-skin)

## Rare event cascades

These must propagate correctly through all downstream fields:

- **Stillbirth**: outcome code, Apgar=0, no breastfeeding initiation, no skin-to-skin, matching
  baby status, no neonatal admission
- **Neonatal death**: live birth initially, then death record with timing
- **Maternal death**: death record, all subsequent contacts absent
- **Pre-eclampsia**: affects delivery timing, method, and baby outcomes
- **GDM**: earlier induction, increased monitoring contacts
- **PPH**: affects postnatal care intensity

## MSDS-specific NULL fields (v2.0.31)

These all say "At present this derivation will always be NULL" in TOS column 16. Columns must
exist but be empty:

- SmokingStatusBooking, SmokingStatusDelivery, SmokingStatusDischarge
- PersonBMIBooking, PersonBMIBand, DerivedBMI
- RobsonGroup
- BirthWeight (as D column in MSD405 — the observation value in MSD109 is populated)
- All Map* code mapping fields (system-level SNOMED↔ICD-10↔OPCS-4 crosswalks)
- All MasterICD10*, MasterOPCS4* fields
- All commissioning placeholders (OrgCodeAPLC, OrgCodePPLC, ICB/SubICB variants)

Note: `smoking_status` may still be useful internally for conditional sampling (smoking affects
pregnancy outcomes) but must NOT be written to the SmokingStatus columns.

## Fields with actual derivation logic

Not all D fields are NULL. These have real computation rules:

- BirthsPerLabandDel — count of MSD401 records per labour/delivery
- ApgarScore — if observation code = 169909004, use ObsValue
- Age derivations (AgeAtBookingMother, AgeAtLabourMother, etc.) — from DOB + event date
- Gestational age derivations — from LMP/EDD + event date
- Date decompositions (Year/Month/Day/Meridian of birth/death)
- Validation flags (ValidNHSNoFlagMother/Baby, ValidPostcodeFlag)
- PostcodeDistrictMother — from postcode (if valid)
- MasterSnomedCT*Code — copy of the submitted code when its scheme is SNOMED CT. The SNOMED scheme
  value differs by field: ProcedureScheme 06, FindingScheme 04, ObsScheme 03, SituationScheme 04.
  Column names are long-form: `MasterSnomedCTProcedureCode`, `MasterSnomedCTFindingCode`,
  `MasterSnomedCTObsCode`, `MasterSnomedCTSituationCode`, `MasterSnomedCTProvDiagCode` (MSD403)

## Coded clinical entries (MSD109, MSD202, MSD302, MSD405)

One row = one coded entry: a procedure, a finding, or an observation (code + value + UCUM unit).
A contact with BP, weight and fundal height is several MSD202 rows, not one. Generate them from
patient state (BP trajectory, weight gain, scans at the right weeks, delivery procedure matching
DeliveryMethodCode) so frequencies are clinically coherent. A coded value is not an observation
value: smoking status is a finding (never 266919005 / ex 8517006 / current 77176002), not an
observation whose ObsValue is a SNOMED code.

## What tripped up the AI

| Issue | Root cause | Fix |
| --- | --- | --- |
| 197 D columns missing from output | Generator only produced M+R fields | Generate ALL columns regardless of mandation level |
| SmokingStatus populated when it should be NULL | Description says "derived smoking status where recorded at..." which looks like it needs a value | Derivation notes say "always NULL" — derivation notes win |
| RobsonGroup populated | Well-defined clinical classification (groups 1-10) but TOS says "always NULL" | Check derivation notes, not clinical knowledge |
| DischReason "10" invalid | Wrong National Code | Only "01" and "07" are valid |
| AdmMethCode "28", "32" invalid | Codes are strings not integers | Should be "2B" and "2A" |
| 13.5% elective CS onset with vaginal delivery | Independent sampling of onset and delivery method | Ordered conditional sampling: delivery method constrains onset |
| Home birth code "04" in non-home settings | Set membership shadowing in care setting logic | Exclude "04" from non-home-birth care settings |
| Coded clinical fields almost entirely empty (activity tables were administrative shells) | Builders wrote the row skeleton and left Procedure/Finding/Obs fields blank | One row per coded entry, generated from patient state (see "Coded clinical entries") |
| MasterSnomedCT* empty for procedures/findings; MSD103 gestational age and MSD108 Master code lost | Builders used guessed short names (`...ProcCode`, `...SitCode`, `GestAgeDatingScan`); `csv.DictWriter(extrasaction="ignore")` dropped them silently | Writer raises on any key not in the TOS schema; never use `extrasaction="ignore"` without a key check |
| MSD203 and MSD406 100% orphaned, unnoticed | Child builders invented parent IDs by string format; the parent ID format changed; FK check covered only 4 of 27 links | Build child rows from the real parent rows already generated; check every parent-child link for orphan rows |
| Half-empty coded entries (scheme without code, unit without value) | Missingness blanked Scheme/Code/Value columns independently | Treat a coded entry as a unit: code and scheme never blank; value and unit blank together; model under-recording by dropping whole rows |
| Checks that silently never ran or measured the wrong thing | CS check read DeliveryMethodCode from MSD301 (it is in MSD401); pre-eclampsia rate divided by a column MSD109 does not have | Assert the column exists in the table before computing; a check with a zero denominator is not a pass |
| Anomaly scan never coded | Rule fired at 18-22 weeks but the NICE NG201 contact schedule has no contact then | Add the 18+0-20+6 anomaly scan as its own contact |
| "Not stated" smoking coded as ex-smoker | Fallback `else` branch in the status mapping | Map known statuses explicitly; unknown status means no finding |

## External references used

- **MSDS TOS v2.0.31**: `MSDS+v2.0+TOS+v2.0.31_15022023.xlsx`
- **Parsed schema**: `schemas/msds_v2.0.31.json`
- **NHS Maternity Statistics**: Published by NHS England — marginal distributions
- **ONS birth data**: Gestational age, birth weight, preterm rate
- **NICE NG201**: Antenatal care guideline — contact scheduling (10 contacts nulliparous,
  7 multiparous)
- **NMPA (National Maternity and Perinatal Audit)**: CS rate analysis
- **MBRRACE-UK**: Outcomes by ethnicity — relevant for fairness checks
- **ONS Birth characteristics 2022** (workbook, Tables 12 and 15): multiple-maternity rate by
  maternal age (14.6 per 1,000 overall; 7.5 under 20 to 65 at 45+), twins vs triplets
- **ONS Infant mortality birth cohort 2022** (`cim2022birthcohort.xlsx`, Tables 8-9): gestation
  bands and birthweight bands for singleton vs multiple live births
- **NICE NG137** Twin and triplet pregnancy: planned birth timing (DCDA 37 wk, MCDA 36 wk, MCMA
  32+0-33+6, triplets 35 wk) and mode-of-birth rules (CS if first twin not cephalic; triplets CS).
  nice.org.uk returns 403 to WebFetch; `curl` with a browser user agent works
- **Saving Babies' Lives care bundle / NHS SNOMED CT browser**: user-suggested context for which
  antenatal observations and findings to code

## Data quality and missingness references

- **MSDS Data Quality Dashboard**: NHS England publishes MSDS data quality summaries showing
  provider-level completeness for key fields. Use as the primary source for missingness rates
  when generating Medium-fidelity data.
- **DQMI (Data Quality Maturity Index)**: NHS England's cross-dataset DQ scoring — includes
  MSDS-level completeness and validity scores by provider. Useful for calibrating provider-level
  completeness distributions.
- **MSDS Data Quality Summary**: Periodic summary reports from NHS England showing field-level
  completeness trends over time.

When generating Medium-fidelity MSDS data with missingness:
- Distinguish **structural NULLs** (SmokingStatus*, PersonBMI*, RobsonGroup, Map*,
  MasterICD10*/MasterOPCS4*, commissioning placeholders — see "MSDS-specific NULL fields" above;
  MasterSnomedCT* is derived, not NULL) from **stochastic
  missingness** (e.g. ethnicity, BMI as a clinical value, booking appointment details).
- Smoking status and BMI are the canonical examples of provider-level completeness variation:
  both require asking the patient, so completeness varies by provider workflow. The TOS D-fields
  for SmokingStatus and PersonBMI must be NULL, but internal smoking_status and BMI values used
  for conditional sampling should have provider-correlated missingness.

## Evaluation checks specific to MSDS

- L0: all 3 mandation levels produce columns; D-field NULL/populated status matches derivation
  notes
- L1: marginals checked against NHS Maternity Statistics (delivery method, gestation distribution,
  age distribution, ethnicity, parity)
- L2: conditional distributions (delivery method given presentation, gestation given GDM,
  outcome given delivery method)
- L3: no pregnant males, plausible medication-condition pairings, Apgar scores consistent with
  outcome, contact scheduling follows NICE NG201 pattern
- L1 missingness: field-level rates vs DQ dashboard; D-fields whose TOS derivation notes say
  "always NULL" must be 100% absent (see "MSDS-specific NULL fields" above for the current list);
  other D-fields have real derivation logic and should be populated
- L2 key pairs for Cramér's V: presentation × delivery method, parity × age band, GDM × gestation
  band, previous CS × delivery method
- L0 FK: all 27 parent-child links (MSD001→002-004/101; MSD101→102-109/201/301/501;
  MSD201→202→203; MSD301→302/401; MSD401→402-405; MSD405→406; MSD501→502-504), counting orphan
  rows — the generator's `constraints.TABLE_LINKS` is the list
- L3 clinical coding (`clinical_coding_checks.py`, CC01-CC08): coded population, scheme/code
  consistency, UCUM presence, SNOMED validity, code variety, coherence with patient state (CS
  procedures = CS deliveries; pre-eclampsia/GDM finding rates), MasterSnomedCT* population,
  MSD108 scheme
- Trace one multiple pregnancy end to end (`patient_journey.py`): the fastest way to see broken
  links and clinically odd records that aggregate checks miss
- Metric thresholds and RAG bands: use the universal baseline in `fidelity.md`
- Legacy PoC thresholds (chi-squared, correlations) documented in `fidelity.md` for continuity
