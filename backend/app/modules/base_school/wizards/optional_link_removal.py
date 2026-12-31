"""
Assistant « Supprimer les liens facultatifs » (spec.md § 6bis ; proposition_pre_rentree.md, P10,
lot 5, étape 3), ouvert depuis Ressources › Classes › Actions sur les classes sélectionnées, comme
« Éditer › Supprimer les liens facultatifs » d'EDT.

Un lien entre parties est **facultatif** s'il a été posé par l'application (« créé
automatiquement ») et qu'aucun élève n'est inscrit aujourd'hui dans les deux parties : rien ne
justifie alors d'interdire leurs cours en même temps. Un lien saisi à la main est une décision de
l'utilisateur et reste ; un lien qui a des élèves en commun est obligatoire. Les liens sont ôtés un
par un par `ClassPartLink.delete`, qui revérifie les élèves en commun.

À lancer une fois les élèves dans leurs groupes : avant, « vous seul savez quels liens sont
inutiles » (Index). « Répartir les élèves dans les groupes » le propose aussi en option.
"""
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core.html_text import esc
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPartLink, common_student_counts


def link_summary(db: Session, division_ids) -> dict:
    """Par classe : ses liens, ceux qui sont facultatifs, ceux saisis à la main, ceux qui ont des
    élèves en commun — une requête pour les liens, une pour les élèves en commun."""
    links = db.query(ClassPartLink).filter(ClassPartLink.division_id.in_(list(division_ids or []))).all()
    counts = common_student_counts(db, [(link.class_part_a_id, link.class_part_b_id) for link in links])
    summary: dict = {}
    for link in links:
        entry = summary.setdefault(link.division_id, {"total": 0, "optional": [], "manual": 0, "with_students": 0})
        entry["total"] += 1
        if counts.get((link.class_part_a_id, link.class_part_b_id)):
            entry["with_students"] += 1
        elif not link.is_system_generated:
            entry["manual"] += 1
        else:
            entry["optional"].append(link)
    return summary


def remove_optional_links(db: Session, division_ids) -> int:
    """Ôte les liens facultatifs de ces classes ; rend leur nombre."""
    removed = 0
    for entry in link_summary(db, division_ids).values():
        for link in entry["optional"]:
            link.delete(db)
            removed += 1
    return removed


INTRO = N_(
    "<p>Ôte, dans les classes sélectionnées, les liens entre parties qu'aucun élève commun ne "
    "justifie : les cours de ces parties pourront avoir lieu en même temps. Seuls les liens créés "
    "automatiquement sont concernés ; un lien saisi à la main, ou qui a des élèves en commun, est "
    "gardé.</p><p>À lancer une fois les élèves répartis dans leurs groupes : avant, vous seul savez "
    "quels liens sont inutiles.</p>"
)


class WizardOptionalLinkRemoval(TransientModel):
    """Enregistrement singleton (id=1 fixe), ouvert sur la sélection de la liste des classes."""
    __tablename__ = "wizard_optional_link_removals"
    _fields = ["id", "info_html", "preview_rows", "result_html"]
    _field_info = {
        "info_html": {"type": "html", "label": " ", "readOnly": True},
        "preview_rows": {"label": N_("Liens par classe"), "type": "text", "widget": "list_preview", "readOnly": True},
        "result_html": {"type": "html", "label": " ", "readOnly": True},
    }
    __actions__ = [{
        "id": "remove_optional_links",
        "label": N_("Supprimer les liens facultatifs"),
        "type": "wizard",
        "steps": [
            {
                "id": "intro",
                "title": N_("Présentation"),
                "fields": [{"key": "info_html", "type": "html", "label": None}],
                "submitLabel": N_("Prévisualiser"),
                "rpc": "rpc_preview",
                "rpcParams": {"division_ids": "active_ids"},
            },
            {
                "id": "review",
                "title": N_("Aperçu"),
                "fields": [
                    {
                        "key": "preview_rows", "label": N_("Liens par classe"), "type": "text",
                        "widget": "list_preview", "fullWidth": True,
                        "widgetParams": {
                            "columns": [
                                {"key": "division_label", "label": N_("Classe"), "width": 120},
                                {"key": "total", "label": N_("Liens"), "width": 80},
                                {"key": "optional", "label": N_("Facultatifs, ôtés"), "width": 130},
                                {"key": "with_students", "label": N_("Avec élèves en commun"), "width": 170},
                                {"key": "manual", "label": N_("Saisis à la main"), "width": 130},
                            ],
                            "listConfig": {"editableInline": False, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
                        },
                    },
                ],
                "submitLabel": N_("Supprimer les liens facultatifs"),
                "rpc": "rpc_remove",
                "rpcParams": {"division_ids": "active_ids"},
            },
            {
                "id": "result",
                "title": N_("Résultat"),
                "isLast": True,
                "fields": [{"key": "result_html", "type": "html", "label": None}],
                "submitLabel": N_("Fermer"),
            },
        ],
    }]

    def __init__(self, id=1, info_html="", preview_rows=None, result_html=""):
        self.id = id
        self.info_html = info_html
        self.preview_rows = preview_rows or []
        self.result_html = result_html

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        return [cls(id=1, info_html=_(INTRO))]

    @staticmethod
    def _division_ids(division_ids) -> list:
        if not division_ids:
            raise ValueError(_("Sélectionnez au moins une classe dans la liste."))
        return list(division_ids)

    @requires_access("read")
    def rpc_preview(self, db: Session, division_ids=None, **kwargs) -> dict:
        ids = self._division_ids(division_ids)
        summary = link_summary(db, ids)
        rows = []
        for division in db.query(Division).filter(Division.id.in_(ids)).order_by(Division.code).all():
            entry = summary.get(division.id, {"total": 0, "optional": [], "manual": 0, "with_students": 0})
            rows.append({"id": division.id, "division_label": division.code, "total": entry["total"],
                         "optional": len(entry["optional"]), "with_students": entry["with_students"], "manual": entry["manual"]})
        return {"preview_rows": rows}

    @requires_access("write")
    def rpc_remove(self, db: Session, division_ids=None, **kwargs) -> dict:
        removed = remove_optional_links(db, self._division_ids(division_ids))
        html = "<p>" + esc(ngettext("{count} lien facultatif ôté.", "{count} liens facultatifs ôtés.", removed, count=removed)) + "</p>"
        return {"result_html": html, "mutated_resources": ["class_part_links", "divisions"]}
