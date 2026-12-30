#!/bin/sh
# Write the Tahuti voice-agent launchd agent. Does NOT load or enable it.
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO=$(dirname -- "$HERE")
OUT=${TAHUTI_LAUNCHER_OUT:-$HOME/Library/LaunchAgents}
PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}" \
  "${PYTHON:-python3}" -m tahuti.launchers --os macos --out "$OUT"
echo "Wrote $OUT/com.tahuti.voice.plist. Not loaded — that is your call."
