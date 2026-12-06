#!/usr/bin/env bash
# One-command smoke test. Asli numbers ke liye --victim openai bhejo.
set -e
cd "$(dirname "$0")"
echo "▶ plumbing test (mock victim — numbers report me mat likho)"
python3 harness.py --defenses none keyword_filter spotlight monitor_heuristic \
  --csv results/run.csv --json results/run.json
