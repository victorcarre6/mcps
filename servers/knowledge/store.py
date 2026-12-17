"""Accès PostgreSQL en lecture seule du serveur knowledge.

Le pool s'ouvre au premier appel, jamais à l'import ni à la création du serveur. Chaque connexion
est en transaction read-only : les écritures passent par le profil d'ingestion, pas par le serveur.
Requêtes figées et paramétrées sur la table `passages` (schema.sql, base partagée avec Chiron,
dont la table reste `chunks`). Les classements départagent les égalités par (source, doc_path, chunk_idx).
"""
from functools import cached_property

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SOURCES = ("cours", "refs", "projects")

# filtres optionnels : chaîne vide = toutes les sources, tous les documents
FILTERS = "(%(source)s = '' OR source = %(source)s) AND (%(doc)s = '' OR doc_path = %(doc)s)"


def check_source(source):
    """ValueError si `source` n'est pas une source connue."""

    if source not in SOURCES:
        raise ValueError(f"source inconnue : {source!r} ; sources : {', '.join(SOURCES)}")


def read_only(conn):
    """Force chaque connexion du pool en transaction read-only (repris de servers/chiron/db.py, `_configure`)."""

    conn.read_only = True


class Store:
    """Base des passages indexés, jointe par le DSN libpq `dsn` (vide = variables PG* de l'environnement)."""

    def __init__(self, dsn):
        self.dsn = dsn

    @cached_property
    def pool(self):
        return ConnectionPool(self.dsn, min_size=1, max_size=4, open=True, configure=read_only)

    def ping(self):
        """Lève une exception si la base ne répond pas."""

        with self.pool.connection() as conn:
            conn.execute("SELECT 1")

    def source_counts(self):
        """Comptes par source : [{source, docs, passages}] trié par source ; [] sur une base vide."""

        sql = """
            SELECT source, count(DISTINCT doc_path) AS docs, count(*) AS passages
            FROM passages
            GROUP BY source
            ORDER BY source
        """
        return self.rows(sql, {})

    def dense(self, vector, n, source, doc):
        """`n` passages les plus proches de `vector` (distance cosinus), filtrés par source et document."""

        # ponytail: tri exact sur toute la table, l'index HNSW n'est pas utilisé ; il le faudra au-delà de ~100 k passages
        sql = f"""
            SELECT source, doc_path, chunk_idx, content
            FROM passages
            WHERE {FILTERS}
            ORDER BY embedding <=> %(vector)s::vector, source, doc_path, chunk_idx
            LIMIT %(n)s
        """
        params = {"vector": str(vector), "n": n, "source": source, "doc": doc}

        return self.rows(sql, params)

    def lexical(self, query, n, source, doc):
        """
        `n` passages qui contiennent au moins un terme de `query` (plein texte français), par score BM25 décroissant.

        BM25 (k1 = 1,2, b = 0,75) sur les passages filtrés : un terme rare pèse plus qu'un terme répété partout,
        et un passage long n'est pas favorisé par sa seule longueur. Longueur d'un passage = nombre de lexèmes
        distincts de sa `tsvector`.
        """

        # termes de la requête reliés par OU : une question longue garde ses passages partiels
        sql = f"""
            WITH q AS (
                SELECT to_tsquery('french', replace(plainto_tsquery('french', %(query)s)::text, ' & ', ' | ')) AS tsq,
                       tsvector_to_array(to_tsvector('french', %(query)s)) AS lexemes
            ),
            scope AS (
                SELECT id, source, doc_path, chunk_idx, content, tsv FROM passages WHERE {FILTERS}
            ),
            corpus AS (
                SELECT count(*) AS n, avg(length(tsv)) AS avgdl FROM scope
            ),
            hits AS (
                SELECT s.id, t.lexeme, cardinality(t.positions) AS tf, length(s.tsv) AS dl
                FROM scope s, q, unnest(s.tsv) AS t
                WHERE s.tsv @@ q.tsq AND t.lexeme = ANY(q.lexemes)
            ),
            df AS (
                SELECT lexeme, count(*) AS df FROM hits GROUP BY lexeme
            ),
            bm25 AS (
                SELECT h.id,
                       sum(ln(1 + (c.n - df.df + 0.5) / (df.df + 0.5))
                           * h.tf * 2.2 / (h.tf + 1.2 * (0.25 + 0.75 * h.dl / c.avgdl))) AS score
                FROM hits h JOIN df USING (lexeme) CROSS JOIN corpus c
                GROUP BY h.id
            )
            SELECT s.source, s.doc_path, s.chunk_idx, s.content
            FROM bm25 b JOIN scope s USING (id)
            ORDER BY b.score DESC, s.source, s.doc_path, s.chunk_idx
            LIMIT %(n)s
        """
        params = {"query": query, "n": n, "source": source, "doc": doc}

        return self.rows(sql, params)

    def documents(self, source):
        """Documents indexés : [{source, doc_path, passages}] trié par source puis chemin, filtré par source."""

        sql = f"""
            SELECT source, doc_path, count(*) AS passages
            FROM passages
            WHERE {FILTERS}
            GROUP BY source, doc_path
            ORDER BY source, doc_path
        """

        return self.rows(sql, {"source": source, "doc": ""})

    def window(self, source, doc, lo, hi):
        """Passages du document de position `lo` à `hi` incluses, dans l'ordre."""

        sql = """
            SELECT source, doc_path, chunk_idx, content
            FROM passages
            WHERE source = %(source)s AND doc_path = %(doc)s AND chunk_idx BETWEEN %(lo)s AND %(hi)s
            ORDER BY chunk_idx
        """

        return self.rows(sql, {"source": source, "doc": doc, "lo": lo, "hi": hi})

    def rows(self, sql, params):
        """Lignes de `sql` en dicts."""

        with self.pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            result = cur.fetchall()

        return result
