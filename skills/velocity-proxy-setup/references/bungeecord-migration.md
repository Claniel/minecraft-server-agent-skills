# Migrating from BungeeCord or Waterfall to Velocity

Waterfall (the PaperMC fork of BungeeCord) is end of life. Velocity is the
supported proxy. Plan a short maintenance window: proxy plugins have to be
replaced, so test on a copy first.

## Settings map

| BungeeCord `config.yml` | Velocity `velocity.toml` |
|-------------------------|--------------------------|
| `listeners[].host: 0.0.0.0:25577` | `bind = "0.0.0.0:25565"` |
| `listeners[].motd` | `motd` (MiniMessage format, for example `"<green>My Network"`) |
| `listeners[].max_players` | `show-max-players` |
| `listeners[].priorities` | `try = ["lobby"]` under `[servers]` |
| `listeners[].forced_hosts` | `[forced-hosts]` with lists: `"pvp.example.com" = ["pvp"]` |
| `listeners[].ping_passthrough` | `[ping-passthrough]` section |
| `servers.<name>.address` | `[servers]`: `name = "host:port"` |
| `servers.<name>.restricted` | Use a permission plugin |
| `online_mode` | `online-mode` |
| `ip_forward: true` | `player-info-forwarding-mode = "modern"` (needs backend changes below) |
| `permissions` / `groups` | Not supported. Install LuckPerms for Velocity. |
| `network_compression_threshold` | `[advanced] compression-threshold` |
| `connection_throttle` | `[advanced] login-ratelimit` |

## Backend changes

1. `spigot.yml`: `settings.bungeecord: false`.
2. `config/paper-global.yml`: `proxies.velocity.enabled: true`,
   `secret` = contents of Velocity's `forwarding.secret`,
   `online-mode` = Velocity's `online-mode`.
3. `server.properties`: `online-mode=false` stays.
4. Restart each backend.

If some backends are older than 1.13 (no modern forwarding), use
`player-info-forwarding-mode = "legacy"` and keep `settings.bungeecord: true`
on those. Legacy forwarding is insecure without a firewall. `bungeeguard`
mode adds a token if the backends run the BungeeGuard plugin.

## Plugins

BungeeCord plugins do not run on Velocity. For each proxy plugin, look for a
Velocity version (many popular ones have one, for example LuckPerms) or a
replacement on Modrinth or Hangar.

Backend plugins that talk to the proxy over the `BungeeCord` plugin messaging
channel (to send players to other servers, count players and so on) keep
working: Velocity answers it while `bungee-plugin-message-channel = true` in
`[advanced]` (the default).

## Player data

UUIDs stay the same in online mode (they come from Mojang), so player data,
permissions and bans keep working. In offline mode, UUIDs are derived from the
name in the same way, so they also match.

## Cutover

1. Install Velocity next to BungeeCord on another port. Configure and test
   with `check_forwarding.py` and a test join.
2. Stop BungeeCord, switch the backends to modern forwarding, restart them.
3. Move Velocity to the public port (or change the firewall/port forward).
4. Keep the BungeeCord folder for a week in case you need to roll back.
