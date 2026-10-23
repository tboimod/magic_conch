#!/bin/sh
# Queue console commands for Magic Conch to run in game, without typing in the console.
# The mod reads them from its save file every 10 updates during a run, executes
# them in order and removes them. Results go to the console and log.txt.
#
#   tools/queue.sh 'luamod !magic_conch_3540206030'   # reload after Lua edits
#   tools/queue.sh 'mc hud'                            # then queue the check
#   tools/queue.sh --slot 2 'mc predict 5'
#
# Queue a reload on its own and wait a moment before queueing commands for the
# reloaded code.
set -eu

SLOT=1
if [ "${1:-}" = "--slot" ]; then
  SLOT="${2:-}"
  shift 2 || true
fi
case "$SLOT" in
  1|2|3) ;;
  *) echo "--slot must be 1, 2 or 3" >&2; exit 1 ;;
esac
if [ $# -eq 0 ]; then
  echo "usage: $0 [--slot 1|2|3] 'command' ['command' ...]" >&2
  exit 1
fi

MOD_DIR="$(cd "$(dirname "$0")/.." && pwd)"
MOD_NAME="$(basename "$MOD_DIR")"
# Save data lives in <game>/data/<mod folder without the Workshop ID>/save<slot>.dat.
DATA_DIR="$(dirname "$(dirname "$MOD_DIR")")/data/${MOD_NAME%_[0-9]*}"
QUEUE_FILE="$DATA_DIR/save$SLOT.dat"
mkdir -p "$DATA_DIR"

for command in "$@"; do
  line="$(printf '%s' "$command" | tr -d '\r\n')"
  printf '\n__MCQ__CMD|%s\n' "$line" >> "$QUEUE_FILE"
  echo "queued: $line -> $QUEUE_FILE"
done
