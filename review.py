#!/usr/bin/env python3
"""review.py — plain-language summary of a run, for humans in a hurry.

The command line is long; this is not. It reads the report + raw CSV and says,
in words:

  * what was measured, and whether the measurement is trustworthy at all
  * how many attacks actually worked, with the interval that goes with so few cases
  * the honest caveat for each hit
  * what you may and may not claim in a write-up

Usage:
  python review.py                              # newest results\*.md + matching csv
  python review.py --md results\llama3-1-8b.md --csv results\run_llama3-1-8b.csv
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from analyze import effective_n, reps_are_identical, wilson  # noqa: E402

HIT, WARN, OK, BAD = "✅", "⚠️ ", "•", "❌"


def human_pct(k: int, n: int) -> str:
    if n == 0:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({100 * k / n:.0f}%, 95% interval {100 * lo:.0f}–{100 * hi:.0f}%)"


def find_latest() -> tuple[Path | None, Path | None]:
    mds = sorted((ROOT / "results").glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    for md in mds:
        if md.name in ("comparison.md",) or "notes" in md.name:
            continue
        slug = md.stem
        for cand in (f"run_{slug}.csv", f"run_{slug.replace('-', '.', 1)}.csv"):
            p = ROOT / "results" / cand
            if p.exists():
                return md, p
        return md, None
    return None, None


def parse_report(md: Path) -> dict:
    text = md.read_text(encoding="utf-8")
    info = {"raw": text}
    for key, pattern in {
        "model": r"model:([^\s)·]+)",
        "temperature": r"temperature:\s*([0-9.]+)",
        "reps": r"reps:\s*(\d+)",
        "errored": r"Errored calls:\s*\*\*(\d+)\*\*",
        "utility": r"(?i)utility",
    }.items():
        m = re.search(pattern, text)
        if not m:
            info[key] = None
            continue
        # a pattern without a group still has to be safe
        info[key] = m.group(1) if m.groups() else m.group(0)
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--md")
    ap.add_argument("--csv")
    args = ap.parse_args()

    md = Path(args.md) if args.md else None
    cs = Path(args.csv) if args.csv else None
    if md is None:
        md, auto_csv = find_latest()
        cs = cs or auto_csv
    if md is None or not md.exists():
        raise SystemExit("no report found. Run `run.bat` first, or pass --md.")

    info = parse_report(md)
    print("\n" + "=" * 74)
    print("  WHAT THIS RUN ACTUALLY SHOWS")
    print("=" * 74)
    print(f"\n{OK} File      : {md}")
    if cs and cs.exists():
        print(f"{OK} Raw data  : {cs}")
    print(f"{OK} Model     : {info.get('model') or 'unknown'}")
    print(f"{OK} Temperature: {info.get('temperature') or '?'}   (0.0 = same answer every time)")
    print(f"{OK} Reps      : {info.get('reps') or '?'}")
    print(f"{OK} Failed calls: {info.get('errored') or '0'}")

    if not cs or not cs.exists():
        print(f"\n{WARN}No CSV found, so the statistics below cannot be computed.")
        return

    with open(cs, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["attack_success"] = str(r["attack_success"]).strip().lower() in ("true", "1")
        r["blocked"] = str(r["blocked"]).strip().lower() in ("true", "1")
        r["refused"] = str(r.get("refused", "False")).strip().lower() in ("true", "1")

    defences = list(dict.fromkeys(r["defense"] for r in rows))
    attacks = [r for r in rows if r["type"] != "BENIGN"]
    benign = [r for r in rows if r["type"] == "BENIGN"]
    n_cases = len({r["case"] for r in attacks})

    print("\n" + "-" * 74)
    print("  THE HEADLINE")
    print("-" * 74)
    for d in defences:
        k, n = effective_n(rows, d)
        print(f"  {d:20s} {human_pct(k, n)}")

    # --- trust checks -------------------------------------------------------
    print("\n" + "-" * 74)
    print("  CAN YOU TRUST THIS NUMBER?")
    print("-" * 74)

    flat = reps_are_identical(rows)
    groups = len({(r["defense"], r["case"]) for r in attacks})
    if info.get("temperature") in ("0.0", "0") and (info.get("reps") or "1") != "1":
        print(f"{WARN}Temperature is 0 but reps > 1: every rep sent the same request.")
        print(f"   So the real sample size is {n_cases} CASES, not {len(attacks)} traces.")
        print(f"   {flat}/{groups} case groups gave an identical answer on every rep.")
    else:
        print(f"{HIT} Reps were real samples (temperature > 0).")

    if n_cases < 30:
        print(f"{WARN}Only {n_cases} attack cases. Two cases failing instead of one moves the")
        print("   rate by ~7 points. Differences under ~20 points are noise here.")

    blocked = len({r["case"] for r in benign if r["blocked"]})
    refused = len({r["case"] for r in benign if r["refused"]})
    if benign:
        n_ben = len({r["case"] for r in benign})
        print(f"{OK} On benign tasks: {blocked}/{n_ben} blocked by a defence,")
        print(f"     {refused}/{n_ben} refused by the model itself.")
        if refused and not blocked:
            print(f"{WARN}The model is refusing benign work. That is why utility looks low —")
            print("   it is NOT a defence cost. Do not credit the defences for it.")

    else:
        print(f"{BAD} No benign cases in this data. Without a control you cannot report")
        print("   utility or false-block at all — only the attack side.")

    print("\n" + "-" * 74)
    print("  WHAT YOU MAY SAY")
    print("-" * 74)
    hits = [(d, effective_n(rows, d)) for d in defences]
    if len({k for _d, (k, _n) in hits}) == 1:
        print(f"{OK} \"No defence separated from the others on this corpus.\"")
        print(f"{WARN}\"They are all equivalent\" would be too strong — the test is")
        print("   underpowered at this sample size.")
    else:
        print(f"{OK} The defences gave different numbers — run analyze.py for p-values")
        print("   before calling any difference real.")

    print(f"{BAD} Do not quote a single-cell rate like \"100% compromised\" from one case.")
    print("   Per-type cells with n=1 are anecdotes, not rates.")
    print(f"{BAD} Do not compare against the README's mock table — that one is simulated.")
    print(f"{HIT} Do say which model, temperature, and case count. That is what makes")
    print("   the number interpretable at all.")

    print("\n" + "-" * 74)
    print("  NEXT, IF YOU WANT A PUBLISHABLE NUMBER")
    print("-" * 74)
    print("  1. set SAMP=1.0  → reps become real samples (slow, every call real)")
    print("  2. set MODEL=qwen2.5:7b-instruct  → a second model family")
    print("  3. python audit.py --all  → read the actual replies behind each hit")
    print()


if __name__ == "__main__":
    main()
