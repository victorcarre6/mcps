-- chiron — schéma pgvector pour la base de connaissances de cours.
-- Exécuté automatiquement au PREMIER démarrage du conteneur Postgres
-- (monté dans /docker-entrypoint-initdb.d/). Idempotent (IF NOT EXISTS).
--
-- ⚠️ La dimension vector(768) DOIT correspondre au modèle d'embedding
--    (nomic-embed-text-v2-moe = 768d). La changer impose un rebuild de la table.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id        bigserial PRIMARY KEY,
    doc_path  text        NOT NULL,          -- chemin relatif du cours dans le corpus
    chunk_idx int         NOT NULL,          -- position du chunk dans le document (0-based)
    content   text        NOT NULL,          -- texte brut du chunk
    embedding vector(768) NOT NULL,          -- embedding nomic (768d)
    metadata  jsonb       NOT NULL DEFAULT '{}',
    UNIQUE (doc_path, chunk_idx)             -- upsert idempotent par (doc, position)
);

-- Index ANN : HNSW (build sans données préalables, recall élevé).
-- cosine → vector_cosine_ops, opérateur de requête <=> (distance cosinus).
-- Alternative IVFFlat : exige des données + tuning du paramètre `lists`.
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops);

-- Filtre/agrégat par document (list_courses, get_chunk).
CREATE INDEX IF NOT EXISTS chunks_doc_path ON chunks (doc_path);
