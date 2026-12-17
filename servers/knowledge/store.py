"""Accès PostgreSQL en lecture seule du serveur knowledge.

Le pool s'ouvre au premier appel, jamais à l'import ni à la création du serveur. Chaque connexion
est en transaction read-only : les écritures passent par le profil d'ingestion, pas par le serveur.
Requêtes figées et paramétrées ; table `passages` (schéma en L2.1, base partagée avec Chiron,
dont la table reste `chunks`).
"""
from functools import cached_property

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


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
        with self.pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql)
            rows = cur.fetchall()

        return rows
