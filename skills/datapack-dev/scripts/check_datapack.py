#!/usr/bin/env python3
"""Lint a Minecraft Java data pack before you load it.

Checks pack.mcmeta (formats, overlays), folder names, JSON syntax, resource
names, function files, references between functions/tags/predicates/loot
tables, and the loot and predicate syntax era:
  * up to 26.2 (data format 107): "condition": "minecraft:..." and "functions": [...]
  * from 26.3 (data format 121): "type": "minecraft:..." and "modifier"
26.3 refuses old style predicates (the server will not start) and silently
ignores old "functions" and "conditions" keys in loot tables.

Usage:
  check_datapack.py PATH            folder or .zip
  check_datapack.py PATH --json
Exit code 1 when errors are found.
Only the Python standard library is needed.
"""
import argparse
import io
import json
import re
import sys
import zipfile
from pathlib import PurePosixPath

# data format -> release, read from version.json inside the official server jars
DATA_FORMATS = [
    (48, "1.21 to 1.21.1"), (57, "1.21.2 to 1.21.3"), (61, "1.21.4"), (71, "1.21.5"), (80, "1.21.6"),
    (81, "1.21.7 to 1.21.8"), (88, "1.21.9 to 1.21.10"), (94, "1.21.11"), (101, "26.1 to 26.1.2"),
    (107, "26.2"), (121, "26.3"), (129, "26.4 to 26.4.1"),
]
NEW_SYNTAX_FROM = 121  # 26.3
SINGULAR_FROM = 45  # 1.21 renamed folders to singular names
PLURAL_FOLDERS = {"functions": "function", "loot_tables": "loot_table", "predicates": "predicate",
                  "advancements": "advancement", "recipes": "recipe", "structures": "structure",
                  "item_modifiers": "item_modifier"}
PLURAL_TAGS = {"blocks": "block", "items": "item", "functions": "function", "entity_types": "entity_type",
               "fluids": "fluid", "game_events": "game_event"}
NAME_OK = re.compile(r"^[a-z0-9_.\-/]+$")
NAMESPACE_OK = re.compile(r"^[a-z0-9_.\-]+$")


# Root commands of vanilla Java Edition, from the official server's data generator
# report (reports/commands.json) for 1.21.11, 26.3 and 26.4.1. The four marked
# entries were added in 26.3.
VANILLA_COMMANDS = set("""
advancement attribute ban ban-ip banlist bossbar clear clone damage data datapack debug defaultgamemode
deop dialog difficulty effect enchant execute experience fetchprofile fill fillbiome forceload function
gamemode gamerule give help item jfr kick kill list locate loot me msg op pardon pardon-ip particle perf
place playsound publish random recipe reload return ride rotate save-all save-off save-on say schedule
scoreboard seed setblock setidletimeout setworldspawn spawnpoint spectate spreadplayers stop stopsound
stopwatch summon tag team teammsg teleport tell tellraw test tick time title tm tp transfer trigger
version w waypoint weather whitelist worldborder xp
""".split())
COMMANDS_26_3 = {"compute", "posteffect", "swing", "unpublish"}


def fmt_tuple(value):
    if isinstance(value, list) and value:
        return (int(value[0]), int(value[1]) if len(value) > 1 else 0)
    if isinstance(value, (int, float)):
        return (int(value), 0)
    return None


def release_for(fmt, last=False):
    """Release name for a data format. last=True gives the newest release of a range."""
    name = None
    for number, rel in DATA_FORMATS:
        if fmt >= number:
            name = rel
    if name is None:
        return "older than 1.21"
    parts = name.split(" to ")
    return parts[-1] if last else parts[0]


class Pack:
    def __init__(self, path):
        self.path = path
        self.files = {}
        if path.endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                names = [n for n in z.namelist() if not n.endswith("/")]
                prefix = ""
                if "pack.mcmeta" not in names:
                    tops = {n.split("/")[0] for n in names}
                    if len(tops) == 1 and f"{next(iter(tops))}/pack.mcmeta" in names:
                        prefix = next(iter(tops)) + "/"
                        self.nested_zip = True
                for n in names:
                    if n.startswith(prefix):
                        self.files[n[len(prefix):]] = z.read(n)
        else:
            from pathlib import Path
            root = Path(path)
            for p in root.rglob("*"):
                if p.is_file():
                    self.files[p.relative_to(root).as_posix()] = p.read_bytes()


def check(path):
    errors, warnings, info = [], [], []
    pack = Pack(path)
    if getattr(pack, "nested_zip", False):
        errors.append("The zip has an extra folder level. pack.mcmeta must be at the root of the zip, not inside a folder.")
    if "pack.mcmeta" not in pack.files:
        errors.append("pack.mcmeta is missing at the top of the pack.")
        return errors, warnings, info
    try:
        meta = json.loads(pack.files["pack.mcmeta"].decode("utf-8-sig"))
    except ValueError as exc:
        errors.append(f"pack.mcmeta is not valid JSON: {exc}")
        return errors, warnings, info
    p = meta.get("pack") if isinstance(meta, dict) else None
    if not isinstance(p, dict):
        errors.append('pack.mcmeta needs a "pack" object.')
        return errors, warnings, info
    if "description" not in p:
        errors.append('pack.mcmeta "pack" needs a "description".')
    lo, hi = fmt_tuple(p.get("min_format")), fmt_tuple(p.get("max_format"))
    legacy = p.get("pack_format")
    if lo is None and hi is None and legacy is None:
        errors.append('pack.mcmeta needs "min_format" and "max_format" (1.21.9 and newer) or "pack_format" (older).')
    if (lo is None) != (hi is None):
        errors.append('Use "min_format" and "max_format" together.')
    if lo and hi and lo > hi:
        errors.append(f"min_format {lo} is above max_format {hi}.")
    if lo is None and legacy is not None:
        lo = hi = (int(legacy), 0)
        if legacy >= 82:
            warnings.append("pack_format alone is the old style. For 1.21.9 and newer use min_format and max_format.")
    if lo and lo[0] < 82 and legacy is None:
        errors.append("min_format below 82 (1.21.9) also needs a pack_format field for older game versions.")
    if lo:
        info.append(f"Supports data format {lo[0]}.{lo[1]} to {hi[0]}.{hi[1]}: "
                    f"Minecraft {release_for(lo[0])} to {release_for(hi[0], last=True)}.")
        if hi[0] < DATA_FORMATS[-1][0]:
            warnings.append(f"max_format {hi[0]} is below the newest known format {DATA_FORMATS[-1][0]} "
                            f"({DATA_FORMATS[-1][1]}). Newer servers will mark the pack as made for an older version.")

    overlays = []
    for entry in (meta.get("overlays") or {}).get("entries", []):
        d = entry.get("directory")
        olo, ohi = fmt_tuple(entry.get("min_format")), fmt_tuple(entry.get("max_format"))
        if not d or not re.fullmatch(r"[a-z0-9_\-]+", d):
            errors.append(f"Overlay directory name {d!r} must use a-z, 0-9, _ and - only.")
            continue
        if olo is None or ohi is None:
            if "formats" in entry:
                warnings.append(f"Overlay {d} uses 'formats' (old style). Use min_format and max_format on 1.21.9+.")
                continue
            errors.append(f"Overlay {d} needs min_format and max_format.")
            continue
        if not any(f.startswith(d + "/data/") for f in pack.files):
            warnings.append(f"Overlay directory {d}/data/ is empty or missing.")
        overlays.append((d, olo, ohi))

    roots = [("", lo, hi)] + overlays
    names = {"function": set(), "predicate": set(), "loot_table": set(), "tags/function": set(), "tags/item": set(),
             "tags/block": set()}
    functions = {}
    jsons = {}
    for rel, raw in sorted(pack.files.items()):
        root = next((r for r in roots[1:] if rel.startswith(r[0] + "/")), roots[0])
        inner = rel[len(root[0]) + 1:] if root[0] else rel
        parts = PurePosixPath(inner).parts
        if len(parts) < 3 or parts[0] != "data":
            continue
        ns, kind = parts[1], parts[2]
        if not NAMESPACE_OK.match(ns):
            errors.append(f"{rel}: namespace '{ns}' must be lowercase a-z, 0-9, _, - or .")
        if kind in PLURAL_FOLDERS and (lo is None or lo[0] >= SINGULAR_FROM):
            errors.append(f"{rel}: folder '{kind}' was renamed to '{PLURAL_FOLDERS[kind]}' in 1.21. "
                          "The game ignores files in the old folder.")
            continue
        if kind == "tags" and len(parts) > 3 and parts[3] in PLURAL_TAGS:
            errors.append(f"{rel}: tag folder 'tags/{parts[3]}' is now 'tags/{PLURAL_TAGS[parts[3]]}' (1.21+).")
            continue
        sub = "/".join(parts[3:])
        if kind == "tags" and len(parts) > 4:
            kind_key = f"tags/{parts[3]}"
            sub = "/".join(parts[4:])
        else:
            kind_key = kind
        stem = re.sub(r"\.(json|mcfunction)$", "", sub)
        if not NAME_OK.match(stem):
            errors.append(f"{rel}: resource names must be lowercase a-z, 0-9, _, -, . and /.")
        rid = f"{ns}:{stem}"
        if kind_key in names:
            names[kind_key].add(rid)
        if rel.endswith(".json"):
            try:
                data = json.loads(raw.decode("utf-8-sig"))
            except (ValueError, UnicodeDecodeError) as exc:
                errors.append(f"{rel}: invalid JSON: {exc}")
                continue
            jsons[rel] = (kind_key, rid, data, root)
        elif rel.endswith(".mcfunction"):
            if kind != "function":
                warnings.append(f"{rel}: .mcfunction files belong in data/<namespace>/function/.")
            functions[rel] = (rid, raw.decode("utf-8", errors="replace"), root)
        elif kind not in ("structure",):
            warnings.append(f"{rel}: unexpected file type, the game will ignore it.")

    # functions
    for rel, (rid, text, root) in functions.items():
        lines = text.splitlines()
        for no, line in enumerate(lines, 1):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("/"):
                errors.append(f"{rel}:{no}: remove the leading '/' (not allowed in functions).")
            first = s.lstrip("/").split(" ", 1)[0]
            if not s.startswith("$") and first:
                if first in COMMANDS_26_3 and root[1] and root[1][0] < 121:
                    warnings.append(f"{rel}:{no}: '{first}' only exists from 26.3, but the pack also loads on older versions.")
                elif first not in VANILLA_COMMANDS and first not in COMMANDS_26_3:
                    errors.append(f"{rel}:{no}: unknown command '{first}'. Functions can only use vanilla commands, "
                                  "and one bad line makes the game skip the whole function.")
            if s.startswith("$") and "$(" not in s:
                warnings.append(f"{rel}:{no}: macro line starts with $ but has no $(variable).")
            if "$(" in s and not s.startswith("$"):
                errors.append(f"{rel}:{no}: uses $(variable) but the line does not start with $ (macro lines need it).")
            for ref in re.findall(r"\bfunction (#?[a-z0-9_.\-]+:[a-z0-9_./\-]+)", s):
                tag = ref.startswith("#")
                key = "tags/function" if tag else "function"
                target = ref.lstrip("#")
                if not target.startswith("minecraft:") and target not in names[key]:
                    errors.append(f"{rel}:{no}: calls {ref}, which is not in this pack.")
            for ref in re.findall(r"\bpredicate ([a-z0-9_.\-]+:[a-z0-9_./\-]+)", s):
                if not ref.startswith("minecraft:") and ref not in names["predicate"]:
                    errors.append(f"{rel}:{no}: uses predicate {ref}, which is not in this pack.")
            for ref in re.findall(r"\bloot ([a-z0-9_.\-]+:[a-z0-9_./\-]+)", s):
                if not ref.startswith("minecraft:") and ref not in names["loot_table"]:
                    errors.append(f"{rel}:{no}: uses loot table {ref}, which is not in this pack.")

    # tags, predicates, loot tables
    for rel, (kind_key, rid, data, root) in jsons.items():
        if kind_key.startswith("tags/"):
            if not isinstance(data, dict) or not isinstance(data.get("values"), list):
                errors.append(f"{rel}: a tag needs a \"values\" list.")
                continue
            if kind_key == "tags/function":
                for v in data["values"]:
                    ref = v.get("id") if isinstance(v, dict) else v
                    if isinstance(ref, str) and not ref.startswith("#") and not ref.startswith("minecraft:") \
                            and ref not in names["function"]:
                        errors.append(f"{rel}: lists function {ref}, which is not in this pack.")
        elif kind_key in ("predicate", "loot_table", "item_modifier"):
            rlo, rhi = root[1], root[2]
            if rlo is None:
                continue
            old, new = syntax_markers(data)
            if old and rhi[0] >= NEW_SYNTAX_FROM:
                what = "refuses old style predicates and will not start" if kind_key == "predicate" else \
                    "silently ignores old 'functions' and 'conditions'"
                errors.append(f"{rel}: uses the pre 26.3 syntax ({old}) but the pack (or overlay) covers format "
                              f"{rhi[0]}. 26.3 {what}. Use 'type' and 'modifier', and put the old file in an overlay "
                              f"for formats up to {NEW_SYNTAX_FROM - 1}.")
            if new and rlo[0] < NEW_SYNTAX_FROM:
                covered = any(o[1] <= rlo and o[2][0] >= NEW_SYNTAX_FROM - 1 and f"{o[0]}/{rel}" in pack.files
                              for o in overlays) if not root[0] else False
                if not covered:
                    errors.append(f"{rel}: uses the 26.3+ syntax ({new}) but the pack also covers format "
                                  f"{rlo[0]} (Minecraft {release_for(rlo[0])}). Add an overlay with the old syntax for "
                                  f"formats up to {NEW_SYNTAX_FROM - 1}, or raise min_format to {NEW_SYNTAX_FROM}.")
    for name, value in names.items():
        if value:
            info.append(f"{name}: {len(value)}")
    if not functions and not jsons:
        warnings.append("The pack has no data files under data/<namespace>/.")
    return errors, warnings, info


def syntax_markers(data):
    """Return (old_marker, new_marker) for a predicate or loot table, or None for each."""
    old = new = None
    if isinstance(data, list):
        return "a top level list of conditions", None
    if not isinstance(data, dict):
        return None, None
    # A predicate file: old style names the check in "condition", new style in "type".
    if "pools" not in data:
        if isinstance(data.get("condition"), str) and "type" not in data:
            old = f"'condition': '{data['condition']}'"
        elif str(data.get("type", "")).startswith("minecraft:"):
            new = "'type'"

    def walk(o):
        nonlocal old, new
        if isinstance(o, dict):
            if isinstance(o.get("functions"), list):
                old = old or "'functions'"
            if isinstance(o.get("conditions"), list):
                old = old or "'conditions'"
            if isinstance(o.get("function"), str):
                old = old or "'function'"
            if "modifier" in o:
                new = new or "'modifier'"
            if isinstance(o.get("condition"), dict):
                new = new or "'condition': {...}"
            if isinstance(o.get("condition"), str) and ("entries" in o or "rolls" in o or "name" in o and "type" in o):
                new = new or f"'condition': '{o['condition']}' (predicate reference)"
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    return old, new


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lint a Minecraft Java data pack.")
    ap.add_argument("path", help="data pack folder or .zip")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    errors, warnings, info = check(args.path)
    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "info": info}, indent=2))
    else:
        for line in info:
            print(f"info: {line}")
        for line in warnings:
            print(f"warning: {line}")
        for line in errors:
            print(f"error: {line}")
        print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
