"""Offline tests for download_server.py: the PaperMC and Purpur APIs are faked."""
import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest import mock

from _paths import ROOT  # noqa: F401
import download_server as ds

JAR = b"PK\x03\x04 pretend jar"
SHA = hashlib.sha256(JAR).hexdigest()


def build(bid, channel, sha=SHA):
    return {"id": bid, "channel": channel,
            "downloads": {"server:default": {"name": f"paper-{bid}.jar", "checksums": {"sha256": sha},
                                             "url": f"https://fill-data.papermc.io/v1/objects/{sha}/paper-{bid}.jar"}}}


API = {
    f"{ds.FILL}/paper": {"versions": {"26.4": ["26.4.1", "26.4"], "26.3": ["26.3"], "1.21": ["1.21.11"]}},
    f"{ds.FILL}/paper/versions/26.4.1/builds": [build(81, "ALPHA")],
    f"{ds.FILL}/paper/versions/26.4/builds": [build(40, "ALPHA")],
    f"{ds.FILL}/paper/versions/26.3/builds": [build(277, "STABLE"), build(270, "BETA")],
    f"{ds.FILL}/paper/versions/1.21.11/builds": [build(133, "STABLE")],
    f"{ds.FILL}/paper/versions/26.3": {"version": {"id": "26.3", "support": {"status": "SUPPORTED"},
                                                   "java": {"version": {"minimum": 25},
                                                            "flags": {"recommended": ["-XX:+UseG1GC"]}}}},
    f"{ds.FILL}/paper/versions/26.4.1": {"version": {"java": {"version": {"minimum": 25}}}},
    f"{ds.FILL}/paper/versions/1.21.11": {"version": {"support": {"status": "UNSUPPORTED"},
                                                      "java": {"version": {"minimum": 21}}}},
    ds.PURPUR: {"versions": ["1.21.11", "26.3", "26.4.1"], "metadata": {"current": "26.3"}},
    f"{ds.PURPUR}/26.3/latest": {"build": "2662", "result": "SUCCESS", "md5": hashlib.md5(JAR).hexdigest()},
}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def fake_urlopen(req, timeout=None):
    assert "minecraft-server-agent-skills" in req.get_header("User-agent")
    return FakeResponse(JAR)


class Downloader(unittest.TestCase):
    def run_main(self, argv, tmp):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ds, "get_json", side_effect=lambda url: API[url]), \
                mock.patch.object(ds.urllib.request, "urlopen", side_effect=fake_urlopen), \
                redirect_stdout(out), redirect_stderr(err):
            code = ds.main(argv + ["--dest", tmp])
        return code, out.getvalue(), err.getvalue()

    def test_latest_stable_skips_alpha_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.run_main([], tmp)
            self.assertEqual(code, 0)
            self.assertIn("paper 26.3 build 277 (STABLE)", out)
            with open(os.path.join(tmp, "server-meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
            self.assertEqual((meta["version"], meta["build"], meta["java_minimum"]), ("26.3", 277, 25))
            self.assertEqual(meta["jvm_flags"], ["-XX:+UseG1GC"])
            with open(os.path.join(tmp, "server.jar"), "rb") as fh:
                self.assertEqual(fh.read(), JAR)

    def test_specific_version_and_unsupported_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = self.run_main(["--version", "1.21.11"], tmp)
            self.assertIn("build 133", out)
            self.assertIn("no longer supported", err)

    def test_alpha_only_version_needs_channel_any(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as ctx:
                self.run_main(["--version", "26.4.1"], tmp)
            self.assertIn("--channel any", str(ctx.exception))
            code, out, err = self.run_main(["--version", "26.4.1", "--channel", "any"], tmp)
            self.assertIn("ALPHA", out)
            self.assertIn("not a STABLE build", err)

    def test_checksum_mismatch_keeps_nothing(self):
        bad = dict(API)
        bad[f"{ds.FILL}/paper/versions/26.3/builds"] = [build(277, "STABLE", sha="0" * 64)]
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(API, bad):
                with self.assertRaises(SystemExit) as ctx:
                    self.run_main([], tmp)
            self.assertIn("mismatch", str(ctx.exception))
            self.assertEqual(os.listdir(tmp), [])

    def test_purpur_current_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.run_main(["--project", "purpur"], tmp)
            self.assertIn("purpur 26.3 build 2662", out)
            with open(os.path.join(tmp, "server-meta.json"), encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["java_minimum"], 25)


if __name__ == "__main__":
    unittest.main()
