---
name: paper-plugin-dev
description: Create and maintain Minecraft Paper plugins in Java with Gradle Kotlin DSL. Includes a plugin template that compiles against the Paper API (26.x and 1.21.x), Brigadier commands through Paper's command API, events, config.yml, permissions, MiniMessage text, and Folia-safe schedulers. Explains plugin.yml vs paper-plugin.yml, paperweight-userdev for server internals, run-paper for testing, and api-version. Use when someone wants to make, port or fix a Paper, Spigot or Bukkit plugin, add a command or listener, support Folia, or update a plugin to a new Minecraft version.
license: MIT
compatibility: JDK 25 for Minecraft 26.x (JDK 21 for 1.21.x). Gradle wrapper included (Gradle 9.9.4). Internet access to fetch dependencies.
metadata:
  tested-with: Paper API 26.3 and 1.21.11, loaded and run on Paper 26.3 and Folia 26.3 in CI
---

# Paper plugin development

Use the template in `assets/plugin-template/`. It compiles as is, loads on
Paper and Folia, and shows the modern way to do each common task.

## Quick start

```bash
cp -r assets/plugin-template my-plugin && cd my-plugin
./gradlew build                      # jar in build/libs/
./gradlew runServer                  # downloads Paper and starts it with the plugin
```

Then rename things:

1. `settings.gradle.kts`: `rootProject.name`.
2. `build.gradle.kts`: `group`, `version`, `description`.
3. Move `src/main/java/com/example/exampleplugin` to your own package and
   update `main:` in `src/main/resources/plugin.yml`.
4. `plugin.yml`: `name`, permissions.

## Pick the Minecraft version

All in `gradle.properties`:

| Target | `paperApi` | `javaVersion` | `apiVersion` |
|--------|-----------|---------------|--------------|
| 26.3 | `26.3.build.+` | 25 | `26.3` |
| 26.1 to 26.2 | `26.1.2.build.+` or `26.2.build.+` | 25 | `26.1` or `26.2` |
| 1.21.11 | `1.21.11-R0.1-SNAPSHOT` | 21 | `1.21.11` |

From 26.1 on, Paper API versions look like `26.3.build.277-stable`;
`26.3.build.+` picks the newest build. Older versions use
`<version>-R0.1-SNAPSHOT`. The dependency is `compileOnly`: the server
provides it, never shade it into your jar.

`api-version` is the oldest server version your plugin supports. Servers older
than it refuse to load the plugin (`Unsupported API version`). Compile against
the oldest version you support; Paper keeps API compatibility within a version
line, but deprecated API can be removed in new major versions.

## plugin.yml or paper-plugin.yml?

Use **plugin.yml** (the template does) unless you need what only Paper plugins
offer. Details and a full example: [references/plugin-yml.md](references/plugin-yml.md).

| | plugin.yml | paper-plugin.yml |
|-|-----------|------------------|
| Status | Stable | Experimental |
| Loads on Spigot | Yes | No (Spigot only reads plugin.yml) |
| `commands:` section | Allowed, but prefer Brigadier | Not supported, Brigadier only |
| Dependencies | `depend`, `softdepend`, `loadbefore` | `dependencies.server` / `bootstrap` with `load: BEFORE/AFTER/OMIT`, `required`, `join-classpath` |
| Bootstrapper (runs before worlds load) | No | Yes |
| Classloader | Shared with all plugins | Isolated unless you depend on a plugin |

## Commands (Brigadier)

Register commands in `onEnable` through the lifecycle API. They get real
argument types, client-side suggestions and syntax highlighting:

```java
getLifecycleManager().registerEventHandler(LifecycleEvents.COMMANDS, event ->
        event.registrar().register(ExampleCommand.create(this), "Example plugin commands", List.of("ex")));
```

The template's `ExampleCommand` builds `/example hello [player]` and
`/example reload` with `.requires(...)` permission checks. For a simple
Bukkit-style command, implement `BasicCommand` and register it with
`registrar().register("name", "description", new MyCommand())`.
More patterns (argument types, suggestions, greedy strings, BasicCommand,
registering from a bootstrapper): [references/commands.md](references/commands.md).

Do not use `getCommand("x").setExecutor(...)` for new code: it needs a
`commands:` entry in plugin.yml and gives worse client-side completion.

## Events

```java
@EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
public void onBreak(BlockBreakEvent event) { ... }
```

Register with `getServer().getPluginManager().registerEvents(listener, this)`.
Use `ignoreCancelled = true` unless you need cancelled events. Use
`MONITOR` only to observe, never to change the outcome. `AsyncChatEvent` and
`AsyncPlayerPreLoginEvent` run off the main thread: do not touch worlds,
entities or inventories there.

## Scheduler and Folia

Never block the main thread (no HTTP, database or file work in commands or
events). The template only uses schedulers that work on **both Paper and
Folia**, so it can declare `folia-supported: true`:

| Task | Paper and Folia API |
|------|---------------------|
| Not tied to a place (broadcast, game rules) | `getServer().getGlobalRegionScheduler()` |
| Touch blocks at a location | `getServer().getRegionScheduler().run(plugin, location, task -> ...)` |
| Touch a player or entity | `entity.getScheduler().run(plugin, task -> ..., retired)` |
| HTTP, database, files | `getServer().getAsyncScheduler().runNow(plugin, task -> ...)` |
| Teleport | `entity.teleportAsync(location)` |

`Bukkit.getScheduler()` (BukkitScheduler) works on Paper but throws
`UnsupportedOperationException` on Folia. Folia rules and a porting checklist:
[references/folia.md](references/folia.md).

## Config

`src/main/resources/config.yml` ships defaults. `saveDefaultConfig()` copies it
to `plugins/<Name>/config.yml` once; `getConfig().getString("key", fallback)`
reads it; `reloadConfig()` re-reads it. The template's `/example reload` shows
a safe reload that also restarts repeating tasks. Validate values on load and
log a clear message instead of throwing in `onEnable`.

## Permissions

Declare permissions with defaults in `plugin.yml` (`default: true`, `op`,
`not op`, `false`) and check them with `sender.hasPermission("node")` or
`.requires(...)` in Brigadier. Use a `plugin.action` naming scheme
(`example.reload`). Server owners assign them with a permissions plugin, see
the `luckperms-permissions` skill.

## Text

Use Adventure components and MiniMessage, which Paper bundles:
`sender.sendRichMessage("<green>Saved!")`. Keep user-facing messages in
config.yml so owners can translate them. Insert player input with
`Placeholder.unparsed(...)`, never by string concatenation into MiniMessage
(players could inject tags).

## Server internals (NMS)

Only when the API cannot do it: apply `io.papermc.paperweight.userdev` and use
`paperweight.paperDevBundle(...)` instead of the `paper-api` dependency. Code
using internals breaks on every Minecraft update. Setup and the 26.x notes:
[references/plugin-yml.md](references/plugin-yml.md#paperweight-userdev-server-internals).

## Testing

* `./gradlew runServer` (run-paper plugin) starts a real server in `run/`
  with your plugin. Change `runVersion` in `gradle.properties` to test other
  versions. Join with a client on `localhost`.
* Check the console for `[ExamplePlugin] ExamplePlugin enabled` and errors.
* For errors, use the `crash-log-doctor` skill.

## Updating a plugin to a new Minecraft version

1. Raise `paperApi` (and `javaVersion` for 26.x) and build. Fix compile errors
   and deprecation warnings.
2. Read the Paper release notes for API changes.
3. Raise `apiVersion` only if you use API that older servers lack.
4. Test on the new server with `runServer`.

## Common mistakes

* Shading `paper-api` into the jar (use `compileOnly`).
* Doing database or web calls on the main thread (lag, watchdog dumps).
* Using `/reload` or PlugMan in production. Restart instead.
* Storing `Player` objects in static maps (memory leaks). Store UUIDs.
* Catching and ignoring exceptions in `onEnable`, which hides config errors.
* Claiming `folia-supported: true` while still using `BukkitScheduler`.
