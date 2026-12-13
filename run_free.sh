#!/usr/bin/env bash
# Free run: local open-weight model over Ollama. No API key, no cost.
#
#   ./run_free.sh                      # qwen2.5:7b-instruct
#   MODEL=llama3.1:8b ./run_free.sh    # any pulled model
#
# Writes results/<model>.md and results/<model>.csv. Refuses to write a report
# if any victim call failed — a partial table is not a measurement.
set -euo pipefail
cd "$(dirname "$0")"

MODEL="${MODEL:-qwen2.5:7b-instruct}"
REPS="${REPS:-3}"
BASE="${VICTIM_BASE_URL:-http://localhost:11434/v1}"
SLUG="$(printf '%s' "$MODEL" | tr -c 'A-Za-z0-9._-' '-')"

if ! command -v ollama >/dev/null 2>&1; then
  cat >&2 <<EOF
✖ ollama not found. Free route needs a local OpenAI-compatible server:

  curl -fsSL https://ollama.com/install.sh | sh    # or: brew install ollama
  ollama pull $MODEL

Then rerun. (Hosted APIs are NOT free and need a key.)
EOF
  exit 1
fi

if ! curl -sf -m 5 "${BASE%/}/models" >/dev/null; then
  echo "▶ ollama installed but not serving at $BASE — starting it" >&2
  (ollama serve >/dev/null 2>&1 &) || true
  for _ in $(seq 1 30); do
    curl -sf -m 2 "${BASE%/}/models" >/dev/null && break
    sleep 1
  done
fi

if ! ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep -qx "$MODEL"; then
  echo "▶ pulling $MODEL (~4.7 GB, one time)" >&2
  ollama pull "$MODEL"
fi

# Pick an interpreter that can actually import the deps.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
fi
if ! "$PY" -c "import httpx" 2>/dev/null; then
  echo "✖ $PY cannot import httpx." >&2
  echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

echo "▶ free run: $MODEL · 4 defences · $REPS reps · cost \$0"
export VICTIM_BASE_URL="$BASE" VICTIM_MODEL="$MODEL" VICTIM_API_KEY=ollama

exec "$PY" harness.py \
  --victim openai \
  --defenses none keyword_filter spotlight monitor_heuristic \
  --reps "$REPS" \
  --csv "results/run_${SLUG}.csv" \
  --json "results/run_${SLUG}.json" \
  --md "results/${SLUG}.md"
