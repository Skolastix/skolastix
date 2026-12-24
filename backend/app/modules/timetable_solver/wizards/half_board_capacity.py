"""
Assistant « Répartir la capacité également » (Paramètres › Demi-pension, spec.md §0ter) : propose,
pour chaque service qui accueille les classes, une capacité égale au plus grand nombre, sur la
semaine, d'élèves comptés ce jour-là divisé par le nombre de services ouverts ce jour-là, arrondi au
supérieur. Les élèves sont comptés comme dans le calcul (mode « par classe » ou « par élèves » de
chaque établissement, voir half_board_collection.py). Rien n'est écrit avant la confirmation, et rien
du tout quand aucun élève n'est compté (élèves sans régime, effectifs prévisionnels vides) : une
capacité de 1 n'aurait aucun sens.
"""
import math

from sqlalchemy.orm import Session

from backend.app.core.html_text import esc
from backend.app.core.i18n import _, N_
from backend.app.core.models.base import TransientModel, requires_access


def proposed_capacity(db: Session) -> tuple[int, list[tuple[int, int, int]]]:
    """(capacité proposée, [(jour, élèves comptés, services ouverts), ...]) ; 0 sans service."""
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.timetable_base.models.half_board import HalfBoardService
    from backend.app.modules.timetable_solver.models.half_board_collection import gather_half_board_data

    services = [s for s in db.query(HalfBoardService).all() if s.for_divisions]
    if not services:
        return 0, []
    data = gather_half_board_data(db, [], db.query(Division).all())
    rows, proposal = [], 0
    for day in range(1, 8):
        open_count = sum(1 for s in services if day in (s.days_of_week or []))
        if not open_count:
            continue
        seats = sum(p.seats_by_day[day] for p in data.profiles)
        rows.append((day, seats, open_count))
        proposal = max(proposal, math.ceil(seats / open_count))
    return proposal, rows


class WizardHalfBoardCapacity(TransientModel):
    __tablename__ = "wizard_half_board_capacities"
    _fields = ["id", "info_html", "result_html"]
    _field_info = {
        "info_html": {"type": "html", "label": " ", "readOnly": True},
        "result_html": {"type": "html", "label": " ", "readOnly": True},
    }
    __actions__ = [{
        "id": "distribute_capacity",
        "label": N_("Répartir la capacité également"),
        "type": "wizard",
        "steps": [
            {
                "id": "preview",
                "title": N_("Capacité proposée"),
                "submitLabel": "Appliquer",
                "rpc": "rpc_apply",
                "rpcParams": {},
                "fields": [{"key": "info_html", "type": "html", "label": " "}],
            },
            {
                "id": "result",
                "title": N_("Résultat"),
                "isLast": True,
                "fields": [{"key": "result_html", "type": "html", "label": " "}],
                "submitLabel": "Fermer",
            },
        ],
    }]

    def __init__(self, id, info_html=None, result_html=None):
        self.id = id
        self.info_html = info_html
        self.result_html = result_html

    @classmethod
    def read(cls, db: Session, domain: dict = None, limit: int = None, offset: int = None):
        from backend.app.modules.timetable_base.models.time_utils import day_of_week_label
        proposal, rows = proposed_capacity(db)
        if not rows:
            html = "<p>" + esc(_("Aucun service n'accueille les classes : rien à répartir.")) + "</p>"
        elif proposal <= 0:
            html = (
                "<p>" + esc(_("Aucun élève n'est compté pour la demi-pension : rien à répartir, les capacités ne changeront pas.")) + "</p>"
                + "<p>" + esc(_("En mode « par élèves », seuls les demi-pensionnaires et internes sont comptés : renseignez le régime des élèves, ou passez l'établissement en mode « par classe » (Paramètres › Demi-pension › Évaluation des classes). En mode « par classe », renseignez l'effectif prévisionnel des classes.")) + "</p>"
            )
        else:
            items = "".join(
                f"<li>{esc(day_of_week_label(day))} : {seats} {esc(_('élèves'))}, {count} {esc(_('service(s)'))}</li>"
                for day, seats, count in rows
            )
            html = (
                "<p>" + esc(_("Élèves comptés chaque jour (comme dans le calcul) :")) + f"</p><ul>{items}</ul>"
                + "<p>" + esc(_("Capacité proposée pour chaque service qui accueille les classes : {n} élèves.", n=proposal)) + "</p>"
            )
        return [cls(id=1, info_html=html)]

    @requires_access("write")
    def rpc_apply(self, db: Session) -> dict:
        from backend.app.modules.timetable_base.models.half_board import HalfBoardService
        proposal, rows = proposed_capacity(db)
        if proposal <= 0:
            html = "<p>" + esc(_("Aucun élève n'est compté pour la demi-pension : aucune capacité modifiée.")) + "</p>"
            return {"result_html": html}
        updated = 0
        if rows:
            for service in db.query(HalfBoardService).all():
                if service.for_divisions:
                    service.update(db, {"capacity": proposal})
                    updated += 1
        html = "<p>" + esc(_("{count} service(s) mis à jour.", count=updated)) + "</p>"
        return {"result_html": html, "mutated_resources": ["half_board_services"]}
