"""Rejoue les cas TNR de Chiron dans un process dédié, contre une base pgvector déjà lancée.

Appelé par harness.py, jamais directement. Toute la configuration arrive par l'environnement
(fixée par harness.py avant l'import du code de Chiron, dont `settings` est figé à l'import).

Usage : python run_cases.py CODE_DIR CASES_JSON IDS OUT_JSON CONTAINER
- IDS : identifiants d'unités séparés par des virgules, ou `all` ;
- CONTAINER : conteneur pgvector, arrêté à la fin pour le cas /healthz « base coupée ».
"""
import asyncio
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from llama_index.core.embeddings import BaseEmbedding

DIM = 768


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
    """Remplace ollama.Client dans embed.py."""

    def embed(self, model, input, truncate):
        return {"embeddings": [fake_vector(text) for text in input]}


class FakeOllamaEmbedding(BaseEmbedding):
    """Remplace OllamaEmbedding dans chunking.py (mêmes arguments de construction)."""

    base_url: str = ""

    def _get_query_embedding(self, query):
        return fake_vector(query)

    async def _aget_query_embedding(self, query):
        return fake_vector(query)

    def _get_text_embedding(self, text):
        return fake_vector(text)


def short_hash(text):
    """Empreinte courte d'un contenu : garde les fichiers de référence petits."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def normalize_rows(rows):
    """Sortie d'outil comparable : contenu remplacé par longueur + empreinte, score arrondi."""

    normalized = []
    for row in rows:
        item = dict(row)
        if "content" in item:
            content = item.pop("content")
            item["content_len"] = len(content)
            item["content_sha"] = short_hash(content)
        if "score" in item:
            item["score"] = round(float(item["score"]), 6)
        normalized.append(item)

    return normalized


def normalize_error(message):
    """Retire de l'erreur ce qui varie d'un lancement à l'autre (ports, adresses)."""
    return re.sub(r"\d{4,5}", "PORT", message)


def write_docs(source, docs, key):
    """Remplace le contenu du dossier source par les documents donnés (texte `key`)."""

    shutil.rmtree(source, ignore_errors=True)
    source.mkdir(parents=True)
    for doc in docs:
        path = source / doc["doc_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(doc[key], encoding="utf-8")


def dump_table(conn):
    """État complet de la table chunks après une ingestion."""

    sql = """
        SELECT doc_path, chunk_idx, length(content) AS content_len,
               left(encode(sha256(convert_to(content, 'UTF8')), 'hex'), 12) AS content_sha,
               metadata, left(md5(embedding::text), 12) AS embedding_md5
        FROM chunks ORDER BY doc_path, chunk_idx
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql)
        rows = cur.fetchall()

    return rows


def healthz(server):
    """Appelle la route /healthz et rend statut HTTP + corps normalisé."""

    response = asyncio.run(server.healthz(None))
    body = json.loads(response.body)
    if "error" in body:
        body["error"] = normalize_error(body["error"])

    return {"status_code": response.status_code, "body": body}


def run_unit(unit, mods, conn, source):
    """Tous les cas d'une unité, sur une table vidée : l'unité ne dépend d'aucune autre."""

    server, ingest = mods["server"], mods["ingest"]
    doc_path = unit["doc_path"]
    query = unit["queries"][0]
    result = {}

    # ingestion v1
    conn.execute("TRUNCATE chunks")
    write_docs(source, [unit], "text")
    ingest.ingest()
    result["ingest_v1"] = dump_table(conn)
    n_v1 = len(result["ingest_v1"])

    # outils sur la v1
    last = max(n_v1 - 1, 0)
    result["search_default_k"] = normalize_rows(server.search_courses(query))
    result["search_doc_k2"] = normalize_rows(server.search_courses(query, k=2, doc=doc_path))
    result["search_absent_doc"] = normalize_rows(server.search_courses(query, doc="absent.md"))
    result["get_chunk_first"] = normalize_rows(server.get_chunk(doc_path, 0))
    result["get_chunk_last"] = normalize_rows(server.get_chunk(doc_path, last))
    result["get_chunk_mid_w2"] = normalize_rows(server.get_chunk(doc_path, n_v1 // 2, window=2))
    result["list_courses"] = server.list_courses()
    result["course_stats"] = server.course_stats()

    # ingestion v2 (raccourcie) : purge de la queue obsolète
    write_docs(source, [unit], "text_v2")
    ingest.ingest()
    result["ingest_v2"] = dump_table(conn)
    result["get_chunk_old_last"] = normalize_rows(server.get_chunk(doc_path, last))

    return result


def run_global(cases, mods, conn, source, container):
    """Cas globaux take-all : corpus de plusieurs documents, puis /healthz base ouverte et coupée."""

    server, ingest = mods["server"], mods["ingest"]
    result = {}

    # corpus multi-documents
    conn.execute("TRUNCATE chunks")
    write_docs(source, cases["corpus"], "text")
    ingest.ingest()
    result["ingest"] = dump_table(conn)
    result["list_courses"] = server.list_courses()
    result["course_stats"] = server.course_stats()
    result["search"] = [normalize_rows(server.search_courses(q)) for q in cases["global_queries"]]
    result["healthz_ok"] = healthz(server)

    # base coupée
    conn.close()
    subprocess.run(["docker", "stop", "-t", "1", container], check=True, capture_output=True)
    result["healthz_down"] = healthz(server)

    return result


def main():
    """Charge le code de Chiron avec les faux embeddings, rejoue les cas, écrit le JSON."""

    code_dir, cases_path, ids, out_path, container = sys.argv[1:6]
    cases = json.loads(Path(cases_path).read_text(encoding="utf-8"))
    wanted = None if ids == "all" else set(ids.split(","))
    units = [u for u in cases["units"] if wanted is None or u["id"] in wanted]

    # code de Chiron avec les faux embeddings, avant tout appel
    sys.path.insert(0, code_dir)
    with contextlib.redirect_stdout(io.StringIO()):
        import chunking
        import embed
        import ingest
        import server
    embed._client = FakeOllamaClient
    chunking.OllamaEmbedding = FakeOllamaEmbedding
    mods = {"server": server, "ingest": ingest}

    # rejeu, sorties du code (audit, ingest) absorbées, sur stdout comme sur stderr
    source = Path(os.environ["SOURCE_PATH"])
    conn = psycopg.connect(os.environ["CHIRON_DB_DSN"], autocommit=True)
    results = {"units": {}}
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        started = time.perf_counter()
        for unit in units:
            results["units"][unit["id"]] = run_unit(unit, mods, conn, source)
        results["seconds"] = time.perf_counter() - started  # latence : unités seules, imports exclus
        results["global"] = run_global(cases, mods, conn, source, container)

    Path(out_path).write_text(json.dumps(results, ensure_ascii=False, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
