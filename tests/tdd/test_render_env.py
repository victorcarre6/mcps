"""deploy/render_env.py : servers.toml → variables d'environnement d'un hôte, stables et sans secret."""
import importlib.util
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT / "deploy").exists():  # dossiers locaux à l'hôte, jamais versionnés : absents d'un clone
    raise unittest.SkipTest("deploy/ absent")
spec = importlib.util.spec_from_file_location("render_env", ROOT / "deploy" / "render_env.py")
render_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render_env)

FICTIF = """
[servers.alpha]
host = "h1"
port = 9001
published = true
source = "servers/alpha"
compose_service = "alpha"
transport = "http"

[servers.beta-db]
host = "h1"
port = 9002
published = true
source = "servers/alpha"
compose_service = "beta-db"
volume = "alpha_beta-data"

[servers.gamma]
host = "h2"
port = 9003
published = false
source = "servers/gamma"
compose_service = "gamma"
"""


class RenderEnvTest(unittest.TestCase):
    def test_variables_of_one_host_sorted(self):
        servers = tomllib.loads(FICTIF)["servers"]
        text = render_env.render(servers, "h1")
        lines = [line for line in text.splitlines() if line and not line.startswith("#")]

        expected = [
            "ALPHA_PORT=9001",
            "ALPHA_TRANSPORT=http",
            "BETA_DB_PORT=9002",
            "BETA_DB_VOLUME=alpha_beta-data",
        ]
        self.assertEqual(lines, expected)

    def test_output_is_stable(self):
        servers = tomllib.loads(FICTIF)["servers"]

        self.assertEqual(render_env.render(servers, "h1"), render_env.render(servers, "h1"))

    def test_secret_like_key_refused(self):
        servers = tomllib.loads(FICTIF + 'password = "x"\n')["servers"]

        with self.assertRaises(SystemExit):
            render_env.render(servers, "h2")

    def test_committed_mcphost_env_is_up_to_date(self):
        servers = tomllib.loads((ROOT / "config" / "servers.toml").read_text(encoding="utf-8"))["servers"]
        host = servers["knowledge"]["host"]
        committed = (ROOT / "deploy" / host / "servers.env").read_text(encoding="utf-8")

        self.assertEqual(committed, render_env.render(servers, host))


if __name__ == "__main__":
    unittest.main()
