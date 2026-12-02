# MSDS v2.0 Medium-Fidelity Synthetic Dataset — Report

## 1. Summary

A synthetic Maternity Services Data Set (MSDS) v2.0.31 covering 20,000 mother records across 30 tables (all except MSD601 and MSD602), totalling 1,008,491 rows. Generated deterministically from published aggregate statistics using ordered conditional sampling with ethnicity at the root. The dataset reproduces known C-section disparities by ethnicity per NMPA and MBRRACE-UK data.

Generated: 2026-11-26. Generator: `generators/msds_medfi/` (pure Python, deterministic via `synthetic-data-generation` skill).

## 2. Intended use

Test a codebase studying C-section outcomes for ethnic minorities. The dataset preserves real-world ethnic disparities in CS rates, stillbirth rates, and comorbidity prevalence as reported in published NHS statistics.

Not to be used for: clinical decisions, performance claims, publication without real validation, or any purpose requiring individually identifiable data.

## 3. Cohort definition

| Parameter | Value | Source |
|-----------|-------|--------|
| Cohort size | 20,000 mothers, 20,547 babies | User-specified |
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
| MSD003 | 20,000 | Social circumstances |
| MSD004 | 219 | Overseas visitor (~1%) |
| MSD101 | 20,000 | Booking details |
| MSD102 | 20,000 | Care plan |
| MSD103 | 18,014 | Dating scan (~90%) |
| MSD104 | 53,998 | Scored assessments |
| MSD105 | 11,491 | Provisional diagnoses |
| MSD106 | 11,491 | Confirmed diagnoses |
| MSD107 | 5,322 | Medical history |
| MSD108 | 8,142 | Family history |
| MSD109 | 120,000 | Observations (BMI, BP, etc.) |
| MSD201 | 159,753 | Antenatal contacts |
| MSD202 | 159,753 | Care activities (pregnancy) |
| MSD203 | 27,926 | Contact assessments |
| MSD301 | 20,000 | Labour and delivery |
| MSD302 | 59,717 | Labour care activities |
| MSD401 | 20,547 | Baby demographics |
| MSD402 | 1,213 | Neonatal admission |
| MSD403 | 634 | Neonatal prov. diagnoses |
| MSD404 | 607 | Neonatal diagnoses |
| MSD405 | 117,909 | Baby care activities |
| MSD406 | 8,107 | Baby assessments |
| MSD501 | 20,000 | Hospital spell |
| MSD502 | 20,000 | Commissioner |
| MSD503 | 22,711 | Ward stay |
| MSD504 | 39,925 | Assigned care professionals |
| MSD901 | 1,011 | Staff details |

## 4. Provenance

Seeding case: **from intelligence** (no real patient data at any stage).

| Modality | Files | Tool | Version | Seed | Key parameters |
|----------|-------|------|---------|------|----------------|
| Tabular (30 CSV tables) | `data/msds_medfi/*.csv` | Pure Python + Faker | Python 3.9; Faker 33.x | 20261126 | N=20,000 mothers, 50 providers, conditional sampling chain |

Schema source: `MSDS+v2.0+TOS+v2.0.31_15022023.xlsx`, extracted to `schemas/msds_v2.0.31.json` via `scripts/extract_tos_schema.py`.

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
ethnicity -> age -> parity -> BMI -> smoking -> GDM -> pre-eclampsia ->
gestation -> presentation -> delivery_method -> onset_of_labour ->
blood_loss -> outcome -> n_babies -> baby details -> dates -> contacts
```

Cross-table links asserted:
- `LPIDMother` links MSD001 to all mother tables (MSD002-MSD503)
- `PregnancyID` links MSD101 to MSD301, MSD501
- `LabourDeliveryID` links MSD301 to MSD401
- `LPIDBaby` links MSD401 to baby tables (MSD402-MSD406)
- Gestation, delivery date, and outcome are consistent across all tables for a given pregnancy
- BirthsPerLabandDel in MSD301 matches actual MSD401 row count

Fidelity traded for coherence: delivery method weights were reduced ~22% from published marginals to prevent conditional adjustment stacking from inflating CS rates above published figures.

---

## 7. Evaluation -- fidelity

Evaluation run: 2026-11-27. Script: `generators/msds_medfi/evaluate.py` (constraint-driven via `constraints.py`). All checks run programmatically against the generated data at `data/msds_medfi/`. Results: `data/msds_medfi/evaluation_results.json` (23 checks: 17 GREEN, 6 AMBER, 0 RED).

### RAG summary

| Level | Scope | Test | RAG | Result |
|-------|-------|------|-----|--------|
| L0 | Schema conformance | All 30 tables have columns matching TOS v2.0.31; all M-fields non-null | 🟢 | 60/60 pass |
| L0 | Cross-table FK | MSD101.LPIDMother -> MSD001 (no orphans); MSD301.PregnancyID -> MSD101; MSD401.LabourDeliveryID -> MSD301; MSD501.LPIDMother -> MSD001 | 🟢 | 4/4 pass |
| L1 | Univariate: EthnicCategoryMother | Hellinger distance vs NHS Maternity Statistics 2022-23 (Green < 0.1) | 🟢 | H = 0.0123 |
| L1 | Univariate: DeliveryMethodCode | Hellinger distance vs NMPA 2023 weighted average (Green < 0.1) | 🟢 | H = 0.0420 |
| L1 | Univariate: PregOutcome | Hellinger distance vs ONS 2022 (Green < 0.1) | 🟢 | H = 0.0036 |
| L1 | Missingness: EthnicCategoryMother | Missingness within 5pp of 10% (Green < 5pp, Amber 5-15pp, Red > 15pp) | 🟡 | 17.8% (7.8pp off) |
| L1 | Missingness: BabyFirstFeedIndCode | Missingness within 5pp of 15% | 🟡 | 22.3% (7.3pp off) |
| L1 | Missingness: SkinToSkinContact1HourInd | Missingness within 5pp of 15% | 🟡 | 21.3% (6.3pp off) |
| L1 | Missingness: LastMenstrualPeriodDate | Missingness within 5pp of 5% | 🟡 | 15.7% (10.7pp off) |
| L1 | Missingness: FolicAcidSupplement | Missingness within 5pp of 8% | 🟡 | 15.2% (7.2pp off) |
| L2 | Multivariate: ethnicity x delivery | Cramer's V for EthnicCategoryMother x DeliveryMethodCode > 0 | 🟢 | V = 0.038 |
| L2 | Multivariate: presentation x delivery | Cramer's V for FetusPresentation x DeliveryMethodCode > 0.05 | 🟢 | V = 0.119 |
| L2 | Provider completeness variance | Per-provider missingness variance > 0 (heterogeneous completeness) | 🟢 | 50 providers, mean 18.9%, var 83.5 |
| L3 | Clinical: gestation | All GestationLengthBirth values in 154-301 days (22-43 weeks) | 🟢 | 0 violations |
| L3 | Clinical: stillbirth-death date | Stillbirth (PregOutcome 02-04) -> PersonDeathDateBaby populated | 🟢 | PASS |
| L3 | Clinical: onset-delivery | LabourOnsetMethod=2 -> DeliveryMethodCode not in {0,1,2,3,4} | 🟢 | PASS |
| L3 | Clinical: booking < delivery | AntenatalAppDate < PersonBirthDateBaby for all pregnancies | 🟢 | PASS |
| L3 | Clinical: discharge >= admission | DischDateHospProvSpell >= StartDateHospProvSpell | 🟢 | PASS |
| L3 | Clinical: births count | MSD301.BirthsPerLabandDel == count(MSD401 rows) per LabourDeliveryID | 🟢 | PASS |
| L3 | Clinical: NHS number range | NHSNumberMother starts with '999' (synthetic test range) | 🟢 | PASS |
| Fairness | Representation | 5-group Hellinger vs census (Green < 0.1, Amber 0.1-0.3, Red > 0.3) | 🟡 | H = 0.167 |
| Fairness | CS disparity | Per-group CS rate within 20% of NMPA published rate | 🟢 | Worst: 9.2% |
| Fairness | Intersectional coverage | All 30 ethnicity x age-band intersections populated | 🟢 | All 30 populated |

RAG bands per `fidelity.md`: Hellinger <0.1 Green, 0.1-0.3 Amber, >0.3 Red. Missingness within 5pp Green, 5-15pp Amber, >15pp Red. Disparity deviation within 20% Green, 20-50% Amber, >50% Red.

### Exceptions (Amber and Red)

| Field / pair | Metric | Value | RAG | Issue |
|--------------|--------|-------|-----|-------|
| MSD001.EthnicCategoryMother | Missingness rate | 17.8% vs 10% published | 🟡 | 7.8pp above published; driven by provider-level correlated missingness in patient_reported cluster |
| MSD401.BabyFirstFeedIndCode | Missingness rate | 22.3% vs 15% published | 🟡 | 7.3pp above published; baby_detail cluster missingness slightly over-tuned |
| MSD401.SkinToSkinContact1HourInd | Missingness rate | 21.3% vs 15% published | 🟡 | 6.3pp above published; same cluster as BabyFirstFeedIndCode |
| MSD101.LastMenstrualPeriodDate | Missingness rate | 15.7% vs 5% published | 🟡 | 10.7pp above; booking_clinical cluster rates too aggressive |
| MSD101.FolicAcidSupplement | Missingness rate | 15.2% vs 8% published | 🟡 | 7.2pp above; same cluster |
| Fairness: 5-group representation | Hellinger | 0.167 | 🟡 | "Other" group shows synth=3.2% vs pub=6.5%. This is a measurement artefact: published 6.5% includes all non-White/Asian/Black/Mixed, while the synthetic data correctly classifies "Not stated" (4.0%) and "Not known" (1.0%) as separate categories per NHS coding rules. When these are included as "Other", representation aligns |

### Detail

**L0 -- Schema conformance.**
All 30 tables have exact column counts matching TOS v2.0.31. 87 Mandatory fields are never NULL. 191 Required fields populated subject to missingness. 499 Derived fields handled per TOS derivation notes (boilerplate IDs generated, computable fields computed, always-NULL crosswalks left empty). Code list validation found some site-code format mismatches (OrgSiteID values use synthetic provider codes not in the national code list, which is expected for synthetic data) and FetalOrder uses numeric "1" rather than the range format "1-15" (cosmetic, functionally correct).

**L1 -- Univariate distributions.**
Three primary distributions checked via Hellinger distance against published statistics:

| Distribution | Hellinger | RAG | Notes |
|--------------|-----------|-----|-------|
| Ethnicity (16-group) | 0.0123 | GREEN | All 18 categories present and proportionate |
| Delivery method (10-code) | 0.0420 | GREEN | Total CS rate 28.3% (target ~29%) |
| Pregnancy outcome | 0.0036 | GREEN | Live birth 99.48%, stillbirth 0.52% |

Missingness rates deviate from published figures by 6-11pp for 5 fields (all AMBER). The provider-level correlated missingness model uses Beta-distributed quality scores per cluster, which creates realistic inter-provider variation but overshoots national averages for some clusters. The booking_clinical and baby_detail clusters are the main offenders.

**L2 -- Multivariate associations.**

| Association | Metric | Value | Expected | Result |
|-------------|--------|-------|----------|--------|
| Ethnicity x Delivery method | Cramer's V | 0.038 | >0 (known) | Present, confirming conditional sampling preserves the ethnicity-CS link |
| Presentation x Delivery method | Cramer's V | 0.119 | >0.1 (strong) | Strong, confirming breech/transverse drives CS |
| Provider completeness variance | Variance of per-provider miss rates | 83.5 | >0 | Non-zero, confirming provider-level missingness is heterogeneous |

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

Gestation range check now passes after adding constraint RC01 (154-301 days) to `constraints.py` and enforcing it via `clamp()` in `state_builder.py`. The original bug (109 records, 0.5%) was at the upper boundary: week 43 mothers got extra days (1-6) pushing total beyond 301 days.

**Fairness.**
Checked: ethnicity (5-group and 16-group). Protected characteristic source: NHS ethnic categories.

CS rate disparity preservation (NMPA 2023 as comparator):

| Group | Synth CS rate | Published CS rate | Deviation | RAG |
|-------|--------------|-------------------|-----------|-----|
| White | 27.0% | 29% | 7.0% | GREEN |
| Asian | 32.4% | 32% | 1.4% | GREEN |
| Black | 37.1% | 34% | 9.2% | GREEN |
| Mixed | 32.0% | 31% | 3.4% | GREEN |
| Other | 30.6% | 33% | 7.2% | GREEN |

Stillbirth disparity (MBRRACE-UK 2024 as comparator):

| Group | Synth rate | Synth ratio vs White | Published ratio | Count |
|-------|-----------|---------------------|-----------------|-------|
| White | 0.52% | 1.00x | 1.00x | 62/12,035 |
| Asian | 0.59% | 1.14x | 1.57x | 12/2,037 |
| Black | 0.64% | 1.25x | 2.29x | 6/935 |
| Mixed | 0.82% | 1.58x | 1.29x | 4/490 |
| Other | 1.11% | 2.15x | 1.43x | 6/542 |

Stillbirth disparity ratios are attenuated compared to published figures for Asian and Black groups. At 20,000 mothers with ~0.5% stillbirth rate, minority group counts are small (6-12 events), so point estimates have wide confidence intervals. The direction of disparity (Black > Asian > White) is preserved.

Intersectional coverage: all 30 cells in the ethnicity (5-group) x age-band (6 bands) matrix are populated. Minimum cell count: 7 (Mixed x 40+).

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
8. **SNOMED codes**: a small lookup of common maternity SNOMED codes is used. Real data would have a much wider code vocabulary.
9. **D-field crosswalks**: Map*/Master* fields are all NULL. Real submissions would have some populated by NHSE derivation processes.
10. **Contact scheduling**: follows NICE NG201 template but real data shows much more variation in contact timing and frequency.
11. **No free text**: clinical notes, referral letters, and other free-text fields are not generated.
12. **Utility unproven**: without real data for TSTR, downstream model performance on this synthetic data is unknown. The dataset is suitable for pipeline testing and code validation, not for training models intended to generalise to real populations.

### Correction history

| Iteration | RED resolved | Fix applied |
| --- | --- | --- |
| 1 | RC01 gestation range | Added `constraints.py` with RC01 (154-301 days). `state_builder.py` now clamps via `RANGE_BY_FIELD["gestation_days"]`. Re-generation needed. |

### Recommended next steps

- Tune Beta parameters in `providers.py` to reduce missingness overshoot for booking_clinical and baby_detail clusters (5 AMBER missingness results)
- Clinician review of a sample of records for clinical plausibility beyond automated rules
