[Architecture technique](../architecture.md) › § 2

## 2. Architecture Globale (3-Tiers Découplée)

Le système est structuré selon un modèle classique découplé en trois couches distinctes :

```mermaid
graph TD
    UI[Frontend: Vue 3 SPA / Vite] <-->|API REST / JSON| API[Backend: FastAPI / Python]
    UI <-->|Web Worker| WASM[Moteur SolverForge en WebAssembly : mode client, par défaut]
    API <-->|In-Memory RAM Data| Solver[Moteurs de résolution : SolverForge en Rust, Timefold optionnel]
    API <-->|SQLAlchemy ORM| DB[(Persistance: SQLite / PostgreSQL)]
```

### A. Couche Présentation (Frontend - SPA)
- **Technologie** : Vue 3 (via Vite) et TypeScript.
- **Styling** : CSS natif (variables CSS, styles `scoped` des composants), sans framework, reposant sur des jetons de design (couleurs, typographie, rayons) et trois thèmes (clair, sombre, strict) ; transitions natives de Vue. Voir § 30.
- **Rôle** : Rendre la grille horaire interactive, gérer le Drag & Drop côté client pour une manipulation manuelle, et consommer l'API du backend.

### B. Couche Service & Moteur (Backend - API & Solveur)
- **Technologie Backend** : Python (FastAPI).
- **Couche d'Abstraction & Validation** : SQLAlchemy ORM (pour l'accès aux données) et Pydantic (pour la validation des schémas d'API).
- **Rôle API** : Exposer les endpoints REST sécurisés, orchestrer les données et valider les modifications.
- **Moteurs d'Optimisation** : **SolverForge** (Rust, moteur par défaut) et **Timefold** (Java via JPype, optionnel), derrière un contrat commun ; voir §26 pour l'architecture complète.
  - *Fonctionnement* : le backend lit les données persistées en DTOs neutres, chaque moteur les traduit en son propre modèle en mémoire (variables : créneau et semaine pour le placement, salle pour l'attribution des salles ; contraintes hard/medium/soft), puis lance sa recherche locale. Par défaut, le calcul tourne **dans le navigateur** (moteur SolverForge compilé en WebAssembly, §26.H) ; le mode serveur reste disponible.
  - *Architecture de Validation Duale* : Pour des raisons de performance, lors de la sauvegarde de la solution, l'écriture commune aux deux moteurs accède directement aux attributs ORM (Direct Attribute Assignment) et fait un `commit()` brut, sans appeler les méthodes de validation de l'API (ex: `Course.validate_placement_conflicts()`). Cela évite de vérifier à nouveau en Python une règle métier déjà vérifiée par le moteur (ex: chevauchements, débordement de grille).

### C. Couche Données (Persistance)
- **Technologie de Persistance (Développement & V1)** : SQLite (Base locale et légère).
- **Technologie de Persistance (Cible Production)** : PostgreSQL.
- **Rôle** : Assurer la cohérence stricte des données et la persistance à long terme des ressources et des emplois du temps validés. L'utilisation de SQLAlchemy ORM garantit une transition transparente de SQLite vers PostgreSQL en modifiant simplement la chaîne de connexion.

### D. Pourquoi ces choix techniques

Décisions prises au démarrage du projet (V1, mai 2026), toujours en vigueur. Le moteur
d'optimisation a évolué depuis : Timefold seul au départ, puis SolverForge (Rust) comme moteur par
défaut, Timefold restant optionnel (voir `plan_migration_multi_solver.md`).

- **SQLAlchemy 2 + Pydantic v2** : un seul code de requêtage pour SQLite et PostgreSQL, et des
  schémas d'API validés automatiquement en entrée comme en sortie. *Écartés* : le SQL direct
  (sqlite3/psycopg), qui aurait dupliqué les requêtes pour chaque dialecte, et Tortoise ORM,
  asynchrone mais moins mûr et sans outillage de migration comparable à Alembic.
- **Vue 3 (Composition API) + TypeScript + Vite** : une réactivité fine, adaptée à une grille
  horaire rafraîchie en continu pendant le glisser-déposer sans tout réévaluer ; des composants
  `.vue` qui regroupent gabarit, logique et style ; un serveur de développement instantané.
  *Écartés* : React, dont la gestion d'état est plus verbeuse et qui n'a pas d'équivalent natif
  aussi simple que `<Transition>`, et Vue 2, en fin de vie.
- **Pas de Docker** : environnement virtuel Python et `node_modules` locaux (§3). Démarrage local
  rapide sans compétence en conteneurs, aucune couche de virtualisation, et une machine qu'on
  nettoie en supprimant deux dossiers.
