"""Durées, effectif réduit et pondération des gabarits MefService (module timetable_preparation)."""
from sqlalchemy import ForeignKey, Integer, func
from sqlalchemy.orm import Session, mapped_column, relationship

from backend.app.core.modules import ModelExtension
from backend.app.core.models.base import constrains, exposed
from backend.app.modules.base_school.models.mef import MefService
from backend.app.core.i18n import N_


def total_weekly_duration_sql(cls):
    """Durée hebdomadaire totale en SQL (gabarit MEF et service) : la somme des trois durées de la
    ligne, comme la propriété `total_weekly_duration_minutes` (architecture.md § 5.I)."""
    return (
        func.coalesce(cls.weekly_duration_full_class_minutes, 0)
        + func.coalesce(cls.weekly_duration_reduced_minutes, 0)
        + func.coalesce(cls.weekly_duration_split_minutes, 0)
    )


class MefServicePlanning(ModelExtension):
    __extends__ = MefService

    # Pointeur vers RefWeightingCoefficient plutôt qu'un flottant libre (voir Course.
    # weighting_coefficient_id, même convention, StsComplianceMixin) : seule façon de savoir si la
    # valeur appartient à la nomenclature STS-web. Défaut id=1 = 1.0, seedée en premier dans
    # init_db.py. Recopiée telle quelle sur les Service générés (voir
    # Service._MEF_SERVICE_MIRROR_FIELDS) : aucune conversion, la FK voyage à l'identique.
    weighting_coefficient_id = mapped_column(Integer, ForeignKey("ref_weighting_coefficients.id", ondelete="RESTRICT"), nullable=False, default=1, server_default="1", info={"after": "student_count", "label": N_("Pondération"), "resource": "ref_weighting_coefficients"})
    weekly_duration_full_class_minutes = mapped_column(Integer, nullable=False, default=0, server_default="0", info={"after": "weighting_coefficient_id", "label": N_("Durée hebdo classe entière (min)"), "type": "duration", "durationIncludeZero": True})
    weekly_duration_reduced_minutes = mapped_column(Integer, nullable=False, default=0, server_default="0", info={"after": "weekly_duration_full_class_minutes", "label": N_("Durée hebdo effectif réduit (min)"), "type": "duration", "durationIncludeZero": True})
    weekly_duration_split_minutes = mapped_column(Integer, nullable=False, default=0, server_default="0", info={"after": "weekly_duration_reduced_minutes", "label": N_("Durée hebdo effectif dédoublé (min)"), "type": "duration", "durationIncludeZero": True})
    reduced_group_student_count = mapped_column(Integer, nullable=False, default=0, server_default="0", info={"after": "weekly_duration_split_minutes", "label": N_("Élèves en effectif réduit"), "min": 0})
    # Nommée _ref, pas weighting_coefficient : voir Course.weighting_coefficient_ref (la cible
    # porte elle-même une colonne du même nom).
    weighting_coefficient_ref = relationship("RefWeightingCoefficient", info={"after": None})

    # Expression SQL (tri, filtre, regroupement et somme au serveur, architecture.md § 5.I) : la même
    # somme, sur les colonnes de la ligne.
    @exposed(info={"type": "duration", "readOnly": True, "after": "display_name", "aggregator": "sum"},
             sql=lambda cls: total_weekly_duration_sql(cls))
    @property
    def total_weekly_duration_minutes(self) -> int:
        return (self.weekly_duration_full_class_minutes or 0) \
            + (self.weekly_duration_reduced_minutes or 0) \
            + (self.weekly_duration_split_minutes or 0)

    @constrains('weekly_duration_full_class_minutes', 'weekly_duration_reduced_minutes', 'weekly_duration_split_minutes')
    def validate_weekly_durations_multiple(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.weekly_duration_full_class_minutes, "La durée hebdomadaire classe entière du gabarit")
        validate_multiple_of_standard_timeslot(db, self.weekly_duration_reduced_minutes, "La durée hebdomadaire effectif réduit du gabarit")
        validate_multiple_of_standard_timeslot(db, self.weekly_duration_split_minutes, "La durée hebdomadaire effectif dédoublé du gabarit")

    def _mirror_vals_for_services(self, **kwargs) -> dict:
        # reduced_group_student_count n'est plus un champ miroir (Service le lit désormais en
        # direct via un related_field vers ce MefService, voir Service.reduced_group_student_count)
        # — sa valeur est donc déjà à jour sans propagation. On le repasse quand même explicitement
        # ici pour que la clé apparaisse dans original_vals_keys côté CRUDMixin.update() et
        # redéclenche _sync_reduced_repartitions (qui régénère les ServiceRepartition REDUCED avec
        # le nouveau nombre de groupes) — sans ça, seul un changement direct de
        # weekly_duration_reduced_minutes/student_count sur le Service la redéclencherait.
        mirror_vals = super()._mirror_vals_for_services(**kwargs)
        mirror_vals["reduced_group_student_count"] = self.reduced_group_student_count
        return mirror_vals
