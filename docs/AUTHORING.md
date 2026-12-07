# Writing and editing questions

Questions live in `bank/questions/<area>.yaml`. Open a pull request; CI runs
`python tools/validate_bank.py` and blocks the merge if the format is wrong.

## A question

```yaml
- id: util-011                     # area slug + number. Never reuse or renumber.
  stem: What is a demand ratchet, and how does it affect savings recommendations?
  options:
  - id: A
    text: A fee charged when power factor falls below 0.90
  - id: B
    text: A clause that sets minimum billed kW from a past peak ...
  - id: C
    text: A discount for using energy during off-peak hours
  - id: D
    text: A yearly rate increase approved by the utility
  answer: B                        # the id of the correct option
  # optional:
  images: [images/util-011.png]    # shown under the question
  explanation: Shown after the student answers.
  shuffle: false                   # keep the option order (see below)
  status: retired                  # stop drawing it; old results stay valid
  objective: ""                    # learning objective (not used yet)
  difficulty: ""                   # not used yet
  legacy: draft-1 Q38              # where it came from; free text
```

Only these keys are allowed (typos are caught by the validator).

## Rules that keep the analytics trustworthy

- **Never reuse or renumber an `id`.** Results are stored by id. To drop a question, set `status: retired`.
- **Editing a question is fine.** Every question has a content hash (wording, options, answer, images).
  When you change one, results are recorded as a new *version*; the workbook keeps old and new apart.
  A pure typo fix creates a new version too, which is harmless.
- **Make options similar in length, and vary where the answer sits.** The validator warns when the correct option is the
  longest in more than 40% of questions, or is over 30% longer than every other option. Keep the answer letter spread
  across A-D in the file too.
- **Write enough questions.** Each area needs about `5 x draw + draw/2` active questions so that a student's 6th test is
  still half new. `python tools/pool_report.py` shows the gap per area.
- **Each question must stand alone.** Questions are drawn at random, so avoid "Follow up:" or "the same diagram".
  If a question needs a figure, attach it to that question.
- **Don't refer to other options** ("all of the above", "A and B"). If you must, set `shuffle: false`.
  Otherwise options are shuffled per student, and letters shown on screen differ from the ids in the file.
  The same applies to figures with letters printed on them (email drafts A-D, diagrams): set `shuffle: false` and put the
  answer in the matching position.
- **Images:** put PNGs in `bank/images/` named after the question (`util-011.png`; several: `-a`, `-b`).
  Keep them under about 1400 px wide.
- Plain text only. Line breaks inside a stem are kept.

## Areas and how many questions are drawn

`bank/sections.yaml` lists the areas, their part (Foundation, Field & Analytical, Reporting) and `draw`,
the number of questions drawn from that area per test. Students see questions they haven't seen yet first.
To add an area, add it to `sections.yaml` and create `bank/questions/<id>.yaml`. The id prefix must match its `slug`.

## Preview your changes

```bash
python tools/validate_bank.py
python tools/build_bank.py
python -m http.server 8000 --directory site    # then open http://localhost:8000
```
