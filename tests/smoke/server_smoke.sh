#!/usr/bin/env bash
# Smoke test: start a server with start.sh, wait for "Done", run console
# commands, check the log for expected answers, then stop it cleanly.
#
# usage: server_smoke.sh SERVER_DIR CHECKS_FILE [TIMEOUT_SECONDS]
#
# CHECKS_FILE has one check per line: COMMAND<TAB>REGEX
# The REGEX must show up in the console output after COMMAND is sent.
# Lines starting with # are ignored. "stop" is always sent at the end.
set -euo pipefail

DIR="$(cd "$1" && pwd)"
CHECKS="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
TIMEOUT="${3:-300}"
FIFO="$DIR/.console"
OUT="$DIR/console.out"

rm -f "$FIFO" "$OUT"
mkfifo "$FIFO"
# Keep the fifo open for writing so the server never sees end of input.
exec 3<>"$FIFO"

( "$DIR/start.sh" <"$FIFO" >"$OUT" 2>&1; echo "exit=$?" >>"$OUT" ) &
PID=$!

wait_for() { # wait_for REGEX SECONDS [FROM_LINE]
  local i=0 from="${3:-0}"
  while [ "$i" -lt "$2" ]; do
    if tail -n +"$((from + 1))" "$OUT" 2>/dev/null | grep -cE "$1" >/dev/null; then return 0; fi
    if grep -q '^exit=' "$OUT" 2>/dev/null; then
      echo "server exited early"; tail -n 60 "$OUT"; return 1
    fi
    sleep 1; i=$((i + 1))
  done
  echo "timed out waiting for: $1"; tail -n 60 "$OUT"; return 1
}

wait_for 'Done \([0-9.,]+s\)! For help, type "help"' "$TIMEOUT"
echo "server is up: $(grep -oE 'Done \([0-9.,]+s\)' "$OUT")"

failed=0
while IFS=$'\t' read -r cmd regex; do
  [ -z "$cmd" ] && continue
  case "$cmd" in \#*) continue;; esac
  echo "> $cmd"
  start_line="$(wc -l <"$OUT")"
  printf '%s\n' "$cmd" >&3
  if wait_for "$regex" 60 "$start_line" >/dev/null; then
    echo "  ok: /$regex/"
  else
    echo "  FAILED: no /$regex/ after '$cmd'"; failed=1
  fi
done <"$CHECKS"

echo "> stop"
printf 'stop\n' >&3
wait_for '^exit=' 120 >/dev/null || { kill "$PID" 2>/dev/null || true; failed=1; }
wait "$PID" || true
exec 3>&-
rm -f "$FIFO"

if ! grep -q '^exit=0' "$OUT"; then
  echo "server did not exit cleanly: $(grep '^exit=' "$OUT")"; failed=1
fi
grep -qE 'Saving (chunks|worlds)|ThreadedAnvilChunkStorage|All dimensions are saved' "$OUT" \
  && echo "worlds saved on stop" || { echo "no save message on stop"; failed=1; }
exit "$failed"
