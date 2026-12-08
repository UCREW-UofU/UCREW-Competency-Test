#!/usr/bin/env python3
"""Generate FAKE student exports so you can try the ingest and workbook before real data arrives.

Usage: python analytics/make_sample_data.py OUT_DIR [--students 30] [--seed 1]
Everything produced is random and clearly fake (student01@utah.edu ...).
"""
import argparse
import datetime as dt
import json
import random
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from ucrew_bank import load_meta, load_questions, question_hash  # noqa: E402


FIRST = ["Maya", "Ethan", "Sofia", "Jonah", "Priya", "Caleb", "Lena", "Mateo", "Hana", "Owen", "Zara", "Isaac", "Nora", "Diego",
         "Tessa", "Amir", "Ruth", "Kai", "Elise", "Bram", "Naomi", "Tariq", "Violet", "Felix", "Anika", "Hugo", "Mei", "Silas",
         "Dalia", "Rowan"]
LAST = ["Okafor", "Lindqvist", "Ramirez", "Whitaker", "Nakamura", "Bellamy", "Castellano", "Hollis", "Tran", "Brandt", "Qureshi",
        "Ferreira", "Aldous", "Yoon", "Marchetti", "Osei", "Pruitt", "Salazar", "Kowalski", "Thorne", "Abara", "Vance", "Iyer",
        "Dunmore", "Huang", "Esposito", "Larkin", "Mbeki", "Stroud", "Nguyen"]


def sample_name(i: int) -> str:
    """Distinct, plausible fake names (the emails stay student01@utah.edu ...)."""
    return f"{FIRST[(i - 1) % len(FIRST)]} {LAST[(i * 7 - 1) % len(LAST)]}" + (f" {(i - 1) // len(FIRST) + 1}" if i > len(FIRST) else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--students", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    rnd = random.Random(args.seed)
    meta = load_meta()
    qs = [q for q in load_questions(meta) if q.get("status", "active") == "active"]
    by_section = {}
    for q in qs:
        by_section.setdefault(q["_section"], []).append(q)
    draw = {s["id"]: s["draw"] for s in meta["sections"]}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cohorts = ["Fall 2026", "Spring 2027"]
    skill = {s["id"]: rnd.uniform(0.35, 0.75) for s in meta["sections"]}  # section-level difficulty
    n_files = 0
    for i in range(1, args.students + 1):
        cohort = cohorts[i % 2]
        ability = rnd.uniform(-0.12, 0.12)
        seen: dict[str, int] = {}
        for test_no in (1, 2):
            when = dt.datetime(2026, 12, 6, 9) if test_no == 1 else dt.datetime(2027, 5, 1, 9)
            when += dt.timedelta(days=rnd.randint(0, 20), minutes=rnd.randint(0, 600))
            answers = []
            for sid, pool in by_section.items():
                pool = sorted(pool, key=lambda q: (seen.get(q["id"], 0), rnd.random()))
                for q in rnd.sample(pool[: draw[sid] + 2], min(draw[sid], len(pool))):
                    seen[q["id"]] = seen.get(q["id"], 0) + 1
                    p = min(0.97, max(0.05, skill[sid] + ability + (0.15 if test_no == 2 else 0)))
                    ok = rnd.random() < p
                    wrong = [o["id"] for o in q["options"] if o["id"] != q["answer"]]
                    flag = rnd.choices("klg", weights=[5, 3, 2] if ok else [2, 3, 4])[0]
                    answers.append({"q": q["id"], "h": question_hash(q), "s": sid,
                                    "c": q["answer"] if ok else rnd.choice(wrong), "ok": int(ok), "f": flag,
                                    "t": rnd.randint(8, 90) + (40 if flag == "l" else 0),
                                    "o": "".join(rnd.sample([o["id"] for o in q["options"]], len(q["options"])))})
            obj = {"schema": 1, "app": "ucrew-competency-test", "attempt_id": str(uuid.UUID(int=rnd.getrandbits(128))),
                   "name": sample_name(i), "email": f"student{i:02d}@utah.edu", "cohort": cohort,
                   "started_at": (when - dt.timedelta(minutes=25)).isoformat() + "Z", "submitted_at": when.isoformat() + "Z",
                   "bank_version": "sample", "answers": answers}
            (out / f"ucrew-results_student{i:02d}_t{test_no}.json").write_text(json.dumps(obj, indent=1))
            n_files += 1
    print(f"Wrote {n_files} fake exports to {out}")


if __name__ == "__main__":
    main()
