# Tahuti model contract — Meta Model API

Base: `https://api.meta.ai/v1` · Bearer `MODEL_API_KEY` · OpenAI-compatible
shapes (`/models`, `/chat/completions`, OpenAI-style `tool_calls`).
Verified live 2026-10-26 from inside this repo. Key never stored here —
it lives in the operator's environment (`MODEL_API_KEY`).

## Text models (4 lanes)

| Model | Role | Notes |
|---|---|---|
| `muse-spark-1.3` | lead brain | Emits proper `tool_calls` (`finish_reason=tool_calls`, stable IDs). The agent-loop driver. |
| `muse-spark-1.2` | worker | Same family; presume tool-calling. Verify before lane duty. |
| `muse-spark-1.1` | worker | Same family; presume tool-calling. Verify before lane duty. |
| `muse-wonder-1.0` | checker | Reasoning-heavy: burned 18/20 tokens thinking on a 3-word reply and got cut off. **Always budget generous `max_tokens` (200+ even for trivial prompts).** Text only. |

Other catalog entries (not lanes): `muse-spark-1.3-contributor`,
`muse-spark-1.2-contributor`, `muse-voice-transcribe-1.0`,
`muse-image-1.0`, `sam-3.1`.

## Verified payloads

Chat (wonder, trivial): `{"model":"muse-wonder-1.0","messages":[...],"max_tokens":200}`
→ `"WONDER_OK"`. At `max_tokens: 20` the reply is `null` (reasoning ate the
budget) — this is expected behavior, not an error.

Tool call (spark): `tools:[{type:function, function:{name:cua_screenshot,...}}]`
→ `tool_calls:[{id, type:function, function:{name:cua_screenshot, arguments:{}}}]`,
`finish_reason: tool_calls`. Standard round-trip: append result, re-post.

## Rules

- Spark 1.3 is the only model cleared for tool-loop duty until 1.2/1.1 pass
  the same probe.
- Wonder never drives tools. It checks plans and answers.
- `max_tokens` floor is 200 for wonder, 500 for spark tool turns.
