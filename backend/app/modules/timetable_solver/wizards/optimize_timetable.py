"""
Wizard « Optimiser l'emploi du temps » (endpoint 4a/4b, plan salles §4/§5) — enregistrement
singleton (id=1 fixe, pas de liste), même convention que wizard_course_generation.py. Porte
uniquement les 3 champs simples décrits au plan §5 ("deux durées + une case à cocher"), les deux
durées repliées sous « Paramètres avancés » (specs/archive/proposition_assistants_calcul.md) ; les 2
réglages avancés propres à la phase salles (max_compute_classroom_seconds/
max_no_progress_classroom_seconds) restent programmatiques, avec repli sur
SOLVER_TIME_LIMIT_SECONDS/SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS (voir
optimize_pipeline_solver.py::start_optimize_pipeline_async) — pas exposés dans ce wizard
volontairement simple.
"""
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core import db_registry
from backend.app.core.i18n import N_, _
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.modules.timetable_solver.models.solver_context import solver_context_html


class WizardOptimizeTimetable(TransientModel):
    __tablename__ = "wizard_optimize_timetables"
    _fields = ["id", "intro_html", "max_compute_seconds", "max_no_progress_seconds", "replace_rooms_with_groups", "half_board_html"]
    _field_info = {
        "intro_html": {"type": "html", "label": " ", "readOnly": True},
        # Encart « Pris en compte par le calcul » (solver_context.py) : demi-pension (spec.md
        # BR-006) et sites (BR-007), en lecture seule. Nom historique du champ.
        "half_board_html": {"type": "html", "label": " ", "readOnly": True},
        # Stockées en secondes (RPC, calcul dans le navigateur), saisies en minutes (unitFactor).
        "max_compute_seconds": {
            "label": N_("Durée de calcul maximale"), "type": "number", "unitLabel": N_("min"), "unitFactor": 60,
            "min": 1, "max": solver_config.optimize_max_compute_ceiling_seconds,
        },
        "max_no_progress_seconds": {
            "label": N_("Arrêt si aucune amélioration pendant"), "type": "number", "unitLabel": N_("min"), "unitFactor": 60,
            "min": 1,
        },
        "replace_rooms_with_groups": {
            "label": N_("Réattribuer aussi les salles déjà attribuées"), "type": "boolean", "labelInline": True,
            "help": N_("Les salles déjà attribuées redeviennent des groupes de salles, puis une seconde passe choisit une salle pour chaque cours."),
        },
    }
    __actions__ = [{
        "id": "start_optimize",
        "label": N_("Optimiser l'emploi du temps"),
        "type": "wizard",
        # Assistant court, à une colonne de réglages : fenêtre étroite (GenericForm, dialogWidth).
        "dialogWidth": "640px",
        "steps": [
            {
                # Pas de titre d'étape : il répétait le titre de la fenêtre (nom de l'action).
                "id": "params",
                "submitLabel": N_("Lancer l'optimisation"),
                "isLast": True,
                "startsBackgroundJob": True,
                "rpc": "rpc_start_optimize",
                "rpcParams": {
                    "max_compute_seconds": "max_compute_seconds",
                    "max_no_progress_seconds": "max_no_progress_seconds",
                    "replace_rooms_with_groups": "replace_rooms_with_groups",
                },
                "fields": [
                    {"key": "intro_html", "type": "html", "label": None},
                    # Une décision (elle enchaîne une seconde passe sur les salles) : visible.
                    {"key": "replace_rooms_with_groups", "label": N_("Réattribuer aussi les salles déjà attribuées"), "type": "boolean",
                     "labelInline": True,
                     "help": N_("Les salles déjà attribuées redeviennent des groupes de salles, puis une seconde passe choisit une salle pour chaque cours.")},
                    {"key": "half_board_html", "type": "html", "label": None},
                    # Les deux durées sont des réglages du moteur : repliées, avec leurs valeurs en
                    # résumé — combien de temps le calcul peut tourner reste lisible sans déplier.
                    {"type": "group", "label": N_("Paramètres avancés"), "foldable": True, "col": 1,
                     "summary": N_("jusqu'à {max_compute_seconds}, arrêt après {max_no_progress_seconds} sans amélioration"),
                     "children": [
                         {"key": "max_compute_seconds", "label": N_("Durée de calcul maximale"), "type": "number",
                          "unitLabel": N_("min"), "unitFactor": 60, "min": 1, "max": solver_config.optimize_max_compute_ceiling_seconds,
                          "help": N_("Le bouton « Arrêter le calcul » enregistre à tout moment la meilleure solution trouvée.")},
                         {"key": "max_no_progress_seconds", "label": N_("Arrêt si aucune amélioration pendant"), "type": "number",
                          "unitLabel": N_("min"), "unitFactor": 60, "min": 1},
                     ]},
                ],
            },
        ],
    }]

    def __init__(self, id, max_compute_seconds, max_no_progress_seconds, replace_rooms_with_groups, half_board_html="", intro_html=""):
        self.id = id
        self.intro_html = intro_html
        self.half_board_html = half_board_html
        self.max_compute_seconds = max_compute_seconds
        self.max_no_progress_seconds = max_no_progress_seconds
        self.replace_rooms_with_groups = replace_rooms_with_groups

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        return [cls(
            id=1,
            max_compute_seconds=solver_config.optimize_default_max_compute_seconds,
            max_no_progress_seconds=solver_config.optimize_default_max_no_progress_seconds,
            replace_rooms_with_groups=False,
            half_board_html=solver_context_html(db),
            intro_html="<p>" + _(
                "Le calcul repart de l'emploi du temps actuel et cherche à mieux respecter les vœux et "
                "à réduire les trous."
            ) + "</p>",
        )]

    @requires_access("write")
    def rpc_start_optimize(self, db: Session, max_compute_seconds: int, max_no_progress_seconds: int,
                            replace_rooms_with_groups: bool) -> dict:
        from backend.app.modules.timetable_solver.models.optimize_pipeline_solver import start_optimize_pipeline_async

        if not (1 <= max_compute_seconds <= solver_config.optimize_max_compute_ceiling_seconds):
            raise ValueError(
                _("La durée de calcul maximale doit être comprise entre 1 et {optimize_max_compute_ceiling_seconds} secondes.", optimize_max_compute_ceiling_seconds=solver_config.optimize_max_compute_ceiling_seconds)
            )
        if not (1 <= max_no_progress_seconds <= max_compute_seconds):
            raise ValueError(
                _("L'arrêt sans amélioration doit être compris entre 1 seconde et la durée de calcul maximale.")
            )

        start_optimize_pipeline_async(
            None,
            db_registry.slug_for_session(db),
            max_compute_seconds=max_compute_seconds,
            max_no_progress_seconds=max_no_progress_seconds,
            replace_rooms_with_groups=replace_rooms_with_groups,
            db=db,
        )
        # mutated_resources : "courses" (COURSE_PLACEMENT réécrit timeslot/week_type) et
        # "course_classroom_requirements" (CLASSROOM_ASSIGNMENT réécrit classroom_id/quantity, si
        # replace_rooms_with_groups) — voir GenericWizard.vue, même mécanisme que
        # WizardCourseGeneration.rpc_generate_courses.
        return {"status": "success", "mutated_resources": ["courses", "course_classroom_requirements"]}
