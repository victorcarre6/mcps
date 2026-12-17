-- knowledge — schéma des passages : dense (pgvector) + plein texte français (tsvector).
-- Base partagée avec Chiron (sa table reste `chunks`, jamais touchée ici) : aucun service ni volume neuf.
-- Appliqué par le profil d'ingestion avant chaque passe ; idempotent (IF NOT EXISTS), sans DROP.
--
-- La dimension vector(768) suit le modèle d'embedding de Chiron (nomic-embed-text-v2-moe) ;
-- la changer impose de reconstruire la table.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS passages (
    id        bigserial   PRIMARY KEY,
    source    text        NOT NULL,          -- cours, refs, projects
    doc_path  text        NOT NULL,          -- chemin relatif du document dans sa source
    chunk_idx int         NOT NULL,          -- position du passage dans le document (0-based)
    content   text        NOT NULL,
    embedding vector(768) NOT NULL,
    -- plein texte : racinisation et mots vides français, calculé par Postgres à l'écriture
    tsv       tsvector    GENERATED ALWAYS AS (to_tsvector('french', content)) STORED,
    metadata  jsonb       NOT NULL DEFAULT '{}',
    UNIQUE (source, doc_path, chunk_idx)
);

-- dense : distance cosinus, opérateur <=>
CREATE INDEX IF NOT EXISTS passages_embedding_hnsw ON passages USING hnsw (embedding vector_cosine_ops);

-- plein texte : opérateur @@
CREATE INDEX IF NOT EXISTS passages_tsv ON passages USING gin (tsv);

-- unicité (source, doc_path, chunk_idx) : son index sert aussi les filtres par source et document
