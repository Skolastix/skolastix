"""Critères de répartition des élèves dans les classes (module timetable_preparation)."""
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Integer
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.models.base import exposed
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.student import Student

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.student import StudentParentLink


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _StudentExtension = Student
else:
    _StudentExtension = ModelExtension


class StudentPlanning(_StudentExtension):
    __extends__ = Student

    # Critères de répartition pour le wizard « Affecter les élèves aux classes » (Pré-rentrée,
    # voir wizard_student_class_assignment.py) — non renseigné (NULL) tant qu'aucune évaluation
    # n'a été saisie, plutôt qu'une valeur sentinelle dans le domaine 1-10. Bornes 1 à 10 vérifiées
    # par le serveur à toute écriture (`min`/`max` de l'info, core/models/bounds.py, architecture.md § 5.L).
    attendance_score = mapped_column(Integer, nullable=True, info={"after": "regime_id", 
        "label": N_("Assiduité"), "help": N_("1 = très absentéiste, 10 = jamais absent."), "min": 1, "max": 10, "step": "1",
    })
    academic_score = mapped_column(Integer, nullable=True, info={"after": "attendance_score", 
        "label": N_("Résultats scolaires"), "help": N_("1 = résultats faibles, 10 = excellents résultats."), "min": 1, "max": 10, "step": "1",
    })
    behavior_score = mapped_column(Integer, nullable=True, info={"after": "academic_score", 
        "label": N_("Comportement"), "help": N_("1 = comportement difficile, 10 = comportement exemplaire."), "min": 1, "max": 10, "step": "1",
    })

    # Masqué : un identifiant de ville sans ressource liée n'a rien à faire dans une fiche ou une
    # liste — il n'apparaissait que faute de libellé (« Criterion City Id »).
    @exposed(info={"after": "display_name", "label": N_("Ville (critère de répartition)"), "hidden": True},
             depends=("parent_links.parent", "parent_links.legal_guardian"))
    @property
    def criterion_city_id(self) -> Optional[int]:
        """
        Ville utilisée comme critère de répartition par le wizard d'affectation aux classes :
        celle du responsable légal 1, à défaut du responsable légal 2, à défaut du premier
        responsable rattaché — jamais stockée, calculée à la demande depuis les responsables déjà
        liés (voir StudentParentLink.legal_guardian, RefLegalGuardian : codes SIECLE RESP_LEGAL
        "1"/"2"/"0"=Autre).
        """
        def rank(link: "StudentParentLink") -> int:
            code = link.legal_guardian.code if link.legal_guardian else None
            ranks: dict[Optional[str], int] = {"1": 0, "2": 1}
            return ranks.get(code, 2)
        for link in sorted(self.parent_links, key=rank):
            if link.parent and link.parent.address_city_id:
                return link.parent.address_city_id
        return None

