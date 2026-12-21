import io
import os
import socket
import struct
import tarfile
import tempfile
import threading
import unittest
from contextlib import redirect_stdout, redirect_stderr

from _paths import ROOT  # noqa: F401  (puts the scripts on sys.path)
import backup
import rcon


class FakeRconServer(threading.Thread):
    """Speaks the Minecraft RCON protocol and records the commands it receives."""

    def __init__(self, password="secret-password-1", answers=None):
        super().__init__(daemon=True)
        self.password = password
        self.answers = answers or {}
        self.commands = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.stopped = False

    def run(self):
        while not self.stopped:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        authed = False
        try:
            while True:
                head = conn.recv(4)
                if len(head) < 4:
                    return
                (length,) = struct.unpack("<i", head)
                data = b""
                while len(data) < length:
                    data += conn.recv(length - len(data))
                rid, ptype = struct.unpack("<ii", data[:8])
                body = data[8:-2].decode()
                if ptype == 3:
                    authed = body == self.password
                    self.reply(conn, rid if authed else -1, 2, "")
                elif ptype == 2 and authed:
                    self.commands.append(body)
                    answers = {"save-all flush": "Saving the game (this may take a moment!)Saved the game",
                               "save-off": "Automatic saving is now disabled",
                               "save-on": "Automatic saving is now enabled",
                               "big": "x" * 5000}
                    answers.update(self.answers)
                    answer = answers.get(body, f"ran {body}")
                    raw = answer.encode()
                    for start in range(0, len(raw), 4096):
                        self.reply(conn, rid, 0, raw[start:start + 4096].decode())
        finally:
            conn.close()

    @staticmethod
    def reply(conn, rid, ptype, body):
        payload = struct.pack("<ii", rid, ptype) + body.encode() + b"\x00\x00"
        conn.sendall(struct.pack("<i", len(payload)) + payload)

    def stop(self):
        self.stopped = True
        self.sock.close()


def make_server(root, port, password="secret-password-1", layout="26"):
    with open(os.path.join(root, "server.properties"), "w") as fh:
        fh.write(f"level-name=world\nenable-rcon=true\nrcon.port={port}\nrcon.password={password}\n")
    if layout == "26":
        region = os.path.join(root, "world", "dimensions", "minecraft", "overworld", "region")
    else:
        region = os.path.join(root, "world", "region")
        os.makedirs(os.path.join(root, "world_nether", "DIM-1", "region"))
        open(os.path.join(root, "world_nether", "level.dat"), "wb").close()
    os.makedirs(region)
    open(os.path.join(root, "world", "level.dat"), "wb").close()
    open(os.path.join(root, "world", "session.lock"), "wb").close()
    with open(os.path.join(region, "r.0.0.mca"), "wb") as fh:
        fh.write(b"\0" * 8192)
    os.makedirs(os.path.join(root, "plugins", "Example"))
    os.makedirs(os.path.join(root, "plugins", ".paper-remapped"))
    open(os.path.join(root, "plugins", "Example", "config.yml"), "w").close()
    open(os.path.join(root, "plugins", ".paper-remapped", "cache.jar"), "w").close()
    os.makedirs(os.path.join(root, "logs"))
    open(os.path.join(root, "logs", "latest.log"), "w").close()


class RconClient(unittest.TestCase):
    def setUp(self):
        self.server = FakeRconServer()
        self.server.start()

    def tearDown(self):
        self.server.stop()

    def test_command_and_long_answer(self):
        with rcon.Rcon("127.0.0.1", self.server.port, "secret-password-1") as client:
            self.assertEqual(client.command("list"), "ran list")
            self.assertEqual(len(client.command("big")), 5000)

    def test_wrong_password(self):
        with self.assertRaises(rcon.RconError):
            rcon.Rcon("127.0.0.1", self.server.port, "wrong").connect()

    def test_settings_from_properties(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_server(tmp, self.server.port)
            self.assertEqual(rcon.settings(tmp), ("127.0.0.1", self.server.port, "secret-password-1"))


class Backup(unittest.TestCase):
    def setUp(self):
        self.server = FakeRconServer()
        self.server.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "server")
        self.dest = os.path.join(self.tmp.name, "backups")
        os.makedirs(self.root)

    def tearDown(self):
        self.server.stop()
        self.tmp.cleanup()

    def quiet(self, argv):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return backup.main(argv)

    def test_online_backup_flushes_and_restores_autosave(self):
        make_server(self.root, self.server.port)
        self.assertEqual(self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest]), 0)
        self.assertEqual(self.server.commands, ["save-off", "save-all flush", "save-on"])
        (archive,) = backup.list_backups(self.dest)
        with tarfile.open(archive) as tar:
            names = set(tar.getnames())
        self.assertIn("world/dimensions/minecraft/overworld/region/r.0.0.mca", names)
        self.assertIn("plugins/Example/config.yml", names)
        self.assertIn("server.properties", names)
        self.assertFalse(any("session.lock" in n or ".paper-remapped" in n or n.startswith("logs") for n in names))

    def test_save_on_even_when_archiving_fails(self):
        make_server(self.root, self.server.port)
        original = backup.tarfile.open

        def broken(*args, **kwargs):
            raise OSError("disk full")

        backup.tarfile.open = broken
        try:
            with self.assertRaises(OSError):
                self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest])
        finally:
            backup.tarfile.open = original
        self.assertEqual(self.server.commands[-1], "save-on")
        self.assertEqual(os.listdir(self.dest), [])

    def test_refuses_live_backup_without_save_all(self):
        # Folia 26.3 answers like this: it has save-off and save-on but no save-all.
        self.server.stop()
        self.server = FakeRconServer(answers={"save-all flush": "Unknown or incomplete command. See below for error"
                                                                "...save-all flush<--[HERE]"})
        self.server.start()
        make_server(self.root, self.server.port)
        with self.assertRaises(SystemExit) as caught:
            self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest])
        self.assertIn("--offline", str(caught.exception))
        self.assertEqual(self.server.commands, ["save-off", "save-all flush", "save-on"])
        self.assertEqual(os.listdir(self.dest), [])

    def test_refuses_without_rcon_unless_offline(self):
        make_server(self.root, 1)  # nothing listens on port 1
        with self.assertRaises(SystemExit):
            self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest])
        self.assertEqual(self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest, "--offline"]), 0)

    def test_old_layout_and_retention(self):
        make_server(self.root, 1, layout="1.21")
        original = backup.archive_name
        names = iter(f"minecraft-20260101-00000{i}.tar.gz" for i in range(1, 4))
        backup.archive_name = lambda dest, compress: os.path.join(dest, next(names))
        try:
            for _ in range(3):
                self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest, "--offline", "--keep", "2",
                            "--worlds-only"])
        finally:
            backup.archive_name = original
        kept = [os.path.basename(p) for p in backup.list_backups(self.dest)]
        self.assertEqual(kept, ["minecraft-20260101-000002.tar.gz", "minecraft-20260101-000003.tar.gz"])
        with tarfile.open(backup.list_backups(self.dest)[-1]) as tar:
            tops = {n.split("/")[0] for n in tar.getnames()}
        self.assertEqual(tops, {"world", "world_nether"})

    def test_restore_moves_current_world_aside(self):
        make_server(self.root, 1)
        self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest, "--offline"])
        (archive,) = backup.list_backups(self.dest)
        with open(os.path.join(self.root, "world", "level.dat"), "wb") as fh:
            fh.write(b"changed after backup")
        self.assertEqual(self.quiet(["restore", archive, "--server-dir", self.root, "--only", "world"]), 0)
        with open(os.path.join(self.root, "world", "level.dat"), "rb") as fh:
            self.assertEqual(fh.read(), b"")
        aside = [d for d in os.listdir(self.root) if d.startswith("world.before-restore-")]
        self.assertEqual(len(aside), 1)

    def test_restore_refuses_while_running(self):
        make_server(self.root, self.server.port)
        self.quiet(["backup", "--server-dir", self.root, "--dest", self.dest])
        (archive,) = backup.list_backups(self.dest)
        with self.assertRaises(SystemExit):
            self.quiet(["restore", archive, "--server-dir", self.root])

    def test_rejects_path_traversal(self):
        make_server(self.root, 1)
        evil = os.path.join(self.tmp.name, "evil.tar.gz")
        with tarfile.open(evil, "w:gz") as tar:
            for name in ("world/level.dat", "../outside.txt"):
                info = tarfile.TarInfo(name)
                tar.addfile(info, io.BytesIO(b""))
        with self.assertRaises(SystemExit):
            self.quiet(["restore", evil, "--server-dir", self.root])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "outside.txt")))


if __name__ == "__main__":
    unittest.main()
