#!/usr/bin/env python3
"""Send console commands to a Minecraft server over RCON.

Usage:
  rcon.py "save-all flush"                     read host, port and password from ./server.properties
  rcon.py --server-dir /srv/minecraft "list"
  rcon.py --host 127.0.0.1 --port 25575 --password-env RCON_PASSWORD "say hi" "list"

The password is never taken from the command line (other users could see it
in the process list). It comes from server.properties or an environment variable.
Only the Python standard library is needed.
"""
import argparse
import os
import socket
import struct
import sys

SERVERDATA_AUTH = 3
SERVERDATA_EXECCOMMAND = 2


class RconError(Exception):
    pass


class Rcon:
    def __init__(self, host, port, password, timeout=10.0):
        self.host, self.port, self.password, self.timeout = host, port, password, timeout
        self.sock = None
        self._id = 0

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        req = self._send(SERVERDATA_AUTH, self.password)
        while True:
            rid, rtype, _ = self._read()
            if rtype == 2:  # SERVERDATA_AUTH_RESPONSE
                if rid == -1:
                    raise RconError("RCON authentication failed (wrong rcon.password)")
                if rid == req:
                    return

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None

    def command(self, cmd):
        req = self._send(SERVERDATA_EXECCOMMAND, cmd)
        rid, _, body = self._read()
        if rid != req:
            raise RconError("unexpected RCON response id")
        # Long answers are split into 4096 byte packets. Minecraft does not
        # support the usual empty marker packet, so keep reading while full.
        while len(body.encode("utf-8")) >= 4096 - 10:
            self.sock.settimeout(0.5)
            try:
                _, _, more = self._read()
            except socket.timeout:
                break
            finally:
                self.sock.settimeout(self.timeout)
            body += more
        return body

    def _send(self, ptype, body):
        self._id += 1
        payload = struct.pack("<ii", self._id, ptype) + body.encode("utf-8") + b"\x00\x00"
        self.sock.sendall(struct.pack("<i", len(payload)) + payload)
        return self._id

    def _recv(self, n):
        data = b""
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise RconError("RCON connection closed")
            data += chunk
        return data

    def _read(self):
        (length,) = struct.unpack("<i", self._recv(4))
        if length < 10 or length > 1 << 20:
            raise RconError(f"bad RCON packet length {length}")
        data = self._recv(length)
        rid, rtype = struct.unpack("<ii", data[:8])
        return rid, rtype, data[8:-2].decode("utf-8", errors="replace")


def read_properties(server_dir):
    props = {}
    path = os.path.join(server_dir, "server.properties")
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.rstrip("\n").split("=", 1)
                    props[k.strip()] = v.strip()
    return props


def settings(server_dir=".", host=None, port=None, password_env=None):
    """Work out host, port and password from arguments, environment and server.properties."""
    props = read_properties(server_dir)
    password = os.environ.get(password_env) if password_env else None
    if password is None:
        password = os.environ.get("RCON_PASSWORD") or props.get("rcon.password", "")
    if not password:
        raise RconError("no RCON password: set rcon.password in server.properties or RCON_PASSWORD")
    return host or "127.0.0.1", int(port or props.get("rcon.port") or 25575), password


def main(argv=None):
    ap = argparse.ArgumentParser(description="Send commands to a Minecraft server over RCON.")
    ap.add_argument("commands", nargs="+", help="commands without the leading /")
    ap.add_argument("--server-dir", default=".", help="folder with server.properties (default: .)")
    ap.add_argument("--host", help="default 127.0.0.1")
    ap.add_argument("--port", type=int, help="default rcon.port from server.properties or 25575")
    ap.add_argument("--password-env", help="environment variable that holds the password")
    args = ap.parse_args(argv)
    try:
        host, port, password = settings(args.server_dir, args.host, args.port, args.password_env)
        with Rcon(host, port, password) as rcon:
            for cmd in args.commands:
                print(rcon.command(cmd.lstrip("/")))
    except (OSError, RconError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
