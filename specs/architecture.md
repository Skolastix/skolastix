# Dossier d'Architecture Logicielle (DAL) : Skolastix

**Version** : 3.0.0  
**Statut** : Approuvé  
**Dernière mise à jour** : 2026-12-30 (un fichier par section, numéros inchangés : audit d'architecture, TRANS-2 point 3)  

Ce document décrit l'architecture technique du projet Skolastix, notre outil open-source d'aide à la
conception et d'optimisation d'emplois du temps scolaires. Il est le pendant technique de
`specs/spec.md` (le fonctionnel) : chaque évolution met à jour l'un et/ou l'autre (voir `AGENTS.md`).

## Vue d'ensemble

Trois couches découplées (§ 2) : une interface **Vue 3 / TypeScript** (Vite), une API **FastAPI**
qui expose chaque modèle par un moteur d'API générique façon Odoo (§ 5) et répond pour une base par
établissement (§ 16), une persistance **SQLAlchemy** sur SQLite ou PostgreSQL. La résolution des
emplois du temps se fait entièrement en mémoire, par **SolverForge** (Rust) sur le serveur ou dans le
navigateur en WebAssembly, Timefold restant en option (§ 26). Le métier est rangé en modules façon
Odoo au-dessus d'un socle qui n'en connaît aucun (§ 28).

## Comment lire ce dossier

Chaque section est un fichier de [`specs/architecture/`](architecture/), qui garde son numéro : le
code renvoie plus de 600 fois à « architecture.md § 16.F », et ces renvois restent justes sans être
réécrits — on part du numéro ci-dessous, puis on cherche la sous-section (lettre) dans le fichier.
Un numéro ne change jamais ; une section nouvelle prend le numéro suivant et son propre fichier.

Les listes qui suivent le code (routes, ressources virtuelles `TransientModel`, modules, paramètres
système) ne s'écrivent pas à la main : elles sont **générées** dans
[`architecture/reference-genere.md`](architecture/reference-genere.md) (§ 9.O). Un test vérifie que
chaque « architecture.md § N.X » du code renvoie à une section qui existe, et que chaque chemin de
fichier cité dans ces pages existe encore.

**Par numéro** : [1](architecture/01-vision.md) · [2](architecture/02-architecture-globale.md) · [3](architecture/03-environnements.md) · [4](architecture/04-flux-optimisation.md) · [5](architecture/05-api-generique.md) · [6](architecture/06-bibliotheques-front.md) · [7](architecture/07-principes.md) · [8](architecture/08-contraintes-reglementaires.md) · [9](architecture/09-tests.md) · [10](architecture/10-grille-horaire.md) · [11](architecture/11-transactions.md) · [12](architecture/12-salles-cours-composes.md) · [13](architecture/13-aide-au-placement.md) · [14](architecture/14-surcontraintes.md) · [15](architecture/15-frontend.md) · [16](architecture/16-multi-base.md) · [17](architecture/17-authentification.md) · [18](architecture/18-droits.md) · [19](architecture/19-console-instance.md) · [20](architecture/20-affectation-professeurs.md) · [21](architecture/21-groupes-specialite.md) · [22](architecture/22-impression-pdf.md) · [23](architecture/23-idees.md) · [24](architecture/24-securite.md) · [25](architecture/25-champs-audit.md) · [26](architecture/26-multi-moteur.md) · [27](architecture/27-deploiement.md) · [28](architecture/28-modularite.md) · [29](architecture/29-import-export.md) · [30](architecture/30-charte-graphique.md) · [31](architecture/31-accessibilite.md) · [32](architecture/32-pwa.md) · [33](architecture/33-eleves-detaches.md) · [34](architecture/34-jeu-demonstration.md)

## Sections par thème

### Vue d'ensemble

- [§ 1. Vision et Objectifs Architecturaux](architecture/01-vision.md)
- [§ 2. Architecture Globale (3-Tiers Découplée)](architecture/02-architecture-globale.md)
- [§ 7. Principes de Développement Rattachés](architecture/07-principes.md)
- [§ 23. Idées pour Plus Tard](architecture/23-idees.md)

### Socle : API générique, ORM, bases, comptes, droits, modules

- [§ 5. Moteur d'API Générique Dynamique et RPC](architecture/05-api-generique.md)
- [§ 11. Gestion des Transactions et Cycle de Vie (Unit of Work)](architecture/11-transactions.md)
- [§ 16. Architecture Multi-Base et Routage HTTP](architecture/16-multi-base.md)
- [§ 17. Utilisateurs, Fournisseurs d'Identité et Authentification](architecture/17-authentification.md)
- [§ 18. Droits et Habilitations Façon Odoo](architecture/18-droits.md)
- [§ 19. Console d'Administration d'Instance](architecture/19-console-instance.md)
- [§ 24. Lot Sécurité — Audit et Durcissement](architecture/24-securite.md)
- [§ 25. Champs d'Audit (`create_user_id`, `write_user_id`, `create_date`, `write_date`)](architecture/25-champs-audit.md)
- [§ 28. Modularité (modules façon Odoo)](architecture/28-modularite.md)
- [§ 29. Import et Export Génériques (`core/data_exchange/`)](architecture/29-import-export.md)

### Calcul : moteurs de résolution et aides au placement

- [§ 4. Flux d'Optimisation de l'Emploi du Temps](architecture/04-flux-optimisation.md)
- [§ 8. Intégration des Contraintes Réglementaires (Enseignants & Divisions) dans les Moteurs](architecture/08-contraintes-reglementaires.md)
- [§ 10. Gestion du Temps et Granularité de la Grille](architecture/10-grille-horaire.md)
- [§ 12. Stratégie d'Affectation des Salles et Cours Composés](architecture/12-salles-cours-composes.md)
- [§ 13. Aide au Placement (Interactive Heatmap) & Explicabilité](architecture/13-aide-au-placement.md)
- [§ 14. Gestion des Problèmes Surcontraints (Overconstrained Planning)](architecture/14-surcontraintes.md)
- [§ 20. Affectation Automatique des Besoins aux Professeurs — Algorithme Classique (Flot à Coût Minimal)](architecture/20-affectation-professeurs.md)
- [§ 21. Génération des Groupes de Spécialité (Réforme du Lycée)](architecture/21-groupes-specialite.md)
- [§ 26. Architecture Multi-Moteur de Résolution (SolverForge / Timefold)](architecture/26-multi-moteur.md)

### Interface

- [§ 6. Bibliothèques Frontend Tierces Adoptées](architecture/06-bibliotheques-front.md)
- [§ 15. Architecture Frontend (Performance et Design System)](architecture/15-frontend.md)
- [§ 30. Charte graphique : jetons, typographie, icônes](architecture/30-charte-graphique.md)
- [§ 31. Accessibilité (RGAA 4.1, niveau AA)](architecture/31-accessibilite.md)
- [§ 32. Application installable (PWA), tablette et téléphone](architecture/32-pwa.md)

### Exploitation : environnements, tests, impression, déploiement

- [§ 3. Isolation des Environnements et Containerisation](architecture/03-environnements.md)
- [§ 9. Stratégie de Test et Prévention des Régressions (Moteurs & Core)](architecture/09-tests.md)
- [§ 22. Impression PDF (`backend/app/core/reports/`, `api/report.py`)](architecture/22-impression-pdf.md)
- [§ 27. Déploiement et Exploitation](architecture/27-deploiement.md)

### Métier

- [§ 33. Élèves détachés et aménagements d'emploi du temps](architecture/33-eleves-detaches.md)
- [§ 34. Jeu de démonstration : la cité scolaire Claude Bernard](architecture/34-jeu-demonstration.md)
