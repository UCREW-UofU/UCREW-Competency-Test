#!/usr/bin/env python3
"""Read student result exports and update the UCREW results workbook.

Usage:
    python analytics/ingest.py PATH [PATH ...] [--workbook FILE]

PATH can be a file or a folder (searched recursively). Accepted inputs:
    * the .json file a student downloads at the end of the test
    * a .txt file (or any text file) containing the "results code" block
    * a saved .eml email: attachments and the body are both searched

Re-running is safe: attempts already in the workbook (same attempt_id) are skipped.
Tests from the "Demo" cohort (the practice account) are skipped unless you pass --include-demo.
Raw data lives on the 'Attempts' and 'Responses' sheets. Every other generated
sheet is rebuilt from them on each run, so don't hand-edit generated sheets;
add your own sheets freely (they are left untouched).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import email
import gzip
import json
import re
import sys
from email import policy
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))

from ucrew_bank import BankError, load_compiled, load_meta  # noqa: E402
from workbook import FLAG_NAMES, Store, build_workbook, load_store  # noqa: E402

DEFAULT_WORKBOOK = HERE / "UCREW_Competency_Results.xlsx"
CODE_RE = re.compile(r"-----BEGIN UCREW RESULTS-----(.*?)-----END UCREW RESULTS-----", re.S)
BARE_CODE_RE = re.compile(r"UCREW[01]\.[A-Za-z0-9_\-]{20,}")
REQUIRED = ("attempt_id", "name", "email", "cohort", "submitted_at", "answers")
ANSWER_KEYS = ("q", "s", "c", "ok")


def decode_code(code: str) -> dict:
    clean = re.sub(r"\s+", "", code)
    tag, body = clean[:7], clean[7:]
    raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    if tag == "UCREW1.":
        raw = gzip.decompress(raw)
    elif tag != "UCREW0.":
        raise ValueError("not a UCREW results code")
    return json.loads(raw.decode("utf8"))


def codes_in_text(text: str) -> list[str]:
    text = re.sub(r"<[^>]+>", " ", text)  # html emails
    found = CODE_RE.findall(text)
    if not found:
        found = BARE_CODE_RE.findall(re.sub(r"\s+", "", text))
    return found


def extract(path: Path) -> list[tuple[str, dict | Exception]]:
    """Return [(label, export-or-error)] found in one file."""
    out: list[tuple[str, dict | Exception]] = []

    def add_json(label: str, raw: str | bytes):
        try:
            out.append((label, json.loads(raw)))
        except Exception as exc:  # noqa: BLE001 - report any parse failure
            out.append((label, exc))

    def add_codes(label: str, text: str):
        for i, code in enumerate(codes_in_text(text)):
            try:
                out.append((f"{label} (code {i + 1})", decode_code(code)))
            except Exception as exc:  # noqa: BLE001
                out.append((f"{label} (code {i + 1})", exc))

    ext = path.suffix.lower()
    if ext == ".json":
        add_json(path.name, path.read_bytes())
    elif ext == ".eml":
        with path.open("rb") as fh:
            msg = email.message_from_binary_file(fh, policy=policy.default)
        for part in msg.walk():
            name = part.get_filename() or ""
            ctype = part.get_content_type()
            if name.lower().endswith(".json"):
                add_json(f"{path.name}:{name}", part.get_payload(decode=True) or b"")
            elif name.lower().endswith(".txt") or (not name and ctype in ("text/plain", "text/html")):
                try:
                    add_codes(path.name, part.get_content())
                except Exception as exc:  # noqa: BLE001
                    out.append((path.name, exc))
    else:
        try:
            text = path.read_text(encoding="utf8", errors="replace")
        except OSError as exc:
            return [(path.name, exc)]
        stripped = text.lstrip()
        if stripped.startswith("{"):
            add_json(path.name, text)
        else:
            add_codes(path.name, text)
    return out


def iter_files(paths: list[str]):
    for p in map(Path, paths):
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and f.suffix.lower() in {".json", ".txt", ".eml"} and not f.name.startswith("~$"):
                    if f.resolve() != DEFAULT_WORKBOOK:
                        yield f
        elif p.is_file():
            yield p
        else:
            print(f"  skipped (not found): {p}")


def validate(obj) -> None:
    if not isinstance(obj, dict):
        raise ValueError("not a results object")
    if obj.get("kind") == "ucrew-history":
        raise ValueError("this is a student's history backup, not a results export")
    if obj.get("schema") != 1:
        raise ValueError(f"unsupported schema {obj.get('schema')!r}")
    missing = [k for k in REQUIRED if k not in obj]
    if missing:
        raise ValueError(f"missing fields: {', '.join(missing)}")
    if not isinstance(obj["answers"], list) or not obj["answers"]:
        raise ValueError("no answers")
    for i, a in enumerate(obj["answers"]):
        if any(k not in a for k in ANSWER_KEYS):
            raise ValueError(f"answer {i + 1} is missing fields")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", str(obj["email"])):
        raise ValueError(f"bad email {obj['email']!r}")
    dt.datetime.fromisoformat(str(obj["submitted_at"]).replace("Z", "+00:00"))


def parse_time(text: str) -> dt.datetime:
    d = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    if d.tzinfo:
        d = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return d


def to_attempt(obj: dict, bank: dict, source: str, now: dt.datetime) -> tuple[dict, list[dict], int]:
    """Convert an export to workbook rows. Returns (attempt, responses, regraded_count)."""
    attempt = {
        "attempt_id": obj["attempt_id"],
        "name": str(obj["name"]).strip(),
        "email": str(obj["email"]).strip().lower(),
        "cohort": str(obj["cohort"]).strip(),
        "started": parse_time(obj.get("started_at") or obj["submitted_at"]),
        "submitted": parse_time(obj["submitted_at"]),
        "bank_version": obj.get("bank_version", ""),
        "source": source,
        "ingested": now,
    }
    rows = []
    regraded = 0
    for a in obj["answers"]:
        known = bank["questions"].get(a["q"])
        current = bool(known and known["h"] == a.get("h"))
        ok = 1 if a["ok"] else 0
        if current:
            truth = 1 if a["c"] == known["answer"] else 0
            if truth != ok:
                regraded += 1
                ok = truth  # trust the bank when the question text is unchanged
        rows.append({
            "attempt_id": obj["attempt_id"],
            "section_id": a["s"],
            "question_id": a["q"],
            "hash": a.get("h", ""),
            "chosen": a["c"],
            "correct_answer": known["answer"] if current else "",
            "correct": ok,
            "how": FLAG_NAMES.get(a.get("f"), ""),
            "seconds": a.get("t"),
            "order": a.get("o", ""),
            "stem": known["stem"] if current else (known["stem"] + " [older wording]" if known else ""),
        })
    return attempt, rows, regraded


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", help="export files or folders")
    ap.add_argument("--workbook", default=str(DEFAULT_WORKBOOK), help="workbook to create/update")
    ap.add_argument("--include-demo", action="store_true", help="also load tests from the Demo cohort (skipped by default)")
    args = ap.parse_args(argv)

    try:
        meta = load_meta()
        bank = load_compiled()
    except (BankError, OSError) as exc:
        print(f"ERROR: could not load the question bank: {exc}")
        return 1

    wb_path = Path(args.workbook)
    store: Store = load_store(wb_path)
    have = {a["attempt_id"] for a in store.attempts}
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)

    added = dup = bad = regraded_total = skipped_demo = 0
    seen_this_run: set[str] = set()
    for f in iter_files(args.paths):
        for label, result in extract(f):
            if isinstance(result, Exception):
                bad += 1
                print(f"  ERROR   {label}: {result}")
                continue
            try:
                validate(result)
            except Exception as exc:  # noqa: BLE001
                bad += 1
                print(f"  ERROR   {label}: {exc}")
                continue
            aid = result["attempt_id"]
            if str(result.get("cohort", "")).strip().lower() == "demo" and not args.include_demo:
                skipped_demo += 1
                print(f"  skipped {label}: demo account ({result['email']}); use --include-demo to load it")
                continue
            if aid in have or aid in seen_this_run:
                dup += 1
                print(f"  skipped {label}: already ingested ({result['email']})")
                continue
            attempt, rows, regraded = to_attempt(result, bank, label, now)
            store.attempts.append(attempt)
            store.responses.extend(rows)
            seen_this_run.add(aid)
            added += 1
            regraded_total += regraded
            print(f"  added   {label}: {attempt['name']} ({attempt['cohort']}), {len(rows)} answers")

    if added or not wb_path.exists():
        build_workbook(wb_path, store, meta, bank)
        print(f"Workbook saved: {wb_path}")
    demo_note = f", {skipped_demo} demo skipped" if skipped_demo else ""
    print(f"{added} new, {dup} duplicate, {bad} unreadable{demo_note}. Total attempts: {len(store.attempts)}.")
    if regraded_total:
        print(f"Note: {regraded_total} answer(s) were re-graded from the bank because the student's file disagreed.")
    return 0 if not bad else 2


if __name__ == "__main__":
    sys.exit(main())
