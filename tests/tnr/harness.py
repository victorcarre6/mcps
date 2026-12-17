"""Outils de la TNR de knowledge : base pgvector éphémère, embeddings factices, documents de test."""
import hashlib
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import psycopg
from llama_index.core.embeddings import BaseEmbedding

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "pgvector/pgvector:pg17"
DIM = 768


def start_db():
    """Lance un pgvector jetable et vide ; rend (nom du conteneur, DSN) une fois prêt."""

    # conteneur sur un port libre de la boucle locale
    name = f"knowledge-tnr-{uuid.uuid4().hex[:8]}"
    command = [
        "docker", "run", "-d", "--rm", "--name", name,
        "-e", "POSTGRES_DB=knowledge", "-e", "POSTGRES_USER=knowledge", "-e", "POSTGRES_PASSWORD=knowledge",
        "-p", "127.0.0.1::5432", IMAGE,
    ]
    subprocess.run(command, check=True, capture_output=True)
    port = subprocess.run(["docker", "port", name, "5432/tcp"], check=True, capture_output=True, text=True)
    host_port = port.stdout.split()[0].rsplit(":", 1)[1]
    dsn = f"host=127.0.0.1 port={host_port} dbname=knowledge user=knowledge password=knowledge"

    # prêt = TCP ouvert après l'init (le serveur d'init n'écoute que sur socket)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(dsn, connect_timeout=2):
                return name, dsn
        except psycopg.OperationalError:
            time.sleep(0.5)

    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    raise SystemExit("pgvector éphémère : pas prêt en 60 s")


def fake_vector(text):
    """Embedding factice déterministe : sac de mots haché sur 768 dimensions, normalisé."""

    vec = [0.0] * DIM
    for token in re.findall(r"\w+", text.lower()):
        digest = hashlib.sha256(token.encode()).digest()
        idx = int.from_bytes(digest[:4], "big") % DIM
        sign = 1.0 if digest[4] % 2 else -1.0
        vec[idx] += sign * (1.0 + digest[5] / 255)

    norm = sum(v * v for v in vec) ** 0.5 or 1.0

    return [v / norm for v in vec]


class FakeOllamaClient:
    """Remplace ollama.Client dans embedder.py."""

    def embed(self, model, input, truncate):
        return {"embeddings": [fake_vector(text) for text in input]}


class FakeOllamaEmbedding(BaseEmbedding):
    """Remplace OllamaEmbedding dans splitter.py (mêmes arguments de construction)."""

    base_url: str = ""

    def _get_query_embedding(self, query):
        return fake_vector(query)

    async def _aget_query_embedding(self, query):
        return fake_vector(query)

    def _get_text_embedding(self, text):
        return fake_vector(text)


def write_docs(source, docs, key):
    """Remplace le contenu du dossier source par les documents donnés (texte `key`)."""

    shutil.rmtree(source, ignore_errors=True)
    source.mkdir(parents=True)
    for doc in docs:
        path = source / doc["doc_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(doc[key], encoding="utf-8")
