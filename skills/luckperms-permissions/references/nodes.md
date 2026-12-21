# Common permission nodes

Always check the plugin's own documentation for your version. Nodes change
between plugin versions. `lp verbose on` shows the exact node a command checks.

## Vanilla and Paper

| Node | Allows |
|------|--------|
| `minecraft.command.<name>` | Any vanilla command, for example `minecraft.command.gamemode`, `minecraft.command.tp`, `minecraft.command.give` |
| `bukkit.command.plugins` | `/plugins`. Set it to false for a group to hide the plugin list from it. |
| `bukkit.command.version` | `/version` |

Operators (`/op`) get all of these. On a server with ranks, prefer LuckPerms
groups over op and keep op for the owner only.

## EssentialsX

Docs: https://essentialsx.net (Permissions). Popular nodes:

| Node | Command |
|------|---------|
| `essentials.home`, `essentials.sethome`, `essentials.delhome` | Homes |
| `essentials.sethome.multiple` | More than one home (limits come from `sethome-multiple` in EssentialsX config.yml, `essentials.sethome.multiple.<name>` picks a limit) |
| `essentials.spawn` | `/spawn` (EssentialsX Spawn module) |
| `essentials.tpa`, `essentials.tpahere`, `essentials.tpaccept`, `essentials.tpdeny` | Teleport requests |
| `essentials.back`, `essentials.back.ondeath` | `/back`, also after death |
| `essentials.warp`, `essentials.warps.<name>` | Warps (per warp if `per-warp-permission` is on) |
| `essentials.kit`, `essentials.kits.<name>` | Kits |
| `essentials.msg`, `essentials.reply` | Private messages |
| `essentials.balance`, `essentials.pay`, `essentials.baltop` | Economy |
| `essentials.nick` | Nicknames |
| `essentials.fly`, `essentials.heal`, `essentials.feed`, `essentials.god` | Staff or donor perks |
| `essentials.kick`, `essentials.mute`, `essentials.ban`, `essentials.tempban` | Moderation |
| `essentials.tp`, `essentials.tphere` | Direct teleport |
| `essentials.vanish`, `essentials.invsee`, `essentials.socialspy` | Admin tools |

## LuckPerms itself

| Node | Allows |
|------|--------|
| `luckperms.*` | All `/lp` commands. Only for the owner. |
| `luckperms.user.info` | `/lp user <name> info` |
| `luckperms.user.promote`, `luckperms.user.demote` | Using tracks |

## Wildcards and negation

* `essentials.*` grants every EssentialsX node, including dangerous ones.
* `*` grants everything on the server.
* Setting a node to `false` removes it even when a parent group grants it,
  for example give moderators `essentials.*` but `essentials.sudo` false.
