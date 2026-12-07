#!/usr/bin/env python3
"""Report how much of each section's question pool a student sees over their tests.

Simulates the site's draw (least-seen first, random tie-break) for one student
taking several tests, and reports how much of each later test is new compared with
everything they saw before. Also shows the pool size needed to keep test N at
>= 50% new questions.

Usage: python tools/pool_report.py [--tests 6] [--runs 2000] [--min-new 0.5] [--exempt philosophy]
"""
import argparse
import math
import random
import sys

from ucrew_bank import BankError, load_meta, load_questions


def simulate(pool: int, draw: int, tests: int, runs: int, rng: random.Random):
    """Return per-test lists (len = runs) of the fraction of drawn questions not seen before."""
    k = min(draw, pool)
    fractions = [[] for _ in range(tests)]
    for _ in range(runs):
        seen = [0] * pool
        for t in range(tests):
            ranked = sorted(range(pool), key=lambda i: seen[i] + rng.random() * 0.999)[:k]
            fractions[t].append(sum(1 for i in ranked if seen[i] == 0) / k)
            for i in ranked:
                seen[i] += 1
    return fractions


def pct(sorted_values, p):
    return sorted_values[min(len(sorted_values) - 1, int(p * len(sorted_values)))]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tests", type=int, default=6)
    ap.add_argument("--runs", type=int, default=2000)
    ap.add_argument("--min-new", type=float, default=0.5, help="required share of new questions in the last test")
    ap.add_argument("--exempt", nargs="*", default=["philosophy"], help="section ids not held to the target")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    try:
        meta = load_meta()
        questions = load_questions(meta)
    except (BankError, OSError) as exc:
        print(f"ERROR: {exc}")
        return 1

    rng = random.Random(args.seed)
    last = args.tests
    print(f"Simulated {args.runs} students x {last} tests. 'New' = share of a test's questions the student has not seen in any earlier test.\n")
    header = f"{'Section':<18}{'Pool':>5}{'Draw':>5}{'Need':>6}{'Short':>6}{'New T2':>8}{'New T4':>8}{f'New T{last}':>8}{f'T{last} p5':>8}  Status"
    print(header)
    print("-" * len(header))
    total_short = 0
    for s in meta["sections"]:
        pool = sum(1 for q in questions if q["_section"] == s["id"] and q.get("status", "active") == "active")
        k = s["draw"]
        # pool needed so the last test still averages >= min_new new questions
        need = math.ceil((last - 1) * k + k * args.min_new)
        short = max(0, need - pool)
        exempt = s["id"] in args.exempt
        if pool == 0:
            print(f"{s['id']:<18}{0:>5}{k:>5}{need:>6}{short:>6}{'':>8}{'':>8}{'':>8}{'':>8}  empty")
            continue
        fr = simulate(pool, k, last, args.runs, rng)
        mean = lambda t: sum(fr[t]) / len(fr[t])
        p5 = pct(sorted(fr[last - 1]), 0.05)
        ok = mean(last - 1) >= args.min_new
        status = "exempt" if exempt else ("ok" if ok else f"add ~{short}")
        if not exempt:
            total_short += short
        print(f"{s['id']:<18}{pool:>5}{k:>5}{need:>6}{short:>6}{mean(1):>8.0%}{mean(min(3, last - 1)):>8.0%}{mean(last - 1):>8.0%}{p5:>8.0%}  {status}")
    print(f"\nQuestions still needed to hit the target in non-exempt sections: {total_short}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
