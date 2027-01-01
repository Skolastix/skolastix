"""Durées, effectif réduit et pondération des gabarits MefService (module timetable_preparation)."""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Session, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import constrains, exposed, zero_if_null
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.mef import MefService


def total_weekly_duration(record):
    """Durée hebdomadaire totale d'un gabarit MEF ou d'un service : la somme des trois durées de la
    ligne. Un seul calcul, valable sur un enregistrement (Python) comme sur la classe (expression
    SQL de la `hybrid_property` : tri, filtre, regroupement et somme au serveur, architecture.md
    § 5.I)."""
    return (
        zero_if_null(record.weekly_duration_full_class_minutes)
        + zero_if_null(record.weekly_duration_reduced_minutes)
        + zero_if_null(record.weekly_duration_split_minutes)
    )


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _MefServiceExtension = MefService
else:
    _MefServiceExtension = ModelExtension


class MefServicePlanning(_MefServiceExtension):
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

    # Même calcul en Python et en SQL (`hybrid_property`, architecture.md § 5.I).
    @exposed(info={"label": N_("Durée hebdo totale"), "type": "duration", "readOnly": True, "after": "display_name", "aggregator": "sum"})
    @hybrid_property
    def total_weekly_duration_minutes(self) -> int:
        return total_weekly_duration(self)

    @constrains('weekly_duration_full_class_minutes', 'weekly_duration_reduced_minutes', 'weekly_duration_split_minutes')
    def validate_weekly_durations_multiple(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.weekly_duration_full_class_minutes, "La durée hebdomadaire classe entière du gabarit")
        validate_multiple_of_standard_timeslot(db, self.weekly_duration_reduced_minutes, "La durée hebdomadaire effectif réduit du gabarit")
        validate_multiple_of_standard_timeslot(db, self.weekly_duration_split_minutes, "La durée hebdomadaire effectif dédoublé du gabarit")

    # Durées : les services d'un même Alignment partagent leur découpage (_sync_aligned_repartitions
    # recopie la répartition d'un service sur ses voisins) — une durée se recopie donc sur tout
    # l'alignement ou sur aucun de ses services (spec.md § 4bis, « Alignements »).
    _ALIGNMENT_BOUND_FIELDS = ("weekly_duration_full_class_minutes", "weekly_duration_reduced_minutes", "weekly_duration_split_minutes")

    def _service_snapshot(self, **kwargs) -> dict:
        # reduced_group_student_count n'est pas un champ miroir (Service le lit en direct via un
        # related_field vers ce MefService) : sa valeur est déjà à jour sans recopie. Mais quand il
        # change, les répartitions REDUCED de chaque service doivent être recalculées
        # (_sync_reduced_repartitions) — d'où sa présence ici, pour détecter ce changement.
        snapshot = super()._service_snapshot(**kwargs)
        snapshot["reduced_group_student_count"] = self.reduced_group_student_count
        return snapshot

    def _retire_class_services(self, db, class_services: list, **kwargs) -> None:
        # Mis à 0 h (spec.md § 4bis, « Ligne sans service par classe ») : gardés, grisés, comptés
        # nulle part — l'équivalent de la désactivation d'EDT, réversible par « Réinitialiser
        # depuis le MEF ».
        super()._retire_class_services(db, class_services, **kwargs)
        for service in class_services:
            service.update(db, {field: 0 for field in self._ALIGNMENT_BOUND_FIELDS})

    def _adjust_propagation(self, db, services: list, before: dict, changed: set, plan: dict, **kwargs) -> None:
        super()._adjust_propagation(db, services, before, changed, plan, **kwargs)
        if TYPE_CHECKING:
            # Vu avec ce que ce module ajoute au modèle (core/modules/extension.py, « Typage »).
            from backend.app.modules.timetable_preparation.models.service_planning import ServicePlanning as Service
        else:
            from backend.app.modules.base_school.models.service import Service
        by_alignment: dict = {}
        for service in services:
            if service.alignment_id:
                by_alignment.setdefault(service.alignment_id, []).append(service)
        for alignment_id, members in by_alignment.items():
            all_members = db.query(Service).filter(Service.alignment_id == alignment_id).all()
            foreign = any(member.mef_service_id != self.id for member in all_members)
            for field in set(self._ALIGNMENT_BOUND_FIELDS) & changed:
                if foreign or any(field not in plan[member.id] for member in members):
                    for member in members:
                        plan[member.id].pop(field, None)
        if "reduced_group_student_count" in changed:
            # Clé passée à update() pour redéclencher _sync_reduced_repartitions (related_field en
            # lecture : rien n'est écrit sur le Service).
            for service in services:
                plan[service.id]["reduced_group_student_count"] = self.reduced_group_student_count
