#!/usr/bin/env python3
"""Read student result exports and update the UCREW results workbook.

Usage:
    python analytics/ingest.py PATH [PATH ...] [--workbook FILE]
    python analytics/ingest.py --rebuild [--workbook FILE]     # after fixing a name, email or cohort by hand

PATH can be a file or a folder (searched recursively). Accepted inputs:
    * the .json file a student downloads at the end of the test
    * a .txt file (or any text file) containing the "results code" block
    * a saved .eml email: attachments and the body are both searched

Re-running is safe: attempts already in the workbook (same attempt_id) are skipped.
Tests from the "Demo" cohort (students who chose "Just trying it out") are skipped unless you pass --include-demo.
Students type their own name, email and cohort, so each run ends with a list of anything that looks like a typo or a
duplicate student. Fix it on the 'Attempts' sheet (Name, Email, Cohort), then run with --rebuild.
Raw data lives on the 'Attempts' and 'Responses' sheets. Every other generated
sheet is rebuilt from them on each run, so don't hand-edit generated sheets;
add your own sheets freely (they are left untouched).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import difflib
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
from workbook import FLAG_NAMES, Store, adopt_legacy_workbook, build_workbook, load_store  # noqa: E402

DEFAULT_WORKBOOK = HERE / "UCREW_Skills_Challenge_Results.xlsx"
CODE_RE = re.compile(r"-----BEGIN UCREW RESULTS-----(.*?)-----END UCREW RESULTS-----", re.S)
BARE_CODE_RE = re.compile(r"UCREW[0-3]\.[A-Za-z0-9_\-]{20,}")
REQUIRED = ("attempt_id", "name", "email", "cohort", "submitted_at", "answers")
ANSWER_KEYS = ("q", "s", "c", "ok")


def unpack(packed: dict) -> dict:
    """Expand the short form used in email codes (see pack() in site/js/core/export.js)."""
    sections, rows = packed.pop("S"), packed.pop("A")
    keys = ("q", "h", "s", "c", "ok", "f", "t", "o")
    answers = [dict(zip(keys, row)) for row in rows]
    for a in answers:
        a["s"] = sections[a["s"]]
    return {**packed, "app": "ucrew-skills-challenge", "answers": answers}


def decode_code(code: str) -> dict:
    clean = re.sub(r"\s+", "", code)
    tag, body = clean[:7], clean[7:]
    version = re.fullmatch(r"UCREW([0-3])\.", tag)
    if not version:
        raise ValueError("not a UCREW results code")
    raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    # 0/1 are the older full-JSON codes; 2/3 are the packed ones. Odd numbers are gzipped.
    if int(version[1]) % 2:
        raw = gzip.decompress(raw)
    obj = json.loads(raw.decode("utf8"))
    return unpack(obj) if int(version[1]) >= 2 else obj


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


READABLE = {".json", ".txt", ".eml"}
HINTS = {
    ".msg": "Outlook .msg is not readable: save the email's .json attachment instead, "
            "or paste the code block from the email body into a .txt file",
    ".docx": "Word files are not readable: paste the code block into a .txt file instead",
    ".pdf": "PDFs are not readable: save the student's .json attachment or paste the code block into a .txt file",
}


def iter_files(paths: list[str], ignored: list[Path] | None = None):
    """Yield files ingest can read. Files in a folder with other extensions are appended to `ignored`."""
    for p in map(Path, paths):
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if not f.is_file() or f.name.startswith(("~$", ".")) or f.resolve() == DEFAULT_WORKBOOK:
                    continue
                if f.suffix.lower() in READABLE:
                    yield f
                elif f.suffix.lower() != ".xlsx" and ignored is not None:
                    ignored.append(f)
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


def _name_key(name) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def identity_warnings(store: Store) -> list[str]:
    """Things to check because students type their own details: a changed name or cohort,
    one name on two emails, or two emails and names that both look nearly the same."""
    out: list[str] = []
    by_email: dict[str, list[dict]] = {}
    for a in store.attempts:
        by_email.setdefault(str(a["email"]).strip().lower(), []).append(a)
    for em, atts in sorted(by_email.items()):
        for field, label in (("name", "names"), ("cohort", "cohorts")):
            vals = sorted({str(a[field]).strip() for a in atts})
            if len(vals) > 1:
                out.append(f"{em} appears with different {label}: {', '.join(vals)}")
    reported: set[frozenset] = set()
    by_name: dict[str, list[str]] = {}
    for em, atts in by_email.items():
        by_name.setdefault(_name_key(atts[-1]["name"]), []).append(em)
    for key, ems in sorted(by_name.items()):
        if key and len(ems) > 1:
            ems = sorted(ems)
            shown = by_email[ems[0]][-1]["name"]
            out.append(f"one student on several emails? '{shown}' uses {', '.join(ems)}")
            reported.update(frozenset(p) for p in ((a, b) for i, a in enumerate(ems) for b in ems[i + 1:]))
    emails = sorted(by_email)
    for i, a in enumerate(emails):
        for b in emails[i + 1:]:
            if frozenset((a, b)) in reported:
                continue
            same_email = difflib.SequenceMatcher(None, a, b).ratio() >= 0.9
            same_name = difflib.SequenceMatcher(None, _name_key(by_email[a][-1]["name"]), _name_key(by_email[b][-1]["name"])).ratio() >= 0.7
            if same_email and same_name:  # both must look alike, so sequential student ids alone don't trigger it
                out.append(f"possible typo? {a} and {b} look alike, and so do the names")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", help="export files or folders")
    ap.add_argument("--workbook", default=str(DEFAULT_WORKBOOK), help="workbook to create/update")
    ap.add_argument("--rebuild", action="store_true", help="rebuild the generated sheets from the Attempts and Responses sheets (use after hand edits)")
    ap.add_argument("--include-demo", action="store_true", help="also load tests from the Demo cohort (skipped by default)")
    args = ap.parse_args(argv)
    if not args.paths and not args.rebuild:
        ap.error("give at least one file or folder, or use --rebuild")

    try:
        meta = load_meta()
        bank = load_compiled()
    except (BankError, OSError) as exc:
        print(f"ERROR: could not load the question bank: {exc}")
        return 1

    wb_path = Path(args.workbook)
    adopt_legacy_workbook(wb_path)
    store: Store = load_store(wb_path)
    have = {a["attempt_id"] for a in store.attempts}
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)

    added = dup = bad = regraded_total = skipped_demo = empty = 0
    seen_this_run: set[str] = set()
    ignored: list[Path] = []
    for f in iter_files(args.paths, ignored):
        found = extract(f)
        if not found:
            empty += 1
            hint = HINTS.get(f.suffix.lower(), "no .json attachment or results code in it")
            print(f"  EMPTY   {f.name}: {hint}")
        for label, result in found:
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

    if args.rebuild and not wb_path.exists():
        print(f"No workbook at {wb_path} to rebuild.")
        return 1
    if added or args.rebuild or not wb_path.exists():
        build_workbook(wb_path, store, meta, bank)
        print(f"Workbook saved: {wb_path}")
    demo_note = f", {skipped_demo} demo skipped" if skipped_demo else ""
    demo_note += f", {empty} with no results in them" if empty else ""
    print(f"{added} new, {dup} duplicate, {bad} unreadable{demo_note}. Total attempts: {len(store.attempts)}.")
    if ignored:
        print(f"\n{len(ignored)} file(s) in the folder were NOT read (ingest reads .json, .txt and .eml):")
        for f in ignored[:20]:
            print(f"  - {f.name}: {HINTS.get(f.suffix.lower(), 'unsupported type')}")
        if len(ignored) > 20:
            print(f"  ... and {len(ignored) - 20} more")
    if regraded_total:
        print(f"Note: {regraded_total} answer(s) were re-graded from the bank because the student's file disagreed.")
    warnings = identity_warnings(store)
    if warnings:
        print("\nCheck these students (they type their own details):")
        for w in warnings:
            print(f"  - {w}")
        print("Fix Name, Email or Cohort on the 'Attempts' sheet, then run: python analytics/ingest.py --rebuild")
    return 0 if not bad else 2


if __name__ == "__main__":
    sys.exit(main())
