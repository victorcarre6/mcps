"""config/servers.toml : chargement, champs requis, ports publiés uniques par hôte, valeurs relevées."""
import os
import tomllib
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "servers.toml"


def load():
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))["servers"]


class ServersConfigTest(unittest.TestCase):
    def test_required_fields(self):
        for name, server in load().items():
            with self.subTest(server=name):
                self.assertIsInstance(server["host"], str)
                self.assertIsInstance(server["port"], int)
                self.assertIsInstance(server["published"], bool)
                self.assertTrue(os.path.lexists(ROOT / server["source"]))  # un symlink compte, même sans sa cible

    def test_published_ports_unique_per_host(self):
        published = [(s["host"], s["port"]) for s in load().values() if s["published"]]
        duplicates = [pair for pair, count in Counter(published).items() if count > 1]

        self.assertEqual(duplicates, [])

    def test_deployed_services_have_entries(self):
        servers = load()

        self.assertEqual((servers["chiron"]["host"], servers["chiron"]["port"]), ("mcphost", 8782))
        self.assertEqual((servers["chiron-db"]["host"], servers["chiron-db"]["port"]), ("mcphost", 5432))
        self.assertEqual((servers["webcrawler"]["host"], servers["webcrawler"]["published"]), ("crawlhost", False))


if __name__ == "__main__":
    unittest.main()
