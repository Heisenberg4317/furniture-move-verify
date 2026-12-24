"""Convert observation metrics between objects and lossless positional arrays.

Each array holds [status, score, confidence, reason_zh, evidence] and optionally
a sixth object containing extra metric fields. All five values are mandatory.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path

if __package__:
    from .score_verification import METRICS, evaluate
else:
    from score_verification import METRICS, evaluate


FIELDS = ("status", "score", "confidence", "reason_zh", "evidence")


def _slots(data):
    """Visit only the scorer's metric locations. Metadata can have similar keys."""
    for i, item in enumerate(data["requested_objects"]):
        for key in METRICS:
            yield item["metrics"], key, f"requested_objects[{i}].metrics.{key}"
    for group, key in (("unrequested_objects", "preservation"), ("required_checks", "result")):
        for i, item in enumerate(data[group]):
            yield item, key, f"{group}[{i}].{key}"


def _unpack_metric(row, path):
    if len(row) not in (5, 6):
        raise ValueError(f"{path}: expected [status, score, confidence, reason_zh, evidence, optional extras]")
    metric = dict(zip(FIELDS, row))
    if len(row) == 6:
        extra = row[5]
        if not isinstance(extra, dict) or metric.keys() & extra.keys():
            raise ValueError(f"{path}: extras must be an object without any of {FIELDS}")
        metric.update(extra)
    return metric


def expand(data):
    """Return a validated independent observation with all metrics in object form."""
    result = deepcopy(data)
    try:
        for parent, key, path in _slots(result):
            value = parent[key]
            if isinstance(value, list):
                parent[key] = _unpack_metric(value, path)
        # Keep scoring rules (including evidence and applicability) in one place.
        evaluate(result)
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError(f"Invalid observation structure or value: {error}") from error
    return result


def pack(data):
    """Return an independent observation with all validated metrics in array form."""
    result = expand(data)
    for parent, key, _ in _slots(result):
        value = parent[key]
        row = [value[field] for field in FIELDS]
        extra = {k: v for k, v in value.items() if k not in FIELDS}
        if extra:
            row.append(extra)
        parent[key] = row
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("pack", "expand"))
    parser.add_argument("observations", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.observations.resolve() == args.output.resolve():
        parser.error("Output must not overwrite input observations")
    data = json.loads(args.observations.read_text(encoding="utf-8-sig"))
    if args.mode == "pack":
        text = json.dumps(pack(data), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    else:
        text = json.dumps(expand(data), ensure_ascii=False, allow_nan=False, indent=2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(f"Invalid observations: {error}") from error
