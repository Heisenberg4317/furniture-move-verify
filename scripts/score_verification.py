"""Validate visual observations and compute weighted furniture verification results.

This script does not inspect images. Its inputs must come from an evidence-based review.
"""
import argparse
import json
import math
from pathlib import Path


METRICS = {"position": 0.55, "orientation": 0.25, "identity": 0.20}
CONFIDENCES = {"high", "medium", "low", "unknown"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def number(value, name, lower=0, upper=None, positive=False):
    require(type(value) in (int, float) and math.isfinite(value), f"{name}: finite number required")
    require(value > lower if positive else value >= lower, f"{name}: value below allowed minimum")
    require(upper is None or value <= upper, f"{name}: value exceeds allowed maximum")
    return float(value)


def metric(value, name, allow_na=True):
    require(isinstance(value, dict), f"{name}: object required")
    status = value.get("status")
    require(status in {"pass", "fail", "unknown", "not_applicable"}, f"{name}: invalid status")
    require(allow_na or status != "not_applicable", f"{name}: cannot be inapplicable")
    require(nonempty(value.get("reason_zh")), f"{name}: explanation required")
    confidence = value.get("confidence")
    require(confidence in CONFIDENCES, f"{name}: invalid confidence")
    evidence = value.get("evidence")
    require(isinstance(evidence, list) and all(nonempty(e) for e in evidence), f"{name}: evidence must be strings")
    require("score" in value, f"{name}: explicit score or null required")
    if status in {"pass", "fail"}:
        score = number(value["score"], name + ".score", upper=1)
        require(evidence, f"{name}: a decision needs image evidence")
        require(confidence in {"high", "medium"}, f"{name}: unresolved confidence must be unknown")
        require(status != "fail" or score < 1, f"{name}: failure cannot score 1")
        require(status != "pass" or score > 0, f"{name}: pass cannot score 0")
        return score, score
    require(value["score"] is None, f"{name}: unknown/inapplicable score must be null")
    return (0.0, 1.0) if status == "unknown" else None


def decision(statuses):
    if "fail" in statuses:
        return "fail"
    if "unknown" in statuses:
        return "review"
    return "pass"


def display_interval(bounds, scale=1):
    low, high = (x * scale for x in bounds)
    return {"score": round(low, 4) if low == high else None,
            "lower": round(low, 4), "upper": round(high, 4), "is_interval": low != high}


def weighted_mean(items):
    total = sum(weight for weight, _ in items)
    return tuple(sum(weight * bounds[i] for weight, bounds in items) / total for i in (0, 1))


def evaluate(data):
    require(isinstance(data, dict) and data.get("schema_version") == 1, "schema_version must be 1")
    for field in ("case_id", "source_image", "generated_image", "prompt"):
        require(nonempty(data.get(field)), f"{field}: nonempty string required")
    prompt_review = data.get("prompt_review", {})
    require(prompt_review.get("status") in {"valid", "invalid", "unknown"}, "prompt_review.status invalid")
    require(nonempty(prompt_review.get("reason_zh")), "prompt_review explanation required")
    layout = data.get("layout_review", {})
    for side in ("source", "generated"):
        require(layout.get(side) in {"consistent", "inconsistent", "unknown"}, f"layout_review.{side} invalid")
    require(nonempty(layout.get("reason_zh")), "layout_review explanation required")

    config = data.get("config", {})
    require(isinstance(config, dict), "config must be an object")
    require(not set(config) - {"acceptance_profile", "target_group_weight", "weighted_threshold", "metric_weights"},
            "unknown config field")
    profile = config.get("acceptance_profile", "weighted")
    require(profile in {"full_move", "weighted"}, "invalid acceptance_profile")
    target_weight = number(config.get("target_group_weight", 0.7), "target_group_weight", upper=1, positive=True)
    threshold = number(config.get("weighted_threshold", 60), "weighted_threshold", upper=100)
    metric_weights = config.get("metric_weights", METRICS)
    require(isinstance(metric_weights, dict) and set(metric_weights) == set(METRICS), "metric_weights must contain exactly three metrics")
    metric_weights = {key: number(value, key + " weight", positive=True) for key, value in metric_weights.items()}

    targets, others, checks = (data.get(k) for k in ("requested_objects", "unrequested_objects", "required_checks"))
    require(isinstance(targets, list) and targets, "requested_objects must be a nonempty list")
    require(isinstance(others, list) and isinstance(checks, list), "unrequested_objects and required_checks must be lists")
    seen, target_results, target_intervals, other_results, other_intervals = set(), [], [], [], []
    any_target_unknown = False
    for item in targets:
        ident = item.get("id")
        require(nonempty(ident) and ident not in seen, "duplicate/empty requested object id")
        seen.add(ident)
        require(nonempty(item.get("name_zh")) and nonempty(item.get("requirement_zh")), f"{ident}: name and requirement needed")
        action = item.get("action")
        require(action in {"move", "add", "remove"}, f"{ident}: invalid action")
        weight = number(item.get("weight", 1), ident + " weight", positive=True)
        modes = item.get("failure_modes")
        require(isinstance(modes, list) and all(nonempty(m) for m in modes) and len(modes) == len(set(modes)),
                f"{ident}: unique failure_modes list needed")
        values = item.get("metrics")
        require(isinstance(values, dict) and set(values) == set(METRICS), f"{ident}: exactly three metrics required")
        components = []
        for key, value in values.items():
            allow_na = key == "orientation" or (key == "position" and action == "remove")
            bounds = metric(value, f"{ident}.{key}", allow_na)
            if bounds is not None:
                components.append((metric_weights[key], bounds))
        bounds = weighted_mean(components)
        identity = values["identity"]["status"]
        if identity == "fail":
            bounds = (0.0, 0.0)
        elif identity == "unknown":
            bounds = (0.0, bounds[1])
        statuses = [v["status"] for v in values.values()]
        any_target_unknown |= "unknown" in statuses
        status = decision(statuses)
        require(status != "pass" or not modes, f"{ident}: passing object cannot have failure_modes")
        target_intervals.append((weight, bounds))
        target_results.append({"id": ident, "name_zh": item["name_zh"], "status": status,
                               "weight": weight, "failure_modes": modes, **display_interval(bounds)})

    for item in others:
        ident = item.get("id")
        require(nonempty(ident) and ident not in seen, "duplicate/requested unrequested object id")
        seen.add(ident)
        require(nonempty(item.get("name_zh")), f"{ident}: name required")
        weight = number(item.get("weight", 1), ident + " weight", positive=True)
        bounds = metric(item.get("preservation"), f"{ident}.preservation", allow_na=False)
        other_intervals.append((weight, bounds))
        other_results.append({"id": ident, "name_zh": item["name_zh"],
                              "status": decision([item["preservation"]["status"]]), **display_interval(bounds)})

    check_ids, check_statuses = set(), []
    for check in checks:
        ident = check.get("id")
        require(nonempty(ident) and ident not in check_ids, "duplicate/empty required check id")
        check_ids.add(ident)
        require(nonempty(check.get("requirement_zh")), f"{ident}: requirement needed")
        metric(check.get("result"), ident, allow_na=False)
        check_statuses.append(check["result"]["status"])

    target_mean = weighted_mean(target_intervals)
    other_mean = weighted_mean(other_intervals) if other_intervals else None
    effective_target_weight = target_weight if other_mean is not None else 1.0
    total = tuple(100 * (effective_target_weight * target_mean[i] +
                         (1 - effective_target_weight) * (other_mean[i] if other_mean is not None else 0))
                  for i in (0, 1))
    # Decide with unrounded values; confidence never discounts an object's importance.
    if prompt_review["status"] != "valid":
        weighted_verdict = full_move_verdict = "review"
    else:
        full_move_verdict = decision(["unknown" if r["status"] == "review" else r["status"]
                                      for r in target_results] + check_statuses)
        if "fail" in check_statuses:
            weighted_verdict = "fail"
        elif "unknown" in check_statuses or any_target_unknown:
            weighted_verdict = "review"
        elif total[1] < threshold:
            weighted_verdict = "fail"
        elif total[0] >= threshold:
            weighted_verdict = "pass"
        else:
            weighted_verdict = "review"

    failed = [i for i, result in enumerate(target_results) if result["status"] == "fail"]
    clean_omission = False
    omitted_id = None
    if (prompt_review["status"] == "valid" and len(targets) > 1 and len(failed) == 1 and not any_target_unknown
            and all(s == "pass" for s in check_statuses)
            and all(r["status"] == "pass" for r in other_results)):
        item = targets[failed[0]]
        values = item["metrics"]
        clean_omission = (item["action"] == "move" and item["failure_modes"] == ["remained_at_source"]
                          and values["position"]["status"] == "fail"
                          and values["identity"]["status"] == "pass"
                          and values["orientation"]["status"] in {"pass", "not_applicable"}
                          and all(r["status"] == "pass" for i, r in enumerate(target_results) if i != failed[0]))
        if clean_omission:
            omitted_id = item["id"]

    return {"schema_version": 1, "case_id": data["case_id"],
            "reviewer_type": "codex_visual_review", "human_verified": False, "image_evidence_verified": False,
            "acceptance_profile": profile, "weighted_threshold": threshold, "threshold_calibrated": False,
            "configured_target_group_weight": target_weight, "effective_target_group_weight": effective_target_weight,
            "metric_weights": metric_weights, "weighted_score": display_interval(total),
            "requested_group": display_interval(target_mean, 100),
            "unrequested_group": display_interval(other_mean, 100) if other_mean is not None else None,
            "requested_results": target_results, "unrequested_results": other_results,
            "completion": {"total": len(targets), "passed": sum(r["status"] == "pass" for r in target_results),
                           "failed": len(failed), "unknown": sum(r["status"] == "review" for r in target_results)},
            "weighted_verdict": weighted_verdict, "full_move_verdict": full_move_verdict,
            "verdict": full_move_verdict if profile == "full_move" else weighted_verdict,
            "dpo_chosen_eligible": full_move_verdict == "pass", "clean_single_omission": clean_omission,
            "omitted_object_id": omitted_id, "observations": data}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(args.observations.resolve() != args.output.resolve(), "Output must not overwrite input observations")
    data = json.loads(args.observations.read_text(encoding="utf-8-sig"))
    result = evaluate(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("case_id", "verdict", "weighted_score", "completion",
                                                  "weighted_verdict", "full_move_verdict", "clean_single_omission")},
                     ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Invalid observations: {error}") from error
