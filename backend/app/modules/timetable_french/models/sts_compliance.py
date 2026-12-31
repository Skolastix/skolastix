"""
Conformité à la nomenclature officielle STS-web des modalités de cours et des pondérations
(`is_sts_compliant`), et sa protection — même règle que `StsComplianceMixin` (models/
sts_compliance.py), qui protège les modes d'élection : la valeur n'est écrite que par les données
livrées (data/), jamais par l'API.
"""
from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import false as sa_false
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school_french.models.sts_compliance import StsComplianceMixin
from backend.app.modules.timetable_base.models.modality import Modality
from backend.app.modules.timetable_preparation.models.ref_weighting_coefficient import RefWeightingCoefficient


def _compliance_column(after: str):
    return mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false(),
        info={"copy": False, "label": N_("Conforme STS-web"), "readOnly": True, "after": after},
    )


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _ModalityExtension = Modality
else:
    _ModalityExtension = ModelExtension


class ModalitySts(_ModalityExtension):
    __extends__ = Modality

    # Vrai pour les 9 modalités de la nomenclature nationale (data/modalities.json). Un cours
    # pointant vers une modalité non conforme ne peut pas être remonté (Course.is_exported_to_sts).
    is_sts_compliant = _compliance_column(after="long_name")

    @classmethod
    def create(cls, db, vals, **kwargs):
        StsComplianceMixin.check_create(vals)
        return super().create(db, vals, **kwargs)

    def update(self, db, vals, **kwargs):
        StsComplianceMixin.check_update(self, vals)
        return super().update(db, vals, **kwargs)

    def delete(self, db, **kwargs):
        StsComplianceMixin.check_delete(self)
        return super().delete(db, **kwargs)


# Idem (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _RefWeightingCoefficientExtension = RefWeightingCoefficient
else:
    _RefWeightingCoefficientExtension = ModelExtension


class RefWeightingCoefficientSts(_RefWeightingCoefficientExtension):
    __extends__ = RefWeightingCoefficient

    # Vrai pour les valeurs de la nomenclature (data/ref_weighting_coefficients.json).
    is_sts_compliant = _compliance_column(after="weighting_coefficient")

    @classmethod
    def create(cls, db, vals, **kwargs):
        StsComplianceMixin.check_create(vals)
        return super().create(db, vals, **kwargs)

    def update(self, db, vals, **kwargs):
        StsComplianceMixin.check_update(self, vals)
        return super().update(db, vals, **kwargs)

    def delete(self, db, **kwargs):
        StsComplianceMixin.check_delete(self)
        return super().delete(db, **kwargs)
