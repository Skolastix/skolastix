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
Sur une sélection seulement, deux réglages : le gel souple (déplacer d'autres cours s'il le faut pour
placer la sélection), en deux boutons radio, et l'arrêt « sans amélioration » (comme l'assistant
d'optimisation), replié sous « Paramètres avancés ».
"""
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.app.core import db_registry
from backend.app.core.i18n import N_, _
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.core.modules import ModelExtension
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_solver.models.config import solver_config

# Arrêt « sans amélioration » proposé par défaut pour une sélection : une sélection qui ne peut pas
# être entièrement placée n'atteint jamais la première solution faisable, et irait sinon jusqu'au
# plafond du placement (course_placement_ceiling_seconds, 5 min par défaut).
SELECTION_DEFAULT_MAX_NO_PROGRESS_SECONDS = 30

# Gel souple (`soft_freeze`), en boutons radio : « Les autres cours… restent à leur place / peuvent
# être déplacés si c'est nécessaire ». Chaque option dit ce qu'elle fait, y compris celle par défaut.
SOFT_FREEZE_OPTIONS = [
    {"value": False, "label": N_("restent à leur place"),
     "help": N_("Un cours qui ne trouve pas de place reste non placé.")},
    {"value": True, "label": N_("peuvent être déplacés si c'est nécessaire"),
     "help": N_("Seulement pour placer un cours de plus.")},
]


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
            "label": N_("Arrêt si aucune amélioration pendant"), "type": "number", "unitLabel": N_("s"),
            "min": 1, "max": solver_config.course_placement_ceiling_seconds,
        },
        "soft_freeze": {"label": N_("Les autres cours"), "type": "boolean", "widget": "radio", "options": SOFT_FREEZE_OPTIONS},
        "info_html": {"type": "html", "label": " ", "readOnly": True},
    }
    __actions__ = [{
        "id": "start_course_placement",
        "label": N_("Placement automatique"),
        "type": "wizard",
        # Assistant court, à une colonne de réglages : fenêtre étroite (GenericForm, dialogWidth).
        "dialogWidth": "640px",
        "steps": [
            {
                # Pas de titre d'étape : il répétait le titre de la fenêtre (nom de l'action).
                "id": "confirm",
                "submitLabel": N_("Lancer le placement"),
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
                    # label None : bloc de texte sur toute la largeur, sans colonne d'étiquette.
                    {"key": "intro_all_html", "type": "html", "label": None, "invisibleExpr": [["active_ids", "!=", False]]},
                    {"key": "intro_selection_html", "type": "html", "label": None, "invisibleExpr": ["|", ["active_ids", "=", False], ["origin", "=", "unplaced_panel"]]},
                    # Ouvert depuis le volet des cours à placer de la grille (`origin`, branchement
                    # placeCourses de timetable_solver/solver.ts) : les cours du volet, sans sélection.
                    {"key": "intro_unplaced_html", "type": "html", "label": None, "invisibleExpr": ["|", ["active_ids", "=", False], ["origin", "!=", "unplaced_panel"]]},
                    # La décision de l'assistant (sur une sélection), en deux boutons radio : les deux
                    # comportements écrits, celui par défaut coché — l'introduction n'a plus à
                    # expliquer une case (specs/archive/proposition_assistants_calcul.md § 8, variante B).
                    {"key": "soft_freeze", "label": N_("Les autres cours"), "type": "boolean", "widget": "radio",
                     "options": SOFT_FREEZE_OPTIONS, "invisibleExpr": [["active_ids", "=", False]]},
                    {"key": "info_html", "type": "html", "label": None},
                    # Réglage du moteur, replié (archive/proposition_assistants_calcul.md) ; hors sélection,
                    # son seul champ est invisible et le pli n'est pas affiché du tout.
                    {"type": "group", "label": N_("Paramètres avancés"), "foldable": True, "col": 1,
                     "summary": N_("arrêt après {max_no_progress_seconds} sans amélioration"),
                     "children": [
                         {"key": "max_no_progress_seconds", "label": N_("Arrêt si aucune amélioration pendant"), "type": "number",
                          "unitLabel": N_("s"), "min": 1, "max": solver_config.course_placement_ceiling_seconds,
                          "invisibleExpr": [["active_ids", "=", False]]},
                     ]},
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
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
        intro_all = "<p>" + _("Voulez-vous placer automatiquement l'ensemble des cours non placés ?") + "</p>"
        # Pas de question « Voulez-vous… ? » (le bouton « Lancer le placement » la pose) ni de renvoi
        # à la case : les boutons radio du gel souple disent eux-mêmes ce qui arrive aux autres cours.
        intro_selection = "<p>" + _(
            "Les cours sélectionnés peuvent changer de place, même s'ils sont déjà placés. Les cours "
            "épinglés ne bougent jamais."
        ) + "</p>"
        intro_unplaced = "<p>" + _(
            "Les cours du volet sont placés automatiquement. Les cours épinglés ne bougent jamais."
        ) + "</p>"
        info = solver_context_html(db)
        return [cls(id=1, intro_all_html=intro_all, intro_selection_html=intro_selection,
                    intro_unplaced_html=intro_unplaced, info_html=info)]

    @requires_access("write")
    def rpc_start_course_placement(self, db: Session, course_ids: Optional[List[int]] = None,
                                   max_no_progress_seconds: Optional[int] = None, soft_freeze: bool = False) -> dict:
        from backend.app.modules.timetable_solver.models.course_placement_common import movable_selected_course_ids
        from backend.app.modules.timetable_solver.models.course_placement_solver import start_course_placement_async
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
            "condition": [["is_pinned", "=", False]],
        },
    ]
