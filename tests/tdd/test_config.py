"""Configuration de Chiron : DSN, défauts et valeurs lues dans l'environnement."""
import os
import unittest
from unittest import mock

import chiron_env
import config


class ConfigTest(unittest.TestCase):
    def test_settings_come_from_environment(self):
        settings = config.settings

        self.assertEqual(settings.dsn, chiron_env.ENV["CHIRON_DB_DSN"])
        self.assertEqual(settings.source_path, "/tdd/cours")
        self.assertEqual(settings.port, 18782)
        self.assertEqual(settings.top_k, 7)

    def test_dsn_assembled_from_pg_variables_without_explicit_dsn(self):
        env = {k: v for k, v in chiron_env.ENV.items() if k != "CHIRON_DB_DSN"}

        with mock.patch.dict(os.environ, env, clear=True):
            dsn = config._build_dsn()

        self.assertEqual(dsn, "host=pg-tdd port=6543 dbname=db-tdd user=user-tdd password=pw-tdd")

    def test_defaults_without_environment(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(config, "_load_dotenv"):
            settings = config.load_settings()

        expected = config.Settings(
            dsn="host=chiron-db port=5432 dbname=chiron user=chiron password=chiron",
            source_path="/data/cours",
            port=8782,
            top_k=5,
        )
        self.assertEqual(settings, expected)


if __name__ == "__main__":
    unittest.main()
