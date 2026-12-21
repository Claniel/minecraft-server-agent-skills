---
name: crash-log-doctor
description: Read Minecraft server crash reports, latest.log and hs_err files, find the plugin or mod that caused the problem, and explain the fix. Covers Paper, Purpur, Spigot, Folia, Velocity, Fabric and NeoForge. A log analyzer script detects EULA and Java version errors, port in use, plugin load failures (missing dependency, api-version, plugin.yml), exceptions in onEnable, events, commands and tasks, watchdog thread dumps, OutOfMemoryError, chunk and data pack errors, mixin failures and proxy forwarding errors. Use when a server crashes, will not start, a plugin will not load, or someone pastes an error or a stack trace.
license: MIT
compatibility: Python 3.9+ (standard library only). Reads plain or .gz logs.
metadata:
  tested-with: Real logs from Paper 26.3 with broken test plugins, plus written examples for 1.21.11, Velocity, Fabric and NeoForge
---

# Crash and error doctor

Turn a wall of stack traces into "plugin X broke because Y, do Z".

## 1. Get the right files

From the server folder:

* `logs/latest.log`: the current or last run. Older runs are `logs/*.log.gz`.
* `crash-reports/crash-<date>-server.txt`: written when the server crashes.
* `hs_err_pid<number>.log`: written when the Java VM itself crashes.
* For a proxy: Velocity's `logs/latest.log`.

Ask for the **whole** file, not a screenshot or the last ten lines. The first
error is usually the real one; later errors are often follow-up damage. If the
user pastes a public log link (mclo.gs, pastebin and similar), fetch the raw text.

## 2. Run the analyzer

```bash
python3 scripts/log_doctor.py /srv/minecraft                 # latest.log + newest crash report + hs_err
python3 scripts/log_doctor.py logs/latest.log crash-reports/crash-2026-12-21_17.58.40-server.txt
python3 scripts/log_doctor.py logs/2026-12-20-1.log.gz
cat pasted.txt | python3 scripts/log_doctor.py -
python3 scripts/log_doctor.py /srv/minecraft --json
```

Output: server and Java version, loaded plugins, then each problem with
severity (`fatal` stops the server, `error`, `warn`), the culprit plugin or
mod, the log line, why it happens and how to fix it. "Start with #1" names the
most important one. Exit code 1 means a fatal problem was found.

The analyzer recognizes known patterns. If it finds nothing, read the log
yourself with the method below.

## 3. Read a stack trace by hand

```
[12:00:00] [Server thread/ERROR]: Could not pass event PlayerJoinEvent to MyShop v3.2.0
java.lang.NoSuchMethodError: 'org.bukkit.inventory.ItemStack org.bukkit...createItemStack(java.lang.String)'
	at MyShop-3.2.0.jar//com.example.myshop.listeners.JoinListener.onJoin(JoinListener.java:41)
	at io.papermc.paper...
```

1. The **first line** says what failed and usually names the plugin
   (`Could not pass event ... to <Plugin> v<version>`, `Error occurred while
   enabling <Plugin>`, `Task #N for <Plugin> generated an exception`).
2. The **exception line** says what went wrong. Look for the deepest
   `Caused by:` too: that is the root cause.
3. The **first frame that is not** `net.minecraft`, `io.papermc`,
   `org.bukkit`, `com.mojang`, `java.` or `ca.spottedleaf` is the culprit.
   Paper prefixes plugin frames with the jar name: `MyShop-3.2.0.jar//`.
4. Map the exception to a fix with
   [references/exceptions.md](references/exceptions.md).

## 4. Common situations

| Log says | Meaning | Fix |
|----------|---------|-----|
| `You need to agree to the EULA` | First start | Read the EULA, set `eula=true` |
| `requires running the server with Java 25 or above` / `UnsupportedClassVersionError` | Java too old | Java 25 for 26.x, 21 for 1.21.x |
| `FAILED TO BIND TO PORT` / `Address already in use` | Port taken | Stop the other process, or change `server-port` |
| `Unknown/missing dependency plugins: [Vault]` | Missing plugin | Install it, or remove the plugin that needs it |
| `Unsupported API version 26.4` | Plugin is for a newer server | Update the server or use an older plugin build |
| `Could not load plugin 'X v1.0' as it is not marked as supporting Folia!` | Folia refuses plugins without `folia-supported: true` | Find a Folia build of the plugin or run Paper |
| `Invalid plugin.yml` / `Cannot find main class` | Broken jar or wrong platform | Re-download; proxy plugins go on the proxy |
| `Ambiguous plugin name` | Two jars of one plugin | Delete the older jar |
| `Error occurred while enabling X (Is it up to date?)` | Exception in onEnable | Read the exception, usually config or version |
| `NoSuchMethodError` / `NoClassDefFoundError` / `ClassNotFoundException` | Plugin built for another version, or a missing library plugin | Update the plugin |
| `The server has not responded for 10 seconds!` | Main thread blocked | First plugin frame in the `Server thread` dump |
| `OutOfMemoryError: Java heap space` | Heap full | More `-Xmx` if RAM allows, else find the leak with `/spark heapsummary` |
| `Failed to load datapacks, can't proceed with server load` | Broken data pack | Fix it, or start once with `--safeMode` |
| `Failed to read chunk` / `Failed to load chunk` | Damaged region file | Restore that region from a backup |
| `Mixin apply ... failed` (Fabric, NeoForge) | Mod incompatible with this version or another mod | Update or remove the named mod |

## 5. When the culprit is unclear

* **Binary search the plugins.** Move half of the plugins out of `plugins/`,
  start, see if it still breaks, repeat with the half that has the problem.
  Always on a copy or test server, and keep dependencies together.
* **Check versions.** Plugin download pages list supported Minecraft versions.
  A plugin made for 1.21.x may not load on 26.x.
* **Search the exact exception message** plus the plugin name. Plugin issue
  trackers usually already know.
* **Data packs:** a broken data pack can stop 26.x servers from starting at
  all. See the `datapack-dev` skill to lint the pack.

## 6. Report a bug well

When the user needs to report the problem to a plugin author, help them
include: server software and version (`/version`), plugin version, the full
stack trace (from the first `ERROR` line to the end of the `Caused by:`
lines), steps to reproduce, and whether it happens with only that plugin
installed.

## Privacy

Logs contain player names, IP addresses (with `log-ips=true`) and sometimes
chat. Before the user shares a log publicly, suggest removing IPs and secrets.
Never ask for `forwarding.secret`, RCON passwords or database passwords.
