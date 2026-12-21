---
name: paper-server-setup
description: Set up a Minecraft Java server with Paper, Purpur or Folia. Downloads the jar from the official PaperMC (Fill v3) or Purpur API with checksum check, picks the right Java (25 for 26.x, 21 for 1.21.x), handles the EULA, writes a start script with recommended JVM flags and memory sizing, and runs it under systemd or Docker with firewall notes. Use when someone wants to install, update or host a Minecraft server, make a start.sh or start.bat, choose RAM or Aikar style flags, or move a server to a VPS.
license: MIT
compatibility: Python 3.9+ and Bash. Java 25 for Minecraft 26.1 and newer, Java 21 for 1.20.5 to 1.21.11. Needs internet access to download jars.
metadata:
  tested-with: Paper 26.3 build 277, Paper 1.21.11, Java 25 and 21
---

# Paper and Purpur server setup

Get a Minecraft Java server running the right way: official jar, verified
checksum, correct Java, sensible memory, clean shutdown.

All paths below are relative to this skill's folder. The scripts only need the
Python standard library.

## 1. Pick the server software

| Software | Choose it when |
|----------|----------------|
| **Paper** | Default choice. Fast, runs Bukkit/Spigot/Paper plugins, best support. |
| **Purpur** | You want Paper plus hundreds of extra gameplay options (`purpur.yml`). |
| **Folia** | Very large player counts spread over the map. Most plugins do **not** work on Folia. |
| **Velocity** | A proxy in front of several servers. See the `velocity-proxy-setup` skill. |

Folia also removes some vanilla and Paper commands. On Folia 26.3 these
answer `Unknown or incomplete command`: `save-all`, `datapack`, `function`,
`loot`, `scoreboard`, `reload` and `mspt`, and spark is not bundled. Data
pack functions that use them do not load. `tps` prints a region
health report instead, and `save-off`/`save-on` still work.

Only recommend STABLE builds. PaperMC does not support experimental builds,
and new Minecraft versions often start with ALPHA or BETA builds only.

## 2. Check Java

| Minecraft | Java |
|-----------|------|
| 26.1 and newer | 25 |
| 1.20.5 to 1.21.11 | 21 |
| 1.18 to 1.20.4 | 17 |

`java -version` must show the right major version. Recommend Eclipse Temurin
(Adoptium) builds. Paper 26.x refuses to start on Java 21 with:
`Minecraft 26.1 and newer requires running the server with Java 25 or above.`

## 3. Download

```bash
python3 scripts/download_server.py --dest /srv/minecraft              # newest STABLE Paper
python3 scripts/download_server.py --version 1.21.11 --dest server    # newest stable build of 1.21.11
python3 scripts/download_server.py --project purpur --dest server     # Purpur
python3 scripts/download_server.py --list                             # versions and channels
```

The script asks `https://fill.papermc.io/v3/` (or the Purpur API), picks the
newest version that has a STABLE build, verifies the SHA-256 (MD5 for Purpur)
and writes `server-meta.json` with the minimum Java version and the JVM flags
the PaperMC API recommends for that exact version. `--channel any` allows
ALPHA/BETA builds; warn the user and make a backup first.

Copy `scripts/start.sh` into the same folder.

## 4. EULA

The server will not start until `eula.txt` contains `eula=true`. **Never accept
the EULA for the user.** Show them https://aka.ms/MinecraftEULA and let them
decide. After they agree, either edit `eula.txt` or start once with
`ACCEPT_EULA=true ./start.sh`.

## 5. Start script and memory

```bash
cd /srv/minecraft
MEMORY=6G ./start.sh          # fixed heap
./start.sh                    # MEMORY=auto: machine or container RAM minus 1.5 GB
```

`start.sh` checks the Java version, refuses to run without an accepted EULA,
sets `-Xms` equal to `-Xmx` (PaperMC advice), uses the flags from
`server-meta.json` (a classic G1 set when the file is missing) and starts the
jar with `--nogui`. It uses `exec`, so Java receives signals directly.

Memory rules of thumb (from the PaperMC docs: leave 1000 to 1500 MB for the OS
and the JVM itself):

| Machine or container RAM | Heap (`MEMORY`) |
|---------------------------|-----------------|
| 4 GB | 3G (small survival server) |
| 8 GB | 6500M |
| 12 GB | 10G |
| 16 GB or more | 10G to 14G is plenty for most servers |

More heap is not faster. Big heaps only help many players or big modpacks.
Plugins that leak memory need fixing, not more RAM. On Windows, write a
`start.bat` with the same `java -Xms... -Xmx... <flags> -jar server.jar --nogui`.

## 6. Run it as a service

* **systemd**: `assets/minecraft.service`. Runs as a dedicated `minecraft`
  user, restarts on crash, `journalctl -u minecraft -f` for the console.
* **Docker**: `assets/compose.yaml` with the official `eclipse-temurin:25-jre`
  image. `docker attach` for console input.

Stopping: systemd and `docker stop` send SIGTERM. Paper then saves all worlds
and exits with code 143 (tested). Allow enough stop time (the files use 3
minutes) so big worlds finish saving. Never `kill -9` a running server.

Never run the server as root. Paper prints a warning when you do.

## 7. Firewall

Open only TCP 25565. Keep RCON (25575) closed to the internet. Docker
published ports bypass ufw. Details and commands for ufw, firewalld, Windows
and home routers: [references/firewall.md](references/firewall.md).

## 8. First settings to check

In `server.properties` after the first start:

* `white-list`: a fresh Paper 26.3 server starts with `white-list=true`, so
  only whitelisted players can join; Paper 1.21.11 starts with `false`. Use
  `whitelist add <name>` in the console, or set it to `false` for a public
  server.
* `online-mode=true` unless the server sits behind a proxy.
* `view-distance=10` and `simulation-distance` 6 to 10. See `server-lag-fix`.
* `motd`, `max-players`, `difficulty`, `server-port`.
* `pause-when-empty-seconds` is `-1` (off) on Paper.

Paper's own settings live in `config/paper-global.yml` and
`config/paper-world-defaults.yml`, plus a `paper-world.yml` per world.

## 9. Updating

1. Read the changelog. Make a backup (`world-backup-restore` skill).
2. Stop the server, run `download_server.py` again, start it.
3. Minecraft version jumps convert the world and cannot be undone. Test a copy
   first and check that every plugin supports the new version.

## Troubleshooting quick list

| Symptom | Fix |
|---------|-----|
| `UnsupportedClassVersionError` at start | Java too old, see step 2 |
| `You need to agree to the EULA` | Step 4 |
| `FAILED TO BIND TO PORT` / `Address already in use` | Another server is running or the port is taken |
| Friends cannot join, you can | Firewall, router port forward, or `white-list=true` |
| Random freezes, `Can't keep up!` | `server-lag-fix` skill |
| Crash on startup | `crash-log-doctor` skill |
