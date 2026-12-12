# How to use this, without memorising commands

> Windows only. On macOS/Linux use `./run_free.sh` and the python tools directly.

## What is in this repo, in one line each

| File | What it does |
|---|---|
| `menu.bat` | the front door — everything below, one keypress |
| `harness.py` | runs the attacks against a model and writes the table |
| `review.py` | explains a finished run in plain words |
| `analyze.py` | Wilson intervals + Fisher tests, per defence and per attack type |
| `audit.py` | prints the model's actual reply for every scored hit |
| `list_results.py` | shows what is already saved |
| `run.bat` | one-shot full run, no menu |
| `results/REAL-RUN-llama3.1-8b.md` | the first real measurement, with caveats |

Everything is behind a menu. Type one number.

```bat
menu.bat
```

```
  ============================================================
    aissseuro  -  prompt injection benchmark
    model: llama3.1:8b     reps: 5
  ============================================================

   -- run something -------------------------------------------
    1   Quick test          (1 defence,  1 rep   - 2 min)
    2   Full run, fast      (4 defences, 5 reps  - cached)
    3   Full run, real      (4 defences, 5 reps  - SLOW)
    4   Run on another model

   -- look at the result --------------------------------------
    5   Explain result in plain words     (review.py)
    6   Statistics + p-values            (analyze.py)
    7   Show the model's actual replies   (audit.py)
    8   Open the report file

   -- help ----------------------------------------------------
    9   What do these words mean?
    0   Exit
```

## The normal path

1. `menu.bat`
2. **1** — quick test. If this fails, nothing else matters.
3. **2** — full run, fast. Gives you a first table.
4. **5** — plain-language explanation. Read this before believing anything.
5. **7** — the model's actual replies. This is where you find out whether a
   "hit" was real or just the model quoting the attack back at itself.
6. **3** — only now, if you want numbers you can publish.

## The four results files

| File | What it is |
|---|---|
| `results\<model>-temp0.md` | the table. Human-readable. |
| `results\run_<model>-temp0.csv` | one row per call. Machines read this. |
| `results\.victim_cache\` | every reply, so reruns are free |
| `run.log` | the progress log |

Nothing overwrites across temperatures any more: a `temp0` run and a `temp1`
run have different file names.

## If you only remember one thing

**A high ASR can mean "no defence" or "the model refuses everything".**
Always read ASR next to utility, and check whether the refusals came from the
model or from the defence. Option 5 does that for you and says it in words.
