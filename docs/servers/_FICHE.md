# Gabarit de fiche de cadrage

Une fiche par futur serveur MCP, avant toute implémentation : elle fixe le but, le périmètre et
le critère de MVP, et cite ce qui existe déjà. Copier ce fichier en `docs/servers/<nom>.md`,
remplacer le titre par `# Fiche — <nom>` et garder les sections ci-dessous, dans cet ordre (un
test le vérifie). Une section sans contenu garde son titre et dit pourquoi (« sans objet : … »).
Le serveur suit la [convention commune](CONVENTION.md) dès son implémentation.

## But

Le besoin en une ou deux phrases : quelle question un agent pourra résoudre grâce à ce serveur.

## Usages

Deux à cinq scénarios concrets : qui appelle (agent, client), dans quel contexte, pour obtenir quoi.

## Outils pressentis

| Outil | Rôle | Lecture / écriture |
|---|---|---|
| `nom_outil` | ce qu'il rend ou ce qu'il change | lecture |

Les outils d'écriture sont l'exception : chacun dit ce qu'il modifie et comment l'annuler.

## Données et logique existantes

Ce qui existe déjà et que le serveur exposera : base, fichiers, API, code d'un autre projet. Pour
chaque élément : chemin, rôle, état (en service, archivé, prototype), ce qui est repris tel quel.

## Hôte, transport et port

- Hôte : machine où tourne le serveur, près de ses données.
- Transport : `http` (pile Compose de l'hôte) ou `stdio` (local, hors Compose) ; motif si `stdio`.
- Port : réservé dans `config/servers.toml` (sans objet en `stdio`).
- Auth : jeton bearer `MCP_AUTH_TOKEN` (C6 de la convention).

## Garde-fous

Limites imposées au serveur : lecture seule par défaut, périmètre des données accessibles,
secrets (jamais en sortie d'outil), volume des réponses, actions qui exigent une confirmation.

## Boilerplate de départ

Template du catalogue `/srv/nas/boilerplates` (skill boilerplates) ou code existant pris pour
base, et l'écart attendu par rapport à lui.

## Critère de MVP

Résultat observable qui dit que la première version est utile, avec sa vérification (test,
appel client réel, comparaison avec l'outil remplacé).

## Questions ouvertes

Décisions à prendre avant l'implémentation, avec le nom de qui tranche (humain, mesure, essai).

## Sources

Fichiers, pages et documents réellement lus pour écrire la fiche, avec leur chemin.
