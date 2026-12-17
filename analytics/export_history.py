#!/usr/bin/env python3
"""Write a student's test history to a file they can restore on the website.

Use this when a student clears their browser data or switches computers. The file
rebuilds their "Your history" screens (scores, trends, past tests) and tells the
site which questions they have already seen, so new tests keep avoiding repeats.

    python analytics/export_history.py --list              # who is in the workbook
    python analytics/export_history.py "jane"              # name or email (part of it is fine)
    python analytics/export_history.py --all               # one file per student

Files go to analytics/exports/ (git-ignored) as ucrew-history_<email>.json.
Send the file to the student. On the site they sign in, open "Full stats", and choose
"Restore from file". The file only restores for the student it was made for.

Everything comes from the workbook, so run ingest.py first to load the latest results.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))

from ucrew_bank import BankError, load_compiled  # noqa: E402
from workbook import FLAG_NAMES, adopt_legacy_workbook, load_store  # noqa: E402

DEFAULT_WORKBOOK = HERE / "UCREW_Skills_Challenge_Results.xlsx"
DEFAULT_OUT = HERE / "exports"
FLAG_KEYS = {v: k for k, v in FLAG_NAMES.items()}
OLDER = " [older wording]"


def iso(value) -> str:
    if isinstance(value, dt.datetime):
        return value.replace(microsecond=0).isoformat() + "Z"
    return str(value)


def build_attempt(attempt: dict, rows: list[dict], bank: dict) -> dict:
    answers = []
    for r in rows:
        known = bank["questions"].get(r["question_id"])
        current = bool(known and known["h"] == r["hash"])
        if current:
            snap = {"stem": known["stem"], "options": known["options"], "answer": known["answer"],
                    "images": known["images"], "explanation": known["explanation"]}
            default_order = [o["id"] for o in known["options"]]
        else:  # reworded or removed since: keep the score, drop the choices
            snap = {"stem": (r["stem"] or r["question_id"]).replace(OLDER, ""), "options": [], "answer": "",
                    "images": [], "explanation": ""}
            default_order = []
        order = list(r["order"]) if r.get("order") else default_order
        answers.append({
            "q": r["question_id"], "h": r["hash"], "s": r["section_id"], "c": r["chosen"],
            "ok": bool(r["correct"]), "f": FLAG_KEYS.get(r["how"]), "t": r["seconds"],
            "order": order, "snap": snap,
        })
    return {
        "id": attempt["attempt_id"], "seed": None, "bankVersion": attempt["bank_version"],
        "startedAt": iso(attempt["started"]), "submittedAt": iso(attempt["submitted"]),
        "sentAt": iso(attempt["submitted"]),  # it reached U-CREW, so it came from the workbook
        "answers": answers,
    }


def students(store) -> dict[str, list[dict]]:
    by_email: dict[str, list[dict]] = {}
    for a in sorted(store.attempts, key=lambda a: a["submitted"]):
        by_email.setdefault(str(a["email"]).lower(), []).append(a)
    return by_email


def history_doc(email: str, attempts: list[dict], responses: list[dict], bank: dict) -> dict:
    latest = attempts[-1]
    by_attempt: dict[str, list[dict]] = {}
    for r in responses:
        by_attempt.setdefault(r["attempt_id"], []).append(r)
    return {
        "kind": "ucrew-history",
        "version": 1,
        "exported_at": iso(dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)),
        "profile": {"name": latest["name"], "email": email, "cohort": latest["cohort"]},
        "attempts": [build_attempt(a, by_attempt.get(a["attempt_id"], []), bank) for a in attempts],
    }


def filename(email: str) -> str:
    return "ucrew-history_" + re.sub(r"[^a-z0-9._-]", "", email.split("@")[0]) + ".json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("who", nargs="?", help="part of the student's name or email")
    ap.add_argument("--list", action="store_true", help="list students in the workbook")
    ap.add_argument("--all", action="store_true", help="write a file for every student")
    ap.add_argument("--workbook", default=str(DEFAULT_WORKBOOK))
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="folder for the files (default analytics/exports)")
    args = ap.parse_args(argv)

    wb_path = Path(args.workbook)
    adopt_legacy_workbook(wb_path)
    if not wb_path.exists():
        print(f"No workbook at {wb_path}. Run analytics/ingest.py first.")
        return 1
    store = load_store(wb_path)
    roster = students(store)
    if not roster:
        print("The workbook has no tests yet.")
        return 1

    if args.list or not (args.who or args.all):
        print(f"{'Name':<28}{'Email':<34}{'Cohort':<14}Tests")
        for email, atts in sorted(roster.items(), key=lambda kv: str(kv[1][-1]["name"]).lower()):
            print(f"{str(atts[-1]['name']):<28}{email:<34}{str(atts[-1]['cohort']):<14}{len(atts)}")
        return 0

    if args.all:
        chosen = list(roster)
    else:
        needle = args.who.lower()
        chosen = [e for e, atts in roster.items() if needle in e or needle in str(atts[-1]["name"]).lower()]
        if not chosen:
            print(f"No student matches '{args.who}'. Run with --list to see everyone.")
            return 1
        if len(chosen) > 1:
            print(f"'{args.who}' matches {len(chosen)} students; be more specific:")
            for e in chosen:
                print(f"  {roster[e][-1]['name']} <{e}>")
            return 1

    try:
        bank = load_compiled()
    except (BankError, OSError) as exc:
        print(f"ERROR: could not load the question bank: {exc}")
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for email in chosen:
        doc = history_doc(email, roster[email], store.responses, bank)
        path = out / filename(email)
        path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
        print(f"Wrote {path}  ({doc['profile']['name']}, {len(doc['attempts'])} test(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
