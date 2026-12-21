---
name: server-lag-fix
description: Diagnose and fix Minecraft server lag (low TPS, high MSPT, lag spikes, rubber banding, chunk loading lag) on Paper, Purpur, Spigot and Folia. Reads spark profiler and health reports, checks server.properties, bukkit.yml, spigot.yml and Paper configs (paper-global.yml, paper-world-defaults.yml) with a script that flags risky values, and finds entity-heavy chunks and laggy plugins. Use when someone says their server lags, TPS drops, asks for the best optimization settings, or shares a spark link.
license: MIT
compatibility: Python 3.9+ (standard library; uses PyYAML if installed). spark is bundled with Paper 1.21 and newer.
metadata:
  tested-with: Paper 26.3 default configs, spark reports from Paper 26.3
---

# Fix Minecraft server lag

Lag has three different sources. Find out which one before changing settings:

| What players notice | Likely cause | Check |
|--------------------|--------------|-------|
| Everyone lags, mobs and redstone slow down | **Server tick lag**: MSPT above 50 | `/spark tps`, `/mspt` |
| One player lags, others are fine | Their connection or client FPS | `/spark ping`, their F3 screen |
| Chunks load slowly, but TPS is 20 | Chunk generation, disk or network | `/spark health`, pre-generate |

A tick has 50 ms. Below 50 ms MSPT the server holds 20 TPS. MSPT tells you
how much headroom is left; TPS only shows trouble once it is too late.

## Step 1: measure (always first)

On Paper 1.21+ spark is built in. In game or in the console:

```
/spark tps                         TPS and MSPT for the last 5s to 15m, CPU usage
/spark health                      health report (TPS, MSPT, CPU, memory, disk, GC)
/spark health show --memory        print it in chat with memory details
/spark profiler start              start profiling (or --timeout 300)
/spark profiler stop               stop and upload, prints a viewer link
/spark profiler start --only-ticks-over 100    catch lag spikes only
```

Let the profiler run for at least 5 minutes while the lag happens, with
players online. Ask the user for the viewer link.

**Folia** does not bundle spark and has no `/mspt`. Its `/tps` prints a region
health report instead: lowest, median and highest region TPS, utilisation, and
the busiest regions with their MSPT, chunks, players and entities.

## Step 2: read the report

Run the checker on a spark report and, if you have shell access, on the
server folder:

```bash
# spark viewer link https://spark.lucko.me/AbCdEf -> raw JSON (metadata only)
curl -s "https://spark.lucko.me/AbCdEf?raw=1" -o spark.json
python3 scripts/lag_doctor.py --spark spark.json
python3 scripts/lag_doctor.py /srv/minecraft            # configs + logs/latest.log
python3 scripts/lag_doctor.py /srv/minecraft --spark spark.json --min-severity warn
python3 scripts/lag_doctor.py /srv/minecraft --json     # for further processing
```

It prints TPS and MSPT, entity counts, the busiest chunks with a `/tp`
command to go and look, and every risky setting with the reason and the fix.
Severities: `high` (fix now), `warn` (probably hurts), `tip` (optional
optimization). Exit code 1 means at least one `high` finding.

The `?raw=1` JSON holds the statistics and the server configs (secrets are
redacted). The call tree itself is best read in the spark viewer: open the
link, expand `Server thread`, and follow the biggest percentages down. Plugin
code shows the plugin's package name (for example `com.example.shop`). How to
read the tree, the common culprits and what they look like:
[references/spark.md](references/spark.md).

## Step 3: fix in this order

Change one thing, restart, measure again.

1. **Entities.** Huge mob farms, item piles, villager breeders. Use the hot
   chunk list from the checker, then limit the farm or lower spawn caps.
2. **Simulation distance.** `simulation-distance=6` in `server.properties` is
   the biggest single win. Keep `view-distance` at 8 to 10.
3. **A plugin.** If one plugin dominates the spark tree, update it, configure
   it, or replace it.
4. **Chunk generation.** Pre-generate the world inside a world border (for
   example with the Chunky plugin) so exploring does not generate new terrain.
5. **Settings.** Use the table in
   [references/settings.md](references/settings.md). Every value there is the
   real default checked against Paper 26.3, with a safe optimized value.
6. **Hardware.** High single core speed matters most. Avoid shared hosts that
   oversell CPU. Check `systemUsage` vs `processUsage` in `/spark health`.

## Quick wins that are safe on most servers

| File | Setting | Default | Suggested |
|------|---------|---------|-----------|
| server.properties | `simulation-distance` | 10 | 6 |
| server.properties | `view-distance` | 10 | 8 to 10 |
| bukkit.yml | `spawn-limits.monsters` | 70 | 50 |
| spigot.yml | `entity-activation-range` | 32 / 32 / 16 | keep or lower |
| paper-world-defaults.yml | `chunks.entity-per-chunk-save-limit` | all -1 | arrow 16, experience_orb 16, snowball 8, ender_pearl 8 |
| paper-world-defaults.yml | `tick-rates.grass-spread` | 1 | 4 |
| paper-world-defaults.yml | `tick-rates.mob-spawner` | 1 | 2 |
| paper-world-defaults.yml | `environment.optimize-explosions` | false | true |
| paper-world-defaults.yml | `misc.redstone-implementation` | VANILLA | ALTERNATE_CURRENT (test contraptions first) |

Changes that alter gameplay (spawn caps, activation range, redstone order,
hopper speed) should be agreed with the server owner. Technical survival
communities often want vanilla behavior.

## Things that do not help

* More RAM than needed. Big heaps make GC pauses longer, not shorter.
* "Clear lag" plugins that kill all entities every few minutes. They hide the
  real farm and annoy players. Fix the source.
* Old guides: Paper's `timings` is gone (spark replaced it), and spigot.yml
  `max-tick-time` does nothing on modern Paper.
* Copying a random "optimized config" without measuring.

## When the server freezes completely

A watchdog message (`The server has not responded for 10 seconds!`) or a crash
is a different problem. Use the `crash-log-doctor` skill, which reads the
thread dump and names the plugin that blocked the main thread.
