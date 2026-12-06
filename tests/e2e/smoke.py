"""End-to-end smoke test: a student sets up, takes a full test, sees results, exports,
and reviews history. Requires: pip install playwright && playwright install chromium.

Usage: python tests/e2e/smoke.py [base_url] [screenshot_dir]
(Serve site/ first, e.g. `python -m http.server 8765 --directory site`.)
"""
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
DL_DIR = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("/tmp/e2e-downloads")


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def take_test(page, answer_correct_every=2):
    """Answer every question; get every `answer_correct_every`-th one right by reading the bank."""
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
        if n == 0:
            shot(page, "03-test-feedback")
        n += 1
        page.click("#next")
    page.wait_for_selector(".prof")
    return n


def main():
    DL_DIR.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(accept_downloads=True, viewport={"width": 1100, "height": 800})
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))

        page.goto(BASE + "/index.html")
        page.wait_for_selector("form")
        shot(page, "00-setup")
        # validation
        page.fill("#f-name", "Test Student")
        page.fill("#f-email", "student@gmail.com")
        page.select_option("#f-cohort", "Fall 2026")
        page.click("text=Continue")
        assert "utah.edu" in page.inner_text(".form-error"), "domain validation should fire"
        page.fill("#f-email", "Student.Test@utah.edu")
        page.click("text=Continue")
        page.wait_for_selector(".home-grid")
        shot(page, "01-home")

        n = take_test(page)
        print("answered", n, "questions")
        page.wait_for_selector(".prof")
        shot(page, "04-results")
        assert page.locator(".prof-row").count() == 8

        with page.expect_download() as dl:
            page.click("text=Download results file")
        path = DL_DIR / dl.value.suggested_filename
        dl.value.save_as(path)
        data = json.loads(path.read_text())
        assert data["schema"] == 1 and data["email"] == "student.test@utah.edu" and len(data["answers"]) == n
        mail = page.get_attribute("a:has-text('Open email')", "href")
        assert mail.startswith("mailto:creed.mccord@utah.edu?subject="), mail
        print("mailto length", len(mail))
        code = page.inner_text("details textarea") if page.locator("details textarea").count() else ""
        page.click("details summary")
        code = page.input_value("details textarea")
        assert "BEGIN UCREW RESULTS" in code
        (DL_DIR / "code.txt").write_text(code)
        page.click("text=I sent it")
        page.wait_for_selector("text=Results sent")
        shot(page, "05-results-sent")

        page.click("text=Review answers")
        page.wait_for_selector(".rv")
        shot(page, "06-review")
        page.click("text=Back to stats")
        page.wait_for_selector(".data")
        shot(page, "07-stats")
        page.goto(BASE + "/index.html#/home")
        page.wait_for_selector(".recent")
        shot(page, "08-home-after")

        # second test: history is used so unseen questions are preferred
        n2 = take_test(page, answer_correct_every=1)
        page.wait_for_selector(".prof")
        shot(page, "09-results-2")
        page.goto(BASE + "/index.html#/stats")
        page.wait_for_selector(".data")
        shot(page, "10-stats-2tests")

        # mobile layout
        mob = browser.new_context(viewport={"width": 390, "height": 800}).new_page()
        mob.goto(BASE + "/index.html")
        mob.wait_for_selector("form")
        shot(mob, "11-mobile-setup")
        browser.close()
    assert not errors, errors
    print("OK; downloads in", DL_DIR)


main()
