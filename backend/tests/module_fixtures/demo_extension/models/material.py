from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import _
from backend.app.core.modules import ModelExtension
from backend.app.core.models.base import constrains, exposed
from backend.app.modules.timetable_base.models.material import Material


class MaterialSerial(ModelExtension):
    __extends__ = Material

    serial_number = mapped_column(String(50), nullable=True, index=True, info={"label": "N° de série", "after": "code"})

    @exposed(info={"label": "Libellé complet", "after": None})
    @property
    def full_label(self):
        return f"{self.name} ({self.serial_number or '-'})"

    @constrains("serial_number")
    def _check_serial(self, db):
        if self.serial_number and not self.serial_number.startswith("SN"):
            raise ValueError(_("Le numéro de série doit commencer par « {prefix} ».", prefix="SN"))

    def update(self, db, vals, **kwargs):
        if "name" in vals and vals["name"]:
            vals = {**vals, "name": vals["name"].strip()}
        return super().update(db, vals, **kwargs)
