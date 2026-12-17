"""Embeddings Ollama nomic-embed-text-v2-moe, 768 dimensions (repris de servers/chiron/embed.py).

nomic attend un préfixe de tâche : `search_document: ` côté corpus, `search_query: ` côté requête
(`EMBED_DOC_PREFIX`, `EMBED_QUERY_PREFIX` ; vide = désactivé). Au-delà du contexte du modèle,
Ollama tronque au lieu de refuser. Réglages lus à l'appel : `OLLAMA_BASE_URL`, `EMBED_MODEL`.
"""
import os
from functools import lru_cache

import ollama


@lru_cache
def client():
    return ollama.Client(host=os.environ.get("OLLAMA_BASE_URL", "http://gpuhost:11434"))


def embed_query(text):
    """Embedding d'une requête de recherche."""

    prefix = os.environ.get("EMBED_QUERY_PREFIX", "search_query: ")
    model = os.environ.get("EMBED_MODEL", "nomic-embed-text-v2-moe")

    return client().embed(model=model, input=[prefix + text], truncate=True)["embeddings"][0]


def embed_documents(texts):
    """Embeddings d'un lot de passages du corpus, dans l'ordre de `texts`."""

    prefix = os.environ.get("EMBED_DOC_PREFIX", "search_document: ")
    inputs = [prefix + text for text in texts]
    model = os.environ.get("EMBED_MODEL", "nomic-embed-text-v2-moe")

    return client().embed(model=model, input=inputs, truncate=True)["embeddings"]
