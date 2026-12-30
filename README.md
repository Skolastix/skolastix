# Skolastix

Suite open source de gestion d'établissement scolaire (collèges, lycées, cités scolaires),
organisée en modules autour d'un socle commun : établissement, classes, enseignants, élèves.

Sa première application, **Klepsydrix**, construit les emplois du temps. Elle couvre tout le
cycle :

- **modéliser l'établissement** : classes, parties de classe et groupes, enseignants, personnels,
  salles, matières, matériels, calendrier et grille horaire — saisis ou importés depuis STS-web ;
- **préparer la rentrée** : MEF, TRMD, services, génération automatique des cours et des groupes ;
- **construire l'emploi du temps annuel** avec un moteur de contraintes : placement automatique
  des cours, attribution des salles, optimisation, semaines A/B ; ajustements manuels par
  glisser-déposer, guidés par une carte de chaleur des créneaux ;
- **l'exploiter** : visualiseur, impression PDF, comptes et droits par établissement.

Le moteur de résolution, SolverForge, est écrit en Rust. Il tourne sur le serveur et, par défaut,
directement dans le navigateur (WebAssembly).

**Site web** : https://skolastix.app · **Forum** : https://skolastix.discourse.group/

## Installer

| Usage | Procédure |
|---|---|
| **Développement** | `./install.sh`, puis `./start_services.sh start` → http://localhost:3000 |
| **Serveur de production, Ubuntu 26.04 LTS** | paquet `.deb` et dépôt APT (`sudo apt install skolastix`), rien à compiler : [guide super-administrateur](user_doc/superadmin_doc.md) §2.9 |
| **Serveur de production, autre système** | `./install.sh`, service systemd et reverse proxy HTTPS fournis dans [deploy/](deploy/) |
| **Poste Windows autonome**, sans droits administrateur | installateur ou archive portable, voir [desktop/README.md](desktop/README.md) |

`install.sh` installe les dépendances (paquets système, Rust, Python, npm), compile le moteur et
l'interface, et sert aussi aux mises à jour (`git pull && ./install.sh --skip-system`). Il faut
ensuite créer une première base : de démonstration (`python -m backend.app.demo.init_demo`) ou
vide (`python -m backend.app.core.init_db`). Tout est détaillé dans le
[guide super-administrateur](user_doc/superadmin_doc.md) §2.

## Documentation

| Pour… | Lire |
|---|---|
| utiliser l'application | [user_doc/chef_etablissement_doc.md](user_doc/chef_etablissement_doc.md) |
| installer, configurer, sécuriser, administrer une instance | [user_doc/superadmin_doc.md](user_doc/superadmin_doc.md) |
| comprendre le fonctionnel (règles métier, modèle de données) | [specs/](specs/) — [spec.md](specs/spec.md), [roadmap.md](specs/roadmap.md) |
| comprendre l'architecture technique | [specs/architecture.md](specs/architecture.md) |
| contribuer (principes, consignes aux agents de code) | [AGENTS.md](AGENTS.md) |
| modifier le site web public | [site/](site/) — VitePress, publié par GitHub Pages ; voir [architecture.md § 27.G](specs/architecture/27-deploiement.md) |

Les documents de chantiers terminés ou de réflexion sont conservés dans
[specs/archive/](specs/archive/).

## Licence

[GNU Affero General Public License v3](LICENSE).
