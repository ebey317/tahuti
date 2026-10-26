# Tahuti model contract — Meta Model API

Base: `https://api.meta.ai/v1` · Bearer `MODEL_API_KEY` · OpenAI-compatible
shapes (`/models`, `/chat/completions`, OpenAI-style `tool_calls`).
Verified live 2026-10-26 from inside this repo. Key never stored here —
it lives in the operator's environment (`MODEL_API_KEY`).

## Library (GET /v1/models — 9 entries, full record)

The endpoint returns no capability fields — each entry is only
`{id, object: model, created: 0, owned_by: meta}`. Everything below the
bare IDs was verified by live probe, not by the catalog.

| # | ID | Aspect (probed) | Lane |
|---|---|---|---|
| 1 | `muse-spark-1.3` | Newest Spark. Emits proper `tool_calls` with stable IDs, `finish_reason=tool_calls`. Confirms intent in words before calling. | lead brain |
| 2 | `muse-spark-1.2` | Same tool-call shape as 1.3, verified live. Chatty by nature ("Your screenshot is on the way") — `reasoning_effort: low` does NOT fix it (probed: 34 chars unset vs 46 low, tokens flat). Chattiness lives in voice, not budget; tame by lane assignment or system prompt, not the dial. | worker |
| 3 | `muse-spark-1.1` | Same tool-call shape as 1.3, verified live. Terse ("Got it — taking a screenshot now."). | worker |
| 4 | `muse-wonder-1.0` | Reasoning-heavy text model. No tool duty — checker/planner only. | checker |
| 5 | `muse-spark-1.3-contributor` | Listed, not probed. Name suggests a contributor-tier 1.3 (quota/rate variant). | unassigned |
| 6 | `muse-spark-1.2-contributor` | Listed, not probed. Same guess as above. | unassigned |
| 7 | `muse-voice-transcribe-1.0` | PROBED 2026-10-26: no live endpoint. `POST /v1/audio/transcriptions`, `/v1/audio/transcribe`, `/v1/speech-to-text` all 404. Model listed, route missing. Groq Whisper stays as the STT step until Meta documents a route. | unassigned |
| 8 | `muse-image-1.0` | Listed, not probed. Image generation — out of scope for v1. | unassigned |
| 9 | `sam-3.1` | Listed, not probed. Segmentation — out of scope for v1. | unassigned |

## Reasoning effort

`reasoning_effort` (`low`/`medium`/`high`) is accepted on `/chat/completions`.
Trivial-prompt probe on wonder (`max_tokens: 300`):

- unset → 15 reasoning tokens
- low → 84
- medium → 153
- high → 13

No clean ladder on a 3-word reply — the counts bounce because there is
nothing to think about. **Policy: `reasoning_effort: medium` everywhere as
the default.** Recalibrate per lane against a REAL task prompt (multi-step
desktop goal), not a toy probe, before calling it final.

## Floors and rules

- `max_tokens` floor: 200 wonder, 500 spark tool turns. Wonder at 20 tokens
  returns `null` (reasoning ate the budget) — expected, not an error.
- Only 1.3/1.2/1.1 are cleared for tool-loop duty (all three probed).
- Wonder never drives tools. Contributor variants, transcribe, image, and
  SAM stay unassigned until probed with a purpose.
- Standard tool round-trip: post `tools:[...]` → `tool_calls` + IDs →
  append results → re-post.
