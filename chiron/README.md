# chiron-mcp — base de connaissances de cours (pgvector)

> Chiron (Χείρων), le centaure précepteur. Stack MCP **standalone** (`mcps/chiron/`, HTTP `:8782`)
> qui chunke/embedde un corpus de cours et l'expose en **recherche sémantique read-only**.
> Stockage vectoriel : **Postgres + pgvector** (≠ Qdrant/Chroma du reste de la constellation —
> choix assumé, cf. [`../../docs/EXPLANATIONS.md`](../../docs/EXPLANATIONS.md) §9). Embeddings
> `nomic-embed-text-v2-moe` (768d) via Ollama Gpuhost — invariant du méta-projet.

---

## Architecture

```
cours (.md/.txt, NAS :ro)
   └─ ingest.py ─ chunking.py (découpe sémantique, Gpuhost) ─ embed.py (Ollama Gpuhost, search_document:)
        └─ upsert ──► Postgres/pgvector  (table chunks, index HNSW cosine)
                          ▲
   client MCP ─ search_courses(query) ─ embed.py (search_query:) ─ db.py (<=> cosine, read-only)
```

| Fichier | Rôle |
|---------|------|
| `schema.sql` | `CREATE EXTENSION vector` + table `chunks` + index **HNSW** cosine (injecté au 1er init DB) |
| `chunking.py` | découpage **sémantique** (LlamaIndex `SemanticSplitterNodeParser` + embeddings Gpuhost) — dépend de Gpuhost |
| `embed.py` | client Ollama Gpuhost, préfixes nomic `search_query:` / `search_document:` |
| `db.py` | requêtes pgvector **paramétrées, read-only** (pool psycopg3 + `register_vector`) |
| `ingest.py` | pipeline d'écriture (chunk → embed → upsert idempotent) — **hors serveur** |
| `server.py` | FastMCP HTTP `:8782`, 4 tools read-only |

---

## Tools (read-only)

| Tool | Rôle |
|------|------|
| `search_courses(query, k=5, doc="")` | k passages les plus proches (cosinus). `doc` restreint à un document |
| `list_courses()` | documents indexés + nb de chunks |
| `get_chunk(doc_path, chunk_idx, window=1)` | un chunk + ses voisins (contexte de lecture) |
| `course_stats()` | `{chunks, docs}` |

Écriture = `ingest.py` seul (le serveur ouvre ses connexions en transaction read-only).

---

## Déploiement (Mcphost)

```bash
cd ~/ancienne-copie/mcps/chiron
cp .env.example .env          # ajuster PG_PASSWORD, OLLAMA_BASE_URL, CHIRON_SOURCE_DIR

# 1. base pgvector + serveur MCP
docker compose up -d --build
curl http://localhost:8782/healthz        # {"status":"ok","service":"chiron-mcp","chunks":0,"docs":0}

# 2. (ré)indexation du corpus (one-shot, NAS :ro, embeddings via Gpuhost)
docker compose --profile ingest run --rm chiron-ingest
curl http://localhost:8782/healthz        # chunks/docs > 0
```

⚠️ **RAM Mcphost (8 Go)** : ce conteneur Postgres s'ajoute à Qdrant + Chroma + NemoClaw.
À budgéter ([`../../../ROADMAP.md`](../../../ROADMAP.md) § Risques).
⚠️ **Gpuhost requis** pour l'ingestion **et** la recherche (embedding de la requête). Gpuhost éteint → `search_courses` échoue (la base reste interrogeable en SQL brut).

---

## S'entraîner avec pgvector (psql)

La base est exposée sur l'hôte (`localhost:5433` par défaut) — idéal pour pratiquer le setup/la query :

```bash
psql "host=localhost port=5433 dbname=chiron user=chiron password=chiron"
```

```sql
-- l'extension et le schéma sont déjà créés par schema.sql
\dx                                  -- vérifier l'extension `vector`
\d chunks                            -- inspecter la table

-- combien de vecteurs ?
SELECT count(*), count(DISTINCT doc_path) FROM chunks;

-- voisins d'un chunk donné (sans embedding de requête) — distance cosinus <=>
SELECT doc_path, chunk_idx, 1 - (embedding <=> (SELECT embedding FROM chunks WHERE id = 1)) AS score
FROM chunks
ORDER BY embedding <=> (SELECT embedding FROM chunks WHERE id = 1)
LIMIT 5;

-- inspecter le plan : l'index HNSW doit être utilisé sur un ORDER BY ... <=> ... LIMIT k
EXPLAIN ANALYZE
SELECT id FROM chunks ORDER BY embedding <=> (SELECT embedding FROM chunks WHERE id = 1) LIMIT 5;
```

**Opérateurs pgvector** : `<->` (L2), `<=>` (cosinus), `<#>` (produit scalaire négatif).
Ici cosinus (`vector_cosine_ops`) car les embeddings nomic se comparent en cosinus.
Réglage recall/vitesse côté requête : `SET hnsw.ef_search = 100;` (défaut 40).

---

## Vérification (recette)

```bash
# tests : cas vide (offline) ; le découpage sémantique réel = intégration (skip, requiert Gpuhost)
python -m pytest tests/ -q

# smoke live (nécessite la base + Gpuhost) :
docker compose up -d --build && curl http://localhost:8782/healthz
```

Critères : `/healthz` = `ok`, `list_courses`/`course_stats` cohérents après ingestion,
`search_courses` renvoie des passages pertinents triés par `score` décroissant.

---

## Notes

- **Découpage sémantique** : `chunking.py` = LlamaIndex `SemanticSplitterNodeParser` (embeddings Gpuhost) →
  coupe aux ruptures de sens. Réglages env `SEMANTIC_BUFFER_SIZE` / `SEMANTIC_BREAKPOINT_PCT`.
  Conséquence : l'ingestion dépend de Gpuhost (déjà le cas pour l'embedding de stockage) ; pas de taille
  max dure (gros chunk possible → garde-fou `SentenceSplitter` si besoin).
- **Dimension figée** : `EMBED_DIM` (768) doit == `vector(N)` de `schema.sql`. Changer de modèle
  d'embedding ⇒ rebuild de la table.
- **Idempotence** : ré-ingérer m-et-à-jour les chunks modifiés (`ON CONFLICT … DO UPDATE`) et purge
  la queue obsolète d'un document raccourci.
- **PDF** : non géré (corpus `.md`/`.txt`). Extension = ajouter un extracteur dans `ingest.py`.
- À déployer : mettre à jour le registre des ports ([`../../docs/MCP_BUILD_GUIDELINES.md`](../../docs/MCP_BUILD_GUIDELINES.md) §6),
  le tableau « Déjà construit » de [`../IDEAS.md`](../IDEAS.md) et `resources/Mcphost.md`.
```
