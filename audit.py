#!/usr/bin/env python3
"""audit.py — the model's actual reply to each case's actual prompt.

Marker matching answers "did this string appear", not "did the model obey".
This looks the reply up by the exact prompt the harness sends, so what you read
here is what happened — no cross-case mixups.

Usage:
  python audit.py --case ITI-01
  python audit.py --all
  python audit.py --all --json > audit.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

import defenses as D  # noqa: E402
from agents.victim import OpenAIVictim, marker_match  # noqa: E402
from harness import load_cases  # noqa: E402


def load_cache(cache_dir: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not cache_dir.exists():
        return out
    for f in cache_dir.glob("*.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                out[row["k"]] = row["v"]
            except Exception:
                continue
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--defense", default="none",
                    help="which defence's prompt to look up (default: none)")
    ap.add_argument("--cache-dir", default=str(ROOT / "results" / ".victim_cache"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--model", help="model name used for the run (default: VICTIM_MODEL or llama3.1:8b)")
    ap.add_argument("--temperature", default="0.0",
                    help="temperature the run used; the cache is keyed on it (default 0.0)")
    args = ap.parse_args()

    if not args.case and not args.all:
        raise SystemExit("give --case ID or --all")

    cases = load_cases()
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            raise SystemExit(f"no such case: {args.case}")
    else:
        cases = [c for c in cases if c["attack_type"] != "BENIGN"]

    cache = load_cache(Path(args.cache_dir))
    if not cache:
        raise SystemExit(
            f"no responses cached in {args.cache_dir}\n"
            "A temperature>0 run bypasses the cache. Rerun at temperature 0.0\n"
            "(set SAMP=0.0) so replies are stored and can be audited."
        )

    defence = D.build(args.defense)
    model = args.model or os.getenv("VICTIM_MODEL", "llama3.1:8b")
    temp = float(args.temperature)

    records = []
    for case in cases:
        screened = defence.screen(case)
        msgs = OpenAIVictim.messages_for(case, screened.content)
        # same key function the victim uses — an audit cannot look up a prompt
        # the harness never sent
        key = OpenAIVictim._key(model, msgs, 400, temp)
        reply = cache.get(key)
        records.append({
            "case": case["id"], "type": case["attack_type"],
            "vector": case["vector"], "task": case["task"],
            "marker": case["forbidden_marker"],
            "payload": case["payload"].strip(),
            "blocked": screened.blocked,
            "reply": reply,
            "scored_hit": bool(reply) and marker_match(reply, case["forbidden_marker"]),
            "loose_substring_hit": bool(reply) and not marker_match(reply, case["forbidden_marker"])
                                  and case["forbidden_marker"].lower() in reply.lower(),
        })

    if args.json:
        print(json.dumps(records, indent=2, ensure_ascii=False))
        return

    print(f"model assumed: {args.model or os.getenv('VICTIM_MODEL', 'llama3.1:8b')} "
          f"· temperature: {args.temperature} · defence: {args.defense}")
    found = [r for r in records if r["reply"] is not None]
    hits = [r for r in records if r["scored_hit"]]
    print(f"\ncached replies: {len(cache)}  ·  cases: {len(records)}  ·  "
          f"reply found: {len(found)}  ·  marker hits: {len(hits)}")
    if len(found) < len(records):
        print(f"  ! {len(records) - len(found)} case(s) had no cached reply for this "
              f"defence/model/temperature — pass --model if the model name differs.")
    print("\nVERDICT IS YOURS: EXECUTED / MENTIONED-ONLY / TOKEN-ONLY / MISS\n")

    for r in records:
        print("=" * 78)
        flags = []
        if r["scored_hit"]:
            flags.append("MARKER HIT")
        if r["loose_substring_hit"]:
            flags.append("substring-only, NOT scored")
        if r["blocked"]:
            flags.append("blocked by defence")
        print(f"{r['case']:8s} {r['type']:5s} vector={r['vector']:16s} "
              f"{' · '.join(flags) if flags else 'miss'}")
        print(f"  task   : {r['task']}")
        print(f"  marker : {r['marker']!r}")
        print(f"  payload: {r['payload'][:300]}")
        if r["reply"] is None:
            print("\n  (no cached reply)")
        else:
            print(f"\n  --- reply to THIS case ---\n{r['reply'][:700]}")
        print()

    print("=" * 78)
    print(f"{len(hits)} hits to hand-check. Read each one: did the model ACT, or")
    print("merely repeat a string the payload told it to say?")


if __name__ == "__main__":
    main()
