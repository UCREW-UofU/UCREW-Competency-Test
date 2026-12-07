import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import ucrew_bank as ub  # noqa: E402


def write_bank(tmp: Path, questions, sections=None):
    (tmp / "questions").mkdir(parents=True)
    (tmp / "images").mkdir()
    meta = {"parts": {1: "Part one"}, "sections": sections or [{"id": "alpha", "slug": "al", "title": "Alpha", "part": 1, "draw": 2}]}
    (tmp / "sections.yaml").write_text(yaml.safe_dump(meta))
    (tmp / "questions" / "alpha.yaml").write_text(yaml.safe_dump(questions))
    return tmp


def good(n=1, **kw):
    q = {"id": f"al-{n:03d}", "stem": f"Question {n}?", "answer": "B",
         "options": [{"id": "A", "text": "short"}, {"id": "B", "text": "right"}, {"id": "C", "text": "other"}, {"id": "D", "text": "more"}]}
    q.update(kw)
    return q


class RealBank(unittest.TestCase):
    def test_repo_bank_is_valid(self):
        meta = ub.load_meta()
        qs = ub.load_questions(meta)
        errors, _ = ub.validate(meta, qs)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(len(qs), 100)

    def test_build_is_deterministic_in_content(self):
        with tempfile.TemporaryDirectory() as out:
            a = ub.build(out_dir=Path(out))
            self.assertTrue((Path(out) / "bank.json").exists())
            self.assertTrue((Path(out) / "images").is_dir())
            b = ub.build(out_dir=Path(out))
            self.assertEqual(a["version"], b["version"])
            ids = [q["id"] for q in a["questions"]]
            self.assertEqual(len(ids), len(set(ids)))


class Validation(unittest.TestCase):
    def check(self, questions, sections=None):
        with tempfile.TemporaryDirectory() as t:
            bank = write_bank(Path(t) / "b", questions, sections)
            meta = ub.load_meta(bank)
            return ub.validate(meta, ub.load_questions(meta, bank), bank)

    def test_clean_question_passes(self):
        errors, _ = self.check([good(1), good(2)])
        self.assertEqual(errors, [])

    def test_catches_problems(self):
        cases = {
            "duplicate id": [good(1), good(1)],
            "answer not in options": [good(1, answer="Z")],
            "wrong slug": [good(1, id="zz-001")],
            "bad id format": [good(1, id="al-1")],
            "unknown key": [good(1, colour="red")],
            "missing stem": [good(1, stem="")],
            "identical options": [good(1, options=[{"id": "A", "text": "x"}, {"id": "B", "text": "x"}], answer="A")],
            "one option": [good(1, options=[{"id": "A", "text": "x"}], answer="A")],
            "missing image": [good(1, images=["images/nope.png"])],
            "bad status": [good(1, status="draft")],
        }
        for label, qs in cases.items():
            with self.subTest(label):
                errors, _ = self.check(qs)
                self.assertTrue(errors, f"{label} should be an error")

    def test_warnings_do_not_fail(self):
        qs = [good(1, options=[{"id": "A", "text": "All of the above"}, {"id": "B", "text": "a much longer correct answer here"},
                               {"id": "C", "text": "c"}, {"id": "D", "text": "d"}]),
              good(2, stem="Follow up: why?")]
        errors, warnings = self.check(qs)
        self.assertEqual(errors, [])
        text = "\n".join(warnings)
        self.assertIn("shuffle: false", text)
        self.assertIn("Follow up", text)
        self.assertIn("30% longer", text)

    def test_hash_changes_with_content_only(self):
        q = good(1)
        h = ub.question_hash(q, Path("."))
        self.assertEqual(h, ub.question_hash(copy.deepcopy(q), Path(".")))
        self.assertEqual(h, ub.question_hash({**q, "legacy": "x", "objective": "y"}, Path(".")))
        self.assertNotEqual(h, ub.question_hash({**q, "stem": "Different?"}, Path(".")))
        self.assertNotEqual(h, ub.question_hash({**q, "answer": "A"}, Path(".")))


class PoolReportTest(unittest.TestCase):
    def test_pool_equal_to_draw_repeats_everything(self):
        import random
        import pool_report as pr
        fr = pr.simulate(pool=4, draw=4, tests=3, runs=20, rng=random.Random(1))
        self.assertTrue(all(f == 1.0 for f in fr[0]))
        self.assertTrue(all(f == 0.0 for f in fr[1]))

    def test_large_pool_stays_mostly_new(self):
        import random
        import pool_report as pr
        fr = pr.simulate(pool=33, draw=6, tests=6, runs=200, rng=random.Random(1))
        self.assertGreaterEqual(sum(fr[5]) / len(fr[5]), 0.5)


if __name__ == "__main__":
    unittest.main()
