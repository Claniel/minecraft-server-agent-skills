# Folia support

Folia runs different regions of the world on different threads. There is no
single main thread. Plugins must declare `folia-supported: true` in
plugin.yml or Folia will not load them.

Official docs: https://docs.papermc.io/folia/reference/overview/

## The rule

Only touch a world location, block, chunk or entity from the thread that owns
it. Use the scheduler that matches what you touch:

| You touch | Scheduler |
|-----------|-----------|
| Nothing world related (broadcast, plugin state) | `server.getGlobalRegionScheduler()` |
| Blocks or chunks at a location | `server.getRegionScheduler()` with that location |
| One entity or player | `entity.getScheduler()` (follows the entity across regions) |
| Files, HTTP, databases | `server.getAsyncScheduler()` |

```java
var server = plugin.getServer();
server.getGlobalRegionScheduler().run(plugin, task -> server.setDefaultGameMode(GameMode.SURVIVAL));
server.getRegionScheduler().run(plugin, location, task -> location.getBlock().setType(Material.STONE));
server.getRegionScheduler().runDelayed(plugin, location, task -> location.getBlock().setType(Material.AIR), 20L);
player.getScheduler().run(plugin, task -> player.sendPlainMessage("hi"), () -> { /* entity removed */ });
player.getScheduler().runAtFixedRate(plugin, task -> {
    if (!player.isOnline()) task.cancel();
}, null, 1L, 20L);
server.getAsyncScheduler().runNow(plugin, task -> { /* HTTP, database, files */ });
server.getAsyncScheduler().runAtFixedRate(plugin, task -> { }, 0, 30, TimeUnit.SECONDS);
player.teleportAsync(location).thenAccept(ok -> player.sendPlainMessage(ok ? "done" : "failed"));
```

These APIs exist on Paper too, so one jar works on both. You do not need to
detect Folia at runtime when you only use them.

## Porting checklist

* Replace every `Bukkit.getScheduler()` / `BukkitRunnable` use. On Folia they
  throw `UnsupportedOperationException`.
* Replace `player.teleport(...)` with `teleportAsync(...)`.
* Events fire on the thread of the region where they happen. Do not reach into
  other regions from an event handler; schedule onto their region instead.
* Shared plugin state (maps, counters) is now touched by several threads at
  once. Use concurrent collections or confine state to one scheduler.
* Plugins with global loops over all players or entities need redesign: run
  per entity with the entity scheduler.
* Test on Folia with a few players in different areas before claiming support.
