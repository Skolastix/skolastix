"""
Encart « Pris en compte par le calcul » des assistants « Placement automatique » et « Optimiser
l'emploi du temps » (spec.md BR-006 « Choix du mode » et BR-007 « Application », transparence) :
ce que le calcul va appliquer, sans que l'assistant ne le modifie jamais.

Un seul encart pour la demi-pension et les sites distants : les deux évaluent les classes avec le
même mode, résolu par `resolve_half_board_mode_with_reason`, et l'ancienne présentation en deux
paragraphes répétait donc deux fois la même liste d'établissements. Les établissements qui
partagent un mode et une raison tiennent sur une ligne.

HTML produit pour un champ `type: "html"` : toute valeur interpolée est échappée (`esc`), et la mise
en forme passe par les classes partagées du widget `html` de la fiche (HtmlField.vue : `form-callout`, `form-callout-title`,
`is-warning` — architecture.md, « Encart ») et par `data-icon`, le nom d'une icône du jeu commun
(frontend, icons.ts) que l'interface pose en tête de ligne : jamais un style ni un dessin écrits ici.
"""
from __future__ import annotations

import json
from urllib.parse import quote

from sqlalchemy.orm import Session

from backend.app.modules.timetable_base.models.half_board import (
    EVALUATION_MODE_DIVISION,
    EVALUATION_MODE_STUDENTS,
    half_board_balance_enabled,
)
from backend.app.modules.timetable_solver.models.half_board_collection import (
    half_board_rules_triggered,
    resolve_half_board_mode_with_reason,
    students_without_regime_warning,
)
from backend.app.modules.timetable_solver.models.sites_collection import (
    courses_without_site_ids,
    site_rules_triggered,
)


def solver_context_html(db: Session) -> str:
    """L'encart, ou une chaîne vide si ni la demi-pension ni les sites ne comptent dans le calcul."""
    from backend.app.core.html_text import esc
    from backend.app.core.i18n import _, ngettext
    from backend.app.modules.base_school.models.school import School

    half_board = half_board_rules_triggered(db)
    sites = site_rules_triggered(db)
    if not half_board and not sites:
        return ""

    mode_labels = {EVALUATION_MODE_DIVISION: _("par classe"), EVALUATION_MODE_STUDENTS: _("par élèves")}
    # (mode, raison) -> établissements, dans l'ordre des noms ; plus les avertissements par établissement.
    groups: dict[tuple[str, str], list[str]] = {}
    warnings: list[str] = []
    for school in db.query(School).order_by(School.name).all():
        mode, reason = resolve_half_board_mode_with_reason(db, school)
        groups.setdefault((mode, reason), []).append(school.name)
        if half_board:
            warning = students_without_regime_warning(db, school, mode)
            if warning:
                warnings.append(f"{esc(school.name)} : {esc(warning)}")

    if half_board and sites:
        prefix = _("Demi-pension et trajets entre sites : classes évaluées")
    elif half_board:
        prefix = _("Demi-pension : classes évaluées")
    else:
        prefix = _("Trajets entre sites : classes évaluées")
    parts = []
    for (mode, reason), names in groups.items():
        mode_html = "<b>" + esc(mode_labels[mode]) + "</b>"
        parts.append(_("{mode} pour {schools} ({reason})", mode=mode_html, schools=esc(", ".join(names)), reason=esc(reason)))
    # Couverts dès que la demi-pension compte (la ligne parle d'abord d'elle), repère sinon.
    mode_icon = "utensils" if half_board else "map-pin"
    lines = [f'<p data-icon="{mode_icon}">{esc(prefix)} {" ; ".join(parts)}</p>']
    lines += [f'<p class="is-warning" data-icon="alert-triangle">{warning}</p>' for warning in warnings]

    if half_board:
        balance = _("Équilibrage des services : activé.") if half_board_balance_enabled(db) else _("Équilibrage des services : désactivé.")
        link = '<a href="/settings_root/system_settings_setting">' + esc(_("Régler ces paramètres")) + "</a>"
        lines.append(f'<p data-icon="scale">{esc(balance)} {link}</p>')

    if sites:
        unknown_ids = courses_without_site_ids(db)
        if unknown_ids:
            unknown = len(unknown_ids)
            message = ngettext(
                "{count} cours n'a pas de site connu : il n'est pas soumis aux temps de trajet.",
                "{count} cours n'ont pas de site connu : ils ne sont pas soumis aux temps de trajet.",
                unknown, count=unknown,
            )
            # La liste des cours filtrée sur ces cours : un domaine dans l'URL (`?domain=`, lu par
            # urlState.ts au chargement, comme tout lien profond), qu'on retire du filtre de la liste.
            domain = quote(json.dumps([["id", "in", unknown_ids]], separators=(",", ":")))
            href = f"/timetable_root/courses_setting/courses_list_tab?domain={domain}"
            link = f'<a href="{esc(href)}">' + esc(_("Voir les cours")) + "</a>"
            lines.append(f'<p class="is-warning" data-icon="alert-triangle">{esc(message)} {link}</p>')

    title = f'<p class="form-callout-title">{esc(_("Pris en compte par le calcul"))}</p>'
    return f'<div class="form-callout">{title}{"".join(lines)}</div>'
