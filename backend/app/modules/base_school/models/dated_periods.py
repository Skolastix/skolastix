"""
Lignes datées qui suivent la période d'un enregistrement parent (spec.md, « Élèves détachés et
aménagements d'emploi du temps », § « Dates qui suivent le projet ») : lignes d'emploi du temps
aménagé et accompagnants d'un projet d'accompagnement.

Une ligne sans dates propres prend celles du parent : elle suit sans rien à actualiser. Une ligne qui
a ses propres dates peut être touchée quand le parent change de dates ; on propose alors, par le
mécanisme générique de confirmation à l'enregistrement (`save_confirmations`, architecture.md) :

| Situation de la ligne | Choix proposés (défaut en premier) |
|---|---|
| Dans la nouvelle période, une borne égale à l'ancienne borne du parent | décaler, garder |
| Déborde de la nouvelle période | raccourcir, détacher du parent (ou supprimer) |
| Entièrement hors de la nouvelle période | supprimer, détacher du parent |
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from backend.app.core.i18n import _

SHIFT, KEEP, SHRINK, DETACH, DELETE = "shift", "keep", "shrink", "detach", "delete"


def _choice(value: str) -> dict:
    labels = {
        SHIFT: _("Décaler avec le projet"),
        KEEP: _("Garder ses dates"),
        SHRINK: _("Raccourcir à la nouvelle période"),
        DETACH: _("Détacher du projet"),
        DELETE: _("Supprimer"),
    }
    return {"value": value, "label": labels[value]}


def _fmt(day: Optional[date]) -> str:
    return day.strftime("%d/%m/%Y") if day else "…"


def classify(begin: Optional[date], end: Optional[date], old_begin, old_end, new_begin, new_end, can_detach: bool) -> Optional[tuple[str, list]]:
    """(situation, choix) pour une ligne aux dates propres `begin`/`end` (None : celle du parent),
    ou None si la ligne n'est pas touchée."""
    if begin is None and end is None:
        return None
    effective_begin = begin or new_begin
    effective_end = end or new_end
    outside = (effective_end and new_begin and effective_end < new_begin) or (effective_begin and new_end and effective_begin > new_end)
    if outside:
        return _("entièrement hors de la nouvelle période"), [DELETE] + ([DETACH] if can_detach else [])
    overflow = (begin and new_begin and begin < new_begin) or (end and new_end and end > new_end)
    if overflow:
        return _("déborde de la nouvelle période"), [SHRINK] + ([DETACH] if can_detach else [DELETE])
    follows_old = (begin and old_begin and begin == old_begin and new_begin != old_begin) or (end and old_end and end == old_end and new_end != old_end)
    if follows_old:
        return _("une de ses bornes était celle du projet"), [SHIFT, KEEP]
    return None


def period_change_items(dependents: list, old_begin, old_end, new_begin, new_end) -> list:
    """
    Effets à confirmer pour un changement de période du parent. `dependents` : liste de
    `(préfixe de clé, lignes, peut_détacher, libellé(ligne))`.
    """
    items = []
    for prefix, lines, can_detach, label in dependents:
        for line in lines:
            found = classify(line.begin_date, line.end_date, old_begin, old_end, new_begin, new_end, can_detach)
            if found is None:
                continue
            situation, choices = found
            items.append({
                "key": f"{prefix}:{line.id}",
                "label": f"{label(line)} ({_fmt(line.begin_date)} – {_fmt(line.end_date)})",
                "detail": situation,
                "choices": [_choice(value) for value in choices],
                "default": choices[0],
            })
    return items


def apply_period_change(db, line, answer: str, old_begin, old_end, new_begin, new_end, detach_field: Optional[str]) -> None:
    """Applique le choix fait pour une ligne (après la mise à jour du parent)."""
    if answer == KEEP:
        return
    if answer == DELETE:
        line.delete(db)
        return
    if answer == DETACH and detach_field:
        vals = {detach_field: None}
        # Une ligne détachée garde ses dates ; une borne qui suivait le parent est figée à sa valeur.
        if line.begin_date is None:
            vals["begin_date"] = old_begin or new_begin
        if line.end_date is None and (old_end or new_end):
            vals["end_date"] = old_end or new_end
        line.update(db, vals)
        return
    vals = {}
    if answer == SHIFT:
        if line.begin_date and old_begin and line.begin_date == old_begin:
            vals["begin_date"] = new_begin
        if line.end_date and old_end and line.end_date == old_end:
            vals["end_date"] = new_end
    elif answer == SHRINK:
        if line.begin_date and new_begin and line.begin_date < new_begin:
            vals["begin_date"] = new_begin
        if line.end_date and new_end and line.end_date > new_end:
            vals["end_date"] = new_end
    if vals:
        line.update(db, vals)


def outside_lines(dependents: list, new_begin, new_end) -> list:
    """Lignes dont les dates propres sortent encore de la période du parent."""
    found = []
    for _prefix, lines, _can_detach, label in dependents:
        for line in lines:
            if (line.begin_date and new_begin and line.begin_date < new_begin) or (line.end_date and new_end and line.end_date > new_end):
                found.append(label(line))
    return found


def coerce_date(value) -> Optional[date]:
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])

