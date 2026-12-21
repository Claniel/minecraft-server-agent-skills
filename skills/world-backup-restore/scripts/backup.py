#!/usr/bin/env python3
"""Back up and restore a Minecraft server safely.

backup: if the server is running, turn autosave off over RCON, flush every
chunk to disk with "save-all flush", archive the worlds and configs, then turn
autosave back on (always, even if the archive fails). If RCON is not
reachable the server must be stopped, or you pass --offline to confirm it is.

restore: only with the server stopped. The current files are moved aside to
<name>.before-restore-<time>, never deleted.

Usage:
  backup.py backup --server-dir /srv/minecraft --dest /backups --keep 14
  backup.py backup --server-dir . --dest ../backups --worlds-only
  backup.py list --dest /backups
  backup.py verify /backups/minecraft-20261221-120000.tar.gz
  backup.py restore /backups/minecraft-20261221-120000.tar.gz --server-dir /srv/minecraft

What goes in a backup by default: the world folders (level-name from
server.properties, plus <level-name>_nether and <level-name>_the_end on
1.21.x Paper and Spigot), plugins/ (configs and data), config/,
server.properties, bukkit.yml, spigot.yml, paper*.yml, purpur.yml,
whitelist.json, ops.json, banned-*.json, eula.txt and start scripts.
Left out: logs, crash reports, cache, libraries, versions, server jars.
Only the Python standard library is needed.
"""
import argparse
import datetime as dt
import os
import re
import shutil
import sys
import tarfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcon import Rcon, RconError, read_properties, settings  # noqa: E402

CONFIG_FILES = ("server.properties", "bukkit.yml", "spigot.yml", "commands.yml", "help.yml",
                "permissions.yml", "purpur.yml", "pufferfish.yml", "whitelist.json", "ops.json",
                "banned-players.json", "banned-ips.json", "eula.txt", "start.sh", "start.bat",
                "server-meta.json", "velocity.toml", "forwarding.secret")
CONFIG_DIRS = ("config", "plugins")
SKIP_NAMES = {"session.lock"}
SKIP_DIRS_IN_PLUGINS = {".paper-remapped", "bStats", ".cache"}
PREFIX = "minecraft-"


def world_dirs(server_dir):
    props = read_properties(server_dir)
    level = props.get("level-name", "world")
    out = []
    for name in (level, f"{level}_nether", f"{level}_the_end"):
        path = os.path.join(server_dir, name)
        if os.path.isdir(path) and (os.path.isfile(os.path.join(path, "level.dat")) or
                                    os.path.isdir(os.path.join(path, "region")) or
                                    os.path.isdir(os.path.join(path, "DIM-1")) or
                                    os.path.isdir(os.path.join(path, "DIM1")) or
                                    os.path.isdir(os.path.join(path, "dimensions"))):
            out.append(name)
    # Extra worlds made by plugins such as Multiverse: any folder with a level.dat
    for entry in sorted(os.listdir(server_dir)):
        path = os.path.join(server_dir, entry)
        if entry not in out and os.path.isfile(os.path.join(path, "level.dat")):
            out.append(entry)
    return out


def collect(server_dir, worlds_only):
    items = world_dirs(server_dir)
    if not items:
        raise SystemExit(f"error: no world folder found in {server_dir}")
    if not worlds_only:
        items += [f for f in CONFIG_FILES if os.path.isfile(os.path.join(server_dir, f))]
        items += [d for d in CONFIG_DIRS if os.path.isdir(os.path.join(server_dir, d))]
    return items


def tar_filter(info):
    base = os.path.basename(info.name)
    parts = info.name.split("/")
    if base in SKIP_NAMES:
        return None
    if parts[0] == "plugins" and len(parts) > 1 and parts[1] in SKIP_DIRS_IN_PLUGINS:
        return None
    return info


def archive_name(dest, compress):
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    ext = {"gz": ".tar.gz", "xz": ".tar.xz", "none": ".tar"}[compress]
    return os.path.join(dest, f"{PREFIX}{stamp}{ext}")


def flush_via_rcon(rcon):
    rcon.command("save-off")
    answer = rcon.command("save-all flush")
    if "unknown or incomplete command" in answer.lower():
        # Folia has no save-all: the world on disk may be minutes old.
        raise SystemExit(
            "error: this server has no save-all command (Folia removes it), so a live backup "
            "could miss recent changes.\nStop the server and run again with --offline.")
    # Vanilla answers "Saving the game (this may take a moment!)" then "Saved the game".
    if "Saved the game" not in answer:
        time.sleep(5)
    return answer


def do_backup(args):
    server_dir = os.path.abspath(args.server_dir)
    os.makedirs(args.dest, exist_ok=True)
    if os.path.abspath(args.dest).startswith(server_dir + os.sep):
        print("warning: the backup folder is inside the server folder. A disk failure takes both.", file=sys.stderr)
    items = collect(server_dir, args.worlds_only)
    rcon = None
    if not args.offline:
        try:
            host, port, password = settings(server_dir, args.host, args.port, args.password_env)
            rcon = Rcon(host, port, password, timeout=args.timeout)
            rcon.connect()
        except (OSError, RconError) as exc:
            raise SystemExit(
                f"error: cannot reach the server over RCON ({exc}).\n"
                "If the server is stopped, run again with --offline. If it runs, enable RCON "
                "(enable-rcon=true, a strong rcon.password, port closed in the firewall).")
    target = archive_name(args.dest, args.compress)
    tmp = target + ".part"
    started = time.time()
    try:
        if rcon:
            answer = flush_via_rcon(rcon)
            print(f"autosave off, flushed: {answer.strip()[:120]}")
        mode = {"gz": "w:gz", "xz": "w:xz", "none": "w"}[args.compress]
        with tarfile.open(tmp, mode) as tar:
            for item in items:
                tar.add(os.path.join(server_dir, item), arcname=item, filter=tar_filter)
        os.replace(tmp, target)
    finally:
        if rcon:
            try:
                rcon.command("save-on")
                print("autosave back on")
            finally:
                rcon.close()
        if os.path.exists(tmp):
            os.remove(tmp)
    size = os.path.getsize(target)
    print(f"backup written: {target} ({size / 1024 / 1024:.1f} MB, {time.time() - started:.1f} s)")
    print(f"contains: {', '.join(items)}")
    verify(target, quiet=True)
    if args.keep:
        prune(args.dest, args.keep)
    return 0


def list_backups(dest):
    pattern = re.compile(re.escape(PREFIX) + r"\d{8}-\d{6}\.tar(\.gz|\.xz)?$")
    return sorted(os.path.join(dest, f) for f in os.listdir(dest) if pattern.match(f)) if os.path.isdir(dest) else []


def prune(dest, keep):
    backups = list_backups(dest)
    for old in backups[:-keep] if keep > 0 else []:
        os.remove(old)
        print(f"removed old backup {os.path.basename(old)}")


def verify(path, quiet=False):
    with tarfile.open(path) as tar:
        names = tar.getnames()
    dats = [n for n in names if n.endswith("level.dat")]
    regions = [n for n in names if n.endswith(".mca")]
    if not dats:
        raise SystemExit(f"error: {path} has no level.dat, it is not a usable world backup")
    if not quiet:
        print(f"{path}: {len(names)} entries, {len(dats)} level.dat, {len(regions)} region files: OK")
    return names


def safe_members(tar, dest):
    root = os.path.realpath(dest)
    for member in tar.getmembers():
        target = os.path.realpath(os.path.join(dest, member.name))
        if not (target == root or target.startswith(root + os.sep)) or member.issym() or member.islnk():
            raise SystemExit(f"error: unsafe path in archive: {member.name}")
        yield member


def do_restore(args):
    server_dir = os.path.abspath(args.server_dir)
    try:
        host, port, password = settings(server_dir, None, None, args.password_env)
        with Rcon(host, port, password, timeout=3):
            raise SystemExit("error: the server answers on RCON, so it is running. Stop it before restoring.")
    except (OSError, RconError):
        pass
    names = verify(args.archive)
    with tarfile.open(args.archive) as tar:
        list(safe_members(tar, server_dir))  # refuse unsafe archives before touching anything
    tops = sorted({n.split("/")[0] for n in names})
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    if args.only:
        tops = [t for t in tops if t in args.only]
    for top in tops:
        current = os.path.join(server_dir, top)
        if os.path.exists(current):
            moved = f"{current}.before-restore-{stamp}"
            shutil.move(current, moved)
            print(f"moved current {top} to {os.path.basename(moved)}")
    with tarfile.open(args.archive) as tar:
        members = [m for m in safe_members(tar, server_dir) if m.name.split("/")[0] in tops]
        tar.extractall(server_dir, members=members)
    print(f"restored {', '.join(tops)} from {os.path.basename(args.archive)}")
    print("Start the server and check the world. Delete the .before-restore folders once you are happy.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Back up and restore a Minecraft server safely.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup", help="make a backup")
    b.add_argument("--server-dir", default=".")
    b.add_argument("--dest", required=True, help="folder for the archives (ideally another disk)")
    b.add_argument("--keep", type=int, default=0, help="keep only the newest N backups")
    b.add_argument("--compress", choices=("gz", "xz", "none"), default="gz")
    b.add_argument("--worlds-only", action="store_true", help="only world folders, no configs or plugins")
    b.add_argument("--offline", action="store_true", help="the server is stopped, skip RCON")
    b.add_argument("--host")
    b.add_argument("--port", type=int)
    b.add_argument("--password-env", help="environment variable holding the RCON password")
    b.add_argument("--timeout", type=float, default=120.0, help="RCON timeout in seconds (save-all can be slow)")
    ls = sub.add_parser("list", help="list backups")
    ls.add_argument("--dest", required=True)
    v = sub.add_parser("verify", help="check that an archive is readable and has a world")
    v.add_argument("archive")
    r = sub.add_parser("restore", help="restore an archive (server must be stopped)")
    r.add_argument("archive")
    r.add_argument("--server-dir", default=".")
    r.add_argument("--only", nargs="+", help="restore only these top level folders or files, for example world")
    r.add_argument("--password-env")
    args = ap.parse_args(argv)
    if args.cmd == "backup":
        return do_backup(args)
    if args.cmd == "list":
        for path in list_backups(args.dest):
            print(f"{os.path.basename(path)}  {os.path.getsize(path) / 1024 / 1024:.1f} MB")
        return 0
    if args.cmd == "verify":
        verify(args.archive)
        return 0
    return do_restore(args)


if __name__ == "__main__":
    sys.exit(main())
