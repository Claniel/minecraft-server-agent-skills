#!/usr/bin/env python3
"""Check a Velocity proxy and its backend servers for forwarding mistakes.

Compares velocity.toml and forwarding.secret with each backend's
server.properties, spigot.yml and config/paper-global.yml, and reports what
would stop players from joining or let them bypass the proxy.

Usage:
  check_forwarding.py --proxy /srv/velocity --backend /srv/lobby --backend /srv/survival
  check_forwarding.py --proxy proxy --backend lobby --json

Exit code 1 if any error is found. Only the Python standard library is
needed (PyYAML is used when installed).
"""
import argparse
import json
import os
import re
import sys

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover
    tomllib = None


def mini_toml(text):
    """Enough TOML for velocity.toml: tables, strings, numbers, booleans, string arrays."""
    data, table = {}, None
    cur = data
    buf = ""
    for raw in text.splitlines():
        line = _strip_toml_comment(raw).strip()
        if buf:
            buf += " " + line
            if buf.count("[") > buf.count("]"):
                continue
            line, buf = buf, ""
        if not line:
            continue
        m = re.fullmatch(r"\[([^\]]+)\]", line)
        if m:
            table = m.group(1).strip()
            cur = data.setdefault(table, {})
            continue
        if "=" not in line:
            continue
        key, value = (p.strip() for p in line.split("=", 1))
        if value.startswith("[") and value.count("[") > value.count("]"):
            buf = line
            continue
        cur[key.strip('"')] = _toml_value(value)
    return data


def _strip_toml_comment(raw):
    quote = None
    for i, ch in enumerate(raw):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return raw[:i]
    return raw


def _toml_value(v):
    v = v.strip()
    if v.startswith('"') and v.endswith('"'):
        return v[1:-1]
    if v.startswith("'") and v.endswith("'"):
        return v[1:-1]
    if v in ("true", "false"):
        return v == "true"
    if v.startswith("["):
        inner = v.strip("[]").strip()
        return [_toml_value(x) for x in re.findall(r'"[^"]*"|\'[^\']*\'|[^,\s]+', inner)] if inner else []
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def load_toml(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    if tomllib:
        return tomllib.loads(raw.decode("utf-8"))
    return mini_toml(raw.decode("utf-8"))


def load_yaml(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        return simple_yaml_paths(text)


def simple_yaml_paths(text):
    """Nested dict from indentation (block mappings and scalars only), enough for the keys we need."""
    root, stack = {}, [(-1, None)]
    containers = {None: root}
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith(("#", "- ")):
            continue
        indent = len(raw) - len(raw.lstrip())
        m = re.match(r"\s*([^:#]+?):(?:\s+(.*))?$", raw)
        if not m:
            continue
        while stack and stack[-1][0] >= indent:
            stack.pop()
        parent = containers[stack[-1][1]]
        key, value = m.group(1).strip().strip("'\""), (m.group(2) or "").strip()
        if value == "":
            node = {}
            parent[key] = node
            ident = id(node)
            containers[ident] = node
            stack.append((indent, ident))
        else:
            value = value.split(" #", 1)[0].strip()
            if value[:1] in "'\"" and value[-1:] == value[:1]:
                value = value[1:-1]
            elif value in ("true", "false"):
                value = value == "true"
            parent[key] = value
    return root


def get(d, dotted):
    for part in dotted.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def props(path):
    out = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                out[k.strip()] = v.strip()
    return out


def check(proxy_dir, backend_dirs):
    errors, warnings, ok = [], [], []
    vt_path = os.path.join(proxy_dir, "velocity.toml")
    if not os.path.isfile(vt_path):
        return [f"{vt_path} not found. Start Velocity once to create it."], warnings, ok
    vt = load_toml(vt_path)
    mode = str(vt.get("player-info-forwarding-mode", "NONE")).lower()
    proxy_online = vt.get("online-mode", True) is not False
    if mode == "modern":
        ok.append("velocity.toml: player-info-forwarding-mode = modern")
    elif mode == "none":
        errors.append("velocity.toml: player-info-forwarding-mode is NONE. Players get offline UUIDs and the proxy's IP. "
                      "Set it to \"modern\".")
    elif mode == "legacy":
        warnings.append("velocity.toml: legacy (BungeeCord) forwarding is insecure without a firewall. "
                        "Use \"modern\" for 1.13+ backends.")
    elif mode == "bungeeguard":
        warnings.append("velocity.toml: bungeeguard forwarding works, but modern forwarding is the better choice for 1.13+.")
    if not proxy_online:
        warnings.append("velocity.toml: online-mode = false. Anyone can join with any name unless an auth plugin protects the network.")
    secret_file = os.path.join(proxy_dir, str(vt.get("forwarding-secret-file", "forwarding.secret")))
    secret = None
    if mode in ("modern", "bungeeguard"):
        if os.path.isfile(secret_file):
            with open(secret_file, encoding="utf-8") as fh:
                secret = fh.read().strip()
            if not secret:
                errors.append(f"{secret_file} is empty. Velocity refuses to start with an empty secret.")
            elif len(secret) < 12:
                warnings.append(f"{secret_file}: the secret is short. Use a long random string.")
            else:
                ok.append("forwarding.secret: present")
        else:
            errors.append(f"{secret_file} does not exist (Velocity creates one on first start).")
    servers = vt.get("servers") or {}
    try_list = servers.get("try", []) if isinstance(servers, dict) else []
    named = {k: v for k, v in servers.items() if k != "try"} if isinstance(servers, dict) else {}
    for name in try_list:
        if name not in named:
            errors.append(f"velocity.toml: try lists '{name}', which is not defined in [servers].")
    for host, targets in (vt.get("forced-hosts") or {}).items():
        for name in targets if isinstance(targets, list) else [targets]:
            if name not in named:
                errors.append(f"velocity.toml: forced host {host} points to unknown server '{name}'.")
    ports = {}
    for name, address in named.items():
        m = re.fullmatch(r"\[?([^\]]+?)\]?:(\d+)", str(address))
        if not m:
            errors.append(f"velocity.toml: server '{name}' address '{address}' must be host:port.")
            continue
        ports[int(m.group(2))] = name

    for bdir in backend_dirs:
        label = os.path.basename(os.path.abspath(bdir))
        sp_path = os.path.join(bdir, "server.properties")
        if not os.path.isfile(sp_path):
            errors.append(f"{label}: no server.properties (start the server once first).")
            continue
        p = props(sp_path)
        port = int(p.get("server-port", 25565) or 25565)
        if ports and port not in ports:
            warnings.append(f"{label}: server-port {port} is not used by any [servers] entry in velocity.toml.")
        if p.get("online-mode", "true") != "false":
            errors.append(f"{label}: online-mode must be false behind Velocity (the proxy logs players in). "
                          "Velocity logs 'Backend server is online-mode!' and players see "
                          "'Unable to connect you to <server>'.")
        if p.get("server-ip", "") in ("", "0.0.0.0"):
            warnings.append(f"{label}: listens on all interfaces. Bind server-ip to 127.0.0.1 or a private address, "
                            f"or block port {port} in the firewall, so nobody can skip the proxy.")
        if p.get("enforce-secure-profile") == "true" and mode == "modern":
            ok.append(f"{label}: enforce-secure-profile=true (fine with modern forwarding)")
        spigot = os.path.join(bdir, "spigot.yml")
        bungee = get(load_yaml(spigot), "settings.bungeecord") if os.path.isfile(spigot) else None
        pg_path = os.path.join(bdir, "config", "paper-global.yml")
        if mode == "modern":
            if bungee in (True, "true"):
                errors.append(f"{label}: spigot.yml settings.bungeecord must be false with modern forwarding.")
            if not os.path.isfile(pg_path):
                errors.append(f"{label}: config/paper-global.yml not found. Modern forwarding needs Paper (or a fork) "
                              "1.13+; for Fabric use FabricProxy-Lite.")
                continue
            pg = load_yaml(pg_path)
            if get(pg, "proxies.velocity.enabled") not in (True, "true"):
                errors.append(f"{label}: config/paper-global.yml proxies.velocity.enabled must be true. "
                              "Velocity shows 'Your server did not send a forwarding request to the proxy'.")
            bsecret = str(get(pg, "proxies.velocity.secret") or "")
            if secret is not None and bsecret != secret:
                errors.append(f"{label}: proxies.velocity.secret does not match forwarding.secret. "
                              "Players get 'Unable to verify player details'.")
            bonline = get(pg, "proxies.velocity.online-mode")
            if bonline is not None and (bonline in (True, "true")) != proxy_online:
                warnings.append(f"{label}: proxies.velocity.online-mode should match online-mode in velocity.toml.")
            if not any(label in e for e in errors):
                ok.append(f"{label}: modern forwarding configured")
        elif mode in ("legacy", "bungeeguard"):
            if bungee not in (True, "true"):
                errors.append(f"{label}: spigot.yml settings.bungeecord must be true for {mode} forwarding.")
    return errors, warnings, ok


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check Velocity forwarding between a proxy and its backends.")
    ap.add_argument("--proxy", required=True, help="Velocity folder (with velocity.toml)")
    ap.add_argument("--backend", action="append", default=[], help="backend server folder (repeat)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    errors, warnings, ok = check(args.proxy, args.backend)
    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "ok": ok}, indent=2))
    else:
        for line in ok:
            print(f"ok: {line}")
        for line in warnings:
            print(f"warning: {line}")
        for line in errors:
            print(f"error: {line}")
        print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
