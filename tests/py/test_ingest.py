import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "analytics"))
import ingest  # noqa: E402
import ucrew_bank as ub  # noqa: E402

MAKE = ROOT / "analytics" / "make_sample_data.py"
NODE = shutil.which("node")


def sample(tmp: Path, students=3):
    subprocess.run([sys.executable, str(MAKE), str(tmp), "--students", str(students)], check=True, capture_output=True)
    return sorted(tmp.glob("*.json"))


def node_fixture(attempt_id="fixture-1"):
    out = subprocess.run([NODE, str(ROOT / "tests/js/make_fixture.mjs"), attempt_id], check=True, capture_output=True, text=True, cwd=ROOT)
    return json.loads(out.stdout)


class Ingest(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)
        self.wb = self.tmp / "results.xlsx"
        ub.build(out_dir=self.tmp / "site-data")  # makes sure bank loads

    def tearDown(self):
        self._t.cleanup()

    def run_ingest(self, *paths):
        return ingest.main([*map(str, paths), "--workbook", str(self.wb)])

    def counts(self):
        wb = load_workbook(self.wb)
        return wb["Attempts"].max_row - 1, wb["Responses"].max_row - 1

    def test_ingest_is_idempotent(self):
        files = sample(self.tmp / "in", 3)
        self.assertEqual(self.run_ingest(self.tmp / "in"), 0)
        self.assertEqual(self.counts(), (6, 6 * 33))
        self.assertEqual(self.run_ingest(self.tmp / "in"), 0)
        self.assertEqual(self.counts(), (6, 6 * 33), "second run adds nothing")
        self.assertEqual(len(files), 6)

    def test_new_files_are_appended_and_attempt_numbers_follow_dates(self):
        files = sample(self.tmp / "in", 2)
        later = [f for f in files if f.name.endswith("t2.json")]
        earlier = [f for f in files if f.name.endswith("t1.json")]
        self.run_ingest(*later)   # the second test arrives first...
        self.run_ingest(*earlier)  # ...then the first test
        ws = load_workbook(self.wb)["Attempts"]
        rows = [(r[2], r[4], r[6]) for r in ws.iter_rows(min_row=2, values_only=True)]
        for email in {r[0] for r in rows}:
            mine = sorted((r for r in rows if r[0] == email), key=lambda r: r[2])
            self.assertEqual([r[1] for r in mine], [1, 2], "attempt # is by submit date, not arrival order")

    def test_bad_inputs_are_reported_not_fatal(self):
        d = self.tmp / "in"
        d.mkdir()
        good = sample(self.tmp / "good", 1)[0]
        (d / "good.json").write_text(good.read_text())
        (d / "broken.json").write_text("{not json")
        (d / "wrong.json").write_text(json.dumps({"schema": 9}))
        (d / "history.json").write_text(json.dumps({"kind": "ucrew-history", "attempts": []}))
        (d / "empty.txt").write_text("nothing here")
        self.assertEqual(self.run_ingest(d), 2, "exit code 2 signals unreadable files")
        self.assertEqual(self.counts()[0], 1, "the good file was still ingested")

    def test_regrades_from_bank_when_student_file_disagrees(self):
        f = sample(self.tmp / "in", 1)[0]
        obj = json.loads(f.read_text())
        obj["answers"][0]["ok"] = 1 - obj["answers"][0]["ok"]  # tamper
        f.write_text(json.dumps(obj))
        self.run_ingest(f)
        truth = {a["q"]: a for a in json.loads(sorted((self.tmp / "in").glob("*.json"))[0].read_text())["answers"]}
        ws = load_workbook(self.wb)["Responses"]
        first = next(ws.iter_rows(min_row=2, values_only=True))
        bank = ub.load_compiled()
        expect = 1 if first[10] == bank["questions"][first[7]]["answer"] else 0
        self.assertEqual(first[12], expect)

    def test_eml_with_attachment_and_with_code_only(self):
        files = sample(self.tmp / "in", 2)
        a, b = json.loads(files[0].read_text()), json.loads(files[1].read_text())
        # 1) attachment
        m = EmailMessage()
        m["Subject"], m["From"], m["To"] = "results", "s@utah.edu", "c@utah.edu"
        m.set_content("Attached")
        m.add_attachment(json.dumps(a).encode(), maintype="application", subtype="json", filename="results.json")
        (self.tmp / "with_attachment.eml").write_bytes(bytes(m))
        # 2) code in the body, wrapped and quoted-printable, no attachment
        import base64, gzip
        code = "UCREW1." + base64.urlsafe_b64encode(gzip.compress(json.dumps(b).encode())).decode().rstrip("=")
        wrapped = "\n".join(code[i:i + 72] for i in range(0, len(code), 72))
        m2 = EmailMessage()
        m2["Subject"] = "results"
        m2.set_content(f"Hi\n\n-----BEGIN UCREW RESULTS-----\n{wrapped}\n-----END UCREW RESULTS-----\n\nThanks")
        (self.tmp / "code_only.eml").write_bytes(bytes(m2))
        self.assertEqual(self.run_ingest(self.tmp / "with_attachment.eml", self.tmp / "code_only.eml"), 0)
        self.assertEqual(self.counts()[0], 2)

    def test_same_attempt_attached_and_pasted_counts_once(self):
        f = sample(self.tmp / "in", 1)[0]
        obj = json.loads(f.read_text())
        import base64, gzip
        code = "UCREW1." + base64.urlsafe_b64encode(gzip.compress(json.dumps(obj).encode())).decode().rstrip("=")
        m = EmailMessage()
        m.set_content(f"-----BEGIN UCREW RESULTS-----\n{code}\n-----END UCREW RESULTS-----")
        m.add_attachment(json.dumps(obj).encode(), maintype="application", subtype="json", filename="r.json")
        (self.tmp / "both.eml").write_bytes(bytes(m))
        self.run_ingest(self.tmp / "both.eml")
        self.assertEqual(self.counts()[0], 1)

    @unittest.skipUnless(NODE, "node not installed")
    def test_browser_export_format_is_readable(self):
        fx = node_fixture("browser-1")
        (self.tmp / "file.json").write_text(json.dumps(fx["export"], indent=2))
        fx2 = node_fixture("browser-2")
        (self.tmp / "email.txt").write_text(f"Hello\n\n{fx2['wrapped']}\n\nCreed")
        self.assertEqual(self.run_ingest(self.tmp / "file.json", self.tmp / "email.txt"), 0)
        wb = load_workbook(self.wb)
        att = list(wb["Attempts"].iter_rows(min_row=2, values_only=True))
        self.assertEqual({r[0] for r in att}, {"browser-1", "browser-2"})
        self.assertEqual(att[0][2], "fixture@utah.edu")
        resp = list(wb["Responses"].iter_rows(min_row=2, values_only=True))
        self.assertTrue(all(r[9] == "Yes" for r in resp), "hashes from the browser match the current bank")
        self.assertEqual({r[13] for r in resp}, {"Knew it", "Looked it up", "Guessed"})

    def test_user_sheets_survive_and_generated_sheets_are_rebuilt(self):
        sample(self.tmp / "in", 1)
        self.run_ingest(self.tmp / "in")
        wb = load_workbook(self.wb)
        wb.create_sheet("My notes")["A1"] = "keep me"
        wb["Section Summary"]["B3"] = "Fall 2026"
        wb.save(self.wb)
        more = sample(self.tmp / "more", 2)
        self.run_ingest(*[f for f in more if "student02" in f.name])
        wb = load_workbook(self.wb)
        self.assertEqual(wb["My notes"]["A1"].value, "keep me")
        self.assertEqual(wb["Attempts"].max_row - 1, 4)
        self.assertEqual(wb["Section Summary"]["B3"].value, "All", "generated sheets reset; documented in README")
        self.assertIn("Item Analysis", wb.sheetnames)


if __name__ == "__main__":
    unittest.main()
