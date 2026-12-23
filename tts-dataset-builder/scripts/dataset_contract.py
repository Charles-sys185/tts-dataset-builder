"""Validate and freeze a text-only TTS evaluation set without synthesizing audio."""

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import unicodedata

# Compatible with the established TTS text-dataset contract (v0.3.0).
# Kept self-contained so the dataset skill has no other skill dependency.
def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def text_sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


DIFFICULTIES = ("低", "中", "高")
LANGUAGES = ("Chinese", "English", "Auto")
AXES = ("scene", "difficulty", "language")
ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,80}")
# Limits from the Bumi text import parser and generation input confirmation.
BUMI_MAX_ROWS = 2000
BUMI_MAX_BYTES = 512 * 1024
BUMI_MAX_SPOKEN_CHARS = 4000
CSV_FIELDS = (
    "sample_id", "raw_text", "spoken_text", "language", "scene", "difficulty",
    "focus", "text_id", "provenance", "reading_approved", "reading_rules_version",
    "original_text_sha256", "spoken_text_sha256", "reuse_of", "reuse_reason",
)


def required_text(obj, field, label):
    value = obj.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: missing or empty {field}")
    return value


def safe_id(obj, field, label):
    value = required_text(obj, field, label)
    if not ID_PATTERN.fullmatch(value):
        raise ValueError(f"{label}: {field} must use 1–80 ASCII letters, digits, hyphens or underscores")
    return value


def duplicate_key(text):
    # Detect accidental whitespace/canonical Unicode duplicates, without modifying text or its hash.
    return " ".join(unicodedata.normalize("NFC", text).split())


def verify_hash(case, field, value, required):
    key = f"{field}_sha256"
    digest = text_sha(value) if value is not None else None
    if key in case and case[key] != digest:
        raise ValueError(f"{case['id']}: {key} does not match the exact text")
    if required and key not in case:
        raise ValueError(f"{case['id']}: frozen case is missing {key}")
    return digest


def coverage_differences(plan, counts, total):
    if not isinstance(plan, dict) or set(plan) - {"total", *AXES}:
        raise ValueError("plan may contain total, scene, difficulty and language")
    differences = []
    if "total" in plan:
        if type(plan["total"]) is not int or plan["total"] < 0:
            raise ValueError("plan.total must be a nonnegative integer")
        if plan["total"] != total:
            differences.append({"axis": "total", "expected": plan["total"], "actual": total})
    for axis in AXES:
        if axis not in plan:
            continue
        target = plan[axis]
        if not isinstance(target, dict) or any(
            not isinstance(key, str) or not key.strip() or type(value) is not int or value < 0
            for key, value in target.items()
        ):
            raise ValueError(f"plan.{axis} must map names to nonnegative integer counts")
        valid_values = {"difficulty": DIFFICULTIES, "language": LANGUAGES}.get(axis)
        if valid_values and set(target) - set(valid_values):
            raise ValueError(f"plan.{axis} contains unsupported values")
        observed = counts[axis]
        for category in sorted(set(target) | set(observed)):
            expected, actual = target.get(category, 0), observed.get(category, 0)
            if actual != expected:
                differences.append({
                    "axis": axis, "category": category, "expected": expected, "actual": actual,
                })
    return differences


def make_csv(cases):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for case in cases:
        row = {field: case.get(field, "") for field in CSV_FIELDS}
        row["sample_id"] = case["id"]
        row["raw_text"] = case["original_text"]
        row["reading_approved"] = "true" if case["reading_approved"] else "false"
        writer.writerow(row)
    return stream.getvalue().encode("utf-8-sig")


def check(manifest):
    dataset = read(manifest)
    if (not isinstance(dataset, dict) or type(dataset.get("schema_version")) is not int
            or dataset.get("schema_version") != 1):
        raise ValueError("Expected a dataset_cases object with schema_version=1")
    dataset_id = safe_id(dataset, "dataset_id", "dataset")
    revision = required_text(dataset, "revision", "dataset")
    state = dataset.get("state", "draft")
    if state not in ("draft", "frozen"):
        raise ValueError("state must be draft or frozen")
    cases = dataset.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a nonempty array")

    canonical_raw = {}
    canonical_spoken = {}
    canonical_by_id = {}
    seen_ids = set()
    text_ids = set()
    pending = []
    counts = {axis: Counter() for axis in AXES}
    confirmed = []

    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Each case must be an object")
        case_id = safe_id(case, "id", "case")
        if case_id in seen_ids:
            raise ValueError(f"Duplicate case ID: {case_id}")
        seen_ids.add(case_id)
        raw = required_text(case, "original_text", case_id)
        required_text(case, "scene", case_id)
        required_text(case, "focus", case_id)
        required_text(case, "provenance", case_id)
        if case.get("difficulty") not in DIFFICULTIES:
            raise ValueError(f"{case_id}: difficulty must be 低/中/高")
        if case.get("language") not in LANGUAGES:
            raise ValueError(f"{case_id}: language must be Chinese/English/Auto")
        approved = case.get("reading_approved")
        if type(approved) is not bool:
            raise ValueError(f"{case_id}: reading_approved must be a JSON boolean")
        spoken = case.get("spoken_text")
        if spoken is not None and not isinstance(spoken, str):
            raise ValueError(f"{case_id}: spoken_text must be a string or null")
        if isinstance(spoken, str) and not spoken.strip():
            raise ValueError(f"{case_id}: use null for an undecided spoken_text")
        if approved:
            required_text(case, "spoken_text", case_id)
            required_text(case, "reading_rules_version", case_id)
        else:
            pending.append(case_id)
        if "reading_rules_version" in case and not isinstance(case["reading_rules_version"], str):
            raise ValueError(f"{case_id}: reading_rules_version must be a string")

        raw_hash = verify_hash(case, "original_text", raw, state == "frozen")
        spoken_hash = verify_hash(case, "spoken_text", spoken, state == "frozen")
        raw_key = duplicate_key(raw)
        spoken_key = duplicate_key(spoken) if spoken is not None else None
        matches = {canonical_raw.get(raw_key), canonical_spoken.get(spoken_key)} - {None}
        reuse_of = case.get("reuse_of")
        if reuse_of is not None and (not isinstance(reuse_of, str) or not ID_PATTERN.fullmatch(reuse_of)):
            raise ValueError(f"{case_id}: invalid reuse_of")
        if matches:
            if len(matches) != 1 or reuse_of not in matches:
                raise ValueError(f"{case_id}: duplicate original or spoken text; declare exact intentional reuse")
            canonical = canonical_by_id[reuse_of]
            if raw != canonical["original_text"] or spoken != canonical.get("spoken_text"):
                raise ValueError(f"{case_id}: reuse must preserve the exact original and spoken text")
            required_text(case, "reuse_reason", case_id)
            text_id = canonical["text_id"]
            if case.get("text_id", text_id) != text_id:
                raise ValueError(f"{case_id}: reuse must retain the canonical text_id")
        else:
            if reuse_of is not None or "reuse_reason" in case:
                raise ValueError(f"{case_id}: reuse_of must refer to an earlier canonical case with identical text")
            text_id = case.get("text_id", case_id)
            if not isinstance(text_id, str) or not ID_PATTERN.fullmatch(text_id):
                raise ValueError(f"{case_id}: invalid text_id")
            if text_id in text_ids:
                raise ValueError(f"{case_id}: text_id refers to different text")
            text_ids.add(text_id)

        if state == "frozen" and case.get("text_id") != text_id:
            raise ValueError(f"{case_id}: frozen case is missing canonical text_id")
        resolved = {
            **case, "text_id": text_id, "original_text_sha256": raw_hash,
            "spoken_text_sha256": spoken_hash,
        }
        if not matches:
            canonical_raw[raw_key] = case_id
            if spoken_key is not None:
                canonical_spoken[spoken_key] = case_id
            canonical_by_id[case_id] = resolved
        confirmed.append(resolved)
        for axis in AXES:
            counts[axis][case[axis]] += 1

    differences = coverage_differences(dataset.get("plan", {}), counts, len(confirmed))
    if state == "frozen" and (pending or differences):
        raise ValueError("Frozen dataset contains pending readings or unfulfilled planned coverage")

    csv_data = make_csv(confirmed)
    bumi_issues = []
    if len(confirmed) > BUMI_MAX_ROWS:
        bumi_issues.append(f"CSV exceeds the Bumi import limit of {BUMI_MAX_ROWS} rows")
    if len(csv_data) > BUMI_MAX_BYTES:
        bumi_issues.append(f"CSV exceeds the Bumi import limit of {BUMI_MAX_BYTES} bytes")
    long_cases = [case["id"] for case in confirmed
                  if len(case["spoken_text"] or "") > BUMI_MAX_SPOKEN_CHARS]
    if long_cases:
        bumi_issues.append(f"Cases exceed the Bumi spoken input limit of {BUMI_MAX_SPOKEN_CHARS} characters: "
                           + ", ".join(long_cases))
    summary = {
        "dataset_id": dataset_id, "revision": revision, "state": state,
        "cases": len(confirmed), "unique_texts": len(text_ids),
        "intentional_reuse_cases": len(confirmed) - len(text_ids),
        "approved_readings": len(confirmed) - len(pending), "pending_readings": pending,
        "coverage": {axis: dict(sorted(counter.items())) for axis, counter in counts.items()},
        "plan_differences": differences, "ready_to_freeze": not pending and not differences,
        "bumi_csv_bytes": len(csv_data), "bumi_csv_issues": bumi_issues,
    }
    return {**dataset, "state": state, "cases": confirmed}, summary


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def freeze(manifest, out, json_only=False):
    dataset, summary = check(manifest)
    if not summary["ready_to_freeze"]:
        raise ValueError("Cannot freeze while readings are pending or planned coverage differs. Run check.")
    if not json_only and summary["bumi_csv_issues"]:
        raise ValueError("; ".join(summary["bumi_csv_issues"]) + ". Split the import or use --json-only.")
    dataset["state"] = "frozen"
    summary["state"] = "frozen"
    artifacts = {"dataset-frozen.json": json_bytes(dataset)}
    if not json_only:
        artifacts["dataset.csv"] = make_csv(dataset["cases"])
    summary["files_sha256"] = {name: hashlib.sha256(contents).hexdigest()
                               for name, contents in artifacts.items()}
    artifacts["coverage.json"] = json_bytes(summary)

    destination = Path(out)
    destination.mkdir(parents=True, exist_ok=False)
    written = []
    try:
        for name, contents in artifacts.items():
            path = destination / name
            with path.open("xb") as handle:
                written.append(path)
                handle.write(contents)
    except OSError:
        # The directory and these files were created by this invocation.
        for path in written:
            path.unlink(missing_ok=True)
        destination.rmdir()
        raise
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    command = subparsers.add_parser("check", help="Check text-case contract and describe coverage")
    command.add_argument("manifest")
    command = subparsers.add_parser("freeze", help="Write confirmed text set and Bumi-compatible CSV")
    command.add_argument("manifest")
    command.add_argument("--out", required=True)
    command.add_argument("--json-only", action="store_true", help="Freeze without the Bumi CSV")
    args = parser.parse_args()
    try:
        if args.command == "check":
            _, summary = check(args.manifest)
        else:
            summary = freeze(args.manifest, args.out, args.json_only)
    except (ValueError, OSError) as error:
        print(f"dataset_cases: {error}", file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

