import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "analytics"))
import build_roster as br  # noqa: E402
import export_history as eh  # noqa: E402
import ingest  # noqa: E402
import ucrew_bank as ub  # noqa: E402

NODE = shutil.which("node")
MAKE = ROOT / "analytics" / "make_sample_data.py"


class Roster(unittest.TestCase):
    def rows(self, *extra):
        base = [{"name": "Ann Lee", "email": "ann@utah.edu", "cohort": "Fall 2026", "username": "", "password": ""}]
        return base + [dict(zip(["name", "email", "cohort", "username", "password"], e)) for e in extra]

    def test_fills_username_and_password(self):
        rows, fresh, problems = br.prepare(self.rows(), "utah.edu")
        self.assertEqual(problems, [])
        self.assertEqual(rows[0]["username"], "ann")
        self.assertRegex(rows[0]["password"], r"^[a-z]+-[a-z]+-[a-z]+-[a-z]+-\d\d$")
        self.assertEqual(len(fresh), 1)

    def test_existing_password_is_kept(self):
        rows, fresh, _ = br.prepare(self.rows(("Bo Kim", "bo@utah.edu", "Spring 2027", "bo", "keep-this-1")), "utah.edu")
        self.assertEqual(rows[1]["password"], "keep-this-1")
        self.assertEqual(len(fresh), 1, "only Ann needed a new password")

    def test_demo_cohort_may_use_a_short_password(self):
        _, _, problems = br.prepare(self.rows(("Creed", "creed@utah.edu", "Demo", "creed", "creed")), "utah.edu")
        self.assertEqual(problems, [])

    def test_problems_are_reported(self):
        _, _, problems = br.prepare(self.rows(
            ("B", "bo@gmail.com", "Fall 26", "ann", "x"),
            ("Cy Dee", "ann@utah.edu", "Demo", "cy", "longenough")), "utah.edu")
        text = " | ".join(problems)
        for needle in ("name is required", "@utah.edu", "cohort 'Fall 26'", "shorter than 6", "username 'ann' is also used", "email is also used"):
            self.assertIn(needle, text)

    def test_roster_file_hides_everything_but_opaque_blobs(self):
        rows, _, _ = br.prepare(self.rows(), "utah.edu")
        text = json.dumps(br.build_roster(rows, iterations=1000))
        for secret in ("Ann", "ann", rows[0]["password"], "utah.edu", "Fall"):
            self.assertNotIn(secret, text)

    def test_cli_round_trip_and_init(self):
        with tempfile.TemporaryDirectory() as d:
            path, out = Path(d) / "roster" / "roster.csv", Path(d) / "roster.json"
            self.assertEqual(br.main(["--init", str(path)]), 0)
            self.assertEqual(br.main([str(path), "--out", str(out)]), 0)
            def first_row():
                with path.open() as fh:
                    return next(csv.DictReader(fh))
            row = first_row()
            self.assertEqual(row["cohort"], "Demo")
            first = json.loads(out.read_text())["entries"][0]["c"]
            self.assertEqual(br.main([str(path), "--out", str(out)]), 0)
            self.assertEqual(first_row()["password"], row["password"], "re-running keeps passwords")
            self.assertNotEqual(json.loads(out.read_text())["entries"][0]["c"], first, "fresh salts each build")


class History(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)
        self.wb = self.tmp / "results.xlsx"
        ub.build(out_dir=self.tmp / "site-data")
        subprocess.run([sys.executable, str(MAKE), str(self.tmp / "in"), "--students", "2"], check=True, capture_output=True)
        self.assertEqual(ingest.main([str(self.tmp / "in"), "--workbook", str(self.wb)]), 0)

    def tearDown(self):
        self._t.cleanup()

    def test_list_and_lookup(self):
        out = self.tmp / "out"
        self.assertEqual(eh.main(["student01", "--workbook", str(self.wb), "--out", str(out)]), 0)
        self.assertEqual([p.name for p in out.iterdir()], ["ucrew-history_student01.json"])
        self.assertEqual(eh.main(["student", "--workbook", str(self.wb), "--out", str(out)]), 1, "ambiguous match refuses")
        self.assertEqual(eh.main(["nobody", "--workbook", str(self.wb), "--out", str(out)]), 1)
        self.assertEqual(eh.main(["--all", "--workbook", str(self.wb), "--out", str(out)]), 0)
        self.assertEqual(len(list(out.iterdir())), 2)

    def test_file_contents(self):
        out = self.tmp / "out"
        eh.main(["student02", "--workbook", str(self.wb), "--out", str(out)])
        doc = json.loads((out / "ucrew-history_student02.json").read_text())
        self.assertEqual(doc["kind"], "ucrew-history")
        self.assertEqual(doc["profile"]["email"], "student02@utah.edu")
        self.assertEqual(len(doc["attempts"]), 2)
        first, second = doc["attempts"]
        self.assertLess(first["submittedAt"], second["submittedAt"])
        self.assertTrue(all(a["sentAt"] for a in doc["attempts"]))
        a = first["answers"][0]
        self.assertEqual(sorted(a["order"]), sorted(o["id"] for o in a["snap"]["options"]))
        self.assertIn(a["snap"]["answer"], a["order"])
        self.assertEqual(len(first["answers"]), 33)

    def test_workbook_keeps_option_order(self):
        ws = load_workbook(self.wb)["Responses"]
        head = [c.value for c in ws[1]]
        self.assertEqual(head[-1], "Option order")
        self.assertTrue(all(len(r[-1]) >= 2 for r in ws.iter_rows(min_row=2, values_only=True)))

    @unittest.skipUnless(NODE, "node not installed")
    def test_site_restores_the_file_and_avoids_repeats(self):
        out = self.tmp / "out"
        eh.main(["student01", "--workbook", str(self.wb), "--out", str(out)])
        res = subprocess.run([NODE, str(ROOT / "tests/js/restore_check.mjs"), str(out / "ucrew-history_student01.json")],
                             check=True, capture_output=True, text=True, cwd=ROOT)
        r = json.loads(res.stdout)
        self.assertEqual((r["added"], r["again"], r["tests"]), (2, 0, 2))
        self.assertTrue(r["allSent"])
        self.assertEqual(r["withSnap"], r["answers"], "every answer matches the current bank, so review works")
        self.assertEqual(r["sections"], 8)
        self.assertGreater(r["seenQuestions"], 40)

    def test_reworded_question_keeps_score_but_drops_choices(self):
        bank = ub.load_compiled()
        qid = next(iter(bank["questions"]))
        row = {"question_id": qid, "hash": "deadbeef", "section_id": "x", "chosen": "A", "correct": 1, "how": "Guessed",
               "seconds": 5, "stem": "Old wording [older wording]", "order": "ABCD"}
        att = {"attempt_id": "a1", "bank_version": "old", "started": ingest.dt.datetime(2026, 1, 1), "submitted": ingest.dt.datetime(2026, 1, 1, 1)}
        built = eh.build_attempt(att, [row], bank)["answers"][0]
        self.assertEqual(built["snap"]["options"], [])
        self.assertEqual(built["snap"]["stem"], "Old wording")
        self.assertEqual((built["ok"], built["f"]), (True, "g"))

    def test_demo_cohort_is_skipped_by_default(self):
        d = self.tmp / "demo"
        d.mkdir()
        obj = json.loads(next((self.tmp / "in").glob("*.json")).read_text())
        obj.update(cohort="Demo", attempt_id="demo-1", email="demo@utah.edu")
        (d / "demo.json").write_text(json.dumps(obj))
        before = load_workbook(self.wb)["Attempts"].max_row
        ingest.main([str(d), "--workbook", str(self.wb)])
        self.assertEqual(load_workbook(self.wb)["Attempts"].max_row, before)
        ingest.main([str(d), "--workbook", str(self.wb), "--include-demo"])
        self.assertEqual(load_workbook(self.wb)["Attempts"].max_row, before + 1)


if __name__ == "__main__":
    unittest.main()
