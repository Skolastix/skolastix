"""
Génération en masse des Course à partir de la répartition Service/ServiceRepartition/Alignment
saisie en Pré-rentrée. Convention de nommage : tout modèle de wizard (TransientModel + logique
métier associée) est préfixé wizard_ (voir architecture.md), regroupé dans un seul fichier plutôt
que scindé logique/modèle.
"""
from typing import TYPE_CHECKING, Optional

from sqlalchemy.orm import Session

from backend.app.core.html_text import callout_html, esc
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import (
    PartitionSpecialType,
    find_or_create_group,
    find_or_create_partition,
)
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_preparation.models.service_planning import (
    Alignment,
    RepartitionGroupType,
    RepartitionPeriodicity,
)

if TYPE_CHECKING:
    # Vu avec ce que ce module ajoute au modèle (core/modules/extension.py, « Typage »).
    from backend.app.modules.timetable_preparation.models.service_planning import ServicePlanning as Service
else:
    from backend.app.modules.base_school.models.service import Service

# Noms de cours placés cités dans la confirmation de « Générer les cours » ; au-delà, « … et N autres ».
_PLACED_NAMES_SHOWN = 10


def _dedup_ids(ids) -> list:
    seen = set()
    ordered = []
    for i in ids:
        if i not in seen:
            seen.add(i)
            ordered.append(i)
    return ordered


def _week_type_for(periodicity) -> str:
    return "W" if periodicity == RepartitionPeriodicity.WEEKLY else "Q"


def _courses_from_alignment(db: Session, alignment: Alignment) -> list[dict]:
    """
    Un Course composé par occurrence de répartition, agrégeant les ressources de tous les
    services alignés liés à une Division (un service lié à un Group est exclu de l'agrégation,
    non géré pour l'instant) — sans class_part_ids/group_ids, gérés lors de la décomposition
    manuelle (voir Alignment, docstring).
    """
    division_services = [s for s in alignment.services if s.group_id is None]
    if not division_services:
        return []

    teacher_ids = _dedup_ids(t.id for s in division_services for t in s.teachers)
    division_ids = _dedup_ids(s.division_id for s in division_services if s.division_id is not None)
    subject_ids = {s.subject_id for s in division_services}
    subject_id = next(iter(subject_ids)) if len(subject_ids) == 1 else None

    school_id = None
    if division_ids:
        division = db.get(Division, division_ids[0])
        school_id = division.school_id if division else None
    if school_id is None:
        return []

    template_service = division_services[0]
    vals_list = []
    for repartition in template_service.repartitions:
        # occurrence_count (séances/élève/semaine) x group_count (groupes parallèles) = nombre
        # réel de Course à générer, depuis leur séparation (plan Volet B) — group_count vaut 1
        # pour un Alignment composé de services FULL_CLASS/SPLIT non REDUCED (voir _repartition_signature).
        for _index in range(repartition.occurrence_count * repartition.group_count):
            vals_list.append({
                "school_id": school_id,
                "subject_id": subject_id,
                "is_composed": True,
                "teacher_ids": teacher_ids,
                "division_ids": division_ids,
                "duration_minutes": repartition.duration_minutes,
                "week_type": _week_type_for(repartition.periodicity),
                "weighting_coefficient_id": template_service.weighting_coefficient_id,
                **WizardCourseGeneration._course_vals_from_service(template_service),
            })
    return vals_list


def _school_id_for_group(db: Session, group_id: int) -> Optional[int]:
    """
    school_id d'un Group : dérivé de la Division de n'importe laquelle de ses ClassPart (un Group
    de spécialité peut couvrir plusieurs divisions, mais toutes appartiennent au même
    établissement — voir architecture.md § 21).
    """
    from backend.app.modules.base_school.models.group import Group
    group = db.get(Group, group_id)
    if not group or not group.class_parts:
        return None
    partition = group.class_parts[0].partition
    division = partition.division if partition else None
    return division.school_id if division else None


def _courses_from_group_service(db: Session, service: Service) -> list[dict]:
    """
    Cours simples issus d'un Service non aligné directement lié à un Group déjà constitué (cas
    des groupes de spécialité, voir architecture.md § 21) — la population est
    déjà figée par le Group, aucune dérivation de partition/sous-groupe supplémentaire ici
    (contrairement à _courses_from_service, dont le Group est dérivé d'une Division source).
    """
    # Appelée pour un service lié à un groupe seulement (`_courses_from_service`).
    assert service.group_id is not None
    school_id = _school_id_for_group(db, service.group_id)
    if school_id is None:
        return []

    teacher_ids = [t.id for t in service.teachers]
    is_co_teaching = len(teacher_ids) > 1

    vals_list = []
    for repartition in service.repartitions:
        if repartition.group_type != RepartitionGroupType.FULL_CLASS:
            raise ValueError(
                _("Un Service directement lié à un Group ne peut porter que des répartitions de type "
                "Classe entière (FULL_CLASS) : le Group représente déjà la population cible, un "
                "dédoublement/effectif réduit supplémentaire n'est pas géré.")
            )
        base_vals = {
            "school_id": school_id,
            "subject_id": service.subject_id,
            "teacher_ids": teacher_ids,
            "is_co_teaching": is_co_teaching,
            "duration_minutes": repartition.duration_minutes,
            "week_type": _week_type_for(repartition.periodicity),
            "weighting_coefficient_id": service.weighting_coefficient_id,
            **WizardCourseGeneration._course_vals_from_service(service),
            "group_ids": [service.group_id],
        }
        for _occurrence in range(repartition.occurrence_count):
            vals_list.append(dict(base_vals))
    return vals_list


def _courses_from_service(db: Session, service: Service) -> list[dict]:
    """Cours simples issus d'un Service non aligné et lié à une Division (voir group_type)."""
    if service.group_id is not None:
        return _courses_from_group_service(db, service)

    school_id = None
    division = db.get(Division, service.division_id) if service.division_id else None
    if division:
        school_id = division.school_id
    if school_id is None:
        return []

    teacher_ids = [t.id for t in service.teachers]
    is_co_teaching = len(teacher_ids) > 1

    vals_list = []
    for repartition in service.repartitions:
        base_vals = {
            "school_id": school_id,
            "subject_id": service.subject_id,
            "teacher_ids": teacher_ids,
            "is_co_teaching": is_co_teaching,
            "duration_minutes": repartition.duration_minutes,
            "week_type": _week_type_for(repartition.periodicity),
            "weighting_coefficient_id": service.weighting_coefficient_id,
            **WizardCourseGeneration._course_vals_from_service(service),
        }

        if repartition.group_type == RepartitionGroupType.FULL_CLASS:
            for _index in range(repartition.occurrence_count):
                vals_list.append({**base_vals, "division_ids": [service.division_id]})
            continue

        # SPLIT/REDUCED : groups_need vient directement de group_count (calculé et stocké, voir
        # ServiceRepartition/_sync_reduced_pool) — plus de validation de divisibilité, occurrence_count
        # et group_count varient désormais indépendamment (plan Volet B).
        groups_need = repartition.group_count
        if repartition.group_type == RepartitionGroupType.SPLIT:
            partition = find_or_create_partition(db, service.division_id, "", special_type=PartitionSpecialType.HALF_ALPHA)
        elif repartition.group_type == RepartitionGroupType.REDUCED:
            subject = db.get(Subject, service.subject_id)
            partition = find_or_create_partition(db, service.division_id, subject.name if subject else "", part_count=groups_need)
        else:
            raise ValueError(f"Type de répartition non géré : {repartition.group_type}")

        group_pool = [find_or_create_group(db, [cp.id], service.subject_id) for cp in partition.class_parts]
        for i in range(repartition.occurrence_count * groups_need):
            vals_list.append({**base_vals, "group_ids": [group_pool[i % groups_need].id]})

    return vals_list


def generate_courses_from_services(db: Session) -> dict:
    """
    Point d'entrée : supprime tous les Course existants puis régénère l'intégralité à partir des
    Alignment et des Service non alignés (voir _courses_from_alignment/_courses_from_service).
    """
    # Compte TOUS les Course (top-level + enfants) — même métrique que WizardCourseGeneration.read()
    # (info_html), pour que "N cours existants seront supprimés" et "N supprimés" coïncident. La
    # boucle de suppression elle-même ne parcourt que les cours de haut niveau : supprimer un
    # parent cascade déjà vers ses enfants (FK ondelete=CASCADE), qu'il ne faut donc pas supprimer
    # une seconde fois individuellement.
    deleted_count = db.query(Course).count()
    for course in db.query(Course).filter(Course.parent_id.is_(None)).all():
        course.delete(db)

    vals_list = []
    for alignment in db.query(Alignment).all():
        vals_list.extend(_courses_from_alignment(db, alignment))
    for service in db.query(Service).filter(Service.alignment_id.is_(None)).all():
        vals_list.extend(_courses_from_service(db, service))

    for vals in vals_list:
        Course.create(db, vals)

    return {"generated_count": len(vals_list), "deleted_count": deleted_count}


class WizardCourseGeneration(TransientModel):
    @classmethod
    def _course_vals_from_service(cls, service, **kwargs) -> dict:
        """
        Valeurs propres aux modules, recopiées du Service d'origine sur chaque cours généré —
        point d'extension : un module qui ajoute un champ au cours et au service (ex.
        timetable_french, exclusion de la remontée STS) surcharge cette méthode avec super().
        """
        return {}

    """
    Wizard (voir __actions__) qui régénère tous les Course à partir de la répartition des
    services — enregistrement singleton (id=1 fixe, pas de liste), voir ui.json.
    """
    __tablename__ = "wizard_course_generations"
    _fields = ["id", "info_html", "placed_count", "confirm_placed"]
    # Label non vide (espace) : un label "" retombe sur la clé du champ comme libellé affiché
    # (App.vue, `prop.title || key` — "" est falsy en JS), ce qu'on veut justement éviter pour un
    # simple bloc de texte formaté qui n'a pas besoin d'étiquette.
    _field_info = {
        "info_html": {"type": "html", "label": " ", "readOnly": True},
        "placed_count": {"type": "integer", "label": N_("Cours placés"), "readOnly": True},
        "confirm_placed": {"type": "boolean", "label": N_("Je confirme : les cours placés quitteront la grille")},
    }
    __actions__ = [{
        "id": "generate_courses",
        "label": N_("Générer les cours"),
        "type": "wizard",
        "steps": [
            {
                "id": "confirm",
                "title": N_("Confirmation"),
                "fields": [
                    {"key": "info_html", "type": "html", "label": " "},
                    # Confirmation explicite des cours placés qui vont disparaître (P8 de
                    # proposition_pre_rentree.md) : la case n'apparaît que s'il y en a, et le
                    # serveur refuse de générer sans elle (rpc_generate_courses).
                    {"key": "confirm_placed", "type": "boolean", "label": N_("Je confirme : les cours placés quitteront la grille"),
                     "invisible": [["placed_count", "=", 0]]},
                ],
                "submitLabel": N_("Générer les cours"),
                "rpc": "rpc_generate_courses",
                "rpcParams": {"confirm_placed": "confirm_placed"},
            },
            {
                "id": "result",
                "title": N_("Résultat"),
                "isLast": True,
                "fields": [{"key": "result_html", "type": "html", "label": " "}],
                "submitLabel": N_("Fermer"),
            },
        ],
    }]

    def __init__(self, id, info_html, placed_count=0, confirm_placed=False):
        self.id = id
        self.info_html = info_html
        self.placed_count = placed_count
        self.confirm_placed = confirm_placed

    @staticmethod
    def _placed_courses(db: Session) -> list:
        """Cours placés dans la grille : tous disparaissent à la génération, leur placement avec eux."""
        return db.query(Course).filter(Course.timeslot_id.isnot(None)).order_by(Course.id).all()

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        count = db.query(Course).count()
        placed = cls._placed_courses(db)
        html = "<p>" + _("Les cours vont être générés à partir de la répartition des services.") + "</p>"
        if count > 0:
            html += "<p><strong>" + ngettext(
                "{count} cours existant(s) seront supprimés.", "{count} cours existant(s) seront supprimés.",
                count, count=count,
            ) + "</strong></p>"
        if placed:
            # Un cours par séance de la semaine : les noms identiques sont regroupés (« × 4 »).
            names: dict[str, int] = {}
            for course in placed:
                names[course.display_name] = names.get(course.display_name, 0) + 1
            shown = list(names.items())[:_PLACED_NAMES_SHOWN]
            items = "".join("<li>" + esc(name) + (f" (× {n})" if n > 1 else "") + "</li>" for name, n in shown)
            rest = len(placed) - sum(n for _name, n in shown)
            if rest:
                items += "<li>" + esc(ngettext("… et {count} autre.", "… et {count} autres.", rest, count=rest)) + "</li>"
            html += callout_html("warning", "<p><strong>" + esc(ngettext(
                "Dont {count} cours déjà placé : il quittera la grille, son placement sera perdu.",
                "Dont {count} cours déjà placés : ils quitteront la grille, leur placement sera perdu.",
                len(placed), count=len(placed),
            )) + "</strong></p><ul>" + items + "</ul>")
        return [cls(id=1, info_html=html, placed_count=len(placed))]

    @requires_access("write")
    def rpc_generate_courses(self, db: Session, confirm_placed: bool = False) -> dict:
        placed_count = len(self._placed_courses(db))
        if placed_count and not confirm_placed:
            raise ValueError(ngettext(
                "{count} cours est déjà placé : cochez la confirmation pour générer quand même.",
                "{count} cours sont déjà placés : cochez la confirmation pour générer quand même.",
                placed_count, count=placed_count,
            ))
        result = generate_courses_from_services(db)
        html = "<p>" + _(
            "<strong>{generated} cours générés</strong> ({deleted} supprimés).",
            generated=result["generated_count"], deleted=result["deleted_count"],
        ) + "</p>"
        # mutated_resources : lu par GenericWizard.vue à la fermeture pour rafraîchir le cache
        # navigateur des Course (ex: le visualiseur emploi du temps affiché derrière la popin) —
        # la ressource propre du wizard (wizard_course_generations) n'est pas ce qui a réellement
        # été modifié en base.
        return {"result_html": html, "mutated_resources": ["courses"]}
