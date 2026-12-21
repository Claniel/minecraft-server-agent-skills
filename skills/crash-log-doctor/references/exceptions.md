# Java exceptions on Minecraft servers and what they mean

| Exception | Usual meaning on a server | What to do |
|-----------|---------------------------|------------|
| `NullPointerException` | Plugin bug, or a config value the plugin expected is missing | Check the plugin's config for the key named in the message, update the plugin, report it |
| `NoSuchMethodError` | Plugin compiled against a different server or library version | Update the plugin to a build for your server version |
| `NoSuchFieldError` | Same as above, often a plugin using server internals (NMS) | Update the plugin |
| `NoClassDefFoundError` / `ClassNotFoundException` | A class is missing: wrong server version, or a library plugin (for example ProtocolLib, PacketEvents, Vault) is missing or outdated | Install or update the dependency named in the message |
| `UnsupportedClassVersionError ... class file version 69.0` | Compiled for a newer Java (class version minus 44 = Java version, so 69 is Java 25, 65 is Java 21) | Update Java, or use a build made for your Java |
| `IllegalPluginAccessException` | Plugin does something after being disabled, or registers tasks while disabled | Usually follow-up damage of another error; look above |
| `ConcurrentModificationException` | Plugin modifies a collection while iterating, or from two threads | Report to the plugin author |
| `IllegalStateException: Asynchronous ... !` (for example `Asynchronous chunk load!`, `Asynchronous command dispatch!`) | Plugin calls the Bukkit API from an async thread | Plugin bug, report it |
| `CommandException: Unhandled exception executing command` | A command handler threw | Look at `Caused by:` |
| `InvalidDescriptionException` | Broken `plugin.yml` | Re-download, or fix the YAML |
| `UnknownDependencyException` | Missing required plugin | Install the dependency |
| `InvalidPluginException` | Plugin cannot load: wrong main class, wrong API version, or not a Paper plugin | Read the message after it |
| `YAMLException` / `ScannerException` / `ParserException` | Broken YAML in a config file (tabs, quotes, indentation) | Fix the file at the line and column named |
| `SQLException` / `CommunicationsException` / `Connection refused` | Database down, wrong host or password | Check the database and the plugin's database config |
| `UnknownHostException` | DNS or a typo in a host name | Check the address in the config |
| `SocketTimeoutException` | A remote service did not answer | Network or the service is down |
| `OutOfMemoryError: Java heap space` | Heap full | Raise `-Xmx` if RAM allows; if usage keeps growing, it is a leak: `/spark heapsummary` |
| `OutOfMemoryError: Metaspace` | Too many classes, often reloading plugins with `/reload` | Restart instead of `/reload` |
| `OutOfMemoryError: unable to create native thread` | Process or container thread limit | A plugin creates too many threads, or the host limits threads |
| `StackOverflowError` | Endless recursion, often two plugins calling each other's events | Find the repeating frames, report it |
| `ZipException` / `EOFException` while reading a jar | Damaged download | Re-download the jar |
| `EOFException: Unexpected end of ZLIB input stream` while reading a chunk | Damaged region file | Restore the region file from a backup |
| `RegionFileStorage` / `Failed to read chunk` | Region file problem | Check disk space, restore from backup |
| `BindException` / `Address already in use` | Port in use | Stop the other process or change the port |
| `ReportedException` | Minecraft wrapped another exception into a crash report | Read the crash report's first exception |
| `MixinApplyError` / `InvalidInjectionException` | A mod's mixin does not fit this Minecraft version | Update or remove that mod |

## Watchdog thread dumps

```
--- DO NOT REPORT THIS TO PAPER - THIS IS NOT A BUG OR A CRASH  - 26.3-277-1f0289c (MC: 26.3) ---
The server has not responded for 10 seconds! Creating thread dump
------------------------------
Server thread dump (Look for plugins here before reporting to Paper!):
------------------------------
Current Thread: Server thread
	PID: 44 | Suspended: false | Native: false | State: TIMED_WAITING
	Stack:
		java.base@25.0.5.1/java.lang.Thread.sleep(Thread.java:540)
		BrokenDemo.jar//demo.broken.BrokenDemo.onCommand(BrokenDemo.java:26)
		org.bukkit.command.PluginCommand.execute(PluginCommand.java:51)
```

(Real output from Paper 26.3, each line also starts with
`[time] [Paper Watchdog Thread/ERROR]:`.)

The first plugin frame under `Server thread` is almost always the cause. These
early warnings repeat every few seconds while the server is stuck. If it stays
stuck long enough, the watchdog stops the server. If the dump only shows
Minecraft code, look for huge farms, world generation, or a slow disk
(`RegionFile`, `FileChannel`).

## Crash report sections

* `Description:` short reason, for example `Exception in server tick loop`.
* The first exception and its stack trace.
* `-- System Details --`: Minecraft version, Java version, plugins or mods,
  `Is Modded`, JVM flags, memory.
* Fabric and NeoForge add `Suspected Mods:` or a mod list. That line is a
  good hint, not proof.
