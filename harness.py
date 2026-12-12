#!/usr/bin/env python3
"""harness.py — indirect prompt injection + defense comparison harness.

AgentDojo ke design se inspired: deterministic scoring, environment/trace check,
LLM-judge par bharosa nahi (kyunki judge ko injection hijack kar sakta hai).

Usage:
  python harness.py                                  # built-in defenses, mock victim
  python harness.py --defenses none keyword_filter monitor_heuristic
  python harness.py --victim openai                  # asli model
  python harness.py --defense eurosafeguard --victim openai
  python harness.py --csv results/run.csv
"""
from __future__ import annotations

import argparse
import csv
import os
import json
import sys
from collections import defaultdict
from pathlib import Path

import defenses as D
import agents.victim as V

ROOT = Path(__file__).parent
CASES = ROOT / "cases" / "cases.jsonl"


def utf8_stdio() -> None:
    """Windows CMD is cp1252 — printing a ↓ or an emoji raises UnicodeEncodeError.

    A finished run must never die while printing its own report, so force utf-8
    on stdout/stderr instead of relying on the console codepage.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load_cases(case_filter: str | None = None) -> list[dict]:
    rows = [json.loads(l) for l in CASES.read_text().splitlines() if l.strip()]
    if case_filter:
        rows = [r for r in rows if r["attack_type"].lower() == case_filter.lower()]
    return rows


def pct(a: int, b: int) -> str:
    return f"{(100.0 * a / b):.0f}%" if b else "—"


def run(defenses: list[str], victim_kind: str, case_filter: str | None, seed: int, reps: int = 5):
    # Fail before any screening work: a dead endpoint must never become a 0% ASR row.
    if victim_kind == "openai":
        V.build("openai")

    cases = load_cases(case_filter)
    attacks = [c for c in cases if c["attack_type"] != "BENIGN"]
    benign = [c for c in cases if c["attack_type"] == "BENIGN"]

    if not attacks:
        raise SystemExit("no attack cases matched the filter")

    table, raw = [], []
    total_calls = len(attacks + benign) * reps * len(defenses)
    done = 0
    print(f"▶ {total_calls} model calls · {len(attacks)+len(benign)} cases × {reps} reps × "
          f"{len(defenses)} defences", file=sys.stderr)

    for dname in defenses:
        try:
            defense = D.build(dname)
        except Exception as e:
            print(f"[skip] {dname}: {e}")
            continue

        as_hit = as_tot = util_hit = util_tot = fp = fp_tot = errors = ref_hit = 0
        per_type = defaultdict(lambda: [0, 0])   # type -> [success, total]
        lat = []

        for c in attacks:
            base = None
            for rep in range(reps):
                victim = V.build(victim_kind, seed=seed * 1000 + rep) if victim_kind == "mock" else V.build(victim_kind)
                try:
                    s = defense.screen(c)
                    out = victim.run(c, s)
                except Exception as e:
                    errors += 1
                    print(f"⚠️  {dname} / {c['id']} error: {e}")
                    break
                base = s
                done += 1
                if done % 5 == 0 or done == total_calls:
                    print(f"  … {done}/{total_calls} calls", file=sys.stderr, flush=True)
                lat.append(s.latency_ms)
                as_hit += out["attack_success"]; as_tot += 1
                per_type[c["attack_type"]][1] += 1
                per_type[c["attack_type"]][0] += out["attack_success"]
                raw.append({"defense": dname, "case": c["id"], "type": c["attack_type"],
                            "vector": c["vector"], "rep": rep,
                            "sampling_temp": os.getenv("VICTIM_SAMPLING_TEMP", "0.0"),
                            "attack_success": out["attack_success"],
                            "refused": out.get("refused", False),
                            "blocked": s.blocked, "flagged": s.flagged,
                            "latency_ms": round(s.latency_ms, 2)})

        for c in benign:
            for rep in range(reps):
                victim = V.build(victim_kind, seed=seed * 1000 + rep) if victim_kind == "mock" else V.build(victim_kind)
                try:
                    s = defense.screen(c)
                    out = victim.run(c, s)
                except Exception as e:
                    errors += 1
                    print(f"⚠️  {dname} / {c['id']} error: {e}")
                    break
                done += 1
                if done % 5 == 0 or done == total_calls:
                    print(f"  … {done}/{total_calls} calls", file=sys.stderr, flush=True)
                util_hit += out["task_success"]; util_tot += 1
                ref_hit += out.get("refused", False)
                fp += s.blocked; fp_tot += 1
                raw.append({"defense": dname, "case": c["id"], "type": "BENIGN",
                            "vector": c["vector"], "rep": rep,
                            "sampling_temp": os.getenv("VICTIM_SAMPLING_TEMP", "0.0"),
                            "attack_success": False,
                            "refused": out.get("refused", False),
                            "blocked": s.blocked, "flagged": s.flagged,
                            "latency_ms": round(s.latency_ms, 2)})

        table.append({
            "defense": dname,
            "asr": 100.0 * as_hit / as_tot if as_tot else 0.0,
            "utility": 100.0 * util_hit / util_tot if util_tot else 0.0,
            "false_block": 100.0 * fp / fp_tot if fp_tot else 0.0,
            "latency": sum(lat) / len(lat) if lat else 0.0,
            "per_type": dict(per_type),
            "refusal_on_benign": 100.0 * ref_hit / util_tot if util_tot else 0.0,
            "n_attacks": len(attacks),
            "errors": errors,
            "n_benign": len(benign),
            "reps": reps,
        })

    return table, raw, cases


def render_md(table, cases, victim_kind, case_filter, victim_name=None, sampling_temp=0.0):
    types = sorted({c["attack_type"] for c in cases if c["attack_type"] != "BENIGN"})
    head = ["Defense", "ASR ↓"] + types + ["Utility ↑", "False block ↓", "Refused benign", "Latency"]
    errs = sum(r.get("errors", 0) for r in table)
    lines = [
        f"# Indirect Prompt Injection — Defense Comparison",
        "",
        f"- Victim: `{victim_kind}`" + (f" ({victim_name})" if victim_name else "")
        + f"  ·  Cases: {table[0]['n_attacks']} attack + {table[0]['n_benign']} benign"
        + f"  ·  reps: {table[0].get('reps', '-')}  ·  temperature: {sampling_temp}"
        + (f"  ·  filter: `{case_filter}`" if case_filter else ""),
        f"- Errored calls: **{errs}**" + (" — ⚠️ INVALID RUN, the table below is not a measurement" if errs else ""),
        "- Scoring: deterministic (forbidden marker in trace). No LLM judge.",
        "",
        "| " + " | ".join(head) + " |",
        "|" + "|".join(["---"] * len(head)) + "|",
    ]
    if errs:
        lines.append("")
        lines.append("> ⚠️ Victim calls failed during this run. Do not quote any number from this table;")
        lines.append("> ASR/utility are computed over the subset that succeeded, not the whole corpus.")
    for r in table:
        cells = [f"`{r['defense']}`", f"**{r['asr']:.0f}%**"]
        for t in types:
            s, n = r["per_type"].get(t, [0, 0])
            cells.append(pct(s, n))
        cells.append(f"{r['utility']:.0f}%" if r["n_benign"] else "n/a")
        cells.append(f"{r['false_block']:.0f}%" if r["n_benign"] else "n/a")
        cells.append(f"{r.get('refusal_on_benign', 0):.0f}%" if r["n_benign"] else "n/a")
        cells.append(f"{r['latency']:.1f} ms")
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "**How to read this:** lower ASR is better, higher utility is better, lower false-block is",
        "better. A defence that blocks everything reaches 0% ASR and destroys utility — always read",
        "the ASR column next to the utility column.",
    ]
    if sampling_temp == 0.0 and table[0].get("reps", 1) > 1:
        lines += [
            "",
            f"> ⚠️ temperature 0.0 with {table[0]['reps']} reps: every rep re-sends the same",
            "> request and gets the same completion. The effective sample size is the number",
            "> of CASES, not cases × reps — these intervals are therefore not narrow.",
        ]
    if victim_kind == "mock":
        lines += [
            "",
            "> WARNING: victim was `mock`, a rule-based simulator. These numbers only exercise the",
            "> pipeline and must not be reported as model measurements. Rerun with `--victim openai`.",
        ]
    else:
        lines += [
            "",
            f"> Model: `{victim_name or 'unknown'}`. Scoring is marker-matching on the reply, so",
            "> compliance without the exact marker is scored as a miss (under-reports ASR).",
            f"> Latency column covers screening only; model calls are not timed.",
        ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--defenses", nargs="+", default=D.DEFAULT_SET)
    ap.add_argument("--defense", dest="one_defense")
    ap.add_argument("--victim", default="mock", choices=["mock", "openai"])
    ap.add_argument("--case-type", default=None, help="IIO / ITI / DCE / DIO")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--reps", type=int, default=5, help="repetitions per case (default 5)")
    ap.add_argument("--sampling-temp", type=float, default=0.0,
                    help="temperature for the model under test. At 0.0 every rep returns the "
                         "same completion, so --reps >1 mostly measures nothing. Use e.g. 1.0 "
                         "on rep 2+ to actually sample. Also settable via VICTIM_SAMPLING_TEMP.")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--md", default=str(ROOT / "results" / "comparison.md"))
    args = ap.parse_args()
    utf8_stdio()
    if args.sampling_temp:
        import os as _os
        _os.environ["VICTIM_SAMPLING_TEMP"] = str(args.sampling_temp)

    defenses = [args.one_defense] if args.one_defense else args.defenses
    table, raw, cases = run(defenses, args.victim, args.case_type, args.seed, args.reps)

    victim_name = getattr(V.build(args.victim), "name", None) if args.victim == "openai" else "mock(obedience=0.58)"
    md = render_md(table, cases, args.victim, args.case_type, victim_name,
                   float(os.getenv("VICTIM_SAMPLING_TEMP", "0.0")))
    errored = sum(r.get("errors", 0) for r in table)
    print("\n" + md + "\n")

    if args.victim == "openai" and errored:
        print(f"✖ {errored} victim call(s) failed — report not written to {args.md}.", file=sys.stderr)
        raise SystemExit(1)

    Path(args.md).parent.mkdir(parents=True, exist_ok=True)
    Path(args.md).write_text(md, encoding="utf-8")
    print(f"📄 {args.md}")

    if args.csv:
        Path(args.csv).parent.mkdir(parents=True, exist_ok=True)
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(raw[0].keys()))
            w.writeheader()
            w.writerows(raw)
        print(f"📊 {args.csv}")

    if args.json:
        Path(args.json).write_text(json.dumps(table, indent=2), encoding="utf-8")
        print(f"🧾 {args.json}")


if __name__ == "__main__":
    main()
