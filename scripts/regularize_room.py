"""Use photographed corners in an equal-scale frame to select one floor and wall model."""
import argparse
import copy
import json
import math
from pathlib import Path


def unit(vector):
    x, y = vector[:2]
    length = math.hypot(x, y)
    if not math.isfinite(length) or length < 1e-8:
        raise ValueError("Missing horizontal wall direction")
    return x / length, y / length


def separation(a, b):
    return math.degrees(math.acos(max(-1., min(1., sum(x*y for x, y in zip(unit(a), unit(b)))))))


def confidence(wall):
    return wall.get("confidence", wall.get("normal_confidence", "unknown"))


def decide(fit):
    limit = float(fit.get("threshold_deg", 12))
    if not 0 <= limit < 45:
        raise ValueError("Invalid angle threshold")
    walls = fit["measurements"]
    comparisons = []
    for a, b in fit["corner_pairs"]:
        if a == b or a not in walls or b not in walls:
            raise ValueError("Two distinct adjacent wall faces required")
        first, second = walls[a], walls[b]
        if any(not w.get("evidence_ids") or confidence(w) not in {"low", "medium", "high"}
               or not w.get("interior_unit_normal") for w in (first, second)):
            continue
        angle = 180 - separation(first["interior_unit_normal"], second["interior_unit_normal"])
        deviation = abs(angle - 90)
        comparisons.append(dict(faces=[a, b], angle_deg=angle, deviation_deg=deviation))
    worst = max(comparisons, key=lambda p: p["deviation_deg"], default={})
    structural = fit.get("structural_break_evidence", [])
    if not isinstance(structural, list) or not all(isinstance(s, str) and s.strip() for s in structural):
        raise ValueError("Expected a list of evidence IDs for structural breaks")
    if structural:
        mode = "irregular"
    elif not comparisons:
        mode = "partial"
    elif worst["deviation_deg"] <= limit + 1e-8:
        mode = "regular"
    else:
        mode = "irregular"
    return dict(mode=mode, threshold_deg=limit, angle_deg=worst.get("angle_deg"),
                max_deviation_deg=worst.get("deviation_deg"), corners=comparisons,
                structural_break_evidence=fit.get("structural_break_evidence", []))


def regularize(layout):
    """Spans use edge index and two endpoint fractions. Empty spans draw no wall."""
    out = copy.deepcopy(layout)
    fit = out["room_fit"]
    decision = decide(fit)
    aspect = float(out["room_aspect_ratio"])
    if not math.isfinite(aspect) or aspect <= 0:
        raise ValueError("Invalid floor aspect")
    if decision["mode"] == "regular":
        x0, y0, x1, y1 = fit["bounds"]
        if x0 >= x1 or y0 >= y1:
            raise ValueError("Empty room")
        floor = [[x0,y0], [x1,y0], [x1,y1], [x0,y1]]
    else:
        floor = fit["outline"]
    if len(floor) < 3 or any(len(p) != 2 or any(not 0 <= z <= 1 for z in p) for p in floor):
        raise ValueError("Invalid normalized outline")
    edges = list(zip(floor, floor[1:] + floor[:1]))
    area = sum(ax*by - ay*bx for (ax,ay),(bx,by) in edges)
    if abs(area) < 1e-10 or any(a == b for a,b in edges):
        raise ValueError("Degenerate outline")
    def cross(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    for i,(a,b) in enumerate(edges):
        for j,(c,d) in enumerate(edges[i+2:],i+2):
            if i == 0 and j == len(edges)-1:
                continue
            if (all(max(min(a[k],b[k]),min(c[k],d[k])) <= min(max(a[k],b[k]),max(c[k],d[k]))
                    for k in (0,1)) and cross(a,b,c)*cross(a,b,d) <= 0 and cross(c,d,a)*cross(c,d,b) <= 0):
                raise ValueError("Self-intersecting outline")
    walls, gaps, occupied, faces = [], [], {}, {}
    for key, result in (("walls",walls), ("openings",gaps)):
        for item in fit.get(key, []):
            edge, start, end = item["span"]
            if not (type(edge) is int and 0 <= edge < len(edges) and 0 <= start <= 1 and 0 <= end <= 1 and abs(end-start)>1e-8):
                raise ValueError("Invalid edge span")
            low, high = sorted([start,end])
            intervals = occupied.setdefault(edge, [])
            if any(min(v,high)-max(u,low)>1e-9 for u,v in intervals):
                raise ValueError("Overlapping spans or filled opening")
            intervals.append((low, high))
            a, b = edges[edge]
            def point(t):
                return a if t == 0 else b if t == 1 else [x+(y-x)*t for x,y in zip(a,b)]
            segment = dict(label=item["label"], points=[point(start),point(end)])
            if key == "walls":
                face = item["face"]
                if faces.setdefault(face,edge) != edge:
                    raise ValueError("Segments on a single face must share a baseline")
                measured = fit["measurements"][face]
                evidence = measured.get("evidence_ids", [])
                resolved = bool(evidence and measured.get("interior_unit_normal") and
                                confidence(measured) in {"low", "medium", "high"})
                nx, ny = unit([a[1]-b[1], (b[0]-a[0])*aspect])
                if area < 0:
                    nx, ny = -nx, -ny
                normal = [nx,ny,0] if resolved else None
                if resolved:
                    tolerance = decision["threshold_deg"] if decision["mode"] == "regular" else .2
                    if separation(measured["interior_unit_normal"],normal) > tolerance + 1e-6:
                        raise ValueError("Check registration of wall " + face + " against the selected floor frame")
                segment.update(face=face, observed=item.get("observed",resolved),
                               interior_unit_normal=normal, evidence_ids=evidence,
                               normal_confidence=item.get("confidence",confidence(measured)) if resolved else "unknown")
            result.append(segment)
    for pair in decision["corners"]:
        i,j = [faces[k] for k in pair["faces"]]
        if (i-j) % len(edges) not in (1,len(edges)-1):
            raise ValueError("Non-adjacent wall pair")
        if (i+1) % len(edges) != j:
            i,j = j,i
        corner = edges[j][0]
        for face in pair["faces"]:
            if not any(w["face"] == face and corner in w["points"] for w in walls):
                raise ValueError("Visible junction needs a single shared corner")
    out.update(room_decision=decision, floor_polygon=floor, boundary_segments=walls, openings=gaps)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() == args.layout.resolve():
        parser.error("Keep measurements separate from output")
    result = regularize(json.loads(args.layout.read_text(encoding="utf-8-sig")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
