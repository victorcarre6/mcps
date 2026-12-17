"""Disposition du monorepo : la source des serveurs est ici, plus aucun miroir tiré d'un hôte."""
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# dossiers locaux à l'hôte, jamais versionnés : absents d'un clone
ARCHIVE = ROOT / "lab" / "archive"
DEPLOY = ROOT / "deploy"
CONFIG = ROOT / "config" / "servers.toml"
LOCAL = (ROOT / "lab", DEPLOY, CONFIG)


class LayoutTest(unittest.TestCase):
    @unittest.skipUnless(ARCHIVE.exists(), "lab/ absent")
    def test_pull_script_archived_not_active(self):
        self.assertFalse((ROOT / "pull.sh").exists())
        self.assertTrue((ROOT / "lab" / "archive" / "pull.sh").exists())

    def test_servers_layout(self):
        self.assertTrue((ROOT / "servers" / "chiron" / "server.py").exists())
        self.assertFalse((ROOT / "chiron").exists())
        self.assertFalse((ROOT / "webcrawler").is_symlink())

    def test_webcrawler_links_to_firecrawl(self):
        link = ROOT / "servers" / "webcrawler"

        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), (ROOT.parent / "firecrawl" / "mcp").resolve())

    @unittest.skipUnless(ARCHIVE.exists(), "lab/ absent")
    def test_chiron_tests_archived_not_shipped(self):
        archived = ROOT / "lab" / "archive" / "chiron" / "tests" / "test_chunk.py"

        self.assertTrue(archived.exists())
        self.assertFalse((ROOT / "servers" / "chiron" / "tests").exists())
        self.assertIn("chiron/tests/", (ROOT / "lab" / "archive" / "INVENTAIRE.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(ARCHIVE.exists(), "lab/ absent")
    def test_mnemosyne_archived(self):
        self.assertFalse((ROOT / "mnemosyne").exists())
        self.assertTrue((ROOT / "lab" / "archive" / "mnemosyne" / "refs-mcp" / "server.py").exists())
        self.assertIn("mnemosyne/", (ROOT / "lab" / "archive" / "INVENTAIRE.md").read_text(encoding="utf-8"))

    def test_relative_links_resolve(self):
        docs = [ROOT / "README.md", ROOT / "AGENTS.md", *sorted((ROOT / "docs").rglob("*.md"))]
        for doc in docs:
            text = doc.read_text(encoding="utf-8")
            targets = re.findall(r"\]\(([^)#\s]+)", text)
            relative = [t for t in targets if "://" not in t]
            for target in relative:
                path = (doc.parent / target).resolve()

                # lien vers un projet voisin : vérifié seulement si ce projet est présent
                top = Path(os.path.commonpath([path, ROOT]))
                project = top / path.relative_to(top).parts[0]
                if not path.is_relative_to(ROOT) and not project.exists():
                    continue

                # lien vers un chemin local à l'hôte : vérifié seulement si ce chemin existe ici
                if any(path.is_relative_to(local) and not local.exists() for local in LOCAL):
                    continue

                with self.subTest(doc=doc.name, link=target):
                    self.assertTrue(path.exists())

    def test_readme_links_convention(self):
        self.assertIn("](docs/servers/CONVENTION.md)", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_docs_do_not_tell_to_pull(self):
        for name in ("README.md", "AGENTS.md"):
            with self.subTest(doc=name):
                self.assertNotIn("./pull.sh", (ROOT / name).read_text(encoding="utf-8"))

    @unittest.skipUnless(DEPLOY.exists(), "deploy/ absent")
    def test_chiron_activation_matches_mcphost_compose(self):
        import tomllib

        host = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["servers"]["chiron"]["host"]
        compose = (DEPLOY / host / "compose.yaml").read_text(encoding="utf-8")
        pattern = r"cd [^ ]+/deploy/<hôte> && docker compose --env-file servers\.env --env-file \.env up -d --no-deps --build ([\w-]+)"

        for name in ("README.md", "AGENTS.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            services = re.findall(pattern, text)
            with self.subTest(doc=name):
                self.assertTrue(services)
                self.assertIn("deploy/rsync.sh", text)
                for service in services:
                    self.assertIn(f"\n  {service}:\n", compose)

    @unittest.skipUnless(CONFIG.exists(), "config/servers.toml absent")
    def test_webcrawler_usage_page(self):
        import tomllib

        server = tomllib.loads((ROOT / "config" / "servers.toml").read_text(encoding="utf-8"))["servers"]["webcrawler"]
        page = (ROOT / "docs" / "servers" / "webcrawler.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        self.assertIn(f":{server['gateway_port']}{server['gateway_path']}", page)
        self.assertIn("Authorization: Bearer", page)
        self.assertIn("https://github.com/victorcarre6/webcrawler/blob/main/mcp/README.md", page)
        self.assertIn("](docs/servers/webcrawler.md)", readme)

    @unittest.skipUnless(CONFIG.exists(), "config/servers.toml absent")
    def test_chiron_client_page(self):
        import json
        import tomllib

        server = tomllib.loads((ROOT / "config" / "servers.toml").read_text(encoding="utf-8"))["servers"]["chiron"]
        page = (ROOT / "docs" / "servers" / "chiron.md").read_text(encoding="utf-8")
        snippet = json.loads(re.search(r"```json\n(.*?)```", page, re.S).group(1))
        entry = snippet["mcpServers"]["chiron"]

        self.assertEqual(entry["type"], "http")
        self.assertTrue(entry["url"].endswith(f":{server['port']}/mcp"))  # /mcp/ répond 307
        self.assertEqual(entry["headers"], {"Authorization": "Bearer ${CHIRON_MCP_TOKEN}"})  # variable, jamais une valeur
        for retired in ("refs", "mnemosyne-refs"):
            self.assertIn(f"`{retired}`", page)
        self.assertIn("](docs/servers/chiron.md)", (ROOT / "README.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(CONFIG.exists(), "config/servers.toml absent")
    def test_knowledge_client_page(self):
        import json
        import tomllib

        server = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["servers"]["knowledge"]
        page = (ROOT / "docs" / "servers" / "knowledge-client.md").read_text(encoding="utf-8")
        snippet = json.loads(re.search(r"```json\n(.*?)```", page, re.S).group(1))
        entry = snippet["mcpServers"]["knowledge"]

        self.assertEqual(entry["type"], "http")
        self.assertTrue(entry["url"].endswith(f":{server['port']}/mcp"))
        self.assertEqual(entry["headers"], {"Authorization": "Bearer ${KNOWLEDGE_MCP_TOKEN}"})
        self.assertIn("](docs/servers/knowledge-client.md)", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("](knowledge-client.md)", (ROOT / "docs" / "servers" / "knowledge.md").read_text(encoding="utf-8"))

    def test_server_sheets_follow_template(self):
        servers_doc = ROOT / "docs" / "servers"
        headings = lambda path: re.findall(r"^## (.+)$", path.read_text(encoding="utf-8"), re.M)
        template = headings(servers_doc / "_FICHE.md")

        self.assertEqual(template, [
            "But", "Usages", "Outils pressentis", "Données et logique existantes",
            "Hôte, transport et port", "Garde-fous", "Boilerplate de départ",
            "Critère de MVP", "Questions ouvertes", "Sources",
        ])
        for sheet in servers_doc.glob("*.md"):
            if sheet.read_text(encoding="utf-8").startswith("# Fiche — "):
                self.assertEqual(headings(sheet), template, sheet.name)

    def test_ayn_thor_sheet_points_to_its_design(self):
        sheet = (ROOT / "docs" / "servers" / "ayn-thor.md").read_text(encoding="utf-8")

        for name in ("README.md", "ARCHITECTURE.md", "CONTRAT-OUTILS.md"):
            self.assertIn(f"ayn-thor/mcp/{name})", sheet)


if __name__ == "__main__":
    unittest.main()
