# Review notes on the question set

Imported on 2026-12-06 from two Word drafts (103 questions in 8 areas), then reworded on 2026-12-07 to read like a test:
the correct answer is no longer usually the longest option (61% → 14% of questions), answer letters are balanced
(A 26, B 28, C 24, D 25), and Word-conversion artifacts, orphaned "Follow up" and "same diagram" stems were fixed.
The intent of every question is unchanged, but the wording of most options is new. Re-read anything you teach from.

## Check these

| Question | Change or concern |
|---|---|
| `rpt-031` | The original stem was garbled ("the amprange ranges because..") and two options said the same thing. Reworded; the key keeps the original meaning (tunnel powered on and operating). The scatter between hours 5,000 and 7,500 could also be read as cycling, so confirm this is the answer you want. |
| `rpt-032` | Key unchanged (flat line at about 49.5 A = faulty CT sensor); matches the graph. |
| `rpt-034` | Arithmetic: 2 x 333 x 15.8 x 1.932 = 20,330 kWh/yr. The old key said 20,332; the key now uses 20,330. |
| `rpt-013` | Who negotiates or selects the rate schedule was reworded; confirm it matches how U-CREW explains it. |
| `data-collection` (old draft-1 Q29) | The option containing "IIAC" was reworded and no longer names a program. Check that the new wording is still what you meant. |
| `sys-008`, `sys-012`, `comm-011` | These figures print letters A-D, so options are fixed (`shuffle: false`) with the answer at B, A and D. |
| `phil-001`, `phil-006`, `data-003`, `util-004`, `rpt-026`, `sys-018` | Not reworded (already balanced or tied to your mantras). |

## Pool size: not yet enough for six distinct tests

Goal: a student's 6th test is at least half new questions in each bulk area. Run `python tools/pool_report.py`.

| Area | Active | Draw | Need | Add |
|---|---|---|---|---|
| Communication & Team Operations | 12 | 4 | 22 | ~10 |
| Excel & Financial Modeling | 6 | 3 | 17 | ~11 |
| Data Collection Strategy | 7 | 4 | 22 | ~15 |
| Utilities Analysis | 10 | 4 | 22 | ~12 |
| Load Factor, Power Factor & End Use | 8 | 4 | 22 | ~14 |
| System-Specific Technical Audits | 19 | 5 | 28 | ~9 |
| Reporting & Deliverables | 35 | 6 | 33 | 0 |
| Philosophy (exempt) | 6 | 3 | 17 | 11 |

About 71 new questions in total (61 if Communication is exempt). Until then a student repeats questions by test 3 or 4 in the smallest areas.
Philosophy repeats by design.

## Worth knowing

- **Figure questions:** `xl-001`, `xl-002`, `xl-003`, `xl-006` (Excel screenshots), `comm-011` (four email drafts), and the diagram
  and graph questions `sys-004`, `sys-008`, `sys-010`, `sys-012`, `sys-014`, `rpt-031`. `sys-005` and `rpt-032` use the same image as the
  question before them but now stand alone.
- **Near-duplicates:** a few reporting questions cover the same idea twice (executive summary, baseline, payback). A `topic` tag per question would let
  the draw avoid two questions on one idea in the same test.
- **No learning objectives or difficulty tags yet.** The fields exist (`objective`, `difficulty`) and are ignored for now.
- **Explanations:** only one question has one. The `explanation` field is shown after the student answers; adding them would make the test teach more.
- **Dependencies on company knowledge** ("Matt's Mantra", "Creed's Creed", Outlook scheduling) are fine for new hires
  only if training covers them before the first test; otherwise the first test measures exposure, not retention.
