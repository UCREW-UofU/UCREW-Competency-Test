# Design decisions

## Goals

1. Expose students to what U-CREW expects them to know.
2. Give leadership insight into student experience: use it to shape next semester's training and to see whether training worked.
3. Keep it cheap and hosted on GitHub only.

It is **not** a grading tool, and cheating is out of scope (open notes by design).

## Decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| Static site on GitHub Pages, no backend | Nothing to host, secure or pay for. | The site can't receive results by itself (see next row). |
| Students **export and email** results | Works without any server. Keeps student data off the public repo. | Depends on students sending it. The home screen nags until they confirm, and the results screen makes it the main action. Someone (Creed) is the ingest step. |
| Export = a compressed code in the email body; `.json` file only as a fallback | `mailto:` links cannot attach files, so the code means nothing to attach. | The code is packed to keep the link near 1.8 KB even with long names; if a test ever outgrows common mail-client limits the page asks for the `.json` attachment instead. |
| Grading in the browser, answer keys shipped with the page | No server needed; open notes anyway. | Anyone can read the answers. The bank is public. Fine for this purpose. |
| History kept in browser localStorage, one namespace per student, with backup/restore | Tiny (about 6 tests over two years is a few hundred KB at most), no server. | Per-device; cleared if the browser data is cleared. `analytics/export_history.py` rebuilds a restore file from the workbook. |
| Students create their own profile (name, @utah.edu email, semester), saved in their browser with no password (see [ACCOUNTS.md](ACCOUNTS.md)) | No student list to maintain, no IT involvement, and history is tied to one person by email. | Not security: anyone using the same browser can open any profile saved there, so it assumes personal laptops. Students type their own details, so typos happen; ingest flags likely ones. |
| Branding copied from energy.utah.edu: official U-CREW logo (`site/assets/ucrew-logo.svg`), Utah red `#be0000`, grays `#414a4b` and friends | The site matches the U-CREW home page. | Myriad Pro and Factoria are licensed Adobe fonts and can't be self-hosted, so they apply only where installed; others see Georgia and the system sans. Replace the logo file if the official one changes. |
| Browser history is temporary by design: tests older than `history_months` (24) are dropped at sign-in, and students are told so, with a one-click "ask Creed to restore my history" email | Keeps the browser copy honest about being a convenience. The workbook is the permanent record. | A student who clears data before emailing a result can lose that test, so the results screen says to send it. |
| Per-question self-report: knew it / looked it up / guessed | Makes open-notes data interpretable. | One extra tap per question. |
| Per-area proficiency instead of a single score | Points to what to learn next. | Overall score is still shown as "x of y". |
| Immediate feedback after each answer | The test doubles as teaching. | Students can't skip back to change an answer. Configurable (`immediate_feedback`). |
| Random draw per area, preferring unseen questions | Fresh questions each semester; exposes more of the bank. | Test 1 and test 2 aren't identical, so compare by **area**, not by question. |
| Content hash per question version | Edits to the bank don't corrupt history. | Edited questions split in Item Analysis. |
| Analytics = Excel with live formulas | Familiar tool; auditable numbers. | Rebuilt each run; custom work goes on your own sheets. |

## Known limits

- With about 30 students per semester, small differences are noise.
- Name, email and cohort are typed by students. Check the list at the end of each `ingest.py` run and fix mistakes on the `Attempts` sheet.
- Item Analysis shows picks for options A-D only (all current questions have four).
- The recipient email is in `site/config.json`, so it is public.

## Upgrade path (if email becomes a bottleneck)

Keep the site and bank as they are and add a tiny endpoint that accepts the same export object
(`schema: 1`) and stores it. `analytics/ingest.py` already reads that object, so nothing downstream changes.
SSO could be added at the same time. This is deliberately left out of v1.
