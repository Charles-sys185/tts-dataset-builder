"""Integration tests using frozen public demo cases, no network or model required."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tts-dataset-builder" / "scripts"))
import audit_splits as audit
from dataset_contract import text_sha


class SplitAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = ROOT / "examples" / "home-60" / "dataset-frozen.json"

    def make(self, part, raw, spoken=None, standard=None, frozen=True, policy="standardized"):
        data = json.loads(self.base.read_text(encoding="utf-8-sig"))
        for i, c in enumerate(data["cases"]):
            text = f"{part} line {i}" if i else raw
            read = spoken if (i == 0 and spoken) else text
            c.update(original_text=text, standard_reading=(standard if i == 0 and standard else read),
                     spoken_text=read, original_text_sha256=text_sha(text), spoken_text_sha256=text_sha(read))
        data.update(dataset_id=part, input_policy=policy, state="frozen" if frozen else "draft")
        path = self.root / (part + ".json")
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = audit.main(list(args))
        return rc, out.getvalue()

    def test_demo_self_match(self):
        rc, s = self.cli("train="+str(self.base), "test="+str(self.base))
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(s)["splits"]["test"]["affected_cases"], 60)

    def test_same_local_ids_are_not_evidence(self):
        a, b = self.make("a", "2.5"), self.make("b", "25")
        rc, s = self.cli(f"a={a}", f"b={b}")
        self.assertEqual((rc, json.loads(s)["shared_keys"]), (0, 0))

    def test_cross_field(self):
        a = self.make("a", "8:00", "八点整")
        b = self.make("b", "八点整", "八时")
        result = audit.audit({"a": a, "b": b})
        self.assertEqual(result["shared_keys"], 1)
        self.assertNotIn("八点整", json.dumps(result, ensure_ascii=False))
        self.assertEqual(result["collisions"][0]["occurrences"][1]["fields"], ["original_text"])

    def test_standard_reading_alone(self):
        a, b = self.make("a", "8", "8", "八", policy="raw"), self.make("b", "八")
        self.assertEqual(audit.audit({"a": a, "b": b})["shared_keys"], 1)

    def test_canonical_and_whitespace(self):
        a, b = self.make("a", "Café  test"), self.make("b", "Cafe\u0301\ttest")
        self.assertEqual(audit.audit({"a": a, "b": b})["shared_keys"], 1)

    def test_multisplit_does_not_overcount(self):
        files = {p: self.make(p, "8", "八") for p in "abc"}
        r = audit.audit(files)
        self.assertEqual(r["shared_keys"], 2)
        self.assertEqual(len(r["pairwise"]), 3)
        self.assertEqual(r["splits"]["a"]["affected_cases"], 1)
        self.assertEqual(r, audit.audit(dict(reversed(list(files.items())))))

    def test_bad_input_and_drafts(self):
        d = self.make("dev", "test", frozen=False)
        for args in [(f"x={d}",), (f"x={d}", f"x={d}"), ("bad", f"b={d}"),
                     (f"x={d}", f"b={self.base}"), ("a=not-found", f"b={d}")]:
            self.assertEqual(self.cli(*args)[0], 2)

    def test_changed_frozen_text(self):
        a = self.make("a", "hello")
        a.write_text(a.read_text("utf-8").replace("hello", "bye"), encoding="utf-8")
        self.assertEqual(self.cli(f"a={a}", f"b={self.base}")[0], 2)

    def test_inconsistent_standardized_reading(self):
        a = self.make("a", "8", "八", "九")
        with self.assertRaisesRegex(ValueError, "standard reading"):
            audit.audit({"a": a, "b": self.base})

    def test_inconsistent_raw_or_unknown_policy(self):
        for policy in ('raw', 'typo'):
            a = self.make("a", "8", "八", "八", policy=policy)
            with self.assertRaises(ValueError):
                audit.audit({"a": a, "b": self.base})
