# Knowledge — configuration client

Recherche hybride dans les cours : par le sens (embeddings) et par les mots exacts (plein texte
français, BM25), fusionnés par rang. Outils `search`, `get_passage`, `list_documents`,
`read_document` et `stats`, en lecture seule. Le serveur tourne sur Mcphost, pile
`deploy/<hôte>/compose.yaml` (locale), port publié 8783 (entrée `[servers.knowledge]` de
`config/servers.toml`, modèle [`servers.example.toml`](../../config/servers.example.toml)).
Conception et questions ouvertes : [fiche](knowledge.md).

## Joindre le serveur

| | Valeur |
|---|---|
| URL client (transport HTTP) | `http://mcphost:8783/mcp`, sans barre finale : `/mcp/` répond par une redirection 307 |
| Santé (toujours ouverte) | `http://mcphost:8783/healthz` : 200 si la base répond, 503 sinon |
| Auth | en-tête `Authorization: Bearer <jeton>` dès que `MCP_AUTH_TOKEN` est défini dans le `.env` d'Mcphost |

Le changer impose de recréer `knowledge-mcp` et de mettre l'entrée client à jour.

## Entrée client

Format `mcpServers` commun aux clients MCP :

```json
{
  "mcpServers": {
    "knowledge": {
      "type": "http",
      "url": "http://mcphost:8783/mcp",
      "headers": {"Authorization": "Bearer ${KNOWLEDGE_MCP_TOKEN}"}
    }
  }
}
```

Le jeton ne s'écrit jamais dans un fichier versionné : variable d'environnement si le client
développe `${…}`, sinon configuration locale du client.

Une ancienne entrée `chiron` (port 8782), `refs` ou `mnemosyne-refs` (port 8766) est à retirer : ces
serveurs sont archivés, le client signale une connexion refusée au démarrage.

## Index

Les passages vivent dans la table `passages` de la base `knowledge` (service `knowledge-db`, volume
propre, déclaré dans `[servers.knowledge-db]`).
Ils se remplissent par le profil `ingest` (`knowledge-ingest`), lancé à la main : une source vide
ou absente est refusée avant toute écriture, les documents disparus de la source sont purgés.
Avant la première ingestion, la table n'existe pas : `/healthz` répond 200 (la base répond), mais les
outils rendent une erreur. D'où l'ordre : ingestion, puis démarrage du service.

Livraison et activation : [README](../../README.md#knowledge).
