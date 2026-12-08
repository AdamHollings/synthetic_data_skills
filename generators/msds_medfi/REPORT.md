# MSDS v2.0 Medium-Fidelity Synthetic Dataset — Report

## 1. Summary

A synthetic Maternity Services Data Set (MSDS) v2.0.31 covering 20,000 mother records across 30 tables (all except MSD601 and MSD602), totalling 1,759,909 rows. Generated deterministically from published aggregate statistics using ordered conditional sampling with ethnicity at the root. The dataset reproduces known C-section disparities by ethnicity per NMPA and MBRRACE-UK data, and carries SNOMED CT-coded clinical content (observations with UCUM units, findings, procedures, diagnoses) in every activity table.

Generated: 2026-11-26; regenerated 2026-12-07 (iteration 2: clinical coding fixes, full FK coverage, multiple-pregnancy model; iteration 3: Black CS calibration, twin pre-36-week CS coded as emergency, one deliberately included maternal death). Generator: `generators/msds_medfi/` (pure Python, deterministic via `synthetic-data-generation` skill).

## 2. Intended use

Test a codebase studying C-section outcomes for ethnic minorities. The dataset preserves real-world ethnic disparities in CS rates, stillbirth rates, and comorbidity prevalence as reported in published NHS statistics.

Not to be used for: clinical decisions, performance claims, publication without real validation, or any purpose requiring individually identifiable data.

## 3. Cohort definition

| Parameter | Value | Source |
|-----------|-------|--------|
| Cohort size | 20,000 mothers, 20,344 babies | User-specified |
| Maternal death | 1 (LP00001365), **deliberately included**: forced on the first mother after a seeded start point with a major PPH (>= 1,000 mL). The sampled rate (9.7 per 100,000) is kept for everyone else and produced none at this seed | MBRRACE-UK 2024 rate; deliberate inclusion requested by user (`config.FORCED_MATERNAL_DEATHS`) |
| Plurality | Multiple maternities by maternal age (7.5-65 per 1,000; 14.6 overall); triplet share 1.5% of multiples | ONS Birth characteristics 2022, Tables 12 and 15 |
| Multiples: gestation, weight, mode of birth | Gestation bands and birthweight bands for multiple live births; planned birth 36-37 wk (twins), 35 wk (triplets); CS rules for non-cephalic first twin and triplets | ONS Infant mortality birth cohort 2022, Tables 8-9; NICE NG137 1.9-1.10 |
| Age structure | 15-49; conditional on ethnicity | NHS Maternity Statistics 2022-23 |
| Ethnicity | 16-group NHS categories (A-S, Z, 99) | NHS Maternity Statistics 2022-23 |
| Delivery method | 10 codes; conditional on ethnicity, presentation, parity, gestation, pre-eclampsia | NMPA Clinical Report 2023 |
| CS rate overall | ~29% | NMPA 2023; NHS Maternity Statistics |
| CS rate by ethnicity | White ~29%, Asian ~32%, Black ~34-39%, Mixed ~31% | NMPA 2023 |
| Stillbirth rate by ethnicity | White 3.5/1000, Asian 5.5/1000, Black 8.0/1000 | MBRRACE-UK 2024 |
| GDM by ethnicity | White 4%, Asian 11%, Black 6% | Falconer et al. BMJ 2024; NICE NG3 |
| BMI by ethnicity | Normal (mean, sd) per group | Heslehurst et al. 2010; HSE |
| Gestation distribution | Term 92%, preterm 7.5%, post-term 0.5% | ONS Birth Statistics 2022 |
| Parity | Conditional on age | NHS Maternity Statistics 2022-23 |
| Pre-eclampsia | 2.5-4% by ethnicity | NICE NG133; published meta-analyses |
| Providers | 50 synthetic NHS trusts | Assumed |
| Reporting period | 2024-04-01 to 2025-03-31 | User-specified |
| Tables generated | 30 (all MSDS except MSD601, MSD602) | User-specified |

### Table row counts

| Table | Rows | Description |
|-------|------|-------------|
| MSD000 | 1 | Header |
| MSD001 | 20,000 | Mother demographics |
| MSD002 | 20,000 | GP registration |
| MSD003 | 27,546 | Social circumstances (one row per SNOMED-coded circumstance) |
| MSD004 | 188 | Overseas visitor (~1%) |
| MSD101 | 20,000 | Booking details |
| MSD102 | 20,000 | Care plan |
| MSD103 | 18,017 | Dating scan (~90%) |
| MSD104 | 54,071 | Scored assessments |
| MSD105 | 11,337 | Provisional diagnoses |
| MSD106 | 11,337 | Confirmed diagnoses |
| MSD107 | 5,389 | Medical history |
| MSD108 | 8,157 | Family history |
| MSD109 | 121,132 | Booking observations (BMI, weight, height, BP) and findings (smoking status, GDM, pre-eclampsia) |
| MSD201 | 179,219 | Antenatal contacts (NICE NG201 schedule + anomaly scan appointment) |
| MSD202 | 714,809 | Care activities (pregnancy): one coded entry per row, 3-6 per contact |
| MSD203 | 27,965 | Contact assessments (linked to real MSD202 activities) |
| MSD301 | 20,000 | Labour and delivery |
| MSD302 | 233,384 | Labour care activities: procedures, intrapartum observations, perineal findings |
| MSD401 | 20,344 | Baby demographics |
| MSD402 | 1,343 | Neonatal admission |
| MSD403 | 2,393 | Neonatal prov. diagnoses |
| MSD404 | 2,400 | Neonatal diagnoses |
| MSD405 | 110,693 | Baby care activities (observations + procedures) |
| MSD406 | 6,333 | Baby assessments (linked to the hearing-screen activity) |
| MSD501 | 20,000 | Hospital spell |
| MSD502 | 20,000 | Commissioner |
| MSD503 | 22,733 | Ward stay |
| MSD504 | 40,107 | Assigned care professionals |
| MSD901 | 1,011 | Staff details |

## 4. Provenance

Seeding case: **from intelligence** (no real patient data at any stage).

| Modality | Files | Tool | Version | Seed | Key parameters |
|----------|-------|------|---------|------|----------------|
| Tabular (30 CSV tables) | `data/msds_medfi/*.csv` | Pure Python + Faker | Python 3.9; Faker 33.x | 20261126 | N=20,000 mothers, 50 providers, conditional sampling chain |

Schema source: `MSDS+v2.0+TOS+v2.0.31_15022023.xlsx`, extracted to `schemas/msds_v2.0.31.json` via `scripts/extract_tos_schema.py`.

Published sources fetched 2026-12-07 for the multiple-pregnancy model (public aggregate statistics only):
- ONS, *Birth characteristics in England and Wales: 2022* workbook (`birthcharacteristics2022.xlsx`), Tables 12 and 15
- ONS, *Infant mortality (birth cohort) tables in England and Wales: 2022* (`cim2022birthcohort.xlsx`), Tables 8 and 9
- NICE NG137 *Twin and triplet pregnancy*, recommendations 1.9.9-1.9.10 and 1.10.1-1.10.7

### Reproduction

```bash
cd synthetic_data_skills
pip install faker tqdm
python -c "
import sys, os; sys.path.insert(0, os.getcwd())
from generators.msds_medfi.generate import main
sys.argv = ['generate', '--n-mothers', '20000', '--seed', '20261126']
main()
"
```

## 5. Labels

The dataset does not contain explicit prediction labels. Delivery method (MSD401.DeliveryMethodCode) serves as the primary outcome for the downstream C-section study. It is derived from the patient state's conditional sampling chain (ethnicity, presentation, parity, previous CS, pre-eclampsia, gestation) before any other table content is generated. Labels and content share a seeded RNG but are structurally independent.

## 6. Coherence

A single per-patient state object drives all 30 tables. The ordered conditional sampling chain:

```
ethnicity -> age -> parity -> BMI -> plurality -> smoking -> GDM -> pre-eclampsia ->
gestation -> presentation -> delivery_method -> onset_of_labour ->
labour interventions -> blood_loss -> outcome -> baby details -> dates -> contacts
```

Plurality is sampled early because it changes pre-eclampsia risk, gestation, mode of birth and birth weight.

Cross-table links asserted (all 27 parent-child links are defined in `constraints.TABLE_LINKS` and checked for orphan rows):
- `LPIDMother`: MSD001 -> MSD002, MSD003, MSD004, MSD101
- `PregnancyID`: MSD101 -> MSD102-MSD109, MSD201, MSD301, MSD501
- `CareConID`: MSD201 -> MSD202; `CareActIDMother`: MSD202 -> MSD203
- `LabourDeliveryID`: MSD301 -> MSD302, MSD401
- `LPIDBaby`: MSD401 -> MSD402-MSD405; `CareActIDBaby`: MSD405 -> MSD406
- `HospProvSpellNum`: MSD501 -> MSD502-MSD504
- Coded clinical entries follow patient state: e.g. every CS delivery has exactly one CS procedure in MSD302, smoking findings in MSD109 and MSD202 agree, pre-eclampsia raises BP from 28 weeks
- Gestation, delivery date, and outcome are consistent across all tables for a given pregnancy
- BirthsPerLabandDel in MSD301 matches actual MSD401 row count

Fidelity traded for coherence: delivery method weights were reduced ~22% from published marginals to prevent conditional adjustment stacking from inflating CS rates above published figures.

---

## 7. Evaluation -- fidelity

Evaluation run: 2026-12-07. Scripts: `generators/msds_medfi/evaluate.py` (constraint-driven via `constraints.py`) and `generators/msds_medfi/clinical_coding_checks.py` (CC01-CC08). All checks run programmatically against the generated data at `data/msds_medfi/`. Results: `data/msds_medfi/evaluation_results.json` (60 checks: 53 GREEN, 7 AMBER, 0 RED).

Visual aids (generated, not committed): `data/msds_medfi/patient_journey.html` (`patient_journey.py`): a scenario picker over 19 scenarios (delivery routes, complications, babies and outcomes incl. the deliberate maternal death, ethnic groups), up to 3 real pregnancies each, every one traced through all linked tables with link integrity per edge; the view is kept in the URL hash; and `data/msds_medfi/coded_events_analysis.html` (code distribution per clinical table; `coded_events.py`).

### RAG summary

| Level | Scope | Test | RAG | Result |
|-------|-------|------|-----|--------|
| L0 | Schema conformance | All 30 tables have columns matching TOS v2.0.31; all M-fields non-null; generator refuses to write keys that are not TOS columns | 🟢 | 60/60 pass |
| L0 | Cross-table FK | All 27 parent-child links resolve (no orphan rows) | 🟢 | 27/27 links pass |
| L1 | Univariate: EthnicCategoryMother | Hellinger distance vs NHS Maternity Statistics 2022-23 (Green < 0.1) | 🟢 | H = 0.0134 |
| L1 | Univariate: DeliveryMethodCode | Hellinger distance vs NMPA 2023 weighted average (Green < 0.1) | 🟢 | H = 0.0518 |
| L1 | Univariate: PregOutcome | Hellinger distance vs ONS 2022 (Green < 0.1) | 🟢 | H = 0.0060 |
| L1 | Missingness: EthnicCategoryMother | Missingness within 5pp of 10% (Green < 5pp, Amber 5-15pp, Red > 15pp) | 🟡 | 18.0% (8.0pp off) |
| L1 | Missingness: BabyFirstFeedIndCode | Missingness within 5pp of 15% | 🟡 | 22.9% (7.9pp off) |
| L1 | Missingness: SkinToSkinContact1HourInd | Missingness within 5pp of 15% | 🟡 | 21.4% (6.4pp off) |
| L1 | Missingness: LastMenstrualPeriodDate | Missingness within 5pp of 5% | 🟡 | 14.8% (9.8pp off) |
| L1 | Missingness: FolicAcidSupplement | Missingness within 5pp of 8% | 🟡 | 15.5% (7.5pp off) |
| L2 | Multivariate: ethnicity x delivery | Cramer's V for EthnicCategoryMother x DeliveryMethodCode > 0 | 🟢 | V = 0.038 |
| L2 | Multivariate: presentation x delivery | Cramer's V for FetusPresentation x DeliveryMethodCode > 0.05 | 🟢 | V = 0.119 |
| L2 | Provider completeness variance | Per-provider ObsValue missingness (observation rows only) variance > 0 | 🟢 | 50 providers, mean 19.0%, var 90.3 |
| L3 | Clinical: gestation | All GestationLengthBirth values in 154-301 days (22-43 weeks) | 🟢 | 0 violations |
| L3 | Clinical: stillbirth-death date | Stillbirth (PregOutcome 02-04) -> PersonDeathDateBaby populated | 🟢 | PASS |
| L3 | Clinical: onset-delivery | LabourOnsetMethod=2 -> DeliveryMethodCode not in {0,1,2,3,4} | 🟢 | PASS |
| L3 | Clinical: booking < delivery | AntenatalAppDate < PersonBirthDateBaby for all pregnancies | 🟢 | PASS |
| L3 | Clinical: discharge >= admission | DischDateHospProvSpell >= StartDateHospProvSpell | 🟢 | PASS |
| L3 | Clinical: births count | MSD301.BirthsPerLabandDel == count(MSD401 rows) per LabourDeliveryID | 🟢 | PASS |
| L3 | Clinical: NHS number range | NHSNumberMother starts with '999' (synthetic test range) | 🟢 | PASS |
| L3 | Clinical: maternal death (XR07) | PersonDeathDateMother populated <-> discharge method 4 (died) in MSD301 and MSD501 | 🟢 | PASS (1 deliberately included death, consistent in all three tables) |
| Fairness | Representation | 5-group Hellinger vs census (Green < 0.1, Amber 0.1-0.3, Red > 0.3) | 🟡 | H = 0.170 |
| Fairness | CS disparity | Per-group CS rate within 20% of NMPA published rate | 🟢 | Worst: 12.4% (Black) |
| Fairness | Intersectional coverage | All 30 ethnicity x age-band intersections populated | 🟢 | All 30 populated |
| L3 | Coding: coded population (CC01) | MSD202, MSD302, MSD405: every row carries a coded entry (Green >= 99%); MSD003, MSD105, MSD106, MSD404 coded field populated (Green > 95%) | 🟢 | 100% in all 7 |
| L3 | Coding: scheme/code consistency (CC02) | Scheme set if and only if code set (MSD109, MSD202, MSD302, MSD405) | 🟢 | 0 mismatches in all 4 |
| L3 | Coding: UCUM units (CC03) | Every observation with a value has a UCUM unit (MSD109, MSD202, MSD302, MSD405) | 🟢 | 0 missing in all 4 |
| L0 | Coding: SNOMED validity (CC04) | Unique codes validated against NHS ontology FHIR server | 🟡 | Server unreachable from this environment; 55 codes from a hand-curated lookup (accepted) |
| L3 | Coding: code variety (CC05) | Each coded field in activity / diagnosis tables uses >= 3 distinct codes | 🟢 | 10/10 fields (3-10 codes each) |
| L3 | Coherence: CS procedures (CC06) | Labours with a CS procedure = labours with CS delivery (Green +-5%) | 🟢 | 5,840 vs 5,840 (ratio 1.000) |
| L3 | Coherence: epidural rate (CC06) | Epidural procedures per delivery (Green 20-50%) | 🟢 | 45.1% |
| L3 | Coherence: pre-eclampsia rate (CC06) | MSD109 pre-eclampsia finding per pregnancy (Green 1.5-6%) | 🟢 | 4.2% |
| L3 | Coherence: GDM rate (CC06) | MSD109 GDM finding per pregnancy (Green 3-10%) | 🟢 | 6.5% |
| L3 | Coherence: systolic BP range (CC06) | MSD202 systolic BP in 80-200 mm[Hg] (Green < 1% outside) | 🟢 | 0 of 118,642 outside |
| L3 | Coding: Master* derived codes (CC07) | MasterSnomedCT* equals the submitted code when scheme = SNOMED CT (MSD109, MSD202, MSD302, MSD405) | 🟢 | 100% in all 4 |
| L3 | Coding: MSD108 scheme (CC08) | SituationScheme = '04' (SNOMED CT) | 🟢 | 8,161/8,161 |

RAG bands per `fidelity.md`: Hellinger <0.1 Green, 0.1-0.3 Amber, >0.3 Red. Missingness within 5pp Green, 5-15pp Amber, >15pp Red. Disparity deviation within 20% Green, 20-50% Amber, >50% Red. Clinical coding bands as stated per row; they are internal consistency rules, not published comparators.

### Exceptions (Amber and Red)

| Field / pair | Metric | Value | RAG | Issue |
|--------------|--------|-------|-----|-------|
| MSD001.EthnicCategoryMother | Missingness rate | 18.0% vs 10% published | 🟡 | 8.0pp above published; driven by provider-level correlated missingness in patient_reported cluster |
| MSD401.BabyFirstFeedIndCode | Missingness rate | 22.9% vs 15% published | 🟡 | 7.9pp above published; baby_detail cluster missingness slightly over-tuned |
| MSD401.SkinToSkinContact1HourInd | Missingness rate | 21.4% vs 15% published | 🟡 | 6.4pp above published; same cluster as BabyFirstFeedIndCode |
| MSD101.LastMenstrualPeriodDate | Missingness rate | 14.8% vs 5% published | 🟡 | 9.8pp above; booking_clinical cluster rates too aggressive |
| MSD101.FolicAcidSupplement | Missingness rate | 15.5% vs 8% published | 🟡 | 7.5pp above; same cluster |
| Fairness: 5-group representation | Hellinger | 0.170 | 🟡 | "Other" group shows synth=3.2% vs pub=6.5%. This is a measurement artefact: published 6.5% includes all non-White/Asian/Black/Mixed, while the synthetic data correctly classifies "Not stated" (4.0%) and "Not known" (1.0%) as separate categories per NHS coding rules. When these are included as "Other", representation aligns |
| CC04 SNOMED validity | External validation | Not run | 🟡 | The NHS terminology server needs network access and registered credentials; accepted by the user as AMBER. Codes come from `distributions.SNOMED_CODES`, hand-curated; the two added in iteration 2 (body temperature 386725007, pulse rate 78564009) should be checked in the SNOMED browser |

### Detail

**L0 -- Schema conformance.**
All 30 tables have exact column counts matching TOS v2.0.31. 87 Mandatory fields are never NULL. 191 Required fields populated subject to missingness. 499 Derived fields handled per TOS derivation notes (boilerplate IDs generated, computable fields computed, MasterSnomedCT* populated from the submitted SNOMED code, other crosswalks left empty). Since iteration 2 the writer fails if a builder emits a key that is not a TOS column; this caught 16 tables writing misnamed columns that `csv.DictWriter(extrasaction="ignore")` had been silently dropping. Code list validation found some site-code format mismatches (OrgSiteID values use synthetic provider codes not in the national code list, which is expected for synthetic data) and FetalOrder uses numeric "1" rather than the range format "1-15" (cosmetic, functionally correct).

**L1 -- Univariate distributions.**
Three primary distributions checked via Hellinger distance against published statistics:

| Distribution | Hellinger | RAG | Notes |
|--------------|-----------|-----|-------|
| Ethnicity (16-group) | 0.0134 | GREEN | All 18 categories present and proportionate |
| Delivery method (10-code) | 0.0518 | GREEN | Total CS rate 29.8% per baby (target ~29%); multiples are 66.5% CS |
| Pregnancy outcome | 0.0060 | GREEN | Live birth 99.50%, stillbirth 0.50% |

Missingness rates deviate from published figures by 6-11pp for 5 fields (all AMBER). The provider-level correlated missingness model uses Beta-distributed quality scores per cluster, which creates realistic inter-provider variation but overshoots national averages for some clusters. The booking_clinical and baby_detail clusters are the main offenders.

**L2 -- Multivariate associations.**

| Association | Metric | Value | Expected | Result |
|-------------|--------|-------|----------|--------|
| Ethnicity x Delivery method | Cramer's V | 0.038 | >0 (known) | Present, confirming conditional sampling preserves the ethnicity-CS link |
| Presentation x Delivery method | Cramer's V | 0.119 | >0.1 (strong) | Strong, confirming breech/transverse drives CS |
| Provider completeness variance | Variance of per-provider miss rates | 90.3 | >0 | Non-zero, confirming provider-level missingness is heterogeneous. Measured on MSD109 observation rows only (finding rows have no ObsValue by design) |

Gower mode collapse check was not run (no implementation available). Pearson correlation for continuous pairs was not run (no continuous paired fields with published comparators).

**L3 -- Clinical plausibility.**
7 deterministic rules checked:

| Rule | Result |
|------|--------|
| Stillbirth implies death date present | PASS |
| No-labour onset implies CS delivery (not vaginal) | PASS |
| Booking date before delivery date | PASS |
| Gestation 22-43 weeks (154-301 days) | PASS (constraint RC01 enforced) |
| Discharge date >= admission date | PASS |
| BirthsPerLabandDel matches MSD401 count | PASS |
| All NHS numbers in 999 test range | PASS |
| Maternal death date <-> discharge method "died" in MSD301 and MSD501 | PASS |

Gestation range check now passes after adding constraint RC01 (154-301 days) to `constraints.py` and enforcing it via `clamp()` in `state_builder.py`. The original bug (109 records, 0.5%) was at the upper boundary: week 43 mothers got extra days (1-6) pushing total beyond 301 days.

**L3 -- Clinical coding.**
Each activity row (MSD202, MSD302, MSD405) is one coded clinical entry: a procedure (ProcedureScheme 06), a finding (FindingScheme 04) or an observation (ObsScheme 03 + ObsValue + UCUMUnit). Content per table:

| Table | Coded content | Distinct codes |
|-------|---------------|----------------|
| MSD202 | BP (systolic/diastolic), weight, fundal height (>= 24 wk), fetal heart rate (>= 12 wk), smoking status, dating scan, anomaly scan, GTT (GDM) | 5 obs, 3 findings, 3 procedures |
| MSD302 | Delivery procedure (CS / forceps / ventouse), epidural or spinal, episiotomy, induction, ARM, oxytocin, active third stage; temperature, pulse, fetal heart rate (1-3 sets), blood loss; perineal outcome | 4 obs, 3 findings, 10 procedures |
| MSD109 | BMI, weight, height, BP at booking; smoking status, GDM, pre-eclampsia findings | 5 obs, 5 findings |
| MSD405 | Apgar 1 and 5 min, birth weight, head circumference; vitamin K, blood spot, hearing screen | 4 obs, 3 procedures |
| MSD003 / MSD404 | Social circumstances; neonatal diagnoses (jaundice, prematurity, low birth weight, respiratory distress, hypoglycaemia) | 5 / 5 |

Missingness never splits a coded entry: code and scheme are always present, ObsValue and UCUMUnit go missing together (provider `observations` completeness), and whole MSD202/MSD405 rows are dropped to model under-recording (provider `clinical_coding` completeness, ~17% on average). MSD302 rows are not dropped, so delivery coding stays aligned with MSD401 (CC06 ratio 1.000).

The epidural rate (45.1%) sits inside the Green band but above the ~38% cited for NHS maternity units; it is driven by `_sample_epidural` (30% spontaneous vaginal, 70% instrumental, 60% CS) and has not been calibrated against a published figure.

**Fairness.**
Checked: ethnicity (5-group and 16-group). Protected characteristic source: NHS ethnic categories.

CS rate disparity preservation (NMPA 2023 as comparator):

| Group | Synth CS rate | Published CS rate | Deviation | RAG |
|-------|--------------|-------------------|-----------|-----|
| White | 27.9% | 29% | 3.8% | GREEN |
| Asian | 34.5% | 32% | 7.8% | GREEN |
| Black | 38.2% | 34% | 12.4% | GREEN |
| Mixed | 30.5% | 31% | 1.6% | GREEN |
| Other | 34.3% | 33% | 3.9% | GREEN |

Rates are per baby, so twin caesareans count twice. Per pregnancy, singletons only: White 26.7%, Asian 32.9%, Black 36.6%, Mixed 30.7%, Other 32.3%.

Black CS calibration (iteration 3): the conditional adjustments (presentation, previous CS, pre-eclampsia, gestation) pushed Black singleton CS to 37.2% on average against NMPA 34%, a structural overshoot rather than noise (iteration 2 showed 40.9% per baby, 20.4% deviation, AMBER). A state-only simulation over three further seeds compared CS-weight factors 1.0 / 0.93 / 0.88 (37.2% / 35.4% / 34.3%); 0.88 was applied to codes 7 and 8 in `ethnicity.DELIVERY_METHOD_BY_GROUP["Black"]`. The remaining gap at this seed (36.6% singleton, 38.2% per baby) is within sampling noise for ~900 pregnancies (95% CI about +-3pp). Note the three simulation seeds overlap heavily (per-mother seed = master seed + mother id), so they behave like one cohort.

Stillbirth disparity (MBRRACE-UK 2024 as comparator):

| Group | Synth rate | Synth ratio vs White | Published ratio | Count |
|-------|-----------|---------------------|-----------------|-------|
| White | 0.46% | 1.00x | 1.00x | 54/11,868 |
| Asian | 0.61% | 1.33x | 1.57x | 12/1,982 |
| Black | 0.65% | 1.43x | 2.29x | 6/924 |
| Mixed | 0.63% | 1.38x | 1.29x | 3/479 |
| Other | 0.91% | 1.99x | 1.43x | 5/551 |

Stillbirth disparity ratios are attenuated compared to published figures for Asian and Black groups. At 20,000 mothers with ~0.5% stillbirth rate, minority group counts are small (3-12 events), so point estimates have wide confidence intervals. The direction of disparity (Black > Asian > White) is preserved.

Intersectional coverage: all 30 cells in the ethnicity (5-group) x age-band (6 bands) matrix are populated.

Advisory fairness checks not run: conditional equity (CS rate by ethnicity controlling for clinical risk factors), missingness equity (whether missingness rates differ by ethnic group). These would require a more detailed multivariate analysis.

---

## 8. Evaluation -- utility

TSTR (train-on-synthetic, test-on-real) cannot run: no real data was used or is available for comparison. Downstream utility is unproven.

Discriminator AUC was not computed (requires real data as comparator).

The dataset's intended use is pipeline/codebase testing, not model training. For this use case, schema conformance and the presence of ethnic disparity signal in the CS rate are the primary utility indicators -- both are confirmed.

---

## 9. Evaluation -- privacy and disclosure

**Seeding case: from intelligence.** No real patient data was used at any generation stage. No real records were pasted into LLM prompts. No LLM was used for data generation (pure Python with seeded RNG). All identifiers use synthetic ranges:

- NHS numbers: 999 test range (structurally impossible to collide with real numbers)
- Provider codes: synthetic codes not matching real NHS trusts
- Names and postcodes: Faker-generated, en_GB locale

No free text was generated. No LLM-generated content that could surface memorised training data.

Privacy stance: **low risk by construction**. The generator has no mechanism to reproduce or approximate a real person's record. Post-hoc comparison against real data (membership inference, exact-match) would introduce the very data dependency the from-intelligence approach avoids; these checks structurally do not apply.

Checks not run (and why):
- Membership inference: requires real data; structurally inapplicable to from-intelligence data
- Attribute inference: requires real data; structurally inapplicable
- Exact-match: requires real data; structurally inapplicable
- TAPAS/adversarial audit: requires real data; structurally inapplicable
- Free-text leakage: no free text in dataset

Conclusion: **low risk by construction** -- safe to share for the stated purpose (codebase testing). Re-check if any downstream use involves linking to real records or if LLM-generated free text is added.

---

## 10. Limitations

1. **Medium fidelity**: conditional sampling reproduces marginal and first-order conditional distributions but does not model higher-order interactions or temporal dynamics within a pregnancy.
2. **Gestation edge case (resolved)**: Previously 109 records (0.5%) had gestation above 301 days (week 43 + extra days). Fixed via constraint RC01 in `constraints.py` — `clamp()` now enforces 154-301 range in `state_builder.py`. Re-generated and verified: 0 violations.
3. **Missingness rates elevated (L1 AMBER)**: 5 R-fields have missingness rates 6-11pp above published figures. The provider-level Beta-distributed completeness model overshoots for the booking_clinical and baby_detail clusters. Tuning the Beta parameters would bring these closer to published rates.
4. **Representation gap (Fairness AMBER)**: The "Other" 5-group appears underrepresented when "Not stated" and "Not known" are excluded from it. This is a classification artefact -- the 16-group distribution matches published statistics.
5. **Stillbirth disparity attenuation**: Minority group stillbirth ratios are lower than published MBRRACE-UK ratios. With ~100 total stillbirths at 20,000 mothers, group-level counts are too small (6-12 events) for stable ratio estimates.
6. **Small ethnic subgroups**: at 20,000 mothers, some groups have very small counts (Chinese ~138, Mixed White/Black African ~67). Point estimates for these groups have wide confidence intervals.
7. **Provider missingness**: calibrated to published DQ dashboard ranges but not validated against real per-provider data. Truly validated provider-level missingness requires real comparator data (High fidelity).
8. **SNOMED vocabulary**: 55 distinct concept IDs from a hand-curated lookup (`distributions.SNOMED_CODES`), covering the common antenatal, intrapartum and neonatal entries. Real submissions use a much wider vocabulary, local variation in what is coded, and free-text-derived codes. Codes are not validated against the NHS terminology server (CC04 AMBER).
9. **D-field crosswalks**: MasterSnomedCT* fields are populated from the submitted SNOMED code. Map* and ICD-10/OPCS-4 crosswalk fields remain NULL; real submissions would have them populated by NHSE derivation.
10. **Contact scheduling**: follows the NICE NG201 template plus an anomaly-scan appointment at 18-20 weeks; real data shows much more variation in contact timing and frequency.
11. **No free text**: clinical notes, referral letters, and other free-text fields are not generated.
12. **Utility unproven**: without real data for TSTR, downstream model performance on this synthetic data is unknown. The dataset is suitable for pipeline testing and code validation, not for training models intended to generalise to real populations.
13. **Multiple pregnancies -- assumptions**: plurality rates, gestation bands and birthweight bands are from ONS 2022. Four parts are assumptions, set in `distributions.py`:
    - the split of each gestation band into single weeks (shaped by NICE NG137 planned-birth timing);
    - the planned-CS share for eligible twins (45%);
    - the pre-eclampsia multiplier (x2);
    - presentation reusing the singleton table.

    Delivery method is recorded once per pregnancy, so "twin 1 vaginal, twin 2 CS" never occurs. Chorionicity is not modelled. A twin CS before 36 weeks (before NICE planned-birth timing) is coded as emergency (DeliveryMethodCode 8).
14. **Fetal-level activity rows**: antenatal and labour activity rows use `FetalOrder` 1 and one fetal heart rate per reading, even in multiple pregnancies.
15. **Epidural rate** (45%) is not calibrated to a published figure (see L3 clinical coding).
16. **Deliberate maternal death**: the single maternal death (LP00001365, PregnancyID PG00001365) is a forced inclusion so that downstream code paths for maternal death are exercised. It does not represent the true rate (1 per 20,000 = 5 per 100,000, against 9.7 per 100,000 published). It is placed on a mother with a major PPH (1,050 mL after elective CS) and recorded consistently: MSD001 death date = MSD301/MSD501 discharge date, discharge method 4, destination 79. No cause of death is recorded (MSDS has no cause field). Do not use this dataset to estimate maternal mortality. Set `config.FORCED_MATERNAL_DEATHS = 0` to remove it.
17. **Postpartum haemorrhage prevalence**: 35% of pregnancies carry a PPH diagnosis because PPH is defined as blood loss >= 500 mL and the CS blood-loss distribution has a mean of 500 mL. Not yet checked against a published rate.

### Correction history

| Iteration | RED resolved | Fix applied |
| --- | --- | --- |
| 1 | RC01 gestation range | Added `constraints.py` with RC01 (154-301 days). `state_builder.py` now clamps via `RANGE_BY_FIELD["gestation_days"]`. |
| 2 | 10 RED after adding SNOMED coding (CC02 x4, CC03, CC05, CC06, CC07 x3) plus two untested orphan tables | (a) Missingness no longer blanks code/scheme columns independently; value+unit blank together, whole activity rows drop. (b) Master* columns renamed to TOS names; writer now rejects non-TOS keys (found 16 tables with misnamed columns, incl. lost MSD103 gestational age and MSD108 Master code). (c) MSD203/MSD406 built from real parent activity IDs (were 100% orphaned); FK check extended from 4 to 27 links with orphan-row counts. (d) MSD109 smoking recorded as a finding; "not stated" no longer coded as ex-smoker. (e) Checker fixes: pre-eclampsia denominator, CS check read DeliveryMethodCode from the wrong table and never ran, provider variance counted finding rows. (f) Labour temperature/pulse/fetal HR added. (g) Anomaly-scan appointment added (the 18-22 wk rule could never fire). (h) Multiple-pregnancy model from ONS 2022 + NICE NG137; twin rate corrected from 2.6% to age-specific ONS rates (1.46% overall). |
| 3 | CS disparity AMBER (Black 20.4%) | Black CS weights (codes 7, 8) x0.88, calibrated by simulation (37.2% -> 34.3% expected); now 12.4% deviation, GREEN. Also: twin CS before 36 weeks coded as emergency; one maternal death deliberately included; MSD501 discharge method 4 restricted to the deceased mother (the random draw had given ~0.1% of living mothers a "died" spell); new rule XR07 checks death coding across MSD001/MSD301/MSD501. |

### Recommended next steps

- Check the PPH prevalence (limitation 17) and epidural rate (limitation 15) against published figures
- Tune Beta parameters in `providers.py` to reduce missingness overshoot for booking_clinical and baby_detail clusters (5 AMBER missingness results)
- Check the two new SNOMED codes (386725007, 78564009) in the SNOMED browser
- Clinician review of a sample of records for clinical plausibility beyond automated rules, starting from `patient_journey.html`
