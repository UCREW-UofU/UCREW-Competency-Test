# Review notes on the first question set

Imported on 2026-12-06 from two Word drafts (103 questions in 8 areas). Wording was not changed, except for
three formatting glitches from the Word conversion in `rpt-035`. These are things to fix by pull request.

## Fix before relying on the data

| Issue | Where | Why it matters |
|---|---|---|
| **Correct answer is the longest option in 83 of 103 questions (81%)** | Most of the bank | Students can guess by length, which inflates accuracy and weakens every proficiency number. Rewrite distractors to similar length. Run `python tools/validate_bank.py` to track progress. |
| **Arithmetic: 2 × 333 × 15.8 × 1.932 = 20,330 kWh/yr, but the keyed answer says 20,332** | `rpt-034` (draft-2 Q88) | The keyed answer is slightly off (likely a rounded scaling factor). Fix the figure or note the rounding. |
| **"Follow up:" stems depend on a previous question** | `comm-003`, `util-002` | Questions are drawn at random, so these can appear alone. Reword to stand alone. |
| **"IIAC" appears in one option** | `data-collection` (draft-1 Q29, option A) | Check the intended program name (ITAC?). |

## Worth knowing

- **Figure questions:** `xl-001`, `xl-002`, `xl-003`, `xl-006` (Excel screenshots), `comm-011` (four email drafts), and the diagram
  and graph questions `sys-004`, `sys-008`, `sys-010`, `sys-012`, `sys-014`, `rpt-031`. `sys-005` (Q46b) and `rpt-032` (Q86b) refer to
  "the same diagram/graph", so they point at the same image file as the question before them and each stands alone.
- **Uneven areas:** Reporting & Deliverables has 35 questions, Philosophy has 6. The `draw` numbers in
  `bank/sections.yaml` (3-6 per area, 33 questions per test) are a starting point; with only 6 questions in Philosophy
  a student sees half the area each time.
- **No learning objectives or difficulty tags yet.** The fields exist (`objective`, `difficulty`) and are ignored for now.
  Adding objectives later enables comparison across a training topic instead of a whole area.
- **No explanations yet.** An `explanation` field per question is shown after the student answers. Adding them would make the test teach more.
- **Dependencies on company knowledge** ("Matt's Mantra", "Creed's Creed", Outlook scheduling) are fine for new hires
  only if training covers them before the first test; otherwise the first test measures exposure, not retention.
