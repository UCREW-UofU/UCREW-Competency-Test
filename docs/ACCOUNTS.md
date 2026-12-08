# Student accounts

Students create their own account on the sign-in page: full name, @utah.edu email, the semester they started, and a
password. There is no student list to maintain. It exists to add friction (students can't casually open each other's
scores) and to show each person their own history. It is **not secure**: the site and repo are public.

## How it works

- The account lives only in that student's browser. The password is stored as a salted check value, not as text.
  Nothing about the account is sent anywhere. Names, emails and cohorts reach you only inside the results email.
- A student's **email** is their identity. Their history is filed under a code made from the email, so the same email
  on a new browser matches the same history file. Your workbook, ingest and history files all match students by email.
- **Cohort** is chosen from a list of semesters (newest first, generated from today's date; set `cohorts` in
  `site/config.json` to use your own list). The last option, "Just trying it out", sets cohort `Demo`, and
  `analytics/ingest.py` skips those results unless you pass `--include-demo`. Use it, with an address such as
  `you+demo@utah.edu`, to try the site yourself.
- Passwords need 6+ characters. Nobody can look one up, including you.

## What students hit

| Situation | What happens |
|---|---|
| First visit on any computer | They create an account. Same email as before, so their history file still fits. |
| Forgot the password | **Reset it on this computer** deletes the account and the history saved in that browser, then they create it again. The screen warns how many tests were never emailed. Send them a history file (`analytics/export_history.py`) to restore the rest. |
| New computer or cleared browser | Same as a first visit. Restore from a history file. |
| Typo in name, email or cohort at sign-up | They can't edit it. Fix it on the workbook's `Attempts` sheet (below), or have them reset and sign up again. |

## Keeping identities clean

Because students type their own details, every `ingest.py` run ends with a list of anything that looks wrong:

- the same email with different names or cohorts
- one name on two emails
- two emails and names that both look nearly the same (a likely typo)

Fix the `Name`, `Email` or `Cohort` cells on the `Attempts` sheet, then run `python analytics/ingest.py --rebuild`.
The generated sheets are rebuilt from your edits.

## Honest limits

- Checking happens in the browser. Anyone with the computer can open its browser storage, so this stops casual
  snooping, not a determined person.
- Anyone can sign up as anyone. The email arrives from the student's own mailbox, so a mismatch between the sender
  and the email in the file is easy to spot in your inbox. Nothing checks it automatically.
- Passwords differ per browser. A student who signs up on two computers has two passwords and two sets of local history.
- A student can edit their own results file before emailing it. The test is ungraded, so this only affects their own data.
- Without a roster, the site can't tell you who has **not** taken the test. Keep your own list of who should.
