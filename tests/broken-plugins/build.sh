#!/usr/bin/env bash
# Build deliberately broken test plugins into OUT_DIR, compiled against the
# Paper API jars that a started server unpacked into SERVER_DIR/libraries.
# usage: build.sh SERVER_DIR OUT_DIR
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SERVER="$(cd "$1" && pwd)"
OUT="$(mkdir -p "$2" && cd "$2" && pwd)"
WORK="$(mktemp -d)"
CP="$(find "$SERVER/libraries" -name '*.jar' | tr '\n' ':')"

build() { # build NAME SRC_DIR PLUGIN_YML
  local dir="$WORK/$1"
  mkdir -p "$dir/classes"
  javac -nowarn -d "$dir/classes" -cp "$CP" $(find "$2" -name '*.java')
  cp "$3" "$dir/classes/plugin.yml"
  (cd "$dir/classes" && jar cf "$OUT/$1.jar" .)
}

build BrokenDemo "$HERE/brokendemo/src" "$HERE/brokendemo/plugin.yml"
build EnableFail "$HERE/enablefail/src" "$HERE/enablefail/plugin.yml"
build FoliaCheck "$HERE/foliacheck/src" "$HERE/foliacheck/plugin.yml"

# Plugins that never get past loading. They only need a plugin.yml.
yml_only() { # yml_only JAR_NAME <<< plugin.yml
  local dir="$WORK/yml-$1"
  mkdir -p "$dir"
  cat > "$dir/plugin.yml"
  (cd "$dir" && jar cf "$OUT/$1" plugin.yml)
}
yml_only NeedsVault-1.4.jar <<'YML'
name: NeedsVault
version: 1.4
main: demo.needs.NeedsVault
api-version: '1.21'
depend: [Vault]
YML
yml_only NoMainClass-0.9.jar <<'YML'
name: NoMainClass
version: 0.9
main: demo.nomain.DoesNotExist
api-version: '1.21'
YML
yml_only FutureApi-1.0.jar <<'YML'
name: FutureApi
version: 1.0
main: demo.future.FutureApi
api-version: '99.0'
YML
yml_only BadYaml-1.0.jar <<'YML'
name: BadYaml
version: 1.0
main: demo.bad.BadYaml
  commands: [this is: not valid
YML
cp "$OUT/NoMainClass-0.9.jar" "$OUT/NoMainClass-copy-0.9.jar"

# A plugin compiled for a Java version newer than the server runs on:
# compile normally, then bump the class file major version to 99.
dir="$WORK/future"
mkdir -p "$dir/classes"
javac -nowarn -d "$dir/classes" -cp "$CP" "$HERE/tinyclass/Tiny.java"
printf '\x00\x63' | dd of="$dir/classes/demo/future/Tiny.class" bs=1 seek=6 conv=notrunc status=none
printf 'name: FromTheFuture\nversion: 1.0\nmain: demo.future.Tiny\napi-version: "1.21"\n' > "$dir/classes/plugin.yml"
(cd "$dir/classes" && jar cf "$OUT/FromTheFuture-1.0.jar" .)

find "$WORK" -mindepth 1 -delete
rmdir "$WORK"
ls "$OUT"
