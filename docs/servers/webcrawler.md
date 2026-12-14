# Webcrawler — usage

Recherche web, lecture de pages en Markdown, crawl de site et synthèse par le modèle local, exposés à
un agent. Le serveur est le service `mcp` de la pile firecrawl sur Crawlhost. Sa source canonique
est le dépôt public, relié ici par `servers/webcrawler` ; outils, variables et limites sont décrits
dans son [README](https://github.com/victorcarre6/webcrawler/blob/main/mcp/README.md), qui fait foi.

## Joindre le serveur

| | Valeur |
|---|---|
| URL client (transport HTTP) | `http://<gateway>:3002/mcp` |
| Santé (ouverte, même avec jeton) | `http://<gateway>:3002/mcp/health` |
| Auth | en-tête `Authorization: Bearer <jeton>` si `MCP_AUTH_TOKEN` est défini sur l'hôte |

- `<gateway>` : adresse LAN de Crawlhost, celle de `GATEWAY_BIND` dans son `.env` (non versionné).
  La gateway n'accepte que le sous-réseau `LAN_CIDR`, sauf pour les sondes de santé.
- Port et chemin : entrée `[servers.webcrawler]` de `config/servers.toml` (modèle [`servers.example.toml`](../../config/servers.example.toml)),
  vérifiée contre le compose firecrawl par `make test`.
- Jeton : vide par défaut, le serveur est alors ouvert. Le définir dans le `.env` de l'hôte, puis
  reconstruire le service, et le donner au client en en-tête.

## Livrer et activer

Depuis `../firecrawl`, jamais depuis ce dépôt. Le miroir `./rsync.sh` envoie aussi `lab/` : préférer
un rsync ciblé des fichiers modifiés. Activation, lancée sur l'hôte :

```bash
ssh -T crawlhost 'cd ~/stacks/firecrawl && docker compose up -d --no-deps --build mcp'
```

Conformité à la convention commune : colonne Webcrawler de [CONVENTION.md](CONVENTION.md).
