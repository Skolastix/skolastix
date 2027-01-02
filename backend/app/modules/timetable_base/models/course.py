import enum
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import JSON, Boolean, Column, Enum, ForeignKey, Integer, String, Table, select
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.errors import AppError, declare_error_code
from backend.app.core.i18n import N_, _
from backend.app.core.models.base import (
    Base,
    batch_value,
    constrains,
    exposed,
    onchange,
    requires_access,
    string_length,
)
from backend.app.core.richtext import RichText

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.family import Family
    from backend.app.modules.base_school.models.group import ClassPart, Group
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.base_school.models.period import Period
    from backend.app.modules.base_school.models.period_type import PeriodType
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.timetable_base.models.alternation import Alternation
    from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
    from backend.app.modules.timetable_base.models.division import (
        DivisionTimetable as Division,  # avec ce que ce module lui ajoute (« Typage », core/modules/extension.py)
    )
    from backend.app.modules.timetable_base.models.material import Material
    from backend.app.modules.timetable_base.models.modality import Modality
    from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment
    from backend.app.modules.timetable_base.models.teacher import (
        TeacherTimetable as Teacher,  # avec ce que ce module lui ajoute (« Typage », core/modules/extension.py)
    )
    from backend.app.modules.timetable_base.models.timeslot import Timeslot


class CourseWeekType(str, enum.Enum):
    """
    Alternance de semaine d'un Course — délibérément DISTINCTE de preference.WeekType (A/B/W)
    plutôt qu'un simple ajout de Q à cette dernière : Q ("quinzaine à déterminer", voir
    attribution_week_type_auto.md) n'a de sens que pour un Course en attente de résolution
    A/B, jamais pour une préférence de ressource (ResourcePreference.week_type). Deux enums
    Python séparés, adossés à deux enums SQL déjà distincts (course_week_type_enum vs
    week_type_enum), rendent Q structurellement inatteignable côté préférences — y compris via
    le moteur de formulaire générique, qui construit ses options à partir des membres de l'enum.
    """
    A = "A"
    B = "B"
    W = "W"
    Q = "Q"


class CourseStatus(str, enum.Enum):
    """Statut de placement d'un Course sur la grille — recalculé par recompute_status(), jamais saisi à la main (voir status.info["readOnly"])."""
    UNPLACED = "UNPLACED"
    PLACED = "PLACED"


class CourseDecompositionStatus(str, enum.Enum):
    """Statut de ventilation des ressources d'un Course composé vers ses enfants — recalculé par recompute_status(), jamais saisi à la main."""
    UNVENTILATED = "UNVENTILATED"
    PARTIALLY_VENTILATED = "PARTIALLY_VENTILATED"
    FULLY_VENTILATED = "FULLY_VENTILATED"

course_teachers = Table(
    "course_teachers",
    Base.metadata,
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("teacher_id", Integer, ForeignKey("teachers.id", ondelete="CASCADE"), primary_key=True),
    extend_existing=True
)

## course_classrooms (M2M, PK composite) supprimée — remplacée par CourseClassroomRequirement
## (course_classroom_requirement.py), une vraie entité avec quantity, cf. plan salles §1.4.

course_non_teaching_staffs = Table(
    "course_non_teaching_staffs",
    Base.metadata,
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("non_teaching_staff_id", Integer, ForeignKey("non_teaching_staffs.id", ondelete="CASCADE"), primary_key=True),
    extend_existing=True
)

course_materials = Table(
    "course_materials",
    Base.metadata,
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("material_id", Integer, ForeignKey("materials.id", ondelete="CASCADE"), primary_key=True),
    extend_existing=True
)

course_divisions = Table(
    "course_divisions",
    Base.metadata,
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("division_id", Integer, ForeignKey("divisions.id", ondelete="CASCADE"), primary_key=True),
    extend_existing=True
)

course_class_parts = Table(
    "course_class_parts",
    Base.metadata,
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("class_part_id", Integer, ForeignKey("class_parts.id", ondelete="CASCADE"), primary_key=True),
    extend_existing=True
)

course_groups = Table(
    "course_groups",
    Base.metadata,
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", Integer, ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
    extend_existing=True
)

course_periods = Table(
    "course_periods",
    Base.metadata,
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("period_id", Integer, ForeignKey("periods.id", ondelete="CASCADE"), primary_key=True),
    extend_existing=True
)

def _detached_students_join():
    """Condition de Course.detached_students : lignes *détaché* sans date de fin ou dont la date de
    fin n'est pas passée. « Aujourd'hui » est la date LOCALE du serveur, liée à chaque requête
    (bindparam à valeur calculée) — pas CURRENT_DATE, qui est en UTC sous SQLite et retarderait
    d'un jour juste après minuit."""
    from datetime import date as _date

    from sqlalchemy import Date, and_, bindparam, or_

    from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment
    today = bindparam("detached_today", callable_=_date.today, type_=Date)
    return and_(
        Course.id == StudentCourseAdjustment.course_id,
        StudentCourseAdjustment.mode == "DETACHED",
        or_(StudentCourseAdjustment.end_date.is_(None), StudentCourseAdjustment.end_date >= today),
    )



class PlacementConflictError(AppError, ValueError):
    """
    Placement refusé pour chevauchement strict d'une ou plusieurs ressources : erreur « avec charge
    utile » (audit d'architecture SEP-6 point 4 et GEN-5), 409 `PLACEMENT_CONFLICT`, quelle que soit
    la route qui l'a provoquée (placement de la grille, PATCH générique d'une fiche, liste
    intégrée…). `message` : le premier conflit ; `details.conflicts` : TOUS les cours gênants, pour
    la fenêtre de conflit de l'interface ; `details.course` : le cours refusé et la place demandée
    (créneau, semaine, durée), pour que la fenêtre puisse proposer « Retirer et placer » d'où que
    vienne l'erreur — sauf pour un cours que la requête créait (il n'existera plus). Reste une `ValueError` pour le code qui intercepte les erreurs de validation.
    """
    code = declare_error_code("PLACEMENT_CONFLICT", 409, N_("Ce créneau est occupé : le cours chevaucherait un autre cours."))

    def __init__(self, message: str, conflicts: list, course: "Course | None" = None):
        details: dict = {"conflicts": conflicts}
        # Un cours créé par la même requête (`create()`) n'existera plus après l'annulation : la place
        # demandée n'est donnée que pour un cours déjà enregistré, que l'on peut placer ensuite.
        if course is not None and not getattr(course, "_via_crud_mixin_create", False):
            details["course"] = {
                "id": course.id,
                "name": course.display_name,
                "timeslot_id": course.timeslot_id,
                "week_type": getattr(course.week_type, "value", course.week_type),
                "duration_minutes": course.duration_minutes,
            }
        super().__init__(message, details=details)

    @property
    def conflicts(self) -> list:
        return self.details["conflicts"]


from backend.app.modules.timetable_base.models.course_placement_actions import CoursePlacementActions  # noqa: E402


class Course(CoursePlacementActions, Base):
    __tablename__ = "courses"

    # Projection légère de la grille (`GET /api/generic/courses?projection=grid`, architecture.md
    # § 5.H ; audit SEP-5, BACK-2) : ce que lit le visualiseur d'emploi du temps — placement,
    # durée, semaines et périodes, ressources, statut, nom. Ni la liste des élèves, ni les
    # contraintes entre cours, ni les durées pondérées ou les champs STS, coûteux et inutiles à la
    # grille. Un champ dont la grille a besoin s'ajoute ici.
    _projections = {
        "grid": (
            "parent_id", "subject_id", "timeslot_id", "is_pinned", "parent_timeslot_offset", "week_type",
            "period_type_id", "is_co_teaching", "duration_minutes", "name", "is_composed", "lock_structure",
            "status", "decomposition_status", "underventilated_resource_ids", "school_id", "display_name",
            "children_ids", "teacher_ids", "non_teaching_staff_ids", "classroom_requirement_ids", "material_ids",
            "division_ids", "period_ids", "class_part_ids", "group_ids", "detached_student_ids",
        ),
    }
    # "component" absent : GenericForm.vue route par défaut vers GenericWizard.vue (mécanisme
    # générique piloté par "steps", voir architecture.md) plutôt qu'un composant bespoke —
    # componentsMap reste un échappatoire pour un futur wizard qui ne rentrerait pas dans ce moule.
    __actions__ = [
        {
            # Impression PDF (voir architecture.md §22) — type "report", même patron déclaratif que
            # "wizard"/"bulk_api" : le bouton apparaît tout seul, aucune vue à modifier, comme le
            # binding_type="report" d'Odoo. Une seule action, quelle que soit la vue (liste ou
            # formulaire) : c'est le composant appelant (ReportPrintMenu, posé par GenericList.vue
            # ou GenericForm.vue) qui résout les ids ciblés selon son propre contexte — sélection
            # courante côté liste, enregistrement(s) affiché(s) côté formulaire.
            "id": "print_course_list",
            "label": N_("Imprimer les cours (PDF)"),
            "type": "report",
            "icon": "fa-print",
            "report": "course_list",
        },
        {
            "id": "compose_course",
            "label": N_("Décomposer le cours"),
            "type": "wizard",
            "icon": "fa-sitemap",
            # Plus de condition « non placé » (D5, proposition_decomposition_cours.md P6) : sur un
            # cours placé, chaque séance prend le créneau du cours, plus son décalage
            # (_sync_vals_from_parent), et un conflit est refusé (validate_placement_conflicts).
            # Bouton principal de la fiche, hors du menu, tant que le cours est à décomposer
            # (proposition_decomposition_cours.md, P5-2, D6).
            "highlight": [["decomposition_status", "in", ["UNVENTILATED", "PARTIALLY_VENTILATED"]]],
            "cancelRpc": "rpc_cancel_composition",
            "steps": [
                {
                    "id": "mapping",
                    "title": N_("1. Séances et organisation"),
                    "submitLabel": N_("Générer l'aperçu"),
                    "rpc": "rpc_preview_composition",
                    "rpcParams": {"mode": "composition_mode", "mapping": "composition_mapping",
                                  "side_by_side": "composition_side_by_side", "stacked": "composition_stacked",
                                  "alternate_weeks": "composition_alternate_weeks", "use_full_mode": "composition_use_full_mode"},
                    "fields": [
                        {
                            "key": "composition_mapping", "label": N_("Séances"), "type": "text",
                            "widget": "list_preview", "fullWidth": True,
                            "widgetParams": {
                                "columns": [
                                    # Listes limitées aux ressources du cours (D1, proposition_decomposition_cours.md
                                    # P1-3) : la fiche du cours est le `parent` des colonnes (ListPreviewField.vue).
                                    # Salles non limitées : la plupart des cours n'en déclarent aucune.
                                    {"key": "teacher_ids", "label": N_("Professeurs"), "width": 200, "type": "multiselect", "resource": "teachers",
                                     "domain": [["id", "in", {"field": "parent.teacher_ids"}]]},
                                    {
                                        "key": "subject_id", "label": N_("Matière"), "width": 160, "type": "select", "resource": "subjects",
                                        # Pré-remplissage depuis la matière préférée du 1er professeur choisi sur CETTE
                                        # ligne — seulement si la matière n'a pas déjà été choisie (jamais d'écrasement),
                                        # voir ListPreviewField.vue::applyPrefills. Miroir de Course.composition_mapping/
                                        # CompositionModes.default_mapping, qui fait la même chose une fois à l'ouverture.
                                        "prefillFromField": {"sourceField": "teacher_ids", "sourceItemField": "preferred_subject_id", "onlyIfEmpty": True},
                                    },
                                    {
                                        "key": "group_ids", "label": N_("Groupes"), "width": 160, "type": "multiselect", "resource": "groups",
                                        "domain": [["id", "in", {"field": "parent.group_ids"}]],
                                        "readOnlyExpr": ["|", ["class_part_ids", "!=", False], ["division_targets", "!=", False]],
                                    },
                                    {
                                        "key": "class_part_ids", "label": N_("Parties de classe"), "width": 160, "type": "multiselect", "resource": "class_parts",
                                        "domain": [["id", "in", {"field": "parent.class_part_ids"}]],
                                        "readOnlyExpr": ["|", ["group_ids", "!=", False], ["division_targets", "!=", False]],
                                    },
                                    {
                                        "key": "division_targets", "label": N_("Classes"), "width": 260, "type": "multiselect", "resource": "divisions",
                                        "domain": [["id", "in", {"field": "parent.division_ids"}]],
                                        "readOnlyExpr": ["|", ["group_ids", "!=", False], ["class_part_ids", "!=", False]],
                                        # Sous-mode par classe ciblée (voir SearchableMultiSelect.vue::itemModeOptions) :
                                        # modelValue de cette colonne devient [{id, mode}] au lieu de [id]. "CLASS_PART"
                                        # reproduit EXACTEMENT le comportement historique (une ClassPart par matière,
                                        # partagée entre lignes de matières différentes ciblant la même classe) — ce
                                        # n'est PAS le champ class_part_ids ci-dessus (choix manuel d'une ClassPart déjà
                                        # connue). Voir CompositionModes.DIVISION_TARGET_MODES (composition_mode.py).
                                        "itemModeOptions": [
                                            {"value": "CLASS_PART", "label": N_("Partie de classe")},
                                            {"value": "WHOLE_CLASS", "label": N_("Classe entière")},
                                            {"value": "HALF_GENDER", "label": N_("Dédoublement F-G")},
                                            {"value": "HALF_ALPHA", "label": N_("Dédoublement Alpha")},
                                        ],
                                    },
                                    {"key": "classroom_ids", "label": N_("Salles"), "width": 160, "type": "multiselect", "resource": "classrooms"},
                                ],
                                # Ni filtres ni regroupement : une liste de quelques séances (P1-5).
                                "listConfig": {"editableInline": True, "disableAdd": False, "disableDelete": False, "allowMultiSelect": False,
                                               "showFilterWidget": False, "showGroupByWidget": False},
                                # Règles de cohérence entre lignes (voir ListPreviewField.vue::applyCrossRowRules) :
                                # pour un même id de la colonne division_targets, un seul mode à la fois à travers
                                # tout le tableau (WHOLE_CLASS/CLASS_PART/dédoublement ne se mélangent jamais pour
                                # une même classe — CLASS_PART peut en revanche apparaître sur autant de lignes que
                                # voulu) ; les modes listés dans crossRowMaxRowsByMode sont en plus plafonnés en
                                # nombre de lignes (dédoublement : 2 maximum). Miroir exact du garde-fou serveur
                                # CompositionModes._validate_division_target_coherence, en correction live plutôt
                                # qu'en rejet a posteriori.
                                "crossRowExclusiveColumn": "division_targets",
                                "crossRowMaxRowsByMode": {"HALF_GENDER": 2, "HALF_ALPHA": 2},
                            },
                        },
                        # Mode simplifié (P2, D2) : trois cases, en mots de l'emploi du temps. « Les
                        # unes en dessous des autres » seule (la succession, mode 10) depuis l'étape 1
                        # du calcul par séance (D3, revue le 1er janvier) : trous comptés séance par
                        # séance, ressources réservées sur tout le bloc — d'où le bandeau ci-dessous.
                        {"type": "separator", "label": N_("Comment ces séances se placent-elles ?")},
                        {"key": "composition_side_by_side", "label": N_("Côte à côte"), "help": N_("En même temps : chaque professeur avec son public, au même moment."), "type": "boolean", "readOnly": False, "labelInline": True,
                         "invisibleExpr": [["composition_use_full_mode", "=", True]]},
                        {"key": "composition_stacked", "label": N_("Les unes en dessous des autres"), "help": N_("À la suite : la durée du cours est partagée entre les séances."), "type": "boolean", "readOnly": False, "labelInline": True,
                         "invisibleExpr": [["composition_use_full_mode", "=", True]]},
                        {"key": "composition_alternate_weeks", "label": N_("Une semaine sur deux"), "help": N_("Chaque séance n'a lieu qu'en semaine A ou en semaine B."), "type": "boolean", "readOnly": False, "labelInline": True,
                         "invisibleExpr": [["composition_use_full_mode", "=", True]]},
                        {"type": "alert", "severity": "info",
                         "label": N_("À la suite : chaque professeur et chaque groupe reste réservé sur tout le bloc, même pendant les séances qui ne le concernent pas. Personne d'autre ne peut y être placé, et ces heures comptent comme des trous dans les statistiques. Réorganiser les séances après placement reste toujours possible."),
                         "invisible": ["|", ["composition_stacked", "=", False], "|", ["composition_side_by_side", "=", True], ["composition_use_full_mode", "=", True]]},
                        # Mini-grille du résultat (P3), recalculée à chaque changement, et bilan de ce
                        # qui sera créé (D10).
                        {"key": "composition_preview_grid", "label": N_("Résultat"), "type": "text", "fullWidth": True,
                         "widget": "course_composition_grid", "widgetParams": {"mode": "preview"}},
                        # Mode complet replié (les 9 modes d'EDT), ouvert d'office pour un mode 5 à 9
                        # ou au-delà de 4 séances (Course.composition_use_full_mode).
                        {"type": "group", "label": N_("Mode complet (les 9 modes d'EDT, dédoublements, parties à créer)"), "foldable": True, "col": 1,
                         "folded": True,
                         "children": [
                             {"key": "composition_use_full_mode", "label": N_("Utiliser le mode complet"), "type": "boolean", "readOnly": False, "labelInline": True},
                            {
                                # Boutons radio à pictogramme et explication (P1-4) : les organisations
                                # possibles pour les séances saisies, lues dans la ressource
                                # composition_mode_options (dynamicOptionsFilter) ; texte d'attente tant
                                # qu'aucune ligne n'a de professeur et de public (P1-2, constat C1).
                                "key": "composition_mode", "invisibleExpr": [["composition_use_full_mode", "=", False]], "label": N_("Organisation dans le temps"), "type": "select",
                                "resource": "composition_mode_options", "fullWidth": True, "widget": "radio",
                                "widgetParams": {
                                    "optionColumns": 3,
                                    "emptyText": N_("Choisissez, sur chaque ligne, au moins un professeur et un public (groupe, partie de classe ou classe) : les organisations possibles s'affichent alors."),
                                },
                                "dynamicOptionsFilter": {
                                    "filterQueryParam": "mapping", "sourceField": "composition_mapping",
                                    "recordIdQueryParam": "course_id",
                                },
                            },
                         ]},
                    ]
                },
                {
                    "id": "preview",
                    "title": N_("2. Aperçu des séances"),
                    "submitLabel": N_("Valider"),
                    "rpc": "rpc_save_composition",
                    # mapping/mode : toujours le brouillon ORIGINAL saisi à l'étape 1
                    # (composition_mapping/composition_mode restent dans draft, accumulé par
                    # GenericWizard.vue au fil des étapes) — jamais muté par le passage dans
                    # rpc_preview_composition, qui mute sa propre copie Python côté serveur sans
                    # jamais renvoyer cette mutation au frontend. Sert à persister
                    # composition_config (voir rpc_save_composition) pour repréciser le cours
                    # plus tard en repartant de ce qui a réellement été choisi, pas d'une version
                    # déjà résolue (division_targets -> class_part_ids).
                    "rpcParams": {"children_vals": "children_vals", "mapping": "composition_mapping", "mode": "composition_mode"},
                    "isLast": True,
                    "fields": [
                        {"key": "children_vals", "label": N_("Séances"), "type": "text", "fullWidth": True,
                         "widget": "course_composition_grid", "widgetParams": {"mode": "edit"}},
                        {"type": "group", "label": N_("Tableau des séances"), "foldable": True, "col": 1, "folded": True, "children": [
                        {
                            "key": "children_vals", "label": None, "type": "text",
                            "widget": "list_preview", "fullWidth": True,
                            "widgetParams": {
                                "columns": [
                                    {"key": "subject_id", "label": N_("Matière"), "width": 140, "type": "select", "resource": "subjects", "readOnly": True},
                                    {
                                        "key": "week_type", "label": N_("Semaine"), "width": 140, "type": "select", "readOnly": False,
                                        "options": [
                                            {"value": "W", "label": N_("Hebdomadaire")},
                                            {"value": "Q", "label": N_("Quinzaine à déterminer")},
                                            {"value": "A", "label": N_("Semaine A")},
                                            {"value": "B", "label": N_("Semaine B")},
                                        ],
                                    },
                                    {"key": "duration_minutes", "label": N_("Durée (min)"), "width": 110, "type": "number"},
                                    {"key": "parent_timeslot_offset", "label": N_("Commence après (créneaux)"), "width": 120, "type": "number"},
                                    # Cours placé (D5) : où la séance se posera, calculé par l'aperçu.
                                    {"key": "slot_label", "label": N_("Créneau"), "width": 140, "type": "text", "readOnly": True},
                                    {"key": "period_ids", "label": N_("Périodes"), "width": 160, "type": "multiselect", "resource": "periods"},
                                    {"key": "teacher_ids", "label": N_("Professeurs"), "width": 180, "type": "multiselect", "resource": "teachers", "readOnly": True},
                                    {"key": "is_co_teaching", "label": N_("Co-enseignement"), "width": 120, "type": "boolean", "readOnly": True},
                                    {"key": "division_ids", "label": N_("Classes"), "width": 140, "type": "multiselect", "resource": "divisions", "readOnly": True},
                                    {"key": "class_part_ids", "label": N_("Parties de classe"), "width": 160, "type": "multiselect", "resource": "class_parts", "readOnly": True},
                                    {"key": "group_ids", "label": N_("Groupes"), "width": 140, "type": "multiselect", "resource": "groups", "readOnly": True},
                                    {"key": "material_ids", "label": N_("Matériel"), "width": 140, "type": "multiselect", "resource": "materials", "readOnly": True},
                                    {"key": "non_teaching_staff_ids", "label": N_("Personnel non enseignant"), "width": 180, "type": "multiselect", "resource": "non_teaching_staffs", "readOnly": True},
                                    {"key": "pending_summary", "label": N_("Ressources à créer"), "width": 220, "type": "text", "readOnly": True},
                                ],
                                "listConfig": {"editableInline": True, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False,
                                               "showFilterWidget": False, "showGroupByWidget": False},
                            },
                        },
                        ]},
                    ]
                }
            ]
        },
        # Actions groupées de la liste (`bulk_api`, architecture.md § 15.AK) : la cinématique
        # « bottom-up » de la spec (regrouper des cours simples non placés en un cours composé) et
        # son inverse. Les conditions ne filtrent que l'affichage (au moins un cours de la
        # sélection les vérifie) ; group_courses_bulk et ungroup_courses_bulk refont les contrôles.
        {
            "id": "group_courses_bulk",
            "label": N_("Regrouper en un cours composé"),
            "type": "bulk_api",
            "icon": "fa-object-group",
            "condition": {"min_records": 2, "domain": [["is_composed", "=", False], ["parent_id", "=", False], ["status", "!=", "PLACED"]]},
        },
        {
            "id": "ungroup_courses_bulk",
            "label": N_("Dissocier les cours composés"),
            "type": "bulk_api",
            "icon": "fa-object-ungroup",
            "condition": [["is_composed", "=", True]],
        },
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, info={"label": N_("Cours parent")})
    
    # Pour les cours simples, un subject_id est requis. Pour les cours complexes (parents), il peut être NULL.
    subject_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=True, info={"label": N_("Matière")})
    
    # Placements et attributs directs
    timeslot_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("timeslots.id", ondelete="SET NULL"), nullable=True, info={"copy": False, "label": N_("Créneau de placement")})
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"copy": False, "label": N_("Épinglé"), "help": N_("Un cours épinglé n'est jamais déplacé par un calcul automatique (placement, optimisation).")})
    
    # Offset pour les enfants de cours complexes (nombre de créneaux de décalage par rapport au
    # parent) — hidden : détail interne du wizard de décomposition (rpc_save_composition), jamais
    # pertinent à afficher ou éditer directement en liste/formulaire.
    parent_timeslot_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Décalage par rapport au parent"), "hidden": True})
    
    week_type: Mapped[Any] = mapped_column(Enum(CourseWeekType, name="course_week_type_enum"), nullable=False, default=CourseWeekType.W, info={
        "label": N_("Semaine"), "placeholder": N_("ex: A, B, W, Q"), "type": "select",
        "help": N_("Hebdomadaire : toutes les semaines. Semaine A ou B : une semaine sur deux ; deux cours de semaines différentes peuvent partager un créneau. Quinzaine à déterminer : une semaine sur deux, A ou B choisie par le calcul."),
        "options": [
            {"value": "W", "label": N_("Hebdomadaire")},
            {"value": "Q", "label": N_("Quinzaine à déterminer")},
            {"value": "A", "label": N_("Semaine A")},
            {"value": "B", "label": N_("Semaine B")},
        ],
    })
    period_type_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("period_types.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Type de période")})
    is_co_teaching: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Co-enseignement")})
    
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60, info={"label": N_("Durée"), "type": "duration"})
    name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, info={"label": N_("Nom / Libellé"), "placeholder": N_("ex: Cours de maths avancé"), "help": N_("Calculé d'après la matière, les classes, les groupes et les professeurs. Un nom saisi n'est plus recalculé ; effacez-le pour revenir au nom calculé.")})
    # Vrai quand `name` a été saisi (voir _resolve_name_vals) : compute_name ne le réécrit plus.
    has_custom_name: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Nom saisi"), "hidden": True, "readOnly": True})
    # Texte mis en forme (RichText, migration timetable_base 1.11.0).
    memo: Mapped[Optional[str]] = mapped_column(RichText, nullable=True, info={"label": N_("Mémo / Note interne")})
    is_composed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Cours composé"), "help": N_("Cours réunissant plusieurs parties qui ont lieu en même temps (ex. des groupes de langue) : il se place d'un bloc, ses parties avec lui.")})
    lock_structure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Structure verrouillée")})
    forbid_break_overlap: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Ne pas chevaucher les récréations"), "help": N_("Le cours ne peut pas contenir l'heure de début d'une récréation ; commencer ou finir exactement à cette heure est permis.")})
    status: Mapped[Any] = mapped_column(Enum(CourseStatus, name="course_status_enum"), nullable=False, default=CourseStatus.UNPLACED, server_default="UNPLACED", info={"copy": False,
        "label": N_("Statut de placement"), "type": "select", "readOnly": True,
        "help": N_("Calculé : placé dès que le cours a un créneau sur la grille."),
        "options": [
            {"value": "UNPLACED", "label": N_("Non placé")},
            {"value": "PLACED", "label": N_("Placé")},
        ],
    })
    decomposition_status: Mapped[Optional[Any]] = mapped_column(Enum(CourseDecompositionStatus, name="course_decomposition_status_enum"), nullable=True, default=CourseDecompositionStatus.UNVENTILATED, server_default="UNVENTILATED", info={
        "label": N_("Décomposition"), "type": "select", "readOnly": True,
        "options": [
            {"value": "UNVENTILATED", "label": N_("Non décomposé")},
            {"value": "PARTIALLY_VENTILATED", "label": N_("Partiel")},
            {"value": "FULLY_VENTILATED", "label": N_("Décomposé")},
        ],
        # Pastille colorée en liste et en fiche (proposition_decomposition_cours.md, P5, D6).
        "widget": "badge",
        "widgetParams": {"colors": {"UNVENTILATED": "danger", "PARTIALLY_VENTILATED": "warning", "FULLY_VENTILATED": "success"}},
    })
    # Recalculé dans recompute_status() en même temps que decomposition_status (voir
    # _missing_resource_ids_by_type) : {champ_ressource: [ids présents sur ce cours composé mais
    # absents de TOUS ses enfants]}, uniquement les types en défaut. None si non composé, sans
    # enfant, ou FULLY_VENTILATED. hidden: purement un détail d'implémentation du wizard de
    # décomposition (surlignage des ressources sous-ventilées côté CoursePopin/GenericWizard),
    # jamais un champ à afficher tel quel (JSON brut illisible en cellule/formulaire).
    underventilated_resource_ids: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, info={"label": N_("Ressources insuffisamment ventilées"), "type": "json", "readOnly": True, "hidden": True})
    # {"mapping": [...], "mode": int} — dernière configuration du wizard "Décomposer le cours"
    # effectivement validée (voir rpc_save_composition, composition_mapping/composition_mode
    # ci-dessous). None tant que le cours n'a jamais été décomposé via ce wizard. Même patron que
    # underventilated_resource_ids (JSON brut, aucune validation de schéma au niveau colonne — la
    # forme est garantie par le seul point d'écriture, rpc_save_composition). hidden : même raison
    # que underventilated_resource_ids ci-dessus.
    composition_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, info={"label": N_("Configuration de décomposition"), "type": "json", "readOnly": True, "hidden": True})

    # Modalité de cours (CODE_MOD_COURS du flux STS). Défaut 1 = « CG », cours général : la
    # modalité est seedée en PREMIER dans init_db.py précisément pour que cet identifiant soit
    # stable. « CG » est aussi la valeur de repli d'usage : un cours de modalité inconnue se
    # remonte en cours général. ondelete=RESTRICT : une modalité utilisée par un cours ne doit
    # pas pouvoir disparaître, la remontée STS en dépend.
    modality_id: Mapped[int] = mapped_column(Integer, ForeignKey("modalities.id", ondelete="RESTRICT"), nullable=False, default=1, server_default="1", info={"label": N_("Modalité")})
    # Alternance STS (calendrier nommé de semaines) — champ CALCULÉ ET STOCKÉ (§15.F), jamais
    # saisi : il découle du couple (week_type, périodes) du cours, voir _sync_alternation.
    # Le solveur l'ignore totalement : il raisonne sur week_type, jamais sur des semaines
    # calendaires. ondelete=SET NULL : perdre l'alternance ne doit jamais emporter le cours.
    alternation_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("alternations.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Alternance"), "readOnly": True})
    # is_excluded_from_sts, election_method_id (et la relation election_method) : ajoutés par le
    # module timetable_french (remontée STS).
    family_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("families.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Famille")})
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})

    # Relations de navigation hiérarchique
    parent: Mapped[Optional["Course"]] = relationship("Course", back_populates="children", remote_side=[id])
    # Pas de cascade="delete-orphan" ici : la suppression en cascade des Course enfants est
    # désormais pilotée par CRUDMixin._cascade_delete_dependents() à partir du ondelete=CASCADE
    # de Course.parent_id (voir base.py) — déclarer aussi une cascade ORM ferait doublon.
    children: Mapped[list["Course"]] = relationship("Course", back_populates="parent", info={"copy": True, "label": N_("Cours enfants")})

    # Relations de navigation Mto1
    subject_relation: Mapped[Optional["Subject"]] = relationship("Subject", back_populates="courses")
    timeslot: Mapped[Optional["Timeslot"]] = relationship("Timeslot")
    period_type: Mapped[Optional["PeriodType"]] = relationship("PeriodType")
    modality: Mapped[Optional["Modality"]] = relationship("Modality", back_populates="courses")
    alternation: Mapped[Optional["Alternation"]] = relationship("Alternation", back_populates="courses")
    family: Mapped[Optional["Family"]] = relationship("Family", back_populates="courses")
    school: Mapped[Optional["School"]] = relationship("School")
    
    # Ressources N..N pures
    teachers: Mapped[list["Teacher"]] = relationship("Teacher", secondary=course_teachers, back_populates="courses", info={"label": N_("Enseignants"), "widget": "many2many_tags_avatar"})
    non_teaching_staffs: Mapped[list["NonTeachingStaff"]] = relationship("NonTeachingStaff", secondary=course_non_teaching_staffs, back_populates="courses", info={"label": N_("Personnels non-enseignants"), "widget": "many2many_tags_avatar"})
    classroom_requirements: Mapped[list["CourseClassroomRequirement"]] = relationship(
        "CourseClassroomRequirement", back_populates="course",
        cascade="all, delete-orphan", passive_deletes=True,
        info={"copy": True, "label": N_("Salles requises")}
    )
    materials: Mapped[list["Material"]] = relationship("Material", secondary=course_materials, back_populates="courses", info={"label": N_("Matériels")})
    divisions: Mapped[list["Division"]] = relationship("Division", secondary=course_divisions, back_populates="courses", info={"label": N_("Classes / Divisions")})
    # Une case par période, seulement celles du type de période du cours (`domain` d'Odoo,
    # utils/fieldExpressions.ts ; le serveur le vérifie aussi, validate_periods_coherence plus bas).
    periods: Mapped[list["Period"]] = relationship("Period", secondary=course_periods, info={
        "label": N_("Périodes"), "widget": "many2many_checkboxes",
        "widgetParams": {"domain": [["period_type_id", "=", {"field": "model.period_type_id"}]]},
    })
    class_parts: Mapped[list["ClassPart"]] = relationship("ClassPart", secondary=course_class_parts, info={"label": N_("Parties de classe")})
    groups: Mapped[list["Group"]] = relationship("Group", secondary=course_groups, back_populates="courses", info={"label": N_("Groupes")})
    # Lignes d'emploi du temps aménagé visant ce cours (élèves détachés, cours non suivi), voir
    # student_course_adjustment.py. Supprimées avec le cours (ondelete CASCADE).
    student_adjustments: Mapped[list["StudentCourseAdjustment"]] = relationship(
        "StudentCourseAdjustment", back_populates="course", passive_deletes="all",
        info={"label": N_("Aménagements d'élèves"), "hidden": True},
    )
    # Élèves détachés dans ce cours (spec.md, « Élèves détachés »), lignes en cours ou à venir
    # (pas de date de fin, ou une date de fin non passée) : une ressource du cours comme les autres,
    # affichée dans la fiche cours et la Fiche T, et chemin du moteur de droits (« un élève ne voit
    # que ses cours » : detached_students.user_id). Lecture seule au niveau SQL : une écriture de
    # `detached_student_ids` est traduite en lignes par Course._sync_detached_students.
    detached_students: Mapped[list["Student"]] = relationship(
        "Student",
        secondary="student_course_adjustments",
        primaryjoin=lambda: _detached_students_join(),
        secondaryjoin="StudentCourseAdjustment.student_id == Student.id",
        viewonly=True,
        info={
            "label": N_("Élèves détachés"), "widget": "many2many_tags_avatar",
            "help": N_("Élèves qui suivent ce cours hors de leur classe (ULIS, UPE2A, inclusion…). Il remplace leurs cours de classe sur la plage commune. Dates et dispositif se précisent sur la fiche de l'élève."),
        },
    )

    @property
    def has_conflict(self) -> bool:
        """Indique si le cours présente un conflit de ressources (calculé à la demande, séparé du statut matérialisé)."""
        from sqlalchemy.orm import object_session
        db = object_session(self)
        if not db or not self.timeslot_id:
            return False

        try:
            self.validate_placement_conflicts(db)
            return False
        except ValueError:
            return True

    # Relations lues par le calcul des élèves d'un cours (structure, créneau, composition) : une
    # liste les charge en lot pour toute la page avant d'appeler `_compute_rosters`.
    _ROSTER_DEPENDS = ("class_parts", "divisions", "timeslot")

    @classmethod
    def _compute_rosters(cls, db: Session, records: list, fields: set) -> dict:
        """
        Élèves de chaque cours aujourd'hui, aménagements compris (spec.md, « Élèves détachés et
        aménagements d'emploi du temps » ; student_timetable.effective_rosters), calculés UNE fois
        pour toute une page de cours et partagés par `student_ids` et `student_previews` (champs
        « par lot », audit BACK-2). Un cours composé n'est qu'un conteneur : les élèves de sa
        structure, les aménagements visent ses enfants.
        """
        from backend.app.modules.timetable_base.models.student_timetable import effective_rosters

        rosters = effective_rosters(db, records, structure_only=frozenset(c.id for c in records if c.is_composed))
        values: dict = {}
        if "student_ids" in fields:
            values["student_ids"] = {course_id: [s.id for s, _mention in roster] for course_id, roster in rosters.items()}
        if "student_previews" in fields:
            labels = {"detached": _("détaché"), "partial": _("partiel")}
            divisions = cls._roster_division_names(db, rosters)
            values["student_previews"] = {
                course_id: [
                    {
                        "id": s.id, "last_name": s.last_name, "first_name": s.first_name,
                        "division_name": divisions.get(s.division_id),
                        "mention": labels.get(mention) if mention else None,
                    }
                    for s, mention in roster
                ]
                for course_id, roster in rosters.items()
            }
        return values

    @staticmethod
    def _roster_division_names(db: Session, rosters: dict) -> dict:
        """Nom de la classe de chaque élève des listes, en une requête."""
        from backend.app.modules.base_school.models.division import Division

        ids = {s.division_id for roster in rosters.values() for s, _mention in roster if s.division_id}
        if not ids:
            return {}
        return dict(db.execute(select(Division.id, Division.name).where(Division.id.in_(sorted(ids)))).tuples().all())

    @exposed(store=True, info={"label": N_("Salles à attribuer"), "readOnly": True},
             depends=("classroom_requirements.quantity", "classroom_requirements.classroom.children_classrooms"))
    @property
    def unassigned_classroom_count(self) -> int:
        """
        Salles encore demandées sur un GROUPE de salles, pas sur une salle précise : l'attribution
        des salles (domaine CLASSROOM_ASSIGNMENT) ne les a pas encore résolues. Somme des quantités
        de ces exigences (voir CourseClassroomRequirement.classroom_is_group). Sert au point à
        traiter « cours placés en attente de salle » du tableau de bord (architecture.md § 28.Q) :
        champ STOCKÉ (core/models/stored.py), donc filtrable au serveur.
        """
        return sum(
            requirement.quantity or 0
            for requirement in self.classroom_requirements
            if requirement.classroom is not None and requirement.classroom.children_classrooms
        )

    @exposed(info={
        "label": N_("Contraintes entre cours"), "readOnly": True,
        "resource": "course_to_course_constraints", "type": "multiselect",
    }, batch="_compute_course_constraint_ids")
    @property
    def course_constraint_ids(self) -> list:
        """
        Contraintes entre cours où figure ce cours — calculé, jamais stocké : une contrainte relie
        PLUSIEURS cours (dans un ordre donné), elle n'appartient à aucun d'eux et se gère dans son
        propre écran (« Cours › Contraintes »), comme les contraintes 2 à 2 des matières
        (Subject.subject_constraint_ids). Ce champ ne sert qu'à les afficher depuis la fiche du
        cours, en lecture seule. Calculé par lot (`_compute_course_constraint_ids`).
        """
        return batch_value(self, "course_constraint_ids", [])

    @classmethod
    def _compute_course_constraint_ids(cls, db: Session, records: list, fields: set) -> dict:
        """
        Contraintes entre cours de chaque cours de la page, en une requête (audit BACK-2). Requête
        de l'ORM ordinaire : les règles de lecture de l'utilisateur s'y appliquent (il ne voit que
        les contraintes qu'il peut lire).
        """
        from backend.app.modules.timetable_base.models.constraint import CourseToCourseConstraint as Constraint
        from backend.app.modules.timetable_base.models.constraint import course_constraint_associations as links

        values: dict = {course.id: [] for course in records}
        rows = db.execute(
            select(links.c.course_id, Constraint.id)
            .join(links, links.c.constraint_id == Constraint.id)
            .where(links.c.course_id.in_(list(values)))
            .order_by(Constraint.id)
        ).all()
        for course_id, constraint_id in rows:
            values[course_id].append(constraint_id)
        return {"course_constraint_ids": values}

    @exposed(batch="_compute_rosters", depends=_ROSTER_DEPENDS)
    @property
    def student_ids(self) -> list[int]:
        """Élèves du cours aujourd'hui (voir _compute_rosters) — seulement leurs identifiants."""
        return batch_value(self, "student_ids", [])

    @exposed(info={
        "label": N_("Élèves"), "readOnly": True, "fullWidth": True,
        "widget": "list_preview",
        "widgetParams": {
            "columns": [
                {"key": "last_name", "label": N_("Nom"), "width": "30%"},
                {"key": "first_name", "label": N_("Prénom"), "width": "28%"},
                {"key": "division_name", "label": N_("Division"), "width": "22%"},
                {"key": "mention", "label": N_("Mention"), "width": "20%"},
            ],
            "listConfig": {"editableInline": False, "disableAdd": True, "disableEditModal": True, "allowMultiSelect": False},
        },
    }, batch="_compute_rosters", depends=_ROSTER_DEPENDS)
    @property
    def student_previews(self) -> list[dict]:
        """Aperçu en lecture seule des élèves du cours (nom, prénom, division, mention « détaché » ou
        « partiel ») — onglet "Élèves" du formulaire, voir _compute_rosters."""
        return batch_value(self, "student_previews", [])

    @exposed(info={"label": N_("Répartition initiale"), "readOnly": True})
    @property
    def composition_mapping(self) -> list[dict]:
        """
        Mapping proposé à l'ouverture du wizard "Décomposer le cours" (voir __actions__
        ci-dessous) — calculé à la demande, jamais stocké lui-même (seul composition_config l'est,
        voir plus haut). Priorité à la dernière configuration réellement validée
        (composition_config["mapping"], posée par rpc_save_composition — permet de "repréciser" le
        cours plus tard en repartant de ce qui a déjà été choisi) ; repli sur
        CompositionModes.default_mapping (composition_mode.py) si le cours n'a jamais été décomposé
        via ce wizard. Le nom de ce champ est délibérément identique à la clé du champ
        `list_preview` de l'étape "mapping" du wizard : GenericWizard.vue initialise son brouillon
        par un simple spread de l'enregistrement (`draft = {...props.model}`), donc cette valeur y
        est déjà présente à l'ouverture, sans code de plomberie wizard supplémentaire.
        """
        if self.composition_config and self.composition_config.get("mapping"):
            return self.composition_config["mapping"]
        from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
        # Séances déjà là sans passage par l'assistant (« Regrouper », démonstration) : on les
        # montre, au lieu de repartir de zéro (proposition_decomposition_cours.md, P1-1).
        if self.children:
            return CompositionModes.mapping_from_children(self)
        return CompositionModes.default_mapping(self)

    @exposed(info={"label": N_("Mode de répartition (dernier utilisé)"), "readOnly": True})
    @property
    def composition_mode(self) -> Optional[int]:
        """
        Symétrique de composition_mapping pour le mode temporel (1-9) : dernière valeur validée
        (composition_config["mode"]), None si le cours n'a jamais été décomposé via ce wizard —
        contrairement au mapping, il n'existe pas de "mode par défaut" à calculer, la grille de
        modes disponibles (CompositionModeOption) reste vide tant qu'aucune ligne de mapping n'est
        renseignée de toute façon.
        """
        if self.composition_config:
            return self.composition_config.get("mode")
        if self.children:
            from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
            return CompositionModes.mode_from_children(self)
        return None

    # Mode simplifié de l'assistant (proposition_decomposition_cours.md, P2) : les trois cases,
    # pré-cochées d'après la dernière organisation (composition_mode), et « Mode complet », ouvert
    # d'office pour un mode sans équivalent simple (5 à 9) ou au-delà de 4 séances (D2).
    @exposed(info={"label": N_("Côte à côte"), "type": "boolean", "readOnly": True,
                   "help": N_("En même temps : chaque professeur avec son public, au même moment.")})
    @property
    def composition_side_by_side(self) -> bool:
        from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
        return CompositionModes.organisation_from_mode(self.composition_mode)[0]

    @exposed(info={"label": N_("Les unes en dessous des autres"), "type": "boolean", "readOnly": True,
                   "help": N_("À la suite : la durée du cours est partagée entre les séances.")})
    @property
    def composition_stacked(self) -> bool:
        from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
        return CompositionModes.organisation_from_mode(self.composition_mode)[1]

    @exposed(info={"label": N_("Une semaine sur deux"), "type": "boolean", "readOnly": True,
                   "help": N_("Chaque séance n'a lieu qu'en semaine A ou en semaine B.")})
    @property
    def composition_alternate_weeks(self) -> bool:
        from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
        return CompositionModes.organisation_from_mode(self.composition_mode)[2]

    @exposed(info={"label": N_("Utiliser le mode complet"), "type": "boolean", "readOnly": True})
    @property
    def composition_use_full_mode(self) -> bool:
        from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
        mode = self.composition_mode
        simplified = (1, 2, 3, 4, CompositionModes.SUCCESSION_MODE)
        return (mode is not None and mode not in simplified) or len(self.composition_mapping) > 4

    # Relations de ressources (hors matière) prises en compte pour la ventilation composé/enfants
    # — associées au champ _ids correspondant, seul nom que le front connaît (voir
    # Course.underventilated_resource_ids et _RESOURCE_FIELD_BY_RELATION un peu plus bas, qui
    # sert un usage différent — cascade parent/enfant — mais couvre les 7 mêmes relations).
    _VENTILATION_RELATIONS = (
        ('teachers', 'teacher_ids'),
        ('non_teaching_staffs', 'non_teaching_staff_ids'),
        ('divisions', 'division_ids'),
        ('groups', 'group_ids'),
        ('materials', 'material_ids'),
        ('class_parts', 'class_part_ids'),
    )
    # classroom_requirements n'est PAS dans ce tuple : c'est la seule relation de ressources
    # quantité-consciente (une même salle/groupe peut être nécessaire plusieurs fois), la
    # comparaison générique par différence d'ensembles d'ids serait incorrecte pour elle. Voir
    # CourseClassroomRequirement._cascade_decrement_parent_group_line pour son propre mécanisme
    # de cascade/ventilation (plan salles §1.5). L'affichage rouge de la carte cours pour les
    # salles reste à câbler séparément (plan salles, risque #7) — pas encore fait ici.

    def _missing_resource_ids_by_type(self, children_list) -> dict:
        """
        Pour chaque type de ressource (hors matière), IDs présents sur ce cours composé mais
        absents de TOUS les cours enfants de la liste — uniquement les types en défaut.
        """
        missing = {}
        for relation, field in self._VENTILATION_RELATIONS:
            parent_ids = {x.id for x in getattr(self, relation)}
            if not parent_ids:
                continue
            child_ids: set[int] = set()
            for child in children_list:
                child_ids.update(x.id for x in getattr(child, relation))
            gap = parent_ids - child_ids
            if gap:
                missing[field] = sorted(gap)
        return missing

    def resources_fully_ventilated_list(self, children_list) -> bool:
        """Vérifie si toutes les ressources du cours composé sont attribuées à au moins un cours enfant de la liste."""
        if not self.is_composed:
            return True
        return not self._missing_resource_ids_by_type(children_list)

    def resources_fully_ventilated(self, exclude_child_id=None) -> bool:
        """Vérifie si toutes les ressources du cours composé sont attribuées à au moins un cours enfant."""
        children = [c for c in self.children if c.id != exclude_child_id]
        return self.resources_fully_ventilated_list(children)

    def recompute_status(self, exclude_child_id=None) -> str:
        """Calcule et met à jour le statut et l'état de décomposition du cours en base."""
        from sqlalchemy.orm import object_session
        db = object_session(self)
        
        # Autoriser la mise à jour interne de l'instance
        self._via_crud_mixin_update = True
        
        # 1. Statut de planification de base (status) : basé uniquement sur timeslot_id
        if not self.timeslot_id:
            self.status = CourseStatus.UNPLACED
        else:
            self.status = CourseStatus.PLACED

        # 2. Statut de décomposition (decomposition_status) : pour les cours composés ; et « Non
        # décomposé » pour un cours simple de premier niveau à plusieurs professeurs non déclaré en
        # co-enseignement — le « cours complexe non précisé » d'EDT (D7,
        # proposition_decomposition_cours.md), signalé comme les cours composés partiels.
        if not self.is_composed:
            needs = not self.parent_id and len(self.teachers or []) > 1 and not self.is_co_teaching
            self.decomposition_status = CourseDecompositionStatus.UNVENTILATED if needs else None
            self.underventilated_resource_ids = None
        else:
            # Récupérer les enfants par requête directe (pas via self.children) ET les nouveaux
            # objets pas encore flushés. self.children est une collection ORM back_populates :
            # une fois chargée, elle reste en mémoire telle quelle pour le reste de la session,
            # y compris après la suppression d'un frère faite "de l'autre côté" par une requête
            # directe (voir Course.rpc_save_composition, qui boucle sur plusieurs child.delete()
            # d'affilée) — un accès ultérieur à un enfant déjà supprimé-et-flushé dans cette même
            # collection lève "Instance has been deleted". Une requête fraîche évite ce piège.
            children = set()
            if db:
                children.update(db.query(Course).filter(Course.parent_id == self.id).all())
                for obj in db.new:
                    if isinstance(obj, Course) and obj.parent_id is not None and obj.parent_id == self.id:
                        children.add(obj)
                for obj in db.deleted:
                    if isinstance(obj, Course) and obj in children:
                        children.remove(obj)
            elif self.children:
                children.update(self.children)
            
            # Appliquer l'exclusion si demandée
            if exclude_child_id:
                children = {c for c in children if c.id != exclude_child_id}
                
            if not children:
                self.decomposition_status = CourseDecompositionStatus.UNVENTILATED
                self.underventilated_resource_ids = None
            else:
                # 4. Calcul de la ventilation — uniquement l'affectation des ressources du
                # parent aux enfants, indépendamment de leur état de placement sur la grille
                # (status). Un cours composé peut donc être FULLY_VENTILATED avec des enfants
                # encore UNPLACED : ce sont deux diagnostics distincts (répartition structurelle
                # vs. planification), volontairement découplés.
                missing = self._missing_resource_ids_by_type(children)
                self.decomposition_status = CourseDecompositionStatus.PARTIALLY_VENTILATED if missing else CourseDecompositionStatus.FULLY_VENTILATED
                self.underventilated_resource_ids = missing or None

        # Si c'est un enfant, recalculer le statut de son parent
        if self.parent_id and db:
            parent = db.get(self.__class__, self.parent_id)
            if parent:
                parent._via_crud_mixin_update = True
                parent.recompute_status()
                
        return self.status

    @constrains()
    def validate_periods_coherence(self, db):
        if not self.period_type_id:
            if self.periods:
                raise ValueError(_("Un cours annuel (sans type de période défini) ne peut pas être associé à des périodes."))
        else:
            for period in self.periods:
                if period.period_type_id != self.period_type_id:
                    raise ValueError(
                        _("La période '{name}' (type {period_type_id}) ne correspond pas au type de période '{period_type_id2}' du cours.", name=period.name, period_type_id=period.period_type_id, period_type_id2=self.period_type_id)
                    )

    # is_in_sts_scope et is_exported_to_sts (périmètre et verdict de la remontée STS) : ajoutés par
    # le module timetable_french.

    @constrains('week_type', 'period_ids', 'period_type_id', 'alternation_id')
    def _sync_alternation(self, db):
        """
        Alternance du cours, CALCULÉE ET STOCKÉE (§15.F) : elle découle du couple
        (`week_type`, périodes) et n'est jamais saisie.

        `week_type` vaut ici A, B, W ou **Q** — quinzaine dont le côté n'est pas encore tranché
        (voir CourseWeekType). Un cours en Q n'a pas d'alternance : il n'existe pas de calendrier
        « une semaine sur deux, on ne sait pas laquelle ». L'alternance apparaîtra d'elle-même
        quand la résolution automatique aura fixé A ou B, cette contrainte étant réévaluée à
        chaque écriture de `week_type`.

        `alternation_id` figure exprès parmi les champs déclencheurs : écrire ce champ directement
        ne le fixe pas, cela relance le calcul qui l'écrase. C'est ce qui rend un cours en Q
        **impossible à rattacher** à une alternance, y compris par l'API générique, sans avoir à
        lever une erreur sur un champ que personne n'est censé saisir.

        Le solveur ne lit jamais ce champ ; il travaille sur `week_type`. C'est bien l'inverse :
        c'est la sortie du solveur qui alimente l'alternance, jamais l'alternance qui contraint
        le solveur.
        """
        from backend.app.modules.timetable_base.models.alternation import Alternation

        week_type = self.week_type.value if hasattr(self.week_type, 'value') else self.week_type
        if week_type == CourseWeekType.Q.value:
            self.alternation_id = None
            return
        self.alternation_id = Alternation.search_or_create(
            db, week_type, [p.id for p in self.periods]
        ).id

    @onchange('children_ids')
    @constrains('children_ids')
    def _compute_is_composed(self, db=None):
        """Marque automatiquement le cours comme composé s'il a des cours enfants — indépendamment
        des ressources qui lui sont liées (nombre de profs ou autre) : un cours multi-ressource
        n'est pas nécessairement composé, et un cours composé ne l'est jamais par ses ressources."""
        self.is_composed = bool(getattr(self, 'children', None))

    @constrains('week_type', 'parent_id')
    def _sync_parent_week_type(self, db, exclude_child_id=None):
        """Si un enfant change d'alternance ou est supprimé, on recalcule celle de son parent."""
        if not self.parent_id:
            return

        parent = db.get(self.__class__, self.parent_id)
        if not parent:
            return

        # Requête directe plutôt que parent.children (voir recompute_status ci-dessus, même piège
        # de collection ORM obsolète après une suppression faite "de l'autre côté").
        children = [c for c in db.query(self.__class__).filter(self.__class__.parent_id == parent.id).all() if c.id != exclude_child_id]
        if not children:
            return
            
        types = {c.week_type.value for c in children if c.week_type}

        # Un vrai conflit A/B (au moins un enfant W, ou à la fois un enfant A et un enfant B)
        # remonte en W. Sinon, si tous les enfants partagent exactement A ou exactement B, le
        # parent prend cette valeur. Dans tous les autres cas — tous Q, ou un mélange de A+Q,
        # ou un mélange de B+Q — le parent est Q : le solveur pourra alors lui affecter A ou B,
        # et cette lettre sera reportée à tous les enfants (y compris ceux déjà résolus dans
        # l'autre sens) à l'issue de la résolution.
        if "W" in types or ("A" in types and "B" in types):
            parent.week_type = CourseWeekType.W
        elif types == {"A"}:
            parent.week_type = CourseWeekType.A
        elif types == {"B"}:
            parent.week_type = CourseWeekType.B
        else:
            parent.week_type = CourseWeekType.Q
        db.add(parent)

    @constrains('duration_minutes')
    def validate_duration_multiple(self, db):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.duration_minutes, "La durée du cours")

    @constrains('duration_minutes', 'parent_id', 'timeslot_id')
    def validate_child_constraints(self, db):
        """Vérifie qu'un cours enfant respecte les limites de temps, de ressources et de profondeur."""
        for child in self.children:
            child.validate_child_constraints(db)
            
        if not self.parent:
            return

        # 0. Contrainte de profondeur (2 niveaux max)
        if self.parent.parent_id is not None:
            raise ValueError(_("Un cours ne peut pas avoir comme parent un cours qui est lui-même enfant (2 niveaux maximum)."))
        if self.children:
            raise ValueError(_("Un cours complexe (ayant déjà des enfants) ne peut pas devenir l'enfant d'un autre cours."))

        # 1. Contraintes temporelles
        # Si le cours a un parent, son créneau effectif est déterminé par le créneau du parent et l'offset
        # (évite les conflits transitoires lors de la propagation du parent vers l'enfant).
        effective_ts = self.timeslot
        if self.parent and self.parent.timeslot:
            from backend.app.modules.timetable_base.models.timeslot import Timeslot
            ts_id = self.parent.timeslot.get_offset_timeslot(db, self.parent_timeslot_offset)
            effective_ts = db.get(Timeslot, ts_id) if ts_id else None

        if effective_ts and self.parent and self.parent.timeslot:
            # Même jour obligatoire
            if effective_ts.day_of_week != self.parent.timeslot.day_of_week:
                raise ValueError(_("Le cours enfant doit être le même jour que son parent."))
            
            # Heure de début
            if effective_ts.minutes_from_midnight < self.parent.timeslot.minutes_from_midnight:
                raise ValueError(_("Le début d'un cours enfant ne peut pas être antérieur au début du cours parent."))
            
            # Heure de fin
            child_end = effective_ts.minutes_from_midnight + self.duration_minutes
            parent_end = self.parent.timeslot.minutes_from_midnight + self.parent.duration_minutes
            if child_end > parent_end:
                raise ValueError(_("La fin d'un cours enfant ne peut pas être ultérieure à la fin du cours parent."))

        # La contrainte de confinement (l'enfant ne peut pas avoir une ressource absente du
        # parent) n'est plus une rejection : elle est maintenue automatiquement par la cascade
        # ressources enfant -> parent, voir Course._cascade_resources_to_parent.

    @constrains('parent_id', 'subject_id')
    def validate_child_requires_subject(self, db):
        """Un cours qui a un parent doit obligatoirement avoir sa propre matière — contrairement
        au parent lui-même, qui peut rester sans matière propre (ex: "Pôle Sciences")."""
        if self.parent_id is not None and self.subject_id is None:
            raise ValueError(_("Un cours enfant doit obligatoirement avoir une matière."))

    @constrains('teacher_ids', 'non_teaching_staff_ids', 'classroom_requirement_ids', 'division_ids', 'group_ids', 'material_ids', 'class_part_ids')
    def validate_has_at_least_one_resource(self, db):
        """
        Un cours doit toujours conserver au moins une ressource, tous types confondus (profs,
        personnel, salles, classes, groupes, matériel, parties de classe) — ne se déclenche que
        si l'appelant touche explicitement l'un de ces champs (voir @constrains), donc sans
        effet rétroactif sur un cours existant modifié sans toucher à ses ressources, ni sur une
        création qui ne fixe aucun de ces champs (cours "coquille" avant première affectation).
        """
        total = sum(len(getattr(self, rel)) for rel in self._RESOURCE_RELATIONS) + len(self.classroom_requirements)
        # Un élève détaché est une ressource du cours comme les autres (séance d'ergothérapie sans
        # enseignant, avec un seul élève détaché : valide).
        total += sum(1 for line in self.student_adjustments if getattr(line.mode, "value", line.mode) == "DETACHED")
        if total == 0:
            raise ValueError(_("Impossible de retirer la dernière ressource d'un cours : au moins un professeur, personnel non enseignant, salle, classe, groupe, matériel ou partie de classe doit rester."))

    @constrains('subject_id', 'teacher_ids', 'division_ids', 'group_ids', 'class_part_ids', 'is_composed', 'has_custom_name')
    def compute_name(self, db):
        """Met à jour dynamiquement le nom du cours en fonction de ses attributs clés — sauf s'il a
        été saisi (has_custom_name, voir _resolve_name_vals). `has_custom_name` figure parmi les
        déclencheurs : effacer un nom saisi fait revenir aussitôt le nom calculé."""
        if self.has_custom_name:
            return
        self.name = self._default_name(db)

    @constrains('subject_id', 'parent_id')
    def _sync_parent_name(self, db):
        """Le nom calculé d'un cours composé sans matière liste les matières de ses enfants (voir
        _default_name) : un enfant qui le rejoint ou change de matière le fait recalculer, sauf
        nom saisi. Même patron que _sync_parent_week_type."""
        if not self.parent_id:
            return
        parent = db.get(self.__class__, self.parent_id)
        # Seul le nom d'un cours composé SANS matière dépend de ses enfants.
        if parent is None or parent.has_custom_name or parent.subject_id is not None or not parent.is_composed:
            return
        new_name = parent._default_name(db)
        # Par update() (une écriture directe du parent est refusée, voir base.py), et seulement si
        # le nom change.
        if new_name != parent.name:
            parent.update(db, {"name": new_name})

    def _resolve_name_vals(self, vals: dict) -> dict:
        """
        Écriture de `name` : la fiche envoie tous ses champs à chaque enregistrement, un nom n'est
        donc « saisi » que s'il diffère du nom enregistré. Renvoyé tel quel, il est ignoré (sans
        quoi changer un professeur figerait l'ancien nom) ; effacé, ou égal au nom calculé, il
        redevient calculé ; autre chose, il est saisi et n'est plus recalculé (has_custom_name).
        """
        if "name" not in vals or "has_custom_name" in vals:
            return vals
        from sqlalchemy.orm import object_session
        vals = dict(vals)
        new_name = (vals["name"] or "").strip()
        if new_name == (self.name or ""):
            vals.pop("name")
        elif not new_name or new_name == self._default_name(object_session(self)):
            vals["name"] = new_name or None
            vals["has_custom_name"] = False
        else:
            vals["name"] = new_name
            vals["has_custom_name"] = True
        return vals

    @property
    def display_name(self) -> str:
        """
        Nom affiché du cours (listes, sélecteurs, colonnes « Cours ») : son nom enregistré, ou à
        défaut le nom que compute_name lui aurait donné. Sans ce repli, un cours sans nom — un
        cours enfant créé sans toucher à ses ressources, ou inséré directement en base comme dans
        les données de démonstration — s'affichait par son seul numéro (repli de Base.display_name).
        """
        return self.name or self._default_name()

    def _children_for_name(self, db=None) -> list:
        """Enfants du cours, par ordre de création. Requête directe quand une session est fournie :
        la collection `children` peut être obsolète pendant une écriture (voir recompute_status)."""
        if db is not None and self.id is not None:
            return db.query(self.__class__).filter(self.__class__.parent_id == self.id).order_by(self.__class__.id).all()
        return sorted(getattr(self, 'children', None) or [], key=lambda c: c.id or 0)

    @staticmethod
    def _subject_name(course, db=None) -> Optional[str]:
        """Nom de la matière d'un cours, lu par son identifiant quand une session est fournie : la
        relation `subject_relation` n'est pas encore rafraîchie pendant l'écriture de `subject_id`."""
        if db is not None and course.subject_id is not None:
            from backend.app.modules.base_school.models.subject import Subject
            subject = db.get(Subject, course.subject_id)
            return subject.name if subject else None
        subject = getattr(course, 'subject_relation', None)
        return subject.name if subject else None

    @classmethod
    def _truncate_name(cls, name: str) -> str:
        """Le nom tient dans sa colonne (String(100)) : au-delà, coupé et terminé par « … »."""
        limit = string_length(cls.__table__.c.name)
        return name if len(name) <= limit else name[:limit - 1] + "…"

    def _default_name(self, db=None) -> str:
        """
        Nom construit à partir des attributs clés du cours : « Matière - Classes, Groupes -
        Professeurs » (« Composé : Matière » pour un cours composé). Calculé sans écrire : sert à
        compute_name (qui l'enregistre) et au repli de display_name.
        """
        # 1. Base : La matière
        parts = []
        subject_relation = getattr(self, 'subject_relation', None)
        if subject_relation:
            parts.append(subject_relation.name)
        elif getattr(self, 'subject_id', None) and db is not None:
            from backend.app.modules.base_school.models.subject import Subject
            subj = db.get(Subject, self.subject_id)
            if subj:
                parts.append(subj.name)
                
        if not parts and self.is_composed:
            # Pôle sans matière propre : les matières de ses enfants, puis ses classes et groupes
            # (« Composé : Français / Histoire-géographie - 2D1 »), au lieu de « Composé : Cours »
            # pour tous les pôles.
            subjects = list(dict.fromkeys(
                name for name in (self._subject_name(child, db) for child in self._children_for_name(db)) if name
            ))
            audiences = [d.name for d in (self.divisions or [])] + [g.name for g in (self.groups or [])]
            label = " / ".join(subjects) or "Cours"
            if audiences:
                label = f"{label} - {', '.join(audiences)}"
            return self._truncate_name(f"Composé : {label}")

        if not parts:
            parts.append("Cours")
            
        if self.is_composed:
            return f"Composé : {' - '.join(parts)}"
            
        # 2. Audience : Divisions et Groupes
        audiences = []
        if getattr(self, 'divisions', None):
            audiences.extend([d.name for d in self.divisions if hasattr(d, 'name')])
        if getattr(self, 'groups', None):
            audiences.extend([g.name for g in self.groups if hasattr(g, 'name')])
            
        if audiences:
            parts.append(", ".join(audiences))
            
        # 3. Intervenants : Professeurs
        profs = []
        if getattr(self, 'teachers', None):
            profs.extend([t.last_name for t in self.teachers if hasattr(t, 'last_name')])
            
        if profs:
            parts.append(", ".join(profs))
            
        return " - ".join(parts)

    def transform_to_simple_courses(self, db):
        """Transforme ce cours complexe en N cours simples en libérant ses enfants et en se
        supprimant. Sur un cours placé (D5, proposition_decomposition_cours.md P6), chaque séance
        garde son créneau et sa semaine : elle est d'abord retirée de la grille (tant que le cours
        existe, il réserve les mêmes ressources), le cours supprimé, puis la séance replacée, avec le
        contrôle de conflit habituel (un conflit refuse tout)."""
        if not self.is_composed:
            raise ValueError(_("Ce cours n'est pas composé."))

        children = list(self.children)
        placements = {child.id: (child.timeslot_id, child.week_type) for child in children}
        for child in children:
            child.update(db, {'parent_id': None, 'timeslot_id': None} if child.timeslot_id is not None else {'parent_id': None})

        self.delete(db)

        for child in children:
            timeslot_id, week_type = placements[child.id]
            if timeslot_id is not None:
                child.update(db, {'timeslot_id': timeslot_id, 'week_type': getattr(week_type, 'value', week_type)})

    @classmethod
    def group_into_complex_course(cls, db, course_ids: list[int]):
        """Regroupe plusieurs cours simples non placés en un seul cours complexe parent."""
        courses = db.query(cls).filter(cls.id.in_(course_ids)).order_by(cls.id).all()
        if len(courses) < 2:
            raise ValueError(_("Il faut sélectionner au moins 2 cours pour les regrouper."))

        # Tous les contrôles AVANT de créer le parent : aucun cours composé orphelin si l'un échoue.
        for c in courses:
            if c.parent_id is not None:
                raise ValueError(_("Le cours « {name} » est déjà l'enfant d'un cours composé.", name=c.display_name))
            if c.is_composed:
                raise ValueError(_("Le cours « {name} » est déjà un cours composé : dissociez-le d'abord.", name=c.display_name))
            if c.timeslot_id is not None:
                raise ValueError(_("Le cours « {name} » est placé sur la grille : dépositionnez-le avant de le regrouper.", name=c.display_name))
            if c.subject_id is None:
                raise ValueError(_("Le cours « {name} » n'a pas de matière : un cours enfant doit en avoir une.", name=c.display_name))
        if len({c.school_id for c in courses}) > 1:
            raise ValueError(_("Les cours à regrouper doivent appartenir au même établissement."))

        first_course = courses[0]
        # Matière du parent : celle des enfants s'ils la partagent, sinon aucune (un pôle de
        # plusieurs matières, ex. « Pôle Sciences » : seul un parent peut rester sans matière).
        subject_ids = {c.subject_id for c in courses}
        parent_subject_id = first_course.subject_id if len(subject_ids) == 1 else None

        # Calcul de l'union de toutes les ressources des enfants
        def union_ids(attr):
            seen = set()
            result = []
            for c in courses:
                for item in getattr(c, attr):
                    if item.id not in seen:
                        seen.add(item.id)
                        result.append(item.id)
            return result

        # Cas particulier : classroom_requirements porte une quantity (voir
        # course_classroom_requirement.py), pas une simple présence — on prend le MAX de quantity
        # par classroom_id plutôt qu'une simple union d'ids.
        def union_classroom_requirements():
            by_classroom_id = {}
            for c in courses:
                for req in c.classroom_requirements:
                    by_classroom_id[req.classroom_id] = max(by_classroom_id.get(req.classroom_id, 0), req.quantity)
            return [{"classroom_id": cid, "quantity": qty} for cid, qty in by_classroom_id.items()]

        # Création du cours parent via CRUDMixin.create() pour passer par tous les hooks
        parent = cls.create(db, {
            'is_composed': True,
            'subject_id': parent_subject_id,
            'school_id': first_course.school_id,
            'duration_minutes': max(c.duration_minutes for c in courses),
            'week_type': first_course.week_type,
            'teacher_ids': union_ids('teachers'),
            'non_teaching_staff_ids': union_ids('non_teaching_staffs'),
            'classroom_requirement_ids': union_classroom_requirements(),
            'division_ids': union_ids('divisions'),
            'group_ids': union_ids('groups'),
            'material_ids': union_ids('materials'),
            'class_part_ids': union_ids('class_parts'),
        })

        # Rattachement des enfants au parent via update() pour passer par les hooks
        for c in courses:
            c.update(db, {'parent_id': parent.id})

        return parent

    @classmethod
    @requires_access("write")
    def group_courses_bulk(cls, db: Session, ids: list[int]) -> dict:
        """Action groupée « Regrouper en un cours composé » (voir __actions__) : les cours
        sélectionnés deviennent les enfants d'un nouveau cours composé (group_into_complex_course).
        Paramètre `ids` : nom générique des actions `bulk_api` (voir Service.align_bulk)."""
        parent = cls.group_into_complex_course(db, ids)
        return {"parent_id": parent.id, "children_count": len(ids)}

    @classmethod
    @requires_access("write")
    def ungroup_courses_bulk(cls, db: Session, ids: list[int]) -> dict:
        """Action groupée « Dissocier les cours composés » (voir __actions__) : chaque cours composé
        de la sélection rend ses enfants indépendants puis disparaît (transform_to_simple_courses).
        Les cours simples de la sélection (par exemple des enfants cochés dans la vue arbre) sont
        ignorés ; tous les contrôles passent avant la première dissociation."""
        composed = [c for c in db.query(cls).filter(cls.id.in_(ids)).order_by(cls.id).all() if c.is_composed]
        if not composed:
            raise ValueError(_("La sélection ne contient aucun cours composé à dissocier."))
        # Un cours placé se dissocie aussi (D5) : ses séances gardent leur créneau
        # (transform_to_simple_courses).
        children_count = 0
        for course in composed:
            children_count += len(course.children)
            course.transform_to_simple_courses(db)
        return {"ungrouped_count": len(composed), "children_count": children_count}



    @constrains('is_pinned', 'timeslot_id')
    def validate_pinned_requires_timeslot(self, db):
        """
        Un cours épinglé (is_pinned=True) doit être placé (timeslot_id renseigné) : sinon, rien
        de concret n'est protégé, et — combiné à la garde de validate_placement_conflicts qui
        interdit timeslot_id + week_type=Q — cette règle garantit qu'un cours épinglé n'est
        jamais Q (voir attribution_week_type_auto.md). Couvre aussi bien le fait d'épingler un
        cours non placé que de retirer le créneau d'un cours qui reste épinglé.
        """
        if self.is_pinned and self.timeslot_id is None:
            raise ValueError(_("Impossible d'épingler un cours qui n'est pas placé sur un créneau."))

    @constrains('timeslot_id', 'duration_minutes', 'week_type', 'period_id', 'parent_id', 'teacher_ids', 'classroom_requirement_ids', 'division_ids', 'class_part_ids', 'group_ids', 'non_teaching_staff_ids', 'forbid_break_overlap')
    def validate_placement_conflicts(self, db):
        target_ts_id = self.timeslot_id
        if target_ts_id is None:
            return

        # Un cours en semaine Q (quinzaine à déterminer) ne peut jamais être placé sur la grille
        # — l'utilisateur (placement manuel) ou l'algorithme (placement automatique) doit d'abord
        # avoir choisi A ou B (voir attribution_week_type_auto.md). Garantie structurelle : ce
        # @constrains se déclenche sur tout create()/update() touchant timeslot_id OU week_type,
        # donc couvre aussi bien "placer un cours déjà Q" que "repasser en Q un cours déjà placé".
        if self.week_type == CourseWeekType.Q:
            raise ValueError(_("Impossible de placer un cours dont la semaine (A ou B) n'a pas encore été déterminée (quinzaine Q)."))

        from backend.app.modules.timetable_base.models.timeslot import Timeslot

        target_ts = db.query(Timeslot).filter(Timeslot.id == target_ts_id).first()
        if not target_ts:
            raise ValueError(_("Créneau invalide"))

        target_start = target_ts.minutes_from_midnight
        target_end = target_start + self.duration_minutes

        # Vérification du débordement en fin de journée — lue directement sur la grille
        # (GridDaySettings, source d'autorité de l'heure de fermeture) plutôt que re-dérivée du
        # MAX des Timeslot déjà existants pour ce jour (qui manquerait la vérification si aucun
        # créneau n'était encore posé ce jour-là).
        from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
        day_settings = db.query(GridDaySettings).filter(GridDaySettings.day_of_week == target_ts.day_of_week).first()
        if day_settings and day_settings.hour_day_end_minutes_after_midnight is not None:
            if target_end > day_settings.hour_day_end_minutes_after_midnight:
                raise ValueError(_("Le cours déborde de la grille horaire de la journée."))

        # Option "Ne pas chevaucher les récréations" : la récréation n'est stockée qu'avec une
        # minute de début (pas de durée en base, voir SystemSetting), donc le chevauchement
        # interdit est le fait de contenir strictement cet instant (bornes strictes : un cours qui
        # démarre ou finit pile sur cette minute est autorisé).
        if self.forbid_break_overlap:
            from backend.app.core.models.system_setting import SystemSetting
            from backend.app.modules.timetable_base.models.system_settings import SystemSettingKey
            for key, label in (
                (SystemSettingKey.HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT, "récréation du matin"),
                (SystemSettingKey.HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT, "récréation de l'après-midi"),
            ):
                raw = SystemSetting.get_system_setting_value(db, key.value)
                if raw and raw.isdigit():
                    break_minutes = int(raw)
                    if target_start < break_minutes < target_end:
                        raise ValueError(_("Le cours chevauche la {label} (option « Ne pas chevaucher les récréations » activée).", label=label))

        get_conflict_query = self._conflict_query_builder(db, target_ts, target_start, target_end)
        message, conflicts = self._resource_conflicts(db, get_conflict_query)
        if conflicts:
            raise PlacementConflictError(message, conflicts, course=self)

    def _resource_conflicts(self, db, get_conflict_query):
        """
        TOUS les cours qui empêchent ce placement (chevauchement strict d'une ressource), et non le
        premier trouvé : la grille les liste dans sa fenêtre de conflit et propose de les retirer
        (spec.md, « Déposer un cours sur un créneau occupé »). Rend `(message, conflits)` : le
        message du premier type de ressource en conflit, dans l'ordre historique des contrôles
        (enseignant, personnel, salle, division, partie de classe, élève détaché), et une entrée par
        cours gênant avec les ressources partagées.
        """
        from backend.app.modules.base_school.models.division import Division
        from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
        from backend.app.modules.base_school.models.teacher import Teacher
        from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement

        conflicts: dict = {}
        messages: list = []

        def collect(kind: str, message: str, resource_filter, shared_of, names: dict):
            add_conflicts(kind, message, get_conflict_query(resource_filter).all(), shared_of, names)

        def add_conflicts(kind: str, message: str, found: list, shared_of, names: dict):
            if not found:
                return
            messages.append(message)
            for other in found:
                entry = conflicts.setdefault(other.id, {
                    "course_id": other.id,
                    "name": other.display_name,
                    "pinned": bool(other.is_pinned),
                    "timeslot_id": other.timeslot_id,
                    "week_type": getattr(other.week_type, "value", other.week_type),
                    "duration_minutes": other.duration_minutes,
                    "resources": [],
                })
                for resource_id in sorted(shared_of(other) & set(names)):
                    entry["resources"].append({"type": kind, "id": resource_id, "name": names[resource_id]})

        teachers = {t.id: t.display_name for t in self.teachers}
        if teachers:
            collect("teacher", _("Conflit : L'enseignant est déjà occupé sur ce créneau (chevauchement)"),
                    Course.teachers.any(Teacher.id.in_(list(teachers))), lambda c: {t.id for t in c.teachers}, teachers)

        staffs = {s.id: s.display_name for s in self.non_teaching_staffs}
        if staffs:
            collect("non_teaching_staff", _("Conflit : Le membre du personnel est déjà occupé sur ce créneau (chevauchement)"),
                    Course.non_teaching_staffs.any(NonTeachingStaff.id.in_(list(staffs))), lambda c: {s.id for s in c.non_teaching_staffs}, staffs)

        # Uniquement les exigences sur salle-feuille précise (pas d'enfant dans l'arbre) : une
        # exigence de groupe n'a pas d'équivalent « conflit immédiat » à la saisie manuelle, sa
        # faisabilité relève du solveur (COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT), pas de ce contrôle.
        rooms = {r.classroom_id: r.classroom.display_name for r in self.classroom_requirements if not r.classroom.children_classrooms}
        if rooms:
            collect("classroom", _("Conflit : La salle est déjà occupée sur ce créneau (chevauchement)"),
                    Course.classroom_requirements.any(CourseClassroomRequirement.classroom_id.in_(list(rooms))),
                    lambda c: {r.classroom_id for r in c.classroom_requirements}, rooms)

        divisions = {d.id: d.display_name for d in self.divisions}
        if divisions:
            collect("division", _("Conflit : La division est déjà occupée sur ce créneau (chevauchement)"),
                    Course.divisions.any(Division.id.in_(list(divisions))), lambda c: {d.id for d in c.divisions}, divisions)

        self._collect_class_part_conflicts(db, get_conflict_query, add_conflicts)
        self._collect_detached_student_conflicts(db, get_conflict_query, conflicts, messages)
        return (messages[0] if messages else None), list(conflicts.values())

    def _student_class_part_ids(self) -> set:
        """
        Parties de classe dont ce cours occupe les élèves — même calcul que le moteur
        (timetable_solver/models/course_placement_common.py) : ses parties directes, celles de ses
        groupes, et toutes les parties de ses classes pour un cours de classe entière.
        """
        ids = {cp.id for cp in self.class_parts}
        for group in self.groups:
            ids.update(cp.id for cp in group.class_parts)
        for division in self.divisions:
            for partition in division.partitions:
                ids.update(cp.id for cp in partition.class_parts)
        return ids

    def _collect_class_part_conflicts(self, db, get_conflict_query, add_conflicts) -> None:
        """
        Conflits côté élèves au-delà de la classe directe (spec.md BR-001, « Contrôle immédiat au
        placement à la main ») : un cours qui chevauche et occupe une partie de classe en commun
        (« Conflit de partie de classe » du moteur), ou une partie liée à l'une des nôtres par un
        `ClassPartLink` (« Conflit entre groupes d'élèves »). Un cours de groupe n'a pas de classe
        directe : sans ce contrôle, il échappait au contrôle « division ». Une paire qui partage
        déjà une classe directe relève du conflit de classe et n'est pas signalée deux fois, comme
        dans le moteur.
        """
        from sqlalchemy import or_, select

        from backend.app.modules.base_school.models.division import Division
        from backend.app.modules.base_school.models.group import ClassPart, ClassPartLink, Group

        own_parts = self._student_class_part_ids()
        if not own_parts:
            return

        # Parties des autres cours liées aux nôtres (le lien n'a pas de sens : a-b vaut b-a).
        links = db.execute(select(ClassPartLink).filter(or_(
            ClassPartLink.class_part_a_id.in_(own_parts), ClassPartLink.class_part_b_id.in_(own_parts),
        ))).scalars().all()
        linked_parts: set = set()
        for link in links:
            if link.class_part_a_id in own_parts:
                linked_parts.add(link.class_part_b_id)
            if link.class_part_b_id in own_parts:
                linked_parts.add(link.class_part_a_id)

        watched = own_parts | linked_parts
        parts = db.execute(select(ClassPart).filter(ClassPart.id.in_(watched))).scalars().all()
        names = {cp.id: cp.display_name for cp in parts}
        watched_divisions = {cp.division_id for cp in parts if cp.division_id}
        resource_filters = [
            Course.class_parts.any(ClassPart.id.in_(watched)),
            Course.groups.any(Group.class_parts.any(ClassPart.id.in_(watched))),
        ]
        if watched_divisions:
            resource_filters.append(Course.divisions.any(Division.id.in_(watched_divisions)))

        own_divisions = {d.id for d in self.divisions}
        other_parts_of: dict = {}
        shared: list = []
        linked: list = []
        for other in get_conflict_query(or_(*resource_filters)).all():
            if own_divisions & {d.id for d in other.divisions}:
                continue
            other_parts = other._student_class_part_ids()
            other_parts_of[other.id] = other_parts
            if own_parts & other_parts:
                shared.append(other)
            elif linked_parts & other_parts:
                linked.append(other)

        add_conflicts("class_part", _("Conflit : Des élèves de ce cours ont déjà cours sur ce créneau (partie de classe commune)"),
                      shared, lambda c: own_parts & other_parts_of[c.id], names)
        add_conflicts("class_part", _("Conflit : Des élèves de ce cours peuvent déjà avoir cours sur ce créneau (parties de classe liées)"),
                      linked, lambda c: linked_parts & other_parts_of[c.id], names)

    def _conflict_query_builder(self, db, target_ts, target_start: int, target_end: int):
        """
        Requête des cours qui chevauchent CE cours placé sur `target_ts` (BR-001 : même jour,
        heures qui se recouvrent, hiérarchie, alternance, périodes), à restreindre par un filtre
        de ressource. Partagée entre validate_placement_conflicts et le contrôle des élèves
        détachés (_collect_detached_student_conflicts) : une seule définition du chevauchement.
        """
        from backend.app.modules.timetable_base.models.timeslot import Timeslot

        target_week_type = getattr(self, 'week_type', 'W')

        
        def get_conflict_query(resource_filter):
            query = db.query(Course).join(Timeslot).filter(
                Course.id != self.id,
                resource_filter,
                Timeslot.day_of_week == target_ts.day_of_week,
                Timeslot.minutes_from_midnight < target_end,
                target_start < (Timeslot.minutes_from_midnight + Course.duration_minutes)
            )
            
            # BR-001: Règle Globale d'Exclusivité des Ressources
            
            # Règle 1 : Orthogonalité Structurelle (Inclusion)
            from sqlalchemy import or_
            target_parent_id = getattr(self, 'parent_id', None)
            if target_parent_id:
                query = query.filter(
                    Course.id != target_parent_id,
                    or_(Course.parent_id == None, Course.parent_id != target_parent_id)
                )
            else:
                query = query.filter(
                    or_(Course.parent_id == None, Course.parent_id != self.id)
                )
                
            # Règle 2 : Orthogonalité Hebdomadaire (Alternance)
            if target_week_type == 'A':
                query = query.filter(Course.week_type.in_(['A', 'W']))
            elif target_week_type == 'B':
                query = query.filter(Course.week_type.in_(['B', 'W']))
                
            # Règle 3 : Orthogonalité Périodique, appréciée sur les DATES des périodes (même règle
            # que les masques des moteurs, timetable_solver/models/period_masks.py). Un cours
            # sans période est annuel et coexiste avec tout. Comparer les identifiants ou les
            # types ne suffit pas : les semestres 1 de deux établissements d'une cité scolaire
            # sont deux périodes du même type aux mêmes dates, et un cours du trimestre 3 ne
            # coexiste jamais avec un cours du semestre 1 bien que leurs types diffèrent.
            if self.periods:
                from sqlalchemy import and_

                from backend.app.modules.base_school.models.period import Period
                query = query.filter(
                    or_(
                        ~Course.periods.any(),
                        Course.periods.any(or_(*(
                            and_(Period.start_date <= p.end_date, Period.end_date >= p.start_date)
                            for p in self.periods
                        )))
                    )
                )

            return query
        return get_conflict_query

    def placed_conflict_query(self, db):
        """_conflict_query_builder pour la position actuelle du cours ; None s'il n'est pas placé."""
        from backend.app.modules.timetable_base.models.timeslot import Timeslot

        if self.timeslot_id is None or getattr(self.week_type, "value", self.week_type) == "Q":
            return None
        target_ts = db.query(Timeslot).filter(Timeslot.id == self.timeslot_id).first()
        if target_ts is None:
            return None
        start = target_ts.minutes_from_midnight
        return self._conflict_query_builder(db, target_ts, start, start + self.duration_minutes)

    def _collect_detached_student_conflicts(self, db, get_conflict_query, conflicts: dict, messages: list) -> None:
        """
        Un élève détaché est une ressource comme une autre (spec.md, « Élèves détachés ») : il ne
        peut pas être dans deux cours qui se chevauchent, pendant les jours où ses deux lignes sont
        actives. Les cours de sa classe ne sont jamais comparés : c'est la règle de priorité.
        """
        from backend.app.modules.timetable_base.models.student_course_adjustment import (
            StudentCourseAdjustment,
            StudentCourseAdjustmentMode,
            periods_overlap,
        )

        own = [l for l in self.student_adjustments if l.mode == StudentCourseAdjustmentMode.DETACHED]
        if not own or get_conflict_query is None:
            return
        others = db.query(StudentCourseAdjustment).filter(
            StudentCourseAdjustment.student_id.in_({l.student_id for l in own}),
            StudentCourseAdjustment.mode == StudentCourseAdjustmentMode.DETACHED,
            StudentCourseAdjustment.course_id != self.id,
        ).all()
        candidates: dict = {}
        for other in others:
            for line in own:
                if other.student_id == line.student_id and periods_overlap(
                    line.effective_begin_date, line.effective_end_date, other.effective_begin_date, other.effective_end_date,
                ):
                    candidates.setdefault(other.course_id, line.student)
        if not candidates:
            return
        found = get_conflict_query(Course.id.in_(list(candidates))).all()
        for index, other in enumerate(found):
            student = candidates[other.id]
            name = student.display_name if student else "?"
            if index == 0:
                messages.append(_("Conflit : l'élève détaché {name} est déjà dans un autre cours sur ce créneau (chevauchement)", name=name))
            entry = conflicts.setdefault(other.id, {
                "course_id": other.id, "name": other.display_name, "pinned": bool(other.is_pinned),
                "timeslot_id": other.timeslot_id, "week_type": getattr(other.week_type, "value", other.week_type),
                "duration_minutes": other.duration_minutes, "resources": [],
            })
            entry["resources"].append({"type": "detached_student", "id": student.id if student else None, "name": name})

    @classmethod
    def _sync_vals_from_parent(cls, db, vals: dict, instance=None):
        if 'parent_id' in vals and not vals['parent_id']:
            vals['parent_timeslot_offset'] = 0
            return
            
        parent_id = vals.get('parent_id', getattr(instance, 'parent_id', None))
        if parent := (db.get(cls, parent_id) if parent_id else None):
            from backend.app.modules.timetable_base.models.timeslot import Timeslot
            
            # Si l'utilisateur ou le solveur force le timeslot_id de l'enfant, on recalcule l'offset
            if 'timeslot_id' in vals and vals['timeslot_id'] is not None:
                if not parent.timeslot_id:
                    raise ValueError(_("Impossible d'assigner un créneau directement à un cours enfant si son cours parent n'est pas encore planifié."))
                
                child_ts = db.get(Timeslot, vals['timeslot_id'])
                parent_ts = db.get(Timeslot, parent.timeslot_id)
                if child_ts and parent_ts:
                    if child_ts.day_of_week != parent_ts.day_of_week:
                        raise ValueError(_("Le cours enfant doit être placé le même jour que son parent."))
                    if child_ts.minutes_from_midnight < parent_ts.minutes_from_midnight:
                        raise ValueError(_("Le cours enfant ne peut pas commencer avant son parent."))
                    
                    # Inverse de Timeslot.get_offset_timeslot : le nombre de créneaux qui séparent
                    # le parent de l'enfant.
                    vals['parent_timeslot_offset'] = parent_ts.count_timeslots_between(db, child_ts)

            # Sync descendante (écrasement du timeslot de l'enfant)
            offset = vals.get('parent_timeslot_offset', getattr(instance, 'parent_timeslot_offset', 0))
            vals['is_pinned'] = parent.is_pinned
            vals['timeslot_id'] = None
            
            if parent.timeslot_id:
                if parent_ts := db.get(Timeslot, parent.timeslot_id):
                    vals['timeslot_id'] = parent_ts.get_offset_timeslot(db, offset)

    # Ressources (hors matière, qui suit ses propres règles) partagées entre un cours et son
    # parent — voir _cascade_resources_to_parent / _cascade_resource_removal_to_children.
    # classroom_requirements EXCLUE (voir _VENTILATION_RELATIONS ci-dessus) : sa propre cascade
    # quantité-consciente vit dans CourseClassroomRequirement._cascade_decrement_parent_group_line.
    _RESOURCE_RELATIONS = ('teachers', 'non_teaching_staffs', 'divisions', 'groups', 'materials', 'class_parts')
    _RESOURCE_FIELD_BY_RELATION = {
        'teachers': 'teacher_ids',
        'non_teaching_staffs': 'non_teaching_staff_ids',
        'divisions': 'division_ids',
        'groups': 'group_ids',
        'materials': 'material_ids',
        'class_parts': 'class_part_ids',
    }

    def _resource_ids_snapshot(self) -> dict:
        return {rel: {r.id for r in getattr(self, rel)} for rel in self._RESOURCE_RELATIONS}

    def _cascade_resources_to_parent(self, db: Session) -> None:
        """
        Ajouter une ressource (hors matière) à un cours qui a un parent l'ajoute aussi au
        parent si celui-ci ne l'avait pas déjà — jamais l'inverse (ajouter une ressource au
        parent n'a pas d'impact sur les enfants, voir spec.md). Idempotent et basé sur l'état
        COURANT de `self` (pas un diff avant/après) : couvre aussi bien l'ajout d'une nouvelle
        ressource que le rattachement de `self` à un nouveau parent (ses ressources existantes
        doivent alors rejoindre ce parent).
        """
        if not self.parent_id:
            return
        parent = db.get(self.__class__, self.parent_id)
        if not parent:
            return

        self_snapshot = self._resource_ids_snapshot()
        parent_vals = {}
        for rel, self_ids in self_snapshot.items():
            parent_ids = {r.id for r in getattr(parent, rel)}
            missing = self_ids - parent_ids
            if missing:
                parent_vals[self._RESOURCE_FIELD_BY_RELATION[rel]] = list(parent_ids | missing)
        if parent_vals:
            parent.update(db, parent_vals)

    def _cascade_resource_removal_to_children(self, db: Session, before: dict) -> None:
        """
        Retirer une ressource d'un cours la retire de TOUS ses enfants — jamais l'inverse
        (retirer une ressource d'un enfant n'a pas d'impact sur le parent, voir spec.md).
        `before` est l'état de `self` juste avant l'appel à super().update() ; seules les
        ressources RÉELLEMENT retirées par cet appel sont propagées.
        """
        # Requête directe plutôt que self.children (voir recompute_status/_sync_parent_week_type,
        # même piège de collection ORM obsolète après une suppression faite "de l'autre côté").
        children = db.query(self.__class__).filter(self.__class__.parent_id == self.id).all()
        if not children:
            return

        after_snapshot = self._resource_ids_snapshot()
        removed_by_relation = {
            rel: before[rel] - after_snapshot[rel]
            for rel in self._RESOURCE_RELATIONS
            if before[rel] - after_snapshot[rel]
        }
        if not removed_by_relation:
            return

        for child in children:
            child_vals = {}
            for rel, removed_ids in removed_by_relation.items():
                child_ids = {r.id for r in getattr(child, rel)}
                remaining = child_ids - removed_ids
                if remaining != child_ids:
                    child_vals[self._RESOURCE_FIELD_BY_RELATION[rel]] = list(remaining)
            if child_vals:
                child.update(db, child_vals)

    @staticmethod
    def _apply_group_class_part_cascade(db: Session, vals: dict, current_group_ids: set[int], current_class_part_ids: set[int]) -> None:
        """
        Un Group "est composé de" ClassPart : l'ajout d'un Group à un Course doit donc y
        ajouter toutes ses ClassPart (mais l'inverse est faux, ajouter une ClassPart n'a
        aucun effet sur les Group) ; le retrait d'un Group retire ses ClassPart du cours ;
        le retrait d'une ClassPart retire tout Group qui en est composé, SANS que ce
        retrait de Group ne retire à son tour ses AUTRES ClassPart (un seul niveau de
        cascade, jamais de réaction en chaîne — voir spec.md, section Group/ClassPart).
        Mute `vals` en place ('group_ids'/'class_part_ids') avant l'appel à
        super().create()/update(), pour que le remplacement de collection (base.py) fasse
        le travail en un seul passage atomique.
        """
        touches_groups = 'group_ids' in vals
        touches_class_parts = 'class_part_ids' in vals
        if not touches_groups and not touches_class_parts:
            return

        from backend.app.modules.base_school.models.group import Group

        requested_group_ids = set(vals['group_ids']) if touches_groups else set(current_group_ids)
        requested_class_part_ids = set(vals['class_part_ids']) if touches_class_parts else set(current_class_part_ids)

        explicitly_added_groups = (requested_group_ids - current_group_ids) if touches_groups else set()
        explicitly_removed_groups = (current_group_ids - requested_group_ids) if touches_groups else set()
        explicitly_removed_class_parts = (current_class_part_ids - requested_class_part_ids) if touches_class_parts else set()

        relevant_group_ids = requested_group_ids | explicitly_removed_groups
        groups_class_parts: dict[int, set[int]] = {}
        if relevant_group_ids:
            groups = db.execute(select(Group).filter(Group.id.in_(relevant_group_ids))).scalars().all()
            groups_class_parts = {g.id: {cp.id for cp in g.class_parts} for g in groups}

        # Règle 1 (ajout) / règle 3 (retrait), avec une protection : une ClassPart n'est
        # retirée par le retrait de son Group que si aucun AUTRE Group restant sur le cours
        # n'en a encore besoin (un Group présent doit toujours voir toutes ses ClassPart
        # présentes, invariant posé par la règle 1).
        surviving_group_ids = requested_group_ids
        protected_class_part_ids = set().union(*(groups_class_parts.get(gid, set()) for gid in surviving_group_ids))
        added_via_groups = set().union(*(groups_class_parts.get(gid, set()) for gid in explicitly_added_groups))
        removed_via_groups = set().union(*(groups_class_parts.get(gid, set()) for gid in explicitly_removed_groups))
        removed_via_groups -= protected_class_part_ids

        final_class_part_ids = (requested_class_part_ids | added_via_groups) - removed_via_groups

        # Règle 4 : ClassPart retirée -> retire tout Group composé de cette ClassPart. On
        # cascade uniquement depuis le retrait explicitement demandé par l'appelant (jamais
        # depuis une ClassPart retirée ci-dessus via la règle 3), pour ne pas déclencher de
        # réaction en chaîne.
        groups_removed_via_rule4 = {
            gid for gid in surviving_group_ids
            if groups_class_parts.get(gid, set()) & explicitly_removed_class_parts
        }
        final_group_ids = surviving_group_ids - groups_removed_via_rule4

        vals['group_ids'] = list(final_group_ids)
        vals['class_part_ids'] = list(final_class_part_ids)

    def copy(self, db: Session, default: Optional[dict] = None):
        """
        Duplication d'un cours composé (architecture.md § 15.AM). Créer la salle précise d'un
        sous-cours la recopie sur son parent et décrémente la ligne de groupe du parent qui la
        couvre (`CourseClassroomRequirement._cascade_decrement_parent_group_line`). Recopiées avec
        le parent par le chemin générique, ses salles seraient donc soit en double (salle précise
        déjà posée par la cascade : refusée par l'unicité cours/salle), soit retirées (les
        commandes d'une relation possédée suppriment ce qui ne figure pas dans la liste soumise).

        D'où l'ordre : le cours et ses sous-cours d'abord (la cascade pose sur la copie les salles
        précises héritées), puis les salles du parent encore absentes. Ses lignes de groupe, créées
        après les sous-cours, ne sont décrémentées par personne : elles gardent la quantité de
        l'original, déjà décrémentée. Un sous-cours n'a jamais d'enfant (voir validate_child_constraints), un
        seul niveau suffit.
        """
        if not self.children:
            return super().copy(db, default)
        from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
        vals = self.copy_data(db, default)
        own_lines = vals.pop("classroom_requirements_ids", None) or []
        new = type(self).create(db, vals)
        present = {line.classroom_id for line in new.classroom_requirements}
        for line in own_lines:
            if isinstance(line, dict) and line.get("classroom_id") not in present:
                CourseClassroomRequirement.create(db, {**line, "course_id": new.id})
        db.flush()
        db.refresh(new)
        return new

    @classmethod
    def create(cls, db: Session, vals: dict):
        detached_student_ids = vals.pop("detached_student_ids", None)
        # Un nom fourni à la création est saisi (voir _resolve_name_vals), sauf si l'appelant dit le
        # contraire (copie d'un cours au nom calculé : copy_data recopie has_custom_name).
        if (vals.get("name") or "").strip() and "has_custom_name" not in vals:
            vals = {**vals, "has_custom_name": True}
        instance = cls._create_course(db, vals)
        # Nom fourni identique au nom calculé (import d'un export, par exemple) : il reste calculé.
        if instance.has_custom_name and instance.name == instance._default_name(db):
            instance.update(db, {"has_custom_name": False})
        if detached_student_ids is not None:
            instance._sync_detached_students(db, detached_student_ids)
        return instance

    @staticmethod
    def _detachment_start_date(db: Session):
        """Début d'une ligne créée depuis le cours : aujourd'hui, ou le premier jour de l'année
        scolaire (début de la plus ancienne période) si elle n'a pas encore commencé."""
        from datetime import date as _date

        from sqlalchemy import func as sa_func

        from backend.app.modules.base_school.models.period import Period
        today = _date.today()
        first = db.query(sa_func.min(Period.start_date)).scalar()
        return first if first and first > today else today

    def _sync_detached_students(self, db: Session, student_ids) -> None:
        """
        Écriture de la ressource « Élèves détachés » (fiche cours, Fiche T) : un élève ajouté reçoit
        une ligne *détaché* sans dispositif, qui commence aujourd'hui (ou au premier jour de l'année
        scolaire) ; un élève retiré voit sa ligne close la veille si elle avait commencé, supprimée
        sinon — l'historique est conservé, comme pour les parties de classe.
        """
        from datetime import date as _date
        from datetime import timedelta

        from backend.app.modules.timetable_base.models.student_course_adjustment import (
            StudentCourseAdjustment,
            StudentCourseAdjustmentMode,
        )
        wanted = {int(i) for i in (student_ids or [])}
        today = _date.today()
        current_lines = [
            line for line in self.student_adjustments
            if line.mode == StudentCourseAdjustmentMode.DETACHED and (line.effective_end_date is None or line.effective_end_date >= today)
        ]
        current = {line.student_id for line in current_lines}
        for line in current_lines:
            if line.student_id in wanted:
                continue
            begin = line.effective_begin_date
            if begin is not None and begin >= today:
                line.delete(db)
            else:
                line.update(db, {"end_date": today - timedelta(days=1)})
        start = self._detachment_start_date(db)
        for student_id in sorted(wanted - current):
            StudentCourseAdjustment.create(db, {
                "student_id": student_id, "course_id": self.id,
                "mode": StudentCourseAdjustmentMode.DETACHED, "begin_date": start,
            })
        db.refresh(self)

    @classmethod
    def _create_course(cls, db: Session, vals: dict):
        # 1. Synchronisation avec le parent (si applicable)
        cls._sync_vals_from_parent(db, vals)

        # Cascade Group <-> ClassPart (voir _apply_group_class_part_cascade) : un Course
        # créé avec group_ids doit recevoir les class_part_ids de ces Group dès la création.
        cls._apply_group_class_part_cascade(db, vals, set(), set())

        # 2. Sauvegarde
        instance = super().create(db, vals)

        # Recalculer le statut du nouveau cours
        instance.recompute_status()

        # Cascade ressources -> parent (voir _cascade_resources_to_parent) : les ressources du
        # nouvel enfant doivent déjà toutes être présentes sur le parent.
        instance._cascade_resources_to_parent(db)

        if instance.parent_id:
            parent = db.get(cls, instance.parent_id)
            if parent:
                parent.recompute_status()

        return instance

    def update(self, db: Session, vals: dict):
        # Une écriture vide reste permise : `child.update(db, {})` force le recalcul d'un enfant
        # (propagation du créneau du parent, voir _update_course). Seule une écriture vidée par le
        # retrait du nom inchangé (_resolve_name_vals) n'a plus rien à faire.
        if vals:
            vals = self._resolve_name_vals(vals)
            if not vals:
                return self
        if "detached_student_ids" in vals:
            vals = dict(vals)
            detached_student_ids = vals.pop("detached_student_ids")
            self._sync_detached_students(db, detached_student_ids)
            if not vals:
                return self
        return self._update_course(db, vals)

    def _update_course(self, db: Session, vals: dict):
        # Un cours épinglé (is_pinned=True, et le restant après cet appel) ne peut pas être
        # déplacé manuellement — créneau, salle ou semaine — miroir de la garde déjà appliquée
        # par le solveur (@PlanningPin sur PlanningCourse.is_pinned, qui gèle déjà timeslot et
        # classroom pour le placement automatique) : rien ne l'empêchait côté placement manuel
        # jusqu'ici (voir attribution_week_type_auto.md, Échange 4). Déverrouiller ET déplacer
        # dans le même appel reste autorisé (is_pinned=False dans les mêmes vals désactive la
        # garde) ; seuls les VALEURS EFFECTIVEMENT CHANGÉES déclenchent le refus, pour ne pas
        # bloquer le simple renvoi du timeslot_id courant (ex: bascule du pin via CourseCard.vue).
        new_is_pinned = vals.get('is_pinned', self.is_pinned)
        if self.is_pinned and new_is_pinned:
            if 'timeslot_id' in vals and vals['timeslot_id'] != self.timeslot_id:
                raise ValueError(_("Impossible de déplacer un cours épinglé : déverrouillez-le d'abord."))
            if 'classroom_requirement_ids' in vals:
                raise ValueError(_("Impossible de changer la salle d'un cours épinglé : déverrouillez-le d'abord."))
            if 'week_type' in vals and str(vals['week_type']) != str(self.week_type.value):
                raise ValueError(_("Impossible de changer la semaine d'un cours épinglé : déverrouillez-le d'abord."))

        # Ceinture et bretelles pour le split de colonnes A/B du placement manuel (voir
        # attribution_week_type_auto.md, Échanges 3-4) : un cours de type W ne doit jamais
        # basculer vers A/B "lors du placement" (cet appel posant un VRAI timeslot_id — pas le
        # mettant à None — EN MÊME TEMPS que week_type) — le frontend ne doit déjà jamais envoyer
        # ce cas de figure (les zones de dépose scindées sont désactivées pour un cours W), cette
        # garde protège contre tout autre client de l'API (appel direct, futur multi-section).
        # Dépositionner (timeslot_id=None) en changeant la semaine dans le même appel reste
        # autorisé — ce n'est pas un placement (voir test_solver_group_link_and_week_alternation,
        # qui dépositionne + résout la semaine avant de relancer le solveur).
        if 'week_type' in vals and vals.get('timeslot_id') is not None:
            old_week_type = self.week_type.value if hasattr(self.week_type, 'value') else self.week_type
            new_week_type = str(vals['week_type'])
            if old_week_type == 'W' and new_week_type in ('A', 'B'):
                raise ValueError(_("Un cours en semaine 'Toutes les semaines' (W) ne peut pas devenir Semaine A ou B lors d'un placement."))

        # 1. Synchronisation avec le parent (si applicable)
        self.__class__._sync_vals_from_parent(db, vals, instance=self)

        old_parent_id = self.parent_id

        # Capturé avant sauvegarde si la répartition change : une partie de classe/un groupe
        # retiré ici peut devenir orphelin (voir backend/app/models/group.py, cleanup_orphaned_resources).
        track_resource_cleanup = 'class_part_ids' in vals or 'group_ids' in vals
        before_class_part_ids = {cp.id for cp in self.class_parts} if track_resource_cleanup else set()
        before_group_ids = {g.id for g in self.groups} if track_resource_cleanup else set()

        # Cascade Group <-> ClassPart (voir _apply_group_class_part_cascade) : mute vals
        # avant l'appel à super().update() pour que le remplacement de collection ci-dessous
        # applique déjà le résultat cascadé en un seul passage.
        self.__class__._apply_group_class_part_cascade(db, vals, before_group_ids, before_class_part_ids)

        # Capturé avant sauvegarde pour la cascade ressources <-> parent/enfants ci-dessous
        # (voir _cascade_resources_to_parent / _cascade_resource_removal_to_children).
        touches_any_resource = any(f in vals for f in self._RESOURCE_FIELD_BY_RELATION.values())
        before_resources = self._resource_ids_snapshot() if touches_any_resource else None
        parent_id_changed = 'parent_id' in vals and vals['parent_id'] != old_parent_id

        # 3. Sauvegarde
        res = super().update(db, vals)

        if track_resource_cleanup:
            from backend.app.modules.base_school.models.group import cleanup_orphaned_resources
            removed_class_part_ids = before_class_part_ids - {cp.id for cp in self.class_parts}
            removed_group_ids = before_group_ids - {g.id for g in self.groups}
            cleanup_orphaned_resources(db, list(removed_class_part_ids), list(removed_group_ids))

        # Cascade ressources -> parent (ajout) et parent -> enfants (retrait) — voir spec.md,
        # section Course, « Cascade de membership des ressources parent/enfant ».
        if self.parent_id and (touches_any_resource or parent_id_changed):
            self._cascade_resources_to_parent(db)
        if touches_any_resource:
            # Photographiées avant l'enregistrement dès qu'une ressource est touchée (ci-dessus).
            assert before_resources is not None
            self._cascade_resource_removal_to_children(db, before_resources)

        # Recalculer son propre statut
        self.recompute_status()

        # Faire remonter au parent
        if old_parent_id and old_parent_id != self.parent_id:
            old_parent = db.get(self.__class__, old_parent_id)
            if old_parent:
                old_parent.recompute_status(exclude_child_id=self.id)
        if self.parent_id:
            parent = db.get(self.__class__, self.parent_id)
            if parent:
                parent.recompute_status()

        # 4. Si on a bougé, on propage le mouvement aux enfants en forçant leur recalcul
        if 'timeslot_id' in vals or 'is_pinned' in vals:
            for child in self.children:
                child.update(db, {})

        return res

    def compose_by_mode(self, db: Session, mode: int, mapping: Optional[list[dict]] = None) -> dict:
        """Méthode RPC legacy conservée pour compatibilité."""
        from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
        children = CompositionModes.apply(db, self, mode, mapping, preview=False)
        return {
            "status": "ok",
            "parent_id": self.id,
            "mode": mode,
            "children_ids": [c.id for c in children],
            "count": len(children),
        }

    @requires_access("write")
    def rpc_preview_composition(self, db: Session, mode: Optional[int], mapping: list[dict],
                                side_by_side: Optional[bool] = None, stacked: Optional[bool] = None,
                                alternate_weeks: Optional[bool] = None, use_full_mode: Optional[bool] = None) -> dict:
        """Génère l'aperçu des enfants sans les sauvegarder. Mode simplifié (`use_full_mode` faux et
        cases transmises) : l'organisation vient des trois cases (P2) ; sinon, du mode choisi. Renvoie
        aussi le mode retenu (`composition_mode`), que l'assistant garde pour l'enregistrement."""
        from backend.app.modules.timetable_base.models.composition_mode import CompositionError, CompositionModes
        if not use_full_mode and side_by_side is not None:
            mode = CompositionModes.mode_from_organisation(bool(side_by_side), bool(stacked), bool(alternate_weeks))
            if mode is None:
                raise CompositionError(_("Cette organisation n'existe pas en mode simplifié : cochez « Côte à côte », ou passez au mode complet."))
        children_vals = CompositionModes.apply(db, self, mode, mapping, preview=True)
        # Cours placé (D5, P6) : le créneau où chaque séance se posera, créneau du cours avancé de
        # son décalage — affiché par l'assistant (colonne « Créneau », mini-grille).
        if self.timeslot_id:
            for vals in children_vals:
                vals["slot_label"] = self._child_slot_label(db, vals)
        return {"status": "ok", "children_vals": children_vals, "composition_mode": mode}

    def _child_slot_label(self, db: Session, vals: dict) -> str:
        """« mar. 10 h – 11 h » : jour et heures d'une séance de ce cours placé ; « hors de la
        journée » si son décalage la fait sortir de la grille."""
        from backend.app.modules.timetable_base.models.timeslot import Timeslot
        parent_slot = db.get(Timeslot, self.timeslot_id)
        try:
            slot = parent_slot and db.get(Timeslot, parent_slot.get_offset_timeslot(db, int(vals.get("parent_timeslot_offset") or 0)))
        except ValueError:
            slot = None
        if slot is None:
            return _("hors de la journée")
        days = [_("lun."), _("mar."), _("mer."), _("jeu."), _("ven."), _("sam."), _("dim.")]
        day = days[(slot.day_of_week - 1) % 7] if slot.day_of_week else ""
        start = slot.minutes_from_midnight
        end = start + int(vals.get("duration_minutes") or self.duration_minutes)
        clock = lambda m: f"{m // 60} h {m % 60:02d}" if m % 60 else f"{m // 60} h"  # noqa: E731
        return f"{day} {clock(start)} – {clock(end)}"

    @requires_access("write")
    def rpc_cancel_composition(self, db: Session) -> dict:
        """
        Appelée quand l'utilisateur quitte l'assistant sans valider. Ne fait plus rien : depuis que
        "Générer l'aperçu" (rpc_preview_composition) ne crée plus la moindre ressource réelle
        (Partition/ClassPart/Group restent de simples jetons virtuels tant que "Valider" n'a pas été
        cliqué, voir CompositionModes._resolve_dynamic_part_class/_resolve_dynamic_groups et
        materialize_pending_resources), il n'y a structurellement plus rien à nettoyer — élimine la
        classe de bug qui existait ici auparavant (fuite de ressources orphelines quand le cours
        parent n'était pas encore composé, is_composed=False, avant ce changement).
        """
        return {"status": "ok"}

    @requires_access("write")
    def rpc_save_composition(self, db: Session, children_vals: list[dict], mapping: Optional[list[dict]] = None, mode: Optional[int] = None) -> dict:
        """
        Sauvegarde définitivement les enfants modifiés par l'utilisateur. Résout d'abord pour de
        vrai (materialize_pending_resources) toute ressource (Partition/ClassPart/Group) restée en
        attente depuis l'aperçu — c'est le SEUL moment où ces ressources sont réellement créées.

        mapping/mode (optionnels, envoyés par le wizard — voir __actions__ ci-dessus, rpcParams de
        l'étape "preview") : persistés sur composition_config pour pré-remplir le wizard à sa
        prochaine ouverture et permettre de "repréciser" le cours plus tard (voir
        Course.composition_mapping/composition_mode). Absents pour un appel direct (tests, chemin
        legacy) : composition_config n'est alors simplement pas mis à jour.
        """
        from backend.app.modules.timetable_base.models.composition_mode import CompositionModes
        children_vals = CompositionModes.materialize_pending_resources(db, self, children_vals)
        # 1. Supprimer les anciens enfants proprement sans déclencher de synchronisation intermédiaire sur le parent
        # Pas de détachement préalable (child.parent_id = None) : ce serait une mutation directe
        # hors CRUDMixin, or Course.delete() fait un premier db.flush() (nettoyage
        # ResourcePreference) AVANT d'appeler super().delete() — donc avant que
        # _via_crud_mixin_delete/_via_crud_mixin_update soient positionnés. Cet enfant resterait
        # "sale" au moment de ce flush, et le before_update générique le rejetterait ("Mise à jour
        # directe interdite"). Inutile de toute façon : l'enfant va être supprimé, nul besoin de
        # vider sa FK avant. Garder parent_id intact permet aussi à Course.delete() de retrouver le
        # parent pour recompute_status()/_sync_parent_week_type().
        # _skip_resource_cleanup=True : voir CompositionModes.apply, même piège — le nettoyage est
        # différé après la recréation des enfants (juste en dessous), pour ne pas supprimer pour de
        # vrai une partie de classe/un groupe que children_vals s'apprête à réutiliser.
        children_to_delete = db.query(Course).filter(Course.parent_id == self.id).all()
        former_class_part_ids: set[int] = set()
        former_group_ids: set[int] = set()
        for child in children_to_delete:
            former_class_part_ids.update(cp.id for cp in child.class_parts)
            former_group_ids.update(g.id for g in child.groups)
            child.delete(db, _skip_resource_cleanup=True)

        # 2. Créer les nouveaux enfants de manière isolée pour éviter de perturber le parent prématurément
        children = []
        for vals in children_vals:
            vals_copy = dict(vals)
            # Ne pas lier au parent tout de suite pour éviter les flushs conflictuels
            vals_copy.pop('parent_id', None)
            # Mais il faut s'assurer qu'ils aient le bon school_id (et subject_id) qui seraient normalement copiés du parent
            vals_copy.setdefault('school_id', self.school_id)
            vals_copy.setdefault('subject_id', self.subject_id)

            children.append(Course.create(db, vals_copy))

        from backend.app.modules.base_school.models.group import cleanup_orphaned_resources
        cleanup_orphaned_resources(db, list(former_class_part_ids), list(former_group_ids))

        # 3. Rattacher tous les enfants au parent via la méthode officielle update()
        # Cela déclenchera correctement les calculs métier (@onchange, etc). composition_config
        # embarqué dans le même appel (pas un update() séparé) : mapping/mode ne sont significatifs
        # que si la sauvegarde des enfants réussit, les deux doivent progresser ensemble.
        update_vals: dict[str, Any] = {'children_ids': [c.id for c in children]}
        if mapping is not None and mode is not None:
            update_vals['composition_config'] = {"mapping": mapping, "mode": mode}
        self.update(db, update_vals)

        return {
            "status": "ok",
            "parent_id": self.id,
            "children_ids": [c.id for c in children],
            "count": len(children),
        }

    def delete(self, db: Session, _skip_resource_cleanup: bool = False):
        """
        _skip_resource_cleanup : à True quand l'appelant supprime ce cours pour le recréer aussitôt
        avec (potentiellement) les mêmes ressources (voir CompositionModes.apply et
        rpc_save_composition) — sans ça, le nettoyage réactif ci-dessous supprimerait pour de vrai
        une partie de classe/un groupe encore réutilisé par le cours qui n'a pas encore été recréé
        au moment de cet appel. L'appelant est alors responsable d'appeler lui-même
        cleanup_orphaned_resources (voir backend/app/models/group.py) une fois la recréation terminée.
        """
        from sqlalchemy import delete

        from backend.app.modules.timetable_base.models.preference import ResourcePreference
        db.execute(delete(ResourcePreference).filter_by(
            resource_type="Course",
            resource_id=self.id
        ))
        db.flush()

        # Capturé avant suppression : une fois le cours supprimé, ces parties de classe/groupes
        # peuvent devenir orphelins (voir backend/app/models/group.py, cleanup_orphaned_resources).
        former_class_part_ids = [cp.id for cp in self.class_parts]
        former_group_ids = [g.id for g in self.groups]

        parent_id = self.parent_id
        res = super().delete(db)
        if parent_id:
            parent = db.get(self.__class__, parent_id)
            if parent:
                parent._via_crud_mixin_update = True
                parent.recompute_status(exclude_child_id=self.id)
            self._sync_parent_week_type(db, exclude_child_id=self.id)

        if not _skip_resource_cleanup:
            from backend.app.modules.base_school.models.group import cleanup_orphaned_resources
            cleanup_orphaned_resources(db, former_class_part_ids, former_group_ids)
        return res
