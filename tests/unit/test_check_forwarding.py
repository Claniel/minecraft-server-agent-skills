import os
import unittest

from _paths import fixture
import check_forwarding

V = fixture("velocity")


class Forwarding(unittest.TestCase):
    def test_good_backend(self):
        errors, warnings, ok = check_forwarding.check(os.path.join(V, "proxy"), [os.path.join(V, "lobby")])
        self.assertEqual(errors, [])
        self.assertIn("lobby: modern forwarding configured", ok)

    def test_bad_backend(self):
        errors, warnings, _ = check_forwarding.check(os.path.join(V, "proxy"), [os.path.join(V, "survival")])
        text = "\n".join(errors)
        self.assertIn("online-mode must be false", text)
        self.assertIn("bungeecord must be false", text)
        self.assertIn("does not match forwarding.secret", text)
        self.assertTrue(any("listens on all interfaces" in w for w in warnings))

    def test_mini_toml_matches_tomllib(self):
        if check_forwarding.tomllib is None:
            self.skipTest("tomllib needs Python 3.11+")
        with open(os.path.join(V, "proxy", "velocity.toml"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(check_forwarding.mini_toml(text), check_forwarding.tomllib.loads(text))

    def test_simple_yaml(self):
        with open(os.path.join(V, "lobby", "config", "paper-global.yml"), encoding="utf-8") as fh:
            data = check_forwarding.simple_yaml_paths(fh.read())
        self.assertIs(check_forwarding.get(data, "proxies.velocity.enabled"), True)
        self.assertEqual(check_forwarding.get(data, "proxies.velocity.secret"), "k3Jx9QwPz71LmNa2")


if __name__ == "__main__":
    unittest.main()
