import os
import shutil
import tempfile
import unittest
import zipfile

from _paths import ROOT, fixture
import check_datapack

EXAMPLE = os.path.join(ROOT, "skills", "datapack-dev", "assets", "example-pack")


class ExamplePack(unittest.TestCase):
    def test_clean(self):
        errors, warnings, info = check_datapack.check(EXAMPLE)
        self.assertEqual((errors, warnings), ([], []))
        self.assertTrue(any("1.21.11 to 26.4.1" in line for line in info))

    def test_zip_and_nested_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            flat = shutil.make_archive(os.path.join(tmp, "flat"), "zip", EXAMPLE)
            self.assertEqual(check_datapack.check(flat)[0], [])
            nested = os.path.join(tmp, "nested.zip")
            with zipfile.ZipFile(nested, "w") as z:
                for folder, _, files in os.walk(EXAMPLE):
                    for name in files:
                        path = os.path.join(folder, name)
                        z.write(path, os.path.join("example-pack", os.path.relpath(path, EXAMPLE)))
            self.assertTrue(any("extra folder level" in e for e in check_datapack.check(nested)[0]))


class BrokenPacks(unittest.TestCase):
    def test_old_syntax_on_26_3_and_unknown_command(self):
        errors, _, _ = check_datapack.check(fixture("datapacks", "broken-pack"))
        self.assertTrue(any("old_syntax.json" in e and "pre 26.3 syntax" in e for e in errors))
        self.assertTrue(any("unknown command 'this_is_not_a_command'" in e for e in errors))
        self.assertFalse(any("new_pred.json" in e for e in errors))

    def test_common_mistakes(self):
        errors, _, _ = check_datapack.check(fixture("datapacks", "mistakes-pack"))
        text = "\n".join(errors)
        for needle in ("needs a pack_format", "MyFunc.mcfunction", "'functions' was renamed", "invalid JSON",
                       "tags/functions", "leading '/'", "demo:does_not_exist", "$(variable)", "predicate demo:missing",
                       "26.3+ syntax"):
            self.assertIn(needle, text)
        self.assertEqual(len(errors), 10)


class Formats(unittest.TestCase):
    def test_release_lookup(self):
        self.assertEqual(check_datapack.release_for(94), "1.21.11")
        self.assertEqual(check_datapack.release_for(121), "26.3")
        self.assertEqual(check_datapack.release_for(129, last=True), "26.4.1")

    def test_syntax_markers(self):
        old, new = check_datapack.syntax_markers({"condition": "minecraft:random_chance", "chance": 0.5})
        self.assertTrue(old and not new)
        old, new = check_datapack.syntax_markers({"type": "minecraft:random_chance", "chance": 0.5})
        self.assertFalse(old)


if __name__ == "__main__":
    unittest.main()
