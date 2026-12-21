#!/usr/bin/env bash
# Live backup and restore test against a real server over RCON.
# Usage: backup_test.sh SERVER_DIR   (server.jar, server-meta.json, start.sh, accepted eula.txt)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
D="$(cd "$1" && pwd)"
BK="$ROOT/skills/world-backup-restore/scripts/backup.py"
RC="$ROOT/skills/world-backup-restore/scripts/rcon.py"
DEST="$(mkdir -p "$D/../backups" && cd "$D/../backups" && pwd)"
export RCON_PASSWORD="ci-$(date +%s)-rcon-test-password"

touch "$D/server.properties"
setprop() { if grep -q "^$1=" "$D/server.properties"; then sed -i "s/^$1=.*/$1=$2/" "$D/server.properties"; else echo "$1=$2" >> "$D/server.properties"; fi; }
setprop enable-rcon true
setprop rcon.port 25575
setprop rcon.password "$RCON_PASSWORD"

wait_for() { local i; for ((i = 0; i < $2 * 2; i++)); do tail -n +"$(($3 + 1))" "$D/console.out" | grep -cE "$1" >/dev/null && return 0; sleep 0.5; done
  echo "timeout waiting for /$1/" >&2; tail -n 30 "$D/console.out" >&2; return 1; }
start() {
  rm -f "$D/.console" && mkfifo "$D/.console" && : > "$D/console.out"
  (cd "$D" && MEMORY=1G ./start.sh < .console >> console.out 2>&1; echo "exit=$?" >> console.out) &
  exec 9>"$D/.console"
  wait_for 'Done \([0-9.,]+s\)! For help' 240 0
  wait_for 'RCON running on' 30 0
}
stop() { echo stop >&9; wait_for '^exit=0' 120 0; exec 9>&-; }

start
python3 "$RC" --server-dir "$D" "list" | tee /dev/stderr | grep -c "players online" >/dev/null
out=$(python3 "$BK" backup --server-dir "$D" --dest "$DEST" --keep 3)
echo "$out"
grep -q "Saved the game" <<<"$out"
grep -q "autosave back on" <<<"$out"
archive=$(python3 "$BK" list --dest "$DEST" | tail -n 1 | cut -d' ' -f1)
python3 "$BK" verify "$DEST/$archive"
listing=$(tar -tzf "$DEST/$archive")
grep -E '/region/r\.-?[0-9]+\.-?[0-9]+\.mca$' <<<"$listing" | sed -n '1,3p'
grep -qE '(^|/)region/r\.-?[0-9]+\.-?[0-9]+\.mca$' <<<"$listing"
if python3 "$BK" restore "$DEST/$archive" --server-dir "$D" 2>/dev/null; then
  echo "restore must refuse while the server runs" >&2; exit 1
fi
stop
level=$(grep '^level-name=' "$D/server.properties" | cut -d= -f2); level=${level:-world}
python3 "$BK" restore "$DEST/$archive" --server-dir "$D" --only "$level"
ls -d "$D/$level".before-restore-* >/dev/null
start
stop
echo "backup test passed"
