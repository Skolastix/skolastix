"""Mission, pondération du cours et pondérations par intervenant (module timetable_preparation)."""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import exposed
from backend.app.core.modules import ModelExtension
from backend.app.modules.timetable_base.models.course import Course

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _CourseExtension = Course
else:
    _CourseExtension = ModelExtension


class CoursePlanning(_CourseExtension):
    __extends__ = Course

    mission_id = mapped_column(Integer, ForeignKey("ref_pacte_missions.id", ondelete="SET NULL"), nullable=True, info={"after": "composition_config", "label": N_("Mission")})
    # Pointeur vers RefWeightingCoefficient plutôt qu'un flottant libre — seule façon de savoir si
    # la valeur appartient à la nomenclature STS-web (RefWeightingCoefficient.is_sts_compliant,
    # voir StsComplianceMixin) plutôt qu'une simple conviction locale. Même convention que
    # modality_id : 1.00 est seedée EN PREMIER dans init_db.py pour que ce défaut (id=1) soit stable.
    # Copiée telle quelle depuis Service.weighting_coefficient_id à la génération (voir
    # wizard_course_generation.py) — jamais une FK vivante vers Service, cohérent avec le reste de
    # la génération, qui copie plutôt que référence ; ni conversion ni recherche, la FK voyage à
    # l'identique de MefService à Service puis à Course. Sert au calcul de
    # weighted_duration_minutes ci-dessous, consommé par Teacher.hsa_duration_minutes (voir
    # teacher-assignment-proposal.md §6). ondelete=RESTRICT : une pondération utilisée par un
    # cours ne doit pas pouvoir disparaître.
    weighting_coefficient_id = mapped_column(Integer, ForeignKey("ref_weighting_coefficients.id", ondelete="RESTRICT"), nullable=False, default=1, server_default="1", info={"after": "modality_id", "label": N_("Pondération"), "resource": "ref_weighting_coefficients"})
    mission = relationship("RefPacteMission", back_populates="courses", info={"after": None})
    # Nommée _ref et non weighting_coefficient : la cible porte elle-même une colonne
    # weighting_coefficient (la valeur), un nom identique aurait masqué la valeur derrière l'objet
    # — même raison que subject_relation ci-dessus, pas de collection inverse (voir School, retirée
    # récemment pour la même raison : elle n'a aucun rôle métier, seule la FK porte le sens).
    weighting_coefficient_ref = relationship("RefWeightingCoefficient", info={"after": None})
    teacher_weightings = relationship(
        "CourseTeacherWeighting", back_populates="course", passive_deletes="all",
        info={"copy": True, "after": "children_ids", "label": N_("Pondérations par intervenant"), "help": N_("À ne renseigner que pour les intervenants dont la pondération diffère de celle du cours.")},
    )

    @exposed(info={"after": "display_name", "label": N_("Durée pondérée"), "type": "duration", "readOnly": True},
             depends=("weighting_coefficient_ref",))
    @property
    def weighted_duration_minutes(self) -> int:
        coefficient = self.weighting_coefficient_ref.weighting_coefficient if self.weighting_coefficient_ref else 1.0
        return round(self.duration_minutes * coefficient)

    def week_fraction(self) -> float:
        """
        Part des semaines de l'année où le cours a lieu, en moyenne : la base de son poids dans le
        service de l'enseignant (spec.md, « Champs calculés HSA/sous-service réels »).

        Forfaitaire, comme le besoin (`ServiceRepartition` « une semaine sur deux » compte 0,5) :
        - semaine `A`, `B` ou `Q` (quinzaine à déterminer) : ½ ; hebdomadaire `W` : 1 ;
        - multipliée, si le cours n'a lieu que sur certaines périodes, par leur part de l'année :
          jours de ses périodes / jours de toutes les périodes de son type (T1 sur trois
          trimestres ≈ ⅓).

        Pas l'objet `Alternation`, qui donne le calendrier exact pour STS-web : un cours `Q` n'en a
        pas, les cours non placés comptent aussi, et le besoin reste forfaitaire — comparer un
        besoin forfaitaire à un service compté au calendrier ferait apparaître des écarts fictifs.
        """
        week_type = self.week_type.value if hasattr(self.week_type, "value") else self.week_type
        fraction = 1.0 if (week_type or "W") == "W" else 0.5
        periods = list(self.periods or [])
        if periods and self.period_type is not None:
            def days(items) -> int:
                return sum((p.end_date - p.start_date).days + 1 for p in items if p.start_date and p.end_date)
            year_days = days(self.period_type.periods)
            if year_days > 0:
                fraction *= min(1.0, days(periods) / year_days)
        return fraction

    @exposed(info={"after": "weighted_duration_minutes", "label": N_("Durée hebdomadaire moyenne"), "type": "duration", "readOnly": True,
                   "help": N_("Durée comptée dans le service de l'enseignant : la moitié pour un cours une semaine sur deux (A, B ou quinzaine), et la part de l'année couverte par ses périodes s'il n'a pas lieu toute l'année.")},
             depends=("periods", "period_type.periods"))
    @property
    def weekly_average_duration_minutes(self) -> int:
        return round(self.duration_minutes * self.week_fraction())

    def weighting_for(self, teacher_id: int) -> float:
        """
        Pondération applicable à un intervenant : la sienne si une exception est saisie, sinon
        celle du cours. C'est le seul point de lecture — personne ne doit interroger
        `teacher_weightings` directement, sous peine d'oublier le repli.
        """
        for ligne in self.teacher_weightings:
            if ligne.teacher_id == teacher_id:
                return ligne.weighting_coefficient_ref.weighting_coefficient if ligne.weighting_coefficient_ref else 1.0
        return self.weighting_coefficient_ref.weighting_coefficient if self.weighting_coefficient_ref else 1.0

    @exposed(info={"after": "composition_mode", "label": N_("Pondérations hétérogènes"), "readOnly": True},
             depends=("teachers", "teacher_weightings.weighting_coefficient_ref", "weighting_coefficient_ref"))
    @property
    def has_heterogeneous_weighting(self) -> bool:
        """
        Vrai si les intervenants de ce cours n'ont pas tous la même pondération. STS-web n'en
        accepte qu'une par service : c'est l'audit d'export qui doit le signaler, plutôt que de
        laisser un arbitrage silencieux se produire.
        """
        valeurs = {self.weighting_for(t.id) for t in self.teachers}
        return len(valeurs) > 1

