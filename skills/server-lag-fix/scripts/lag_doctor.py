#!/usr/bin/env python3
"""Find lag risks in a Minecraft server's config files or in a spark report.

Reads the files Paper, Purpur and Spigot servers use (server.properties,
bukkit.yml, spigot.yml, config/paper-global.yml, config/paper-world-defaults.yml
and per world paper-world.yml) and flags values that are known to cost
performance or that are unsafe. It can also read the JSON of a spark report
(the viewer link with ?raw=1 added), which contains TPS, MSPT, entity counts,
JVM flags and a copy of the same config files.

Usage:
  lag_doctor.py SERVER_DIR                 check config files (and logs/latest.log)
  lag_doctor.py --spark report.json        check a saved spark report
  lag_doctor.py SERVER_DIR --json          machine readable output
  lag_doctor.py SERVER_DIR --min-severity warn

Save a spark report like this (replace the code with yours):
  curl -s "https://spark.lucko.me/AbCdEf1234?raw=1" -o spark.json

Severity: high (fix now), warn (likely costs TPS), tip (optional tuning).
Only the Python standard library is needed. PyYAML is used when installed.
"""
import argparse
import glob
import json
import os
import re
import sys

SEVERITY_ORDER = {"high": 0, "warn": 1, "tip": 2}


# ---------------------------------------------------------------- YAML subset
def _scalar(text):
    text = text.strip()
    if text == "" or text in ("~", "null", "Null", "NULL"):
        return None
    if text[0] in "'\"" and text[-1] == text[0] and len(text) >= 2:
        inner = text[1:-1]
        return inner.replace("''", "'") if text[0] == "'" else inner.replace('\\"', '"')
    if text in ("true", "True", "TRUE"):
        return True
    if text in ("false", "False", "FALSE"):
        return False
    if text.startswith("[") and text.endswith("]"):
        body = text[1:-1].strip()
        return [_scalar(p) for p in _split_flow(body)] if body else []
    if text.startswith("{") and text.endswith("}"):
        body = text[1:-1].strip()
        out = {}
        for part in _split_flow(body) if body else []:
            k, _, v = part.partition(":")
            out[_scalar(k)] = _scalar(v)
        return out
    if re.fullmatch(r"[-+]?\d+", text):
        return int(text)
    if re.fullmatch(r"[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?", text):
        return float(text)
    return text


def _split_flow(body):
    parts, depth, cur, quote = [], 0, "", None
    for ch in body:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _strip_comment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"" and (i == 0 or line[i - 1] in " \t:[{,-"):
            quote = ch  # a quote only opens at the start of a scalar (I'm is not a quote)
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _split_key(content):
    """Split 'key: value' at the first colon outside quotes. Returns (key, rest) or None."""
    quote = None
    for i, ch in enumerate(content):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"" and i == 0:
            quote = ch
        elif ch == ":" and (i + 1 == len(content) or content[i + 1] == " "):
            return _scalar(content[:i]), content[i + 1:].strip()
    return None


def mini_yaml(text):
    """Parse the block YAML that Bukkit, Spigot and Paper write. Not a full YAML parser."""
    lines = []
    for raw in text.splitlines():
        if raw.strip() in ("---", "..."):
            continue
        line = _strip_comment(raw)
        if line.strip():
            lines.append((len(line) - len(line.lstrip(" ")), line.strip()))
    pos = 0

    def parse_block(indent):
        nonlocal pos
        if pos >= len(lines):
            return None
        if lines[pos][1].startswith("- ") or lines[pos][1] == "-":
            return parse_list(lines[pos][0])
        return parse_map(indent)

    def parse_map(indent):
        nonlocal pos
        out = {}
        while pos < len(lines) and lines[pos][0] == indent and not lines[pos][1].startswith("- "):
            kv = _split_key(lines[pos][1])
            pos += 1
            if kv is None:
                continue
            key, rest = kv
            if rest in ("", "|", ">", "|-", ">-"):
                if pos < len(lines) and (lines[pos][0] > indent or
                                         (lines[pos][0] == indent and lines[pos][1].startswith("- "))):
                    out[key] = parse_block(lines[pos][0])
                else:
                    out[key] = None
            else:
                # plain multi-line scalars continue on deeper indented lines
                while (pos < len(lines) and lines[pos][0] > indent and rest[:1] not in ("'", '"', "[", "{")
                       and not lines[pos][1].startswith("- ") and _split_key(lines[pos][1]) is None):
                    rest += " " + lines[pos][1]
                    pos += 1
                out[key] = _scalar(rest)
        return out

    def parse_list(indent):
        nonlocal pos
        out = []
        while pos < len(lines) and lines[pos][0] == indent and (lines[pos][1].startswith("- ") or lines[pos][1] == "-"):
            item = lines[pos][1][1:].strip()
            pos += 1
            if not item:
                out.append(parse_block(lines[pos][0]) if pos < len(lines) and lines[pos][0] > indent else None)
                continue
            kv = _split_key(item)
            if kv is not None and not item.startswith(("'", '"', "[", "{")):
                # "- key: value" starts a map inside the list
                child_indent = indent + 2
                lines.insert(pos, (child_indent, item))
                out.append(parse_map(child_indent))
            else:
                out.append(_scalar(item))
        return out

    result = parse_block(lines[0][0]) if lines else {}
    return result if result is not None else {}


def load_yaml(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(text)
    except ImportError:
        data = mini_yaml(text)
    except Exception as exc:  # broken YAML is itself a finding
        raise ValueError(f"{path}: invalid YAML ({exc})")
    return data if isinstance(data, dict) else {}


def load_properties(path):
    out = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith(("#", "!")):
                continue
            key, sep, value = line.partition("=")
            if sep:
                out[key.strip()] = value.strip().replace("\\:", ":")
    return out


# ---------------------------------------------------------------- helpers
def get(data, dotted, default=None):
    cur = data
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def num(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(value) if "." in str(value) else int(str(value).strip())
    except ValueError:
        return None


def truthy(value):
    return value is True or str(value).strip().lower() == "true"


class Report:
    def __init__(self):
        self.findings = []
        self.facts = {}

    def add(self, severity, where, key, value, message, fix):
        self.findings.append({"severity": severity, "file": where, "key": key,
                              "value": value, "message": message, "fix": fix})


# ---------------------------------------------------------------- rules
def check_properties(r, props, proxied):
    vd = num(props.get("view-distance"))
    sd = num(props.get("simulation-distance"))
    if vd is not None:
        if vd > 16:
            r.add("high", "server.properties", "view-distance", vd,
                  "Very high view distance. The chunks each player keeps loaded grow with the square of this value.",
                  "Use 8 to 10. Paper can send extra visual distance cheaply, so 10 rarely needs raising.")
        elif vd > 12:
            r.add("warn", "server.properties", "view-distance", vd,
                  "High view distance costs RAM, chunk loading and network for every player.",
                  "Try 8 to 10 and keep simulation-distance lower than view-distance.")
    if sd is not None:
        if sd > 10:
            r.add("warn", "server.properties", "simulation-distance", sd,
                  "Entities, redstone and crops tick in this many chunks around every player.",
                  "4 to 6 is enough for most servers and is the biggest single TPS win on busy servers.")
        elif sd >= 8:
            r.add("tip", "server.properties", "simulation-distance", sd,
                  "Default simulation distance. Lowering it cuts entity and redstone ticking.",
                  "Try 6. Farms still work while a player is nearby.")
        if vd is not None and sd > vd:
            r.add("tip", "server.properties", "simulation-distance", sd,
                  "simulation-distance is above view-distance, players cannot see the extra ticking chunks.",
                  "Set simulation-distance to view-distance or lower.")
    online = props.get("online-mode")
    if online is not None and not truthy(online) and not proxied:
        r.add("high", "server.properties", "online-mode", online,
              "online-mode is off and no proxy forwarding is set up. Anyone can join with any name, including an operator's.",
              "Set online-mode=true, or configure Velocity modern forwarding (see the velocity-proxy-setup skill).")
    if truthy(props.get("enable-rcon")):
        pw = props.get("rcon.password") or ""
        if not pw:
            r.add("high", "server.properties", "rcon.password", "(empty)",
                  "RCON is enabled with an empty password.",
                  "Set a long random rcon.password and never open the RCON port in the firewall.")
        elif len(pw) < 12:
            r.add("warn", "server.properties", "rcon.password", "(short)",
                  "RCON password is short. RCON gives full console access.",
                  "Use 20 or more random characters and keep the RCON port closed to the internet.")
    if truthy(props.get("management-server-enabled")):
        host = props.get("management-server-host", "localhost")
        if host not in ("localhost", "127.0.0.1", "::1"):
            r.add("high", "server.properties", "management-server-host", host,
                  "The management server listens on a public address. It can control the server.",
                  "Bind it to localhost, keep TLS on and use a strong secret.")
    ebr = num(props.get("entity-broadcast-range-percentage"))
    if ebr is not None and ebr > 100:
        r.add("tip", "server.properties", "entity-broadcast-range-percentage", ebr,
              "Entities are sent to players from further away than vanilla.",
              "Keep 100 or lower unless players need it.")


BUKKIT_SPAWN_DEFAULTS = {"monsters": 70, "animals": 10, "water-animals": 5, "water-ambient": 20,
                         "water-underground-creature": 5, "axolotls": 5, "ambient": 15}


def check_bukkit(r, bukkit):
    for key, default in BUKKIT_SPAWN_DEFAULTS.items():
        value = num(get(bukkit, f"spawn-limits.{key}"))
        if value is not None and value > default:
            r.add("warn", "bukkit.yml", f"spawn-limits.{key}", value,
                  f"Spawn limit is above the vanilla {default}. More mobs means more entity ticking.",
                  f"Go back to {default} or lower.")
    monsters = num(get(bukkit, "spawn-limits.monsters"))
    if monsters == 70:
        r.add("tip", "bukkit.yml", "spawn-limits.monsters", monsters,
              "Vanilla monster cap. Busy servers often lower it.",
              "50 keeps the world feeling alive with fewer mobs to tick.")
    autosave = num(get(bukkit, "ticks-per.autosave"))
    if autosave is not None:
        if autosave < 0:
            r.add("warn", "bukkit.yml", "ticks-per.autosave", autosave,
                  "Autosave is off. A crash loses everything since the last manual save.",
                  "Use 6000 (5 minutes), the default.")
        elif 0 < autosave < 1200:
            r.add("warn", "bukkit.yml", "ticks-per.autosave", autosave,
                  "Autosave runs more than once a minute, which causes regular lag spikes.",
                  "Use 6000 (5 minutes), the default.")
    gc = num(get(bukkit, "chunk-gc.period-in-ticks"))
    if gc is not None and gc <= 0:
        r.add("warn", "bukkit.yml", "chunk-gc.period-in-ticks", gc,
              "Chunk garbage collection is off, unused chunks may stay loaded.",
              "Use 600, the default.")


SPIGOT_ACTIVATION = {"animals": 32, "monsters": 32, "raiders": 64, "misc": 16, "water": 16,
                     "villagers": 32, "flying-monsters": 32}
SPIGOT_TRACKING = {"players": 128, "animals": 96, "monsters": 96, "misc": 96, "display": 128, "other": 64}


def check_spigot_world(r, ws, label):
    where = f"spigot.yml ({label})"
    for key, default in SPIGOT_ACTIVATION.items():
        value = num(get(ws, f"entity-activation-range.{key}"))
        if value is not None and value > default:
            r.add("warn", where, f"entity-activation-range.{key}", value,
                  f"Entities of this type run full AI further away than the default {default} blocks.",
                  f"Use {default} or lower.")
    for key, default in SPIGOT_TRACKING.items():
        value = num(get(ws, f"entity-tracking-range.{key}"))
        if value is not None and value > default:
            r.add("warn", where, f"entity-tracking-range.{key}", value,
                  f"Entities are sent to players from further than the default {default} blocks, which costs network and CPU.",
                  f"Use {default} or lower.")
    hopper = num(get(ws, "ticks-per.hopper-transfer"))
    if hopper is not None and hopper < 8:
        r.add("warn", where, "ticks-per.hopper-transfer", hopper,
              "Hoppers move items faster than vanilla (8 ticks). More hopper work and broken item clocks.",
              "Use 8.")
    tnt = num(get(ws, "max-tnt-per-tick"))
    if tnt is not None and tnt > 100:
        r.add("warn", where, "max-tnt-per-tick", tnt,
              "More TNT can explode per tick than the default 100. TNT cannons can freeze the server.",
              "Use 100 or lower.")
    for key, default in (("item-despawn-rate", 6000), ("arrow-despawn-rate", 1200), ("trident-despawn-rate", 1200)):
        value = num(get(ws, key))
        if value is not None and value > default:
            r.add("warn", where, key, value,
                  f"Dropped entities live longer than the default {default} ticks, so more of them pile up.",
                  f"Use {default} or lower.")
    item_merge = num(get(ws, "merge-radius.item"))
    if item_merge is not None and 0 <= item_merge < 0.5:
        r.add("tip", where, "merge-radius.item", item_merge,
              "Dropped items merge less than the default, so more item entities exist.",
              "Use 0.5 to 2.5.")
    msr = num(get(ws, "mob-spawn-range"))
    if msr is not None and msr > 8:
        r.add("warn", where, "mob-spawn-range", msr,
              "Mobs spawn further from players than the default 8 chunks.",
              "Use 8 or lower, and no more than simulation-distance.")
    if get(ws, "nerf-spawner-mobs") is False:
        r.add("tip", where, "nerf-spawner-mobs", False,
              "Mobs from spawners run full AI. Spawner farms are a common lag source.",
              "Set true if your players use spawner farms (mobs from spawners then have no AI).")
    for key in ("view-distance", "simulation-distance"):
        value = num(get(ws, key))
        if value is not None and value > 12:
            r.add("warn", where, key, value,
                  "This world overrides the distance with a high value.",
                  "Use 'default' or 8 to 10.")


def check_spigot(r, spigot, props, velocity_on):
    worlds = get(spigot, "world-settings") or {}
    for name, ws in worlds.items():
        if isinstance(ws, dict):
            check_spigot_world(r, ws, "default" if name == "default" else f"world {name}")
    bungee = get(spigot, "settings.bungeecord")
    if truthy(bungee) and velocity_on:
        r.add("high", "spigot.yml", "settings.bungeecord", True,
              "BungeeCord forwarding and Velocity modern forwarding are both on. Only one can work.",
              "With Velocity modern forwarding set settings.bungeecord: false.")
    if truthy(bungee) and props and truthy(props.get("online-mode")):
        r.add("warn", "spigot.yml", "settings.bungeecord", True,
              "Behind a BungeeCord style proxy the backend must have online-mode=false, or logins fail.",
              "Set online-mode=false in server.properties and firewall the backend port.")


def check_paper_global(r, pg, props, spigot, from_spark):
    if truthy(get(pg, "proxies.velocity.enabled")):
        secret = get(pg, "proxies.velocity.secret")
        if not from_spark and not secret:
            r.add("high", "config/paper-global.yml", "proxies.velocity.secret", "(empty)",
                  "Velocity forwarding is on but the secret is empty, so every login is refused.",
                  "Copy the contents of the proxy's forwarding.secret file here.")
        if props and truthy(props.get("online-mode")):
            r.add("high", "server.properties", "online-mode", "true",
                  "Velocity forwarding is on, but the backend still has online-mode=true. Velocity refuses it ('Backend server is online-mode!').",
                  "Set online-mode=false on the backend. The proxy does the authentication.")
    rate = num(get(pg, "chunk-loading-basic.player-max-chunk-generate-rate"))
    if rate is not None and rate < 0:
        r.add("tip", "config/paper-global.yml", "chunk-loading-basic.player-max-chunk-generate-rate", rate,
              "No cap on new chunk generation per player. Elytra flights into new land are a classic lag spike.",
              "Pre-generate the world inside a world border (for example with the Chunky plugin).")
    if get(pg, "spark.enabled") is False:
        r.add("tip", "config/paper-global.yml", "spark.enabled", False,
              "The bundled spark profiler is off, so you cannot take /spark reports.",
              "Set it to true.")
    for key in ("allow-piston-duplication", "allow-headless-pistons", "allow-permanent-block-break-exploits"):
        if truthy(get(pg, f"unsupported-settings.{key}")):
            r.add("tip", "config/paper-global.yml", f"unsupported-settings.{key}", True,
                  "An exploit is re-enabled on purpose. Fine for technical servers, but know it is on.",
                  "Leave false unless your players need it.")


def check_paper_world(r, pw, label, defaults_file):
    where = f"{'config/paper-world-defaults.yml' if defaults_file else 'paper-world.yml'} ({label})"
    v = num(get(pw, "chunks.max-auto-save-chunks-per-tick"))
    if v is not None and v > 24:
        r.add("warn", where, "chunks.max-auto-save-chunks-per-tick", v,
              "More chunks are saved per tick than the default 24, which makes autosave spikes bigger.",
              "Use 24 or lower.")
    if get(pw, "entities.spawning.per-player-mob-spawns") is False:
        r.add("warn", where, "entities.spawning.per-player-mob-spawns", False,
              "Mob caps are global instead of per player. Mobs bunch up near AFK farms and spawning costs more.",
              "Set true (the default).")
    v = num(get(pw, "collisions.max-entity-collisions"))
    if v is not None and v > 8:
        r.add("warn", where, "collisions.max-entity-collisions", v,
              "Entities check more collisions than the default 8 per tick. Crowded mob farms get expensive.",
              "Use 8, or 2 on busy servers.")
    if not defaults_file:
        return
    tips = [
        ("chunks.prevent-moving-into-unloaded-chunks", False, True,
         "Players can fly or ride into chunks that are not loaded yet, which forces sync chunk loads."),
        ("environment.optimize-explosions", False, True,
         "Paper's faster explosion math is off. It matters for TNT and creeper heavy servers."),
        ("hopper.ignore-occluding-blocks", False, True,
         "Hoppers check containers behind solid blocks too. True skips that work."),
        ("entities.armor-stands.do-collision-entity-lookups", True, False,
         "Armor stands look for collisions every tick. Most servers do not need it."),
    ]
    for key, bad, good, msg in tips:
        if get(pw, key) is bad:
            r.add("tip", where, key, bad, msg, f"Set {str(good).lower()}.")
    if get(pw, "hopper.disable-move-event") is False:
        r.add("tip", where, "hopper.disable-move-event", False,
              "Every hopper move fires InventoryMoveItemEvent for plugins. Setting true saves a lot on hopper heavy servers.",
              "Set true only if no plugin needs that event (some protection and shop plugins do).")
    impl = get(pw, "misc.redstone-implementation")
    if isinstance(impl, str) and impl.upper() == "VANILLA":
        r.add("tip", where, "misc.redstone-implementation", impl,
              "Vanilla redstone does many redundant block updates.",
              "ALTERNATE_CURRENT is much faster, but update order differs, so test complex contraptions first.")
    if num(get(pw, "tick-rates.mob-spawner")) == 1:
        r.add("tip", where, "tick-rates.mob-spawner", 1,
              "Spawners are ticked every tick.", "2 halves the work with almost no visible change.")
    if num(get(pw, "tick-rates.grass-spread")) == 1:
        r.add("tip", where, "tick-rates.grass-spread", 1,
              "Grass spread is checked every tick.", "4 is a common, invisible saving.")
    limits = get(pw, "chunks.entity-per-chunk-save-limit")
    if isinstance(limits, dict) and limits and all(num(v) == -1 for v in limits.values()):
        r.add("tip", where, "chunks.entity-per-chunk-save-limit", "all -1",
              "No limit on projectiles saved per chunk. Thousands of arrows or XP orbs can make a chunk slow or crash it on load.",
              "Set limits such as arrow: 16, experience_orb: 16, snowball: 8, ender_pearl: 8, fireball: 8, small_fireball: 8.")
    if get(pw, "environment.treasure-maps.enabled") is not False:
        if get(pw, "environment.treasure-maps.find-already-discovered.villager-trade") is False:
            r.add("tip", where, "environment.treasure-maps.find-already-discovered.villager-trade", False,
                  "Villager treasure maps always search for a new, undiscovered structure. On old worlds that search can freeze the server.",
                  "Set true (and loot-tables: true), or disable treasure maps.")
    if truthy(get(pw, "anticheat.anti-xray.enabled")):
        mode = num(get(pw, "anticheat.anti-xray.engine-mode"))
        radius = num(get(pw, "anticheat.anti-xray.update-radius"))
        if mode in (2, 3):
            r.add("tip", where, "anticheat.anti-xray.engine-mode", mode,
                  "Anti-xray modes 2 and 3 cost more CPU and bandwidth than mode 1.",
                  "Use mode 1 unless you need the stronger modes.")
        if radius is not None and radius > 2:
            r.add("warn", where, "anticheat.anti-xray.update-radius", radius,
                  "A larger anti-xray update radius costs CPU on every block change.", "Use 2.")


def check_log(r, path):
    behind, max_ms, watchdog = 0, 0, 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = re.search(r"Can't keep up! Is the server overloaded\? Running (\d+)ms", line)
            if m:
                behind += 1
                max_ms = max(max_ms, int(m.group(1)))
            if "has not responded for" in line or "has stopped responding" in line:
                watchdog += 1
    r.facts["log_cant_keep_up"] = behind
    r.facts["log_watchdog"] = watchdog
    if behind:
        r.add("warn" if max_ms < 10000 else "high", "logs/latest.log", "Can't keep up", f"{behind}x, worst {max_ms} ms",
              "The server fell behind. Short bursts at startup are normal; repeats during play are lag.",
              "Take a spark profile while it happens: /spark profiler start, wait 5 minutes, /spark profiler stop.")
    if watchdog:
        r.add("high", "logs/latest.log", "watchdog", f"{watchdog} lines",
              "The main thread froze long enough for the watchdog to dump threads.",
              "Read the thread dump: the first plugin frame under 'Server thread' is usually the cause (crash-log-doctor skill).")


# ---------------------------------------------------------------- spark report
def check_spark_stats(r, meta):
    ps = meta.get("platformStatistics") or {}
    ss = meta.get("systemStatistics") or {}
    plat = meta.get("platform") or {}
    r.facts["platform"] = f"{plat.get('name', '?')} {plat.get('version', '')}".strip()
    tps = num(get(ps, "tps.last1m"))
    tps5 = num(get(ps, "tps.last5m"))
    if tps is not None:
        r.facts["tps_1m"] = round(tps, 2)
        worst = min(t for t in (tps, tps5) if t is not None)
        if worst < 18:
            r.add("high", "spark", "tps", round(worst, 2), "TPS is well below 20, players feel lag.",
                  "Open the spark viewer and expand the 'Server thread' to find what uses the most time.")
        elif worst < 19.5:
            r.add("warn", "spark", "tps", round(worst, 2), "TPS dips below 20.",
                  "Check MSPT and the heaviest entries in the spark call tree.")
    mean = num(get(ps, "mspt.last1m.mean"))
    p95 = num(get(ps, "mspt.last1m.percentile95"))
    mx = num(get(ps, "mspt.last1m.max"))
    if mean is not None:
        r.facts["mspt_mean"] = round(mean, 1)
        r.facts["mspt_p95"] = round(p95, 1) if p95 is not None else None
        if mean > 50:
            r.add("high", "spark", "mspt.mean", round(mean, 1),
                  "Average tick takes more than 50 ms, so the server cannot hold 20 TPS.",
                  "Reduce simulation-distance and entity counts first, then look at plugins in the spark tree.")
        elif mean > 35:
            r.add("warn", "spark", "mspt.mean", round(mean, 1),
                  "Average tick is above 35 ms. There is little headroom left before TPS drops.",
                  "Find the heaviest part in the spark tree before more players join.")
        if p95 is not None and p95 > 50 and mean <= 50:
            r.add("warn", "spark", "mspt.p95", round(p95, 1),
                  "Some ticks take longer than 50 ms. These are lag spikes even if average TPS looks fine.",
                  "Profile with: /spark profiler start --only-ticks-over 50")
        elif mx is not None and mx > 1000:
            r.add("tip", "spark", "mspt.max", round(mx, 1),
                  "At least one tick took over a second (autosave, a big explosion or chunk generation).",
                  "If it repeats, profile with --only-ticks-over 100.")
    heap_max = num(get(ps, "memory.heap.max"))
    vm_args = str(get(ss, "java.vmArgs") or "")
    r.facts["vm_args"] = vm_args
    xms = re.search(r"-Xms(\d+)([kKmMgG])", vm_args)
    xmx = re.search(r"-Xmx(\d+)([kKmMgG])", vm_args)

    def to_mb(m):
        n, unit = int(m.group(1)), m.group(2).lower()
        return n * 1024 if unit == "g" else n if unit == "m" else n // 1024

    if xmx and xms and to_mb(xms) != to_mb(xmx):
        r.add("tip", "jvm", "-Xms/-Xmx", f"{xms.group(0)} {xmx.group(0)}",
              "Xms and Xmx differ. PaperMC recommends setting both to the same value.",
              "Use the same value for both, for example -Xms6G -Xmx6G.")
    if heap_max is not None and 0 < heap_max < 2 * 1024 ** 3:
        r.add("warn", "jvm", "heap max", f"{heap_max // 1024 ** 2} MB",
              "The heap is under 2 GB. Garbage collection will run often and cause stutters.",
              "Give the server more memory if the machine has it (PaperMC suggests 6 to 10 GB).")
    if vm_args and "UseG1GC" not in vm_args and "UseZGC" not in vm_args and "UseShenandoahGC" not in vm_args:
        r.add("tip", "jvm", "GC flags", "no GC flags",
              "The JVM runs without the recommended G1 flags.",
              "Use the flags from the paper-server-setup skill's start.sh (from the PaperMC API).")
    old = num(get(ps, "gc.G1 Old Generation.total"))
    if old:
        r.add("warn", "jvm", "G1 Old Generation", old,
              "Full (old generation) garbage collections happened. They pause the whole server.",
              "The heap is too small or something leaks memory. Take /spark heapsummary.")
    phys_used = num(get(ss, "memory.physical.used"))
    phys_total = num(get(ss, "memory.physical.total"))
    swap_used = num(get(ss, "memory.swap.used"))
    if phys_used and phys_total and phys_used / phys_total > 0.92:
        r.add("warn", "system", "RAM", f"{phys_used * 100 // phys_total}% used",
              "The machine is almost out of RAM.", "Lower -Xmx or stop other programs.")
    if swap_used and swap_used > 512 * 1024 ** 2:
        r.add("warn", "system", "swap", f"{swap_used // 1024 ** 2} MB used",
              "The machine is using swap. If the JVM heap is swapped out, ticks become very slow.",
              "Make sure -Xmx plus about 1.5 GB fits in RAM.")
    cpu_sys = num(get(ss, "cpu.systemUsage.last1m"))
    cpu_proc = num(get(ss, "cpu.processUsage.last1m"))
    if cpu_sys is not None and cpu_proc is not None and cpu_sys > 0.9 and cpu_sys - cpu_proc > 0.4:
        r.add("warn", "system", "cpu", f"system {cpu_sys:.0%}, server {cpu_proc:.0%}",
              "Other processes on the machine use most of the CPU.", "Move them or give the server its own cores.")
    world = ps.get("world") or {}
    total = num(world.get("totalEntities"))
    r.facts["entities"] = total
    counts = world.get("entityCounts") or {}
    top = sorted(((k, num(v) or 0) for k, v in counts.items()), key=lambda kv: -kv[1])[:5]
    r.facts["top_entities"] = top
    for etype, count in top:
        short = etype.split(":")[-1]
        if short == "item" and count > 1000:
            r.add("warn", "spark", "entities.item", count,
                  "More than 1000 dropped items are loaded.", "Find the farm or clear lag source; lower item-despawn-rate.")
        elif short != "player" and count > 1500:
            r.add("warn", "spark", f"entities.{etype}", count,
                  f"{count} {etype} entities are loaded. Large mob farms or breeders are a top lag source.",
                  "Find them with the hot chunk list below and limit the farm (or use a mob stacking plugin).")
    hot = []
    for w in world.get("worlds") or []:
        for region in w.get("regions") or []:
            for ch in region.get("chunks") or []:
                n = num(ch.get("totalEntities")) or 0
                if n >= 50:
                    kinds = sorted((ch.get("entityCounts") or {}).items(), key=lambda kv: -(num(kv[1]) or 0))[:3]
                    hot.append((n, w.get("name"), ch.get("x"), ch.get("z"), kinds))
    hot.sort(key=lambda h: -h[0])
    r.facts["hot_chunks"] = [{"world": h[1], "chunk": [h[2], h[3]], "block": [h[2] * 16 + 8, h[3] * 16 + 8],
                              "entities": h[0], "top": h[4]} for h in hot[:5]]
    if hot:
        n, wname, x, z, kinds = hot[0]
        r.add("warn" if n >= 100 else "tip", "spark", "hot chunk", f"{n} entities",
              f"Chunk {x},{z} in {wname} holds {n} entities ({', '.join(f'{k} {v}' for k, v in kinds)}).",
              f"Go there (world '{wname}'): /tp @s {x * 16 + 8} ~ {z * 16 + 8}")
    plugins = sorted((v.get("name", k) for k, v in (meta.get("sources") or {}).items() if not v.get("builtIn")))
    r.facts["plugins"] = plugins


def configs_from_spark(meta):
    sc = meta.get("serverConfigurations") or {}
    out = {}

    def parse(value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except ValueError:
                return {}
        return value or {}

    if "server.properties" in sc:
        out["server.properties"] = {k: (str(v).lower() if isinstance(v, bool) else str(v))
                                    for k, v in parse(sc["server.properties"]).items()}
    for name in ("bukkit.yml", "spigot.yml", "purpur.yml"):
        if name in sc:
            out[name] = parse(sc[name])
    paper = parse(sc.get("paper/")) if "paper/" in sc else {}
    if paper:
        out["paper-global.yml"] = paper.get("global.yml") or {}
        out["paper-world-defaults.yml"] = paper.get("world-defaults.yml") or {}
        out["worlds"] = {k[:-4]: v for k, v in paper.items()
                         if k.endswith(".yml") and k not in ("global.yml", "world-defaults.yml") and isinstance(v, dict)}
    return out


def configs_from_dir(root, r):
    out = {"worlds": {}}

    def safe(fn, path):
        try:
            return fn(path)
        except ValueError as exc:
            r.add("high", os.path.relpath(path, root), "yaml", "invalid", str(exc),
                  "Fix the YAML (indentation and quotes) or restore the file from a backup.")
            return {}

    files = {"server.properties": ("server.properties", load_properties),
             "bukkit.yml": ("bukkit.yml", load_yaml),
             "spigot.yml": ("spigot.yml", load_yaml),
             "purpur.yml": ("purpur.yml", load_yaml),
             "paper-global.yml": (os.path.join("config", "paper-global.yml"), load_yaml),
             "paper-world-defaults.yml": (os.path.join("config", "paper-world-defaults.yml"), load_yaml)}
    for key, (rel, fn) in files.items():
        path = os.path.join(root, rel)
        if os.path.isfile(path):
            out[key] = safe(fn, path)
    # Per world overrides: <world>/paper-world.yml (1.21.x) and
    # <world>/dimensions/<ns>/<dim>/paper-world.yml (26.x)
    patterns = [os.path.join(root, "*", "paper-world.yml"),
                os.path.join(root, "*", "dimensions", "*", "*", "paper-world.yml")]
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            label = os.path.relpath(os.path.dirname(path), root).replace(os.sep, "/")
            data = safe(load_yaml, path)
            if data:
                out["worlds"][label] = data
    return out


def run_checks(r, cfg, from_spark=False):
    props = cfg.get("server.properties") or {}
    pg = cfg.get("paper-global.yml") or {}
    spigot = cfg.get("spigot.yml") or {}
    velocity_on = truthy(get(pg, "proxies.velocity.enabled"))
    proxied = velocity_on or truthy(get(spigot, "settings.bungeecord"))
    if props:
        check_properties(r, props, proxied)
    if cfg.get("bukkit.yml"):
        check_bukkit(r, cfg["bukkit.yml"])
    if spigot:
        check_spigot(r, spigot, props, velocity_on)
    if pg:
        check_paper_global(r, pg, props, spigot, from_spark)
    if cfg.get("paper-world-defaults.yml"):
        check_paper_world(r, cfg["paper-world-defaults.yml"], "defaults", True)
    for label, data in (cfg.get("worlds") or {}).items():
        check_paper_world(r, data, label, False)
    r.facts["files"] = sorted(k for k, v in cfg.items() if v and k != "worlds") + sorted(cfg.get("worlds") or {})


# ---------------------------------------------------------------- output
def render(r, title):
    lines = [title]
    f = r.facts
    if "tps_1m" in f or "mspt_mean" in f:
        lines.append(f"TPS (1m): {f.get('tps_1m', '?')}   MSPT mean: {f.get('mspt_mean', '?')} ms"
                     f"   95th percentile: {f.get('mspt_p95', '?')} ms")
    if f.get("entities") is not None:
        top = ", ".join(f"{k} {v}" for k, v in f.get("top_entities", []))
        lines.append(f"Entities loaded: {f['entities']}" + (f" (top: {top})" if top else ""))
    if f.get("hot_chunks"):
        lines.append("Busiest chunks:")
        for h in f["hot_chunks"]:
            lines.append(f"  {h['world']} chunk {h['chunk'][0]},{h['chunk'][1]} (block {h['block'][0]} ~ {h['block'][1]}): "
                         f"{h['entities']} entities")
    if f.get("plugins"):
        lines.append(f"Plugins: {', '.join(f['plugins'])}")
    if f.get("files"):
        lines.append(f"Checked: {', '.join(f['files'])}")
    lines.append("")
    if not r.findings:
        lines.append("No risky values found.")
    for item in sorted(r.findings, key=lambda x: SEVERITY_ORDER[x["severity"]]):
        lines.append(f"{item['severity'].upper():5} {item['file']}: {item['key']} = {item['value']}")
        lines.append(f"      {item['message']}")
        lines.append(f"      Fix: {item['fix']}")
    counts = {s: sum(1 for x in r.findings if x["severity"] == s) for s in SEVERITY_ORDER}
    lines.append("")
    lines.append(f"{counts['high']} high, {counts['warn']} warnings, {counts['tip']} tips. "
                 "Change one thing at a time, restart, and measure again with /spark tps.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find lag risks in Minecraft server configs or a spark report.")
    ap.add_argument("server_dir", nargs="?", help="server folder (with server.properties)")
    ap.add_argument("--spark", help="spark report JSON (viewer URL + ?raw=1)")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--min-severity", choices=list(SEVERITY_ORDER), default="tip")
    args = ap.parse_args(argv)
    if not args.server_dir and not args.spark:
        ap.error("give a server folder, --spark FILE, or both")

    r = Report()
    titles = []
    if args.spark:
        with open(args.spark, encoding="utf-8") as fh:
            data = json.load(fh)
        meta = data.get("metadata", data)
        check_spark_stats(r, meta)
        if not args.server_dir:
            run_checks(r, configs_from_spark(meta), from_spark=True)
        titles.append(f"spark {data.get('type', 'report')} from {r.facts.get('platform', 'unknown server')}")
    if args.server_dir:
        if not os.path.isfile(os.path.join(args.server_dir, "server.properties")):
            print(f"error: no server.properties in {args.server_dir}", file=sys.stderr)
            return 2
        run_checks(r, configs_from_dir(args.server_dir, r))
        log = os.path.join(args.server_dir, "logs", "latest.log")
        if os.path.isfile(log):
            check_log(r, log)
        titles.append(f"server folder {os.path.abspath(args.server_dir)}")

    limit = SEVERITY_ORDER[args.min_severity]
    r.findings = [x for x in r.findings if SEVERITY_ORDER[x["severity"]] <= limit]
    if args.json:
        print(json.dumps({"facts": r.facts, "findings": r.findings}, indent=2, default=str))
    else:
        print(render(r, "Lag doctor: " + " + ".join(titles)))
    return 1 if any(x["severity"] == "high" for x in r.findings) else 0


if __name__ == "__main__":
    sys.exit(main())
