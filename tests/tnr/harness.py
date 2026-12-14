"""Harnais TNR de Chiron : base pgvector éphémère, rejeu des cas, régressions plantées sur copie.

Usage : python tests/tnr/harness.py [--mutation N] [--ids u01,u02] --out FICHIER
- le code testé est lu dans $CHIRON_DIR (défaut `servers/chiron`) ;
- `--mutation N` (1 à 6) applique une régression plantée à une copie temporaire du code ;
- la sortie JSON donne, par unité et pour les cas globaux, le résultat normalisé et son sha256.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "data" / "tnr" / "cases.json"
IMAGE = "pgvector/pgvector:pg17"

# régressions plantées : fichier, texte d'origine, texte muté (une occurrence exacte)
MUTATIONS = {
    1: ("db.py", "1 - (embedding <=> %(vec)s) AS score", "(embedding <=> %(vec)s) AS score"),
    2: ("db.py", '"lo": chunk_idx - window, "hi": chunk_idx + window', '"lo": chunk_idx - window + 1, "hi": chunk_idx + window + 1'),
    3: ("ingest.py", "chunk_idx >= %s", "chunk_idx > %s"),
    4: ("embed.py", "_embed([_QUERY_PREFIX + text])", "_embed([text])"),
    5: ("server.py", "k=k or settings.top_k", "k=k"),
    6: ("server.py", "status_code=503)", "status_code=200)"),
}


def mutate(code_dir, number, workdir):
    """Copie le code dans `workdir` et y applique la régression `number`."""

    target = workdir / "code"
    shutil.copytree(code_dir, target, ignore=shutil.ignore_patterns("__pycache__", ".env"))

    filename, old, new = MUTATIONS[number]
    path = target / filename
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit(f"mutation {number} : motif introuvable ou ambigu dans {filename}")
    path.write_text(text.replace(old, new), encoding="utf-8")

    return target


def start_db(code_dir):
    """Lance un pgvector jetable avec schema.sql ; rend (nom du conteneur, DSN) une fois prêt."""

    # conteneur sur un port libre de la boucle locale
    name = f"chiron-tnr-{uuid.uuid4().hex[:8]}"
    schema = (code_dir / "schema.sql").resolve()
    command = [
        "docker", "run", "-d", "--rm", "--name", name,
        "-e", "POSTGRES_DB=chiron", "-e", "POSTGRES_USER=chiron", "-e", "POSTGRES_PASSWORD=chiron",
        "-v", f"{schema}:/docker-entrypoint-initdb.d/10-schema.sql:ro",
        "-p", "127.0.0.1::5432", IMAGE,
    ]
    subprocess.run(command, check=True, capture_output=True)
    port = subprocess.run(["docker", "port", name, "5432/tcp"], check=True, capture_output=True, text=True)
    host_port = port.stdout.split()[0].rsplit(":", 1)[1]
    dsn = f"host=127.0.0.1 port={host_port} dbname=chiron user=chiron password=chiron"

    # prêt = TCP ouvert après l'init (le serveur d'init n'écoute que sur socket) et table créée
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(dsn, connect_timeout=2) as conn:
                if conn.execute("SELECT to_regclass('public.chunks')").fetchone()[0]:
                    return name, dsn
        except psycopg.OperationalError:
            pass
        time.sleep(0.5)

    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    raise SystemExit("pgvector éphémère : pas prêt en 60 s")


def worker_env(dsn, source):
    """Environnement complet du code testé : toutes les variables lues sont fixées."""

    env = dict(os.environ)
    env.update({
        "CHIRON_DB_DSN": dsn,
        "PG_HOST": "127.0.0.1",
        "PG_PORT": "5432",
        "PG_DB": "chiron",
        "PG_USER": "chiron",
        "PG_PASSWORD": "chiron",
        "OLLAMA_BASE_URL": "http://127.0.0.1:9",
        "EMBED_MODEL": "fake-embed",
        "EMBED_QUERY_PREFIX": "search_query: ",
        "EMBED_DOC_PREFIX": "search_document: ",
        "EMBED_DIM": "768",
        "SEMANTIC_BUFFER_SIZE": "1",
        "SEMANTIC_BREAKPOINT_PCT": "95",
        "SOURCE_PATH": str(source),
        "CHIRON_PORT": "8782",
        "CHIRON_TOP_K": "3",
        "PYTHONDONTWRITEBYTECODE": "1",
    })

    return env


def digest(value):
    """sha256 du JSON canonique."""
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)

    return hashlib.sha256(canonical.encode()).hexdigest()


def run(code_dir, ids):
    """Rejoue les cas sur `code_dir` ; rend {units: {id: {sha, result}}, global: {sha, result}, seconds}."""

    with tempfile.TemporaryDirectory(prefix="chiron-tnr-") as tmp:
        workdir = Path(tmp)
        name, dsn = start_db(code_dir)
        try:
            raw = workdir / "raw.json"
            command = [sys.executable, str(Path(__file__).with_name("run_cases.py")),
                       str(code_dir), str(CASES), ids, str(raw), name]
            subprocess.run(command, check=True, env=worker_env(dsn, workdir / "cours"))
            results = json.loads(raw.read_text(encoding="utf-8"))
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)

    units = {uid: {"sha": digest(res), "result": res} for uid, res in results["units"].items()}
    output = {
        "units": units,
        "global": {"sha": digest(results["global"]), "result": results["global"]},
        "seconds": results["seconds"],
    }

    return output


def main():
    """Point d'entrée CLI."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mutation", type=int, choices=sorted(MUTATIONS), default=None)
    parser.add_argument("--ids", default="all")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    code_dir = (ROOT / os.environ.get("CHIRON_DIR", "servers/chiron")).resolve()
    with tempfile.TemporaryDirectory(prefix="chiron-mut-") as tmp:
        if args.mutation:
            code_dir = mutate(code_dir, args.mutation, Path(tmp))
        output = run(code_dir, args.ids)

    output.pop("seconds")  # durée variable : jamais dans les fichiers de référence
    output["mutation"] = args.mutation or 0
    Path(args.out).write_text(json.dumps(output, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
