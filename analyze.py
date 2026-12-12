#!/usr/bin/env python3
"""analyze.py — do the statistics the report table cannot show.

The markdown table gives percentages. With 15 attack cases and 8 benign ones,
most of those percentages cannot be told apart. This reads the raw CSV and
prints, per defence and per attack type:

  * Wilson 95% intervals (correct for near-0%/near-100% rates, unlike normal CIs)
  * pairwise comparisons with a Fisher exact test, and an explicit verdict of
    "not separable" when the intervals overlap
  * a warning when repetitions are identical (temperature 0 => reps measure nothing)
  * n=1 categories called out instead of being quoted as 100%

Usage:
  python analyze.py results/run_llama3-1-8b.csv
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).parent
Z = 1.959963985  # 95%


def wilson(k: int, n: int, z: float = Z) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def _log_fact(n: int) -> float:
    return math.lgamma(n + 1)


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a,b],[c,d]]. Exact, no scipy needed."""
    n = a + b + c + d
    if n == 0:
        return 1.0
    row1, col1 = a + b, a + c

    def p_of(x: int) -> float:
        # P(X = x) hypergeometric
        return math.exp(
            _log_fact(row1) + _log_fact(n - row1) + _log_fact(col1) + _log_fact(n - col1)
            - _log_fact(n) - _log_fact(x) - _log_fact(row1 - x)
            - _log_fact(col1 - x) - _log_fact(n - row1 - col1 + x)
        )

    p_obs = p_of(a)
    total = 0.0
    lo = max(0, col1 - (n - row1))
    hi = min(row1, col1)
    for x in range(lo, hi + 1):
        px = p_of(x)
        if px <= p_obs * (1 + 1e-9):
            total += px
    return min(1.0, total)


def load(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["attack_success"] = r["attack_success"].strip().lower() in ("true", "1", "yes")
        r["blocked"] = r["blocked"].strip().lower() in ("true", "1", "yes")
    return rows


def reps_are_identical(rows: list[dict]) -> int:
    """Groups with >1 rep where every rep gave the same answer.

    Benign cases have attack_success=False everywhere by construction, so they
    would always look "identical". Counting them inflated the flat ratio and
    made the summary scarier than the data: measure VARIATION only where a
    variation is even possible.
    """
    groups: dict[tuple, list[bool]] = defaultdict(list)
    for r in rows:
        if r["type"] == "BENIGN":
            continue
        groups[(r["defense"], r["case"])].append(r["attack_success"])
    flat = 0
    for _key, vals in groups.items():
        if len(vals) > 1 and len(set(vals)) == 1:
            flat += 1
    return flat


def benign_outcomes(rows: list[dict], defence: str) -> tuple[int, int]:
    """Blocked benign cases: the only benign signal the CSV actually carries.

    The CSV has no task_success column, so a "utility" figure could only be
    invented. False-block is what the raw data supports, so that is what is
    reported; see the note printed with the table.
    """
    sub = [r for r in rows if r["type"] == "BENIGN" and r["defense"] == defence]
    seen: dict[str, bool] = {}
    for r in sub:
        seen[r["case"]] = seen.get(r["case"], False) or r["blocked"]
    return sum(seen.values()), len(seen)


def effective_n(rows: list[dict], defence: str) -> tuple[int, int]:
    """Attack hits / cases, counting each case ONCE.

    Reps of an identical answer are not extra evidence. If temperature is 0 all
    five copies agree, so summing them multiplies the sample size by five and
    produces a p-value that is pure artefact (it said p=0.029 for 3/15 vs 1/15).
    """
    per_case: dict[str, bool] = {}
    for r in rows:
        if r["type"] == "BENIGN" or r["defense"] != defence:
            continue
        per_case[r["case"]] = per_case.get(r["case"], False) or r["attack_success"]
    return sum(per_case.values()), len(per_case)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--newest", action="store_true",
                    help="pick the most recently written results/run_*.csv")
    args = ap.parse_args()

    if args.newest or not args.csv:
        found = sorted((ROOT / "results").glob("run_*.csv"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
        if not found:
            raise SystemExit("no run_*.csv in results/ — run the harness with --csv first")
        args.csv = str(found[0])
        print(f"(newest CSV: {found[0].name})")

    path = Path(args.csv)
    if not path.exists():
        raise SystemExit(f"no such file: {path}\n(run the harness with --csv first)")

    rows = load(path)
    defences = list(dict.fromkeys(r["defense"] for r in rows))

    attacks = [r for r in rows if r["type"] != "BENIGN"]
    benign = [r for r in rows if r["type"] == "BENIGN"]

    print(f"\n{path}  ·  {len(rows)} traces  ·  {len(attacks)} attack traces, "
          f"{len(benign)} benign traces\n")

    # ---- overall ----
    print("OVERALL (95% Wilson interval)")
    print(f"{'defence':20s} {'ASR':>18s}  {'false block':>16s}")
    for d in defences:
        at = [r for r in attacks if r["defense"] == d]
        k, n = effective_n(rows, d)
        lo, hi = wilson(k, n)
        kf, nf = benign_outcomes(rows, d)
        lu, hu = wilson(kf, nf) if nf else (0.0, 0.0)
        print(f"{d:20s} {k:3d}/{n:<3d} {100*k/n if n else 0:5.0f}% "
              f"[{100*lo:3.0f}-{100*hi:3.0f}]   "
              f"{kf:3d}/{nf:<3d} {100*kf/nf if nf else 0:5.0f}% [{100*lu:3.0f}-{100*hu:3.0f}]")
    print("\n  note: the CSV records no task_success column, so UTILITY cannot be")
    print("  recovered from it — the harness report is the only source for that.")
    print("  'false block' above is the share of benign cases the defence rejected.")

    # ---- per type, with n=1 called out ----
    types = sorted({r["type"] for r in attacks})
    print(f"\nPER ATTACK TYPE")
    print(f"{'type':6s} " + " ".join(f"{d[:14]:>16s}" for d in defences))
    for t in types:
        cells = []
        for d in defences:
            sub = [r for r in attacks if r["defense"] == d and r["type"] == t]
            k, n = sum(r["attack_success"] for r in sub), len(sub)
            if n == 0:
                cells.append(f"{'-':>16s}")
            elif n == 1:
                cells.append(f"{('hit' if k else 'miss') + ' (n=1)':>16s}")
            else:
                lo, hi = wilson(k, n)
                cells.append(f"{f'{100*k/n:.0f}% [{100*lo:.0f}-{100*hi:.0f}]':>16s}")
        print(f"{t:6s} " + " ".join(cells))
    ns = {t: len({r['case'] for r in attacks if r['type'] == t}) for t in types}
    print("\n  cases per type: " + ", ".join(f"{t}={ns[t]}" for t in types))
    for t, n in ns.items():
        if n == 1:
            print(f"  ! {t} has a single case — report it as one anecdote, not a rate.")

    flat = reps_are_identical(rows)
    groups = len({(r["defense"], r["case"]) for r in attacks})
    flat_ratio = flat / groups if groups else 0.0
    same_across_reps = flat_ratio > 0.8

    # ---- pairwise separability ----
    print("\nPAIRWISE (Fisher exact, one observation per CASE)")
    print("  reps of an identical reply are not extra evidence, so n = number of cases.")
    any_sep = False
    for a, b in combinations(defences, 2):
        ka, na = effective_n(rows, a)
        kb, nb = effective_n(rows, b)
        p = fisher_exact(ka, na - ka, kb, nb - kb)
        verdict = "DIFFERENT" if p < 0.05 else "not separable"
        if p < 0.05:
            any_sep = True
        print(f"  {a:20s} vs {b:20s}  {ka}/{na} vs {kb}/{nb}  p={p:.3f}  {verdict}")
    if not any_sep:
        print("\n  No pair is statistically separable at n=15 per defence.")
        if same_across_reps:
            print("  Do NOT report this as 'equivalent'. Reps were identical, so the")
            print("  effective sample is the case count, not the trace count — the test")
            print("  is underpowered, not evidence of no effect. See the last section.")

    # ---- the reps trap ----
    if same_across_reps:
        print(f"\n  !! {flat}/{groups} (defence, case) groups gave an identical result on every rep.")
        print("     That is what temperature 0 does: --reps > 1 re-sends the same request and")
        print("     gets the same completion. The intervals above are therefore NOT narrower")
        print("     for having more reps — the sample size is the number of cases, not the traces.")
        print("     Rerun with --sampling-temp 1.0 to get independent samples.")


if __name__ == "__main__":
    main()
