# Chiron — configuration client

Recherche sémantique dans les cours (outils `search_courses`, `list_courses`, `get_chunk`,
`course_stats`). Le serveur tourne sur Mcphost, pile `deploy/<hôte>/compose.yaml` (locale),
port publié 8782 (entrée `[servers.chiron]` de `config/servers.toml`, modèle [`servers.example.toml`](../../config/servers.example.toml)).

## Joindre le serveur

| | Valeur |
|---|---|
| URL client (transport HTTP) | `http://mcphost:8782/mcp`, sans barre finale : `/mcp/` répond par une redirection 307 |
| Santé (toujours ouverte) | `http://mcphost:8782/healthz` : 200 si la base répond, 503 sinon |
| Auth | en-tête `Authorization: Bearer <jeton>` dès que `MCP_AUTH_TOKEN` est défini dans le `.env` d'Mcphost |

Sans jeton côté serveur, Chiron est ouvert ; avec, un appel sans en-tête ou avec un jeton faux
reçoit 401. Le jeton ne remplace pas une frontière réseau : le port reste celui du LAN.

## Entrée client

Format `mcpServers` commun aux clients MCP :

```json
{
  "mcpServers": {
    "chiron": {
      "type": "http",
      "url": "http://mcphost:8782/mcp",
      "headers": {"Authorization": "Bearer ${CHIRON_MCP_TOKEN}"}
    }
  }
}
```

Le jeton ne s'écrit jamais dans un fichier versionné : variable d'environnement si le client
développe `${…}`, sinon configuration locale du client. Il est le même que `MCP_AUTH_TOKEN` du
`.env` d'Mcphost ; le changer impose de reconstruire `chiron-mcp` et de mettre le client à jour.

## Entrées à retirer

- `refs` et `mnemosyne-refs` : serveur de références de Mnemosyne (port 8766), archivé dans
  `lab/archive/` ; plus rien n'écoute, le client signale une connexion refusée au démarrage.
- Une entrée `chiron` restée dans la configuration locale de l'ancien dossier de Chiron masque
  l'entrée globale quand on travaille dans ce dossier : la retirer ou la mettre à jour aussi.

Livraison et activation : [README](../../README.md#chiron) et `AGENTS.md`.
