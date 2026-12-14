"""deploy/<hôte>/compose.yaml : configuration résolue par `docker compose config` (local, sans démarrer)."""
import json
import os
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MCPHOST = ROOT / "deploy" / "mcphost"
FAKE_ENV = "PG_PASSWORD=factice\n"

# environnement des conteneurs en service (ancien compose, sans env_file) + variables de la convention
MCP_ENV = {"PG_HOST", "PG_PORT", "PG_DB", "PG_USER", "PG_PASSWORD", "OLLAMA_BASE_URL", "EMBED_MODEL",
           "CHIRON_PORT", "MCP_TRANSPORT", "MCP_HTTP_PORT", "MCP_AUTH_TOKEN"}
INGEST_ENV = {"PG_HOST", "PG_PORT", "PG_DB", "PG_USER", "PG_PASSWORD", "OLLAMA_BASE_URL", "EMBED_MODEL", "SOURCE_PATH"}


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

    def test_ports_come_from_servers_toml(self):
        self.assertEqual(self.published("chiron-mcp"), [("", "8782", 8782)])
        self.assertEqual(self.published("chiron-db"), [("0.0.0.0", "5432", 5432)])

    def test_data_volume_is_the_existing_one(self):
        volume = self.config["volumes"]["chiron-pgdata"]

        self.assertEqual((volume["external"], volume["name"]), (True, "chiron_chiron-pgdata"))

    def test_ingest_mounts_course_source_from_servers_toml(self):
        mounts = [(v["source"], v["target"], v.get("read_only")) for v in self.config["services"]["chiron-ingest"]["volumes"]]

        self.assertEqual(mounts, [("/srv/nas/Cours", "/data/cours", True)])

    def test_embedding_host_resolvable_in_containers(self):
        # le DNS de Docker ignore le /etc/hosts de l'hôte : gpuhost (Ollama) est déclaré au conteneur
        server = tomllib.loads((ROOT / "config" / "servers.toml").read_text(encoding="utf-8"))["servers"]["chiron"]
        for name in ("chiron-mcp", "chiron-ingest"):
            with self.subTest(service=name):
                extra_hosts = self.config["services"][name]["extra_hosts"]
                self.assertEqual(extra_hosts, [f"gpuhost={server['embed_host_ip']}"])

    def test_container_environment_unchanged(self):
        services = self.config["services"]

        self.assertEqual(set(services["chiron-mcp"]["environment"]), MCP_ENV)
        self.assertEqual(set(services["chiron-ingest"]["environment"]), INGEST_ENV)
        self.assertEqual(services["chiron-mcp"]["environment"]["MCP_AUTH_TOKEN"], "")
        self.assertFalse(any("env_file" in s for s in services.values()))

    def test_missing_servers_env_fails(self):
        result = compose_config(self.env)

        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
