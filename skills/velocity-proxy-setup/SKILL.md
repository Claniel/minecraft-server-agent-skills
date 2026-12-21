---
name: velocity-proxy-setup
description: Set up a Velocity proxy for a Minecraft Java network with Paper or Purpur backend servers using modern player info forwarding (forwarding.secret, velocity.toml, paper-global.yml proxies.velocity), firewalling the backends, and migrating from BungeeCord or Waterfall. Includes a checker that compares the proxy and backend configs and explains errors like "Unable to verify player details", "This server requires you to connect with Velocity" and "Backend server is online-mode!". Use when someone sets up a server network, lobby or hub, connects servers with /server, or has proxy login problems.
license: MIT
compatibility: Python 3.9+ for the checker (standard library). Velocity 4.4.1 needs Java 25. Paper or Purpur 1.13+ backends.
metadata:
  tested-with: Velocity 4.4.1 with a Paper 26.3 backend, end to end with a test client in CI
---

# Velocity proxy with modern forwarding

A proxy lets players move between servers (`/server survival`) without
reconnecting. Velocity is the proxy maintained by the PaperMC team.

```
players --> Velocity :25565 (public) --> lobby    127.0.0.1:30066 (private)
                                     --> survival 127.0.0.1:30067 (private)
```

## 1. Install Velocity

```bash
python3 ../paper-server-setup/scripts/download_server.py --project velocity --dest /srv/velocity
cp ../paper-server-setup/scripts/start.sh /srv/velocity/ && cd /srv/velocity && ./start.sh
```

The first start creates `velocity.toml` and `forwarding.secret`. Stop it with
`shutdown` in the console. Velocity needs little memory: about 512 MB per
500 players (the start script uses 1G and the flags from the Velocity docs).
If the `paper-server-setup` skill is not installed, download the jar from
https://papermc.io/downloads/velocity and run
`java -Xms1G -Xmx1G -jar velocity.jar`.

## 2. velocity.toml

The important keys (the generated file documents every option):

```toml
bind = "0.0.0.0:25565"
online-mode = true
player-info-forwarding-mode = "modern"
forwarding-secret-file = "forwarding.secret"

[servers]
lobby = "127.0.0.1:30066"
survival = "127.0.0.1:30067"
try = ["lobby"]

[forced-hosts]
"survival.example.com" = ["survival"]
```

* `try` is the list of servers a player joins first and falls back to.
* Forced hosts send players to a server based on the address they typed.
* Keep `online-mode = true`. Offline mode lets anyone use any name; Velocity
  warns about it on every start.

## 3. Each backend server (Paper, Purpur)

1. `server.properties`: `online-mode=false` (the proxy logs players in) and
   a unique `server-port`. Bind it privately: `server-ip=127.0.0.1` if all
   servers run on one machine, otherwise firewall the port.
2. `spigot.yml`: `settings.bungeecord: false`.
3. `config/paper-global.yml`:

   ```yaml
   proxies:
     velocity:
       enabled: true
       online-mode: true          # same as online-mode in velocity.toml
       secret: 'paste the contents of forwarding.secret here'
   ```

4. Restart the backend. Paper 1.18.2 and older keep these settings in
   `paper.yml` under `settings.velocity-support`.

Fabric backends need the FabricProxy-Lite mod, Forge 1.14+ backends
ProxyCompatibleForge. Backends older than 1.13 cannot use modern forwarding;
use `legacy` mode for those and firewall them carefully.

## 4. Check the setup

```bash
python3 scripts/check_forwarding.py --proxy /srv/velocity --backend /srv/lobby --backend /srv/survival
```

It compares `velocity.toml`, `forwarding.secret` and each backend's
`server.properties`, `spigot.yml` and `paper-global.yml`, and reports missing
or mismatched settings, unknown servers in `try` and forced hosts, and
backends that listen on every interface. Exit code 1 means errors.

## 5. Firewall the backends

If players can reach a backend port directly, they can skip the proxy. With
modern forwarding Paper refuses them (`This server requires you to connect
with Velocity.`), but keep the ports private anyway:

```bash
sudo ufw allow 25565/tcp            # proxy only
sudo ufw deny 30066:30070/tcp       # backends (or bind them to 127.0.0.1)
```

When backends run on other machines, allow their ports only from the proxy's
IP address.

## 6. What the errors mean

The first three were reproduced end to end with Velocity 4.4.1 and Paper 26.3;
the others are Velocity's own messages, taken from the Velocity 4.4.1 jar:

| Where | Message | Cause and fix |
|-------|---------|---------------|
| Player, Velocity log | `Unable to connect to lobby: Unable to verify player details` | Backend `proxies.velocity.secret` differs from `forwarding.secret`. Copy it exactly, restart the backend. |
| Velocity log | `java.lang.IllegalStateException: Backend server is online-mode!`, player sees `Unable to connect you to lobby. Please try again later.` | Backend still has `online-mode=true`. Set it to false. |
| Player joining a backend directly | `This server requires you to connect with Velocity.` | Working as intended: the backend only accepts the proxy. |
| Velocity log | `Your server did not send a forwarding request to the proxy` | Backend does not have `proxies.velocity.enabled: true`, or it is not Paper. |
| Velocity log | `unable to connect to server survival` with `Connection refused` | Backend down, or wrong address or port in `[servers]`. |
| Velocity start | `The forwarding-secret file must not be empty.` | Put a long random string in `forwarding.secret`. |
| Velocity start | `The proxy is running in offline mode!` | `online-mode = false` in velocity.toml. Only with an auth plugin. |

The `crash-log-doctor` skill recognizes these in logs.

## 7. Commands and permissions

| Command | Permission | Default |
|---------|------------|---------|
| `/server [name]` | `velocity.command.server` | Everyone |
| `/glist` | `velocity.command.glist` | Nobody |
| `/send <player> <server>` | `velocity.command.send` | Give it to staff |
| `/velocity plugins`, `info`, `reload`, `dump`, `heap` | `velocity.command.<sub>` | Give it to staff |
| `shutdown` | | Console only |

Velocity has no permission system of its own. Install LuckPerms for Velocity
on the proxy (see the `luckperms-permissions` skill).

## 8. Moving from BungeeCord or Waterfall

Waterfall is end of life. Mapping of settings, plugins and backend changes:
[references/bungeecord-migration.md](references/bungeecord-migration.md).
