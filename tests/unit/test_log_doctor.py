import io
import os
import unittest
from contextlib import redirect_stdout

from _paths import fixture
import log_doctor


def diagnose(*names):
    doc = log_doctor.Doctor()
    for name, text in log_doctor.collect_inputs([fixture("logs", n) for n in names]):
        doc.scan_text(text, name)
    return doc


def ids(doc):
    return [f["id"] for f in doc.findings]


def finding(doc, key):
    for f in doc.findings:
        if f["id"] == key:
            return f
    raise AssertionError(f"no finding {key}: {ids(doc)}")


class FoliaRefusesPlugin(unittest.TestCase):
    """Real log from Folia 26.3: a plugin without folia-supported is refused."""

    def test_folia_unsupported(self):
        doc = diagnose("folia-26.3-plugin-not-supported.log")
        f = finding(doc, "folia-unsupported")
        self.assertEqual(f["culprit"], "BrokenDemo")
        self.assertIn("does not support Folia", f["title"])
        self.assertTrue(doc.facts["server"].startswith("Folia 26.3"))
        self.assertEqual(ids(doc).count("folia-unsupported"), 1)


class PaperPluginErrors(unittest.TestCase):
    """Real log from Paper 26.3 with deliberately broken test plugins."""

    @classmethod
    def setUpClass(cls):
        cls.doc = diagnose("paper-26.3-plugin-errors.log")

    def test_facts(self):
        f = self.doc.facts
        self.assertEqual(f["minecraft"], "26.3")
        self.assertEqual(f["java"], 25)
        self.assertIn("BrokenDemo 1.0.0", f["plugins"])

    def test_missing_dependency(self):
        f = finding(self.doc, "dependency")
        self.assertEqual(f["culprit"], "NeedsVault")
        self.assertIn("Vault", f["title"])

    def test_api_version(self):
        f = finding(self.doc, "api-version")
        self.assertEqual(f["culprit"], "FutureApi-1.0.jar")
        self.assertIn("99.0", f["title"])

    def test_plugin_java_version_names_the_right_jar(self):
        f = finding(self.doc, "plugin-java")
        self.assertEqual(f["culprit"], "FromTheFuture-1.0.jar")
        self.assertIn("Java 25", f["title"])

    def test_enable_failure(self):
        f = finding(self.doc, "enable")
        self.assertEqual(f["culprit"], "EnableFail")
        self.assertIn("database.host is not set", f["title"])

    def test_command_and_task_exceptions(self):
        self.assertEqual(finding(self.doc, "command")["culprit"], "BrokenDemo")
        self.assertIn("NullPointerException", finding(self.doc, "command")["title"])
        self.assertEqual(finding(self.doc, "task")["culprit"], "BrokenDemo")

    def test_watchdog_points_at_plugin_frame(self):
        f = finding(self.doc, "watchdog")
        self.assertEqual(f["culprit"], "BrokenDemo.jar")
        self.assertTrue(any("BrokenDemo.onCommand" in fix for fix in f["fix"]))

    def test_yaml_and_duplicates(self):
        self.assertIn("line 4, column 11", finding(self.doc, "plugin-yml")["title"])
        self.assertEqual(finding(self.doc, "duplicate")["culprit"], "NoMainClass")
        self.assertIn("demo.nomain.DoesNotExist", finding(self.doc, "main-class")["title"])

    def test_root_warning(self):
        self.assertEqual(finding(self.doc, "root")["severity"], "warn")

    def test_nothing_fatal(self):
        self.assertFalse([f for f in self.doc.findings if f["severity"] == "fatal"])


class StartupFailures(unittest.TestCase):
    def test_eula(self):
        self.assertEqual(ids(diagnose("paper-26.3-eula-console.log")), ["eula"])

    def test_paper_on_old_java(self):
        f = finding(diagnose("paper-26.3-on-java-21.txt"), "java-too-old")
        self.assertIn("Java 25", f["title"])

    def test_vanilla_on_java_17(self):
        f = finding(diagnose("vanilla-1.21.11-on-java-17.txt"), "java-too-old")
        self.assertIn("needs Java 21, found Java 17", f["title"])

    def test_port_in_use(self):
        doc = diagnose("paper-26.3-port-in-use-console.log")
        self.assertEqual(doc.findings[0]["id"], "port")

    def test_crash_report(self):
        doc = diagnose("crash-2026-12-21_17.58.40-server.txt")
        self.assertIn("port", ids(doc))
        self.assertEqual(doc.facts["minecraft"], "26.3")


class RuntimeProblems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = diagnose("paper-1.21.11-event-lag-oom.log")

    def test_event_error_with_nosuchmethod(self):
        f = finding(self.doc, "event")
        self.assertEqual(f["culprit"], "MyShop")
        self.assertIn("NoSuchMethodError", f["title"])

    def test_cant_keep_up_counted(self):
        self.assertEqual(finding(self.doc, "overloaded")["count"], 2)

    def test_oom_blames_plugin(self):
        f = finding(self.doc, "oom")
        self.assertEqual(f["severity"], "fatal")
        self.assertEqual(f["culprit"], "MapCache-0.8.1.jar")


class DataPacksAndWorlds(unittest.TestCase):
    def test_tag_function_and_chunk(self):
        doc = diagnose("paper-1.21.11-world-and-datapack.log")
        self.assertIn("minecraft:copper_sword_upgrade", finding(doc, "datapack-tag")["title"])
        self.assertIn("line 3", finding(doc, "datapack-function")["title"])
        self.assertIn("chunk", ids(doc))

    def test_registry_error_once(self):
        doc = diagnose("vanilla-26.3-datapack-registry.log")
        self.assertEqual(ids(doc).count("datapack-registry"), 1)
        self.assertIn("oldpack:is_day", finding(doc, "datapack-registry")["title"])
        self.assertIn("datapack-fatal", ids(doc))


class ProxiesAndModLoaders(unittest.TestCase):
    def test_velocity(self):
        doc = diagnose("velocity-4.4.1-forwarding.log")
        self.assertIn("velocity-forwarding", ids(doc))
        self.assertEqual(finding(doc, "velocity-backend")["culprit"], "survival")

    def test_real_velocity_log(self):
        doc = diagnose("velocity-4.4.1-real-console.log")
        self.assertEqual(finding(doc, "velocity-secret-mismatch")["culprit"], "lobby")
        self.assertEqual(finding(doc, "velocity-backend-online")["culprit"], "lobby")
        self.assertEqual(finding(doc, "velocity-offline")["severity"], "warn")

    def test_fabric_mixin(self):
        doc = diagnose("fabric-crash-mixin.txt")
        self.assertEqual(finding(doc, "mixin")["culprit"], "fastchunks")

    def test_neoforge_missing_deps(self):
        f = finding(diagnose("neoforge-missing-deps.log"), "mod-deps")
        self.assertTrue(any("geckolib" in x for x in f["fix"]))

    def test_hs_err(self):
        f = finding(diagnose("hs_err_pid4242.log"), "jvm-crash")
        self.assertIn("libexample-native.so", f["explain"])


class Cli(unittest.TestCase):
    def test_exit_code_and_json(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = log_doctor.main(["--json", fixture("logs", "paper-26.3-eula-console.log")])
        self.assertEqual(code, 1)
        self.assertIn('"eula"', out.getvalue())

    def test_server_folder(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "logs"))
            with open(fixture("logs", "paper-26.3-plugin-errors.log"), encoding="utf-8") as src, \
                    open(os.path.join(tmp, "logs", "latest.log"), "w", encoding="utf-8") as dst:
                dst.write(src.read())
            out = io.StringIO()
            with redirect_stdout(out):
                code = log_doctor.main([tmp])
            self.assertEqual(code, 0)
            self.assertIn("NeedsVault needs Vault", out.getvalue())


if __name__ == "__main__":
    unittest.main()
