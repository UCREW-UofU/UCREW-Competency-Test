# Student sign-in

Students sign in with a fixed username and password. It exists to add friction (students can't casually open each
other's scores) and to show each person their own history. It is **not secure**: the site and repo are public.

## Add or change students

1. Create the private list once: `python tools/build_roster.py --init` (makes `roster/roster.csv`, git-ignored).
2. Fill in `name`, `email` (@utah.edu) and `cohort` (for example `Fall 2026`). Leave `username` and `password` blank to have
   them generated: username = email before the `@`, password = four easy words and two digits.
3. Run `python tools/build_roster.py`. It writes the generated values back into the CSV and rebuilds `site/roster.json`.
4. Commit and push `site/roster.json` only. Pages redeploys in about a minute.
5. Send each student their own username and password (not the whole CSV).

To reset a password, blank that cell and rebuild, or type a new one (6+ characters; the `Demo` cohort may use shorter ones). To remove a student, delete the row.
Removed students can no longer sign in, but their results already in your workbook stay there.

## What is public and what is not

| Item | Public? |
|---|---|
| `site/roster.json`: lookup tags plus an encrypted blob per student | Yes. Names, emails and cohorts are only readable with that student's password. |
| `roster/roster.csv`: names, emails, passwords | **No.** Git-ignored. Keep it in a UofU-approved location. |

## Honest limits

- Checking happens in the browser, so anyone who guesses a student's password can read that student's data. Generated passwords
  (about 40 bits) take real effort to guess; short custom ones don't.
- A student can edit their own results file before emailing it. The test is ungraded, so this only affects their own data.
- Each student's history is stored separately in the browser, so two students sharing a computer don't see each other's tests.
- **Demo account** for poking around: cohort `Demo` (username and password are both `creed`). Because that password is trivial, anyone can open the demo account, which holds no real data. Remove the row before your first real semester if you don't want it live. Its results are skipped by
  `analytics/ingest.py` unless you pass `--include-demo`. Remove it from the CSV before real use if you prefer.
