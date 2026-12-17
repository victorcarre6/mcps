# Knowledge — configuration client

Recherche hybride dans les cours : par le sens (embeddings) et par les mots exacts (plein texte
français, BM25), fusionnés par rang. Outils `search`, `get_passage`, `list_documents`,
`read_document` et `stats`, en lecture seule. Le serveur tourne sur Mcphost, à côté de Chiron, pile
`deploy/<hôte>/compose.yaml` (locale), port publié 8783 (entrée `[servers.knowledge]` de
`config/servers.toml`, modèle [`servers.example.toml`](../../config/servers.example.toml)).
Conception et questions ouvertes : [fiche](knowledge.md).

## Joindre le serveur

| | Valeur |
|---|---|
| URL client (transport HTTP) | `http://mcphost:8783/mcp`, sans barre finale : `/mcp/` répond par une redirection 307 |
| Santé (toujours ouverte) | `http://mcphost:8783/healthz` : 200 si la base répond, 503 sinon |
| Auth | en-tête `Authorization: Bearer <jeton>` dès que `MCP_AUTH_TOKEN` est défini dans le `.env` d'Mcphost |

Le jeton est **le même que celui de Chiron** : les deux services lisent `MCP_AUTH_TOKEN` du même
`.env`. Le changer impose de reconstruire les deux et de mettre les deux entrées client à jour.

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

## Index

Les passages vivent dans la table `passages` de la base de Chiron ; aucune autre base ni volume.
Ils se remplissent par le profil `ingest` (`knowledge-ingest`), lancé à la main : une source vide
ou absente est refusée avant toute écriture, les documents disparus de la source sont purgés.
Avant la première ingestion, la table n'existe pas : `/healthz` répond 200 (la base répond), mais les
outils rendent une erreur. D'où l'ordre : ingestion, puis démarrage du service.

Livraison et activation : [README](../../README.md#knowledge).
