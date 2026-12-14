"""Fixe tout l'environnement lu par Chiron, puis rend `$CHIRON_DIR` importable à plat.

À importer en premier par chaque test : `config.settings` et les constantes de `embed.py`
et `chunking.py` sont figés au premier import.
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
CHIRON_DIR = Path(os.environ.get("CHIRON_DIR", "servers/chiron"))
if not CHIRON_DIR.is_absolute():
    CHIRON_DIR = ROOT / CHIRON_DIR

ENV = {
    "CHIRON_DB_DSN": "host=tdd-invalide port=1 dbname=x user=x password=x",
    "PG_HOST": "pg-tdd",
    "PG_PORT": "6543",
    "PG_DB": "db-tdd",
    "PG_USER": "user-tdd",
    "PG_PASSWORD": "pw-tdd",
    "OLLAMA_BASE_URL": "http://ollama-tdd:1",
    "EMBED_MODEL": "modele-tdd",
    "EMBED_QUERY_PREFIX": "search_query: ",
    "EMBED_DOC_PREFIX": "search_document: ",
    "EMBED_DIM": "768",
    "SEMANTIC_BUFFER_SIZE": "1",
    "SEMANTIC_BREAKPOINT_PCT": "95",
    "SOURCE_PATH": "/tdd/cours",
    "CHIRON_PORT": "18782",
    "CHIRON_TOP_K": "7",
}

os.environ.update(ENV)
sys.path.insert(0, str(CHIRON_DIR))
