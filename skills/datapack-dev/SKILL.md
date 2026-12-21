---
name: datapack-dev
description: Create, update and debug Minecraft Java data packs for 1.21.x and 26.x. Covers pack.mcmeta pack formats (min_format, max_format, overlays), the singular folder names, mcfunction functions with load and tick tags and macros, predicates, loot tables, item modifiers and tags, the new 26.3 predicate and loot table syntax, and how to test packs on a server. Includes a data pack linter and a tool that extracts the vanilla files of any version. Use when someone writes or fixes a datapack, gets "Failed to load function" or "Unknown function", or needs a pack to work on several Minecraft versions.
license: MIT
compatibility: Python 3.9+ (standard library). A Minecraft Java server (vanilla, Paper, Fabric) for in-game testing.
metadata:
  tested-with: Example pack loaded on Paper 26.3 and 1.21.11 in CI
---

# Data pack development

The example pack in `assets/example-pack/` loads on Minecraft 1.21.11 through
26.4.1. It has load and tick functions, a predicate, a loot table, an item tag,
and an overlay that keeps the old syntax for versions before 26.3.

## Pack format

`pack.mcmeta` for 1.21.9 and newer:

```json
{
  "pack": {
    "description": "My data pack",
    "min_format": [94, 1],
    "max_format": 129
  }
}
```

| Minecraft | Data pack format |
|-----------|------------------|
| 1.21, 1.21.1 | 48 |
| 1.21.2, 1.21.3 | 57 |
| 1.21.4 | 61 |
| 1.21.5 | 71 |
| 1.21.6 | 80 |
| 1.21.7, 1.21.8 | 81 |
| 1.21.9, 1.21.10 | 88.0 |
| 1.21.11 | 94.1 |
| 26.1, 26.1.1, 26.1.2 | 101.1 |
| 26.2 | 107.1 |
| 26.3 | 121.0 |
| 26.4, 26.4.1 | 129.0 |

Read from `version.json` inside the official server jars. Check any version
with `python3 scripts/vanilla_data.py <version> --info`.

* 1.21.9+ uses `min_format` and `max_format` (a number or `[major, minor]`).
* If `min_format` is below 82, also add `"pack_format": <min major>` so older
  versions can read it.
* Before 1.21.9 there was only `pack_format` plus optional `supported_formats`.

## Folder layout (1.21 and newer)

```
my-pack/
  pack.mcmeta
  data/
    mypack/
      function/         *.mcfunction
      predicate/        *.json
      loot_table/       *.json
      item_modifier/    *.json
      advancement/      recipe/   ...
      tags/
        item/  block/  entity_type/  function/
    minecraft/
      tags/function/load.json    -> ["mypack:load"]
      tags/function/tick.json    -> ["mypack:tick"]
```

Folder names are **singular** since 1.21 (`function`, not `functions`). Files
in the old plural folders are silently ignored. Names use lowercase `a-z`,
`0-9`, `_`, `-`, `.` and `/` only.

## Big change in 26.3: predicate and loot table syntax

Tested on real servers: from data format 121 (26.3) predicates and loot tables
use a new syntax.

| Before 26.3 | 26.3 and newer |
|-------------|----------------|
| Predicate `{"condition": "minecraft:random_chance", ...}` | `{"type": "minecraft:random_chance", ...}` |
| `"conditions": [ {...}, {...} ]` on pools and entries | `"condition": {...}` (one object) or `"condition": "mypack:my_predicate"` |
| `"functions": [ {"function": "minecraft:set_count", ...} ]` | `"modifier": {"type": "minecraft:set_count", ...}` (object or list) |

What happens with the old syntax on 26.3:

* An old style **predicate** stops the server from starting: `Registry
  loading errors` ... `No key type in MapLike[...]` and `Failed to load
  datapacks, can't proceed with server load`.
* An old style **loot table** loads without any error, but `functions` and
  `conditions` are ignored. Our test chest dropped 1 bread instead of 3.

To support both, put the new files in the main `data/` folder and the old
ones in an overlay for formats up to 120, like the example pack does:

```json
"overlays": {
  "entries": [
    {"directory": "legacy_1_21", "min_format": [94, 1], "max_format": 120}
  ]
}
```

Full before and after examples: [references/syntax-26.3.md](references/syntax-26.3.md).
When unsure about a format, extract the vanilla files of that exact version
and copy their style:

```bash
python3 scripts/vanilla_data.py 26.3 --out vanilla-26.3 --only loot_table/chests
python3 scripts/vanilla_data.py 1.21.11 --out vanilla-1.21.11 --only predicate
```

## Functions

```mcfunction
# data/mypack/function/load.mcfunction
scoreboard objectives add mypack.timer dummy
say [mypack] loaded
```

* No leading `/` in function files.
* One bad line makes the game skip the **whole** function. The log says
  `Failed to load function mypack:x` with the line number, and running it
  says `Unknown function mypack:x`.
* Macros: lines starting with `$` can use `$(name)`, called with
  `function mypack:give {item:"minecraft:bread"}` or `... with storage ...`.
* `return` ends a function early and can return a value.
* `tick` functions run every tick (20 times a second). Keep them small and use
  `schedule function` or a timer for slower work.
* On 26.x there are no always loaded spawn chunks. Use `forceload add` before
  working with blocks or `loot spawn` far from players, and `forceload remove`
  after.

## Predicates, loot tables, tags

* Tags: `{"replace": false, "values": ["minecraft:bread", "#minecraft:logs"]}`.
  A missing id makes the whole tag fail (`Couldn't load tag ... missing
  following references`). Use `{"id": "othermod:item", "required": false}` for
  optional entries.
* Reference a predicate file from a function: `execute if predicate mypack:x run ...`.
* Test loot tables with `loot spawn ~ ~ ~ loot mypack:table` or
  `loot give @s loot mypack:table`.

## Lint before loading

```bash
python3 scripts/check_datapack.py path/to/pack          # folder or .zip
python3 scripts/check_datapack.py pack.zip --json
```

It checks `pack.mcmeta`, overlay setup, plural folder names, invalid names,
JSON syntax, unknown commands (against the vanilla command list of 1.21.11 to
26.4.1), leading slashes, macro lines, references to missing functions,
predicates and loot tables in the pack, tag files, and the old vs new syntax
for the formats the pack claims. Exit code 1 means errors.

## Test on a server

1. Copy the pack folder or zip into `world/datapacks/`.
2. `/reload` (or restart). New packs are enabled automatically:
   `Found new data pack file/my-pack, loading it automatically`.
3. `/datapack list` shows `[file/my-pack (world)]` when it is enabled.
4. Run your functions: `/function mypack:selftest`.
5. Read the server log for `Failed to load function`, `Couldn't load tag`
   and registry errors. The `crash-log-doctor` skill explains them.

Test on Paper, Purpur or vanilla. Folia 26.3 removes `/datapack`,
`/function`, `/loot` and `/scoreboard`, so functions that use them fail to
load there with `Unknown or incomplete command`.

The example pack has `example:selftest`, which checks the predicate and
spawns the loot table. On a 26.x server it prints `[example] predicate ok`,
then `Dropped 3 [Bread]`, then `[example] selftest done`.

## Common errors

| Log message | Cause |
|-------------|-------|
| `Failed to load function x` + `Unknown or incomplete command` | Typo, a mod or plugin command, or a command from a newer version |
| `Couldn't load tag x as it is missing following references` | An id that does not exist in this version |
| `No key type in MapLike` | Old predicate syntax on 26.3+ |
| `Failed to read pack ... metadata` | Broken `pack.mcmeta` (it must sit at the top of the zip, next to `data/`) |
| Nothing happens, no error | Plural folder names, wrong namespace in the tag, or old loot table syntax on 26.3 |
