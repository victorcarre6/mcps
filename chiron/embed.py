"""Client d'embeddings (Ollama Gpuhost) — nomic-embed-text-v2-moe, 768d.

Modèle = invariant du méta-projet (cf. METAPROJECT §2). nomic exige des **préfixes de tâche**
(``search_query:`` côté requête, ``search_document:`` côté corpus) — sans eux, le
retrieval se dégrade. Préfixes overridables par env (mettre vide pour les désactiver).

EMBED_DIM doit correspondre à ``vector(N)`` dans schema.sql.
"""
from __future__ import annotations

import os
from functools import lru_cache

import ollama

_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://gpuhost:11434")
_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text-v2-moe")
_QUERY_PREFIX = os.environ.get("EMBED_QUERY_PREFIX", "search_query: ")
_DOC_PREFIX = os.environ.get("EMBED_DOC_PREFIX", "search_document: ")

EMBED_DIM = int(os.environ.get("EMBED_DIM", "768"))


@lru_cache
def _client() -> ollama.Client:
    return ollama.Client(host=_BASE_URL)


def embed_query(text: str) -> list[float]:
    """Embedding d'une requête utilisateur (préfixe ``search_query:``)."""
    return _client().embeddings(model=_MODEL, prompt=_QUERY_PREFIX + text)["embedding"]


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Embeddings d'un lot de chunks de corpus (préfixe ``search_document:``)."""
    return [
        _client().embeddings(model=_MODEL, prompt=_DOC_PREFIX + t)["embedding"]
        for t in texts
    ]
