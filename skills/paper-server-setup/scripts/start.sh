#!/usr/bin/env bash
# Start a Paper, Purpur or Folia server (or a Velocity proxy) with sensible memory and JVM flags.
#
# Run it from the server folder (the one with server.jar). Settings come from
# environment variables, so the same script works by hand, in systemd and in Docker:
#
#   MEMORY=6G        heap size for both -Xms and -Xmx. "auto" (default) uses the
#                    RAM of the machine or container minus room for the OS.
#   JAR=server.jar   jar to run (default: the "jar" in server-meta.json, else server.jar)
#   JAVA=java        java binary to use
#   EXTRA_JVM_ARGS   extra flags added after the recommended ones
#   ACCEPT_EULA=true write eula=true for you. Only set this if you have read and
#                    agree to the Minecraft EULA: https://aka.ms/MinecraftEULA
#   RESTART=true     start again after a crash (leave off under systemd or Docker,
#                    they restart the process themselves)
#
# server-meta.json is written by download_server.py and holds the minimum Java
# version and the JVM flags the PaperMC API recommends for that exact version.
set -euo pipefail

cd "$(dirname "$0")"

META=server-meta.json
JAVA="${JAVA:-java}"
MEMORY="${MEMORY:-auto}"
RESTART="${RESTART:-false}"

meta_get() {
  # meta_get KEY -> prints the value from server-meta.json (lists: one item per line).
  # Plain awk, so it also works in slim images without Python. It relies on the
  # one-value-per-line layout that download_server.py writes.
  [ -f "$META" ] || return 0
  awk -v key="\"$1\":" '
    !inlist && index($0, key) == 0 { next }
    !inlist {
      sub(/^[^:]*:[ \t]*/, "")
      if ($0 ~ /^\[[ \t]*\]/ || $0 ~ /^null/) exit
      if ($0 ~ /^\[/) { inlist = 1; next }
      gsub(/^"|",?[ \t]*$|,[ \t]*$/, ""); print; exit
    }
    /^[ \t]*\]/ { exit }
    { gsub(/^[ \t]*"|",?[ \t]*$/, ""); print }
  ' "$META"
}

PROJECT="$(meta_get project)"
JAR="${JAR:-$(meta_get jar)}"
JAR="${JAR:-server.jar}"
if [ ! -f "$JAR" ]; then
  echo "error: $JAR not found in $(pwd). Run download_server.py first." >&2
  exit 1
fi

# Java version check: a too old Java is the most common reason a fresh server will not start.
if ! command -v "$JAVA" >/dev/null 2>&1; then
  echo "error: '$JAVA' not found. Install a JDK (for example Eclipse Temurin) first." >&2
  exit 1
fi
JAVA_MAJOR="$("$JAVA" -version 2>&1 | sed -n 's/.*version "\([0-9]*\).*/\1/p' | head -n1)"
NEED_JAVA="$(meta_get java_minimum)"
if [ -n "$NEED_JAVA" ] && [ -n "$JAVA_MAJOR" ] && [ "$JAVA_MAJOR" -lt "$NEED_JAVA" ]; then
  echo "error: this server needs Java $NEED_JAVA or newer, but '$JAVA' is Java $JAVA_MAJOR." >&2
  exit 1
fi

# EULA: never accepted silently. (A Velocity proxy does not need eula.txt.)
if [ "$PROJECT" != "velocity" ] && ! grep -qs '^eula=true' eula.txt; then
  if [ "${ACCEPT_EULA:-false}" = "true" ]; then
    echo "eula=true" > eula.txt
    echo "ACCEPT_EULA=true was set, wrote eula=true to eula.txt"
  else
    echo "You must accept the Minecraft EULA (https://aka.ms/MinecraftEULA) before the server starts." >&2
    echo "Read it, then put eula=true in eula.txt or run with ACCEPT_EULA=true." >&2
    exit 1
  fi
fi

# Memory sizing. Heap = available RAM minus room for the JVM itself and the OS.
total_mb() {
  local mem_kb limit
  mem_kb="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || true)"
  local mb=$(( ${mem_kb:-0} / 1024 ))
  # Inside a container the cgroup limit is the real ceiling.
  for f in /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory/memory.limit_in_bytes; do
    if [ -r "$f" ]; then
      limit="$(cat "$f")"
      if [ "$limit" != "max" ] && [ "$limit" -lt 9000000000000000000 ] 2>/dev/null; then
        local lmb=$(( limit / 1024 / 1024 ))
        if [ "$mb" -eq 0 ] || [ "$lmb" -lt "$mb" ]; then mb=$lmb; fi
      fi
    fi
  done
  if [ "$mb" -eq 0 ] && command -v sysctl >/dev/null 2>&1; then
    mb=$(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1024 / 1024 ))  # macOS
  fi
  echo "$mb"
}

if [ "$MEMORY" = "auto" ] && [ "$PROJECT" = "velocity" ]; then
  MEMORY=1G   # Velocity docs: about 512 MB per 500 players plus headroom
elif [ "$MEMORY" = "auto" ]; then
  TOTAL="$(total_mb)"
  if [ "$TOTAL" -le 0 ]; then
    HEAP_MB=4096
  elif [ "$TOTAL" -le 4096 ]; then
    HEAP_MB=$(( TOTAL * 3 / 4 ))          # small box: keep a quarter for the OS
  else
    HEAP_MB=$(( TOTAL - 1536 ))           # PaperMC advice: leave 1000 to 1500 MB
  fi
  [ "$HEAP_MB" -gt 16384 ] && HEAP_MB=16384  # more rarely helps, GC pauses grow
  [ "$HEAP_MB" -lt 1024 ] && HEAP_MB=1024
  MEMORY="${HEAP_MB}M"
  echo "MEMORY=auto: ${TOTAL} MB available, using ${MEMORY} heap"
fi

# Flags: the list the PaperMC API recommends for this version, else a safe G1 default.
FLAGS=()
while IFS= read -r flag; do
  [ -n "$flag" ] && FLAGS+=("$flag")
done < <(meta_get jvm_flags)
if [ "${#FLAGS[@]}" -eq 0 ] && [ "$PROJECT" = "velocity" ]; then
  # Flags from the Velocity docs (docs.papermc.io/velocity/tuning)
  FLAGS=(-XX:+UseG1GC -XX:G1HeapRegionSize=4M -XX:+UnlockExperimentalVMOptions
         -XX:+ParallelRefProcEnabled -XX:+AlwaysPreTouch -XX:MaxInlineLevel=15)
elif [ "${#FLAGS[@]}" -eq 0 ]; then
  FLAGS=(-XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200
         -XX:+UnlockExperimentalVMOptions -XX:+DisableExplicitGC -XX:+AlwaysPreTouch
         -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M
         -XX:G1ReservePercent=20 -XX:G1HeapWastePercent=5 -XX:G1MixedGCCountTarget=4
         -XX:InitiatingHeapOccupancyPercent=15 -XX:G1MixedGCLiveThresholdPercent=90
         -XX:G1RSetUpdatingPauseTimePercent=5 -XX:SurvivorRatio=32 -XX:+PerfDisableSharedMem
         -XX:MaxTenuringThreshold=1)
fi
# shellcheck disable=SC2206
EXTRA=(${EXTRA_JVM_ARGS:-})

CMD=("$JAVA" "-Xms$MEMORY" "-Xmx$MEMORY" "${FLAGS[@]}" ${EXTRA[@]+"${EXTRA[@]}"} -jar "$JAR")
[ "$PROJECT" = "velocity" ] || CMD+=(--nogui)

if [ "$RESTART" = "true" ]; then
  while true; do
    "${CMD[@]}" && break
    echo "server exited with an error, restarting in 10 seconds (Ctrl+C to stop)"
    sleep 10
  done
else
  exec "${CMD[@]}"
fi
