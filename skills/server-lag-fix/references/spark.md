# Reading spark reports

spark is a profiler by lucko, bundled with Paper since 1.21. Docs:
https://spark.lucko.me/docs

## Commands

| Command | What it does |
|---------|--------------|
| `/spark tps` | TPS for 5s, 10s, 1m, 5m, 15m, tick durations (MSPT) and CPU |
| `/spark health` | Health report: TPS, MSPT, CPU, memory, disk, GC |
| `/spark health show --memory` / `--network` | Print it in chat with memory or network details |
| `/spark ping [--player <name>]` | Player latency |
| `/spark profiler start [--timeout 300]` | Sample what threads do |
| `/spark profiler start --thread *` | Profile all threads, not only the main thread |
| `/spark profiler start --only-ticks-over 100` | Only record ticks slower than 100 ms (lag spikes) |
| `/spark profiler start --alloc` | Memory allocation profiler (who creates garbage) |
| `/spark profiler stop` | Stop and upload. Prints a `https://spark.lucko.me/...` link |
| `/spark profiler stop --save-to-file` | Save locally instead of uploading |
| `/spark tickmonitor` | Print a message for every tick over a threshold |
| `/spark gc` | Garbage collection history |
| `/spark gcmonitor` | Print a message after every GC |
| `/spark heapsummary` | Which classes use the heap (find leaks) |
| `/spark profiler stop --comment "text"` | Label the report |

Permission: `spark` for everything, or `spark.profiler`, `spark.tps`, `spark.health` and so on (operators have them).

## Raw data

Append `?raw=1` to a viewer link to get JSON metadata: platform, versions,
TPS/MSPT statistics, memory, GC, CPU, Java flags, entity counts per world and
chunk, plugin list and the server configs (passwords and secrets are replaced
with `<redacted>`). `?raw=1&full=true` also returns the full sample tree.
`lag_doctor.py --spark file.json` reads either form.

## Reading the call tree

1. Open the viewer link. The default view is a tree of threads.
2. Expand `Server thread` (the main thread). Each line shows the share of
   time spent in that method and everything below it.
3. Keep expanding the largest child. Stop when the time splits into many
   small parts. The line above that split is the expensive work.
4. Look for plugin package names. Paper and Minecraft code is under
   `net.minecraft`, `io.papermc`, `org.bukkit`, `ca.spottedleaf`. Anything
   else is a plugin or library.

Useful tools in the viewer: the search box (type a plugin name), "Sources"
view (time grouped by plugin) and the flame graph.

## What common problems look like

| In the tree | Meaning | Fix |
|-------------|---------|-----|
| `tickChunks` / `tickNonPassenger` / `EntityTickList` high | Too many entities | Find the hot chunks, limit farms, lower simulation distance |
| `Villager` / `Brain` / `PoiManager` | Villager breeders and trading halls | Limit villagers per area, lower villager activation range |
| `HopperBlockEntity` / `InventoryMoveItemEvent` | Hopper chains with event listeners | `hopper.disable-move-event: true` if no plugin needs it |
| `ChunkGenerator` / `NoiseBasedChunkGenerator` | Generating new terrain | Pre-generate inside a world border |
| `RedstoneWireBlock`, `RedstoneTorchBlock`, `updateNeighborsAt` | Redstone clocks and big redstone builds | ALTERNATE_CURRENT, find the clock |
| `MapItem`, `ImageMap` style plugins | Map rendering | Update or configure the plugin |
| A plugin's `onPlayerMove` | Heavy work on every movement packet | Report to the plugin author, look for config to reduce it |
| Database or HTTP calls on `Server thread` | Blocking I/O on the main thread | Plugin bug: it must run async |
| `G1` / `GC` in health, Old Generation collections | Heap too small or a leak | `/spark heapsummary`, check `-Xmx` |

## TPS vs MSPT

* MSPT (milliseconds per tick) below 50 means 20 TPS. Watch the 95th
  percentile: a mean of 30 ms with spikes to 200 ms still feels laggy.
* TPS can only show trouble after MSPT passes 50, so MSPT is the earlier
  warning sign.
* `systemUsage` far above `processUsage` in CPU stats means other programs
  on the machine are eating the CPU.
