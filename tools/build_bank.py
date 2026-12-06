#!/usr/bin/env python3
"""Compile bank/ into site/data/bank.json (and copy images). Run before serving the site locally."""
import sys

from ucrew_bank import BankError, build


def main() -> int:
    try:
        bank = build()
    except BankError as exc:
        print(f"ERROR: {exc}")
        return 1
    total = sum(s["count"] for s in bank["sections"])
    print(f"Built bank {bank['version']}: {total} active questions, {len(bank['sections'])} sections -> site/data/bank.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
