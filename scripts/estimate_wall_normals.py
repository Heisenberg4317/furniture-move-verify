"""Estimate visible vertical wall faces from manually marked floor contacts.

Requires NumPy. JSON has native_size_px [w,h], K_native_px (3x3 pinhole
intrinsics), camera_matrix_world_blender (4x4 rigid camera-to-world), and
walls. For each wall provide id, fit_px (>=2 native [u,v] floor contacts),
holdout_px (optional), interior_point_px (a nearby visible interior FLOOR
point), evidence_ids and normal_confidence (reviewer assigned). Correct lens
distortion first if necessary. Camera is fixed; floor is world z=0. Coordinates
in the output inherit the camera world's length units. Errors are perpendicular
distances to the projected infinite wall-foot line, in original image pixels.
"""
import argparse
import json
from pathlib import Path

import numpy as np


def matrix(value, shape, name):
    array = np.asarray(value, dtype=float)
    if array.shape != shape or not np.isfinite(array).all():
        raise ValueError(f"{name} must have shape {shape} and finite coordinates")
    return array


def estimate(data):
    width, height = matrix(data["native_size_px"], (2,), "native_size_px")
    if min(width, height) < 2:
        raise ValueError("Invalid image size")
    intrinsics = matrix(data["K_native_px"], (3, 3), "K_native_px")
    camera = matrix(data["camera_matrix_world_blender"], (4, 4), "camera_matrix_world_blender")
    rotation, eye = camera[:3, :3], camera[:3, 3]
    if (not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5)
            or not np.isclose(np.linalg.det(rotation), 1, atol=1e-5)
            or not np.allclose(camera[3], [0, 0, 0, 1]) or eye[2] <= 0):
        raise ValueError("Expected a rigid Blender camera above the floor")
    if (not np.allclose(intrinsics[2], [0, 0, 1]) or not np.isclose(intrinsics[1, 0], 0)
            or min(intrinsics[0, 0], intrinsics[1, 1]) <= 0):
        raise ValueError("Invalid pinhole intrinsics")
    rays = rotation @ np.diag([1, -1, -1]) @ np.linalg.inv(intrinsics)

    def pixels(raw, minimum, name):
        points = np.asarray(raw, dtype=float)
        if not minimum and points.size == 0:
            return np.empty((0, 2))
        if (points.ndim != 2 or points.shape[1] != 2 or len(points) < minimum
                or not np.isfinite(points).all() or np.any(points < 0)
                or np.any(points >= np.array([width, height]))):
            raise ValueError(f"Invalid native image points for {name}")
        return points

    def floor_hit(point):
        ray = rays @ np.r_[point, 1]
        if ray[2] >= -1e-8:
            raise ValueError("Floor contact reaches the horizon or points above it")
        return eye + ray * (-eye[2] / ray[2])

    results = []
    seen = set()
    for wall in data["walls"]:
        wall_id = wall["id"]
        evidence = wall["evidence_ids"]
        confidence = wall["normal_confidence"]
        if not isinstance(wall_id, str) or not wall_id.strip() or wall_id in seen:
            raise ValueError("Expected unique nonempty wall IDs")
        seen.add(wall_id)
        if (confidence not in ("low", "medium", "high")
                or not isinstance(evidence, list) or not evidence
                or not all(isinstance(e, str) and e.strip() for e in evidence)):
            raise ValueError(f"Missing confidence or evidence for {wall_id}")
        fit = pixels(wall["fit_px"], 2, "fit_px")
        validation = pixels(wall.get("holdout_px", []), 0, "holdout_px")
        interior = pixels([wall["interior_point_px"]], 1, "interior_point_px")[0]
        center = fit.mean(axis=0)
        _, spread, axes = np.linalg.svd(fit - center, full_matrices=False)
        if spread[0] < 1 or spread[0] - spread[1] < 1e-8:
            raise ValueError(f"{wall_id}: insufficient span or ambiguous line direction")
        tangent_uv, normal_uv = axes
        t = (fit - center) @ tangent_uv
        endpoints = np.array([floor_hit(center + x * tangent_uv) for x in (t.min(), t.max())])
        tangent = endpoints[1] - endpoints[0]
        normal = np.array([-tangent[1], tangent[0], 0.0])
        normal /= np.linalg.norm(normal)
        side = normal @ (floor_hit(interior) - endpoints[0])
        if abs(side) < 1e-8:
            raise ValueError(f"{wall_id}: ambiguous interior side")
        if side < 0:
            normal *= -1

        def metric(points):
            distances = (points - center) @ normal_uv
            rmse = float(np.sqrt(np.mean(distances ** 2))) if len(points) else None
            return {"point_count": len(points), "line_rmse_px": rmse}

        results.append({"id": wall_id, "endpoints_world": endpoints.tolist(),
                        "interior_unit_normal": normal.tolist(), "normal_confidence": confidence,
                        "evidence_ids": evidence, "fit": metric(fit), "holdout": metric(validation)})
    return {"native_size_px": data["native_size_px"], "camera_fixed": True, "walls": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.evidence.resolve() == args.output.resolve():
        parser.error("Use a distinct output file")
    result = estimate(json.loads(args.evidence.read_text(encoding="utf-8-sig")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
