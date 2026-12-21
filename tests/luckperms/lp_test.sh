#!/usr/bin/env bash
# Run the LuckPerms starter setup on a real Paper server with a player online
# and check that LuckPerms accepted every command.
#
# Usage: lp_test.sh SERVER_DIR LUCKPERMS_JAR
# SERVER_DIR must contain server.jar (+ server-meta.json) and an accepted eula.txt.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
D="$(cd "$1" && pwd)"
STARTER="$ROOT/skills/luckperms-permissions/assets/starter-ranks.txt"
CLIENT="$ROOT/tests/proxy/mc_login.py"
mkdir -p "$D/plugins"
cp "$2" "$D/plugins/"
cp "$ROOT/skills/paper-server-setup/scripts/start.sh" "$D/"
touch "$D/server.properties"
for kv in online-mode=false white-list=false server-port=25565; do
  k=${kv%%=*}
  if grep -q "^$k=" "$D/server.properties"; then sed -i "s/^$k=.*/$kv/" "$D/server.properties"; else echo "$kv" >> "$D/server.properties"; fi
done

wait_for() { # REGEX SECONDS FROM_LINE
  local i
  for ((i = 0; i < $2 * 2; i++)); do
    tail -n +"$(($3 + 1))" "$D/console.out" | grep -cE "$1" >/dev/null && return 0
    sleep 0.5
  done
  echo "timeout waiting for /$1/" >&2; tail -n 30 "$D/console.out" >&2; return 1
}
send() { # COMMAND REGEX
  local n; n=$(wc -l < "$D/console.out")
  echo "$1" >&9
  wait_for "$2" 20 "$n" || { echo "command failed: $1" >&2; exit 1; }
}

rm -f "$D/.console" && mkfifo "$D/.console" && : > "$D/console.out"
(cd "$D" && MEMORY=1G ./start.sh < .console >> console.out 2>&1; echo "exit=$?" >> console.out) &
exec 9>"$D/.console"
wait_for 'Done \([0-9.,]+s\)! For help' 240 0
wait_for 'LuckPerms.*Successfully enabled|Enabling LuckPerms' 5 0

ok='\[LP\] .*(successfully created|now inherits|Set weight|had prefix|Set .* to true for|appended to track|already)'
grep -v '^#' "$STARTER" | grep . | while read -r cmd; do
  send "$cmd" "$ok"
done
echo "starter-ranks.txt: every command accepted"

# A player joins, gets a rank, and the permission resolves through inheritance.
python3 "$CLIENT" --name Builder --stay 25 > "$D/client.json" &
CPID=$!
wait_for 'Builder joined the game' 30 0
send "lp user Builder parent set moderator" '[Bb]uilder had their existing parent groups cleared, and now only inherits moderator'
send "lp user Builder permission check essentials.kick" 'Result: true'
send "lp user Builder permission check essentials.ban" 'Result: true'
send "lp user Builder permission check essentials.home" 'Result: true'
send "lp user Builder permission check minecraft.command.gamemode" 'Result: (undefined|false)'
send "lp user Builder info" 'Primary Group: moderator'
grep -i -A12 'User Info: Builder' "$D/console.out" | sed -n '1,14p' || true
# Which world context does a player in the Nether have on this version?
send "execute in minecraft:the_nether run tp Builder 0 100 0" 'Teleported'
sleep 2
send "lp user Builder info" 'Contexts: .*dimension-type=the_nether'
grep -i 'Contexts: .*the_nether' "$D/console.out" | tail -n 1 || true
send "lp user Builder promote staff" 'Promoting [Bb]uilder along track staff from moderator to admin'
send "lp user Builder permission check some.other.plugin.node" 'Result: true'
send "lp export ci-backup" 'Successfully exported'
send "lp verbose on" '\[LP\] .*[Vv]erbose'
send "lp verbose off" '\[LP\] .*[Vv]erbose'
send "lp tree" '\[LP\]'
send "lp import ci-backup" '\[LP\] .*(IMPORT|[Ii]mport)'
send "lp editor" '\[LP\] .*([Ee]ditor|https://)'
send "lp search essentials.kick" 'Found [0-9]+ entries'
sleep 3
grep -E '\[LP\] .*([Vv]erbose|IMPORT|[Ii]mport|[Ee]ditor|tree|Tree|https://)' "$D/console.out" | tail -n 20 || true
wait "$CPID" || true
cat "$D/client.json"
echo "stop" >&9
wait_for '^exit=0' 120 0
echo "luckperms test passed"
