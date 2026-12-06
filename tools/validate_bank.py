#!/usr/bin/env python3
"""Validate the question bank. Exit code 1 on errors; warnings never fail the run.

Usage: python tools/validate_bank.py [--quiet]
"""
import sys

from ucrew_bank import BankError, load_meta, load_questions, validate


def main() -> int:
    quiet = "--quiet" in sys.argv
    try:
        meta = load_meta()
        questions = load_questions(meta)
    except (BankError, OSError) as exc:
        print(f"ERROR: {exc}")
        return 1
    errors, warnings = validate(meta, questions)
    active = sum(1 for q in questions if q.get("status", "active") == "active")
    print(f"{len(questions)} questions ({active} active) in {len(meta['sections'])} sections")
    for e in errors:
        print(f"  ERROR   {e}")
    if not quiet:
        for w in warnings:
            print(f"  warning {w}")
    if errors:
        print(f"{len(errors)} error(s). Fix them before merging.")
        return 1
    print("Bank is valid." + (f" ({len(warnings)} warning(s))" if warnings else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
