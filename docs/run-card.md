# Tahuti Run Card — first slice

`run_card.html` is the phone surface. It is deliberately small: a mic button,
a status line, and Approve/Decline. It is **not** a chat console and it never
sends a command.

## How it works

- The page listens to Sensei's `GET /events` (SSE) for a typed `open_surface`
  event. The event carries `surface`, `url`, `turn_id`, `action_id` and
  `session_id`; the card opens only that URL.
- The mic uses the browser Web Speech API. Saying "show me Common AI" posts a
  typed `surface: common-ai` request to `POST /api/open-surface` — no free-form
  command text is sent anywhere.
- Approve/Decline call `POST /skills/common-use-ai/decision` with the
  `session_id`, `turn_id` and `action_id` carried by the event. No approval is
  possible without those ids, so nothing is approved against the wrong turn.
- Server strings are rendered with `textContent`, never `innerHTML`.

## Demo

Serve the card from Sensei's static root (the file is copied to `~/scripts`),
open it at `http://<sensei-host>:8080/run_card.html`, enter the local API token
once, then say "show me Common AI". The card opens the web app on its Common AI
panel (`/?panel=common-ai`).

## Not enabled

Phone microphone access needs HTTPS. Tailscale serving is **not** set up here:
Lijah has not approved a tailnet-only `tailscale serve` yet. Until then this is
a same-machine / localhost demo.
