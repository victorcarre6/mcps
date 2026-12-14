# Fiche — ayn-thor

Statut : conception faite ailleurs, aucune implémentation. Gabarit : [`_FICHE.md`](_FICHE.md).

Cette fiche **renvoie** au dossier de conception du projet ayn-thor et n'en copie rien : en cas
d'écart, c'est ce dossier qui fait foi. Elle ne fixe ici que la place du serveur dans le catalogue.

## But

Permettre à un agent d'observer une console portable Android à deux écrans, d'y agir et de vérifier
l'effet de ses actions. Détail : [README de la conception](../../../../ayn-thor/mcp/README.md).

## Usages

Décrits dans le [README](../../../../ayn-thor/mcp/README.md) (« Premier résultat attendu ») et la
boucle d'agent du [contrat des outils](../../../../ayn-thor/mcp/CONTRAT-OUTILS.md).

## Outils pressentis

Arguments, résultats et erreurs de chaque outil : [CONTRAT-OUTILS.md](../../../../ayn-thor/mcp/CONTRAT-OUTILS.md).
Ils mêlent lecture (état, observation, relecture de preuve) et écriture (gestes sur la console),
celle-ci soumise à une portée accordée par le client hôte.

## Données et logique existantes

Le dossier `ayn-thor/mcp/` (local, hors de tout dépôt git) contient la conception complète :
[architecture](../../../../ayn-thor/mcp/ARCHITECTURE.md), commandes console, validation, feuille de
route, sources et mandat d'implémentation. Aucun code de serveur n'existe encore.

## Hôte, transport et port

- Hôte : le poste auquel la console est branchée en USB (ADB local).
- Transport : **`stdio`**, lancé par le client MCP sur ce poste ; motif : l'accès ADB USB est local
  au poste, un serveur réseau n'apporterait rien.
- Port : sans objet (`stdio`) ; aucune entrée de port dans `config/servers.toml`.
- Hors Compose : aucune pile `deploy/<hôte>/` ne le lance.
- Auth : sans objet en `stdio` (C6 ne s'applique qu'au transport HTTP).

## Garde-fous

Définis par la conception (contrôle des actions, verrou d'appareil, preuves par exécution) :
[ARCHITECTURE.md](../../../../ayn-thor/mcp/ARCHITECTURE.md), sections « Cohérence et preuve » et
« Contrôle des actions ». Rien n'est ajouté ici.

## Boilerplate de départ

Celui que fixe la conception (SDK MCP Python, `stdio`) ; voir le [README](../../../../ayn-thor/mcp/README.md),
« Premier choix technique proposé ». La [convention](CONVENTION.md) du monorepo s'applique pour
ce qui ne dépend pas du transport (contrat MCP, docstrings, tests en deux étages).

## Critère de MVP

Celui du [README](../../../../ayn-thor/mcp/README.md), « Premier résultat attendu », qualifié selon
`VALIDATION.md` du même dossier.

## Questions ouvertes

1. **Dépôt** : la conception vit hors de tout dépôt git ; le code du serveur aura-t-il son dépôt
   (comme Webcrawler, relié ici par symlink sous `servers/`) ? Tranche : l'humain.
2. Les décisions propres au serveur sont tenues dans la feuille de route de la conception
   (`ROADMAP.md` du même dossier), pas ici.

## Sources

- `../../ayn-thor/mcp/README.md` (lu), titres de `CONTRAT-OUTILS.md` et d'`ARCHITECTURE.md` (lus),
  liste des fichiers du dossier
