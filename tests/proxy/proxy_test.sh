#!/usr/bin/env bash
# End to end test: players join a Paper backend through Velocity with modern
# forwarding, and the common mistakes fail the way the skill says they do.
#
# Usage: proxy_test.sh WORK_DIR      (needs java 25, python3 and internet)
# The EULA is accepted here only because this is an automated test server.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mkdir -p "$1" && cd "$1" && pwd)"
SETUP="$ROOT/skills/paper-server-setup/scripts"
CHECK="$ROOT/skills/velocity-proxy-setup/scripts/check_forwarding.py"
CLIENT="$ROOT/tests/proxy/mc_login.py"
CONF="$ROOT/tests/proxy/configure.py"
P="$WORK/proxy"
B="$WORK/lobby"
mkdir -p "$P" "$B"

[ -f "$P/proxy.jar" ] || python3 "$SETUP/download_server.py" --project velocity --dest "$P"
[ -f "$B/server.jar" ] || python3 "$SETUP/download_server.py" --dest "$B"
cp "$SETUP/start.sh" "$P/"
cp "$SETUP/start.sh" "$B/"
echo "eula=true" > "$B/eula.txt"

lines() { wc -l < "$1" 2>/dev/null || echo 0; }
wait_for() { # FILE REGEX SECONDS [FROM_LINE]
  local file=$1 re=$2 secs=$3 from=${4:-0} i
  for ((i = 0; i < secs * 2; i++)); do
    if tail -n +"$((from + 1))" "$file" 2>/dev/null | grep -cE "$re" >/dev/null; then return 0; fi
    sleep 0.5
  done
  echo "timeout waiting for /$re/ in $file" >&2
  tail -n 40 "$file" >&2 || true
  return 1
}

start_proxy() {
  rm -f "$P/.console" && mkfifo "$P/.console"
  : > "$P/console.out"
  (cd "$P" && MEMORY=512M ./start.sh < .console >> console.out 2>&1; echo "exit=$?" >> console.out) &
  exec 7>"$P/.console"
  wait_for "$P/console.out" 'Done \(' 120
}
stop_proxy() {
  echo "shutdown" >&7
  wait_for "$P/console.out" '^exit=' 60
  exec 7>&-
}
start_backend() {
  rm -f "$B/.console" && mkfifo "$B/.console"
  : > "$B/console.out"
  (cd "$B" && MEMORY=1G ./start.sh < .console >> console.out 2>&1; echo "exit=$?" >> console.out) &
  exec 8>"$B/.console"
  wait_for "$B/console.out" 'Done \([0-9.,]+s\)! For help' 240
}
stop_backend() {
  echo "stop" >&8
  wait_for "$B/console.out" '^exit=' 120
  exec 8>&-
}
join() { python3 "$CLIENT" --port "$1" --name "$2" | tee -a "$WORK/results.jsonl"; }
expect() { # JSON FIELD SUBSTRING
  python3 -c 'import json,sys; d=json.loads(sys.argv[1]); v=d[sys.argv[2]]; sys.exit(0 if sys.argv[3] in v else f"expected {sys.argv[3]!r} in {sys.argv[2]}, got {d}")' "$1" "$2" "$3"
}
check() { python3 "$CHECK" --proxy "$P" --backend "$B"; }

echo "== first start of both to create their config files"
start_proxy; stop_proxy
start_backend; stop_backend

echo "== 1. correct modern forwarding"
python3 "$CONF" proxy "$P"
python3 "$CONF" backend "$B" --secret-file "$P/forwarding.secret"
check
start_backend; start_proxy
n=$(lines "$B/console.out")
r=$(join 25565 Alex); expect "$r" result joined
wait_for "$B/console.out" 'Alex joined the game' 30 "$n"

echo "== 2. joining the backend directly is refused"
r=$(join 30066 Mallory); expect "$r" result disconnected; expect "$r" reason "connect with Velocity"

echo "== 3. wrong secret"
stop_backend
python3 "$CONF" backend "$B" --secret not-the-proxy-secret
if check; then echo "check_forwarding.py should have failed" >&2; exit 1; fi
start_backend
n=$(lines "$P/console.out")
r=$(join 25565 Steve); expect "$r" result disconnected
grep -q "Unable to verify player details" <<<"$r" || wait_for "$P/console.out" 'Unable to verify player details' 10 "$n"

echo "== 4. backend left in online-mode"
stop_backend
python3 "$CONF" backend "$B" --secret-file "$P/forwarding.secret" --online-mode true
if check; then echo "check_forwarding.py should have failed" >&2; exit 1; fi
start_backend
n=$(lines "$P/console.out")
r=$(join 25565 Herobrine); expect "$r" result disconnected; expect "$r" reason "Unable to connect you to lobby"
wait_for "$P/console.out" 'Backend server is online-mode!' 10 "$n"

stop_proxy; stop_backend
echo "proxy test passed"
