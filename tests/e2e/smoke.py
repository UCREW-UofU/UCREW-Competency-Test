"""End-to-end smoke test with a real browser.

A student creates an account, takes a full test, exports, signs out; a second student shares
the browser; then the first student's browser data is wiped, they create the account again and
the history file made by analytics/export_history.py brings everything back. Also covers
sign-up errors, wrong passwords, and the "reset it on this computer" path.

Requires: pip install playwright && playwright install chromium
Usage: python tests/e2e/smoke.py [screenshot_dir]
Builds its own throwaway copy of the site (own bank, fixed semester list), so the real files are never touched.
"""
import functools
import http.server
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "analytics"))
import ucrew_bank  # noqa: E402

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
TMP = Path(tempfile.mkdtemp(prefix="ucrew-e2e-"))
SITE = TMP / "site"
DL = TMP / "downloads"
S1 = ("Student Test", "Student.Test@utah.edu", "Fall 2026", "alpha-beta-gamma-11")
S2 = ("Other Person", "other@utah.edu", "Spring 2027", "delta-echo-fox-22")


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def serve():
    shutil.copytree(ROOT / "site", SITE, ignore=shutil.ignore_patterns("data"))
    ucrew_bank.build(out_dir=SITE / "data")
    cfg = json.loads((SITE / "config.json").read_text())
    cfg["cohorts"] = ["Fall 2026", "Spring 2027"]  # fixed so the test doesn't depend on today's date
    (SITE / "config.json").write_text(json.dumps(cfg))
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=str(SITE))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def sign_in(page, email, password, keep=False):
    page.fill("#f-email", email)
    page.fill("#f-pass", password)
    if keep:
        page.check("#f-keep")
    page.click("button[type=submit]")


def open_sign_up(page):
    page.click("button:has-text('Create an account')")
    page.wait_for_selector("#f-name")


def sign_up(page, who, password=None, confirm=None, keep=False, submit=True):
    name, email, cohort, pw = who
    password = pw if password is None else password
    page.fill("#f-name", name)
    page.fill("#f-email", email)
    if cohort:
        page.select_option("#f-cohort", cohort)
    page.fill("#f-pass", password)
    page.fill("#f-pass2", password if confirm is None else confirm)
    if keep:
        page.check("#f-keep")
    if submit:
        page.click("button[type=submit]")


def take_test(page, answer_correct_every=2):
    bank = page.evaluate("fetch('data/bank.json').then(r => r.json())")
    answers = {q["id"]: q["answer"] for q in bank["questions"]}
    page.click("text=Take test")
    page.wait_for_selector(".stem")
    total = int(re.search(r"of (\d+)", page.inner_text(".where")).group(1))
    n = 0
    while n < total:
        stem = page.inner_text(".stem")
        qid = next(q["id"] for q in bank["questions"] if q["stem"].strip() == stem.strip())
        want = answers[qid]
        ids = [o.get_attribute("data-opt") for o in page.query_selector_all(".opt")]
        pick_id = want if not (n % answer_correct_every) else next(i for i in ids if i != want)
        page.click(f'[data-opt="{pick_id}"]')
        page.click(".chip >> nth=%d" % (n % 3))
        if n == 0:
            shot(page, "02-test-selected")
        page.click("text=Check answer")
        n += 1
        page.click("#next")
    page.wait_for_selector(".prof")
    return n


def main():
    DL.mkdir(parents=True, exist_ok=True)
    errors = []
    srv, base = serve()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(accept_downloads=True, viewport={"width": 1100, "height": 800})
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))

        # --- sign-in page, logo, and sign-up with its error messages
        page.goto(base + "/index.html")
        page.wait_for_selector("#f-email")
        page.wait_for_selector("img.brand-logo")
        assert page.evaluate("document.querySelector('img.brand-logo').naturalWidth") > 100, "logo did not load"
        shot(page, "00-signin")
        sign_in(page, "nobody@utah.edu", "whatever1")
        page.wait_for_selector(".form-error:has-text('no account')")
        open_sign_up(page)
        shot(page, "00c-signup")
        options = page.eval_on_selector_all("#f-cohort option", "els => els.map(e => e.value)")
        assert options == ["", "Fall 2026", "Spring 2027", "Demo"], options
        sign_up(page, ("Student Test", "student.test@gmail.com", "Fall 2026", "x"), password="alpha-beta-gamma-11")
        page.wait_for_selector(".form-error:has-text('@utah.edu')")
        sign_up(page, ("Student Test", S1[1], "Fall 2026", "x"), password="short", confirm="short")
        page.wait_for_selector(".form-error:has-text('at least 6')")
        sign_up(page, S1, confirm="alpha-beta-gamma-12")
        page.wait_for_selector(".form-error:has-text(\"don't match\")")
        sign_up(page, S1)
        page.wait_for_selector(".home-grid")
        assert "Student Test" in page.inner_text(".who") and "Fall 2026" in page.inner_text(".who")
        shot(page, "01-home")

        # --- first test, export
        n = take_test(page)
        shot(page, "04-results")
        assert page.locator(".prof-row").count() == 8
        with page.expect_download() as dl:
            page.click("text=Download results file")
        path = DL / dl.value.suggested_filename
        dl.value.save_as(path)
        data = json.loads(path.read_text())
        assert data["email"] == "student.test@utah.edu" and data["cohort"] == "Fall 2026" and len(data["answers"]) == n
        assert all(len(a["o"]) == 4 for a in data["answers"]), "option order is exported"
        mail = page.get_attribute("a:has-text('Open email')", "href")
        print("mailto length", len(mail), "(limit 1900)")
        assert mail.startswith("mailto:creed.mccord@utah.edu?subject=") and "BEGIN%20UCREW%20RESULTS" in mail, "code fits in the mail link"
        page.click("text=I sent it")
        page.wait_for_selector("text=Results sent")
        page.click("text=Review answers")
        page.wait_for_selector(".rv")
        shot(page, "06-review")

        # --- shared computer: second student sees nothing of the first
        page.click("text=Sign out")
        page.wait_for_selector("#f-email")
        sign_in(page, " STUDENT.test@utah.edu ", "not-the-password")
        page.wait_for_selector(".form-error:has-text('match')")
        shot(page, "00b-signin-wrong")
        open_sign_up(page)
        sign_up(page, S1)  # same email again: refused, the account already exists
        page.wait_for_selector(".form-error:has-text('already exists')")
        sign_up(page, S2)
        page.wait_for_selector(".home-grid")
        assert "No tests yet" in page.inner_text(".panel-side"), "history is per student"
        assert "Other Person" in page.inner_text(".who")
        page.click("text=Sign out")
        sign_in(page, " STUDENT.test@utah.edu ", S1[3], keep=True)
        page.wait_for_selector(".recent")
        assert page.locator(".recent li").count() == 1, "first student's history is still there"
        page.reload()
        page.wait_for_selector(".recent")  # kept signed in

        # --- the history note, the restore-request email, and retention
        page.goto(base + "/index.html#/stats")
        page.wait_for_selector(".history-note")
        assert "two years" in page.inner_text(".history-note")
        href = page.get_attribute(".history-note a.btn", "href")
        assert href.startswith("mailto:") and "Student%20Test" in href and "restore" in href.lower(), href
        shot(page, "05b-history-note")
        page.evaluate("""() => { const k = Object.keys(localStorage).find(k => k.endsWith('.attempts.v1') && JSON.parse(localStorage[k]).length);
            const a = JSON.parse(localStorage[k]); a.push({id: 'ancient', submittedAt: '2019-01-01T00:00:00Z', answers: []}); localStorage[k] = JSON.stringify(a); }""")
        page.reload()  # still signed in; tests past the retention window are dropped when the page loads
        page.wait_for_selector(".history-note")
        ids = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => k.endsWith('.attempts.v1') && JSON.parse(localStorage[k]).length);
            return JSON.parse(localStorage[k]).map(a => a.id); }""")
        assert "ancient" not in ids and len(ids) == 1, ids

        # --- ingest -> history file, using the real analytics scripts
        wb = TMP / "results.xlsx"
        subprocess.run([sys.executable, str(ROOT / "analytics/ingest.py"), str(path), "--workbook", str(wb)], check=True, capture_output=True)
        out = TMP / "history"
        subprocess.run([sys.executable, str(ROOT / "analytics/export_history.py"), "student.test", "--workbook", str(wb), "--out", str(out)],
                       check=True, capture_output=True)
        hist = out / "ucrew-history_student.test.json"
        assert hist.exists()

        # --- student clears browser data, creates the account again, restores
        page.evaluate("localStorage.clear(); sessionStorage.clear()")
        page.reload()
        page.wait_for_selector("#f-email")
        sign_in(page, S1[1], S1[3])
        page.wait_for_selector(".form-error:has-text('no account')")
        open_sign_up(page)
        S1b = (S1[0], S1[1], S1[2], "brand-new-pass-7")
        sign_up(page, S1b)
        page.wait_for_selector(".home-grid")
        assert "No tests yet" in page.inner_text(".panel-side")
        page.click("text=Load a history file")
        page.wait_for_selector("#restore", state="attached")
        page.set_input_files("#restore", str(hist))
        page.wait_for_selector("text=Restored 1 new test")
        page.wait_for_selector(".data")
        assert "1 test completed" in page.inner_text(".lede")
        shot(page, "07-stats-restored")
        page.click(".recent a >> nth=0")
        page.wait_for_selector(".rv")
        assert page.locator(".rv .rv-opts li").count() >= n * 2, "review shows the original choices"
        assert page.locator(".rv .tag:has-text('Sent')").count() == 0

        # a different student's file is refused
        page.click("text=Sign out")
        open_sign_up(page)
        sign_up(page, S2)
        page.wait_for_selector(".home-grid")
        page.goto(base + "/index.html#/stats")
        page.wait_for_selector("#restore", state="attached")
        page.set_input_files("#restore", str(hist))
        page.wait_for_selector("text=different student")

        # --- second test: restored history steers the draw toward unseen questions
        page.click("text=Sign out")
        sign_in(page, S1[1], S1b[3])
        page.wait_for_selector(".home-grid")
        take_test(page, answer_correct_every=1)
        shot(page, "09-results-2")
        page.goto(base + "/index.html#/stats")
        page.wait_for_selector(".data")
        shot(page, "10-stats-2tests")

        # --- forgot password: the reset warns about tests that were never emailed, and can be cancelled
        page.click("text=Sign out")
        page.fill("#f-email", S1[1])
        page.click("button:has-text('Reset it on this computer')")
        page.wait_for_selector("text=Reset your account on this computer")
        assert page.input_value("#f-email") == S1[1], "the typed email carries over"
        page.click("button[type=submit]")
        page.wait_for_selector(".confirm-box .notice")
        warn = page.inner_text(".confirm-box .notice")
        assert "2 tests" in warn and "1 test you haven't emailed" in warn, warn
        shot(page, "12-reset-warning")
        page.click("button:has-text('Cancel')")
        assert page.locator(".confirm-box .notice").count() == 0
        # ...and the other student has nothing to lose, so the reset goes straight through to a new account
        page.fill("#f-email", S2[1])
        page.click("button[type=submit]")
        page.wait_for_selector(".confirm-box .notice:has-text('No tests are saved')")
        page.click("button:has-text('Delete and start over')")
        page.wait_for_selector("#f-name")
        assert "deleted" in page.inner_text(".notice") and page.input_value("#f-email") == S2[1]
        sign_up(page, S2, password="second-try-55")
        page.wait_for_selector(".home-grid")
        page.click("text=Sign out")
        sign_in(page, S2[1], S2[3])
        page.wait_for_selector(".form-error:has-text('match')")
        sign_in(page, S2[1], "second-try-55")
        page.wait_for_selector(".home-grid")

        mob = browser.new_context(viewport={"width": 390, "height": 800}).new_page()
        mob.goto(base + "/index.html")
        mob.wait_for_selector("#f-email")
        shot(mob, "11-mobile-signin")
        mob.click("button:has-text('Create an account')")
        mob.wait_for_selector("#f-name")
        shot(mob, "11b-mobile-signup")
        browser.close()
    srv.shutdown()
    assert not errors, errors
    print("OK")


try:
    main()
finally:
    shutil.rmtree(TMP, ignore_errors=True)
