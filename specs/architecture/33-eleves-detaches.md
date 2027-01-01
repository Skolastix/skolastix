[Architecture technique](../architecture.md) › § 33

## 33. Élèves détachés et aménagements d'emploi du temps

Fonctionnel : [spec.md](../spec.md), « Élèves détachés et aménagements d'emploi du temps ». Ce chapitre
décrit les mécanismes ; deux d'entre eux sont génériques et servent ailleurs : les **actions par
ligne des listes** (§ 33.E) et la **confirmation à l'enregistrement** (§ 33.F).

### A. Données

| Objet | Module | Rôle |
|---|---|---|
| `StudentCourseAdjustment` (`student_course_adjustments`) | `timetable_base` | Ligne d'un élève : cours, mode `DETACHED` / `NOT_FOLLOWED`, dispositif facultatif (`accompaniment_project_id`, `RESTRICT`), dates (vides : celles du projet, `effective_begin_date`/`effective_end_date`), état calculé `current`/`upcoming`/`past` |
| `RefAccompanimentProjectType.has_timetable_adjustment` | `base_school` | Le dispositif porte un emploi du temps aménagé (ULIS, UPE2A, PPS) ; données et script `post_` dans `base_school_french` 1.2.0 (UPE2A ajouté) |
| `StudentAccompanimentProject.notified_accompaniment_minutes`, `staff_links` | `base_school` | Heures d'aide humaine notifiées ; accompagnants datés (`StudentAccompanimentStaffLink`) |

Règles bloquantes de la ligne (`@constrains`) : cours réel (jamais composé) ; *détaché* sur un cours
que l'élève ne suit pas par sa structure, *non suivi* sur un cours qu'il suit
(`student_timetable.follows_structurally`, même règle que la liste des élèves d'un cours) ; pas
deux lignes du même élève sur le même cours à périodes recouvrantes ; projet de l'élève, dont le type
porte un emploi du temps aménagé, et dates dans celles du projet ; date de début obligatoire sans
projet. Une ligne créée depuis la fiche du projet reçoit l'élève du projet (`create`).

Les lignes sont exposées sur l'élève et sur le projet (extensions `StudentTimetable`,
`StudentAccompanimentProjectTimetable`, widget `one2many` depuis le 2026-12-28), et à plat dans
**Emploi du temps › Aménagements** (`ui.json`).

### B. Emploi du temps effectif (`timetable_base/models/student_timetable.py`)

**Le seul** calcul de ce qu'un élève suit, à une date : cours de sa structure (classe entière, ou une
de ses parties de classe en cours — les parties des groupes sont recopiées sur le cours), plus les
cours où il est détaché, moins, pour chaque cours de la structure, sa plage commune avec un cours où
il est détaché (heures et semaines, semaine par semaine : `remaining_intervals`), moins les cours non
suivis. Résultat : des **morceaux** (`TimetableFragment` : cours, jour, début, fin, semaines,
`structure`/`detached`, `partial`), qui ne se chevauchent jamais et tombent sur les multiples du pas
horaire (§ 10.C). Un cours est actif à une date s'il n'a pas de période ou si une de ses périodes la
contient ; seuls les cours réels comptent.

Consommateurs :
- `effective_roster(db, course)` → (élève, mention `detached`/`partial`/None) : liste des élèves d'un
  cours (`Course._resolve_roster`, `student_ids`, `student_previews` avec la colonne « Mention »). Un
  cours composé garde sa liste structurelle (`_resolve_structural_students`) ;
- l'état imprimé de l'élève (§ 33.D) ;
- les heures d'accompagnement (§ 33.G).

Le tableau de bord (trous par élève, `timetable_quality.student_profiles`) ne refait pas ce calcul :
il ajoute au profil (classe + parties) les cours de premier niveau ajoutés et retirés aujourd'hui,
transmis au moteur Rust (`QualityProfile.added_course_ids`/`removed_course_ids`). La règle de priorité
n'y a pas lieu d'être : un trou ne dépend que de la réunion des heures occupées.

### C. Ressource du cours et du solveur

**Côté cours.** `Course.detached_students` : relation en lecture seule vers `Student` par
`student_course_adjustments`, lignes *détaché* en cours ou à venir. La condition compare `end_date`
à la **date locale** du serveur par un `bindparam(callable_=date.today)` évalué à chaque requête — pas
`CURRENT_DATE`, en UTC sous SQLite, qui retardait d'un jour juste après minuit. Elle est sérialisée
en `detached_student_ids` (fiche cours, Fiche T) et sert de chemin au moteur de droits
(`detached_students.user_id`). Une écriture de `detached_student_ids` est interceptée par
`Course.create`/`update` et traduite en lignes (`_sync_detached_students` : ajout → ligne qui
commence aujourd'hui, ou au début de la plus ancienne période si l'année n'a pas commencé ;
retrait → ligne close la veille si commencée, supprimée sinon). La règle de la dernière ressource
compte les élèves détachés.

**Contrôle à l'enregistrement.** La requête de chevauchement de `validate_placement_conflicts` est
extraite en `Course._conflict_query_builder` (et `placed_conflict_query` pour la position actuelle) :
une seule définition du chevauchement (jour, heures, hiérarchie, alternance, périodes), réutilisée
par `_check_detached_student_conflicts` (au placement d'un cours) et par
`StudentCourseAdjustment._check_detached_conflicts` (à l'écriture d'une ligne). Seuls deux cours où le
même élève est détaché, avec des lignes aux périodes recouvrantes, sont comparés ; jamais un cours de
sa classe (règle de priorité).

**Côté solveur**, ajouté pas à pas sur le modèle du personnel non enseignant :

| Étape | Où |
|---|---|
| Données neutres : `DetachedStudentData(student_id, begin_day, end_day)` en jours ordinaux (`DETACHED_OPEN_*` pour une borne ouverte), regroupées sur le cours de **premier niveau** (`gather_detached_students`) | `course_placement_common.py` |
| Timefold : `PlanningDetachedStudent`, `PlanningCourse.detached_students`, règle `detached_student_conflict` (« Detached student conflict », dure, 1000) | `timefold_engine/constraints.py`, `course_placement_adapter.py` |
| Rust : `DetachedStudent`, `Course.detached_students` (`#[serde(default)]` dans `CourseInput`), `check_detached_student_overlap`, `detached_student_conflict` en copie structurelle de `non_teaching_staff_conflict` | `domain.rs`, `constraints.rs`, `mod.rs` |
| Passerelle PyO3 : triplets `(élève, début, fin)` ; le bundle JSON du navigateur les sérialise en tableaux, que serde lit comme la structure | `klepsydrix_solver_py/src/course_placement.rs`, `solverforge_engine/course_placement_adapter.py` |
| Libellé « Conflit d'élève détaché », ressource `detached_student_ids` | `timetable_quality.py`, `frontend/…/solver.ts` |

⚠️ `impl_constraint_set_for_tuple!` (crate `solverforge-scoring`) plafonne un groupe de contraintes à
32 éléments : le premier groupe de `define_constraints` était plein, la règle est dans le troisième.
La seule condition propre à cette ressource est le recouvrement des périodes des deux lignes. Les
élèves n'ont pas de vœux. Le glisser-déposer est contrôlé sans code à part (la grille recalcule le
score). Tests : parité Python / Rust, périodes disjointes, cours de la classe jamais en conflit,
cascade enfant → parent (`test_solver.py`).

### D. Impression (`timetable_base/reports/timetable.py`)

`get_values_factory` reçoit un `page_items(db, model, resources, timeslot_lookup)` (par défaut, une
page par ressource et ses cours feuilles placés). Deux nouveaux états réutilisent tout le reste
(grille, couleurs, boîtes) : `timetable_student` (élèves) et `timetable_division_students` (classes,
« Emplois du temps des élèves », élèves par ordre alphabétique). Un morceau d'emploi du temps
effectif est présenté au gabarit par `_StudentFragmentCourse` : id du vrai cours (associations),
créneau de début du morceau (correspondance directe avec un `Timeslot`, § 10.C), durée et semaines
du morceau, mention « partiel ». Actions `report` sur `Student` et `Division`.

### E. Actions par ligne des listes (mécanisme générique)

`listConfig.rowActions` (type `RowAction`, `components/genericListRowContext.ts`) : `{id, label,
method, icon?, domain?, confirm?}`. `GenericListRow.vue` affiche un bouton libellé par action dans la
cellule d'actions, pour les seules lignes qui satisfont `domain` (`utils/domain.ts::evaluateDomain`,
le même évaluateur que les filtres). Au clic (`list/useListActions.ts::onRowAction`) :
- liste de ressource : `callInstanceMethod(title, item.id, method)` (appel générique de méthode,
  droits habituels), puis `resource:mutated` sur la ressource ;
- liste intégrée (`ListPreviewField.vue`, prop `rowActionHandler`) : ses lignes ne sont pas des
  enregistrements ; la méthode est celle de l'**enregistrement de la fiche**
  (`parentResource`, désormais passé à tout widget par `GenericForm.vue`), avec la ligne en
  paramètre `row`. Elle peut renvoyer `{mutated: [ressources]}` : ces ressources sont signalées
  modifiées, en plus de celle de la fiche, rechargée.

Premier usage : « Affecter » sur la liste des cours sans accompagnant (§ 33.G). Tests :
`GenericList.rowActions.test.ts`.

**Ouvrir l'enregistrement de la ligne (`open`, 2026-12-30, lot 6 de `proposition_pre_rentree.md`)** :
une action porte soit `method`, soit `open` (`new` : la fiche en fenêtre, `AppHost.openRecordForm` ;
`current` : l'écran de la ressource, sur cette ligne, `screenForResource` + `navigate`, en fenêtre à
défaut d'écran) — jamais les deux ni aucun (contrôlé par le schéma). Équivalent déclaratif de
`open_form_view` et du `target` des actions d'Odoo, sans code serveur ; même chemin que l'ouverture
d'une fiche depuis un champ de relation (`useRelationAutocomplete.ts::openRecord`). Les actions par
ligne d'une fenêtre de liste (`GenericListModal`, loupes d'un `relation_browser`) se déclarent avec
ses colonnes, dans les `widgetParams` du champ (`rowActions`, transmises par
`utils/relationColumns.ts::listConfigFromColumns`). Premier usage : « Ouvrir la fiche » des trois
loupes du TRMD (`TrmdLine._field_info`), sur l'écran de la ressource (le retour recharge le TRMD).
Dans une liste `list_preview`, sans enregistrements, `open` n'a pas de sens et reste sans effet.

**Fenêtre large et fiche déclarée pour la ressource (2026-12-31).** La fenêtre ouverte par `open: new`
est **large** (`openRecordForm(…, { wide: true })`, `GenericForm` `wide` : 75 % de la largeur et 80 % de
la hauteur de la fenêtre du navigateur, au lieu de 580 px de large et d'une hauteur ajustée au
contenu) : c'est la fiche entière d'une ligne, pas un sélecteur. Le corps de la fiche y défile
verticalement entre le titre et les boutons, qui restent en place. Sa mise en page est la fiche de
l'écran de la ressource ; à défaut, `openRecordForm` prend la **fiche déclarée pour la ressource sur
un autre écran** (premier panneau de la ressource qui porte un `formConfig`), comme la vue formulaire
par défaut d'Odoo — un panneau **liste** peut donc porter le `formConfig` des lignes qu'il ouvre.
Premier usage : bouton « Détail » de Pré-rentrée › Services par classe (`services_by_division_detail`),
liste allégée à six colonnes et fiche du service en deux colonnes, répartitions en onglet.

**Fenêtre du crayon d'un tableau croisé (`pivotConfig.matrix.cell.detail`, 2026-12-31).** Une cellule « liste »
peut déclarer la fenêtre qu'ouvre son crayon, réglée comme une liste (colonnes, actions par ligne) : titrée
« ligne — colonne », sans ajout, suppression, regroupement, filtre ni pagination ; une case d'un seul
enregistrement ouvre directement sa fiche (`openRecordForm(…, { wide: true })`), et le tableau se relit
après la fermeture. Sans ce réglage, la fenêtre d'avant (le champ de la cellule, modifiable). Premier usage :
« Répartitions par discipline / division » (Matière, MEF, Durée totale, Répartitions, Professeur(s), « Détail »).

**Colonnes calculées d'une fenêtre de liste** (même date) : `GenericListModal` construit ses champs
à partir du schéma de **création** de la ressource, qui ne porte pas les champs calculés ; une
colonne déclarée (`listConfig.columns`) sur un champ calculé le prend dans le schéma de **lecture**,
en lecture seule (heures d'un enseignant dans les loupes du TRMD). Une fenêtre sans colonnes
déclarées n'en reçoit pas davantage. Test : `GenericListModal.columns.test.ts`.

**Ouvertures (même date, décision 5 de `proposition_pre_rentree.md`)** : ouvrir des enregistrements
sur l'écran de leur ressource, filtré sur eux (`services/openings.ts::runOpening` : `{resource, ids
ou domain, target}` ; l'écran est celui de `screenForResource`, la liste filtrée par le domaine
`[["id", "in", ids]]` ; `target: "new"` avec un seul enregistrement : sa fiche en fenêtre). Deux
usages génériques (plus bas). **Écran d'une ressource** (`screenForResource`, 2026-12-31), servi à
toutes les ouvertures, aux liens vers un enregistrement lié, aux tuiles, à l'assistant et à la mise en
page de la fiche en fenêtre : l'écran que le ui.json **désigne** — `"defaultFor": ["services"]` sur
une feuille du menu, l'action par défaut d'un modèle dans Odoo ; un seul par ressource, sur une
feuille qui la montre (`test_ui_json.py`) —, sinon le premier du menu qui la montre **en liste**
(`GenericList`) dans son premier panneau, sinon dans son premier panneau (tableau croisé,
grille…), sinon dans n'importe quel panneau. Avant, l'ordre du menu tranchait seul : un tableau
croisé de services placé avant la liste aurait reçu un filtre par identifiants sans effet. Toute
ressource montrée par plusieurs écrans désigne le sien (`test_ui_json.py`) : les services, « Tous les
services (alignements) » ; les classes, « Ressources › Classes ». Test : `services/screens.test.ts`.
Usages :
- **une méthode appelée par une action** (par ligne, ou groupée `bulk_api`) peut renvoyer
  `{"open": {...}}`, que `useListActions.ts` exécute — à la façon d'une action
  `ir.actions.act_window` qu'une méthode d'Odoo renvoie au client. Le filtre est calculé par le
  serveur, au lieu d'un lien à filtre écrit dans `ui.json`. Aucun usage dans l'application pour
  l'instant : les boutons « Enseignants » et « Services » d'abord posés sur chaque ligne du TRMD
  ont été retirés le 2026-12-31 (le tableau était trop large, et la loupe avec « Ouvrir dans
  l'écran » fait le même chemin) ;
- **« Ouvrir dans l'écran « … » »**, en pied de toute fenêtre de liste (`GenericListModal`, hors mode
  sélection), sur ses enregistrements (lignes d'un champ de relation, `ids`, ou filtre de la
  relation), quand la ressource a un écran : on modifie là où l'on saisit, le retour recharge
  l'écran d'où l'on vient. Premier usage : les loupes du TRMD.

**Largeur de la colonne d'actions** (même date) : elle était figée à 40 px par le `<colgroup>` de
`GenericList`, ce qui coupait les libellés des actions par ligne (« Affecter » compris) ; elle suit
maintenant ces libellés (`useListColumns.ts::actionsColumnWidth`, mesurés dans la police de
l'interface). Tests : `openings.test.ts`, `GenericListModal.columns.test.ts`,
`GenericList.rowActions.test.ts`.

### F. Confirmation à l'enregistrement (mécanisme générique)

Un modèle peut déclarer `save_confirmations(self, db, vals) -> dict | None` : les effets d'une
modification à confirmer avant d'écrire, `{title, message, items: [{key, label, detail, choices:
[{value, label}], default}]}`. Le point d'entrée générique `PATCH /api/generic/{resource}/{id}`
(`generic.py::make_update_endpoint`) l'appelle : sans réponses, **409** `CONFIRMATION_REQUIRED`
(`ConfirmationRequiredError`, § 18.J) avec `details.confirmation_required` ; avec `?confirmations=<json>` (`{key: value}`), les réponses sont
posées sur l'enregistrement (`_save_confirmation_answers`), que son `update()` applique. Côté
interface, `services/api.ts::updateGenericItem` intercepte le 409, ouvre
`SaveConfirmationDialog.vue` (montée une fois dans `App.vue`, état dans
`composables/useSaveConfirmation.ts`, un groupe de boutons radio par effet, le défaut pré-choisi) et
rejoue l'enregistrement avec les choix ; annuler lève « Enregistrement annulé. ». Toute modification
générique en profite (formulaire, liste, widgets).

Usages :
- `StudentAccompanimentProject` (changement de dates) : `base_school/models/dated_periods.py`
  classe chaque ligne datée qui a ses propres dates (`classify` : décaler/garder, raccourcir/détacher
  ou supprimer, supprimer/détacher) ; `update()` met à jour le projet, applique les choix
  (`apply_period_change`), puis vérifie qu'aucune ligne ne sort des dates (`outside_lines`). Sans
  réponses alors qu'il y a des effets (appel Python direct), `update()` refuse. Les lignes concernées
  viennent de `_period_dependents()` : accompagnants dans `base_school`, lignes d'emploi du temps
  ajoutées par l'extension `timetable_base` (qui revérifie aussi les conflits d'élève détaché) ;
- `StudentCourseAdjustment` : rattachée après coup à un projet aux mêmes dates, proposition de vider
  ses dates pour qu'elle suive le projet.

Tests : `test_save_confirmations_api.py` (409, puis enregistrement avec les choix),
`test_student_course_adjustment.py::TestDatesQuiSuiventLeProjet`.

**À la suppression** (audit d'architecture du 2026-12-29, SEP-4) : même mécanisme, par
`delete_confirmations(self, db, **kwargs) -> dict | None` (`CRUDMixin`, None par défaut ; une
surcharge complète `super()` avec `models/base.py::merge_confirmations`). `DELETE /{id}` et
`bulk_delete` (`generic.py::require_delete_confirmation`) répondent 409 `CONFIRMATION_REQUIRED` tant
que l'appel ne porte pas `?confirmations=…` ; l'effet lui-même est appliqué par `delete()`, dans la
même transaction, confirmé ou non. Un effet seulement annoncé n'a pas de choix (`choices: []`) :
`SaveConfirmationDialog` le montre dans une liste, et `danger: true` met le bouton de confirmation
en couleur d'alerte. Usage : cours retirés de la grille par la suppression d'une ressource (§ 15.AJ).

### G. Accompagnants (`timetable_base/models/accompaniment.py`)

- `accompaniment_hours_batch(db, projects)` (`accompaniment_hours(db, project)` pour un seul) :
  heures de cours (moyenne des semaines A et B), heures accompagnées (un accompagnant actif du projet
  sur le cours), cours sans accompagnant — champs calculés du projet (`course_minutes`,
  `accompanied_minutes`, `unaccompanied_course_count`, `below_notification`), calculés **en lot** pour
  une page (`_compute_accompaniment_hours`, sur `student_timetable.effective_timetables`, § 5.H) et
  recalculés à chaque lecture (jamais stockés : ils dépendent du jour). Compteur différé du tableau de
  bord sur `unaccompanied_course_count > 0`, compté au serveur par la **méthode de recherche** du
  champ (`_search_unaccompanied_course_count`, § 5.I point 6), et son lien « Ouvrir » ouvre la liste
  filtrée (§ 28.Q) ;
- `accompaniment_plan(db, project)` : affectations, cours laissés de côté (suivi en partie,
  accompagnant déjà pris — `staff_busy`, même requête de chevauchement —, indisponible —
  `staff_unavailable`, vœu `Unsuited` sur un créneau du cours), retraits proposés. Assistant
  générique `assign_accompaniment` sur le projet (`rpc_preview_accompaniment`,
  `rpc_apply_accompaniment`), lignes à case « Affecter »/« Retirer » ;
- `unaccompanied_rows(db, student)` : champ calculé `Student.unaccompanied_courses` (liste intégrée)
  avec l'action par ligne « Affecter » (`rpc_assign_staff_to_course`).

### H. Corrections génériques faites au passage

- **Champs en lecture seule d'une fiche sans mise en page déclarée** (`GenericForm.vue`) : la mise
  en page automatique posait `disabled: false` en dur ; elle suit désormais `readOnly`, comme une
  mise en page déclarée. Une liste intégrée qui porte des actions par ligne ne doit donc pas être
  `readOnly` (elle serait désactivée) ; une liste intégrée désactivée masque ses actions.
- **Cellules modifiables de `many2many_ordered_list`** (mode association, retiré le 2026-12-28 : ces cellules sont désormais celles de la liste intégrée `one2many`) : toute colonne modifiable qui n'était pas une
  relation était un champ numérique (les dates des projets d'accompagnement ou des parties de classe
  d'un élève s'y affichaient vides). Le type vient maintenant du schéma publié du modèle des lignes
  (`columnKind` : date, liste de choix d'une énumération, case à cocher, texte, nombre).
- **Durée plus longue qu'un cours** (`DurationInput.vue`, `utils/duration.ts`) : la liste s'arrêtait
  à la durée maximale d'un cours (8 h) ; un champ peut déclarer `info={"max": …}` en minutes (heures
  hebdomadaires notifiées : 40 h).
