#!/usr/bin/env python3
"""Explain Minecraft server crashes and errors from latest.log and crash reports.

Reads Paper, Purpur, Folia, Spigot, vanilla, Velocity, Fabric and NeoForge
logs, finds known problems, names the plugin or mod responsible and says
how to fix it.

Usage:
  log_doctor.py SERVER_DIR               logs/latest.log + newest crash report
  log_doctor.py logs/latest.log          one or more files
  log_doctor.py crash-reports/crash-....txt
  cat latest.log | log_doctor.py -       read from stdin
  log_doctor.py SERVER_DIR --json        machine readable output

How the culprit is found, in order:
  1. The log line names it ("Error occurred while enabling X", "Could not pass
     event ... to X", "Task #3 for X generated an exception", ...).
  2. A stack frame shows the jar: "at MyPlugin.jar//com.example.Foo.bar(...)"
     (Paper 1.21+) or "~[MyPlugin-1.0.jar:?]" (log4j suffix).
  3. Crash reports: "Suspected Mod(s)" and mixin config names.

Only the Python standard library is needed.
"""
import argparse
import glob
import json
import os
import re
import sys

SEVERITY_ORDER = {"fatal": 0, "error": 1, "warn": 2, "info": 3}

# Jars that belong to the server itself or common libraries, never the culprit.
SERVER_JAR = re.compile(
    r"^(paper|folia|purpur|spigot|craftbukkit|bukkit|velocity|waterfall|bungeecord|server|minecraft|mojang|"
    r"paper-api|folia-api|purpur-api|spigot-api|velocity-api|brigadier|datafixerupper|adventure|examination|"
    r"snakeyaml|guava|gson|netty|log4j|slf4j|asm|commons|fastutil|jline|jopt|oshi|jna|joml|"
    r"authlib|configurate|geantyref|caffeine|fabric|neoforge|forge|fml|mixin|sponge|launchwrapper|"
    r"java\.base|jdk\.|\?)[\w.+-]*\.?(jar)?$", re.I)
SERVER_PACKAGES = ("java.", "javax.", "jdk.", "sun.", "com.sun.", "net.minecraft.", "com.mojang.",
                   "org.bukkit.", "org.spigotmc.", "io.papermc.", "com.destroystokyo.", "ca.spottedleaf.",
                   "org.purpurmc.", "net.kyori.", "io.netty.", "com.google.", "org.apache.", "org.yaml.",
                   "it.unimi.", "org.objectweb.", "com.velocitypowered.", "net.fabricmc.", "net.neoforged.",
                   "net.minecraftforge.", "org.spongepowered.", "cpw.mods.", "org.slf4j.", "joptsimple.",
                   "org.jline.", "oshi.", "com.github.benmanes.", "io.leangen.", "org.spongepowered.configurate.")

RECORD_START = re.compile(
    r"^(\[\d{2}:\d{2}:\d{2}(?:\.\d+)?(?: [A-Z]+)?\]"            # [12:00:00] or [12:00:00 INFO]
    r"|\[\d{1,2}[A-Za-z]{3}\d{4} \d{2}:\d{2}:\d{2}\.\d+\]"       # [21Dec2026 12:00:00.123] NeoForge
    r"|\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})")                # 2026-12-21 12:00:00
LEVEL = re.compile(r"(?:/|\[| )(INFO|WARN|WARNING|ERROR|FATAL|SEVERE|DEBUG)\]")
FRAME = re.compile(r"^\s*at (?:(?P<loader>[^/\s]+)//)?(?P<cls>[\w$.]+)\.(?P<meth>[\w$<>]+)\((?P<src>[^)]*)\)"
                   r"(?: ~?\[(?P<jar>[^\]:]*)(?::[^\]]*)?\])?")
DUMP_FRAME = re.compile(r"^(?:[\w.]+@[\w.]+/)?(?:(?P<loader>[^/\s]+\.jar)//)?(?P<cls>[\w$.]+)\.(?P<meth>[\w$<>]+)\(")


class Record:
    __slots__ = ("start", "level", "head", "lines", "source")

    def __init__(self, start, head, source):
        self.start = start
        self.head = head
        self.lines = [head]
        self.source = source
        m = LEVEL.search(head[:80])
        self.level = (m.group(1) if m else "").replace("WARNING", "WARN").replace("SEVERE", "ERROR")

    @property
    def text(self):
        return "\n".join(self.lines)


def split_records(text, source):
    records, cur = [], None
    for no, line in enumerate(text.splitlines(), 1):
        if RECORD_START.match(line) or cur is None:
            cur = Record(no, line, source)
            records.append(cur)
        else:
            cur.lines.append(line)
    return records


def jar_name(loader, jar):
    for cand in (loader, jar):
        if cand and cand.lower().endswith(".jar") and not SERVER_JAR.match(cand):
            return cand
    return None


def culprit_from_frames(lines):
    """Return (jar or package, frame) for the first frame outside the server and libraries."""
    for line in lines:
        m = FRAME.match(line) or DUMP_FRAME.match(line.strip())
        if not m:
            continue
        gd = m.groupdict()
        jar = jar_name(gd.get("loader"), gd.get("jar"))
        if jar:
            return jar, line.strip()
        cls = gd["cls"]
        if not cls.startswith(SERVER_PACKAGES) and "." in cls:
            return ".".join(cls.split(".")[:3]), line.strip()
    return None, None


def exception_summary(lines):
    """First exception line and the deepest 'Caused by'."""
    first, cause = None, None
    for line in lines[1:]:
        s = line.strip()
        if s.startswith("Caused by: "):
            cause = s[len("Caused by: "):]
        elif first is None and re.match(r"^[\w$.]+(Exception|Error|Throwable)\b", s):
            first = s
    return first, cause


def java_for_class_version(v):
    return int(v) - 44 if v and int(v) >= 49 else None


class Doctor:
    def __init__(self):
        self.findings = []
        self.facts = {"plugins": [], "sources": []}
        self._seen = set()

    def add(self, key, severity, title, culprit, record, explain, fixes, line=None):
        dedupe = (key, culprit, title)
        if dedupe in self._seen:
            for f in self.findings:
                if (f["id"], f["culprit"], f["title"]) == dedupe:
                    f["count"] += 1
            return
        self._seen.add(dedupe)
        evidence = (line or record.head).strip()
        self.findings.append({"id": key, "severity": severity, "title": title, "culprit": culprit,
                              "file": record.source, "line": record.start, "evidence": evidence[:300],
                              "explain": explain, "fix": fixes, "count": 1})

    # ------------------------------------------------------------ log records
    def scan_records(self, records):
        load_fail_jar = {}
        for i, rec in enumerate(records):
            text = rec.text
            head = rec.head

            m = re.search(r"\[bootstrap\] Running Java (\d+)", head)
            if m:
                self.facts["java"] = int(m.group(1))
            m = re.search(r"Loading (Paper|Folia|Purpur) (\S+) .*for Minecraft (\S+)", head)
            if m:
                self.facts["server"] = f"{m.group(1)} {m.group(2)}"
                self.facts["minecraft"] = m.group(3)
            m = re.search(r"Starting minecraft server version (\S+)", head)
            if m:
                self.facts.setdefault("minecraft", m.group(1))
            m = re.search(r"Loading server plugin (\S+) v(\S+)", head)
            if m:
                self.facts["plugins"].append(f"{m.group(1)} {m.group(2)}")

            m = re.search(r"Could not load (?:plugin )?'(?:plugins/)?([^']+)' in (?:folder )?'", head)
            if m:
                load_fail_jar[i] = m.group(1)
                for j in range(i + 1, min(i + 3, len(records))):
                    load_fail_jar.setdefault(j, m.group(1))

            if "You need to agree to the EULA" in text:
                self.add("eula", "fatal", "The Minecraft EULA has not been accepted", None, rec,
                         "The server stops right after the first start until eula.txt says eula=true.",
                         ["Read https://aka.ms/MinecraftEULA", "Set eula=true in eula.txt and start again."])

            m = re.search(r"requires running the server with Java (\d+) or above", text)
            if m:
                self.add("java-too-old", "fatal", f"Java is too old: this server needs Java {m.group(1)}+", None, rec,
                         "Paper checks the Java version before starting.",
                         [f"Install Java {m.group(1)} (for example Eclipse Temurin {m.group(1)}).",
                          "Make sure the start script calls the new java (run: java -version)."])

            m = re.search(r"class file version (\d+)\.\d+\), this version of the Java Runtime only recognizes "
                          r"class file versions up to (\d+)", text)
            if m:
                need, have = java_for_class_version(m.group(1)), java_for_class_version(m.group(2))
                jar = load_fail_jar.get(i) or self._plugin_in(text)
                if jar:
                    self.add("plugin-java", "error", f"{jar} needs Java {need}, the server runs Java {have}", jar, rec,
                             "The plugin was compiled for a newer Java than the one running the server.",
                             [f"Run the server on Java {need} or newer if the server version supports it.",
                              "Or download a build of the plugin made for your Java and server version."])
                else:
                    self.add("java-too-old", "fatal", f"Java is too old: needs Java {need}, found Java {have}", None, rec,
                             "The server jar was compiled for a newer Java than the one that ran it.",
                             [f"Install Java {need} or newer and point the start script at it.",
                              "Check with: java -version"])

            if re.search(r"FAILED TO BIND TO PORT|Failed to bind to port|Address already in use", text):
                self.add("port", "fatal", "The server port is already in use", None, rec,
                         "Another program, often an old copy of this server that is still running, holds the port.",
                         ["Find it: ss -ltnp | grep 25565 (Linux) or netstat -ano | findstr 25565 (Windows).",
                          "Stop the old process, or change server-port in server.properties.",
                          "On a host panel, make sure server-ip is empty or matches the address you were given."])

            if "Invalid plugin.yml" in text or "InvalidDescriptionException" in text:
                pos = re.search(r"line (\d+), column (\d+)", text)
                jar = self._plugin_in(head)
                where = f" (YAML error at line {pos.group(1)}, column {pos.group(2)})" if pos else ""
                self.add("plugin-yml", "error", f"A plugin has a broken plugin.yml{where}", jar, rec,
                         "The plugin's description file cannot be read, so the plugin is skipped.",
                         ["If it is your plugin, fix the YAML in src/main/resources/plugin.yml.",
                          "If not, re-download the jar; a half downloaded or wrong file also causes this.",
                          "Find the jar: for j in plugins/*.jar; do unzip -p \"$j\" plugin.yml >/dev/null 2>&1 || echo \"$j\"; done"])


            jar = load_fail_jar.get(i)
            m = re.search(r"Unknown/missing dependency plugins: \[([^\]]*)\]\. Please download and install these "
                          r"plugins to run '([^']+)'", text)
            if m:
                self.add("dependency", "error", f"{m.group(2)} needs {m.group(1)}, which is not installed", m.group(2), rec,
                         "The plugin lists a required dependency that is missing from the plugins folder.",
                         [f"Install {m.group(1)} (a version for your server) into plugins/ and restart.",
                          "If you do not use the plugin, remove its jar."])

            m = re.search(r"Could not load plugin '(\S+) v(\S+)' as it is not marked as supporting Folia", head)
            if m:
                self.add("folia-unsupported", "error", f"{m.group(1)} {m.group(2)} does not support Folia", m.group(1), rec,
                         "Folia only loads plugins with folia-supported: true. Most plugins use the old "
                         "BukkitScheduler and global state, which are not safe on Folia's region threads.",
                         ["Look for a Folia build of the plugin, or a Folia compatible alternative.",
                          "Do not just add folia-supported: true to someone else's plugin; it will break at runtime.",
                          "If many of your plugins lack Folia support, run Paper instead."])

            m = re.search(r"Unsupported API version (\S+)", text)
            if m:
                name = jar or self._plugin_in(text)
                self.add("api-version", "error", f"{name or 'A plugin'} was built for a newer server (api-version {m.group(1)})",
                         name, rec, "The plugin targets a newer Minecraft API than this server provides.",
                         ["Update the server to the version the plugin supports,",
                          "or download an older release of the plugin made for your version."])

            m = re.search(r"Cannot find main class `([^']+)'", text)
            if m:
                self.add("main-class", "error", f"{jar or 'A plugin'} has no main class {m.group(1)}", jar, rec,
                         "The jar is not a working plugin for this server: often a Velocity, BungeeCord or Fabric jar "
                         "put in the wrong place, a library, or a broken download.",
                         ["Check the download page: is this the Paper/Spigot build of the plugin?",
                          "Proxy plugins go in the proxy's plugins folder, mods need a mod loader.",
                          "Re-download the jar."])

            m = re.search(r"Ambiguous plugin name '([^']+)' for files '([^']+)' and '([^']+)'", head)
            if m:
                self.add("duplicate", "error", f"Two jars for the same plugin {m.group(1)}", m.group(1), rec,
                         f"Both {m.group(2)} and {m.group(3)} contain {m.group(1)}. Only one is loaded.",
                         ["Delete the older jar and keep one copy."])

            m = re.search(r"Error occurred while enabling (\S+) v(\S+)", head)
            if m:
                first, cause = exception_summary(rec.lines)
                frame_jar, frame = culprit_from_frames(rec.lines)
                detail = cause or first or "unknown error"
                self.add("enable", "error", f"{m.group(1)} {m.group(2)} failed to enable: {detail}", m.group(1), rec,
                         "The plugin threw an exception in onEnable, so it is disabled. Often a config value, a missing "
                         "database or a version mismatch.",
                         [f"Read the message above and check plugins/{m.group(1)}/config.yml.",
                          "Update the plugin to a build for your server version.",
                          f"Code location: {frame}" if frame else "Report it to the plugin author with the full log."],
                         line=head)

            m = re.search(r"Unhandled exception executing command '([^']+)' in plugin (\S+) v(\S+)", text)
            if m:
                first, cause = exception_summary(rec.lines)
                self.add("command", "error", f"/{m.group(1)} from {m.group(2)} {m.group(3)} crashed: {cause or first}",
                         m.group(2), rec, "The command handler threw an exception. The server keeps running.",
                         ["Update the plugin.", "Report the stack trace to the plugin author."],
                         line=next((l for l in rec.lines if "Unhandled exception" in l), head))

            m = re.search(r"Task #(\d+) for (\S+) v(\S+) generated an exception", head)
            if m:
                first, cause = exception_summary(rec.lines)
                self.add("task", "error", f"A scheduled task of {m.group(2)} {m.group(3)} failed: {cause or first}",
                         m.group(2), rec, "A repeating or delayed task threw an exception.",
                         ["Update the plugin.", "If it repeats every few seconds it also fills the log; report it."])

            m = re.search(r"Could not pass event (\S+) to (\S+) v(\S+)", head)
            if m:
                first, cause = exception_summary(rec.lines)
                self.add("event", "error", f"{m.group(2)} {m.group(3)} failed handling {m.group(1)}: {cause or first}",
                         m.group(2), rec, "An event listener threw an exception.",
                         ["Update the plugin.", "Report the stack trace to the plugin author."])

            m = re.search(r"Fatal error trying to convert (\S+) v", head)
            # "Unsupported class file version" is reported again, with the jar name, by the
            # "Could not load plugin" record right after it, so only report other causes here.
            if m and "Unsupported class file version" not in text:
                self.add("plugin-convert", "error", f"Paper could not convert the classes of {m.group(1)}", m.group(1),
                         rec, "Paper rewrites plugin classes while loading them, and this jar could not be read.",
                         ["Re-download the plugin; the jar may be damaged.",
                          "Use a plugin build made for your server and Java version."])

            if re.search(r"The server has not responded for (\d+) seconds|The server has stopped responding", head):
                secs = re.search(r"for (\d+) seconds", head)
                culprit, frame = self._dump_culprit(records, i)
                sev = "fatal" if "stopped responding" in head else "error"
                self.add("watchdog", sev,
                         f"Server froze for {secs.group(1) + ' s' if secs else 'a long time'}"
                         + (f", stuck in {culprit}" if culprit else ""), culprit, rec,
                         "The main thread stopped ticking. The thread dump shows what it was doing.",
                         [f"Stuck frame: {frame}" if frame else "Read the 'Server thread' stack in the dump.",
                          "A plugin frame near the top is the usual cause: update or remove that plugin.",
                          "Only vanilla frames: look for huge farms, chunk generation or a slow disk."])

            m = re.search(r"Can't keep up! Is the server overloaded\? Running (\d+)ms or (\d+) ticks behind", head)
            if m:
                ms = int(m.group(1))
                self.facts["cant_keep_up"] = self.facts.get("cant_keep_up", 0) + 1
                self.facts["cant_keep_up_max_ms"] = max(ms, self.facts.get("cant_keep_up_max_ms", 0))
                self.add("overloaded", "warn", "The server could not keep up (lag)", None, rec,
                         "Ticks took longer than 50 ms. Once during startup is normal; repeats are lag.",
                         ["Run /spark tps and a /spark profiler (see the server-lag-fix skill)."])

            m = re.search(r"java\.lang\.OutOfMemoryError: ([^\n]+)", text)
            if m:
                kind = m.group(1).strip()
                fixes = {"Java heap space": ["Raise -Xmx (and -Xms) if the machine has free RAM.",
                                             "If memory climbs over hours, something leaks: run /spark heapsummary."],
                         "Metaspace": ["Usually too many /reload commands or a plugin leaking classes. Restart instead of /reload."],
                         "unable to create native thread": ["The OS thread limit was hit. Check ulimit -u and plugins that create threads."]}
                fix = next((v for k, v in fixes.items() if k in kind), ["Give the server more memory or find the leak with /spark heapsummary."])
                self.add("oom", "fatal", f"Out of memory: {kind}", self._plugin_in(text), rec,
                         "The JVM ran out of memory. After this the server is unstable.", fix)

            if re.search(r"(Failed to (read|load|save) chunk|Couldn't load chunk|Couldn't save chunk|"
                         r"[Rr]egion file .* (is truncated|corrupt)|Failed to read PersistentEntitySectionStorage|"
                         r"Exception reading .*\.mca)", head) and rec.level in ("ERROR", "WARN", "FATAL", ""):
                self.add("chunk", "error", "Chunk or region file problem", None, rec,
                         "A region file could not be read or written. Often a full disk, a hard kill, or a backup "
                         "copied while the server was writing.",
                         ["Check free disk space (df -h).", "Stop the server and restore that region file from a backup.",
                          "Never copy the world while the server runs without save-off (world-backup-restore skill)."])

            if "Exception in server tick loop" in head or ("Encountered an unexpected exception" in head and rec.level in ("ERROR", "FATAL")):
                first, cause = exception_summary(rec.lines)
                culprit, frame = culprit_from_frames(rec.lines)
                self.add("tick-loop", "fatal", f"The server crashed: {cause or first or 'see crash report'}", culprit, rec,
                         "An exception escaped the main loop and stopped the server. A crash report was written.",
                         [f"First non server frame: {frame}" if frame else "Open the crash report for the full trace.",
                          "Update or remove the plugin or mod named there; otherwise check the crash report below."])

            # Data packs and world data (vanilla messages, so they also show up on Paper, Fabric, NeoForge)
            m = re.search(r"Couldn't load tag (\S+) as it is missing following references: (.+?)(?: \(from ([^)]+)\))?$", head)
            if m:
                self.add("datapack-tag", "error", f"Tag {m.group(1)} points to missing entries: {m.group(2)}",
                         m.group(3), rec, "A data pack tag lists an item, block or function that does not exist in "
                         "this Minecraft version, so the whole tag is dropped.",
                         ["Fix or remove the listed ids (check spelling and the Minecraft version).",
                          "Use {\"id\": \"...\", \"required\": false} for entries that may be missing."])
            m = re.search(r"Failed to load function (\S+)", head)
            if m:
                where = re.search(r"Whilst parsing command on line (\d+): ([^\n]+?)(?: See below|$)", text)
                detail = f" (line {where.group(1)}: {where.group(2).strip()})" if where else ""
                self.add("datapack-function", "error", f"Function {m.group(1)} has a syntax error{detail}", None, rec,
                         "The whole function is skipped, so /function says 'Unknown function'.",
                         ["Open data/<namespace>/function/<path>.mcfunction and fix that line.",
                          "Commands in functions have no leading /. Test the line in the console first."])
            m = re.search(r"Errors in element ([\w.-]+:[\w./-]+):", text)
            if m or ("Failed to load registries due to errors" in text and
                     not any(f["id"] == "datapack-registry" for f in self.findings)):
                cause = re.search(r"Caused by: [\w.$]+: (.+)", text)
                self.add("datapack-registry", "fatal",
                         f"A data pack file cannot be parsed{f': {m.group(1)}' if m else ''}", None, rec,
                         "Registry files (predicates, loot tables, enchantments, worldgen...) are checked at startup. "
                         "One bad file stops the server from loading the world."
                         + (f" Parser says: {cause.group(1)[:160]}" if cause else ""),
                         ["Fix the named file. 'No key type' means the file uses the pre 26.3 syntax "
                          "('condition' instead of 'type').",
                          "Or start once with --safeMode (vanilla data only), then remove the pack from world/datapacks."])
            if "Failed to load datapacks, can't proceed with server load" in head:
                self.add("datapack-fatal", "fatal", "The server refused to start because of a data pack", None, rec,
                         "A data pack in world/datapacks has an error that blocks loading.",
                         ["Read the error just above this line in the log.",
                          "Move the newest pack out of world/datapacks, or start with --safeMode to check."])
            m = re.search(r"Failed to read pack (\S+) metadata", head)
            if m:
                self.add("datapack-meta", "error", f"Data pack {m.group(1)} has a broken pack.mcmeta", m.group(1), rec,
                         "pack.mcmeta is missing, not valid JSON, or at the wrong level in the zip.",
                         ["pack.mcmeta must be at the top of the zip or folder, next to data/."])
            if "Failed to load world data. World files may be corrupted" in head:
                self.add("world-corrupt", "fatal", "level.dat could not be read: the world may be corrupted", None, rec,
                         "The main world file is damaged, often after a crash during save or a full disk.",
                         ["Stop the server and copy the world folder somewhere safe first.",
                          "Try level.dat_old: rename level.dat to level.dat.broken and level.dat_old to level.dat.",
                          "Otherwise restore the world from a backup (world-backup-restore skill)."])
            if "YOU ARE RUNNING THIS SERVER AS AN ADMINISTRATIVE OR ROOT USER" in head:
                self.add("root", "warn", "The server runs as root", None, rec,
                         "A plugin bug or exploit would get full control of the machine.",
                         ["Create a 'minecraft' user, chown the server folder to it and run the server as that user."])

            # Velocity proxy
            if "did not send a forwarding request to the proxy" in text or "modern-forwarding-failed" in text:
                self.add("velocity-forwarding", "error", "Backend is not set up for Velocity modern forwarding", None, rec,
                         "Velocity uses modern forwarding but the backend server does not answer it.",
                         ["On the backend: config/paper-global.yml proxies.velocity.enabled: true and the same secret "
                          "as forwarding.secret, then restart it (see velocity-proxy-setup)."])
            m = re.search(r"(\S+): unable to connect to server (\S+)", head)
            if m and "Backend server is online-mode!" not in text:
                self.add("velocity-backend", "error", f"Proxy could not reach backend {m.group(2)}", m.group(2), rec,
                         "The backend is down, the address in velocity.toml is wrong, or a firewall blocks it.",
                         ["Check the [servers] address and port in velocity.toml.",
                          "Make sure the backend is running and listening on that port."])
            m = re.search(r"(?:connecting to|connect to) (\S+): Unable to verify player details", head)
            if m:
                server = m.group(1)
                self.add("velocity-secret-mismatch", "error",
                         f"Forwarding secret mismatch{f' on backend {server}' if server else ''}", server, rec,
                         "The backend rejected the forwarded login because its proxies.velocity.secret differs "
                         "from the proxy's forwarding.secret.",
                         ["Copy the exact contents of forwarding.secret into config/paper-global.yml "
                          "proxies.velocity.secret on every backend, then restart the backend."])
            if "Backend server is online-mode!" in text:
                server = re.search(r"\] \S+ -> (\S+):", head) or re.search(r"connect to server (\S+)", head)
                self.add("velocity-backend-online", "error", "A backend server still has online-mode=true",
                         server.group(1) if server else None, rec,
                         "Behind Velocity the proxy logs players in. A backend in online mode asks for encryption, "
                         "Velocity refuses, and players see 'Unable to connect you to <server>'.",
                         ["Set online-mode=false in that backend's server.properties and restart it.",
                          "Keep proxies.velocity.online-mode in paper-global.yml equal to online-mode in velocity.toml.",
                          "Firewall the backend port so nobody can join it directly."])
            if "The proxy is running in offline mode!" in head:
                self.add("velocity-offline", "warn", "The Velocity proxy runs in offline mode", None, rec,
                         "Anyone can join with any name, including an admin's, unless an auth plugin protects the network.",
                         ["Set online-mode = true in velocity.toml unless you run a cracked network with an auth plugin."])
            if "You don't have a forwarding secret set" in text or "forwarding-secret file must not be empty" in text:
                self.add("velocity-secret", "fatal", "Velocity has no forwarding secret", None, rec,
                         "Modern forwarding needs a shared secret.",
                         ["Put a long random string in forwarding.secret next to velocity.toml."])

            # Fabric and NeoForge
            m = re.search(r"Mixin apply (?:for mod (\S+) )?failed ([\w.-]+\.json)", text) or \
                re.search(r"Mixin transformation of \S+ failed", text) or re.search(r"MixinApplyError", text)
            if m:
                from_mod = re.search(r"from mod ([\w-]+)\]", text)
                mod = (from_mod.group(1) if from_mod else None) or \
                      (m.group(1) if m.lastindex and m.group(1) else None) or self._mod_from_mixin(text)
                self.add("mixin", "fatal", f"A mod's mixin failed to apply{f' ({mod})' if mod else ''}", mod, rec,
                         "A mod is not compatible with this Minecraft version or with another mod.",
                         ["Update the named mod to a build for your exact Minecraft version.",
                          "If it still fails, remove mods one by one (start with recently added ones)."])
            if "Incompatible mods found!" in text or "Incompatible mod set!" in text:
                reqs = re.findall(r"Mod '([^']+)' \(([^)]+)\) [\w.+-]+ requires (.+)", text)
                culprit = reqs[0][0] if reqs else None
                self.add("mod-deps", "fatal", "Fabric found incompatible or missing mods", culprit, rec,
                         "A mod needs another mod or a different version of it.",
                         [f"{name} requires {req.strip()}" for name, _, req in reqs[:5]] or
                         ["Read the list under 'Incompatible mods found!' and install what it asks for."])
            if re.search(r"Missing or unsupported mandatory dependencies", text):
                mods = re.findall(r"Mod ID: '([^']+)', Requested by: '([^']+)'", text)
                self.add("mod-deps", "fatal", "NeoForge: a mod is missing a required dependency",
                         mods[0][1] if mods else None, rec, "A mod needs another mod that is not installed.",
                         [f"Install {dep} (needed by {by})" for dep, by in mods[:5]] or ["Install the listed mods."])

    def _plugin_in(self, text):
        m = re.search(r"Could not load (?:plugin )?'(?:plugins/)?([^']+)'", text)
        if m:
            return m.group(1)
        jar, _ = culprit_from_frames(text.splitlines())
        return jar

    def _mod_from_mixin(self, text):
        m = re.search(r"([a-z0-9_]+)(?:\.client)?\.mixins?\.json", text)
        return m.group(1) if m else None

    def _dump_culprit(self, records, i):
        """Find the first plugin frame in the Server thread part of a watchdog dump."""
        in_server_thread = False
        for rec in records[i:i + 400]:
            body = rec.head.split("]: ", 1)[-1]
            if "Current Thread: Server thread" in body or body.strip() == "Server thread dump":
                in_server_thread = True
                continue
            if in_server_thread and body.startswith("Current Thread:"):
                break
            if in_server_thread:
                m = DUMP_FRAME.match(body.strip())
                if m:
                    jar = jar_name(m.group("loader"), None)
                    if jar:
                        return jar, body.strip()
                    cls = m.group("cls")
                    if "." in cls and not cls.startswith(SERVER_PACKAGES):
                        return ".".join(cls.split(".")[:3]), body.strip()
                if "DO NOT REPORT THIS TO PAPER" in body and rec is not records[i] and in_server_thread:
                    break
        return None, None

    # ------------------------------------------------------------ crash report
    def scan_crash_report(self, text, source):
        rec = Record(1, text.splitlines()[0] if text else "", source)
        rec.lines = text.splitlines()
        desc = re.search(r"^Description: (.+)$", text, re.M)
        lines = text.splitlines()
        first = next((l.strip() for l in lines if re.match(r"^[\w$.]+(Exception|Error)\b", l.strip())), None)
        causes = [l.strip()[len("Caused by: "):] for l in lines if l.strip().startswith("Caused by: ")]
        culprit, frame = culprit_from_frames(lines)
        suspected = re.search(r"Suspected Mods?:\s*(.+?)(?:\n\S|\n\n)", text, re.S)
        if suspected:
            names = [s.strip() for s in suspected.group(1).strip().splitlines() if s.strip()]
            if names and names[0].lower() not in ("none", "unknown"):
                culprit = names[0]
        if not culprit:
            mod = self._mod_from_mixin(text)
            if mod:
                culprit = mod
        m = re.search(r"Minecraft Version: (\S+)", text)
        if m:
            self.facts.setdefault("minecraft", m.group(1))
        m = re.search(r"Java Version: ([\d.]+)", text)
        if m:
            self.facts.setdefault("java", m.group(1))
        m = re.search(r"Running: (.+?) version (\S+)", text)
        if m:
            self.facts.setdefault("server", f"{m.group(1)} {m.group(2)}")
        cause = causes[-1] if causes else first
        title = f"Crash report: {desc.group(1).strip() if desc else 'server crashed'}"
        explain = f"Exception: {first}" + (f"; root cause: {cause}" if cause and cause != first else "")
        fixes = []
        if cause and re.search(r"Address already in use|bind", cause, re.I):
            fixes.append("The port is in use: stop the other server process or change server-port.")
        if culprit:
            fixes.append(f"Most likely culprit: {culprit}. Update it to a build for your version or remove it and test.")
        if frame:
            fixes.append(f"First non server frame: {frame}")
        if not fixes:
            fixes.append("Only server frames: check recent world changes, data packs and the full log before this time.")
        self.add("crash-report", "fatal", title, culprit, rec, explain, fixes, line=desc.group(0) if desc else None)
        # A crash report embeds the same exception text: run the log rules on it too.
        self.scan_records([rec])

    def scan_text(self, text, source):
        self.facts["sources"].append(source)
        if text.lstrip().startswith("---- Minecraft Crash Report ----"):
            self.scan_crash_report(text, source)
        elif re.search(r"^# A fatal error has been detected by the Java Runtime Environment", text, re.M):
            rec = Record(1, "A fatal error has been detected by the Java Runtime Environment", source)
            prob = re.search(r"^# Problematic frame:\n# (.+)$", text, re.M)
            self.add("jvm-crash", "fatal", "The Java VM itself crashed (hs_err file)", None, rec,
                     f"Problematic frame: {prob.group(1) if prob else 'see the file'}",
                     ["Update Java to the latest patch release.",
                      "Remove experimental JVM flags and native libraries plugins added.",
                      "Check RAM with memtest if it repeats at random places."])
        else:
            self.scan_records(split_records(text, source))


def collect_inputs(paths):
    out = []
    for p in paths:
        if p == "-":
            out.append(("stdin", sys.stdin.read()))
        elif os.path.isdir(p):
            log = os.path.join(p, "logs", "latest.log")
            if os.path.isfile(log):
                out.append((os.path.relpath(log), None))
            crashes = sorted(glob.glob(os.path.join(p, "crash-reports", "*.txt")), key=os.path.getmtime)
            if crashes:
                out.append((os.path.relpath(crashes[-1]), None))
            for hs in sorted(glob.glob(os.path.join(p, "hs_err_pid*.log")), key=os.path.getmtime)[-1:]:
                out.append((os.path.relpath(hs), None))
            if not out:
                raise SystemExit(f"error: no logs/latest.log or crash-reports in {p}")
        elif os.path.isfile(p):
            out.append((p, None))
        else:
            raise SystemExit(f"error: {p} not found")
    result = []
    for name, text in out:
        if text is None:
            if name.endswith(".gz"):
                import gzip
                with gzip.open(name, "rt", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            else:
                with open(name, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
        result.append((name, text))
    return result


def render(doc):
    f = doc.facts
    head = []
    if f.get("server") or f.get("minecraft"):
        head.append(f"Server: {f.get('server', '?')} (Minecraft {f.get('minecraft', '?')})"
                    + (f", Java {f['java']}" if f.get("java") else ""))
    if f.get("plugins"):
        head.append(f"Plugins loaded: {len(f['plugins'])} ({', '.join(f['plugins'][:12])}"
                    + (", ..." if len(f["plugins"]) > 12 else "") + ")")
    out = ["Log doctor: " + ", ".join(f["sources"])] + head + [""]
    if not doc.findings:
        out.append("No known problems found. If the server still misbehaves, share the full log.")
        return "\n".join(out)
    for n, item in enumerate(sorted(doc.findings, key=lambda x: (SEVERITY_ORDER[x["severity"]], x["line"])), 1):
        times = f" (x{item['count']})" if item["count"] > 1 else ""
        out.append(f"{n}. [{item['severity'].upper()}] {item['title']}{times}")
        if item["culprit"]:
            out.append(f"   Culprit: {item['culprit']}")
        out.append(f"   Where: {item['file']} line {item['line']}: {item['evidence'][:160]}")
        out.append(f"   Why: {item['explain']}")
        for fix in item["fix"]:
            out.append(f"   - {fix}")
        out.append("")
    worst = sorted(doc.findings, key=lambda x: SEVERITY_ORDER[x["severity"]])[0]
    out.append(f"Start with #1: {worst['title']}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Explain Minecraft server crashes and errors.")
    ap.add_argument("paths", nargs="+", help="server folder, log files, crash reports, or - for stdin")
    ap.add_argument("--json", action="store_true", help="print JSON")
    args = ap.parse_args(argv)
    doc = Doctor()
    for name, text in collect_inputs(args.paths):
        doc.scan_text(text, name)
    if args.json:
        print(json.dumps({"facts": doc.facts, "findings": doc.findings}, indent=2))
    else:
        print(render(doc))
    return 1 if any(f["severity"] == "fatal" for f in doc.findings) else 0


if __name__ == "__main__":
    sys.exit(main())
