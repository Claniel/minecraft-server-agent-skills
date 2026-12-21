#!/usr/bin/env python3
"""Minimal offline-mode Minecraft Java client used by CI to test proxy forwarding.

It performs handshake, login, configuration and waits for the play "login"
packet (the player is in the world) or a disconnect, then prints one JSON line:
  {"result": "joined" | "disconnected" | "error", "state": ..., "reason": ...}

Packet ids are for Minecraft 26.3 (protocol 777), taken from the official
server's data generator report (reports/packets.json). Offline mode only:
it never authenticates with Mojang, so the proxy must have online-mode = false.
"""
import argparse
import json
import re
import socket
import struct
import sys
import time
import uuid
import zlib

PROTOCOL_26_3 = 777
# login state
C_LOGIN_DISCONNECT, C_HELLO, C_LOGIN_FINISHED, C_COMPRESSION, C_CUSTOM_QUERY = 0, 1, 2, 3, 4
S_HELLO, S_CUSTOM_QUERY_ANSWER, S_LOGIN_ACK = 0, 2, 3
# configuration state
C_CFG_DISCONNECT, C_CFG_FINISH, C_CFG_KEEP_ALIVE, C_CFG_PING, C_CFG_KNOWN_PACKS, C_CFG_CODE_OF_CONDUCT = 2, 3, 4, 5, 15, 20
S_CFG_CLIENT_INFO, S_CFG_FINISH, S_CFG_KEEP_ALIVE, S_CFG_PONG, S_CFG_KNOWN_PACKS, S_CFG_ACCEPT_COC = 0, 3, 4, 5, 7, 9
# play state
C_PLAY_DISCONNECT, C_PLAY_KEEP_ALIVE, C_PLAY_LOGIN = 32, 45, 50
S_PLAY_KEEP_ALIVE = 28


def varint(n):
    n &= 0xFFFFFFFF
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def read_varint(buf, pos=0):
    num = shift = 0
    while True:
        b = buf[pos]
        pos += 1
        num |= (b & 0x7F) << shift
        if not b & 0x80:
            return num, pos
        shift += 7


def mc_string(s):
    raw = s.encode("utf-8")
    return varint(len(raw)) + raw


def flatten(component):
    if isinstance(component, str):
        return component
    if isinstance(component, list):
        return "".join(flatten(c) for c in component)
    if isinstance(component, dict):
        text = component.get("text", "") or component.get("translate", "")
        return text + "".join(flatten(c) for c in component.get("with", []) + component.get("extra", []))
    return ""


def readable(data):
    """Text of a disconnect reason: JSON in the login state, NBT later."""
    try:
        length, pos = read_varint(data)
        return flatten(json.loads(data[pos:pos + length].decode("utf-8")))
    except (ValueError, IndexError, UnicodeDecodeError):
        pass
    # NBT text component: keep the printable strings, drop the key names
    parts = [p.decode() for p in re.findall(rb"[\x20-\x7e]{2,}", data)]
    return " ".join(p for p in parts if p not in ("text", "translate", "extra", "with", "color"))


class Conn:
    def __init__(self, host, port, timeout):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.threshold = -1
        self.buf = b""

    def send(self, pid, payload=b""):
        data = varint(pid) + payload
        if self.threshold >= 0:
            if len(data) >= self.threshold:
                body = varint(len(data)) + zlib.compress(data)
            else:
                body = varint(0) + data
        else:
            body = data
        self.sock.sendall(varint(len(body)) + body)

    def _fill(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("connection closed")
            self.buf += chunk

    def recv(self):
        length = shift = 0
        i = 0
        while True:
            self._fill(i + 1)
            b = self.buf[i]
            length |= (b & 0x7F) << shift
            i += 1
            if not b & 0x80:
                break
            shift += 7
        self._fill(i + length)
        body, self.buf = self.buf[i:i + length], self.buf[i + length:]
        if self.threshold >= 0:
            data_len, pos = read_varint(body)
            body = zlib.decompress(body[pos:]) if data_len else body[pos:]
        pid, pos = read_varint(body)
        return pid, body[pos:]


def login(host, port, name, protocol, timeout, stay=0.0):
    conn = Conn(host, port, timeout)
    conn.send(0, varint(protocol) + mc_string(host) + struct.pack(">H", port) + varint(2))
    player_uuid = uuid.uuid3(uuid.NAMESPACE_OID, "OfflinePlayer:" + name)
    conn.send(S_HELLO, mc_string(name) + player_uuid.bytes)
    state = "login"
    while True:
        try:
            pid, data = conn.recv()
        except (ConnectionError, socket.timeout, OSError) as exc:
            return {"result": "error", "state": state, "reason": str(exc)}
        if state == "login":
            if pid == C_COMPRESSION:
                conn.threshold, _ = read_varint(data)
            elif pid == C_LOGIN_DISCONNECT:
                return {"result": "disconnected", "state": state, "reason": readable(data)}
            elif pid == C_HELLO:
                return {"result": "error", "state": state, "reason": "server is in online mode (encryption request)"}
            elif pid == C_CUSTOM_QUERY:
                msg_id, pos = read_varint(data)
                channel_len, pos2 = read_varint(data, pos)
                channel = data[pos2:pos2 + channel_len].decode()
                conn.send(S_CUSTOM_QUERY_ANSWER, varint(msg_id) + b"\x00")  # we do not understand it
                state = f"login (answered {channel} with 'not understood')"
            elif pid == C_LOGIN_FINISHED:
                conn.send(S_LOGIN_ACK)
                state = "configuration"
        elif state == "configuration":
            if pid == C_CFG_DISCONNECT:
                return {"result": "disconnected", "state": state, "reason": readable(data)}
            if pid == C_CFG_KNOWN_PACKS:
                conn.send(S_CFG_KNOWN_PACKS, varint(0))
            elif pid == C_CFG_KEEP_ALIVE:
                conn.send(S_CFG_KEEP_ALIVE, data[:8])
            elif pid == C_CFG_PING:
                conn.send(S_CFG_PONG, data[:4])
            elif pid == C_CFG_CODE_OF_CONDUCT:
                conn.send(S_CFG_ACCEPT_COC)
            elif pid == C_CFG_FINISH:
                conn.send(S_CFG_FINISH)
                state = "play"
        elif state == "play":
            if pid == C_PLAY_LOGIN:
                if stay <= 0:
                    conn.sock.close()
                    return {"result": "joined", "state": state, "reason": ""}
                state = "in game"
                deadline = time.monotonic() + stay
        elif state == "in game":
            if pid == C_PLAY_KEEP_ALIVE:
                conn.send(S_PLAY_KEEP_ALIVE, data[:8])
            elif pid == C_PLAY_DISCONNECT:
                return {"result": "disconnected", "state": state, "reason": readable(data)}
            if time.monotonic() >= deadline:
                conn.sock.close()
                return {"result": "joined", "state": "play", "reason": f"stayed {stay:.0f}s"}
            if pid == C_PLAY_DISCONNECT:
                return {"result": "disconnected", "state": state, "reason": readable(data)}
        elif state.startswith("login (answered"):
            if pid == C_LOGIN_DISCONNECT:
                return {"result": "disconnected", "state": state, "reason": readable(data)}
            if pid == C_LOGIN_FINISHED:
                conn.send(S_LOGIN_ACK)
                state = "configuration"
            elif pid == C_COMPRESSION:
                conn.threshold, _ = read_varint(data)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=25565)
    ap.add_argument("--name", default="TestPlayer")
    ap.add_argument("--protocol", type=int, default=PROTOCOL_26_3)
    ap.add_argument("--timeout", type=float, default=30)
    ap.add_argument("--stay", type=float, default=0, help="seconds to stay in game after joining")
    args = ap.parse_args(argv)
    result = login(args.host, args.port, args.name, args.protocol, args.timeout, args.stay)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
