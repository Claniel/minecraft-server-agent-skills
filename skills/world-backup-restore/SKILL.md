---
name: world-backup-restore
description: Back up and restore Minecraft Java server worlds safely on Paper, Purpur, Spigot, Fabric or vanilla. Explains what to back up (26.x single world folder vs 1.21.x world, world_nether, world_the_end, plugin data, configs), how to take a consistent backup of a running server with save-off and save-all flush over RCON, retention, off-site copies, scheduled backups with cron or systemd timers, and step by step restore, including restoring a single region file. Includes a stdlib Python RCON client and a backup and restore script. Use when someone asks how to back up a Minecraft server, roll back griefing or corruption, or move a world.
license: MIT
compatibility: Python 3.9+ (standard library). RCON enabled on the server for live backups, or the server stopped.
metadata:
  tested-with: Paper 26.3 over RCON in CI, plus unit tests with a fake RCON server
---

# World backups and safe restores

A backup you have not restored once is only a hope. Set up backups, then
practice a restore on a copy.

## What to back up

| Path | Why |
|------|-----|
| World folders | The world itself. See the layout below. |
| `plugins/` (configs and data folders, jars optional) | Claims, economy, homes, permissions (LuckPerms H2 database) |
| `config/`, `server.properties`, `bukkit.yml`, `spigot.yml`, `purpur.yml` | Server settings |
| `whitelist.json`, `ops.json`, `banned-players.json`, `banned-ips.json` | Access lists |
| Start scripts, `server-meta.json` | How the server runs |

Skip: `logs/`, `crash-reports/`, `cache/`, `libraries/`, `versions/` and the
server jar (all can be downloaded again), and `session.lock`.

World layout depends on the version (both seen on real Paper servers):

```
26.x:    world/level.dat
         world/dimensions/minecraft/overworld/region/r.0.0.mca
         world/dimensions/minecraft/the_nether/region/...
         world/dimensions/minecraft/the_end/region/...
         world/players/data/<uuid>.dat
1.21.x:  world/            (overworld, level.dat, playerdata/)
         world_nether/DIM-1/region/...
         world_the_end/DIM1/region/...
```

Vanilla 1.21.x keeps the Nether and End inside `world/DIM-1` and `world/DIM1`.
The world folder name comes from `level-name` in `server.properties`.

## Never copy a running world without flushing it

The server keeps chunks in memory and writes them over time. Copying region
files while it writes can give a corrupted backup. The safe sequence is:

```
save-off            stop automatic saving
save-all flush      write every chunk to disk now (Saved the game)
  ... copy or archive the files ...
save-on             turn automatic saving back on (always, even if the copy fails)
```

Or stop the server first. A stopped server is always safe to copy.

**Folia** has no `save-all` command, so a live backup cannot flush the world.
Stop a Folia server and back it up with `--offline`. `backup.py` notices the
missing command, turns saving back on and refuses the live backup.

## RCON setup (for live backups)

In `server.properties`, then restart:

```properties
enable-rcon=true
rcon.port=25575
rcon.password=use-a-long-random-password-here
```

Never open the RCON port in the firewall. RCON has no encryption and gives full
console access. Test it:

```bash
python3 scripts/rcon.py --server-dir /srv/minecraft "list"
```

`rcon.py` reads host, port and password from `server.properties` (or the
`RCON_PASSWORD` environment variable). It never takes the password as an
argument, so it does not show up in the process list.

## Make a backup

```bash
python3 scripts/backup.py backup --server-dir /srv/minecraft --dest /backups/minecraft --keep 14
python3 scripts/backup.py backup --server-dir . --dest ../backups --worlds-only
python3 scripts/backup.py backup --server-dir . --dest ../backups --offline   # server is stopped
python3 scripts/backup.py list --dest /backups/minecraft
python3 scripts/backup.py verify /backups/minecraft/minecraft-20261221-040000.tar.gz
```

`backup` finds the world folders from `level-name` (plus `_nether`, `_the_end`
and any other folder with a `level.dat`), runs `save-off` and `save-all flush`
over RCON, writes a `.tar.gz` (or `--compress xz`/`none`), always sends
`save-on` afterwards, checks the archive has a `level.dat`, and with `--keep N`
deletes all but the newest N backups. It refuses to run when RCON is not
reachable unless you pass `--offline` for a stopped server.

Put backups on a **different disk**, and keep an **off-site copy** (another
machine or cloud storage, for example with restic, borg or rclone). Follow
3-2-1: three copies, two kinds of storage, one off-site.

## Schedule it

`assets/minecraft-backup.service` and `assets/minecraft-backup.timer` run the
backup every 6 hours with systemd. With cron:

```cron
15 */6 * * *  minecraft  cd /srv/minecraft && python3 /srv/minecraft-skills/world-backup-restore/scripts/backup.py backup --server-dir . --dest /backups/minecraft --keep 28
```

Adjust the script path to where the skill lives. Large worlds: back up less
often, or use a deduplicating tool (restic, borg) on top of `save-off` /
`save-all flush` / `save-on`.

## Restore a full backup

1. Tell players, then stop the server. Never restore into a running server.
2. Restore:

   ```bash
   python3 scripts/backup.py restore /backups/minecraft/minecraft-20261221-040000.tar.gz --server-dir /srv/minecraft
   python3 scripts/backup.py restore <archive> --server-dir /srv/minecraft --only world   # only the world folder
   ```

   The script refuses to run while the server answers on RCON, checks the
   archive for unsafe paths, moves the current files to
   `<name>.before-restore-<time>` (nothing is deleted) and extracts.
3. Start the server, check the area, then delete the `.before-restore`
   folders when you are sure.

## Restore one area (griefing, a corrupted chunk)

Region files hold 32x32 chunks. For block coordinates X and Z:

```
chunk   = floor(X / 16), floor(Z / 16)
region  = floor(chunkX / 32), floor(chunkZ / 32)   ->  r.<regionX>.<regionZ>.mca
```

Example: block (-184, 648) is chunk (-12, 40), region `r.-1.1.mca`. With the
server stopped, copy that file from the backup's `region/` folder (and the
same name from `entities/` and `poi/` for entities and villager data) over the
live one. On 26.x the overworld files are in
`world/dimensions/minecraft/overworld/`, on 1.21.x Paper in `world/`.
More on region math and partial restores:
[references/regions.md](references/regions.md).

## Before big changes

Always make a fresh backup before a Minecraft version upgrade (worlds are
converted and cannot be downgraded), before installing world editing or
world generation plugins, and before deleting plugins that store data.
