# Human-reviewed workbook revisions

Use this workflow when the user requests changes based on an existing manual-review column.

- Read the actual submitted workbook. Map each row to its case ID, source, candidate, active prompt and human comment. Verify image hashes before reusing prior analysis.
- If the user says approved cases must not change, lock those cases' text, scores, images, formatting and drawing anchors. A manual approval is not authorization to rewrite an old model score. Preserve unrelated difficulty groups and blank review rows outside scope.
- Keep the original human comments as review history. Put the response to each comment in the revised assessment or a separate change record; do not replace a comment with a fabricated human approval.
- Make only authorized prompt corrections. Update every dependent sentence, Chinese movement list and expected plan so old direction references do not survive elsewhere. Use stable architectural anchors when camera-left/right versus rear is ambiguous. Preserve original and revised prompt text and hashes. Do not tailor the prompt merely to make the existing candidate pass.
- In a photo-derived map, draw the instances identifiable in that photograph. Show the full prompt inventory in the expected map. Count a wholly unrecognized required candidate instance as missing with zero credit, and omit its geometry and number. If an instance can be identified but its facing or position cannot, keep that attribute unresolved.
- Correct the room frame once, then apply it to all affected plans. Draw observed walls and openings, not a default enclosing square. Relative aspect and visible floor extent are estimates; the full boundary may remain unknown. Furniture does not change size between source and expected layouts except for an explicitly authorized resize. Preserve orientation under translation and rotate attached features rigidly.
- Recompute scores against the revised active prompt and the actual unchanged candidate, using the current scoring script. Record which metrics changed and why. Rebuilding a diagram alone is not new evidence that the candidate satisfies a requirement.
- Validate that every locked case and all original/candidate image bytes remain unchanged. Check image-to-row anchors, prompt hashes, original comments and edited-cell scope. Visually inspect each revised plan and representative final workbook rows.

Keep model revisions marked `human_verified=false`; preserve the submitted manual-review text separately as a human-provided record. A prompt correction or authorized planning assumption does not remove required-check or unresolved-evidence gates.
