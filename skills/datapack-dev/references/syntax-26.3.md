# Predicate and loot table syntax: before and after 26.3

Both versions below were loaded on real servers. The "after" form is what
Minecraft 26.3 (data format 121) and newer expect; the "before" form is for
1.21.x and 26.1 to 26.2.

## Predicate file

Before 26.3 (`data/example/predicate/always.json`):

```json
{"condition": "minecraft:random_chance", "chance": 1.0}
```

26.3 and newer:

```json
{"type": "minecraft:random_chance", "chance": 1.0}
```

Combining conditions: `{"type": "minecraft:all_of", "terms": [ ... ]}` and
`any_of` the same way; inverting: `{"type": "minecraft:inverted", "term": {...}}`.

## Loot table

Before 26.3:

```json
{
  "type": "minecraft:chest",
  "pools": [
    {
      "rolls": 1,
      "entries": [
        {
          "type": "minecraft:item",
          "name": "minecraft:bread",
          "functions": [{"function": "minecraft:set_count", "count": 3}]
        }
      ],
      "conditions": [{"condition": "minecraft:reference", "name": "example:always"}]
    }
  ]
}
```

26.3 and newer:

```json
{
  "type": "minecraft:chest",
  "pools": [
    {
      "rolls": 1,
      "entries": [
        {
          "type": "minecraft:item",
          "name": "minecraft:bread",
          "modifier": {"type": "minecraft:set_count", "count": 3}
        }
      ],
      "condition": "example:always"
    }
  ]
}
```

* `modifier` can be one object or a list of objects.
* `condition` can be one inline condition object, or a string that names a
  predicate file.
* On 26.3 the old file still loads, but without its `functions` and
  `conditions`: the test above drops 1 bread instead of 3 and never checks
  the predicate. No error is logged, so lint your packs.

## Overlay for both

```
example-pack/
  pack.mcmeta                      min_format [94,1], max_format 129, overlay legacy_1_21 up to 120
  data/example/predicate/always.json          (new syntax)
  data/example/loot_table/starter_kit.json    (new syntax)
  legacy_1_21/data/example/predicate/always.json          (old syntax)
  legacy_1_21/data/example/loot_table/starter_kit.json    (old syntax)
```

Files in an active overlay replace the same path in `data/`. Functions and
tags that are the same for all versions stay only in `data/`.

## Finding the right syntax for any version

The vanilla jar contains every built-in predicate and loot table:

```bash
python3 scripts/vanilla_data.py 26.3 --out vanilla-26.3 --only loot_table
python3 scripts/vanilla_data.py 1.21.11 --out vanilla-1.21.11 --only loot_table
```

Copy the style of a vanilla file that does something similar.
