[Architecture technique](../architecture.md) › § 21

## 21. Génération des Groupes de Spécialité (Réforme du Lycée)

### A. Comparatif des logiciels du marché et positionnement retenu

Les logiciels du marché suivent tous le même pipeline en 6 temps (offre → recueil des vœux →
parcours → constitution des groupes → barrettes → cours), mais divergent sur qui décide des
barrettes. Trois modes de génération se rencontrent :
1. **« En répartissant les groupes sur X alignements »** : barrette précalculée, algorithme de
   bin-packing/coloration de graphe.
2. **« En réservant un créneau supplémentaire pour du tronc commun »** : réaffecte les élèves aux
   classes elles-mêmes selon leurs spécialités — touche un périmètre différent (composition des
   `Division`), écarté de Skolastix pour cette raison (déjà un chantier séparé, l'écran
   "Affectation élèves").
3. **« En minimisant les liens entre les groupes »** : aucun alignement précalculé, la non-collision
   est déléguée au moteur de placement.

**Skolastix retient le mode 3 en v1** : aucun `Alignment` n'est construit par le wizard de
génération — chaque `Service` de spécialité est posé directement sur un `Group` (voir C
ci-dessous), et la non-collision entre les spécialités choisies par un même élève repose
entièrement sur le mécanisme générique déjà en place (`ClassPartLink` auto-généré entre
partitions d'une même division, `group_link_conflict` côté solveur, voir §8) — sans qu'aucun code
nouveau n'ait été nécessaire pour cette garantie. Le mode 1 (barrette précalculée, glouton) reste
un chantier ultérieur distinct, greffé sur le même modèle de données.

Point notable relevé lors de ce comparatif : la génération des cours de spécialité n'est pas
toujours reliée au TRMD prévisionnel. Certains logiciels imposent un report **manuel** du nombre de
groupes calculé vers les besoins prévisionnels ; d'autres font transiter la génération par leur
concept de service, connecté nativement au TRMD. Skolastix suit cette seconde voie — voir C,
génération automatique du gabarit `MefService`.

### B. Modèle de données

- **`RefGrade.specialty_choice_limit`** (Entier optionnel) : plafond de vœux de spécialité pour ce
  niveau (3 en Première, 2 en Terminale, `NULL` = niveau non concerné) — champ explicite plutôt
  que déduit de `RefGrade.name` (texte libre saisi par l'établissement, non fiable pour une règle
  métier). Même frontière que celle déjà utilisée pour la mutualisation de l'effectif réduit (voir
  §4).
- **`StudentSpecialtyChoice`** (`student_id`, `subject_id`, `rank`) : un vœu de spécialité, exposé
  sur `Student` via le widget générique `many2many_ordered_list` (aujourd'hui : le widget `one2many`, défaut d'une relation possédée ; même patron que
  `Mef.mef_services`). Contraintes : la matière doit être `is_specialty=True` ; le rang ne peut pas
  dépasser `specialty_choice_limit` du niveau de l'élève (erreur explicite si ce plafond n'est pas
  configuré — un niveau silencieusement pris pour "sans spécialités" serait une source de bug plus
  discrète qu'une erreur bloquante) ; unicité `(student_id, subject_id)`.
- **`SpecialtyGroupConfig`** (`subject_id`, `ref_grade_id`, `max_students_per_group`,
  `max_groups_count` optionnel) : seuils de constitution des groupes, **par niveau, jamais par
  MEF** — un établissement propose en général une seule offre de spécialités pour tous ses MEF d'un
  même niveau, contrairement au reste de la couche Service (voir §4) qui est structurellement
  ancrée à un MEF. Unicité `(subject_id, ref_grade_id)`.
- **`MefService(mef_id, subject_id)` devient unique** (nouvelle `@constrains()`) : condition
  nécessaire à la recherche "find-or-create" du wizard (voir C) — le besoin en heures d'une matière
  pour un MEF est indépendant des professeurs qui la dispensent ensuite, la multiplicité vient
  toujours de `Service` (un par groupe), jamais de `MefService` lui-même.

### C. Wizard `wizards/specialty_group_generation.py`

Même patron que `WizardTeacherAssignment` (§20.E) : trois étapes (sélection du niveau / aperçu /
résultat), `rpc_preview` en dry-run suivi de `rpc_generate`, deux fois le **même** calcul
(`_compute_specialty_plan`) pour garantir que l'aperçu et la génération ne peuvent jamais diverger.

- **Regroupement en parcours** : les `StudentSpecialtyChoice` d'un élève, triées par rang, forment
  un tuple — les élèves partageant le même tuple sont comptés ensemble à l'aperçu (colonne
  "Parcours").
- **Bin-packing par matière** : glouton round-robin (mode « minimisant les liens », voir A) — pour
  chaque matière choisie, `groups_needed = ceil(effectif / max_students_per_group)`, plafonné par
  `max_groups_count` si renseigné (avec avertissement explicite en cas de dépassement, jamais une
  troncature silencieuse).
- **Partition scopée par (division, matière), pas par les deux stratégies existantes de
  `find_or_create_partition`** (§5bis) : ni `subject_ids` (une seule `ClassPart` par matière, alors
  qu'un groupe de spécialité peut nécessiter d'en distribuer plusieurs par division), ni
  `part_count` (réutiliserait n'importe quelle `Partition` de la division au même nombre de
  parties, sans lien avec la matière). Un code déterministe (`f"SPEC_{subject.code}"`) identifie
  sans ambiguïté la `Partition` propre à cette matière dans cette division — un petit résolveur
  dédié (`find_or_create_specialty_partition`/`ensure_specialty_class_parts`, `group.py`, juste
  après `find_or_create_partition`) plutôt qu'un mésusage des deux stratégies génériques
  existantes.
- **`Group` cross-division** : `find_or_create_group` (§6), déjà générique, sans changement.
- **`MefService` auto-généré, jamais recréé s'il existe** (recherche par `(mef_id, subject_id)`,
  voir B) : volume par défaut dérivé du référentiel officiel (6h si `specialty_choice_limit == 3`,
  4h si `== 2`), éditable ensuite comme n'importe quel `MefService`. Si le bin d'un groupe mélange
  plusieurs MEF (rare), le MEF majoritaire est retenu comme porteur du `Service` — **jamais deux
  `Service` sur le même `Group`**, ce que `_courses_from_group_service` (voir D) ne saurait pas
  dédupliquer.
- **`Service` toujours créé, jamais réutilisé** — un par groupe, en copiant les champs miroirs du
  `MefService` (`Service._MEF_SERVICE_MIRROR_FIELDS`, même construction que
  `Service.generate_from_mef_service`, §4bis) avec `group_id` au lieu de `mef_division_id`.
- **Réexécution** : une passe de nettoyage précède la passe d'affectation (retire d'abord tous les
  élèves concernés de toutes les `ClassPart` existantes de leur partition de spécialité, avant de
  les réaffecter à leur nouveau bin) — évite qu'un élève ayant changé de groupe se retrouve
  transitoirement dans deux `ClassPart` de la même `Partition` (interdit par
  `Student._check_student_class_parts`, §6ter). Contrairement à `MEFService`/`MefDivision → Service`
  (§4bis), aucun état `Fait`/`Partiel`/`Reconstruire` n'est construit ici — limite connue de cette
  première itération.

### D. Extension de `wizards/course_generation.py`

`_courses_from_service` (§4bis, génération des `Course` depuis un `Service` non aligné) gagne une
branche pour `service.group_id is not None` (`_courses_from_group_service`) : contrairement au cas
`Service`→`Division` existant, la population est déjà figée par le `Group` (construit par le wizard
ci-dessus) — aucune dérivation de partition/sous-groupe supplémentaire, `school_id` est dérivé de
la `Division` de n'importe laquelle des `ClassPart` du groupe. Seul `RepartitionGroupType.FULL_CLASS`
est accepté sur ce chemin (erreur explicite sinon) : un dédoublement/effectif réduit
supplémentaire *à l'intérieur* d'un groupe déjà cross-division n'est pas géré (le mécanisme
`find_or_create_partition` est scopé à une division, pas à un groupe). Le filtre de dispatch de
`generate_courses_from_services` (qui excluait auparavant tout `Service` à `group_id`, avec le
commentaire "non géré pour l'instant") a été levé en conséquence — `_courses_from_alignment`
(barrettes, mode 1) continue en revanche d'exclure les `Service` liés à un `Group` de son
agrégation, inchangé.
