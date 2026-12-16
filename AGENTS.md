Contexte du projet, à lire avant d'intervenir :

- [architecture.md](architecture.md) — architecture technique : 3 tiers, moteurs de résolution,
  frontend, sécurité, déploiement.
- [specs/](specs/) — corpus fonctionnel UNIQUE, mis à jour au fil des évolutions (pas un dossier
  par fonctionnalité) :
  - [spec.md](specs/spec.md) — spécification fonctionnelle de référence ;
  - [plan.md](specs/plan.md) — plan technique et structure du projet ;
  - [roadmap.md](specs/roadmap.md) — feuille de route fonctionnelle (lots) ;
  - [research.md](specs/research.md), [contracts/api.md](specs/contracts/api.md),
    [teacher-assignment-proposal.md](specs/teacher-assignment-proposal.md) ;
  - [archive/](specs/archive/) — documents de chantiers terminés ou de réflexion, dont
    [plan_migration_multi_solver.md](specs/archive/plan_migration_multi_solver.md) (migration vers
    SolverForge, distribution Windows, déploiement…).
- Principes de développement : section ci-dessous.
- Installation et démarrage : `install.sh` (installation et mise à jour), `start_services.sh`
  (développement), `deploy/` (production) — voir [user_doc/superadmin_doc.md](user_doc/superadmin_doc.md).

## Principes de développement

Repris de l'ancienne `constitution.md` (spec-kit, mai 2026), corrigés pour l'état actuel du projet.

1. **Architecture claire et code de qualité.** Séparation stricte du backend (API, calcul,
   données) et du frontend (interface). Code typé (TypeScript côté frontend, annotations de type
   côté Python), lisible et auto-documenté.
2. **Tests rigoureux.** Les tests unitaires et d'intégration couvrent le modèle de données et les
   moteurs de résolution. Un agent peut aussi vérifier l'interface dans un navigateur (parcours
   réel, console, réseau) en complément des tests automatisés — l'ancienne interdiction a été
   levée le 2026-12-16.
3. **Interface claire et efficace.** Vue 3 (Vite), charte graphique sobre, pensée pour un
   utilisateur aguerri ; micro-animations fluides (transitions natives de Vue) ; la grille
   horaire gère le glisser-déposer de façon instantanée, comme une application de bureau.
4. **Résolution performante.** La résolution d'emplois du temps (problème NP-complet) se fait
   entièrement en mémoire. Moteur par défaut : SolverForge (Rust), sur le serveur ou dans le
   navigateur (WebAssembly) ; Timefold reste disponible en option. Persistance dans une base SQL
   classique (SQLite, PostgreSQL). L'architecture doit tenir pour de nombreux établissements,
   chacun avec ses contraintes.
5. **Documentation en français, pédagogique.** Documentation et échanges en français, au ton
   pédagogique et détaillé ; le code source (noms de variables, de classes) reste en anglais.

**Contraintes transverses :**
- **Réactivité** : l'interface ne gèle jamais pendant un calcul (Web Workers, appels
  asynchrones).
- **Intégrité** : un emploi du temps ne peut jamais être enregistré avec un chevauchement strict
  (contrainte dure) sur une ressource.

**Cycle d'une évolution :** documenter avant ou avec le code, dans le corpus unique — le
fonctionnel (besoin, règles métier, modèle de données) dans `specs/spec.md`, les choix techniques
et les mécanismes réutilisables dans `architecture.md` — puis implémenter et tester. Un chantier
au long cours peut avoir son propre document de suivi ; une fois terminé, il rejoint
`specs/archive/` et ses conclusions durables sont reportées dans `spec.md` ou `architecture.md`.
