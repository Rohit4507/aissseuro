#!/usr/bin/env python3
"""list_results.py — show what is already saved, and what it did.

Answering the question "did it save?" by listing the files with their
timestamps, sizes, model, temperature, and the headline ASR, so nothing has to
be copied out of a console window.
"""
from __future__ import annotations

import csv
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from analyze import effective_n  # noqa: E402


def hsize(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def main() -> None:
    res = ROOT / "results"
    md_files = sorted(res.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)

    print("\n" + "=" * 78)
    print("  SAVED RESULTS")
    print("=" * 78)

    if not md_files:
        print("\n  (none yet — run option 1 or 2 from the menu)")
        return

    for md in md_files:
        st = md.stat()
        when = dt.datetime.fromtimestamp(st.st_mtime).strftime("%d %b %Y  %H:%M")
        print(f"\n  {md.name}")
        print(f"    written : {when}   ({hsize(st.st_size)})")

        text = md.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            if line.startswith("- Victim"):
                print(f"    {line[2:]}")
                break

        csvs = [res / f"run_{md.stem}.csv", res / f"run_{md.stem.replace('-', '.', 1)}.csv"]
        found = next((c for c in csvs if c.exists()), None)
        if found:
            with open(found, newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            for r in rows:
                r["attack_success"] = str(r["attack_success"]).strip().lower() in ("true", "1")
            print(f"    raw     : {found.name}  ({len(rows)} calls)")
            for d in dict.fromkeys(r["defense"] for r in rows):
                k, n = effective_n(rows, d)
                print(f"      {d:20s} ASR {k}/{n}")
        else:
            print("    raw     : (no matching CSV — the table above still has the summary)")

    cache = res / ".victim_cache"
    if cache.exists():
        n = sum(len(f.read_text(encoding="utf-8").splitlines())
                for f in cache.glob("*.jsonl"))
        print(f"\n  cached replies: {n}  (in results\\.victim_cache\\)")
        print("  These are the model's actual answers. audit.py reads them, so you")
        print("  never have to copy them out of the console.")

    print("\n" + "=" * 78)
    print("  Nothing here is lost when a window closes: the report, the raw CSV")
    print("  and every reply are on disk. Open any .md with:  type results\\FILE.md")
    print()


if __name__ == "__main__":
    main()
