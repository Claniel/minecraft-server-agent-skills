#!/usr/bin/env python3
"""Get the exact vanilla data files for a Minecraft Java version.

The vanilla server jar contains every built-in loot table, predicate, tag,
recipe, advancement and worldgen file. They are the best reference for the
JSON format of that exact version, better than any wiki page.

Usage:
  vanilla_data.py 26.3 --info                     pack formats and Java version
  vanilla_data.py 26.3 --out vanilla-26.3         extract data/minecraft/...
  vanilla_data.py 26.3 --out v --only loot_table/chests
  vanilla_data.py latest --info

Downloads come from Mojang's official version manifest. The jar is checked
against the published SHA-1 and kept in a cache folder (default: .vanilla-cache).
Only the Python standard library is needed.
"""
import argparse
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
UA = "minecraft-server-agent-skills/1.0 (+https://github.com/Claniel/minecraft-server-agent-skills)"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as resp:
        return resp.read()


def server_jar(version, cache):
    manifest = json.loads(fetch(MANIFEST))
    if version in ("latest", "release"):
        version = manifest["latest"]["release"]
    elif version == "snapshot":
        version = manifest["latest"]["snapshot"]
    entry = next((v for v in manifest["versions"] if v["id"] == version), None)
    if not entry:
        raise SystemExit(f"error: unknown version {version}")
    meta = json.loads(fetch(entry["url"]))
    server = meta["downloads"].get("server")
    if not server:
        raise SystemExit(f"error: {version} has no server jar")
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, f"server-{version}.jar")
    if not os.path.isfile(path) or hashlib.sha1(open(path, "rb").read()).hexdigest() != server["sha1"]:
        data = fetch(server["url"])
        if hashlib.sha1(data).hexdigest() != server["sha1"]:
            raise SystemExit("error: SHA-1 mismatch on the downloaded jar")
        with open(path, "wb") as fh:
            fh.write(data)
    return version, meta, path


def inner_jar(path, version):
    """Since 1.18 the server jar is a bundler with the real jar inside META-INF/versions."""
    outer = zipfile.ZipFile(path)
    name = f"META-INF/versions/{version}/server-{version}.jar"
    if name in outer.namelist():
        return outer, zipfile.ZipFile(io.BytesIO(outer.read(name)))
    return outer, outer


def main(argv=None):
    ap = argparse.ArgumentParser(description="Get vanilla data files for a Minecraft version.")
    ap.add_argument("version", help="for example 26.3, 1.21.11 or latest")
    ap.add_argument("--out", help="folder to extract data/minecraft into")
    ap.add_argument("--only", default="", help="only this part, for example loot_table/chests or tags/item")
    ap.add_argument("--info", action="store_true", help="print pack formats and Java version")
    ap.add_argument("--cache", default=".vanilla-cache")
    args = ap.parse_args(argv)
    version, meta, path = server_jar(args.version, args.cache)
    outer, inner = inner_jar(path, version)
    info = json.loads(outer.read("version.json"))
    pv = info.get("pack_version", {})
    data_fmt = (f"{pv['data_major']}.{pv.get('data_minor', 0)}" if "data_major" in pv else str(pv.get("data")))
    res_fmt = (f"{pv['resource_major']}.{pv.get('resource_minor', 0)}" if "resource_major" in pv else str(pv.get("resource")))
    if args.info or not args.out:
        print(f"Minecraft {version}")
        print(f"  data pack format:     {data_fmt}")
        print(f"  resource pack format: {res_fmt}")
        print(f"  Java:                 {meta.get('javaVersion', {}).get('majorVersion')}")
    if args.out:
        prefix = "data/minecraft/" + args.only.strip("/")
        count = 0
        for name in inner.namelist():
            if name.startswith(prefix) and not name.endswith("/"):
                dest = os.path.join(args.out, *name.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "wb") as fh:
                    fh.write(inner.read(name))
                count += 1
        print(f"extracted {count} files from {prefix} into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
