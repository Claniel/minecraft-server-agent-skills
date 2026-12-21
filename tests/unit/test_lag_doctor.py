import io
import json
import os
import unittest
from contextlib import redirect_stdout

from _paths import fixture
import lag_doctor


def run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = lag_doctor.main(argv + ["--json"])
    return code, json.loads(out.getvalue())


def mini(path):
    with open(path, encoding="utf-8") as fh:
        return lag_doctor.mini_yaml(fh.read())


def keys(result, severity=None):
    return {f["key"] for f in result["findings"] if severity is None or f["severity"] == severity}


class MiniYaml(unittest.TestCase):
    def test_real_paper_configs_parse(self):
        base = fixture("server-26.3-default")
        pg = mini(os.path.join(base, "config", "paper-global.yml"))
        self.assertIs(pg["proxies"]["velocity"]["enabled"], False)
        self.assertEqual(pg["chunk-loading-basic"]["player-max-chunk-send-rate"], 75.0)
        spigot = mini(os.path.join(base, "spigot.yml"))
        self.assertEqual(spigot["world-settings"]["default"]["entity-activation-range"]["animals"], 32)

    def test_matches_pyyaml_when_available(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed")
        base = fixture("server-26.3-default")
        for rel in ("bukkit.yml", "spigot.yml", "config/paper-global.yml", "config/paper-world-defaults.yml"):
            with open(os.path.join(base, rel), encoding="utf-8") as fh:
                text = fh.read()
            self.assertEqual(lag_doctor.mini_yaml(text), yaml.safe_load(text), rel)

    def test_quotes_and_flow(self):
        data = lag_doctor.mini_yaml("a: 'it''s'\nb: [1, two, 'x: y']\nc: {d: true}\nmsg: I'm fine\n")
        self.assertEqual(data, {"a": "it's", "b": [1, "two", "x: y"], "c": {"d": True}, "msg": "I'm fine"})


class DefaultServer(unittest.TestCase):
    def test_defaults_have_no_warnings(self):
        code, result = run([fixture("server-26.3-default")])
        self.assertEqual(code, 0)
        self.assertFalse(keys(result, "high") | keys(result, "warn"))
        self.assertIn("misc.redstone-implementation", keys(result, "tip"))


class RiskyServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code, cls.result = run([fixture("server-1.21-risky")])

    def test_exit_code(self):
        self.assertEqual(self.code, 1)

    def test_high(self):
        self.assertEqual(keys(self.result, "high"), {"view-distance", "online-mode", "Can't keep up"})

    def test_warnings(self):
        expected = {"simulation-distance", "rcon.password", "spawn-limits.monsters", "ticks-per.autosave",
                    "entity-activation-range.animals", "max-tnt-per-tick", "chunks.max-auto-save-chunks-per-tick",
                    "entities.spawning.per-player-mob-spawns", "collisions.max-entity-collisions"}
        self.assertEqual(keys(self.result, "warn"), expected)

    def test_per_world_file_is_read(self):
        files = {f["file"] for f in self.result["findings"] if f["key"] == "collisions.max-entity-collisions"}
        self.assertEqual(files, {"paper-world.yml (world)"})


class SparkReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code, cls.result = run(["--spark", fixture("spark", "sampler-metadata.json")])

    def test_tps_and_mspt(self):
        self.assertEqual(self.result["facts"]["tps_1m"], 17.4)
        self.assertTrue({"tps", "mspt.mean"} <= keys(self.result, "high"))

    def test_entities_and_hot_chunk(self):
        warn = keys(self.result, "warn")
        self.assertIn("entities.minecraft:chicken", warn)
        self.assertIn("entities.item", warn)
        hot = self.result["facts"]["hot_chunks"][0]
        self.assertEqual((hot["chunk"], hot["block"], hot["entities"]), ([-12, 40], [-184, 648], 612))

    def test_jvm_checks(self):
        self.assertIn("-Xms/-Xmx", keys(self.result, "tip"))
        self.assertIn("G1 Old Generation", keys(self.result, "warn"))

    def test_configs_inside_report(self):
        self.assertIn("collisions.max-entity-collisions", keys(self.result))
        self.assertIn("ExampleFarm", self.result["facts"]["plugins"])


if __name__ == "__main__":
    unittest.main()
