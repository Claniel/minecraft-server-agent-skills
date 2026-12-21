# Performance settings reference

Defaults below were read from a fresh Paper 26.3 server. Suggested values are
common, safe starting points, not magic numbers. Measure with spark before and
after. "Gameplay" marks changes players can notice.

Paper's own docs for every option: https://docs.papermc.io/paper/reference/configuration/

Measured effect of these settings on real servers (MSPT, with run to run noise),
plus the same advice as JSON:
https://claniel.github.io/minecraft-server-optimization/benchmarks/ and
https://claniel.github.io/minecraft-server-optimization/data/recommendations.json

## server.properties

| Key | Default | Suggested | Notes |
|-----|---------|-----------|-------|
| `view-distance` | 10 | 8 to 10 | Chunks sent to players. Cost grows with the square. |
| `simulation-distance` | 10 | 5 to 7 | Chunks where entities, redstone and crops tick. Biggest single win. Gameplay. |
| `sync-chunk-writes` | true | true | Safer on crashes. Turning it off is a small speedup with real risk. |
| `network-compression-threshold` | 256 | 256 | Raise to 512 on slow CPUs with fast networks. Behind a proxy on the same machine, `-1` on the backend. |
| `entity-broadcast-range-percentage` | 100 | 100 or lower | How far entities are sent to clients. |
| `pause-when-empty-seconds` | -1 on Paper | -1 | Vanilla pauses empty servers; Paper turns it off. |

## bukkit.yml

| Key | Default | Suggested | Notes |
|-----|---------|-----------|-------|
| `spawn-limits.monsters` | 70 | 50 | Per player mob cap on Paper. Gameplay. |
| `spawn-limits.animals` | 10 | 8 | Gameplay. |
| `spawn-limits.water-animals` | 5 | 3 | |
| `spawn-limits.water-ambient` | 20 | 5 | Fish. Rarely noticed. |
| `spawn-limits.ambient` | 15 | 1 to 5 | Bats. |
| `ticks-per.monster-spawns` | 1 | 2 to 10 | Spawn attempts less often. Gameplay. |
| `ticks-per.animal-spawns` | 400 | 400 | |
| `ticks-per.autosave` | 6000 | 6000 | Paper autosaves gradually. Do not set very low. -1 disables autosave (dangerous). |
| `chunk-gc.period-in-ticks` | 600 | 400 to 600 | |

## spigot.yml (`world-settings.default`)

| Key | Default | Suggested | Notes |
|-----|---------|-----------|-------|
| `entity-activation-range.animals` | 32 | 16 to 24 | Outside this range entities tick rarely. Gameplay for farms. |
| `entity-activation-range.monsters` | 32 | 24 | |
| `entity-activation-range.raiders` | 64 | 48 | |
| `entity-activation-range.misc` | 16 | 8 to 12 | |
| `entity-activation-range.water` | 16 | 8 to 12 | |
| `entity-activation-range.villagers` | 32 | 16 to 24 | Breeders and trading halls. |
| `entity-activation-range.flying-monsters` | 32 | 32 | Phantoms, ghasts. |
| `entity-activation-range.tick-inactive-villagers` | true | false | Gameplay for iron farms. |
| `entity-tracking-range.*` | players 128, animals 96, monsters 96, misc 96, display 128, other 64 | players 48 to 128, others 48 to 64 | Network and CPU per visible entity. Lower values make mobs pop in later. |
| `merge-radius.item` | 0.5 | 2.5 to 3.5 | Fewer item entities. |
| `merge-radius.exp` | -1 | 3 to 4 | Merges XP orbs. |
| `mob-spawn-range` | 8 | Same as or below simulation distance | In chunks. |
| `item-despawn-rate` | 6000 | 6000 | Ticks (5 minutes). |
| `arrow-despawn-rate` / `trident-despawn-rate` | 1200 | 300 / 1200 | |
| `nerf-spawner-mobs` | false | true | Spawner mobs get no AI. Gameplay for spawner farms. |
| `ticks-per.hopper-transfer` | 8 | 8 | Lower makes hoppers faster and costs more. |
| `ticks-per.hopper-check` | 1 | 1 to 8 | |
| `max-tnt-per-tick` | 100 | 100 | |

`max-tick-time` in spigot.yml has no effect on modern Paper.

## config/paper-global.yml

| Key | Default | Notes |
|-----|---------|-------|
| `chunk-loading-basic.player-max-chunk-load-rate` | 100 | Chunks per second per player. |
| `chunk-loading-basic.player-max-chunk-send-rate` | 75 | |
| `chunk-loading-basic.player-max-chunk-generate-rate` | -1 | No limit. Pre-generating is better than capping. |
| `chunk-system.worker-threads` / `io-threads` | -1 | Automatic. Leave it. |
| `misc.max-joins-per-tick` | 5 | |
| `spark.enabled` | true | Keep it on. |
| `watchdog.early-warning-delay` | 10000 | Ms before the "has not responded" thread dump. |
| `packet-limiter.all-packets.max-packet-rate` | 500 | Packets per second per player, averaged over `interval` (7 s). Over it, the player is kicked. |

## config/paper-world-defaults.yml

| Key | Default | Suggested | Notes |
|-----|---------|-----------|-------|
| `chunks.entity-per-chunk-save-limit.*` | -1 | arrow 16, experience_orb 16, snowball 8, ender_pearl 8, fireball 8, small_fireball 8 | Prevents chunks with thousands of projectiles. |
| `chunks.max-auto-save-chunks-per-tick` | 24 | 8 to 24 | Lower spreads autosave over more ticks. |
| `chunks.delay-chunk-unloads-by` | 10s | 10s | |
| `chunks.prevent-moving-into-unloaded-chunks` | false | true | Stops players riding into unloaded chunks. |
| `entities.spawning.per-player-mob-spawns` | true | true | |
| `entities.spawning.despawn-ranges.<category>.soft/hard` | default | for example monster soft 28, hard 96 | Mobs far away despawn sooner. Gameplay. |
| `entities.spawning.alt-item-despawn-rate` | off, cobblestone 300 | enable for junk items | Faster despawn for listed items. |
| `entities.armor-stands.do-collision-entity-lookups` | true | false | |
| `entities.armor-stands.tick` | true | false | Breaks some armor stand contraptions. |
| `collisions.max-entity-collisions` | 8 | 2 to 8 | Crowded farms. |
| `environment.optimize-explosions` | false | true | Same result, faster math. |
| `environment.treasure-maps.find-already-discovered.villager-trade` | false | true | False makes villagers search for new structures, which can freeze old worlds. Also set `loot-tables: true`. |
| `hopper.disable-move-event` | false | true | Only if no plugin needs `InventoryMoveItemEvent` (some shop and protection plugins do). |
| `hopper.ignore-occluding-blocks` | false | true | |
| `tick-rates.grass-spread` | 1 | 4 | |
| `tick-rates.mob-spawner` | 1 | 2 | |
| `tick-rates.container-update` | 1 | 1 | |
| `tick-rates.sensor.villager.secondarypoisensor` | 40 | 80 | |
| `misc.redstone-implementation` | VANILLA | ALTERNATE_CURRENT | Much faster. Update order differs, test contraptions. Gameplay. |
| `misc.update-pathfinding-on-block-update` | true | false | Mobs notice new blocks a bit later. |
| `anticheat.anti-xray.enabled` | false | your choice | Engine mode 1 is the cheapest. |

## Purpur (purpur.yml)

Purpur adds many options. The ones that matter for performance are mostly
about villagers and mob AI, for example `lobotomize` settings for villagers
that cannot reach a workstation. Check the Purpur docs for your version:
https://purpurmc.org/docs

## JVM

* `-Xms` equal to `-Xmx`, both well below the machine RAM.
* Use the flags the PaperMC API recommends (the `paper-server-setup` skill
  writes them into `server-meta.json`).
* Java 25 for 26.x. Newer Java versions bring GC improvements for free.
