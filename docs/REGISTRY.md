# Tahuti and the shared connector registry

Tahuti does **not** keep its own connector registry.

Master AI and Tahuti are the same product — Master AI is the
engine/framework element, Tahuti is the avatar/interface element — and
both elements consume connector routes from the one shared registry:

**`~/projects/master-ai-registry`** (manifests in `registry/*.json`,
validator: `python3 registry.py list|validate|doctor` there).

Rules for anything in this repo that needs a connector route:

- Read the route's manifest from the shared registry. Routes Tahuti
  consumes are the ones whose `x-masterai.elements` list includes
  `"tahuti"` (today: google-workspace, telegram-bot, kling).
- Secrets are resolved **by name** from `~/.master_ai_keys` at runtime
  and held in memory only. Never write a secret value into this repo,
  the registry, or any doc.
- A route Tahuti needs that is not in the shared registry yet enters
  the shared registry as `planned` (with `secret_slots` for keys that
  do not exist yet) and goes `live` only on Lijah's word, after the
  route is proven. Do not create a Tahuti-side registry, allowlist, or
  key store — there is one registry and one vault for the whole product.
