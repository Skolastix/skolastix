[Architecture technique](../architecture.md) › § 10

## 10. Gestion du Temps et Granularité de la Grille

Le système opère une distinction fondamentale entre le stockage des créneaux temporels (Timeslots) et leur utilisation par le solveur afin de conjuguer flexibilité et performance.

### A. Stockage BDD : Génération à la Demande, Pilotée par `GridDaySettings` (revu, voir §D)
Une base neuve démarre **sans aucun `Timeslot`** — contrairement à la version antérieure de cette section (grille pré-générée d'office au pas le plus fin, 15 minutes), les `Timeslot` sont désormais générés par le wizard « Grille horaire » (`WizardGridSettings`, voir spec.md §0bis), à partir des heures d'ouverture par jour (`GridDaySettings`) et du pas horaire courant (`STANDARD_TIMESLOT_DURATION`) — jamais une combinatoire fixe indépendante de la configuration réelle de l'établissement.
**Conséquence assumée de ce changement** : la grille est désormais **unique pour toute la base** (une seule amplitude par jour, partagée par tous les `School` qui y coexistent) — la capacité historique à donner des sonneries décalées par établissement au sein d'une même Cité Scolaire (ex: 8h00 pour le lycée, 8h15 pour le collège) n'existe plus dans cette itération. Décision produit explicite (une grille par établissement serait un chantier séparé, non demandé à ce stade), pas un oubli.
Voir §D ci-dessous pour le mécanisme de réconciliation qui remplace l'ancienne stratégie « pré-générer au pas le plus fin, filtrer à l'exécution ».

### B. Solveur : Filtrage par le Pas de la Grille (STANDARD_TIMESLOT_DURATION)
Avant de lancer le calcul d'optimisation, le solveur filtre les créneaux récupérés depuis la base pour ne conserver que ceux qui respectent la configuration de l'établissement (`STANDARD_TIMESLOT_DURATION`, ex: 30 minutes).
**Objectif : Contrôle de l'explosion combinatoire.**
Le solveur réduit drastiquement le champ des possibles en n'autorisant les cours à démarrer qu'à des heures rondes (8h00, 8h30, 9h00...). S'il devait évaluer chaque point de départ possible toutes les 15 minutes, le temps de calcul augmenterait de manière exponentielle.

### C. Couplage Strict entre le Pas de la Grille et la Durée
Contrairement à une approche libre, Skolastix impose un couplage fort entre le pas de la grille de l'établissement et la durée réelle des cours pour garantir la stabilité algorithmique, notamment lors des décompositions complexes (barrettes, chevauchements).
- **Pas de la grille (`STANDARD_TIMESLOT_DURATION`)** : Détermine la taille des blocs de construction de l'emploi du temps (ex: 5, 10, 15, 30 ou 60 minutes).
- **Durée réelle du cours (`c.duration_minutes`)** : Doit obligatoirement être un **multiple exact** du pas de la grille. Par exemple, avec un pas de 60 minutes, un cours peut durer 60, 120, ou 180 minutes, mais pas 90. Cette règle assure que chaque cours occupe un nombre entier de "créneaux de base", permettant au solveur d'utiliser des matrices d'occupation binaires et garantissant l'intégrité des découpages (offsets entiers) lors des compositions mathématiques (ex: Modes 3 et 4).

### D. Réconciliation Différentielle des `Timeslot` (`GridDaySettings` → grille, wizard « Grille horaire »)
Quand l'amplitude d'un jour (`GridDaySettings.hour_day_start/end_minutes_after_midnight`) ou le pas horaire (`STANDARD_TIMESLOT_DURATION`) changent, la tentation naïve est de tout supprimer et tout régénérer pour ce jour — ce qui dépositionnerait 100% des cours du jour même pour un changement qui n'en affecte réellement aucun (ex: élargir l'amplitude, ou réduire le pas vers un sous-multiple du précédent, ex: 60→30). `Timeslot.update_timeslot_on_weekgrid_change(db, day_of_week)` procède par **différence** entre l'ancien et le nouvel ensemble de minutes valides pour ce jour :
- minute présente dans les deux ensembles → la ligne `Timeslot` garde son `id` (aucune écriture) → tout `Course.timeslot_id` qui la référence reste posé tel quel.
- minute nouvelle → simple insertion (`Timeslot.create`, revalidée par `_validate_hour_overflow` comme n'importe quelle création).
- minute disparue → les `Course` dont `timeslot_id` pointe dessus sont dépositionnés (`c.update(db, {"timeslot_id": None})`) puis la ligne est supprimée.

**Pourquoi dépositionner le PARENT suffit pour un cours composé** : seul un cours "parent" (ou simple) porte un `timeslot_id` réel — un enfant se positionne toujours par décalage (`parent_timeslot_offset`) depuis le timeslot de son parent (voir `Course._sync_vals_from_parent`), jamais par son propre `timeslot_id` (toujours `None`). Dépositionner le parent invalide donc toute la composition sans avoir à parcourir les enfants.

**Contexte ambiant pour les champs calculés dérivés de la grille** (`Timeslot._grid_context`, §15.V) : `intraday_sequence_number`/`public_display_start/end_minutes_after_midnight` ont besoin du pas horaire, de la plus petite heure d'ouverture tous jours confondus, et de `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` — mémorisés une fois sur `db._grid_context_cache` (même piège que `Timeslot.active`, §10.B) plutôt que requêtés à chaque ligne d'un listing. Toute écriture qui modifie une de ces trois sources (`GridDaySettings.update()`, `SystemSetting.update()`/`create()` sur `STANDARD_TIMESLOT_DURATION`/`PUBLIC_DISPLAY_HOURS_BY_SEQUENCE`) appelle `Timeslot.invalidate_grid_context(db)` pour ne jamais laisser une lecture ultérieure dans la MÊME requête (ex: la réponse du wizard, qui modifie puis sérialise) voir un état obsolète.

**`bypass_grid_checks` (`SystemSetting.update()`/`create()`)** : le wizard applique pas horaire → jours → récréations dans une seule transaction ; les validations croisées de `SystemSetting` (ex: la récréation doit rester dans la grille) traverseraient sinon des états intermédiaires transitoirement incohérents. Le wizard désactive ces vérifications pendant la transition (`bypass_grid_checks=True`) puis les rejoue explicitement une fois l'état stabilisé — la transaction entière (`get_db`) rollback automatiquement si cette revalidation finale échoue, donc rien n'est jamais persisté à moitié.

**Rotation de l'ordre des jours (`FIRST_DAY_OF_THE_WEEK`)** : `backend/app/modules/timetable_base/models/time_utils.py` (`day_of_week_sort_key`) et son mirroir `frontend/src/utils/date.ts` (`dayOfWeekSortKey`) sont l'UNIQUE point de tri par jour — `useTimeslotGrid.ts::days` (donc `BaseGrid.vue`/`PreferenceGrid.vue`) et `course_list.py` (rapport imprimé) l'utilisent tous les deux, sans dupliquer la logique de rotation. Convention `day_of_week` partagée par `Timeslot`, `GridDaySettings` : 1=lundi ... 7=dimanche.

**`Timeslot.get_noon_boundary_minutes(db)` dérivée de la grille, pas figée à midi** : consommée par la collecte des données de résolution (`course_placement_common.py`, un seul appel par résolution — valeur globale à toute la grille, pas par jour — plutôt qu'un appel par créneau dans la compréhension qui construit `PlanningTimeslot`) pour classer un créneau matin/après-midi (`max_pedagogic_weight_per_morning/afternoon`, contraintes `HALF_DAY`). Calculée comme le point milieu **absolu** de l'amplitude globale (`min(hour_day_start) + (max(hour_day_end) - min(hour_day_start)) / 2`, tous jours confondus) — PAS la simple demi-durée `(max_end - min_start) / 2` seule, qui comparée telle quelle à un `minutes_from_midnight` absolu classerait tout l'après-midi comme antérieur à la césure (ex: grille 8h-18h → demi-durée seule = 5h du matin, alors que le point milieu réel est 13h). Repli sur 12h00 tant qu'aucune `GridDaySettings` n'est configurée — préserve le comportement historique dans les tests qui ne seedent pas la grille.

**Récréations en surimpression (`BaseGrid.vue`)** : une ligne grise fine, `position: absolute` à l'intérieur de `.timetable-grid` (qui reçoit `position: relative` pour cela), calculée en pixels depuis `--grid-cell-height` (hauteur d'une ligne d'heure, déjà mesurée par `ResizeObserver` pour `Sidebar.vue`) plutôt qu'insérée dans le flux de la grille CSS — évite de perturber la correspondance minutes → pixels dont dépend la hauteur des cours. Les HORAIRES des récréations (`HOUR_MORNING/AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT`) sont une donnée métier (`SystemSetting`), mais leur AFFICHAGE est une simple préférence du composant : prop `displayBreaks` (défaut `true`), pas un réglage système — distinction volontaire entre « la donnée existe » et « ce composant précis choisit de la dessiner ».

**Édition inline dans un `list_preview` (`ListPreviewField.vue`)** : jusqu'ici toujours en lecture seule ou à sélection multiple (voir §20, `wizards/teacher_assignment.py`). Relayer `@update-item` (`GenericList.vue`) vers `modelValue` — en remplaçant la ligne par son `id` — permet à un wizard de proposer une `GenericList` réellement éditable sur des lignes **transitoires** (jamais persistées avant l'étape de confirmation finale du wizard, voir `wizards/grid_settings.py`), sans aucun changement dans `GenericList.vue`/`GenericForm.vue`/`GenericWizard.vue`. Piège corrigé au passage : `GenericList.vue` lit `widget`/`readOnlyExpr`/`options` sur la prop `fields` (pas `columns`, qui ne porte que label/largeur) — un `list_preview` n'ayant pas de schéma OpenAPI dont dériver `fields` séparément, `ListPreviewField.vue` réutilise désormais le même tableau `widgetParams.columns` pour les deux props.

**Deux nouveaux widgets de champ génériques** (registre `widgets/registry.ts`, contexts `['list', 'form']`) : `timeslot_picker` (liste déroulante calée sur `STANDARD_TIMESLOT_DURATION` courant, `widgetParams.includeEmpty` pour une option "Aucune") et `clock_time` (`<input type="time">` natif). `clock_time` est délibérément **générique, sans aucune connaissance de créneau/grille/pas horaire** : `widgetParams.{minField, maxField}` désignent le nom de deux champs frères de la même ligne (`parentRecord`) qui portent déjà les bornes min/max **calculées par l'appelant** — le widget se contente de les lire et d'écrêter la saisie, réutilisable pour n'importe quel champ heure borné par deux valeurs d'une ligne, sans rapport avec une grille horaire.

Pour `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` (`wizards/grid_settings.py::_render_display_rows`), c'est `_display_bounds(ancre, pas)` — côté SERVEUR — qui calcule ces bornes : l'intervalle entier le plus large strictement contenu dans `]ancre - pas/2, ancre + pas/2[` (formule valable même si le pas horaire est impair, demi-pas fractionnaire). Chaque ligne porte 4 champs jamais montrés en colonne (`start_display_min/max_minutes_after_midnight`, `end_display_min/max_minutes_after_midnight`) — la colonne "Début public" lit les deux premiers, "Fin publique" les deux derniers. Ancrées sur des heures réelles distantes exactement du pas horaire (début réel, puis fin réelle = début réel + pas), ces deux fenêtres sont disjointes et ne se touchent qu'au point milieu : la fin publique reste donc structurellement toujours postérieure au début public, sans validation croisée à écrire ni à dupliquer côté serveur (vérifié numériquement pour les 8 valeurs de pas horaire valides, `TestDisplayBounds`).

**`null` explicite = « ne pas afficher », pas un trou à combler** (`Timeslot.public_display_start/end_minutes_after_midnight`, `wizards/grid_settings.py::_render_display_rows`) : le repli sur l'heure réelle se déclenche UNIQUEMENT si la séquence n'a AUCUNE entrée dans `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` (`if entry:`, pas `if entry and entry[i] is not None:`) — grille élargie depuis la dernière saisie de ce réglage. Si l'entrée existe mais qu'une de ses deux valeurs est `null` (ex: `[début, null]` ou `[null, fin]`), c'est une valeur **voulue** : la propriété renvoie `None` telle quelle (type `Optional[int]`), jamais un repli sur l'heure réelle — le consommateur (écran, impression) doit alors ne rien afficher pour cette moitié du couple. `init_db.py` seed délibérément ce motif (séquences impaires : `[début réel, null]` ; séquences paires : `[null, fin réelle]`) pour exercer ce cas dès l'installation. `_render_display_rows` (aperçu de l'étape 4 du wizard) applique exactement la même règle, pour que l'aperçu montre fidèlement ce que la grille affichera une fois appliquée.

### E. Calendrier des périodes : règles au serveur, enregistrement en une fois (audit GEN-6)

Les périodes (`Period`, module `base_school`) d'un même **type** et d'un même **établissement**
forment un calendrier : sans trou ni chevauchement, de la rentrée à la sortie des élèves (règles
fonctionnelles : `spec.md`, « 14bis. PeriodType »). Jusqu'au 2026-12-30, seul l'écran
`PeriodTransitionManager.vue` les tenait, et il enregistrait par N appels successifs (suppressions,
créations, modifications) : une erreur au milieu laissait un calendrier à moitié écrit, et la route
générique, un import ou l'assistant IA pouvaient écrire un calendrier troué.

- **Contrôle** : `models/period.py::check_period_calendar(db, type, établissement)` — dates dans
  l'ordre, continuité (la période suivante commence le lendemain de la fin de la précédente), bornes
  égales aux dates de la fiche établissement quand elles existent. Appelé par le `@constrains` de
  `Period` (type, établissement, dates) après chaque création ou modification, et par
  `Period.delete` sur le reste du calendrier — sauf pendant une cascade (établissement ou type
  supprimé : `_via_crud_mixin_delete` du parent). Toujours en mode système : une période cachée à
  l'utilisateur compte dans le calendrier.
- **Pourquoi un contrôle immédiat, et pas à la validation de la transaction** : la transaction d'une
  route générique est validée par `get_db` **après** la réponse (§ 11) ; une erreur levée à ce
  moment annulerait l'écriture mais laisserait partir une réponse 200 (vérifié avec FastAPI 0.136).
- **`PeriodType.set_calendar(school_id, periods)`** : tout le calendrier en un appel
  (`POST /api/generic/period_types/{id}/call/set_calendar`, une transaction validée ou annulée en
  bloc par la route d'appel de méthode). Les périodes absentes de la liste sont supprimées, une ligne
  avec `id` modifie, une ligne sans `id` crée ; un code qui change passe d'abord par un code
  provisoire (`~<id>`), pour qu'un échange de codes ne heurte pas l'unicité en cours de route. Le
  contrôle est suspendu pendant ces écritures (`period_calendar_batch(db)`, un attribut de session que
  `sudo()` recopie dans la session système des contrôles) et fait une fois à la fin. La méthode
  demande le droit de **lecture** sur les types de période ; chaque écriture passe par
  `Period.create/update/delete` avec les droits de l'utilisateur sur les périodes.
- **Rentrée et sortie déplacées** : le `@constrains` de `School` sur ses deux dates recale le début de
  la première période et la fin de la dernière de chaque calendrier
  (`period.py::align_period_calendars`), puis contrôle les calendriers déplacés seulement — enregistrer
  la fiche sans toucher aux dates ne bute pas sur un calendrier ancien.
- **Code unique par calendrier** : règle `uq_periods_type_school_code` (type, établissement, code)
  au lieu de `unique=True` sur `code` (le « bogue probable » de l'audit, confirmé par un essai sur une
  copie de la base de démonstration : `UNIQUE constraint failed: periods.code` dès le deuxième
  établissement). D'abord un index unique ; depuis l'unicité déclarative (§ 5.K), une règle `_unique`
  du même nom, qui donne son message (« Une période de ce calendrier porte déjà ce code. ») : une base
  neuve a la contrainte de table, une base existante garde son index unique (reconnu par son nom).
  Migration `base_school` 1.12.0 (`pre_period_code_unique_per_calendar.py`) : retire l'ancien index
  unique `ix_periods_code` ; l'ajout automatique crée ensuite l'index ordinaire et l'index unique.
- **Écran** : `PeriodTransitionManager.vue` reste un composant spécialisé (décision du 2026-12-29 : une
  fiche avec liste intégrée et `@onchange` ne sait pas modifier les lignes voisines) ; il travaille sur
  une copie des lignes du cache, appelle `set_calendar` une fois, et passe par les notifications de
  l'application (`stores/notifications.ts`) au lieu d'`alert()`. Sa déclaration comme panneau de
  module relève de MOD-2 (vague 2).
- **Limite assumée** : un calendrier de plusieurs périodes ne s'importe pas ligne à ligne (la première
  ligne seule ne couvre pas l'année) ; les tests qui posent des périodes isolées sans calendrier
  complet le font sous `period_calendar_batch`.
- Tests : `backend/app/modules/base_school/tests/test_period_calendar.py` (code par calendrier, règles, suppression, cascade,
  `set_calendar` direct et par la route — refus sans écriture partielle —, dates de l'établissement,
  migration et rejeu) ; `frontend/src/modules/base_school/PeriodTransitionManager.test.ts` (panneau du module frontend `base_school` depuis l'audit MOD-2, § 15.AV).
