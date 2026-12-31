from datetime import date
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, mark_as_copy, requires_access

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.period import Period


class PeriodType(Base):
    __tablename__ = "period_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Libellé du type de période"), "placeholder": N_("ex: Trimestre")})

    # Relations de navigation
    periods: Mapped[list["Period"]] = relationship("Period", back_populates="period_type", passive_deletes="all", info={"copy": True, "label": N_("Périodes")})

    @requires_access("read")
    def set_calendar(self, db: Session, school_id: int, periods: list[dict[str, Any]]) -> dict:
        """
        Enregistre **en une fois** le calendrier de ce type de période pour un établissement (écran
        « Calendrier des périodes », audit GEN-6) : `periods` est la liste complète, dans l'ordre,
        de lignes `{id?, code, name, start_date, end_date}`. Une période existante absente de la
        liste est supprimée, une ligne avec `id` modifie la période, une ligne sans `id` en crée une.

        Une seule transaction (l'appel de méthode est validé ou annulé en bloc, `generic.py`), et le
        calendrier n'est contrôlé qu'une fois, à la fin (`period.py::check_period_calendar`) : sans
        trou ni chevauchement, de la rentrée à la sortie. Les droits sont ceux des périodes : chaque
        écriture passe par `Period.create/update/delete` avec l'utilisateur ; la méthode elle-même
        ne demande que de pouvoir lire le type.

        Renvoie `{"period_ids": [...]}`, dans l'ordre de `periods`.
        """
        from backend.app.core.system_mode import sudo
        from backend.app.modules.base_school.models.period import Period, check_period_calendar, period_calendar_batch
        from backend.app.modules.base_school.models.school import School

        if not school_id or db.get(School, int(school_id)) is None:
            raise ValueError(_("Établissement introuvable."))
        school_id = int(school_id)
        rows = [_clean_calendar_row(row) for row in (periods or [])]
        codes = [row["code"] for row in rows]
        duplicates = sorted({code for code in codes if codes.count(code) > 1})
        if duplicates:
            raise ValueError(_("Deux périodes du calendrier ont le même code : {codes}.", codes=", ".join(duplicates)))

        existing = {
            period.id: period
            for period in db.query(Period).filter(Period.period_type_id == self.id, Period.school_id == school_id).all()
        }
        kept_ids = [row["id"] for row in rows if row["id"] is not None]
        unknown = [str(period_id) for period_id in kept_ids if period_id not in existing]
        if unknown:
            raise ValueError(_("Période introuvable dans ce calendrier : {ids}.", ids=", ".join(unknown)))

        saved: list[int] = []
        with period_calendar_batch(db):
            for period_id, period in existing.items():
                if period_id not in kept_ids:
                    period.delete(db)
            # Code provisoire d'abord pour les périodes dont le code change : un échange de codes
            # (P1 ↔ P2) ne heurte pas l'unicité (type, établissement, code) en cours de route.
            for row in rows:
                if row["id"] is not None and existing[row["id"]].code != row["code"]:
                    existing[row["id"]].update(db, {"code": f"~{row['id']}"})
            for row in rows:
                vals = {key: row[key] for key in ("code", "name", "start_date", "end_date")}
                if row["id"] is not None:
                    existing[row["id"]].update(db, vals)
                    saved.append(row["id"])
                else:
                    created = Period.create(db, {**vals, "period_type_id": self.id, "school_id": school_id})
                    saved.append(created.id)
        with sudo(db) as sdb:  # mode système délibéré : le calendrier compte aussi les périodes que l'utilisateur ne voit pas
            check_period_calendar(sdb, self.id, school_id)
        return {"period_ids": saved}


def _clean_calendar_row(row: dict[str, Any]) -> dict[str, Any]:
    """Une ligne de `set_calendar`, contrôlée : code et nom non vides, dates ISO."""
    code = str(row.get("code") or "").strip()
    name = str(row.get("name") or "").strip()
    if not code or not name:
        raise ValueError(_("Chaque période du calendrier doit avoir un code et un nom."))
    try:
        start = _as_date(row.get("start_date"))
        end = _as_date(row.get("end_date"))
    except ValueError:
        raise ValueError(_("Dates invalides pour la période « {name} ».", name=name)) from None
    if start is None or end is None:
        raise ValueError(_("Dates invalides pour la période « {name} ».", name=name))
    raw_id: Optional[Any] = row.get("id")
    return {"id": int(raw_id) if raw_id not in (None, "") else None, "code": code, "name": name,
            "start_date": start, "end_date": end}


def _as_date(value: Any) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])
