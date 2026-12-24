# Estimated Top Views

Use a shared room frame when supported: x increases camera-right; y increases away from the original camera. Normalize both axes to the same reference floor extent. This is not metric unless a real scale is supplied. Do not independently stretch the two images to make furniture movements appear smaller.

Save one JSON for each image, then run:

```text
python <skill-dir>/scripts/render_topview.py source-layout.json --output source-topview.svg
python <skill-dir>/scripts/render_topview.py candidate-layout.json --output candidate-topview.svg
```

## JSON Fields

```json
{
  "title": "原图估计顶视图",
  "frame": "x 向右；y 向房间后方；相对坐标，非实测尺寸",
  "floor_polygon": [[0.05,0.05],[0.95,0.05],[0.95,0.95],[0.05,0.95]],
  "boundary_segments": [
    {"points": [[0.05,0.95],[0.95,0.95]], "observed": true},
    {"points": [[0.05,0.05],[0.05,0.95]], "observed": false}
  ],
  "objects": [
    {"id":"sofa_01", "label":"沙发", "requested":true,
     "footprint":[[0.2,0.15],[0.65,0.15],[0.65,0.35],[0.2,0.35]],
     "estimated":true, "facing_degrees":90,
     "confidence":{"position":"medium","orientation":"high","identity":"high"}}
  ],
  "constraints": [
    {"label":"门口通行区域（宽度未实测）", "polygon":[[0.75,0.1],[0.9,0.1],[0.9,0.8],[0.75,0.8]]}
  ],
  "notes": ["左侧边界由可见地面推测。", "遮挡部分无法测得真实尺寸。"]
}
```

Coordinates must lie in [0,1] in the declared common frame. `floor_polygon` is the estimated visible/relevant floor region, not necessarily the complete room. Its perimeter is not rendered as confirmed walls. Draw observed walls with boundary segments; gaps remain gaps. Inferred segments are dashed.

An object's footprint may be empty if it cannot be located; the legend must still list it with unknown position confidence. A known footprint needs at least three points. Facing angles use mathematical axes: 0 right, 90 rear, 180 left, 270 toward the camera. Use null for unknown facing or no meaningful front. Do not infer facing from rectangle long-axis alone.

Separate position, orientation, and identity confidence for every object. They are high/medium/low/unknown observations, not calibrated probabilities. `estimated=true` produces a dashed footprint. Labels and full confidence values appear outside the plan in a numbered legend to avoid overlap. Requested objects are green, unrequested objects are gray; circulation zones are outlined orange over a pale floor.

Top-view self-check: match visible object counts, floor contacts, wall associations, overlap/occlusion order, and furniture facing to each source photo. Compare the two plans only after registration. L-shaped furniture retains handedness and connected components under rotation. Occluded walls, furniture depth, and hidden passage widths must remain marked as inferred/unknown. Save any corrections and their image evidence in `layout_review`.

## Optional evidence and room-shape fields

- `room_aspect_ratio`: positive estimated room-frame width/depth ratio (default 1 for backward compatibility). It controls the plot scale, not a measured room dimension. Choose it from scene evidence and reuse it in all plans of the same case. Do not accept the default as evidence of a square room.
- `boundary_segments[].label`: optional wall/opening annotation. The perimeter of the pale floor region is still not a confirmed wall. Leave unknown wall extents open; actual rectangular rooms may remain rectangular, while recesses and open boundaries follow their own evidence.
- `annotations`: optional list of `{text, point:[x,y]}` for fixed anchors and open/unknown extents.
- `objects[].evidence_basis`: `photo` (default), `prompt_assumed` (user-authorized source/expected completion), or `candidate_unresolved` (candidate cannot be located confidently). Assumed/unresolved objects render purple and require `assumption_note`. This never raises visual confidence or contributes automatic score credit.
- `objects[].facing_basis`: visible headboard/bed-foot, seat/back, drawer front or screen cue. It is recorded for audit; an arrow angle is not a confidence measurement. Use null for unresolved facing.
- `objects[].detail_lines`: optional arrays of two or more normalized points for an attached rail, backrest or headboard. Rotate these with their parent object; do not mirror them during relocation.
- `objects[].label_offset_px`: optional `[dx,dy]` label offset in SVG pixels for co-located objects such as a TV supported by its cabinet. This affects the numeric label only, never the footprint or score.

For room-frame axes chosen along two architectural walls in an oblique photograph, explain the wall mapping in `frame` and use it consistently. Camera image axes are not a substitute for orthogonal floor axes. Any change of frame must transform all fixed anchors and furniture together.

## Wall normal fields

For a planar wall use a straight two-endpoint boundary segment. Supply `interior_unit_normal` as a three-component unit vector in the same right-handed room frame (x right, y rear, z up) as the ground plan, after correcting for the room width/depth ratio. Supply `normal_confidence` as high/medium/low/unknown and `evidence_ids` as identifiers of the original image annotations. For an unresolved wall use null with unknown confidence. Keep source and expected architecture in the same frame. Legacy layouts without these fields still render.

```json
{"label":"后墙","points":[[0.1,0.8],[0.9,0.8]],"observed":true,"interior_unit_normal":[0,-1,0],"normal_confidence":"medium","evidence_ids":["base-01","window-02"]}
```

The teal arrow shows the horizontal projection of the inward normal. The wall legend gives its heading, confidence and evidence IDs. Render separate segments at a change of plane. See [wall-normals.md](wall-normals.md) for image annotation, angle inference, Blender registration and pixel validation.

When a passage is required but its location or width cannot be registered after a camera change, retain its text in the legend using a constraint with `geometry_status: "unknown"` and no polygon. Record the visible endpoints or limits in the label.
