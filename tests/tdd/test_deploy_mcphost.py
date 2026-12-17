"""deploy/<hôte>/compose.yaml : configuration résolue par `docker compose config` (local, sans démarrer)."""
import json
import os
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "servers.toml"
if not CONFIG.exists():  # dossiers locaux à l'hôte, jamais versionnés : absents d'un clone
    raise unittest.SkipTest("config/servers.toml absent")

# pile de l'hôte de knowledge ; son nom réel n'est que dans la config locale
SERVERS = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["servers"]
KNOWLEDGE = SERVERS["knowledge"]
MCPHOST = ROOT / "deploy" / KNOWLEDGE["host"]
FAKE_ENV = "PG_PASSWORD=factice\n"

# base jointe par les variables libpq : le mot de passe reste hors de tout DSN rendu
LIBPQ_ENV = {"PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD", "OLLAMA_BASE_URL", "EMBED_MODEL"}
MCP_ENV = LIBPQ_ENV | {"KNOWLEDGE_COURS_DIR", "MCP_TRANSPORT", "MCP_HTTP_PORT", "MCP_AUTH_TOKEN"}
INGEST_ENV = LIBPQ_ENV | {"KNOWLEDGE_SOURCE", "KNOWLEDGE_SOURCE_PATH"}


def compose_config(*env_files):
    """`docker compose config` en JSON dans deploy/<hôte>/, avec ces fichiers d'interpolation."""

    args = ["docker", "compose"]
    for env_file in env_files:
        args += ["--env-file", str(env_file)]
    args += ["--profile", "ingest", "config", "--format", "json"]

    # environnement minimal : une variable du shell primerait sur --env-file
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME") or k.startswith("DOCKER_")}

    return subprocess.run(args, cwd=MCPHOST, capture_output=True, text=True, env=env)


@unittest.skipUnless(shutil.which("docker"), "docker absent")
class AtlasComposeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = Path(cls.tmp.name) / ".env"
        cls.env.write_text(FAKE_ENV)
        result = compose_config(MCPHOST / "servers.env", cls.env)
        if result.returncode:
            raise AssertionError(result.stderr)
        cls.config = json.loads(result.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def published(self, service):
        return [(p.get("host_ip", ""), p["published"], p["target"]) for p in self.config["services"][service]["ports"]]

    def test_only_knowledge_services(self):
        self.assertEqual(set(self.config["services"]), {"knowledge-db", "knowledge-mcp", "knowledge-ingest"})

    def test_ports_come_from_servers_toml(self):
        self.assertEqual(self.published("knowledge-mcp"), [("", str(KNOWLEDGE["port"]), 8783)])
        self.assertEqual(self.published("knowledge-db"), [("0.0.0.0", "5432", 5432)])

    def test_data_volume_is_external(self):
        # external : Compose ne crée jamais un volume vide à sa place, `down -v` ne l'efface pas
        volumes = [(v["external"], v["name"]) for v in self.config["volumes"].values()]

        self.assertEqual(volumes, [(True, SERVERS["knowledge-db"]["volume"])])

    def test_services_join_knowledge_database(self):
        services = self.config["services"]
        database = services["knowledge-db"]["environment"]

        for name, expected in (("knowledge-mcp", MCP_ENV), ("knowledge-ingest", INGEST_ENV)):
            service = services[name]
            env = service["environment"]
            with self.subTest(service=name):
                self.assertEqual(set(env), expected)
                self.assertEqual(env["PGHOST"], "knowledge-db")
                self.assertEqual((env["PGDATABASE"], env["PGUSER"], env["PGPASSWORD"]),
                                 (database["POSTGRES_DB"], database["POSTGRES_USER"], "factice"))
                self.assertEqual(service["depends_on"]["knowledge-db"]["condition"], "service_healthy")
        self.assertEqual(services["knowledge-mcp"]["environment"]["MCP_AUTH_TOKEN"], "")
        self.assertEqual(services["knowledge-ingest"]["profiles"], ["ingest"])
        self.assertFalse(any("env_file" in s for s in services.values()))

    def test_mounts_courses_read_only_at_same_path(self):
        # même cible au serveur et à l'ingestion : les chemins indexés se relisent par read_document
        for name in ("knowledge-mcp", "knowledge-ingest"):
            service = self.config["services"][name]
            mounts = [(v["source"], v["target"], v.get("read_only")) for v in service["volumes"]]
            with self.subTest(service=name):
                self.assertEqual(mounts, [(KNOWLEDGE["source_dir"], "/data/cours", True)])
        self.assertEqual(self.config["services"]["knowledge-mcp"]["environment"]["KNOWLEDGE_COURS_DIR"], "/data/cours")
        self.assertEqual(self.config["services"]["knowledge-ingest"]["environment"]["KNOWLEDGE_SOURCE_PATH"], "/data/cours")

    def test_embedding_host_resolvable(self):
        # le DNS de Docker ignore le /etc/hosts de l'hôte : l'hôte d'Ollama est déclaré au conteneur
        for name in ("knowledge-mcp", "knowledge-ingest"):
            service = self.config["services"][name]
            embed_host = urlparse(service["environment"]["OLLAMA_BASE_URL"]).hostname
            with self.subTest(service=name):
                self.assertEqual(service["extra_hosts"], [f"{embed_host}={KNOWLEDGE['embed_host_ip']}"])

    def test_missing_servers_env_fails(self):
        result = compose_config(self.env)

        self.assertNotEqual(result.returncode, 0)

    def test_missing_password_fails(self):
        result = compose_config(MCPHOST / "servers.env")

        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
