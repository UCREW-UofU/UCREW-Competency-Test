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
| Export = downloaded `.json` + a compressed code in the email body | `mailto:` links cannot attach files. The body code is a backup if the attachment is forgotten. | The code needs about 1.6 KB of URL; if a test ever outgrows common mail-client limits the link drops the code and asks for the attachment. |
| Grading in the browser, answer keys shipped with the page | No server needed; open notes anyway. | Anyone can read the answers. The bank is public. Fine for this purpose. |
| History kept in browser storage, with backup/restore | No accounts or passwords to manage. | Per-device; cleared if the browser data is cleared. Backup file mitigates. |
| Self-entered identity (name, @utah.edu email, cohort) | No passwords or SSO required. | Not authenticated. Fine for an ungraded test. Email domain is checked. |
| No password login (the sketch showed one) | Storing credentials adds risk for no benefit here. | Anyone on the same browser profile can see the history. |
| Per-question self-report: knew it / looked it up / guessed | Makes open-notes data interpretable. | One extra tap per question. |
| Per-area proficiency instead of a single score | Points to what to learn next. | Overall score is still shown as "x of y". |
| Immediate feedback after each answer | The test doubles as teaching. | Students can't skip back to change an answer. Configurable (`immediate_feedback`). |
| Random draw per area, preferring unseen questions | Fresh questions each semester; exposes more of the bank. | Test 1 and test 2 aren't identical, so compare by **area**, not by question. |
| Content hash per question version | Edits to the bank don't corrupt history. | Edited questions split in Item Analysis. |
| Analytics = Excel with live formulas | Familiar tool; auditable numbers. | Rebuilt each run; custom work goes on your own sheets. |

## Known limits

- With about 30 students per semester, small differences are noise.
- Cohort is chosen from a list in `site/config.json`; keep the list current.
- Item Analysis shows picks for options A-D only (all current questions have four).
- The recipient email is in `site/config.json`, so it is public.

## Upgrade path (if email becomes a bottleneck)

Keep the site and bank as they are and add a tiny endpoint that accepts the same export object
(`schema: 1`) and stores it. `analytics/ingest.py` already reads that object, so nothing downstream changes.
SSO could be added at the same time. This is deliberately left out of v1.
