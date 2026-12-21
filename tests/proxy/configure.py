#!/usr/bin/env python3
"""Edit generated Velocity and Paper configs for the proxy end to end test."""
import argparse
import re
import sys


def sub(text, pattern, repl, flags=re.M):
    new, n = re.subn(pattern, repl, text, count=1, flags=flags)
    if n != 1:
        raise SystemExit(f"pattern not found: {pattern}")
    return new


def proxy(args):
    path = f"{args.dir}/velocity.toml"
    t = open(path, encoding="utf-8").read()
    t = sub(t, r"^online-mode = .*$", "online-mode = false")  # the test client cannot log in to Mojang
    t = sub(t, r"^player-info-forwarding-mode = .*$", 'player-info-forwarding-mode = "modern"')
    t = sub(t, r"^\[servers\].*?(?=^\[forced-hosts\])",
            f'[servers]\nlobby = "127.0.0.1:{args.backend_port}"\ntry = ["lobby"]\n\n', re.M | re.S)
    t = sub(t, r"^\[forced-hosts\].*?(?=^\[advanced\])", "[forced-hosts]\n\n", re.M | re.S)
    open(path, "w", encoding="utf-8").write(t)


def backend(args):
    path = f"{args.dir}/server.properties"
    p = open(path, encoding="utf-8").read()
    for key, value in (("server-port", str(args.port)), ("server-ip", "127.0.0.1"),
                       ("online-mode", args.online_mode), ("white-list", "false")):
        p = sub(p, rf"^{re.escape(key)}=.*$", f"{key}={value}")
    open(path, "w", encoding="utf-8").write(p)
    path = f"{args.dir}/config/paper-global.yml"
    g = open(path, encoding="utf-8").read()
    secret = args.secret if args.secret is not None else open(args.secret_file, encoding="utf-8").read().strip()
    g = sub(g, r"^  velocity:\n    enabled: \w+\n    online-mode: \w+\n    secret: .*\n",
            f"  velocity:\n    enabled: true\n    online-mode: {args.velocity_online_mode}\n    secret: '{secret}'\n")
    open(path, "w", encoding="utf-8").write(g)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("proxy")
    a.add_argument("dir")
    a.add_argument("--backend-port", type=int, default=30066)
    b = sp.add_parser("backend")
    b.add_argument("dir")
    b.add_argument("--port", type=int, default=30066)
    b.add_argument("--secret-file")
    b.add_argument("--secret")
    b.add_argument("--online-mode", default="false")
    b.add_argument("--velocity-online-mode", default="false")
    args = ap.parse_args()
    proxy(args) if args.cmd == "proxy" else backend(args)


if __name__ == "__main__":
    sys.exit(main())
