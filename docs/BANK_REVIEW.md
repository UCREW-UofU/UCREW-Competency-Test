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

## Pool size: at target

Goal: a student's 6th test is at least half new questions in each bulk area. Run `python tools/pool_report.py`.
On 2026-12-07 the 71 questions below were drafted to close every gap.

| Area | Active | Draw | Need | Short |
|---|---|---|---|---|
| Communication & Team Operations | 22 | 4 | 22 | 0 |
| Excel & Financial Modeling | 17 | 3 | 17 | 0 |
| Data Collection Strategy | 22 | 4 | 22 | 0 |
| Utilities Analysis | 22 | 4 | 22 | 0 |
| Load Factor, Power Factor & End Use | 22 | 4 | 22 | 0 |
| System-Specific Technical Audits | 28 | 5 | 28 | 0 |
| Reporting & Deliverables | 35 | 6 | 33 | 0 |
| Philosophy (exempt) | 6 | 3 | 17 | 11 |

Every area sits exactly at the minimum, so one retired question puts it back under target. Philosophy repeats by design.

## New questions (71): confirm these

Ids `comm-013..022`, `xl-007..017`, `data-008..022`, `util-011..022`, `load-009..022`, `sys-020..028`. Each has an `explanation`.
All arithmetic keys were computed in code. The correct option is the longest in 19 of 71 (27%), and answer letters are balanced (A 20, B 17, C 15, D 19).

| Question | Concern |
|---|---|
| `xl-008` | Blue inputs / black formulas is a common modeling convention, not a U-CREW rule. Confirm it matches the assessment template, or delete the question. |
| `comm-013` to `comm-022` | Written from general professional practice (site-visit prep, Reply All, file naming, photo restrictions, client data). Confirm each matches how U-CREW actually works. `comm-017` uses a `Client_Document_Date_vNN` pattern you may want to change to your own. |
| `comm-021` | Says client data stays in approved team folders. Confirm which folders those are. |
| `data-012` | Safety answer: stop and ask a qualified person. Confirm it matches U-CREW's electrical safety rule for students. |
| `sys-021` | The 1% per 2 psi rule is a rule of thumb, sourced below. |
| `util-020` | Assumes 15-minute interval demand. Some utilities use 30 minutes or a different method. Say which you want taught. |
| `load-020`, `data-017` | Diversity and sampling wording is general practice, not U-CREW method. |

Sources checked for the compressed air claims (`sys-020`, `sys-021`, `sys-022`):

- [NREL, Minimize Compressed Air Leaks](https://nrel.gov/docs/fy01osti/28008.pdf): leaks often waste 20-30% of compressor output.
- [Compressed Air Challenge, Fact Sheet 7 (updated 2026)](https://www.compressedairchallenge.org/data/sites/1/media/library/factsheets2026/fact-sheet-7-compressed-air-system-leaks_updated2026.pdf): poorly maintained systems lose 20-30%; well maintained, under 10%.
- [Compressed Air Challenge, Fact Sheet 4](https://www.compressedairchallenge.org/data/sites/1/media/library/factsheets/factsheet04.pdf): about 1% of connected power per 2 psi of differential.
- [NRCan, Proven energy efficiency measures](https://www.nrcan.gc.ca/energy/products/reference/15122): 20-30% leaks at typical industrial facilities.

## Worth knowing

- **Figure questions:** `xl-001`, `xl-002`, `xl-003`, `xl-006` (Excel screenshots), `comm-011` (four email drafts), and the diagram
  and graph questions `sys-004`, `sys-008`, `sys-010`, `sys-012`, `sys-014`, `rpt-031`. `sys-005` and `rpt-032` use the same image as the
  question before them but now stand alone.
- **Near-duplicates:** a few reporting questions cover the same idea twice (executive summary, baseline, payback). A `topic` tag per question would let
  the draw avoid two questions on one idea in the same test.
- **No learning objectives or difficulty tags yet.** The fields exist (`objective`, `difficulty`) and are ignored for now.
- **Explanations:** the 71 new questions have one; the 103 imported ones do not. The `explanation` field is shown after the student answers and on review, so adding them would make the test teach more.
- **Dependencies on company knowledge** ("Matt's Mantra", "Creed's Creed", Outlook scheduling) are fine for new hires
  only if training covers them before the first test; otherwise the first test measures exposure, not retention.
