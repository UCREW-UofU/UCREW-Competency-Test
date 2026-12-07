"""Load, validate and compile the UCREW question bank.

The bank lives in ``bank/`` as YAML (one file per section) and is compiled to
``site/data/bank.json`` for the website. The same loader is used by the
analytics ingest script, so section names and question hashes always match.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BANK_DIR = ROOT / "bank"
SITE_DATA = ROOT / "site" / "data"

QUESTION_KEYS = {
    "id", "legacy", "stem", "options", "answer", "images", "shuffle",
    "explanation", "objective", "difficulty", "status",
}
OPTION_KEYS = {"id", "text"}
SECTION_KEYS = {"id", "slug", "title", "part", "draw"}
STATUSES = {"active", "retired"}
ID_RE = re.compile(r"^[a-z]+-\d{3,}$")
REFERS_TO_OPTIONS = re.compile(
    r"\b(all of the above|none of the above|both [a-d]\b|[a-d] and [a-d]\b|neither of the above)",
    re.IGNORECASE,
)


class BankError(Exception):
    """Raised when the bank cannot be loaded at all."""


def _read_yaml(path: Path):
    with path.open(encoding="utf8") as fh:
        return yaml.safe_load(fh)


def load_meta(bank_dir: Path = BANK_DIR) -> dict:
    meta = _read_yaml(bank_dir / "sections.yaml")
    if not isinstance(meta, dict) or "sections" not in meta:
        raise BankError("bank/sections.yaml must define 'parts' and 'sections'")
    return meta


def load_questions(meta: dict, bank_dir: Path = BANK_DIR) -> list[dict]:
    """Return every question (active and retired) with its section id attached."""
    questions: list[dict] = []
    for section in meta["sections"]:
        path = bank_dir / "questions" / f"{section['id']}.yaml"
        if not path.exists():
            continue
        data = _read_yaml(path) or []
        if not isinstance(data, list):
            raise BankError(f"{path.name}: top level must be a list of questions")
        for q in data:
            q = dict(q)
            q["_section"] = section["id"]
            q["_file"] = path.name
            questions.append(q)
    return questions


def image_sha(bank_dir: Path, rel: str) -> str:
    path = bank_dir / rel
    return hashlib.sha1(path.read_bytes()).hexdigest() if path.exists() else "missing"


def question_hash(q: dict, bank_dir: Path = BANK_DIR) -> str:
    """Short content hash. Changes whenever wording, options, key or images change.

    Responses are stored with this hash, so analytics can tell apart the
    versions of a question that was edited after students had already seen it.
    """
    payload = {
        "stem": q["stem"].strip(),
        "options": [[o["id"], str(o["text"]).strip()] for o in q["options"]],
        "answer": q["answer"],
        "images": [image_sha(bank_dir, i) for i in q.get("images", [])],
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf8")
    return hashlib.sha1(blob).hexdigest()[:8]


def validate(meta: dict, questions: list[dict], bank_dir: Path = BANK_DIR):
    """Return (errors, warnings) as lists of strings."""
    errors: list[str] = []
    warnings: list[str] = []

    parts = meta.get("parts", {})
    seen_sections: set[str] = set()
    slugs: dict[str, str] = {}
    for s in meta["sections"]:
        extra = set(s) - SECTION_KEYS
        missing = SECTION_KEYS - set(s)
        if extra or missing:
            errors.append(f"sections.yaml [{s.get('id')}]: unknown keys {sorted(extra)} / missing {sorted(missing)}")
            continue
        if s["id"] in seen_sections:
            errors.append(f"sections.yaml: duplicate section id {s['id']}")
        seen_sections.add(s["id"])
        if s["slug"] in slugs:
            errors.append(f"sections.yaml: slug '{s['slug']}' used by {slugs[s['slug']]} and {s['id']}")
        slugs[s["slug"]] = s["id"]
        if s["part"] not in parts:
            errors.append(f"sections.yaml [{s['id']}]: part {s['part']} is not defined under 'parts'")
        if not isinstance(s["draw"], int) or s["draw"] < 1:
            errors.append(f"sections.yaml [{s['id']}]: draw must be a positive integer")

    ids: dict[str, str] = {}
    stems: dict[str, str] = {}
    slug_for = {s["id"]: s["slug"] for s in meta["sections"]}
    active_count = {s["id"]: 0 for s in meta["sections"]}
    longest = 0
    scored = 0

    for q in questions:
        qid = q.get("id", "<no id>")
        where = f"{q['_file']} [{qid}]"
        extra = set(q) - QUESTION_KEYS - {"_section", "_file"}
        if extra:
            errors.append(f"{where}: unknown keys {sorted(extra)}")
        for key in ("id", "stem", "options", "answer"):
            if key not in q or q[key] in (None, "", []):
                errors.append(f"{where}: missing '{key}'")
        if "id" not in q or "options" not in q or "answer" not in q or "stem" not in q:
            continue

        if not ID_RE.match(str(qid)):
            errors.append(f"{where}: id must look like 'util-012'")
        elif not str(qid).startswith(slug_for[q["_section"]] + "-"):
            errors.append(f"{where}: id must start with the section slug '{slug_for[q['_section']]}-'")
        if qid in ids:
            errors.append(f"{where}: duplicate id (also in {ids[qid]})")
        ids[qid] = q["_file"]

        status = q.get("status", "active")
        if status not in STATUSES:
            errors.append(f"{where}: status must be one of {sorted(STATUSES)}")
        elif status == "active":
            active_count[q["_section"]] += 1

        opts = q["options"]
        if not isinstance(opts, list) or not 2 <= len(opts) <= 6:
            errors.append(f"{where}: needs 2-6 options")
            continue
        oids = []
        for o in opts:
            if set(o) - OPTION_KEYS or OPTION_KEYS - set(o):
                errors.append(f"{where}: option keys must be exactly id and text")
                continue
            oids.append(o["id"])
            if not str(o["text"]).strip():
                errors.append(f"{where}: option {o['id']} is empty")
        if len(set(oids)) != len(oids):
            errors.append(f"{where}: duplicate option ids")
        if q["answer"] not in oids:
            errors.append(f"{where}: answer '{q['answer']}' is not one of the option ids {oids}")
        texts = [str(o["text"]).strip().lower() for o in opts]
        if len(set(texts)) != len(texts):
            errors.append(f"{where}: two options have identical text")

        for rel in q.get("images", []) or []:
            if not (bank_dir / rel).exists():
                errors.append(f"{where}: image not found: bank/{rel}")

        # warnings (never fail the build)
        if q.get("shuffle", True) and any(REFERS_TO_OPTIONS.search(str(o["text"])) for o in opts):
            warnings.append(f"{where}: an option refers to other options; set 'shuffle: false'")
        key = re.sub(r"\W+", " ", q["stem"].lower()).strip()
        if key in stems:
            warnings.append(f"{where}: same stem as {stems[key]}")
        stems[key] = qid
        if status == "active" and q["answer"] in oids:
            lengths = {str(o["id"]): len(str(o["text"])) for o in opts}
            scored += 1
            if max(lengths, key=lengths.get) == q["answer"] and sorted(lengths.values())[-1] > sorted(lengths.values())[-2]:
                longest += 1
                others = [v for k_, v in lengths.items() if k_ != q["answer"]]
                if others and lengths[q["answer"]] > 1.3 * max(others):
                    warnings.append(f"{where}: correct answer is over 30% longer than every other option; trim it or pad the others")
        if re.match(r"^\s*follow[- ]?up\b", q["stem"], re.IGNORECASE):
            warnings.append(f"{where}: stem starts with 'Follow up' but questions are drawn at random; make it stand alone")

    for s in meta["sections"]:
        n = active_count[s["id"]]
        if n == 0:
            warnings.append(f"section '{s['id']}' has no active questions and will be skipped")
        elif s["draw"] > n:
            warnings.append(f"section '{s['id']}': draw={s['draw']} but only {n} active questions; all will be used")

    if scored and longest / scored > 0.4:
        warnings.append(
            f"answer-length bias: the correct option is the single longest in {longest} of {scored} "
            f"active questions ({longest / scored:.0%}). Students can guess by length; aim for similar-length options."
        )
    return errors, warnings


def build(bank_dir: Path = BANK_DIR, out_dir: Path = SITE_DATA) -> dict:
    """Compile the bank to ``out_dir/bank.json`` and copy images alongside it."""
    meta = load_meta(bank_dir)
    questions = load_questions(meta, bank_dir)
    errors, _ = validate(meta, questions, bank_dir)
    if errors:
        raise BankError("bank has errors; run tools/validate_bank.py")

    compiled = []
    for q in questions:
        item = {
            "id": q["id"],
            "h": question_hash(q, bank_dir),
            "s": q["_section"],
            "stem": q["stem"].strip(),
            "options": [{"id": o["id"], "text": str(o["text"]).strip()} for o in q["options"]],
            "answer": q["answer"],
            "status": q.get("status", "active"),
        }
        for key in ("images", "explanation", "objective", "difficulty"):
            if q.get(key):
                item[key] = q[key]
        if q.get("shuffle") is False:
            item["shuffle"] = False
        compiled.append(item)

    counts: dict[str, int] = {}
    for item in compiled:
        if item["status"] == "active":
            counts[item["s"]] = counts.get(item["s"], 0) + 1

    version_src = json.dumps([[c["id"], c["h"], c["status"]] for c in compiled]).encode()
    bank = {
        "version": hashlib.sha1(version_src).hexdigest()[:8],
        "built": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "parts": {str(k): v for k, v in meta["parts"].items()},
        "sections": [
            {"id": s["id"], "title": s["title"], "part": s["part"], "draw": s["draw"], "count": counts.get(s["id"], 0)}
            for s in meta["sections"]
        ],
        "questions": compiled,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "bank.json").write_text(json.dumps(bank, ensure_ascii=False, indent=1), encoding="utf8")
    img_out = out_dir / "images"
    if img_out.exists():
        shutil.rmtree(img_out)
    src = bank_dir / "images"
    if src.exists():
        shutil.copytree(src, img_out)
    return bank


def load_compiled(bank_dir: Path = BANK_DIR) -> dict:
    """Load the bank straight from YAML into the same shape as bank.json (no file output)."""
    meta = load_meta(bank_dir)
    questions = load_questions(meta, bank_dir)
    titles = {s["id"]: s["title"] for s in meta["sections"]}
    return {
        "sections": titles,
        "questions": {
            q["id"]: {
                "h": question_hash(q, bank_dir),
                "section": q["_section"],
                "stem": q["stem"].strip(),
                "answer": q["answer"],
                "options": [{"id": o["id"], "text": str(o["text"]).strip()} for o in q["options"]],
                "images": list(q.get("images") or []),
                "explanation": q.get("explanation") or "",
            }
            for q in questions
        },
    }
