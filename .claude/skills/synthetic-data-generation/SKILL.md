---
name: synthetic-data-generation
description: Generates synthetic healthcare data for AI proof-of-concepts: tabular and EHR records, patient pathways, clinical notes and free text, physiological signals and wearables (ECG, PPG, EEG), speech and dialogue audio, genomics (VCF, genotypes, expression) and medical imaging. Use when asked to generate, synthesise, simulate, mock or fabricate patient data, test data, a synthetic cohort or a demo dataset; when choosing between tools such as Faker, Synthea, SynPath, synthcity, NeuroKit2 or SDialog; and when building from real seed data, from a schema only, or from no seed data at all — including multi-modal cohorts that must stay coherent per patient.
---

# Synthetic healthcare data generation

Read only the reference files the request needs.

The tools tables in `references/` are the recommended inventory. You must ask for user approval if using an unlisted tool.

## Rules

**1. Coherence over per-modality fidelity.** No tool in `references/` coordinates with another.
Generate every modality from one shared patient state, taking the lower per-modality fidelity
where higher would break the shared story.

**2. Labels separate from data.** Derive labels from the patient state before generating the
content that expresses them. Never let one LLM call produce both a narrative and its ground-truth
annotation. Validate against real holdout data where it exists.

**3. Privacy.** Synthetic is not automatically private, especially when fitted to real data.
Nothing leaves the environment without a privacy audit. Do not put real patient data into a tool,
a prompt or a privacy checker.

**4. Environment gate.** Prefer pure-Python, pip-installable tools. Flag Java, Julia, R, GPU,
PyTorch, large model downloads and pinned environments before they become the plan.

**5. Inspiration assets are patterns, not installs.** Where an asset uses a specialist library for
a step, an LLM call or plain Python usually substitutes — that is the point. Each reference file
carries a per-asset entry: pattern, what to copy, what to substitute, what not to inherit,
caveats. For detail an entry lacks, clone under Step 3 or ask the user. Never make a network fetch
part of a generated dataset's method; the target environment may have no outbound access.

**6. Specification-first.** When a technical specification exists for the target dataset (a TOS,
data dictionary, HL7/FHIR profile, schema document), it is the single source of truth for what
the output must contain. Read the entire specification before generating. Extract it into a
machine-readable schema that captures every metadata column, not just field names and types. If the
specification has separate columns for "description" and "derivation/computation rules", the rules
column is the authority for what value to produce — descriptions say what a field IS, derivation
rules say what value it currently HAS. When the two disagree, the rules column wins.

## Local scripts

`scripts/call_llm.py` — the project's LLM entry point, against Foundry-hosted models.

```python
call_llm(prompt, model="...gpt-5-1", temp=0.7, max_attempts=5, chat_history=None) -> str | None
call_llm_async(...)   # same call, semaphore-limited; use for per-patient batches
```

`chat_history` is a flat alternating list `[user, assistant, user, ...]`; the prompt is appended as
the final user message.

- Use it wherever a step needs language rather than a library: narrative text, dialogue, free-text
  fields, and the substitutions in Rule 5.
- **Do not** use it to sample the patient state or derive labels. Those are code with a seeded RNG
  (Rules 1 and 2).
- **It returns `None` when every attempt fails.** Check before writing the result into a record —
  unchecked, `None` lands in the dataset as a string.
- **Output is not reproducible.** No seed is exposed and `temp` defaults to 0.7, so for
  LLM-generated fields report section 4 records model ID and temperature; a seed there would be a
  false claim. Pass `temp=0` when variation is not wanted — it narrows output but does not make it
  reproducible.
- Needs `FOUNDRY_HOSTNAME` and `TOKEN` in `.env`. Smoke-test a single call before any batch:
  retries back off quadratically, so one dead call burns ~9 minutes before returning `None`.

`scripts/extract_tos_schema.py` — parses any NHS TOS Excel into JSON. Use when generating any
TOS-defined dataset (MSDS, MHSDS, HES, ECDS, CSDS, IAPT). Captures field names, types, mandation
levels, national codes, and derivation notes.

## Checklist

Copy this into your response and tick items off as you go. Doing a step implicitly does not tick
its box.

```
Generation progress:
- [ ] 1. Scope agreed with user — dataset, fidelity tier, tables, record count, seeding case, output location, environment/licence risks raised
- [ ] 1a. Technical specification parsed into machine-readable schema (if spec exists); field classifications categorised; ambiguities raised with user
- [ ] 2. Pip-installable options assessed; chosen tool installed in .venv and smoke-tested, or an LLM call judged sufficient
- [ ] 3. Repos cloned to data_repos/ only where pip did not cover it; licence checked, commit SHA recorded
- [ ] 4. Data specification written (or verified against technical spec); every number has a recorded source
- [ ] 5. Patient state sampled in code with a seeded RNG; labels derived from it before any content exists
- [ ] 5a. Missingness modelled — approach agreed (field-level or provider-level), rates sourced, structural NULLs distinguished from stochastic missingness
- [ ] 5b. constraints.py written — RANGE_CONSTRAINTS, CROSS_FIELD_RULES, DISTRIBUTION_TARGETS, MISSINGNESS_TARGETS, FK_CONSTRAINTS
- [ ] 5c. RANGE_CONSTRAINTS enforced in state_builder.py (clamp/truncation for every constrained field)
- [ ] 6. Every modality generated from that state — one clock, per-patient seeds; column counts verified against spec; generator code saved to generators/{dataset}/
- [ ] 7. REPORT.md sections 1-6 written
- [ ] 8a. evaluate.py written with ValidationResult output + evaluation_results.json
- [ ] 8b. All RED results corrected (re-generate, re-evaluate) or accepted by user
- [ ] 8c. REPORT.md sections 7-10 written from evaluation_results.json with 5-column RAG table (Test column)
```

## Step 1 — agree scope and route

Settle modality, seeding case, dataset size and output location before reading anything else. Check
the request against **Not supported** below and raise any gap now, not after generating. Raise
environment and licence risk from the Constraints column here too — a PyTorch or Java dependency
discovered at Step 2 has already shaped the plan.

### Fidelity tiers

Agree the target fidelity tier with the user before generating:

| Tier | Generation | Evaluation | Typical volume |
| --- | --- | --- | --- |
| Low | Schema-correct: valid field names, valid codes, plausible marginals, independent sampling | Schema checks, univariate distributions vs published stats, cross-table FKs | ~200 records |
| Medium | Conditional sampling with clinical dependency chains, rare event cascades, realistic missingness (field-level or provider-level — see Step 5a), representation of protected groups at published prevalence | All low checks plus distance-based metrics (Hellinger, KS, EMD, Cramér's V) against published distributions, missingness rate checks, advisory fairness checks | ~5,000 records |
| High | **A grade, not a generation mode.** Same generator as medium. | All medium checks plus validation against real comparator data (all metrics against real distributions, discriminator AUC, TSTR, DCR, privacy audit) | ~10,000+ records |

High fidelity is earned by evidence, not by generation method. Without real data to compare
against, high fidelity cannot be claimed. Each fidelity tier gets its own output folder (e.g.
`data/{dataset}_lowfi/`, `data/{dataset}_medfi/`).

### Questions to ask before generating

Pre-empt these in the brief to save iterations.

**About the dataset:**
- Which dataset? (exact name, version — "MSDS" is maternity, not mental health)
- Do you have the Technical Output Specification or equivalent schema?
- Which tables do you need?
- What fidelity level? (Low / Medium / High as defined above)
- How many records? (affects whether rare events appear at all)

**About the source material:**
- Are there published aggregate statistics? Where? (actual percentages, not prose)
- Will there be access to real source data? (determines IG requirements and max fidelity)
- Are there relevant clinical guidelines?
- Do you have code mapping tables? (code to category — often the single highest-value input)
- At what granularity are the published statistics? (overall aggregate vs per sub-population)

**About data quality and missingness** (Medium fidelity and above):
- How should missingness be represented? (field-level flat rates, or provider-level completeness
  profiles?)
- Do you have data quality reports or completeness dashboards for this dataset? (e.g. MSDS DQ
  dashboard, provider-level completeness reports)
- If not provided, the generator will attempt to find published DQ sources and confirm with the
  user before proceeding.

**About clinical coding references:**
- Does the dataset contain coded clinical entries (SNOMED CT, ICD-10, OPCS-4, Read codes)?
- Do you want to provide reference materials for clinical coding validation? Examples: SNOMED CT
  refset files, clinical guidelines (e.g. Saving Babies' Lives), code dashboard URLs, or published
  code frequency data. These help validate that generated coded clinical entries use correct and
  clinically appropriate codes.
- Default: use codes from the TOS schema and established clinical knowledge.

**About fairness:**
- Should the synthetic data reproduce real-world outcome disparities, or should it be
  fairness-adjusted (rebalanced to reduce disparities)?
- If fairness-adjusted: which outcomes and which groups? The evaluation report will note that
  disparity ratios differ from published stats by design.

**About constraints:**
- Do you want to provide specific constraints on generated values (e.g., gestation 24-42 weeks,
  CS rate 25-35%, minimum age 16), or should I infer them from published statistics and clinical
  guidelines? Default: infer from published sources.

**About the use case:**
- What will this data be used for? (pipeline testing, demos, model training — shapes trade-offs)
- Does anyone need to sign off? (the evaluation report provides the evidence base)
- What environment will the generator run in?

### Seeding cases and IG implications

| Seeding case | What it means | IG needed? | Max fidelity claim |
| --- | --- | --- | --- |
| Basic table metadata | Column names, data types, example values | No | Low |
| From intelligence | Generated from published stats, schema specs, guidelines. No real patient data. | No | Medium |
| Schema only | Real data used to extract schema/metadata/summary stats, then discarded | Yes, for the extraction step | Medium |
| Real seed data | Generator fitted to real patient records | Yes, full. Privacy audit mandatory. | High |

### Route by modality

| Request | Read | First candidate |
| --- | --- | --- |
| Single table, flat records, schema to fill, multi-table | `references/tabular.md` | Faker/Mimesis; DataSynthesizer where distributions matter |
| Pathways, journeys, encounters over time, FHIR, activity data | `references/healthcare-ehr.md` | SynPath, Synthea/SyntheaUK as patterns |
| Notes, letters, discharge summaries, free text | `references/clinical-text.md` | SCN |
| ECG, PPG, respiration, EDA, EMG, EEG, wearables | `references/signals-wearables.md` | NeuroKit2 |
| Speech, consultation audio, dialogue, transcripts | `references/audio-speech.md` | SDialog |
| Genotypes, VCF, variants, expression, omics | `references/genomics.md` | HaploDynamics; msprime/stdpopsim for population realism |
| No seed data — build from domain knowledge | `references/from-intelligence.md` | Read before choosing any tool above |
| NHS TOS-defined dataset | `references/nhs-datasets.md` | Read alongside the modality file |

Multi-modal requests read several files. Dataset-specific reference files
(`references/msds.md`, `references/pathways.md`) carry conditional sampling chains,
known pitfalls, and external references for datasets that have been generated before.

### Route by seeding case

| Available | Approach |
| --- | --- |
| Real seed data, permitted | Fit a generator to it. Confirm permission first; privacy audit is then mandatory |
| Schema or metadata only | Template- and prior-driven generation (`references/tabular.md`); encode correlations explicitly |
| Domain knowledge only | Read `references/from-intelligence.md` first — this is a recorded open gap |

## Not supported

**Medical imaging** (CT, MRI, pathology, histology, DICOM, video). No reference file exists — too
little assessed material to route on. What is known: medigan offers pre-trained GANs (mammography,
brain MRI, chest X-ray, endoscopy, cardiac MRI) but is GPU-gated, with large models of unknown
feasibility in the target environment; MONAI is noted only in passing; RoentMod modifies existing
chest X-rays rather than generating new ones; video is computationally prohibitive; image privacy
auditing is unaddressed. State the position and confirm the approach before promising imaging.

Narrower gaps sit in their own files: handwritten and scanned letters (`clinical-text.md`); PSG
montages, Doppler/ultrasound, phone/mHealth passive sensing (`signals-wearables.md`); pathological
speech (`audio-speech.md`); proteomics, metabolomics, epigenomics, microbiome (`genomics.md`).

## Step 1a — parse and understand the specification

When the dataset has a technical specification (TOS, data dictionary, FHIR profile):

1. **Ask the user for the specification** if not already provided. Do not generate from field
   names alone when a spec exists.
2. **Extract a machine-readable schema** from the specification. Include every metadata column —
   mandation levels, data types, valid code lists, derivation rules, format constraints, linked
   tables. For NHS TOS datasets, use `scripts/extract_tos_schema.py`. Store the schema in
   `schemas/` for the evaluator.
3. **Identify all field classifications.** Every classified field must appear as a column in the
   output. The classification determines the field's VALUE, not whether the column EXISTS.
4. **Categorise derived/computed fields** before generating. Common categories: boilerplate,
   computable from other fields, clinically meaningful but placeholder, geographic lookups, code
   crosswalks, commissioning/pathway placeholders. Fields marked "placeholder" or "not yet
   implemented" must exist as columns but contain NULL.
5. **Ask the user for interpretation guidance** on anything ambiguous: how to read mandation
   levels, whether "derived" means "compute it" or "leave it NULL", which metadata columns are
   normative vs informational, whether code lists are open or closed.

Skip this step if no specification exists — proceed to Step 2.

## Step 2 — assess and install pip-installable tools

Start here, before any clone. Take the Step 1 candidates and judge fitness before installing:

- Does it produce the modality and the fields actually asked for?
- Does it clear the environment gate (Rule 4), or drag in PyTorch, Java, R or a large download?
- Would `call_llm()` do the same job with nothing to install? Where language is the output —
  narrative, dialogue, free-text fields — it usually will.

Install the choice into `.venv` and smoke-test it: run the tool's own minimal example and confirm
it produces output here. Nothing in `references/` has been verified by running it; the tables
record repository claims. If the smoke test fails, say so and return to Step 1 rather than
building a workaround.

## Step 3 — clone repos, only where needed

Only where Step 2 did not cover the need: the tool is not packaged, or the method matters more than
the package — every asset marked *inspiration*. Clone into `data_repos/` and read the source
locally.

Cloning is a development-time act in this environment, producing vendored code that runs offline in
the target environment. It does not make a fetch part of any dataset's method.

1. **Clone only what the tables list.** Approval and a recorded source URL come before the clone,
   not after.
2. **`data_repos/` is read-only reference.** Adapted code lands in `scripts/`. Do not edit a clone;
   the clone is provenance. `data_repos/` is gitignored.
3. **Check the licence before adapting, not after.** Reading does not bind you; copying does.
   MIT/Apache/BSD are adaptable with attribution. GPL/AGPL is infectious into whatever ships — stop
   and confirm before copying a line.
4. **Record repo URL, commit SHA, licence and date cloned** for report section 4. The SHA is the
   only honest answer to its Version column for a cloned tool.

## Step 4 — write the data specification

**If a technical specification exists (Step 1a):** The data specification is a subset of it —
which tables you are generating, which fields per table (all of them), and the clinical
distribution targets. Record which specification version you are working from. The spec determines
column names, types, code lists, and derivation rules; the data specification adds cohort size,
marginal distributions, and generation parameters.

**If no specification exists:** Write the specification from domain knowledge. For patient
populations this is a cohort definition and populates report section 3: size, age/sex structure,
condition prevalences, severity mix, comorbidity patterns, timeline span. For a single case or a
schema fill it is smaller — the fields, their ranges, and the clinical picture they must agree
with — but it is still written down.

Record the source of every number: real data, published statistic (cite), clinician estimate, or
"assumed". "Assumed" is a valid answer; an unrecorded number is not.

Adapt the specification to what the Step 2 tool can actually deliver, and note where the tool
narrowed it. That is why this step follows tool verification rather than preceding it.

With no real comparator, this specification is what the dataset is later evaluated against. Detail:
`references/from-intelligence.md`.

## Step 5 — define the patient state

Do this before generating anything, including for single-modality requests.

Write a per-patient state object: demographics, conditions with onset dates, medications, severity,
progression, encounter timeline. Sample it from the Step 4 specification in code with a seeded RNG
— not with an LLM, which collapses variety and produces distributions that cannot be audited.

- **Trajectory, not snapshot.** Decide the arc in the state; let modalities sample from it.
- **One clock.** All modalities share a single timeline.
- **Deterministic seeding.** One seed per patient per modality, derived from the patient ID.
- **Labels first.** Derive labels from the state before any content expressing them exists.
- **Ordered conditional sampling.** Dependencies must be sampled in declared order (e.g.
  age -> parity -> BMI -> delivery -> outcome). Independent sampling produces incoherent records.
  Declare the dependency chain before coding it.
- **Rare events need explicit cascades.** A stillbirth must propagate to Apgar=0, no
  breastfeeding, matching outcome codes. The AI will not infer all downstream effects unless told.
- **Watch for set membership shadowing in conditional logic.** if/elif chains where a general
  category matches before a specific one, so correctly-coded specific-case fixes never fire.
  Check specific-before-general ordering in every conditional adjustment.
- **Decompose published aggregates before using them as parameters.** A published end-to-end
  metric that maps to only one phase of a multi-phase process needs decomposing first:
  phase_value = published_total - other_phase_averages.
- **Each fix shifts the marginal distribution.** Re-check overall fit against published marginals
  after every batch of fixes, not just the issue you targeted.
- **NHS numbers must use the 999 test range.** Structurally impossible to collide with real numbers.
- **Write `constraints.py` alongside the generator.** Define every value range
  (RANGE_CONSTRAINTS), cross-field rule (CROSS_FIELD_RULES), distribution target
  (DISTRIBUTION_TARGETS), missingness target (MISSINGNESS_TARGETS), and FK relationship
  (FK_CONSTRAINTS). Each constraint has an id, test_description, and source. Include user-specified
  constraints with `source="User-specified"`. `constraints.py` serves three roles: (1) bounds
  enforcement during sampling, (2) validation checks in `evaluate.py`, (3) test descriptions in
  the REPORT.md RAG table. Export a `RANGE_BY_FIELD` dict for easy lookup.
- **Enforce RANGE_CONSTRAINTS during sampling.** Import RANGE_CONSTRAINTS in `state_builder.py`
  and build a lookup dict. For each constrained field, use
  `clamp(value, constraint["min"], constraint["max"])` or pass min/max to
  `sample_truncated_normal()`. Do not hardcode bounds — source them from `constraints.py`.
- **Protected group representation.** When demographic fields (ethnicity, deprivation, age, sex)
  are part of the sampling chain, verify that the marginal distribution of each matches published
  demographics for the target population. If the user requested fairness-adjusted generation,
  document which adjustments were made and why in REPORT.md section 6 (coherence).

Precedent: the Coherent Data Set layers pathway data into a longitudinal record and attaches ECG,
imaging, notes and genomic data via FHIR resources when a patient has a relevant event. A research
artifact, not installable — replicate the approach. See `references/healthcare-ehr.md`.

## Step 5a — inject realistic missingness (Medium fidelity and above)

At Low fidelity, no missingness is injected — all generated fields are populated (except
spec-mandated NULLs like TOS "always NULL" derivations).

At Medium fidelity, missingness should be realistic based on available statistics and published
information. This is best-effort realism — calibrated against published DQ reports and dashboards,
not validated against real microdata. Truly validated missingness (confirmed against actual
provider-level completeness data) is a High fidelity achievement, following the same principle as
the overall tier model: Medium = calibrated against published stats, High = validated against real
data.

Two approaches, agreed with the user at Step 1:

**Field-level missingness (simpler):**
- Apply a flat missingness rate per field, sourced from published data quality reports.
- Independent per record — every record has the same probability of missing each field.
- Suitable when no provider-level DQ data is available.

**Provider-level missingness (more realistic, opt-in):**
1. Assign each record to a provider (already happens via OrgCodeProvider or equivalent).
2. Assign each provider a completeness profile — per-field completeness rates. Source from
   published DQ dashboards where available; otherwise model a plausible distribution (most
   providers good, right-skewed tail of poor submitters).
3. Sample missingness per-provider, not per-record. A record at a poor-completeness provider has
   a higher chance of missing specific fields.
4. Correlate missingness across fields within a provider — a provider poor on smoking status is
   likely poor on BMI too. Not independent per field.
5. The overall national missingness rate per field should still match published figures.

For both approaches:
- Source missingness rates from published DQ reports/dashboards. Record the source.
- If no DQ source exists, state this in the report and use domain-knowledge estimates.
- Missingness applies to R and some D fields. M fields are never missing by definition.
- Spec-mandated NULLs (TOS "always NULL" derivations) are structural, not missingness — they
  apply regardless of fidelity tier.

## Step 6 — generate each modality from the state

Pass the state into every generator. Use parameterised simulators where they exist and `call_llm()`
only where language is required.

A modality generated from a fresh prompt rather than from the state loses coherence immediately,
surfacing in evaluation as correlations near zero where clinical knowledge requires them. The
remedy then is regeneration from the state, not a re-run of the metric.

After generating each table, verify that the column count matches the specification exactly. A
mismatch means fields are missing or extra columns have been introduced.

**Commit the generator.** Save the generator code to `generators/{dataset}/` with separate files
for the sampling chain, distribution parameters, and config. The distribution file must cite the
source for every number. This makes the dataset reproducible and the generator iterable across
sessions. Generated CSVs are NOT committed — they stay in `data/`.

## Step 7 — write the report

Write `REPORT.md` alongside the data. Fill sections 1-6 (summary, intended use, cohort definition,
provenance, labels, coherence) at generation time, not retrospectively. Template and rules:
`.claude/skills/synthetic-data-evaluation/references/report.md`.

**Do not leave sections 7-10 as placeholders.** The report is not complete until it includes
actual validation results and RAG ratings. Proceed immediately to Step 8.

## Step 8 — evaluate, correct, and complete the report

Write `evaluate.py` in `generators/{dataset}/` importing all constraint lists from `constraints.py`.
Each check function returns a list of `ValidationResult` namedtuples with `constraint_id`,
`test_description`, `metric_value`, `rag`, and `evidence`. `main()` writes
`evaluation_results.json` and prints a summary.

1. **Run evaluate.py.** Read `evaluation_results.json`.

2. **If any RED results: enter correction loop** (max 3 iterations).
   a. DIAGNOSE: `constraint_id` tells you what failed; `evidence` tells you how.
   b. FIX: minimal code change in the generator.
   c. RE-GENERATE with the same seed.
   d. RE-EVALUATE. Check for remaining RED.
   After loop: if RED persists after 3 iterations, flag to user and ask whether to accept or adjust.

   AMBER results are reported but do NOT trigger the correction loop.
   RED results MUST be resolved before the report is finalised.

3. **Write REPORT.md sections 7-10** from the final `evaluation_results.json`.
   - **RAG summary table** must have 5 columns: Level | Scope | Test | RAG | Result.
     The Test column comes from each ValidationResult's `test_description`.
     RAG values use emoji: 🟢 Green, 🟡 Amber, 🔴 Red, ⚪ not run.
   - **Exceptions table** listing every Amber and Red result with field, metric, value, and issue.
   - **Detail sections** with full numeric results for L0-L3 and fairness checks.
   - **Sections 8-10** (utility, privacy, limitations) filled with actual assessments.
   - **Correction history** (section 10) if any RED was fixed during the loop.

The **synthetic-data-evaluation** skill handles methodology; this step ensures results are actually
computed and recorded. Required before the data is used in a demo or leaves the environment.
