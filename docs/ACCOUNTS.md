# Student profiles

Students create their own profile on the first screen: full name, @utah.edu email, and the semester they started.
There is no password and no student list to maintain. The profile only keeps each person's history attached to them
in their own browser. It is **not security**: the site and repo are public, and anyone who opens the site in the
same browser can pick any profile saved there. It assumes students use their own computers.

## How it works

- The profile lives only in that student's browser. Nothing about it is sent anywhere. Names, emails and cohorts reach
  you only inside the results email.
- A student's **email** is their identity. Their history is filed under a code made from the email, so the same email
  on a new browser matches the same history file. Your workbook, ingest and history files all match students by email.
- **Cohort** is chosen from a list of semesters (newest first, generated from today's date; set `cohorts` in
  `site/config.json` to use your own list). The last option, "Just trying it out", sets cohort `Demo`, and
  `analytics/ingest.py` skips those results unless you pass `--include-demo`. Use it, with an address such as
  `you+demo@utah.edu`, to try the site yourself.
- After the first visit the screen is a list of profiles saved in that browser. "Keep me signed in" is ticked by default,
  so on a personal laptop a student usually goes straight to the home screen.

## What students hit

| Situation | What happens |
|---|---|
| First visit on any computer | They create a profile. Same email as before, so their history file still fits. |
| Typo in name, email or cohort | They can't edit it. **Remove** it from the picker (it warns how many tests were never emailed) and create it again, or you fix it on the workbook's `Attempts` sheet (below). |
| New computer or cleared browser | Same as a first visit. Send them a history file (`analytics/export_history.py`) and they restore it. |
| Shared computer | They untick "keep me signed in" and sign out when done. Anyone on that browser can still open their profile. |

## Keeping identities clean

Because students type their own details, every `ingest.py` run ends with a list of anything that looks wrong:

- the same email with different names or cohorts
- one name on two emails
- two emails and names that both look nearly the same (a likely typo)

Fix the `Name`, `Email` or `Cohort` cells on the `Attempts` sheet, then run `python analytics/ingest.py --rebuild`.
The generated sheets are rebuilt from your edits.

## Honest limits

- Anyone can create a profile as anyone. The email arrives from the student's own mailbox, so a mismatch between the
  sender and the email in the file is easy to spot in your inbox. Nothing checks it automatically.
- A student who uses two computers has two separate local histories until you send a restore file.
- A student can edit their own results file before emailing it. The test is ungraded, so this only affects their own data.
- Without a roster, the site can't tell you who has **not** taken the test. Keep your own list of who should.
