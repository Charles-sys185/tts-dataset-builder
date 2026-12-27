"""Audit exact text leakage between frozen TTS case sets (stdlib, Python 3.10+)."""
import argparse
from collections import defaultdict
import itertools
import json
from pathlib import Path
import sys

from dataset_contract import check, duplicate_key, safe_id, text_sha


def audit(named_paths):
    """Index raw, spoken and optional reading strings without printing private prompts."""
    if len(named_paths) < 2:
        raise ValueError("Provide at least two named splits")
    counts = {}
    index = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    for label, path in sorted(named_paths.items()):
        safe_id({"split": label}, "split", "argument")
        data, _ = check(path)
        if data["state"] != "frozen":
            raise ValueError(f"{label}: freeze after reviewing all readings first")
        if data.get("input_policy") not in (None, "raw", "standardized"):
            raise ValueError(f"{label}: unknown input policy")
        counts[label] = len(data["cases"])
        for row in data["cases"]:
            if data.get("input_policy") == "raw" and row["original_text"] != row["spoken_text"]:
                raise ValueError(f"{label}/{row['id']}: raw input must equal the original text")
            if data.get("input_policy") == "standardized" and row.get("standard_reading") != row["spoken_text"]:
                raise ValueError(f"{label}/{row['id']}: standard reading must equal the spoken input")
            for field in ("original_text", "standard_reading", "spoken_text"):
                value = row.get(field)
                if value is None and field == "standard_reading":
                    continue
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{label}/{row['id']}: invalid {field}")
                key = duplicate_key(value)
                index[key][label][row["id"]].add(field)

    groups = []
    affected = {label: set() for label in counts}
    pair_keys = defaultdict(int)
    for key, splits in index.items():
        if len(splits) < 2:
            continue
        refs = []
        for label, by_case in sorted(splits.items()):
            affected[label].update(by_case)
            refs.extend({"split": label, "case": case, "fields": sorted(fields)}
                        for case, fields in sorted(by_case.items()))
        for a, b in itertools.combinations(sorted(splits), 2):
            pair_keys[(a, b)] += 1
        groups.append({"text_digest": text_sha(key), "occurrences": refs})
    return {
        "schema": "split-audit/v1",
        "policy": "NFC + whitespace collapse; compare original, standard and spoken across roles",
        "splits": {s: {"cases": n, "affected_cases": len(affected[s])} for s, n in counts.items()},
        "pairwise": [{"splits": [a, b], "shared_keys": pair_keys[a, b]}
                     for a, b in itertools.combinations(sorted(counts), 2)],
        "shared_keys": len(groups),
        "collisions": sorted(groups, key=lambda r: r["text_digest"]),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sets", nargs="+", metavar="NAME=FROZEN_JSON")
    args = p.parse_args(argv)
    try:
        paths = {}
        for arg in args.sets:
            name, sep, filename = arg.partition("=")
            if not sep or not filename or name in paths:
                raise ValueError("Supply unique NAME=PATH arguments")
            paths[name] = Path(filename)
        report = audit(paths)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["shared_keys"] else 0


if __name__ == "__main__":
    sys.exit(main())
