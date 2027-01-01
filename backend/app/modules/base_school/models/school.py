from datetime import date
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, constrains, requires_access

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.ref_city import RefCity


class School(Base):
    __tablename__ = "schools"
    # Jamais dupliqué seul (architecture.md § 15.AM) : un établissement par base, et son code UAI est obligatoire.
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Nom de l'établissement"), "placeholder": N_("ex: Collège Jean Jaurès")})
    student_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de rentrée des élèves")})
    student_end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de sortie des élèves")})

    # --- Données communes de l'établissement (PARAMETRES/UAJ du flux STS) ---
    # Toutes alimentées par l'import STS quand la case « Données communes de l'établissement »
    # est cochée (voir wizard_sts_import.py). `name` reçoit DENOM_PRINC, `long_name` DENOM_COMPL.
    long_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, info={"label": N_("Dénomination complète"), "placeholder": N_("ex: Collège Jean Jaurès de Paris")})
    sigle: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Sigle"), "placeholder": N_("ex: CLG")})

    # --- Coordonnées ---
    address: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, info={"label": N_("Adresse")})
    city_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_cities.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Commune")})
    zip_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Code postal")})
    po_box: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Boîte postale")})
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Téléphone")})

    # Limites de poids pédagogique (matières lourdes), max_pedagogic_weight_per_day/_morning/_afternoon : ajoutés par le module timetable_base.

    city: Mapped[Optional["RefCity"]] = relationship("RefCity")
    # PAS de collections inverses vers teachers, divisions, classrooms, courses ni periods : elles
    # existaient, elles ont été retirées. Le moteur générique expose toute relation `uselist` comme
    # un champ `<relation>_ids` du modèle — la fiche Établissement se retrouvait donc à déclarer
    # cinq collections entières, dont les cours de tout l'établissement, et le frontend chargeait
    # leurs options FK à chaque affichage du panneau (voir App.vue, watch sur activeAdminModel).
    # Le sens qui porte le métier est l'autre : c'est `Teacher.school_id` qui rattache, et les
    # écrans listent les enseignants d'un établissement en filtrant sur ce champ.
    # La suppression en cascade ne dépend pas de ces relations non plus : elle parcourt les clés
    # étrangères et leur `ondelete=` (voir CRUDMixin._cascade_delete_dependents, §15.H).

    @constrains("student_start_date", "student_end_date")
    def _align_period_calendars(self, db):
        """Les calendriers de périodes suivent la rentrée et la sortie des élèves (period.py)."""
        from backend.app.modules.base_school.models.period import align_period_calendars

        align_period_calendars(db, self, self.student_start_date, self.student_end_date)

    @classmethod
    def test_class_method(cls, db, multiplier: int):
        # Volontairement NON décorée @requires_access — voir test_access_control.py::TestRpcGuard,
        # exercice du refus par défaut pour toute méthode RPC non décorée.
        return db.query(cls).count() * multiplier

    @requires_access("write")
    def test_instance_method(self, db, prefix: str):
        return f"{prefix} {self.name}"
