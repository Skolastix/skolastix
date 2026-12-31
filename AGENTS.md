Contexte du projet, à lire avant d'intervenir :

- [specs/architecture.md](specs/architecture.md) — architecture technique : 3 tiers, moteurs de résolution,
  frontend, sécurité, déploiement ; un sommaire, chaque section dans `specs/architecture/` (numéros inchangés).
- [specs/](specs/) — corpus fonctionnel UNIQUE, mis à jour au fil des évolutions (pas un dossier
  par fonctionnalité) :
  - [spec.md](specs/spec.md) — spécification fonctionnelle de référence ;
  - [roadmap.md](specs/roadmap.md) — feuille de route fonctionnelle (lots) ;
  - [plan_montee_en_charge_multi_base.md](specs/plan_montee_en_charge_multi_base.md) — chantier
    proposé (non commencé) pour héberger des milliers de bases : une base par établissement
    conservée, cellules, catalogue d'instance, connexions bornées, stockage à froid des années
    archivées, lots 0 à 9 ;
  - [reflexion_annees_versions_edt_quotidien.md](specs/reflexion_annees_versions_edt_quotidien.md)
    — réflexion (non décidée) sur une base par gestionnaire et par année, les essais d'emploi du
    temps par copie de base, l'application datée du modèle annuel à l'emploi du temps quotidien en
    séances datées, les modules à venir, et le menu « Gestion quotidienne » (visualiseur daté,
    séances, absences ; maquettes dans
    [reflexion_annees_versions_edt_quotidien/](specs/reflexion_annees_versions_edt_quotidien/)) ;
  - [audit_architecture.md](specs/audit_architecture.md) — audit d'architecture du 2026-12-29
    (séparation front/back, modularité, généricité, performances front et back, sécurité) :
    constats mesurés, deux failles critiques de la console d'instance, décisions du 2026-12-29,
    plan d'action par vagues qui range chaque recommandation ; maquettes dans
    [audit_architecture/](specs/audit_architecture/) ;
  - [proposition_pre_rentree.md](specs/proposition_pre_rentree.md) — proposition en cours sur la
    rubrique Pré-rentrée (décisions 1 à 15 prises les 2026-12-29 et 30, dont l'ordre de réalisation
    en six lots, tous réalisés le 2026-12-30 : C13, C14, menu par phase, recopie du MEF champ par
    champ, groupes de spécialité en deux temps, liens entre parties de classe, TRMD par
    établissement et dotation) :
    enchaînement des écrans et des assistants, comparaison avec le module Prérentrée d'EDT, constats
    dont le double comptage des spécialités (corrigé par le lot 4) et le placement à la main qui
    ignorait les parties de classe (C13, corrigé le 2026-12-30) et la vue d'une classe sans les
    cours de ses groupes (C14, corrigé le 2026-12-30), menu par phase, dotation de l'établissement
    dans l'écran « TRMD et dotation », recopie champ par champ du MEF, groupes de spécialité en deux
    temps, liens entre parties de classe ; maquettes dans
    [proposition_pre_rentree/](specs/proposition_pre_rentree/) ;
  - [proposition_decomposition_cours.md](specs/proposition_decomposition_cours.md) — proposition
    (non décidée, 2026-12-31) pour rendre compréhensible l'assistant « Décomposer le cours » : constats
    (liste des modes vide sans cible, listes non limitées au cours, enfants existants ignorés, impact
    d'un cours composé non décomposé), comparaison EDT, Skolengo et Charlemagne, mode simplifié, mini-grille, barre
    des périodes, mise en évidence des cours à décomposer, idées de Charlemagne, décisions D1 à D8, lots ; maquettes dans
    [proposition_decomposition_cours/](specs/proposition_decomposition_cours/) ;
  - [archive/](specs/archive/) — documents de chantiers terminés ou de réflexion, dont
    [plan_migration_multi_solver.md](specs/archive/plan_migration_multi_solver.md) (migration vers
    SolverForge, distribution Windows, déploiement…),
    [plan_modularite.md](specs/archive/plan_modularite.md) (découpage en socle et modules façon
    Odoo, lots 0 à 11),
    [plan_instance_demo.md](specs/archive/plan_instance_demo.md) (instance de démonstration
    publique : un booléen d'instance, compte partagé dans le groupe « Gestionnaire »),
    [plan_import_export.md](specs/archive/plan_import_export.md) (import et export génériques façon
    Odoo, droits appliqués à toute lecture de l'ORM, lots 0 à 3),
    [audit_design_rgaa.md](specs/archive/audit_design_rgaa.md) (audit de design et d'accessibilité
    RGAA, revue des widgets, ambiance et couleur par module, avec maquettes avant/après),
    [proposition_barre_du_haut.md](specs/archive/proposition_barre_du_haut.md) (barre du haut : menu
    Aide avec guide et forum, menu du compte, sélecteur de base en tête du menu ; maquettes dans
    [barre_du_haut/](specs/archive/barre_du_haut/)),
    [visualiseur_ergonomie/](specs/archive/visualiseur_ergonomie/) (revue d'ergonomie du
    visualiseur d'emploi du temps, maquettes et script de capture ; restes dans `roadmap.md`),
    [plan_pwa_mobile.md](specs/archive/plan_pwa_mobile.md) (tablette et téléphone : petits écrans,
    application installable, notifications Web Push, glisser-déposer au doigt),
    [plan_demi_pension.md](specs/archive/plan_demi_pension.md) (élève sans classe et demi-pension,
    BR-006 : services, deux modes d'évaluation des classes, capacité, lots A1 à A4 et B1 à B7),
    [reflexion_integration_llm.md](specs/archive/reflexion_integration_llm.md) (assistant IA
    branché sur un LLM : droits, RGPD, fournisseurs dont Albert, architecture, lots 0 à 7 livrés ;
    restes dans `roadmap.md`),
    [teacher-assignment-proposal.md](specs/archive/teacher-assignment-proposal.md) (conception de
    l'affectation automatique des enseignants) et
    [proposition_widgets_relationnels.md](specs/archive/proposition_widgets_relationnels.md)
    (widgets many2one / many2many / one2many choisis par une seule règle, comme Odoo : registre
    typé, one2many en liste intégrée, colonnes unifiées, poignée ; maquettes dans
    [widgets_relationnels/](specs/archive/widgets_relationnels/) ; restes dans `roadmap.md`),
    et quatre propositions livrées fin décembre 2026, chacune avec ses maquettes dans le dossier
    du même nom (restes dans `roadmap.md`) :
    [proposition_visualiseur_evolutions.md](specs/archive/proposition_visualiseur_evolutions.md)
    (neuf évolutions du visualiseur : actions de la fiche T, « Placer les N », fenêtre de conflit
    au dépôt, filtre par élève, contenu de chaque grille, création en dessinant, semaine A/B et
    durée à la souris, retrait par glisser vers le volet),
    [proposition_assistants_calcul.md](specs/archive/proposition_assistants_calcul.md)
    (paramètres avancés repliés des assistants de calcul, groupe repliable générique de
    `GenericForm`),
    [proposition_parametres_systeme.md](specs/archive/proposition_parametres_systeme.md) (page
    **Paramètres › Réglages** façon `res.config.settings` d'Odoo) et
    [proposition_texte_mis_en_forme.md](specs/archive/proposition_texte_mis_en_forme.md) (éditeur
    de texte mis en forme : HTML nettoyé, barre fixe, TipTap, `type: "richtext"`).
- Principes de développement : section ci-dessous.
- Installation et démarrage : `install.sh` (installation et mise à jour), `start_services.sh`
  (développement), `deploy/` (production) — voir [user_doc/superadmin_doc.md](user_doc/superadmin_doc.md).
- Site web public : [site/](site/) (VitePress, GitHub Pages). Il republie `user_doc/` à chaque
  construction : corriger un guide dans `user_doc/`, jamais dans `site/guide/` (généré) — voir
  `specs/architecture.md` §27.G.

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
et les mécanismes réutilisables dans `specs/architecture.md` — puis implémenter et tester. Un chantier
au long cours peut avoir son propre document de suivi ; une fois terminé, il rejoint
`specs/archive/` et ses conclusions durables sont reportées dans `spec.md` ou `architecture.md`.
