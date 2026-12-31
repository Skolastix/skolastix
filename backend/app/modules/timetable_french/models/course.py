from typing import TYPE_CHECKING, Optional, cast

from sqlalchemy import Boolean, ForeignKey, Integer
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import exposed
from backend.app.core.modules import ModelExtension
from backend.app.modules.timetable_base.models.course import Course, CourseWeekType

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    # Vu avec ce qu'y ajoute timetable_preparation, dont ce module dépend (weighting_coefficient_ref…).
    from backend.app.modules.timetable_french.models.division import DivisionSts
    from backend.app.modules.timetable_french.models.sts_compliance import ModalitySts
    from backend.app.modules.timetable_french.models.subject import SubjectSts
    from backend.app.modules.timetable_preparation.models.course import CoursePlanning

    _CourseExtension = CoursePlanning
else:
    _CourseExtension = ModelExtension


class CourseSts(_CourseExtension):
    __extends__ = Course

    # Exclusion de la remontée STS portée par le cours lui-même — le niveau le plus fin des trois.
    # Par défaut tout cours est remonté : c'est à l'utilisateur de désigner ceux qui ne doivent pas
    # l'être (réunions, faux cours créés pour l'affichage...). Recopié du Service d'origine à la
    # génération (voir course_generation.py), puis modifiable cours par cours.
    is_excluded_from_sts = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Exclure de la remontée STS"), "after": "alternation_id"})
    election_method_id = mapped_column(Integer, ForeignKey("ref_election_methods.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Mode d'élection"), "after": "is_excluded_from_sts"})
    election_method = relationship("RefElectionMethod", info={"after": None})

    if TYPE_CHECKING:
        # Relations du cours, vues avec ce que ce module ajoute à leurs cibles (« Typage »,
        # core/modules/extension.py) ; pour mypy seulement.
        subject_relation: Mapped[Optional[SubjectSts]]
        modality: Mapped[Optional[ModalitySts]]

    @property
    def is_in_sts_scope(self) -> bool:
        """
        Périmètre VOULU par l'utilisateur : les **trois niveaux d'exclusion délibérée** — matière,
        classe, service/cours. Aucun des trois n'est redondant : ils répondent à trois gestes
        différents, exclure un enseignement, exclure une classe, exclure un cours.

        Ne couvre RIEN d'autre — en particulier aucun critère technique (pondération nulle ou hors
        nomenclature, modalité ou mode d'élection non conformes, quinzaine non tranchée). Un cours
        qui échoue sur l'un de ces critères n'a pas été exclu par un choix de l'utilisateur : le
        faire disparaître d'ici serait exactement l'écueil que ce champ existe pour éviter — voir
        `is_exported_to_sts` pour le verdict complet, et `sts_audit.py` pour les anomalies
        bloquantes dédiées à chacun de ces critères (`_ponderations_non_conformes`,
        `_modalites_non_conformes`, `_modes_election_non_conformes`, `_quinzaines_non_tranchees`).

        Le périmètre reste séparé du verdict pour la même raison qu'avant l'introduction de ces
        contrôles : l'audit a besoin de désigner les cours qui *devraient* partir mais qu'un
        critère technique retient. Sans cette distinction, ils sortiraient à la fois de l'export et
        de l'audit — donc sans que personne ne l'apprenne.
        """
        if self.is_excluded_from_sts:
            return False
        if self.subject_relation is not None and self.subject_relation.is_excluded_from_sts:
            return False
        # `Course.divisions` est une liste de `Division` (invariante : non redéclarable en
        # `list[DivisionSts]`) ; les classes portent bien `is_excluded_from_sts` (DivisionSts).
        if any(d.is_excluded_from_sts for d in cast("list[DivisionSts]", self.divisions)):
            return False
        return True

    @exposed(info={"label": N_("Remonté vers STS"), "readOnly": True, "after": "has_heterogeneous_weighting"},
             depends=("subject_relation", "divisions", "weighting_coefficient_ref", "modality", "election_method"))
    @property
    def is_exported_to_sts(self) -> bool:
        """
        Verdict final : ce cours part-il dans le fichier de remontée ?

        C'est le périmètre ci-dessus, moins quatre critères TECHNIQUES — aucun n'est un choix de
        l'utilisateur, contrairement au périmètre :

        - pondération nulle : STS-web ignore de toute façon les cours pondérés à zéro (« STSWEB ne
          prend pas en compte les cours dont la pondération est à zéro ») ;
        - pondération, modalité ou mode d'élection HORS NOMENCLATURE STS-web (voir
          RefWeightingCoefficient/Modality/RefElectionMethod, StsComplianceMixin) ;
        - quinzaine non tranchée (Q) : pas d'alternance (voir `_sync_alternation`), et une séance
          sans `CODE_ALTERNANCE` est ignorée à la lecture — il n'y a pas de calendrier « une
          semaine sur deux, on ne sait pas laquelle » à écrire.

        Ces quatre critères ne sont PAS de simples conditions ici : chacun a son propre contrôle
        d'audit bloquant (`sts_audit.py`), pour que l'échec soit signalé plutôt que silencieux.
        """
        if not self.is_in_sts_scope:
            return False
        if not self.weighting_coefficient_ref or not self.weighting_coefficient_ref.weighting_coefficient:
            return False
        if not self.weighting_coefficient_ref.is_sts_compliant:
            return False
        if self.modality is not None and not self.modality.is_sts_compliant:
            return False
        if self.election_method is not None and not self.election_method.is_sts_compliant:
            return False
        week_type = self.week_type.value if hasattr(self.week_type, 'value') else self.week_type
        return week_type != CourseWeekType.Q.value
