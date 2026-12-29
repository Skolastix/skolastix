from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_

class Material(Base):
    __tablename__ = "materials"

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — voir Teacher pour le
    # commentaire complet, même patron mutualisé sur les 7 ressources liées à un cours.
    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_material",
        },
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code du matériel"), "placeholder": N_("ex: IPAD")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Nom du matériel"), "placeholder": N_("ex: Valise iPad Pro")})
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, info={"label": N_("Quantité disponible"), "min": 1, "max": 500})

    # Cours qui utilisent ce matériel (même table d'association que Course.materials) : exposé pour
    # l'onglet « Cours » de la fiche, en consultation.
    courses = relationship("Course", secondary="course_materials", back_populates="materials", info={"copy": False, "label": N_("Cours")})

    # Relations de navigation
    # Noter que l'association avec les sessions se fait via session_materials (Many-to-Many)
