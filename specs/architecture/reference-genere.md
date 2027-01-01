[Architecture technique](../architecture.md) › Référence générée

# Référence générée à partir du code

<!-- Fichier GÉNÉRÉ par tools/docs/architecture_reference.py : ne pas le modifier à la main. -->
<!-- modules: base_school, base_school_french, llm_base, timetable_base, timetable_french, timetable_preparation, timetable_solver -->

Ne pas modifier à la main : `backend/.venv/bin/python tools/docs/architecture_reference.py` le réécrit, et `backend/tests/test_architecture_docs.py` vérifie qu'il suit le code (§ 9.O). Tiré de l'instance de développement, tous les modules chargés.

## Modules

| Module | Libellé | Dépend de |
|---|---|---|
| `base_school` | Établissement | — |
| `base_school_french` | Établissement — spécificités françaises | `base_school` |
| `llm_base` | Assistant | — |
| `timetable_base` | Emploi du temps | `base_school` |
| `timetable_french` | Remontée vers STS-web | `timetable_preparation`, `base_school_french` |
| `timetable_preparation` | Préparation de la rentrée | `timetable_base` |
| `timetable_solver` | Calcul automatique de l'emploi du temps | `timetable_base` |

## Routes

### Routes génériques (§ 5.B), communes à chaque ressource

117 ressources (`MODEL_MAP`). Une ressource virtuelle (`TransientModel`) refuse l'écriture (405), une route annexe peut être absente de certaines ressources.

- `GET /api/generic/{ressource}`
- `POST /api/generic/{ressource}`
- `GET /api/generic/{ressource}/actions`
- `POST /api/generic/{ressource}/bulk_delete`
- `POST /api/generic/{ressource}/call/{method_name}`
- `POST /api/generic/{ressource}/copy`
- `POST /api/generic/{ressource}/defaults`
- `GET /api/generic/{ressource}/exchange_fields`
- `POST /api/generic/{ressource}/export`
- `GET /api/generic/{ressource}/import_action`
- `GET /api/generic/{ressource}/name_search`
- `POST /api/generic/{ressource}/onchange`
- `GET /api/generic/{ressource}/read_group`
- `DELETE /api/generic/{ressource}/{item_id}`
- `GET /api/generic/{ressource}/{item_id}`
- `PATCH /api/generic/{ressource}/{item_id}`
- `POST /api/generic/{ressource}/{item_id}/call/{method_name}`

### Routes spécifiques, par module

**socle**

- `POST /api/auth/login/local`
- `POST /api/auth/login/master`
- `POST /api/auth/logout`
- `POST /api/auth/logout-everywhere`
- `GET /api/auth/oidc/callback/{provider_key}`
- `GET /api/auth/oidc/login/{provider_key}`
- `POST /api/auth/password-reset/confirm`
- `POST /api/auth/password-reset/request`
- `POST /api/auth/password/change`
- `GET /api/auth/providers`
- `GET /api/avatar/{db_slug}/{resource}/{record_id}/{field}`
- `POST /api/exclusive-mode/lease/stale`
- `GET /api/health`
- `GET /api/instance/admin/databases`
- `POST /api/instance/admin/databases`
- `DELETE /api/instance/admin/databases/{slug}`
- `GET /api/instance/admin/databases/{slug}/backup`
- `POST /api/instance/admin/databases/{slug}/duplicate`
- `PUT /api/instance/admin/databases/{slug}/label`
- `GET /api/instance/admin/databases/{slug}/modules`
- `PUT /api/instance/admin/databases/{slug}/modules/{name}`
- `POST /api/instance/admin/databases/{slug}/restore`
- `GET /api/instance/my-databases`
- `GET /api/push/config`
- `GET /api/push/subscriptions`
- `POST /api/push/subscriptions`
- `DELETE /api/push/subscriptions/{subscription_id}`
- `POST /api/push/test`
- `GET /api/report/registry`
- `GET /api/report/{report_name}`
- `GET /api/ui/access`
- `GET /api/ui/language`
- `GET /api/ui/menus`
- `GET /api/ui/modules`
- `GET /api/ui/preferences`
- `PUT /api/ui/preferences`
- `GET /api/ui/schema`
- `GET /api/ui/whoami`

**llm_base**

- `POST /api/llm/chat`
- `POST /api/llm/docs/search`
- `GET /api/llm/skills`
- `GET /api/llm/skills/{name}`
- `GET /api/llm/status`

**timetable_solver**

- `GET /api/solver/courses/{course_id}/heatmap`
- `POST /api/solver/lease/release`
- `POST /api/solver/lease/renew`
- `POST /api/solver/lease/resume`
- `GET /api/solver/mode`
- `GET /api/solver/score`
- `GET /api/solver/status`
- `POST /api/solver/stop`
- `POST /api/solver/{kind}/claim`
- `GET /api/solver/{kind}/problem`
- `POST /api/solver/{kind}/result`

## Ressources virtuelles (`TransientModel`)

Lignes calculées à chaque lecture, sans table (§ 5.A et 5.B) : assistants, synthèses, listes de contrôle.

| Ressource | Classe | Module | Fichier |
|---|---|---|---|
| `composition_mode_options` | `CompositionModeOption` | `timetable_base` | `backend/app/modules/timetable_base/models/composition_mode.py` |
| `half_board_distribution_lines` | `HalfBoardDistributionLine` | `timetable_solver` | `backend/app/modules/timetable_solver/models/half_board_distribution.py` |
| `placement_issues` | `PlacementIssueLine` | `timetable_solver` | `backend/app/modules/timetable_solver/models/timetable_quality.py` |
| `sts_audit_lines` | `StsAuditLine` | `timetable_french` | `backend/app/modules/timetable_french/models/sts_audit_line.py` |
| `system_settings_form` | `SystemSettingsForm` | `socle` | `backend/app/core/models/system_setting.py` |
| `timetable_quality_lines` | `TimetableQualityLine` | `timetable_solver` | `backend/app/modules/timetable_solver/models/timetable_quality.py` |
| `trmd_dotations` | `TrmdDotation` | `timetable_preparation` | `backend/app/modules/timetable_preparation/models/trmd_dotation.py` |
| `trmd_syntheses` | `TrmdLine` | `timetable_preparation` | `backend/app/modules/timetable_preparation/models/trmd_synthesis.py` |
| `wizard_classroom_assignments` | `WizardClassroomAssignment` | `timetable_solver` | `backend/app/modules/timetable_solver/wizards/classroom_assignment.py` |
| `wizard_course_generations` | `WizardCourseGeneration` | `timetable_preparation` | `backend/app/modules/timetable_preparation/wizards/course_generation.py` |
| `wizard_course_placements` | `WizardCoursePlacement` | `timetable_solver` | `backend/app/modules/timetable_solver/wizards/course_placement.py` |
| `wizard_data_imports` | `WizardDataImport` | `socle` | `backend/app/core/data_exchange/wizard.py` |
| `wizard_eleves_exports` | `WizardElevesExport` | `base_school_french` | `backend/app/modules/base_school_french/wizards/eleves_export.py` |
| `wizard_eleves_imports` | `WizardElevesImport` | `base_school_french` | `backend/app/modules/base_school_french/wizards/eleves_import.py` |
| `wizard_grid_settings` | `WizardGridSettings` | `timetable_base` | `backend/app/modules/timetable_base/wizards/grid_settings.py` |
| `wizard_omogen_settings` | `WizardOmogenSettings` | `base_school_french` | `backend/app/modules/base_school_french/wizards/omogen_settings.py` |
| `wizard_optimize_timetables` | `WizardOptimizeTimetable` | `timetable_solver` | `backend/app/modules/timetable_solver/wizards/optimize_timetable.py` |
| `wizard_optional_link_removals` | `WizardOptionalLinkRemoval` | `base_school` | `backend/app/modules/base_school/wizards/optional_link_removal.py` |
| `wizard_specialty_group_creations` | `WizardSpecialtyGroupCreation` | `timetable_preparation` | `backend/app/modules/timetable_preparation/wizards/specialty_group_creation.py` |
| `wizard_specialty_group_generations` | `WizardSpecialtyGroupGeneration` | `timetable_preparation` | `backend/app/modules/timetable_preparation/wizards/specialty_group_generation.py` |
| `wizard_sts_exports` | `WizardStsExport` | `timetable_french` | `backend/app/modules/timetable_french/wizards/sts_export.py` |
| `wizard_sts_imports` | `WizardStsImport` | `base_school_french` | `backend/app/modules/base_school_french/wizards/sts_import.py` |
| `wizard_student_class_assignments` | `WizardStudentClassAssignment` | `timetable_preparation` | `backend/app/modules/timetable_preparation/wizards/student_class_assignment.py` |
| `wizard_teacher_assignments` | `WizardTeacherAssignment` | `timetable_preparation` | `backend/app/modules/timetable_preparation/wizards/teacher_assignment.py` |

## Paramètres système

Déclarés par `declare_setting` (§ 28.I), dans l'ordre de la page **Paramètres › Réglages** (rubrique, puis place déclarée).

| Clé | Type | Rubrique | Module | Libellé |
|---|---|---|---|---|
| `SCHOOL_YEAR` | number | Année scolaire | `base_school` | Millésime de septembre |
| `STANDARD_TIMESLOT_DURATION` | number | Grille horaire | `timetable_base` | Durée minimale d'un créneau |
| `FIRST_DAY_OF_THE_WEEK` | select | Grille horaire | `timetable_base` | Premier jour de la semaine |
| `HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT` | time | Grille horaire | `timetable_base` | Récréation du matin |
| `HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT` | time | Grille horaire | `timetable_base` | Récréation de l'après-midi |
| `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` | json (lecture seule) | Grille horaire | `timetable_base` | Horaires affichés par séquence |
| `DIVISION_PART_NAME_HAS_DIV_CODE` | boolean | Nommage des parties de classe | `base_school` | Avec le code classe |
| `DIVISION_PART_NAME_HAS_SUBJECT_CODE` | boolean | Nommage des parties de classe | `base_school` | Avec le code matière |
| `DIVISION_PART_NAME_SEPARATOR` | text | Nommage des parties de classe | `base_school` | Séparateur |
| `DIVISION_PART_NAME_NUMBER_FORMAT` | select | Nommage des parties de classe | `base_school` | Numérotation |
| `GROUP_NAME_HAS_DIV_CODE` | boolean | Nommage des groupes | `base_school` | Avec la première lettre du code classe |
| `GROUP_NAME_HAS_SUBJECT_CODE` | boolean | Nommage des groupes | `base_school` | Avec le code matière |
| `GROUP_NAME_SEPARATOR` | text | Nommage des groupes | `base_school` | Séparateur |
| `GROUP_NAME_NUMBER_FORMAT` | select | Nommage des groupes | `base_school` | Numérotation |
| `CLASS_EVALUATION_MODE` | select | Demi-pension et sites | `timetable_base` | Mode d'évaluation des classes |
| `HALF_BOARD_BALANCE` | boolean | Demi-pension et sites | `timetable_base` | Équilibrer automatiquement les services |
| `MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT` | boolean | Pré-rentrée | `timetable_preparation` | Mutualiser les groupes à effectif réduit même sans alignement formel |
| `SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS` | number | Pré-rentrée | `timetable_preparation` | Effectif max. d'un groupe de spécialité par défaut |
| `DATA_IMPORT_MAX_ROWS` | number | Import et export | `socle` | Lignes par fichier importé |
| `SIECLE_GROUP_EXPORT_SEQ` | text (lecture seule) | Import et export | `base_school_french` | Dernier envoi SIECLE des élèves et groupes |
| `LLM_ENDPOINT` | text | Assistant IA | `llm_base` | Adresse du fournisseur |
| `LLM_API_KEY` | text (secret) | Assistant IA | `llm_base` | Clé d'accès |
| `LLM_MODEL` | text | Assistant IA | `llm_base` | Modèle |
| `LLM_DAILY_TOKEN_QUOTA` | number | Assistant IA | `llm_base` | Jetons par compte et par jour |
| `DATABASE_LABEL` | text (lecture seule) | Administration | `socle` | Nom de la base |
