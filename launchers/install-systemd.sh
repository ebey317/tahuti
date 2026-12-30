#!/bin/sh
# Write the Tahuti voice-agent systemd --user unit. Does NOT enable or start it.
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO=$(dirname -- "$HERE")
OUT=${TAHUTI_LAUNCHER_OUT:-$HOME/.config/systemd/user}
PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}" \
  "${PYTHON:-python3}" -m tahuti.launchers --os linux --out "$OUT"
echo "Wrote $OUT/tahuti-voice.service. Not enabled or started — that is your call."
