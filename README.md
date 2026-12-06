# aissseuro

Indirect prompt injection defence benchmarking.

**Status:** initial scaffold — the harness itself lands in the first pull request.

Measurements here are built around one rule: an attack-success rate is only meaningful next to a
paired benign control, because a defence that blocks everything reports 0% ASR and destroys
usefulness. Scoring is deterministic rather than LLM-judged, so the scorer cannot be the thing that
gets injected.

The harness covers constructions, web pages, emails, rules files, MCP tool descriptions and legal
documents, and compares baseline filters against [EuroSafeGuard](https://github.com/EuroSafeAI/EuroSafeGuard)
and [PromptGuard 2](https://github.com/meta-llama/PurpleLlama).

Model context: [AgentDojo](https://arxiv.org/abs/2406.13352) · [InjecAgent](https://arxiv.org/abs/2403.02691) ·
[AI Agents May Always Fall for Prompt Injections](https://arxiv.org/abs/2605.17634)
