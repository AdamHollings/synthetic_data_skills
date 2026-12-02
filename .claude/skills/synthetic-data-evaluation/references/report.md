# Dataset report

Every generated dataset gets a `REPORT.md` written alongside the data files. One document covers
provenance and evaluation. It is the deliverable that makes the dataset usable by someone who was
not present when it was generated.

## Rules

- Sections 1–6 are written during generation, before evaluation runs.
- Sections 7–10 are written by the evaluation skill.
- Never delete a section. If a check did not run, keep the heading and state why.
- Never write "safe" or "validated" for a check that did not run. Use "not established".
- Record the source of every number in the cohort definition, including "assumed, no source".

## Template

```markdown
# <dataset name> — synthetic dataset report

## 1. Summary
What this is, how many patients, which modalities, one paragraph.
Generated: <date>. Generator: synthetic-data-generation skill.

## 2. Intended use
The PoC this was built for. The task it supports.
Not to be used for: <e.g. clinical decisions, performance claims, publication without real validation>.

## 3. Cohort definition
| Parameter | Value | Source |
| --- | --- | --- |
| Cohort size | | |
| Age / sex structure | | |
| Conditions and prevalence | | |
| Comorbidities | | |
| Severity mix | | |
| Timeline span | | |

Source is one of: real data, published statistic (cite), clinician estimate, assumed.

## 4. Provenance
Seeding case: real seed data / schema only / from intelligence.

| Modality | Files | Tool | Version | Seed | Key parameters |
| --- | --- | --- | --- | --- | --- |

For code-generated fields, Version is the package version or the commit SHA of a cloned repo, and
Seed is the RNG seed. For LLM-generated fields there is no seed: record the model ID under Version,
the temperature under Key parameters, and "none — not reproducible" under Seed. A seed recorded
against LLM-generated content is a false provenance claim.

If real seed data was used, state which dataset, under what permission, and whether the
evaluation holdout was excluded from generation.

## 5. Labels
Which fields are labels. How each was derived. Whether derivation was independent of the
process that generated the content it labels. If an LLM produced both, state it here — it
invalidates downstream performance claims.

## 6. Coherence
The shared patient state and which fields it fixed.
Cross-modality links asserted (e.g. ECG heart rate follows the observations table).
Fidelity deliberately traded for coherence, and where.

## 7. Evaluation — fidelity

### RAG summary

| Level | Scope | Test | RAG | Result |
| --- | --- | --- | --- | --- |
| L0 | Schema conformance | [test_description from constraint or evaluator] | 🟢/🔴 | [evidence] |
| L0 | Cross-table FK | [FK constraint test_descriptions] | 🟢/🔴 | [N/N pass] |
| L1 | Univariate: [field] | [metric, reference, threshold from test_description] | 🟢/🟡/🔴 | [H = X.XXXX] |
| L1 | Missingness: [field] | [field missingness within Npp of published rate] | 🟢/🟡/🔴 | [X.X% (Y.Ypp off)] |
| L2 | Multivariate: [pair] | [association metric and expected direction] | 🟢/🟡/🔴 | [V = X.XXXX] |
| L3 | Clinical: [rule] | [cross-field rule or range constraint test_description] | 🟢/🔴 | [PASS or N violations] |
| Fairness | [check] | [test_description] | 🟢/🟡/🔴 | [evidence] |

The **Test column is mandatory.** It states the specific validation: the metric, reference source,
and threshold. Populate from `evaluation_results.json` when it exists. Checks that did not run
get RAG='⚪' and Test='[description] — not run: [reason]'.

RAG values use emoji circles: 🟢 Green, 🟡 Amber, 🔴 Red, ⚪ not run. These render in GitHub,
VS Code preview, and most markdown viewers.

RAG bands defined in `fidelity.md` (fidelity metrics) and `fairness.md` (fairness metrics).

### Exceptions (Amber and Red)

| Field / pair | Metric | Value | RAG | Issue |
| --- | --- | --- | --- | --- |

Only items that did not score Green. Omit this table if all checks are Green.

### Detail

Univariate, multivariate, missingness, clinical plausibility results with full context.
Tool used. Result per level. State which levels could not run and why.

Include which protected characteristics were checked for fairness, which published disparity
sources were used, and whether fairness-adjusted generation was applied. At Medium, record
whether advisory fairness checks were run or skipped.

## 8. Evaluation — utility
TSTR result with the real-trained baseline and the gap, or the reason TSTR could not run.
Discriminator AUC and its reading in both directions.
If TSTR did not run: downstream utility is unproven. State it in those words.

## 9. Evaluation — privacy and disclosure
Checks run and results. Checks not run and why.
Free-text leakage assessment if the dataset contains text. Where an LLM did the entity extraction,
record its model ID and the generating model ID; if they are the same, say so and that the result
is a lower bound.
Conclusion, one of: safe to share / not safe to share / not established.
If not established, say what would need to run to establish it.

## 10. Limitations
Known gaps, unverified assumptions, modalities excluded, anything a reader would otherwise assume.

### Correction history (if applicable)

If RED results were fixed during the generation correction loop (Step 8b), record each iteration:

| Iteration | RED resolved | Fix applied |
| --- | --- | --- |
| 1 | [constraint_id and description] | [what code change was made] |
```

## Why the report replaces pass/fail thresholds

No threshold has been agreed for what fidelity score is acceptable. Inventing one would be false
precision. The report instead makes the basis of every claim explicit, so a reader can judge
fitness for their own use. A number without its method, provenance and unrun checks beside it is
not evidence.

RAG bands (Green/Amber/Red) were introduced as interpretation guidance — they signal where to
look, not whether a dataset passes or fails. A Red rating means "investigate this metric," not
"reject the dataset." The RAG summary table gives at-a-glance readability; the detail section
provides the context needed to judge fitness for use.
