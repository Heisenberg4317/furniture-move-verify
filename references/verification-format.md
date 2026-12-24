# Verification Input and Output

Author JSON in UTF-8. Each input evaluates one generated image against one source/prompt. Read `../assets/example-observations.json` for a synthetic example; its example image filenames are illustrative, not evidence of a real review.

## Input Contract

- `schema_version`: `1`.
- `case_id`: nonempty string.
- `source_image`, `generated_image`: supplied paths or artifact IDs; the scorer records them without opening images. `prompt`: complete active prompt. `provenance`: optional input hashes, observation method, and artifact paths; retain it in output.
- `prompt_review`: `{status: valid|invalid|unknown, reason_zh: ...}`. Invalid/unknown blocks a final pass.
- `layout_review`: `{source: consistent|inconsistent|unknown, generated: consistent|inconsistent|unknown, reason_zh: ...}`. This documents map reliability. Unknown/inconsistent layouts must produce unknown geometric metrics when the image itself cannot establish the requirement. Layout status alone does not override conclusive direct image evidence.
- `config` (optional): `acceptance_profile` (`weighted` default or explicit `full_move`), `target_group_weight` (default 0.70; unrequested share 0.30), `weighted_threshold` (default 60, inclusive), and `metric_weights` (`position: 0.55, orientation: 0.25, identity: 0.20`). Metric weights must be positive; they are normalized. User overrides and their reasons belong in provenance. Existing input JSON with explicit config keeps that config; update it explicitly when rescoring under the new policy, and preserve the original observations.
- `requested_objects`: at least one object. Each has unique `id`, `name_zh`, `requirement_zh`, `action` (`move`, `add`, `remove`), positive `weight` (default 1), `failure_modes` (list, empty when none), and `metrics` containing exactly `position`, `orientation`, `identity`.
- Each metric: `{status: pass|fail|unknown|not_applicable, score: number|null, reason_zh: string, evidence: [string,...], confidence: high|medium|low|unknown}`. Pass/fail requires a finite score in [0,1] and nonempty evidence references. Unknown/N/A requires null score and a reason. Failed metrics have score below 1; passing metrics have score above zero. Low/unknown-confidence pass or fail is rejected by the scorer; unresolved low-confidence findings must be unknown. Identity must always be applicable; position must be applicable for `move` and `add`. Orientation can be N/A for rotationally symmetric furniture or an unspecified facing.
- `unrequested_objects`: list, possibly empty. Each has a unique `id`, `name_zh`, positive `weight` (default 1), and `preservation` using the metric structure. Do not include a requested object here. Preservation is pass/fail/unknown, never N/A.
- `required_checks`: list, possibly empty. Each has unique `id`, `requirement_zh`, and `result` using the metric structure. Include only explicit essential prompt requirements or requirements explicitly imposed by the user. `not_applicable` is not allowed. These gates do not add hidden numeric bonuses or penalties.

Evidence references should identify a supplied image or crop, native pixel bounds when useful, and the observed cue. For example: `candidate.png [420,300,720,600]: two chair backs remain at front`. Natural-language assertions alone should not replace inspecting the image. Use hashes to bind evidence to files when running a batch.

For requested removal, identity evaluates that the correct source object was removed while other instances were not substituted/deleted. Position may be N/A. For addition, identity evaluates the requested new object's type/count. These authorized edits are not clean source-position omissions.

## Scoring and Decisions

For requested object i, normalize metric weights over its applicable metrics. Its score is the sum of normalized weight times metric score. Unknown contributes [0,1] with the same weight, producing lower/upper bounds. If identity is fail, both bounds are zero. If identity is unknown, the object's lower bound is zero because identity failure is still possible; the upper bound retains the metric-weight calculation. Do not count hidden furniture as absent.

Calculate requested and unrequested weighted means separately. Then:

`score = 100 * (target_group_weight * requested_mean + (1-target_group_weight) * preservation_mean)`

Default: `score = 100 * (0.70 * requested_mean + 0.30 * preservation_mean)`. With the validity/evidence gates below satisfied, a total of exactly 60 or higher passes; below 60 fails. The default final verdict is weighted, so a failed individual move can coexist with a passing case. Report completion counts and the separate strict verdict honestly.

If the unrequested group is empty, requested weight becomes 1. Otherwise retain group budgets independently of group sizes. Unknown preservation contributes an interval and never disappears from the denominator. Compare unrounded values to thresholds; round only for display.

`weighted_verdict`: invalid/unknown prompt -> review; explicit required failure -> fail; required unknown or any unresolved requested metric -> review; otherwise fail if score upper bound is below threshold, pass if lower bound meets threshold, review if the interval straddles it. Numeric scores do not establish whether the prompt is feasible.

`full_move_verdict`: invalid/unknown prompt -> review; any requested object or required check failing -> fail; otherwise any requested/required unknown -> review; otherwise pass. Unrequested preservation only affects the weighted result unless an explicit essential constraint is also violated.

`verdict` selects the requested profile. `dpo_chosen_eligible` requires full-move pass, regardless of the selected profile. Report all fields so weighted acceptance of a partial result is visible. A high weighted score must never be described as all moves completed.

`clean_single_omission` requires exactly one failed requested object with `action=move`, `failure_modes=[remained_at_source]`, position fail, identity pass, and orientation pass or N/A. All other requested objects pass, all required checks pass, and all unrequested preservation checks pass. An unchanged object that also violates required final facing remains an ordinary failure under this conservative definition.

## Initial Score Rubric

Use approximate completion values rather than claiming pixel-level precision:

- 1.0: clearly meets the applicable requirement.
- 0.8-0.95: meets a coarse instruction with minor placement variation within the predeclared tolerance.
- 0.4-0.7: partly completed but outside the accepted target region or orientation.
- 0.0-0.3: wrong region, largely unchanged despite a required move, or strongly wrong direction.
- Unknown: evidence is insufficient; do not choose an arbitrary midpoint.

The pass/fail status reflects the declared task tolerance, not a hidden universal score cutoff. Identity scores may reflect minor appearance drift with intact furniture; structural/count changes are fail and cap the object's total at zero. Preserve the same rubric across a batch. Confidence is observational and uncalibrated; it never multiplies importance weights.

The output includes the complete input observations, score bounds, evidence-backed per-object statuses, group scores, completion counts, both verdicts, DPO eligibility, and omission classification. `score` is null whenever the total is not a point estimate. The script reports `image_evidence_verified=false`: arithmetic/schema validation is not visual verification.
