# Firewall and network notes

Minecraft Java Edition uses **TCP 25565** by default (`server-port` in
`server.properties`). That is the only port most servers need open.

| Port | Protocol | Open to the internet? | What |
|------|----------|----------------------|------|
| 25565 | TCP | Yes | Game port (`server-port`) |
| 25575 | TCP | **No** | RCON (`rcon.port`). Full console access. Keep it on localhost or a private network. |
| 25565 | UDP | Only if you need it | Query (`enable-query`, `query.port`), used by some server lists |
| backend ports | TCP | **No** | Servers behind a Velocity proxy. Only the proxy may reach them. |

## ufw (Ubuntu, Debian)

```bash
sudo ufw allow OpenSSH          # do this first so you do not lock yourself out
sudo ufw allow 25565/tcp
sudo ufw enable
sudo ufw status verbose
```

## firewalld (Fedora, RHEL, Rocky, Alma)

```bash
sudo firewall-cmd --permanent --add-port=25565/tcp
sudo firewall-cmd --reload
```

## Windows

```powershell
New-NetFirewallRule -DisplayName "Minecraft" -Direction Inbound -Protocol TCP -LocalPort 25565 -Action Allow
```

## Docker caveat

Ports published with `ports:` in Docker are added to iptables by Docker itself
and **bypass ufw**. Publish only the game port. To publish a port only on the
host itself, bind it to localhost: `"127.0.0.1:25575:25575"`.

## Home hosting

Forward TCP 25565 on the router to the server's LAN address. If friends still
cannot join, the provider may use CGNAT (the router's WAN address is not your
public address). Then use a VPS or a tunnel service instead.

## Checking from outside

```bash
nc -vz your.server.address 25565      # from another network
ss -ltnp | grep 25565                 # on the server: is Java listening?
```

If `ss` shows the port bound to `127.0.0.1`, set `server-ip=` (empty) in
`server.properties` so it listens on all interfaces, unless you did that on
purpose behind a proxy.
