# Fiche — telegram

Statut : cadrage, aucune implémentation. Gabarit : [`_FICHE.md`](_FICHE.md).

## But

Permettre à un agent de prévenir l'utilisateur sur son téléphone par Telegram : fin d'une tâche
longue, alerte, résultat court ou fichier, sans que l'utilisateur soit devant son terminal. La
logique d'envoi existe déjà dans Argos ; le serveur l'expose comme outil MCP générique.

## Usages

- Un agent en boucle longue signale qu'il est bloqué sur une décision humaine.
- Une supervision (futur `sysadmin`) envoie une alerte : disque plein, sauvegarde en échec.
- Un agent envoie un court rapport ou un fichier Markdown à la fin d'un traitement.
- Un agent vérifie que l'envoi est configuré avant de compter dessus.

## Outils pressentis

| Outil | Rôle | Lecture / écriture |
|---|---|---|
| `telegram_status` | envoi activé, configuration complète, nombre de destinataires (jamais le jeton ni les identifiants) | lecture |
| `send_message` | texte vers les destinataires configurés, découpé à la limite d'un message | écriture (externe) |
| `send_document` | fichier d'un dossier autorisé vers les destinataires configurés | écriture (externe) |

Les deux outils d'écriture envoient un message qu'on ne peut pas reprendre : ils ne visent que des
destinataires de la configuration, jamais un identifiant passé en argument.

## Données et logique existantes

- **Argos** (`../argos-local/backend/system/telegram.py`, dépôt public `argos`) : bot de livraison
  du rapport de veille.
  - Configuration : un YAML (`TELEGRAM_PATH`) donne les `chat_ids` autorisés et le **nom** de la
    variable d'environnement du jeton (`bot_token_env`, défaut `TELEGRAM_BOT_TOKEN`) ; le jeton
    reste dans l'environnement.
  - Envoi : `_post_message` (`sendMessage`, aperçu des liens coupé, délai 15 s, jeton masqué
    `[secret]` dans les erreurs), `_post_document` (`sendDocument`), `_message_chunks` (découpage
    aux paragraphes, puis lignes, puis espaces ; limite 500–4000, défaut 3900).
  - État : `telegram_status`, et une empreinte de livraison écrite de façon atomique pour ne pas
    renvoyer deux fois le même rapport.
  - Réception : `poll_updates` (long polling `getUpdates`, offset persistant) et `handle_update`
    (commandes `/help`, `/download`, choix 1–5), seulement depuis les `chat_ids` configurés.
- Rien dans `lab/archive/` ni dans les boilerplates ne parle à Telegram.

## Hôte, transport et port

- Hôte : n'importe quel hôte qui joint `api.telegram.org` ; Mcphost par défaut, avec les autres
  serveurs de la pile `deploy/<hôte>/`.
- Transport : `http`.
- Port : `8786`, réservé dans `config/servers.toml` (`[reserved.telegram]`), hôte pressenti `mcphost`.
- Auth : jeton bearer `MCP_AUTH_TOKEN` (C6), distinct du jeton du bot.

## Garde-fous

- Destinataires figés par la configuration ; aucun `chat_id` en argument.
- Jeton du bot dans `.env` seulement, masqué dans toute erreur (reprise du `[secret]` d'Argos), jamais
  rendu par `telegram_status`.
- **Pas de réception** : le serveur n'appelle jamais `getUpdates`. Avec le même bot, il entrerait en
  concurrence avec l'écoute d'Argos (l'API Telegram n'admet qu'un consommateur de mises à jour par
  bot ; à vérifier si le besoin de réception apparaît). Un bot dédié lève ce risque.
- Débit borné : nombre de messages par minute plafonné, longueur plafonnée à la limite Telegram.
- `send_document` limité à un dossier autorisé, chemin résolu et confiné (pas de lecture arbitraire).

## Boilerplate de départ

- `agentic/mcp/server_base.py` et `agentic/mcp/guards.py` : variante avec écriture gardée (liste
  blanche, contrat LLM), passée en HTTP selon la [convention](CONVENTION.md).
- Logique d'envoi : `_post_message`, `_post_document`, `_message_chunks` d'Argos, **copiées** (quelques
  dizaines de lignes, dépendance `requests`) plutôt qu'importées : Argos reste autonome et le serveur
  n'a pas besoin de son paquet.

## Critère de MVP

`send_message` d'un texte long arrive découpé, dans l'ordre, chez le destinataire configuré ; un
jeton faux rend une erreur sans le jeton ; `telegram_status` ne contient ni jeton ni identifiant.
Vérifié par des tests `tdd` avec `requests` simulé, puis un envoi réel vers le bot de test.

## Questions ouvertes

1. **Même bot qu'Argos ou bot dédié** : un bot dédié sépare les flux et évite tout conflit de
   réception. Tranche : l'humain (création du bot via BotFather, porte humaine).
2. **Confirmation avant envoi** : un humain doit-il valider chaque message (boilerplate `hitl/`) ou
   la liste blanche suffit-elle ? Tranche : l'humain.
3. **Réception** : un agent doit-il lire les réponses de l'utilisateur (question posée, réponse
   attendue) ? Si oui, bot dédié obligatoire. Tranche : l'humain, après usage.

## Sources

- `../argos-local/backend/system/telegram.py` (lu en entier)
- `/srv/nas/boilerplates/agentic/GUIDELINES.md`, en-tête de `agentic/mcp/server_base.py`
- Dépôt `argos` : visibilité publique relevée par `gh repo view`
