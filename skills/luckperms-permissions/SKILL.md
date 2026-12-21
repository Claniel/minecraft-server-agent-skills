---
name: luckperms-permissions
description: Set up and fix permissions on Minecraft servers with LuckPerms on Paper, Spigot, Folia, Velocity, Fabric and NeoForge. Covers groups and inheritance, rank tracks with promote and demote, contexts (per server, per world), temporary permissions, prefixes and suffixes, the web editor, MySQL for networks, verbose for finding the right permission node, and EssentialsX style basics such as homes, tpa and kits. Includes a tested starter rank setup. Use when someone asks how to give a player or rank permissions, set up ranks or staff, fix "you do not have permission", or stop using op.
license: MIT
compatibility: LuckPerms 5.x. Commands tested with LuckPerms 5.5.96 on Paper 26.3. Run them in the console without the slash, or in game with /lp.
metadata:
  tested-with: LuckPerms 5.5.96 on Paper 26.3 (starter-ranks.txt is run in CI)
---

# LuckPerms permissions

LuckPerms decides what each player may do. Plugins check permission nodes
like `essentials.home`; LuckPerms answers yes or no based on the player's
groups.

Install the LuckPerms jar for your platform (Bukkit for Paper and Spigot, a
separate jar for Velocity, Fabric, NeoForge) from https://luckperms.net/download
and restart. All commands below work in the console without the `/`.

## Core ideas

* **Groups** hold permissions. Every player is in `default` automatically.
* **Inheritance**: `lp group admin parent add moderator` gives admins
  everything moderators have.
* **Weight** decides which group wins when two disagree, and which prefix shows.
* **Tracks** are ordered ranks for `promote` and `demote`.
* **Contexts** limit a permission to a server, world or game mode.
* A node set to `false` takes a permission away, even if a parent grants it.

## Groups and permissions

```
lp creategroup moderator
lp group moderator permission set essentials.kick true
lp group moderator permission set worldedit.* true server=creative
lp group moderator permission set minecraft.command.gamemode true world=world_nether
lp group moderator permission settemp essentials.fly true 1h
lp group moderator permission unset essentials.kick
lp group moderator permission info
lp group admin parent add moderator
lp group admin setweight 100
lp group admin setdisplayname Administrator
lp listgroups
```

## Players

```
lp user Steve parent add moderator          # add a group
lp user Steve parent set moderator          # replace all groups with this one
lp user Steve parent addtemp vip 7d         # temporary rank
lp user Steve permission set essentials.fly true
lp user Steve permission check essentials.kick    # who grants it and why
lp user Steve info
```

Players who have joined at least once can be named; otherwise use their UUID.
Use `parent set` to move someone to one group; `parent add` keeps the old ones.

## Prefixes and suffixes

```
lp group admin meta setprefix 100 "<red>[Admin] "
lp group moderator meta setprefix "&9[Mod] "
lp group vip meta setsuffix 10 " <gold>*"
```

The number is the priority; the highest wins. LuckPerms only stores the text.
A chat plugin (for example EssentialsX Chat, LPC or a MiniMessage-aware chat
plugin) shows it, and that plugin decides whether `&` codes or MiniMessage
tags work.

## Tracks: promote and demote

```
lp createtrack staff
lp track staff append helper
lp track staff append moderator
lp track staff append admin
lp user Steve promote staff
lp user Steve demote staff
```

## Contexts

Add `key=value` after a command to limit it:

| Context | Example | Notes |
|---------|---------|-------|
| `server` | `server=survival` | Set `server: survival` in each server's `plugins/LuckPerms/config.yml` first |
| `world` | `world=world_nether` | Bukkit world name. Tested on Paper 26.3: the Nether is still `world_nether` even though 26.x stores it inside the `world` folder |
| `dimension-type` | `dimension-type=the_nether` | `overworld`, `the_nether`, `the_end`. Works for every world of that kind |
| `gamemode` | `gamemode=creative` | |

`lp user Steve info` shows the contexts the player is in right now, for example
`(dimension-type=overworld) (gamemode=survival) (world=world)`.

## Find the right permission node

1. Read the plugin's documentation page (for EssentialsX:
   https://essentialsx.net, "Permissions").
2. Or watch checks live: `lp verbose on`, let the player run the command,
   then `lp verbose off`. On busy servers LuckPerms rate limits the chat
   output; `lp verbose record` and then `lp verbose upload` gives the full
   report as a web link.
3. `lp tree` uploads a browsable tree of all registered nodes and prints the
   link. `lp search essentials.kick` lists the users and groups that have a node.

Vanilla commands on Paper use `minecraft.command.<name>` (for example
`minecraft.command.gamemode`). Paper's own commands use `bukkit.command.*`
and `paper.command.*` style nodes.

## The web editor

`lp editor` prints a link to a browser editor with all groups, users and
tracks. Make changes there and click Save; it gives a command (`lp applyedits
...`) to paste into the console. Easier than long command chains.

## Starter setup

`assets/starter-ranks.txt` builds `default -> member -> helper -> moderator
-> admin` with prefixes, EssentialsX style basics (home, spawn, tpa, msg,
balance), staff powers and a `staff` track. Run the lines in the console, or
send them over RCON with the `world-backup-restore` skill's `rcon.py`:

```bash
grep -v '^#' assets/starter-ranks.txt | grep . | while read -r cmd; do
  python3 ../world-backup-restore/scripts/rcon.py --server-dir /srv/minecraft "$cmd"
done
```

Adjust nodes to the plugins the server really has. Explain to the user that
`*` gives everything, including commands that can wipe the server.

## Networks (Velocity plus several servers)

* Use one shared database for all LuckPerms instances: set `storage-method`
  to `mysql`, `mariadb` or `postgresql` in every `config.yml` with the same
  credentials, and a messaging service (`messaging-service: sql` works with
  the database alone) so changes sync instantly.
* Install LuckPerms on the proxy too, for proxy commands like `/server`.
* Give each backend its own `server:` name to use the `server=` context.

## Backups

```
lp export backup        # writes plugins/LuckPerms/backup.json.gz
lp import backup        # reads it back in
```

The default storage is an H2 database in `plugins/LuckPerms/`, which is also
covered by a normal server backup.

## Troubleshooting

| Problem | Check |
|---------|-------|
| "You do not have permission" | `lp user <name> permission check <node>` and `lp verbose on` |
| Permission works in one world only | A context on the node, see `permission info` |
| Prefix does not show | No chat plugin that reads LuckPerms meta, or a higher priority prefix wins |
| Changes do not reach other servers | No shared database or messaging service; run `lp sync` |
| Everyone can do everything | Someone has `*` or op. `lp search *` and `/deop`. |

More detail and the EssentialsX node list: [references/nodes.md](references/nodes.md).
