"""
Wizard « Placement automatique » (endpoint 2, plan salles §4) — enregistrement singleton (id=1
fixe, pas de liste), même convention que wizard_optimize_timetable.py/wizard_classroom_assignment.py.
Remplace l'ancien bouton "Placement automatique" de TimetableGrid.vue : aucun paramètre à saisir
(start_course_placement_async ne prend que school_id/slug, déjà résolus côté backend) — un seul
step, juste un message de confirmation (info_html, même convention que
wizard_course_generation.py) et un bouton de lancement.

Le même assistant place aussi une SÉLECTION de cours : ouvert depuis le menu « Actions » de la liste
des cours (action `bulk_wizard` « Placer automatiquement la sélection », déclarée ci-dessous par
`CourseSolverActions`, architecture.md § 15.AK), il reçoit `active_ids` dans son brouillon et le
transmet à `rpc_start_course_placement` (`course_ids`). Seuls ces cours peuvent alors bouger ; tous
les autres sont gelés (PlacementScope, course_placement_common.py ; spec.md, « Placer une sélection
de cours »). L'introduction affichée dépend du point d'entrée (`invisibleExpr` sur `active_ids`).
Sur une sélection seulement, deux réglages : l'arrêt « sans amélioration » (comme l'assistant
d'optimisation) et le gel souple (déplacer d'autres cours s'il le faut pour placer la sélection).
"""
from typing import List, Optional

from sqlalchemy.orm import Session
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.core.modules import ModelExtension
from backend.app.core import db_registry
from backend.app.core.i18n import N_, _
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_solver.models.config import solver_config

# Arrêt « sans amélioration » proposé par défaut pour une sélection : une sélection qui ne peut pas
# être entièrement placée n'atteint jamais la première solution faisable, et irait sinon jusqu'au
# plafond du placement (course_placement_ceiling_seconds, 5 min par défaut).
SELECTION_DEFAULT_MAX_NO_PROGRESS_SECONDS = 30


class WizardCoursePlacement(TransientModel):
    __tablename__ = "wizard_course_placements"
    _fields = ["id", "intro_all_html", "intro_selection_html", "intro_unplaced_html", "max_no_progress_seconds", "soft_freeze", "info_html"]
    # Label non vide (espace) : un label "" retombe sur la clé du champ comme libellé affiché
    # (App.vue, `prop.title || key` — "" est falsy en JS), ce qu'on veut justement éviter pour un
    # simple bloc de texte formaté qui n'a pas besoin d'étiquette.
    _field_info = {
        "intro_all_html": {"type": "html", "label": " ", "readOnly": True},
        "intro_selection_html": {"type": "html", "label": " ", "readOnly": True},
        "intro_unplaced_html": {"type": "html", "label": " ", "readOnly": True},
        "max_no_progress_seconds": {
            "label": N_("Arrêt si aucune amélioration pendant (secondes)"), "type": "number",
            "min": 1, "max": solver_config.course_placement_ceiling_seconds,
        },
        "soft_freeze": {
            "label": N_("Déplacer d'autres cours si c'est nécessaire pour placer la sélection"), "type": "boolean",
            "help": N_("Les cours non sélectionnés ne bougent que si cela permet de placer un cours de plus, jamais pour améliorer un emploi du temps. Les cours épinglés ne bougent jamais."),
        },
        "info_html": {"type": "html", "label": " ", "readOnly": True},
    }
    __actions__ = [{
        "id": "start_course_placement",
        "label": N_("Placement automatique"),
        "type": "wizard",
        "steps": [
            {
                "id": "confirm",
                "title": N_("Placement automatique"),
                "submitLabel": "Lancer le placement",
                "isLast": True,
                "startsBackgroundJob": True,
                "rpc": "rpc_start_course_placement",
                # active_ids : la sélection de la liste des cours (action bulk_wizard ci-dessous) ;
                # absent quand l'assistant est ouvert depuis le menu, course_ids vaut alors None.
                "rpcParams": {
                    "course_ids": "active_ids",
                    "max_no_progress_seconds": "max_no_progress_seconds",
                    "soft_freeze": "soft_freeze",
                },
                "fields": [
                    # label None : bloc de texte sur toute la largeur, sans colonne d'étiquette — sinon,
                    # dès que l'étape porte des champs étiquetés (les deux réglages de la sélection),
                    # les textes glissaient dans la colonne de droite.
                    {"key": "intro_all_html", "type": "html", "label": None, "invisibleExpr": "!!model.active_ids"},
                    {"key": "intro_selection_html", "type": "html", "label": None, "invisibleExpr": "!model.active_ids || model.origin === 'unplaced_panel'"},
                    # Ouvert depuis le volet des cours à placer de la grille (`origin`, branchement
                    # placeCourses de timetable_solver/solver.ts) : les cours du volet, sans sélection.
                    {"key": "intro_unplaced_html", "type": "html", "label": None, "invisibleExpr": "!model.active_ids || model.origin !== 'unplaced_panel'"},
                    {"key": "max_no_progress_seconds", "label": N_("Arrêt si aucune amélioration pendant (secondes)"), "type": "number",
                     "min": 1, "max": solver_config.course_placement_ceiling_seconds, "invisibleExpr": "!model.active_ids"},
                    {"key": "soft_freeze", "label": N_("Déplacer d'autres cours si c'est nécessaire pour placer la sélection"), "type": "boolean",
                     "help": N_("Les cours non sélectionnés ne bougent que si cela permet de placer un cours de plus, jamais pour améliorer un emploi du temps. Les cours épinglés ne bougent jamais."),
                     "invisibleExpr": "!model.active_ids"},
                    {"key": "info_html", "type": "html", "label": None},
                ],
            },
        ],
    }]

    def __init__(self, id, intro_all_html, intro_selection_html, info_html, intro_unplaced_html="",
                 max_no_progress_seconds=SELECTION_DEFAULT_MAX_NO_PROGRESS_SECONDS, soft_freeze=False):
        self.id = id
        self.intro_all_html = intro_all_html
        self.intro_selection_html = intro_selection_html
        self.intro_unplaced_html = intro_unplaced_html
        self.max_no_progress_seconds = max_no_progress_seconds
        self.soft_freeze = soft_freeze
        self.info_html = info_html

    @classmethod
    def read(cls, db: Session, domain: dict = None, limit: int = None, offset: int = None):
        from backend.app.modules.timetable_solver.models.half_board_collection import half_board_mode_summary_html
        from backend.app.modules.timetable_solver.models.sites_collection import sites_summary_html
        intro_all = "<p>" + _("Voulez-vous placer automatiquement l'ensemble des cours non placés ?") + "</p>"
        intro_selection = (
            "<p>" + _("Voulez-vous placer automatiquement les cours sélectionnés ?") + "</p>"
            "<p>" + _(
                "Seuls ces cours peuvent être déplacés, y compris ceux déjà placés. Les cours épinglés "
                "restent à leur place, et tous les autres cours de l'emploi du temps sont gelés, sauf si "
                "vous autorisez ci-dessous à les déplacer quand c'est nécessaire."
            ) + "</p>"
        )
        intro_unplaced = (
            "<p>" + _("Voulez-vous placer automatiquement ces cours ?") + "</p>"
            "<p>" + _(
                "Les cours déjà placés restent où ils sont, sauf si vous autorisez ci-dessous à les "
                "déplacer quand c'est nécessaire. Les cours épinglés ne bougent jamais."
            ) + "</p>"
        )
        info = half_board_mode_summary_html(db) + sites_summary_html(db)
        return [cls(id=1, intro_all_html=intro_all, intro_selection_html=intro_selection,
                    intro_unplaced_html=intro_unplaced, info_html=info)]

    @requires_access("write")
    def rpc_start_course_placement(self, db: Session, course_ids: Optional[List[int]] = None,
                                   max_no_progress_seconds: Optional[int] = None, soft_freeze: bool = False) -> dict:
        from backend.app.modules.timetable_solver.models.course_placement_solver import start_course_placement_async
        from backend.app.modules.timetable_solver.models.course_placement_common import movable_selected_course_ids
        if course_ids is not None:
            course_ids = movable_selected_course_ids(db, course_ids)
            max_no_progress_seconds = check_selection_max_no_progress_seconds(max_no_progress_seconds)
        start_course_placement_async(
            None, db_registry.slug_for_session(db), db=db, course_ids=course_ids,
            max_no_progress_seconds=max_no_progress_seconds, soft_freeze=bool(soft_freeze),
        )
        return {"status": "success", "mutated_resources": ["courses"]}


def check_selection_max_no_progress_seconds(value: Optional[int]) -> int:
    """Arrêt « sans amélioration » d'un placement de sélection : la valeur par défaut si absente,
    refusée hors de [1, plafond du placement]. Partagée avec le calcul dans le navigateur
    (solver_routes.py)."""
    if value is None:
        return SELECTION_DEFAULT_MAX_NO_PROGRESS_SECONDS
    ceiling = solver_config.course_placement_ceiling_seconds
    if not (1 <= int(value) <= ceiling):
        raise ValueError(_("L'arrêt sans amélioration doit être compris entre 1 et {ceiling} secondes.", ceiling=ceiling))
    return int(value)


class CourseSolverActions(ModelExtension):
    """Action « Placer automatiquement la sélection » sur la liste des cours : ouvre l'assistant
    ci-dessus sur la sélection (`bulk_wizard`, architecture.md § 15.AK). Déclarée ici, dans le module
    du calcul, pour disparaître avec lui. Une extension qui déclare `__actions__` passe devant celles
    du modèle (voir core/modules/extension.py) : la liste reprend donc celles de `Course`."""
    __extends__ = Course

    __actions__ = [
        *Course.__actions__,
        {
            "id": "place_selected_courses",
            "label": N_("Placer automatiquement la sélection"),
            "type": "bulk_wizard",
            "icon": "fa-magic",
            "resourceKey": "wizard_course_placements",
            "actionId": "start_course_placement",
            # Filtre d'affichage seulement : rpc_start_course_placement refait le contrôle.
            "condition": "records.some(r => !r.is_pinned)",
        },
    ]
