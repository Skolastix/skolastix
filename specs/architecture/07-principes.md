[Architecture technique](../architecture.md) › § 7

## 7. Principes de Développement Rattachés
- **Agnosticisme de la spécification** : Les besoins sont écrits sans mentionner cette stack.
- **Liaison avec les principes de développement** : Cette architecture respecte les principes de `AGENTS.md` (performance en mémoire, typage strict, tests).
- **Pas de réinvention de la roue** : Tout widget UI standard doit d'abord être recherché sous forme de package npm maintenu, avant d'envisager une implémentation maison.
