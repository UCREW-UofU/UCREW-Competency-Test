# U-CREW competency test

The fundamentals test every U-CREW team member takes when hired and again each semester.
It is an open-notes, multiple-choice test. Its main job is to show **what students know,
where training should focus next, and whether training worked**, not to grade anyone.

Everything runs on GitHub: the site is static (GitHub Pages) and there is no server or database.

```
 Student's browser                               Creed's computer
 ┌──────────────────────────┐   email   ┌───────────────────────────────┐
 │ site/  (GitHub Pages)     │ ────────► │ python analytics/ingest.py    │
 │  draw test from the bank  │ results   │   └─► UCREW_Competency_       │
 │  grade, show history      │ export    │       Results.xlsx            │
 │  history kept in browser  │ (.json)   │       (tables, charts, items) │
 └──────────────────────────┘           └───────────────────────────────┘
        ▲
        │ compiled on every deploy
 bank/  (YAML questions + images, edited by pull request)
```

## For students

1. Open the site and enter your name, @utah.edu email and starting semester.
2. **Take test.** Answer each question, mark how you answered (knew it, looked it up, guessed) and read the feedback.
3. At the end, **download the results file, open the email, attach the file, and send it.**
   Your results only reach U-CREW when you email them.

Your history and past tests live in your browser. Use **Full stats → Download backup** to move them to another computer.

## For the U-CREW team

| I want to... | Do this |
|---|---|
| Add, edit or retire questions | Edit `bank/questions/*.yaml` in a pull request. See [docs/AUTHORING.md](docs/AUTHORING.md). CI checks the format. |
| Change how many questions each area draws | `draw` in `bank/sections.yaml` |
| Change the welcome text or updates on the home page | `site/content/updates.json` |
| Change the destination email, cohorts list, or score levels | `site/config.json` |
| Load new student results into Excel | `python analytics/ingest.py <folder of emails/files>`. See [docs/ANALYTICS.md](docs/ANALYTICS.md). |
| Try the workbook with fake data first | `python analytics/make_sample_data.py analytics/sample` then ingest that folder |
| Understand the design choices and limits | [docs/DESIGN.md](docs/DESIGN.md) |
| See known issues in the first set of questions | [docs/BANK_REVIEW.md](docs/BANK_REVIEW.md) |

## Run it locally

```bash
pip install -r requirements.txt
python tools/validate_bank.py     # check the question bank
python tools/build_bank.py        # compile bank/ -> site/data/bank.json
python -m http.server 8000 --directory site
# open http://localhost:8000
```

## Tests

```bash
npm test                                   # site logic (Node 20+, no dependencies)
python -m unittest discover -s tests/py    # bank validator, ingest, browser-format round trip
python tests/e2e/smoke.py                  # optional: full browser test (needs playwright)
```

## Repository layout

| Path | What it is |
|---|---|
| `bank/` | The question bank: `sections.yaml`, `questions/<area>.yaml`, `images/` |
| `site/` | The student website (plain HTML, CSS and JavaScript, no build step) |
| `tools/` | Bank validator and compiler |
| `analytics/` | Ingest script and Excel workbook builder |
| `tests/` | JavaScript, Python and browser tests |
| `.github/workflows/` | Validate every pull request; deploy `main` to GitHub Pages |

## Privacy

This repository is public, so **never commit student data**: exports, emails and the results workbook
are git-ignored. Keep them in a UofU-approved location. The question bank (including answer keys) is
public by design.
