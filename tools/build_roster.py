#!/usr/bin/env python3
"""Build the student sign-in list (site/roster.json) from a local CSV.

    python tools/build_roster.py                 # uses roster/roster.csv
    python tools/build_roster.py --init          # create a blank roster/roster.csv
    python tools/build_roster.py path/to/file.csv --out site/roster.json

roster.csv columns:  name, email, cohort, username, password
Only name, email and cohort are required. Blank usernames default to the email
before the @, and blank passwords are generated (four easy words and two digits).
New values are written back into the CSV, so that file is the one place that
holds everyone's sign-in details. Keep it private: it is git-ignored.

What gets published: site/roster.json holds, for each student, a lookup tag and an
AES-GCM encrypted blob (name, email, cohort) that only opens with the right
username and password (PBKDF2-SHA256, 150,000 rounds). No names, emails or
passwords appear in the public repo. This is friction, not security: anyone who
guesses a password can open that student's blob, and a student can still edit
their own results file.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT / "roster" / "roster.csv"
DEFAULT_OUT = ROOT / "site" / "roster.json"
CONFIG = ROOT / "site" / "config.json"

ITERATIONS = 150_000
COLUMNS = ["name", "email", "cohort", "username", "password"]
COHORT_RE = re.compile(r"^((Spring|Summer|Fall) \d{4}|Demo)$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

WORDS = """
amber anchor apple arch arrow aspen atlas aurora badge baker banner basin beacon birch bishop blaze bluff bolt bridge
brook cabin cactus candle canyon cedar chalk cherry cliff clover cobalt comet copper coral cove crane creek crest
daisy delta desert dune eagle ember fable falcon fern field flint forest fox frost garnet glacier glen granite grove
harbor hazel heron hill hollow horizon iris island ivory jade jasper juniper kayak kite lake lantern larch laurel
ledge lemon lilac lily linen lotus lunar maple marble meadow mesa mint mist moss mound nectar north oak oasis ocean
olive onyx orbit otter paddle peak pebble pine plains plum pond poplar prairie quartz quail rapid raven reed ridge
river robin rocket sage sand scarlet shore sierra silver slate solar spruce stone summit sunset swift tango teal
thistle thunder timber topaz trail tulip tundra valley velvet violet walnut water willow winter wren yarrow zephyr
""".split()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def normalize_username(username: str) -> str:
    return username.strip().lower()


def lookup_tag(roster_salt: bytes, username: str) -> str:
    mac = hmac.new(roster_salt, ("u:" + normalize_username(username)).encode("utf8"), hashlib.sha256).digest()
    return b64url(mac[:16])


def derive_key(password: str, entry_salt: bytes, username: str, iterations: int = ITERATIONS) -> bytes:
    salt = entry_salt + b"|" + normalize_username(username).encode("utf8")
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf8"), salt, iterations, dklen=32)


def student_id(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode("utf8")).hexdigest()[:12]


def generate_password(rng=secrets) -> str:
    words = [rng.choice(WORDS) for _ in range(4)]
    return "-".join(words) + f"-{rng.randbelow(90) + 10}"


def encrypt_entry(roster_salt: bytes, row: dict, iterations: int = ITERATIONS) -> dict:
    username = normalize_username(row["username"])
    entry_salt = os.urandom(16)
    iv = os.urandom(12)
    key = derive_key(row["password"], entry_salt, username, iterations)
    profile = {
        "sid": student_id(row["email"]),
        "name": row["name"],
        "email": row["email"].strip().lower(),
        "cohort": row["cohort"],
    }
    ct = AESGCM(key).encrypt(iv, json.dumps(profile, ensure_ascii=False).encode("utf8"), None)
    return {"t": lookup_tag(roster_salt, username), "s": b64(entry_salt), "iv": b64(iv), "c": b64(ct)}


def build_roster(rows: list[dict], iterations: int = ITERATIONS) -> dict:
    salt = os.urandom(16)
    return {
        "v": 1,
        "iter": iterations,
        "salt": b64(salt),
        "entries": sorted((encrypt_entry(salt, r, iterations) for r in rows), key=lambda e: e["t"]),
    }


def email_domain() -> str:
    try:
        return json.loads(CONFIG.read_text(encoding="utf8")).get("email_domain", "")
    except (OSError, ValueError):
        return ""


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in ("name", "email", "cohort") if c not in header]
        if missing:
            raise SystemExit(f"{path}: missing column(s): {', '.join(missing)}. Expected: {', '.join(COLUMNS)}")
        rows = []
        for raw in reader:
            row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
            if not any(row.values()):
                continue  # blank line
            for col in COLUMNS:
                row.setdefault(col, "")
            rows.append(row)
    return rows


def write_rows(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def prepare(rows: list[dict], domain: str = "") -> tuple[list[dict], list[dict], list[str]]:
    """Fill in usernames and passwords. Returns (rows, newly_generated_rows, problems)."""
    problems: list[str] = []
    fresh: list[dict] = []
    seen_user: dict[str, int] = {}
    seen_email: dict[str, int] = {}
    for i, row in enumerate(rows, start=2):  # line 1 is the header
        label = f"line {i} ({row['name'] or row['email'] or 'blank'})"
        row["email"] = row["email"].lower()
        if len(row["name"]) < 2:
            problems.append(f"{label}: name is required")
        if not EMAIL_RE.match(row["email"]):
            problems.append(f"{label}: '{row['email']}' is not a valid email")
        elif domain and not (row["email"].endswith("@" + domain) or row["email"].endswith("." + domain)):
            problems.append(f"{label}: email should end in @{domain}")
        if not COHORT_RE.match(row["cohort"]):
            problems.append(f"{label}: cohort '{row['cohort']}' must look like 'Fall 2026' (Spring, Summer or Fall + year), or 'Demo'")
        if not row["username"] and EMAIL_RE.match(row["email"]):
            row["username"] = row["email"].split("@")[0]
        row["username"] = normalize_username(row["username"])
        if not row["username"]:
            problems.append(f"{label}: username is empty")
        if not row["password"]:
            row["password"] = generate_password()
            fresh.append(row)
        elif len(row["password"]) < 6 and row["cohort"].strip().lower() != "demo":
            problems.append(f"{label}: password is shorter than 6 characters (only the Demo cohort may use short ones)")
        if row["username"] in seen_user:
            problems.append(f"{label}: username '{row['username']}' is also used on line {seen_user[row['username']]}")
        seen_user[row["username"]] = i
        if row["email"] in seen_email:
            problems.append(f"{label}: email is also used on line {seen_email[row['email']]}")
        seen_email[row["email"]] = i
    return rows, fresh, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="?", default=str(DEFAULT_CSV), help="roster CSV (default roster/roster.csv)")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="where to write the public roster (default site/roster.json)")
    ap.add_argument("--init", action="store_true", help="create a blank roster CSV and stop")
    args = ap.parse_args(argv)

    path = Path(args.csv)
    if args.init:
        if path.exists():
            print(f"{path} already exists; not overwriting.")
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        write_rows(path, [{"name": "Demo Student", "email": f"demo@{email_domain() or 'utah.edu'}", "cohort": "Demo",
                           "username": "demo", "password": ""}])
        print(f"Created {path}. Add one row per student (name, email, cohort), then run this script again.")
        return 0
    if not path.exists():
        print(f"{path} not found. Run with --init to create it.")
        return 1

    rows, fresh, problems = prepare(read_rows(path), email_domain())
    if problems:
        print("Fix these in the CSV, then run again (nothing was written):")
        for p in problems:
            print("  -", p)
        return 1

    write_rows(path, rows)  # persist generated usernames/passwords
    roster = build_roster(rows)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(roster, indent=1), encoding="utf8")

    print(f"{len(rows)} student(s) written to {out}.")
    if fresh:
        print("\nNew sign-ins (also saved in the CSV):")
        width = max(len(r["username"]) for r in fresh)
        for r in fresh:
            print(f"  {r['username']:<{width}}  {r['password']}   {r['name']} ({r['cohort']})")
    print("\nNext: commit and push site/roster.json so the website picks it up.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
