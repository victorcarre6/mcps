"""config/servers.toml : chargement, champs requis, ports publiés uniques par hôte, valeurs relevées."""
import os
import re
import tomllib
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "servers.toml"
if not CONFIG.exists():  # dossiers locaux à l'hôte, jamais versionnés : absents d'un clone
    raise unittest.SkipTest("config/servers.toml absent")
FIRECRAWL = ROOT / "servers" / "webcrawler" / ".."  # racine du dépôt firecrawl, par le symlink


def load():
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))["servers"]


class ServersConfigTest(unittest.TestCase):
    def test_example_mirrors_structure(self):
        # servers.example.toml, versionné, garde les tables et clés du fichier local
        config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        example = tomllib.loads((ROOT / "config" / "servers.example.toml").read_text(encoding="utf-8"))

        for section in ("servers", "reserved"):
            shape = {name: sorted(entry) for name, entry in config[section].items()}
            self.assertEqual({name: sorted(entry) for name, entry in example[section].items()}, shape)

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

    def test_published_services_reachable_from_lan(self):
        # décision L3.4 : tout service publié est joignable depuis le LAN, base comprise
        published = {name: s for name, s in load().items() if s["published"]}
        loopback = [name for name, s in published.items() if s.get("bind", "0.0.0.0") != "0.0.0.0"]

        self.assertEqual(loopback, [])

    def test_reserved_ports_cover_future_servers(self):
        reserved = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["reserved"]
        sheets = [p for p in (ROOT / "docs" / "servers").glob("*.md") if p.read_text(encoding="utf-8").startswith("# Fiche — ")]
        # ayn-thor : stdio local, sans port ; serveur déployé : sa fiche reste comme trace de conception
        expected = {p.stem for p in sheets} - {"ayn-thor"} - set(load())

        self.assertEqual(set(reserved), expected)
        for name, entry in reserved.items():
            with self.subTest(server=name):
                self.assertIsInstance(entry["host"], str)
                self.assertIsInstance(entry["port"], int)
                sheet = (ROOT / "docs" / "servers" / f"{name}.md").read_text(encoding="utf-8")
                self.assertIn(f"`{entry['port']}`", sheet)

    def test_reserved_ports_unique_and_free(self):
        config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        used = [s["port"] for s in config["servers"].values()]
        gateways = [s["gateway_port"] for s in config["servers"].values() if "gateway_port" in s]
        reserved = [r["port"] for r in config["reserved"].values()]
        ports = used + gateways + reserved
        duplicates = [port for port, count in Counter(ports).items() if count > 1]

        self.assertEqual(duplicates, [])
        self.assertNotIn(8766, reserved)  # relais de métriques d'Omphalos, en écoute (relevé L8.8)

    def test_deployed_services_have_entries(self):
        servers = load()

        host = servers["chiron"]["host"]

        # chiron et sa base sur le même hôte, qui a sa pile dans deploy/ ; webcrawler n'est pas publié
        self.assertEqual(servers["chiron"]["port"], 8782)
        self.assertEqual((servers["chiron-db"]["host"], servers["chiron-db"]["port"]), (host, 5432))
        self.assertTrue((ROOT / "deploy" / host / "compose.yaml").exists())
        self.assertFalse(servers["webcrawler"]["published"])

        # knowledge à côté de Chiron, sur le port réservé par sa fiche (libre sur l'hôte au relevé du 14:12)
        self.assertEqual((servers["knowledge"]["host"], servers["knowledge"]["port"]), (host, 8783))
        self.assertEqual(servers["knowledge"]["source_dir"], servers["chiron"]["source_dir"])


@unittest.skipUnless((FIRECRAWL / "compose.yaml").exists(), "dépôt firecrawl absent")
class WebcrawlerStackTest(unittest.TestCase):
    """L'entrée webcrawler décrit la pile firecrawl qui la déploie (son dépôt fait foi)."""

    def test_entry_matches_firecrawl_stack(self):
        server = load()["webcrawler"]
        compose = (FIRECRAWL / "compose.yaml").read_text(encoding="utf-8")
        nginx = (FIRECRAWL / "nginx.conf").read_text(encoding="utf-8")

        # bloc du service jusqu'au service suivant
        block = re.search(rf"\n  {server['compose_service']}:\n(.*?)\n  \w", compose, re.S).group(1)

        self.assertIn(f'MCP_PORT: "{server["port"]}"', block)
        self.assertIn(f"MCP_PATH: {server['gateway_path']}", block)
        self.assertNotIn("ports:", block)  # joint par la gateway seulement
        self.assertIn(f"location = {server['gateway_path']} {{", nginx)


if __name__ == "__main__":
    unittest.main()
