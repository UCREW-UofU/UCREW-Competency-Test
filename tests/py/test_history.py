import datetime as dt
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
import export_history as eh  # noqa: E402
import ingest  # noqa: E402
import ucrew_bank as ub  # noqa: E402
import workbook as wbk  # noqa: E402
from workbook import S_COHORT, S_TRENDS, Store, build_workbook  # noqa: E402

NODE = shutil.which("node")
MAKE = ROOT / "analytics" / "make_sample_data.py"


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


def _att(aid, name, email, cohort):
    return {"attempt_id": aid, "name": name, "email": email, "cohort": cohort}


class Unreadable(unittest.TestCase):
    """Files ingest cannot read must be reported, never silently dropped."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)
        ub.build(out_dir=self.tmp / "site-data")
        subprocess.run([sys.executable, str(MAKE), str(self.tmp / "in"), "--students", "1"], check=True, capture_output=True)
        self.wb = self.tmp / "results.xlsx"

    def tearDown(self):
        self._t.cleanup()

    def run_ingest(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ingest.main([str(self.tmp / "in"), "--workbook", str(self.wb)])
        return code, buf.getvalue()

    def test_msg_and_other_files_in_a_folder_are_listed(self):
        (self.tmp / "in" / "Results from Ann.msg").write_bytes(b"\xd0\xcf\x11\xe0 binary outlook message")
        (self.tmp / "in" / "scores.pdf").write_bytes(b"%PDF-1.4")
        code, out = self.run_ingest()
        self.assertEqual(code, 0, "the readable files still load")
        self.assertIn("2 file(s) in the folder were NOT read", out)
        self.assertIn("Results from Ann.msg", out)
        self.assertIn("save the email's .json attachment", out)
        self.assertIn("scores.pdf", out)
        self.assertIn("2 new", out)

    def test_clean_folder_has_no_unread_notice(self):
        code, out = self.run_ingest()
        self.assertEqual(code, 0)
        self.assertNotIn("NOT read", out)

    def test_hidden_files_and_the_workbook_are_not_reported(self):
        (self.tmp / "in" / ".DS_Store").write_bytes(b"x")
        (self.tmp / "in" / "old.xlsx").write_bytes(b"x")
        self.assertNotIn("NOT read", self.run_ingest()[1])

    def test_named_msg_file_reports_empty(self):
        msg = self.tmp / "Results.msg"
        msg.write_bytes(b"\xd0\xcf\x11\xe0 binary outlook message")
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ingest.main([str(msg), "--workbook", str(self.wb)])
        self.assertIn("EMPTY   Results.msg", buf.getvalue())
        self.assertIn("save the email's .json attachment", buf.getvalue())


class Identity(unittest.TestCase):
    """Students type their own details, so ingest flags anything that looks like a typo or a duplicate."""

    def warn(self, *attempts):
        return ingest.identity_warnings(ingest.Store(attempts=list(attempts)))

    def test_clean_roster_has_no_warnings(self):
        self.assertEqual(self.warn(_att("1", "Ann Lee", "ann@utah.edu", "Fall 2026"),
                                   _att("2", "Ann Lee", "ann@utah.edu", "Fall 2026"),
                                   _att("3", "Ben Ode", "ben@utah.edu", "Spring 2027")), [])

    def test_changed_name_or_cohort_for_one_email(self):
        text = " | ".join(self.warn(_att("1", "Ann Lee", "ann@utah.edu", "Fall 2026"),
                                    _att("2", "Anne Lee", "ann@utah.edu", "Spring 2027")))
        self.assertIn("different names: Ann Lee, Anne Lee", text)
        self.assertIn("different cohorts: Fall 2026, Spring 2027", text)

    def test_same_name_on_two_emails(self):
        text = " | ".join(self.warn(_att("1", "Ann Lee", "ann@utah.edu", "Fall 2026"),
                                    _att("2", "ann  LEE", "u0123456@utah.edu", "Fall 2026")))
        self.assertIn("one student on several emails", text)
        self.assertEqual(text.count("look alike"), 0, "a pair is reported once")

    def test_similar_emails_look_like_a_typo(self):
        text = " | ".join(self.warn(_att("1", "Jo Smith", "jsmith@utah.edu", "Fall 2026"),
                                    _att("2", "Joe Smyth", "jsmth@utah.edu", "Fall 2026")))
        self.assertIn("possible typo? jsmith@utah.edu and jsmth@utah.edu", text)

    def test_similar_emails_alone_are_not_flagged(self):
        self.assertEqual(self.warn(_att("1", "Ann Lee", "u1234567@utah.edu", "Fall 2026"),
                                   _att("2", "Raj Patel", "u1234568@utah.edu", "Fall 2026")), [])

    def test_unrelated_students_are_not_flagged(self):
        self.assertEqual(self.warn(_att("1", "Ann Lee", "ann.lee@utah.edu", "Fall 2026"),
                                   _att("2", "Raj Patel", "raj.patel@utah.edu", "Fall 2026")), [])


class Trends(unittest.TestCase):
    """The Trends sheet and the UCREW branding on the workbook."""

    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._t.name)
        cls.wb_path = cls.tmp / "results.xlsx"
        subprocess.run([sys.executable, str(MAKE), str(cls.tmp / "in"), "--students", "12", "--history"],
                       check=True, capture_output=True)
        assert ingest.main([str(cls.tmp / "in"), "--workbook", str(cls.wb_path)]) == 0
        cls.wb = load_workbook(cls.wb_path)

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    def test_sheet_is_after_progress_with_three_bar_and_five_line_charts(self):
        names = self.wb.sheetnames
        self.assertEqual(names[names.index("Progress") + 1], S_TRENDS)
        ws = self.wb[S_TRENDS]
        self.assertEqual([type(c).__name__ for c in ws._charts], ["BarChart"] * 3 + ["LineChart"] * 5)
        by_semester, by_cohort, change = ws._charts[:3]
        self.assertGreaterEqual(len(by_semester.series), 3, "one bar per semester in every cluster")
        self.assertEqual(len(by_cohort.series), 4, "one bar per cohort")
        self.assertEqual(len(change.series), 3, "one bar per neighbouring pair of cohorts")
        month = ws._charts[3]
        self.assertEqual(len(month.series), 1 + 4, "All students plus the four cohorts")

    def _block(self, ws, marker):
        hdr = next(r for r in range(1, ws.max_row) if ws.cell(row=r, column=2).value == marker)
        head = []
        for c in range(1, 20):
            v = ws.cell(row=hdr, column=c).value
            if v is None:
                break
            head.append(v)
        rows = []
        r = hdr + 1
        while ws.cell(row=r, column=1).value is not None:
            rows.append(r)
            r += 1
        return hdr, head, rows

    def test_semester_cohort_and_change_tables(self):
        ws = self.wb[S_TRENDS]
        hdr, head, rows = self._block(ws, "All semesters")
        self.assertEqual(head[:2], ["Area", "All semesters"])
        self.assertEqual(head[2:], sorted(head[2:], key=lambda t: (int(t[-4:]), ["Spring", "Summer", "Fall"].index(t.split()[0]))))
        labels = [ws.cell(row=r, column=1).value for r in rows]
        self.assertEqual(labels[-1], "All areas")
        self.assertIn("Philosophy & Core Mantras", labels)
        self.assertIn("Tests", labels)
        area_row = rows[labels.index("Philosophy & Core Mantras")]
        formula = str(ws.cell(row=area_row, column=3).value)
        self.assertIn("COUNTIFS", formula)
        self.assertIn("$G$4", formula, "the Tests dropdown drives it")
        _, head2, rows2 = self._block(ws, "All cohorts")
        self.assertEqual(head2[2:], ["Spring 2025", "Fall 2025", "Spring 2026", "Fall 2026"], "cohorts run oldest to newest")
        _, head3, rows3 = self._block(ws, "Newest vs oldest")
        self.assertEqual(head3[2:], ["Fall 2025 vs Spring 2025", "Spring 2026 vs Fall 2025", "Fall 2026 vs Spring 2026"])
        self.assertEqual(len(rows3), len(rows2) - 1, "no Tests row in the change table")

    def test_tests_dropdown_next_to_the_area_dropdown(self):
        ws = self.wb[S_TRENDS]
        self.assertEqual(ws["B4"].value, "All tests")
        self.assertIn("$B$4", ws["G4"].value)
        cells = {str(rng) for dv in ws.data_validations.dataValidation for rng in dv.sqref.ranges}
        self.assertEqual(cells, {"B3", "B4"})

    def test_term_helpers(self):
        self.assertEqual(wbk._term_of(dt.date(2026, 5, 31)), (2026, 0))
        self.assertEqual(wbk._term_of(dt.date(2026, 6, 1)), (2026, 1))
        self.assertEqual(wbk._term_of(dt.date(2026, 8, 1)), (2026, 2))
        self.assertEqual(wbk._term_bounds((2026, 2)), (dt.date(2026, 8, 1), dt.date(2027, 1, 1)))
        self.assertEqual(wbk._term_bounds((2026, 0)), (dt.date(2026, 1, 1), dt.date(2026, 6, 1)))
        self.assertEqual(wbk._cohort_order(["Fall 2026", "Demo", "Spring 2025", "Summer 2025", "Other"]),
                         ["Spring 2025", "Summer 2025", "Fall 2026", "Demo", "Other"])
        ramp = wbk._ramp(5)
        self.assertEqual((ramp[0], ramp[-1]), ("BFC8C8", wbk.CRIMSON))
        self.assertEqual(wbk._ramp(1), [wbk.CRIMSON])

    def test_months_span_the_history_and_gaps_stay_empty(self):
        ws = self.wb[S_TRENDS]
        hdr = next(r for r in range(1, ws.max_row) if ws.cell(row=r, column=1).value == "Month")
        head = [c.value for c in ws[hdr]][:7]
        self.assertEqual(head[:3], ["Month", "Tests", "All students"])
        rows = []
        for r in range(hdr + 1, ws.max_row):
            if not isinstance(ws.cell(row=r, column=1).value, dt.datetime):
                break
            rows.append(r)
        self.assertGreaterEqual(len(rows), 5, "a few semesters of history")
        col = {name: i + 1 for i, name in enumerate(head)}
        self.assertTrue(str(ws.cell(row=rows[0], column=3).value).startswith("=IFERROR("))
        self.assertIsNone(ws.cell(row=rows[0], column=col["Fall 2026"]).value, "no test yet for a cohort that had not started")
        self.assertIsNotNone(ws.cell(row=rows[-1], column=col["Fall 2026"]).value)

    def test_every_analysis_sheet_has_the_logo_and_title_bar(self):
        for name in ("README", "Section Summary", "By Cohort", "Progress", S_TRENDS, "Student Progress", "Item Analysis"):
            ws = self.wb[name]
            self.assertEqual(len(ws._images), 1, name)
            self.assertEqual(ws["A1"].border.bottom.style, "thick", name)
        self.assertEqual(self.wb["Section Summary"]["B1"].value, "Section summary")
        self.assertIsNone(self.wb["Section Summary"]["A1"].value)
        self.assertEqual(self.wb[S_TRENDS]["B1"].value, "Trends over time")

    def test_raw_data_sheets_are_left_plain(self):
        for name in ("Attempts", "Responses"):
            ws = self.wb[name]
            self.assertEqual(len(ws._images), 0)
            self.assertEqual(ws["A1"].value, "Attempt ID")

    def test_rebuild_keeps_everything(self):
        self.assertEqual(ingest.main(["--rebuild", "--workbook", str(self.wb_path)]), 0)
        again = load_workbook(self.wb_path)
        self.assertEqual(len(again[S_TRENDS]._charts), 8)
        self.assertEqual(len(again["Section Summary"]._images), 1)

    def test_empty_workbook_still_builds(self):
        path = self.tmp / "empty.xlsx"
        build_workbook(path, Store(), ub.load_meta(), ub.load_compiled())
        ws = load_workbook(path)[S_TRENDS]
        self.assertIn("No data yet", ws["A3"].value)
        self.assertEqual(len(ws._charts), 0)

    def test_one_test_one_student(self):
        one = self.tmp / "one"
        subprocess.run([sys.executable, str(MAKE), str(one / "in"), "--students", "1"], check=True, capture_output=True)
        path = one / "r.xlsx"
        self.assertEqual(ingest.main([str(next((one / "in").glob("*_t1.json"))), "--workbook", str(path)]), 0)
        ws = load_workbook(path)[S_TRENDS]
        self.assertEqual(len(ws._charts), 7, "the change-between-cohorts chart needs two cohorts")


class Rebuild(unittest.TestCase):
    def test_hand_fix_then_rebuild_updates_generated_sheets(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            wb = tmp / "results.xlsx"
            ub.build(out_dir=tmp / "site-data")
            subprocess.run([sys.executable, str(MAKE), str(tmp / "in"), "--students", "2"], check=True, capture_output=True)
            self.assertEqual(ingest.main([str(tmp / "in"), "--workbook", str(wb)]), 0)
            book = load_workbook(wb)
            ws = book["Attempts"]
            head = [c.value for c in ws[1]]
            col = head.index("Cohort") + 1
            for row in range(2, ws.max_row + 1):
                ws.cell(row=row, column=col, value="Fall 2031")
            book.save(wb)
            self.assertEqual(ingest.main(["--rebuild", "--workbook", str(wb)]), 0)
            sheet = load_workbook(wb)[S_COHORT]
            seen = {c.value for row in sheet.iter_rows() for c in row}
            self.assertIn("Fall 2031", seen)
            self.assertNotIn("Spring 2027", seen)
            self.assertEqual(ingest.main(["--rebuild", "--workbook", str(tmp / "missing.xlsx")]), 1)


if __name__ == "__main__":
    unittest.main()
