# Loading results into Excel

## Quick start (first time)

```bash
git clone https://github.com/UCREW-UofU/UCREW-Competency-Test.git && cd UCREW-Competency-Test
pip install -r requirements.txt
mkdir -p analytics/inbox           # git-ignored: save student emails and .json files here
python analytics/ingest.py analytics/inbox
# opens nothing by itself: open analytics/UCREW_Skills_Challenge_Results.xlsx in Excel
```

Until a student emails a result there is nothing to load. To see the workbook with fake data first, use "Try it with fake data" below.

## The routine

1. Students email you their results as a code in the email body. (A `.json` attachment appears only if the code wouldn't fit, or the student chose that route.)
2. Put the files somewhere together, for example `analytics/inbox/` (git-ignored). Any of these work:
   - the `.json` attachments saved from the emails
   - emails saved as `.eml`, if your mail app can export that (Gmail: "Download message"; some Outlook versions: Download)
   - a text file with the pasted results code

   Outlook `.msg` files can't be read: paste the code block from the email into a `.txt` file instead. Ingest lists any file it skipped (and why) at the end of the run, so nothing drops out unnoticed.
3. Run:

   ```bash
   pip install -r requirements.txt            # once
   python analytics/ingest.py analytics/inbox
   ```

4. Open `analytics/UCREW_Skills_Challenge_Results.xlsx`. (An older `UCREW_Competency_Results.xlsx` is renamed to this automatically on the next run; no data changes.)

Run it as often as you like. A test already in the workbook (same attempt id) is skipped, and an
attachment plus the pasted code from the same email counts once. Unreadable files are listed and skipped;
the rest are still loaded. Use `--workbook path.xlsx` to keep the workbook elsewhere.

## Send a student their history back

If a student clears their browser data, rebuild their history file from the workbook and email it to them:

```bash
python analytics/export_history.py --list                 # who is in the workbook
python analytics/export_history.py "jane.doe"             # name, email or part of either
python analytics/export_history.py --all                  # everyone, one file each
```

Files land in `analytics/exports/` (git-ignored) as `ucrew-history_<email name>.json`. The student signs in, opens
**Full stats → Restore from file**, and picks the file. The site only accepts a file whose email matches the signed-in student, and only restores tests from the last `history_months` (24 by default, `site/config.json`); older tests are dropped from the browser when the student signs in, but stay in your workbook. Students ask for the file with the "Ask Creed to restore my history" button, which opens a prefilled email.
Restored tests show scores and per-area results; the full question-by-question review needs the original question text,
so older tests whose questions changed show a "reworded since" note.

## What is in the workbook

| Sheet | Use it to |
|---|---|
| **Section Summary** | See accuracy by area, and how students say they answered. Yellow cells filter by cohort and test number. |
| **By Cohort** | Compare cohorts area by area. |
| **Progress** | See accuracy by test number: test 1 is each student's baseline, later tests show change. The best view for "did training work?" |
| **Trends** | See eight charts and their tables. Bar charts: (1) accuracy by area with one bar per semester, (2) accuracy by area with one bar per cohort, (3) the point change between neighbouring cohorts. Line charts: (4) accuracy by month, (5) by test number with a line per cohort, (6) each area by month, (7) how students answered by test number, (8) every student's path. Yellow cells pick the area (charts 4 and 5) and which tests count (charts 1 to 3). |
| **Student Progress** | See each student's first vs latest test and their latest result by area. |
| **Item Analysis** | Find questions that are too hard, too easy, or keyed wrong, and which wrong options students pick. |
| **Attempts**, **Responses** | Raw data: one row per test, one row per answer (including the option order the student saw). |

Every number outside the two raw sheets is a live Excel formula over them. The first sheets are rebuilt each run,
so copy anything you want to keep to your own sheet (your own sheets are never touched).

## Reading the numbers

- **Accuracy when "Knew it"** is the best proxy for knowledge actually retained. The test is open notes, so raw
  accuracy partly measures how well people look things up (also a useful skill, tracked as "Looked it up").
- **Test number** is by submit date per student, so a late-arriving email still lands in the right place.
- **Small groups are noisy.** With about 30 students per semester, treat differences of a few points as noise.
  Look for consistent gaps across areas and cohorts.
- **Edited questions** show up as separate rows in Item Analysis (`Old version`). Compare like with like.
- If a student's file disagrees with the bank (for example an edited file), the ingest re-grades the answer from the bank
  when the question wording is unchanged, and tells you how many it changed.

## Add more charts

Pivot tables and your own charts on new sheets work as usual: point them at `Responses` (one row per answer, with
cohort, test number, area, correct and how-answered columns).

## Reading the Trends sheet

- **Semester bars (chart 1)** group every test by the semester it was submitted: Spring to May, Summer June-July, Fall August-December (the same
  cut-offs the sign-up form uses). **Cohort bars (chart 2)** group by the semester each student started, so one student appears in one cohort for good.
- **"Tests included"** (yellow cell, top of the sheet) limits charts 1 to 3 to all tests or just Test 1, Test 2 and so on. Use **Test 1** to compare how
  cohorts *started*: with **All tests**, an older cohort has taken more tests and has improved with practice, so it will usually look better than a new one.
- **Chart 3** is newer cohort minus older cohort, in percentage points (a drop from 90% to 70% is -20 pts, not -22%). Green means the newer cohort did better.
- Bars show at most the 8 latest semesters or cohorts (6 pairs in chart 3). The tables keep all of them.
- **Month charts** group tests by the month they were submitted (UTC). Each point pools every answer behind it, so a month with a
  few tests is noisy: those rows are grey italic (fewer than 5 tests).
- **Gaps are real.** A cohort has no point where it took no test (a new cohort starts partway along; a cohort stops when its students
  leave). The tables leave those cells empty on purpose, because Excel would plot a blank formula as 0%.
- **Cohort lines are capped at the 7 most recent cohorts** to stay readable. The tables keep every cohort.
- **Compare like with like.** A cohort that starts higher on test 1 is not necessarily learning faster; look at the climb, not the level.
- The charts and tables are rebuilt on every run from the Attempts and Responses sheets. Don't edit them; copy what you need.

## Try it with fake data

```bash
python analytics/make_sample_data.py analytics/sample --students 30 --history
python analytics/ingest.py analytics/sample --workbook analytics/sample.xlsx
```

`--history` spreads the fake students over four semester cohorts, so the Trends sheet has months and test numbers to draw. Leave it off
for the quick version (every student takes two tests).

## Look and logo

Sheets use the same colors as the student site and the official U-CREW logo (`analytics/assets/ucrew-logo.png`, rendered from
`site/assets/ucrew-logo.svg`). The raw `Attempts` and `Responses` sheets stay plain on purpose, since you may edit them.

## Cohorts

Each student picks their cohort (the semester they started) when they create a profile, so it is the same on every test unless they
create the profile again with a different one. The **By Cohort** sheet and the cohort filter use it. Results from students who chose
"Just trying it out" (cohort `Demo`) are skipped unless you pass `--include-demo`.

## Checking who is who

Students type their own name, email and cohort, so each `ingest.py` run ends with a list of likely mistakes: one email with two names
or cohorts, one name on two emails, or near-identical emails and names. Fix the cells on the `Attempts` sheet, then run
`python analytics/ingest.py --rebuild` to refresh the generated sheets. See [ACCOUNTS.md](ACCOUNTS.md).

## Privacy

Student names and emails are in these files. They are git-ignored, so keep them in a UofU-approved location
and out of the repository.
