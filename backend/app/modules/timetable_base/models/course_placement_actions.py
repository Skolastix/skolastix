"""
Placement à la main d'un cours (grille d'emploi du temps) : méthodes de `Course`, appelées par le
mécanisme générique des méthodes (`POST /api/generic/courses/{id}/call/<méthode>` pour un cours,
`POST /api/generic/courses/call/<méthode>` pour plusieurs), comme toute action d'un modèle — audit
d'architecture GEN-5, architecture.md § 18.F.

Elles remplacent les six routes de `/api/timetable` (`PUT courses/{id}`, `place-displacing`,
`swap`, `swap-weeks`, `restore-places`, `reset`), qui n'existaient que pour renvoyer un 409
enrichi de la liste des cours gênants et répétaient le même bloc `try/except/rollback`. Ce que ces
routes faisaient à la main est désormais fait une fois pour toutes :

- **droits** : `@requires_access("write")` (droit d'écriture sur le modèle), lecture filtrée du
  cours visé par l'appel générique (404 hors de portée), `update()` qui vérifie le domaine
  d'écriture de chaque cours modifié ; les autres cours d'un geste sont lus par `Course.read()`
  (`_readable`) ;
- **conflit** : `PlacementConflictError` (409 `PLACEMENT_CONFLICT`, `details.conflicts` et
  `details.course`), traduite par le gestionnaire unique (core/error_handlers.py) ;
- **tout ou rien** : une erreur annule toute la transaction (l'appel générique d'une méthode
  d'instance fait `rollback` ; `get_db` aussi), jamais d'état intermédiaire enregistré ;
- **jeton d'écriture et mode exclusif** : ceux de toute route du routeur générique
  (`check_write_token`, garde-fou `before_flush`).

Chaque méthode rend `{"status": "success", "courses": [...]}` : les cours touchés et leurs enfants,
sérialisés comme le reste de l'API générique (`serialize_execution_result`, noms des liens lus en
lot), que la grille remplace dans ses données.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Iterable, Optional, cast

from sqlalchemy.orm import Session

from backend.app.core.errors import RecordNotFoundError
from backend.app.core.i18n import _
from backend.app.core.models.base import requires_access

if TYPE_CHECKING:
    from sqlalchemy.orm import Mapped

    from backend.app.core.models.base import CRUDMixin
    from backend.app.modules.timetable_base.models.course import Course

    # Pour mypy, le mixin a le CRUD du socle (`read`, `update`, `id`) ; à l'exécution, il n'est que
    # la première base de `Course`, qui l'apporte.
    _PlacementBase = CRUDMixin
else:
    _PlacementBase = object

# Champs qu'un geste de la grille peut changer d'un coup (« Placer », retirer, épingler, salle,
# semaine, durée à la souris). Tout autre champ passe par la fiche du cours (PATCH générique).
PLACEMENT_FIELDS = ("timeslot_id", "is_pinned", "classroom_requirement_ids", "week_type", "duration_minutes")


def _week(course: "Course") -> Any:
    return getattr(course.week_type, "value", course.week_type)


def _with_children(courses: Iterable["Course"]) -> list["Course"]:
    """Les cours touchés et leurs enfants (ils suivent le créneau du parent), sans doublon."""
    seen: set[int] = set()
    records: list["Course"] = []
    for course in courses:
        for item in [course, *course.children]:
            if item.id not in seen:
                seen.add(item.id)
                records.append(item)
    return records


def _result(courses: Iterable["Course"]) -> dict:
    return {"status": "success", "courses": _with_children(courses)}


def _as_course(record: "CoursePlacementActions") -> "Course":
    """Le cours lui-même : ce mixin n'est la base que de `Course` (pour mypy, qui ne le sait pas)."""
    return cast("Course", record)


class CoursePlacementActions(_PlacementBase):
    """Gestes de la grille, en méthodes de `Course` (voir la docstring du fichier)."""

    if TYPE_CHECKING:
        # Colonnes de `Course` que lisent les méthodes ci-dessous (pour mypy seulement).
        is_pinned: Mapped[bool]
        timeslot_id: Mapped[Optional[int]]

    @classmethod
    def _readable(cls, db: Session, course_id: int) -> "Course":
        """Cours lu avec le filtre de lecture du moteur de droits (404 `NOT_FOUND` hors de portée)."""
        items = cls.read(db, domain={"id": course_id})
        if not items:
            raise RecordNotFoundError(_("Cours non trouvé"))
        return items[0]

    @requires_access("write")
    def set_placement(self, db: Session, **vals: Any) -> dict:
        """
        Place, retire (`timeslot_id: null`), épingle, change la salle, la semaine ou la durée d'un
        cours (glisser-déposer, Fiche T, bords du cours). Seulement les champs de
        `PLACEMENT_FIELDS` ; un chevauchement lève `PLACEMENT_CONFLICT`.
        """
        unknown = sorted(set(vals) - set(PLACEMENT_FIELDS))
        if unknown:
            raise ValueError(_("Champs non modifiables depuis la grille : {fields}.", fields=", ".join(unknown)))
        if vals:
            self.update(db, vals)
        return _result([_as_course(self)])

    @requires_access("write")
    def place_displacing(self, db: Session, timeslot_id: int, displace_ids: list[int],
                         week_type: Optional[str] = None, duration_minutes: Optional[int] = None,
                         values: Optional[dict[str, Any]] = None) -> dict:
        """
        Retire de la grille les cours qui gênent, puis place celui-ci, en une seule transaction (tout
        ou rien : jamais d'état intermédiaire enregistré). Un cours épinglé n'est jamais retiré. S'il
        reste un conflit, rien n'est enregistré et `PLACEMENT_CONFLICT` liste les cours qui gênent
        encore.

        `values` : les autres champs d'une fiche dont l'enregistrement a été refusé pour
        chevauchement (formulaire générique, Fiche T, liste — spec.md, « La même fenêtre, d'où que
        vienne le refus »). Ils sont écrits avec la place, par le même `update()` et dans la même
        transaction : validés comme par le PATCH générique (`form_update_values` : schéma de mise à
        jour, nettoyage, champs d'un module désactivé), puis droits d'écriture, `@constrains`, champs
        stockés. Une erreur sur l'un d'eux n'enregistre rien, pas même le retrait des cours gênants.
        La place demandée (`timeslot_id`, `week_type`, `duration_minutes`) l'emporte sur la même clé
        de `values`.
        """
        displaced = [type(self)._readable(db, other_id) for other_id in dict.fromkeys(displace_ids) if other_id != self.id]
        pinned = [other.display_name for other in displaced if other.is_pinned]
        if pinned:
            raise ValueError(_("Impossible de retirer un cours épinglé : déverrouillez-le d'abord ({names}).", names=", ".join(pinned)))
        vals: dict[str, Any] = {}
        if values:
            # Validées AVANT tout retrait : une valeur mal formée est refusée sans rien toucher.
            from backend.app.core.api.generic import form_update_values
            vals.update(form_update_values(db, self, values))
        vals["timeslot_id"] = timeslot_id
        if week_type:
            vals["week_type"] = week_type
        if duration_minutes:
            vals["duration_minutes"] = duration_minutes
        for other in displaced:
            other.update(db, {"timeslot_id": None})
        self.update(db, vals)
        return _result([_as_course(self), *displaced])

    @requires_access("write")
    def swap_with(self, db: Session, other_id: int, timeslot_id: int, week_type: Optional[str] = None) -> dict:
        """
        Échange deux cours, en une seule transaction : celui-ci prend la place visée (créneau et, pour
        un cours non hebdomadaire, semaine), le cours qui l'occupait prend l'ancienne place de celui-ci
        (créneau et semaine), ou retourne parmi les cours à placer si celui-ci n'était pas placé.
        Rien n'est enregistré si l'un des deux placements est impossible.
        """
        other = type(self)._readable(db, other_id)
        if self.is_pinned or other.is_pinned:
            raise ValueError(_("Impossible d'échanger un cours épinglé : déverrouillez-le d'abord."))
        old_timeslot_id = self.timeslot_id
        old_week = _week(_as_course(self))
        vals: dict[str, Any] = {"timeslot_id": timeslot_id}
        if week_type:
            vals["week_type"] = week_type
        other_vals: dict[str, Any] = {"timeslot_id": old_timeslot_id}
        # Le cours déplacé reprend la semaine de l'ancienne place, s'ils sont tous deux en quinzaine.
        if old_timeslot_id is not None and old_week in ("A", "B") and _week(other) in ("A", "B"):
            other_vals["week_type"] = old_week
        other.update(db, {"timeslot_id": None})
        self.update(db, vals)
        if old_timeslot_id is not None:
            other.update(db, other_vals)
        return _result([_as_course(self), other])

    @classmethod
    @requires_access("write")
    def swap_weeks(cls, db: Session, course_ids: list[int]) -> dict:
        """
        « Inverser A et B » : les cours en semaine A passent en B et inversement, en une seule
        transaction (spec.md, « Échanger les semaines A et B »). Changer les semaines une par une est
        impossible : le premier changement mettrait deux cours d'une paire dans la même semaine, ce que
        le contrôle de chevauchement refuse. Les cours sont donc retirés, puis replacés avec l'autre
        semaine. Seulement des cours placés, en semaine A ou B, non épinglés.
        """
        courses = [cls._readable(db, course_id) for course_id in dict.fromkeys(course_ids)]
        if len(courses) < 2:
            raise ValueError(_("Sélectionnez au moins deux cours en semaine A et B."))
        for course in courses:
            if course.timeslot_id is None or _week(course) not in ("A", "B"):
                raise ValueError(_("Seuls des cours placés en semaine A ou B peuvent échanger leurs semaines ({name}).", name=course.display_name))
            if course.is_pinned:
                raise ValueError(_("Impossible de changer la semaine d'un cours épinglé : déverrouillez-le d'abord."))
        places = {c.id: (c.timeslot_id, "B" if _week(c) == "A" else "A") for c in courses}
        for course in courses:
            course.update(db, {"timeslot_id": None})
        for course in courses:
            timeslot_id, week = places[course.id]
            course.update(db, {"timeslot_id": timeslot_id, "week_type": week})
        return _result(courses)

    @classmethod
    @requires_access("write")
    def restore_places(cls, db: Session, places: list[dict]) -> dict:
        """
        « Annuler » d'une notification de la grille (spec.md, « Annuler un geste sur la grille ») :
        remet des cours à la place qu'ils avaient avant le geste — `[{id, timeslot_id, week_type,
        duration_minutes}]` —, en une seule transaction. Les cours sont d'abord tous retirés, puis
        remis : un échange s'annule ainsi sans chevauchement intermédiaire. Un cours épinglé depuis
        n'est pas touché ; un conflit (la grille a changé depuis) n'enregistre rien.
        """
        by_id: dict[int, dict] = {}
        for place in places:
            try:
                by_id[int(place["id"])] = {
                    "timeslot_id": place.get("timeslot_id"),
                    "week_type": str(place["week_type"]),
                    "duration_minutes": int(place["duration_minutes"]),
                }
            except (KeyError, TypeError, ValueError):
                raise ValueError(_("Place de cours illisible : {place}.", place=place))
        courses = [cls._readable(db, course_id) for course_id in by_id]
        pinned = [c.display_name for c in courses if c.is_pinned]
        if pinned:
            raise ValueError(_("Impossible d'annuler : un cours a été épinglé depuis ({names}).", names=", ".join(pinned)))
        for course in courses:
            if course.timeslot_id is not None:
                course.update(db, {"timeslot_id": None})
        for course in courses:
            place = by_id[course.id]
            course.update(db, {"week_type": place["week_type"], "duration_minutes": place["duration_minutes"]})
        for course in courses:
            place = by_id[course.id]
            if place["timeslot_id"] is not None:
                course.update(db, {"timeslot_id": place["timeslot_id"]})
        return _result(courses)

    @classmethod
    @requires_access("write")
    def reset_placements(cls, db: Session) -> dict:
        """
        « Réinitialiser » la grille : tous les cours retirés et désépinglés. Porte sur TOUS les cours :
        refusée si le droit d'écriture est restreint à une partie d'entre eux
        (`require_model_access`, architecture.md § 18.F).
        """
        from sqlalchemy import select

        from backend.app.core.access_control import require_model_access

        require_model_access(db, cls, "write")
        for course in db.execute(select(cls)).scalars().unique().all():
            course.update(db, {"timeslot_id": None, "is_pinned": False})
        return {"status": "success"}
