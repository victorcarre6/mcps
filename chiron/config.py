"""Configuration du serveur MCP Chiron — standalone (variables d'environnement).

Sans dépendance lourde : lecture directe de ``os.environ`` avec des défauts sûrs.
Charge un ``.env`` voisin s'il existe (sans requérir python-dotenv).

La config embeddings (modèle/URL/préfixes) vit dans ``embed.py`` (self-contained,
même pattern que mnemosyne/common). Ici : DSN Postgres, source des cours, chunking, port.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv() -> None:
    """Injecte les paires KEY=VALUE d'un ``.env`` voisin dans os.environ (si absentes)."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def _build_dsn() -> str:
    """DSN Postgres : ``CHIRON_DB_DSN`` complet, sinon assemblé depuis les PG_*."""
    explicit = os.environ.get("CHIRON_DB_DSN")
    if explicit:
        return explicit
    host = os.environ.get("PG_HOST", "chiron-db")
    port = os.environ.get("PG_PORT", "5432")
    db = os.environ.get("PG_DB", "chiron")
    user = os.environ.get("PG_USER", "chiron")
    password = os.environ.get("PG_PASSWORD", "chiron")
    return f"host={host} port={port} dbname={db} user={user} password={password}"


@dataclass(frozen=True)
class Settings:
    """Paramètres résolus depuis l'environnement au démarrage."""

    dsn: str
    source_path: str          # corpus de cours (ingestion ; monté :ro)
    port: int                 # port HTTP du MCP
    top_k: int                # k par défaut de search_courses
    # NB : le découpage est désormais sémantique (chunking.py) → params SEMANTIC_* lus là-bas,
    # plus de chunk_size/overlap ici.


def load_settings() -> Settings:
    _load_dotenv()
    return Settings(
        dsn=_build_dsn(),
        source_path=os.environ.get("SOURCE_PATH", "/data/cours"),
        port=int(os.environ.get("CHIRON_PORT", "8782")),
        top_k=int(os.environ.get("CHIRON_TOP_K", "5")),
    )


settings = load_settings()
