from sqlalchemy import Boolean, Integer, String
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy


class RefAccompanimentProjectType(Base):
    """Dispositif d'accompagnement personnalisé (PPRE, PAP, PPS, PAI, ULIS, UPE2A...). Nomenclature
    livrée par base_school_french (data/ref_accompaniment_project_types.json), propriété de
    l'établissement ensuite — même patron que RefRegime/RefLegalGuardian."""

    __tablename__ = "ref_accompaniment_project_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Dispositif")})
    # Le dispositif justifie un emploi du temps individuel (ULIS, UPE2A, PPS) : seuls ces projets
    # sont proposés comme motif d'une ligne d'emploi du temps aménagé (spec.md, « Élèves détachés et
    # aménagements d'emploi du temps »). PAP, PAI, PPRE aménagent la pédagogie, pas l'emploi du temps.
    # Sans effet sur l'assistant d'affectation des élèves aux classes.
    has_timetable_adjustment: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false(),
        info={"label": N_("Porte un emploi du temps aménagé")},
    )
