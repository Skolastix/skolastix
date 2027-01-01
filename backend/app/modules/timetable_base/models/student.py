"""
L'élève et le projet d'accompagnement dans l'emploi du temps (module timetable_base) : les lignes
d'emploi du temps aménagé (élève détaché dans un cours, cours non suivi — voir
student_course_adjustment.py). Ajoutées à `Student` et `StudentAccompanimentProject` du module
base_school.
"""
from typing import TYPE_CHECKING, Optional

from sqlalchemy.orm import Session, object_session, relationship

from backend.app.core.html_text import esc
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import batch_value, exposed, requires_access
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.student import Student, StudentAccompanimentProject


def _adjustment_columns(with_project: bool) -> list:
    columns = [
        {"key": "course_id", "label": N_("Cours"), "editable": True},
        {"key": "mode", "label": N_("Mode"), "editable": True},
    ]
    if with_project:
        # Seulement les projets de l'élève de la fiche (`domain` d'Odoo, utils/fieldExpressions.ts).
        columns.append({
            "key": "accompaniment_project_id", "label": N_("Dispositif"), "resource": "student_accompaniment_projects", "editable": True,
            "domain": [["student_id", "=", {"field": "parent.id"}]],
        })
    columns += [
        {"key": "begin_date", "label": N_("Date de début"), "editable": True},
        {"key": "end_date", "label": N_("Date de fin"), "editable": True},
        {"key": "state", "label": N_("État"), "readOnly": True},
        {"key": "comment", "label": N_("Commentaire"), "editable": True},
    ]
    return columns


# Lignes passées en grisé (`decoration-muted` d'Odoo), texte du bouton d'ajout.
_ADJUSTMENT_LIST_OPTIONS = {
    "decorations": {"muted": [["state", "=", "past"]]},
    "createText": N_("Ajouter un aménagement"),
}


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _StudentExtension = Student
else:
    _StudentExtension = ModelExtension


class StudentTimetable(_StudentExtension):
    __extends__ = Student

    @exposed(info={
        # Pas `readOnly` : la liste désactiverait ses boutons « Affecter » ; son contenu n'est de
        # toute façon pas modifiable (listConfig ci-dessous), et un champ calculé n'est jamais
        # écrit (clean_payload l'écarte).
        "after": None, "label": N_("Cours sans accompagnant"), "fullWidth": True,
        "help": N_("Cours que l'élève suit sans aucun de ses accompagnants, avec les accompagnants disponibles à ce moment-là : d'abord les siens, puis les autres."),
        "widget": "list_preview",
        "widgetParams": {
            "columns": [
                {"key": "course_label", "label": N_("Cours"), "width": "30%"},
                {"key": "slot_label", "label": N_("Créneau"), "width": "25%"},
                {"key": "staff_label", "label": N_("Accompagnant disponible"), "width": "25%"},
                {"key": "origin", "label": N_("Origine"), "width": "20%"},
            ],
            "listConfig": {
                "editableInline": False, "disableAdd": True, "disableDelete": True, "disableEditModal": True,
                "allowMultiSelect": False,
                "rowActions": [{"id": "assign", "label": N_("Affecter"), "icon": "check", "method": "rpc_assign_staff_to_course"}],
            },
        },
    })
    @property
    def unaccompanied_courses(self) -> list:
        from backend.app.modules.timetable_base.models.accompaniment import unaccompanied_rows
        db = object_session(self)
        return unaccompanied_rows(db, self) if db else []

    @requires_access("write")
    def rpc_assign_staff_to_course(self, db: Session, row: dict) -> dict:
        """Action de ligne « Affecter » (liste des cours sans accompagnant) : ajoute l'accompagnant
        aux personnels du cours — contrôle générique des ressources compris."""
        from backend.app.modules.timetable_base.models.accompaniment import assign_staff
        from backend.app.modules.timetable_base.models.course import Course
        course = db.get(Course, int(row["course_id"]))
        if course is None:
            raise ValueError(_("Cours introuvable."))
        assign_staff(db, course, int(row["staff_id"]))
        return {"status": "ok", "mutated": ["courses", "student_accompaniment_projects"]}

    @requires_access("read")
    def timetable(self, db: Session) -> dict:
        """
        Emploi du temps effectif de l'élève pour le filtre « Élèves » du visualiseur et l'onglet
        « Emploi du temps » de sa fiche, avec les règles de l'emploi du temps imprimé (spec.md) :
        morceaux réellement suivis, « partiel » pour un cours partiellement remplacé, cours non
        suivis absents, à la date du jour (ou au premier jour de l'année scolaire).

        Méthode de LECTURE appelée par le mécanisme générique
        (`POST /api/generic/students/{id}/call/timetable`, décision n° 13 du suivi de l'audit
        d'architecture) : l'appel générique lit l'élève avec le filtre de lecture du moteur de droits
        (404 `NOT_FOUND` hors de portée) et exige le droit de lecture de `students` ; le droit de
        lecture des cours est vérifié ici, comme le faisait l'ancienne route
        `GET /api/timetable/students/{id}/timetable`.
        """
        from backend.app.core.access_control import require_model_access
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.student_timetable import fragment_rows, timetable_date
        require_model_access(db, Course, "read")
        on_date = timetable_date(db)
        return {
            "date": on_date.isoformat(),
            "student": {
                "id": self.id,
                "name": self.display_name,
                "division": self.division.display_name if self.division else None,
                "groups": sorted(cp.display_name for cp in self.class_parts),
            },
            "fragments": fragment_rows(db, self, on_date),
        }

    # Emploi du temps EFFECTIF de l'élève, aménagements compris (reports/timetable.py).
    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_student",
        },
    ]

    course_adjustments = relationship(
        "StudentCourseAdjustment", foreign_keys="StudentCourseAdjustment.student_id", passive_deletes="all",
        order_by="StudentCourseAdjustment.begin_date", overlaps="student",
        info={
            "after": None,
            "label": N_("Emploi du temps aménagé"),
            "help": N_("Détaché : l'élève suit ce cours, qui remplace ceux de sa classe sur la plage commune. Non suivi : il ne suit pas ce cours de sa classe."),
            "widgetParams": {
                "columns": _adjustment_columns(with_project=True),
                **_ADJUSTMENT_LIST_OPTIONS,
            },
        },
    )


_PLAN_COLUMNS = [
    {"key": "course_label", "label": N_("Cours"), "width": 200, "readOnly": True},
    {"key": "slot_label", "label": N_("Créneau"), "width": 160, "readOnly": True},
    {"key": "staff_label", "label": N_("Accompagnant"), "width": 160, "readOnly": True},
]


def _plan_list(key: str, label: str, apply_label: str) -> dict:
    return {
        "key": key, "label": label, "type": "text", "widget": "list_preview", "fullWidth": True,
        "widgetParams": {
            "columns": _PLAN_COLUMNS + [{"key": "apply", "label": apply_label, "type": "boolean", "width": 90}],
            "listConfig": {"editableInline": True, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
        },
    }


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _StudentAccompanimentProjectExtension = StudentAccompanimentProject
else:
    _StudentAccompanimentProjectExtension = ModelExtension


class StudentAccompanimentProjectTimetable(_StudentAccompanimentProjectExtension):
    __extends__ = StudentAccompanimentProject

    # Action « Affecter les accompagnants aux cours » (spec.md, « Accompagnants (AESH) ») : aperçu,
    # puis application des lignes cochées. Les retraits sont proposés décochés, jamais automatiques.
    __actions__ = [{
        "id": "assign_accompaniment",
        "label": N_("Affecter les accompagnants aux cours"),
        "type": "wizard",
        "icon": "fa-user-check",
        "steps": [
            {
                "id": "preview",
                "title": N_("1. Calcul"),
                "fields": [{"key": "accompaniment_intro_html", "type": "html", "label": " "}],
                "submitLabel": N_("Calculer"),
                "rpc": "rpc_preview_accompaniment",
            },
            {
                "id": "review",
                "title": N_("2. Affectations proposées"),
                "fields": [
                    {"key": "accompaniment_summary_html", "type": "html", "label": " "},
                    _plan_list("accompaniment_additions", N_("Affectations"), N_("Affecter")),
                    {"key": "accompaniment_skipped_html", "type": "html", "label": " "},
                    _plan_list("accompaniment_removals", N_("Retraits proposés"), N_("Retirer")),
                ],
                "submitLabel": N_("Appliquer"),
                "rpc": "rpc_apply_accompaniment",
                "rpcParams": {"additions": "accompaniment_additions", "removals": "accompaniment_removals"},
            },
            {
                "id": "result",
                "title": N_("3. Résultat"),
                "isLast": True,
                "fields": [{"key": "accompaniment_result_html", "type": "html", "label": " "}],
                "submitLabel": N_("Fermer"),
            },
        ],
    }]

    def _period_dependents(self) -> list:
        """Lignes d'emploi du temps aménagé rattachées au projet, en plus de ses accompagnants (voir
        StudentAccompanimentProject.save_confirmations) — détachables : elles gardent leurs dates."""
        mode_labels = {"DETACHED": _("détaché"), "NOT_FOLLOWED": _("non suivi")}
        return super()._period_dependents() + [(
            "line", list(self.course_adjustments), True,
            lambda line: f"{line.course.display_name if line.course else '?'} — {mode_labels.get(getattr(line.mode, 'value', line.mode), '')}",
        )]

    def update(self, db: Session, vals: dict, **kwargs):
        """Après un changement de dates, les détachements qui suivent le projet (dates vides) ne
        doivent pas créer de conflit d'élève détaché (deux cours en même temps)."""
        result = super().update(db, vals, **kwargs)
        if "start_date" in vals or "end_date" in vals:
            for line in self.course_adjustments:
                line._check_detached_conflicts(db)
        return result

    # Suivi des heures d'accompagnement : quatre champs calculés EN LOT par une seule méthode
    # (`@exposed(batch=…)`, architecture.md § 5.H) — une page de projets en quelques requêtes, et la
    # même méthode pour un projet seul (`batch_value`). Recalculé à chaque lecture, jamais stocké :
    # la valeur dépend du jour (accompagnants actifs, aménagements en cours).

    @classmethod
    def _compute_accompaniment_hours(cls, db: Session, records: list, fields) -> dict:
        from backend.app.modules.timetable_base.models.accompaniment import accompaniment_hours_batch
        hours = accompaniment_hours_batch(db, records)
        values: dict = {field: {} for field in fields}
        for project, project_hours in zip(records, hours):
            notified = project.notified_accompaniment_minutes
            computed = {
                "course_minutes": project_hours.course_minutes,
                "accompanied_minutes": project_hours.accompanied_minutes,
                "unaccompanied_course_count": len(project_hours.unaccompanied_course_ids),
                "below_notification": bool(notified) and project_hours.accompanied_minutes < notified,
            }
            for field in fields:
                values[field][project.id] = computed[field]
        return values

    @classmethod
    def _search_unaccompanied_course_count(cls, db: Session, operator: str, value) -> list:
        """Recherche du nombre de cours sans accompagnant (décision n° 20 du suivi de l'audit) : le
        calcul de la colonne, en lot, pour tous les projets lisibles, comparé en Python — le point à
        traiter « Projets d'accompagnement dont des cours n'ont aucun accompagnant » et son lien
        « Ouvrir » (`> 0`) se servent au serveur."""
        from backend.app.core.models.computed_search import search_by_values
        return search_by_values(cls, db, "unaccompanied_course_count", operator, value)

    @exposed(batch="_compute_accompaniment_hours", info={"after": None, "label": N_("Heures de cours"), "type": "duration", "readOnly": True, "help": N_("Heures hebdomadaires de l'élève, aménagements compris (moyenne des semaines A et B). Zéro sans accompagnant actif.")})
    @property
    def course_minutes(self) -> int:
        return batch_value(self, "course_minutes", 0)

    @exposed(batch="_compute_accompaniment_hours", info={"after": "course_minutes", "label": N_("Heures accompagnées"), "type": "duration", "readOnly": True, "help": N_("Part des heures de cours où au moins un accompagnant actif du projet est affecté au cours.")})
    @property
    def accompanied_minutes(self) -> int:
        return batch_value(self, "accompanied_minutes", 0)

    @exposed(batch="_compute_accompaniment_hours", search="_search_unaccompanied_course_count",
             info={"after": "accompanied_minutes", "label": N_("Cours sans accompagnant"), "type": "number", "readOnly": True})
    @property
    def unaccompanied_course_count(self) -> int:
        return batch_value(self, "unaccompanied_course_count", 0)

    @exposed(batch="_compute_accompaniment_hours", info={"after": "unaccompanied_course_count", "label": N_("En dessous de la notification"), "type": "boolean", "readOnly": True, "help": N_("Heures accompagnées inférieures aux heures notifiées.")})
    @property
    def below_notification(self) -> bool:
        return batch_value(self, "below_notification", False)

    @exposed(info={"after": None, "label": " ", "type": "html", "readOnly": True, "hidden": True})
    @property
    def accompaniment_intro_html(self) -> str:
        from datetime import date as _date

        from backend.app.modules.timetable_base.models.accompaniment import active_staff_links
        links = active_staff_links(self, _date.today())
        if not links:
            return "<p>" + esc(_("Aucun accompagnant actif aujourd'hui sur ce projet : ajoutez-en un dans « Accompagnants ».")) + "</p>"
        names = ", ".join(esc(link.non_teaching_staff.display_name) for link in links)
        return "<p>" + esc(_("Accompagnants actifs aujourd'hui :")) + f" <strong>{names}</strong>.</p><p>" + esc(_("Le calcul propose de les affecter aux cours que l'élève suit, sans rien écrire.")) + "</p>"

    @requires_access("write")
    def rpc_preview_accompaniment(self, db: Session) -> dict:
        from backend.app.modules.timetable_base.models.accompaniment import accompaniment_plan, plan_rows
        plan = accompaniment_plan(db, self)
        summary = ngettext("{count} affectation proposée.", "{count} affectations proposées.", len(plan["additions"]), count=len(plan["additions"]))
        if plan["skipped"]:
            items = "".join(f"<li>{esc(e['course'].display_name)} : {esc(e['reason'])}</li>" for e in plan["skipped"])
            skipped_html = "<p><strong>" + esc(ngettext("{count} cours laissé de côté :", "{count} cours laissés de côté :", len(plan["skipped"]), count=len(plan["skipped"]))) + f"</strong></p><ul>{items}</ul>"
        else:
            skipped_html = ""
        return {
            "accompaniment_summary_html": f"<p>{esc(summary)}</p>",
            "accompaniment_additions": plan_rows(plan["additions"], True),
            "accompaniment_skipped_html": skipped_html,
            "accompaniment_removals": plan_rows(plan["removals"], False),
        }

    @requires_access("write")
    def rpc_apply_accompaniment(self, db: Session, additions: Optional[list] = None, removals: Optional[list] = None) -> dict:
        from backend.app.modules.timetable_base.models.accompaniment import assign_staff, unassign_staff
        from backend.app.modules.timetable_base.models.course import Course
        done, errors, removed = 0, [], 0
        for row in additions or []:
            if not row.get("apply"):
                continue
            course = db.get(Course, int(row["course_id"]))
            try:
                assign_staff(db, course, int(row["staff_id"]))
                done += 1
            except ValueError as error:
                errors.append(f"{row.get('course_label')} : {error}")
        for row in removals or []:
            if not row.get("apply"):
                continue
            course = db.get(Course, int(row["course_id"]))
            unassign_staff(db, course, int(row["staff_id"]))
            removed += 1
        html = "<p>" + esc(ngettext("{count} affectation faite.", "{count} affectations faites.", done, count=done)) + "</p>"
        if removed:
            html += "<p>" + esc(ngettext("{count} retrait fait.", "{count} retraits faits.", removed, count=removed)) + "</p>"
        if errors:
            html += "<ul>" + "".join(f"<li>{esc(e)}</li>" for e in errors) + "</ul>"
        return {"accompaniment_result_html": html}

    course_adjustments = relationship(
        "StudentCourseAdjustment", back_populates="accompaniment_project", passive_deletes="all",
        order_by="StudentCourseAdjustment.begin_date",
        info={
            "after": None,
            "label": N_("Emploi du temps aménagé"),
            "widgetParams": {
                "columns": _adjustment_columns(with_project=False),
                **_ADJUSTMENT_LIST_OPTIONS,
            },
        },
    )
