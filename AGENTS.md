Contexte du projet, à lire avant d'intervenir :

- [architecture.md](architecture.md) — architecture technique : 3 tiers, moteurs de résolution,
  frontend, sécurité, déploiement.
- [specs/](specs/) — corpus fonctionnel UNIQUE, mis à jour au fil des évolutions (pas un dossier
  par fonctionnalité) :
  - [spec.md](specs/spec.md) — spécification fonctionnelle de référence ;
  - [plan.md](specs/plan.md) — plan technique et structure du projet ;
  - [research.md](specs/research.md), [contracts/api.md](specs/contracts/api.md),
    [teacher-assignment-proposal.md](specs/teacher-assignment-proposal.md).
- [plan_migration_multi_solver.md](plan_migration_multi_solver.md) — migration vers le moteur
  SolverForge et chantiers associés (distribution Windows, déploiement…).
- [constitution.md](constitution.md) — principes de développement.
- Installation et démarrage : `install.sh` (installation et mise à jour), `start_services.sh`
  (développement), `deploy/` (production) — voir [user_doc/superadmin_doc.md](user_doc/superadmin_doc.md).
