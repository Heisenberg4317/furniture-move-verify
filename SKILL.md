---
name: furniture-move-verify
description: 家具移动核验、房型与顶视图校正、prompt 可行性、生成图加权评分及 DPO 漏移筛查。
---

# Furniture Move Verify

Use the requested scope. Read the relevant section once per batch. Keep full records on disk, summarize only counts, exceptions and links in chat. Never reduce resolution, skip cases, furniture or checks to save tokens. No external vision service without approval or open-source segmentation, depth or reviewer models.

## Evidence

Inspect each distinct photo directly before trusting old labels. Save IDs, SHA256s, original evidence and Chinese reasons. Separate visual facts from prompt assumptions and human judgments. Group by source. Reuse verified source geometry only for identical photo, camera, annotations and corrections. Recheck moves for changed prompts and each distinct candidate independently. On explicit recheck or conflicting evidence, reopen the affected photo. Preserve manual locks per [human review](references/human-review-revisions.md).

## Route

- For new or revised geometry follow [visual checks](references/geometry.md). Tilted view: correct roll and pitch BEFORE classifying. Compare supported adjacent normals in equal-scale axes. Snap deviations ≤12° to a rectangle preserving aspect, keep real slopes/recesses, leave unsupported boundaries open. Shared corners, collinear door sides. Recheck wall contact, facing, near/far order, overlaps and passages. Use [camera and Blender procedures](references/wall-normals.md) only for the relevant operation. For layout fields see [format](references/topview-format.md).
- Feasibility: source + active prompt. Map every move, direction, count, dependency and explicit check. Record contradictions, impossible placements or uncertainty. Keep the expected plan registered to the source. No candidate score without an image.
- Candidate or DPO: also inspect each result, apply [matching and scoring](references/judgment.md) and [score format](references/verification-format.md). Defaults weighted ≥60/100, requested vs other 70/30, requested position/facing/identity 55/25/20. Unknown stays unknown. Report both weighted and full_move. DPO chosen needs full_move, single omission needs clean_single_omission. Never relabel data from score alone.

## Run and deliver

Use existing scripts without pasting them. For repeat work use [batch commands](references/batch.md) to expand compact evidence, render or score and check dependencies. Keep large JSON, logs and tables in files. Use native crops for ambiguity. Preserve per-image observations, confidence and required outputs, Chinese explanations and links. Inspect final plans against photos, rendered reports, IDs and links. Report inference limits. Scripts check arithmetic and geometry, never visual truth.
