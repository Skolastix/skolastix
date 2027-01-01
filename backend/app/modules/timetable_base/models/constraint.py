import enum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, CheckConstraint, Column, Enum, Float, ForeignKey, Integer, String
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_, _, format_duration, ngettext
from backend.app.core.models.base import Base, exposed, onchange

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.timetable_base.models.course import Course


class WeeklyOrderEnum(str, enum.Enum):
    NONE = "NONE"
    A_BEFORE_B = "a_before_b"
    B_BEFORE_A = "b_before_a"

class MaxSeparationEnum(str, enum.Enum):
    NONE = "NONE"
    SUCCESSIVE_DAYS = "successive_days"
    SUCCESSIVE_HALF_DAYS = "successive_half_days"

class GroupCourseOrderEnum(str, enum.Enum):
    NONE = "NONE"
    GROUP_BEFORE = "GROUP_BEFORE"
    GROUP_AFTER = "GROUP_AFTER"
    GROUP_BEFORE_OR_AFTER = "GROUP_BEFORE_OR_AFTER"
    GROUP_BEFORE_OR_AFTER_FORTNIGHT = "GROUP_BEFORE_OR_AFTER_FORTNIGHT"

class CourseToCourseConstraintType(str, enum.Enum):
    FORCE_SAME_SCOPE = 'FORCE_SAME_SCOPE'
    FORBID_SAME_SCOPE = 'FORBID_SAME_SCOPE'
    ORDER = 'ORDER'
    FORBID_CONSECUTIVE = 'FORBID_CONSECUTIVE'

class CourseToCourseConstraintScope(str, enum.Enum):
    SLOT = 'SLOT'
    DAY = 'DAY'
    HALF_DAY = 'HALF_DAY'
    QUINZAINE = 'QUINZAINE'
    CUSTOM_HALF_DAYS = 'CUSTOM_HALF_DAYS'

# Libellé et aide de la case « Pause déjeuner non exigée » (spec.md BR-006), partagés par la colonne
# ci-dessous et par les champs liés qui l'exposent sur l'enseignant et la classe (teacher.py,
# division.py) : un champ lié ne reprend pas le libellé de sa cible.
HALF_BOARD_EXEMPT_INFO = {
    "label": N_("Pause déjeuner non exigée"),
    "help": N_("Si coché, le calcul ne garantit plus à cette ressource une pause déjeuner : elle peut avoir cours pendant tous les services de demi-pension d'une même journée. Exemple : un enseignant qui ne travaille que le matin.\n- **Impact** : lève une règle stricte du calcul ; sans effet si aucun service de demi-pension n'est paramétré."),
}

# Libellés et aides des maximums de changements de site (spec.md BR-007), partagés comme
# HALF_BOARD_EXEMPT_INFO avec les champs liés de l'enseignant et de la classe.
SITE_CHANGES_PER_DAY_INFO = {
    "label": N_("Changements de site max par jour"),
    "help": N_("Nombre maximum de changements de site dans une journée : passer d'un cours sur un site à un cours sur un autre site. Vide : pas de limite ; 0 : aucun changement. Le temps de trajet entre deux sites s'applique dans tous les cas."),
    "min": 0, "max": 20,
}
SITE_CHANGES_PER_WEEK_INFO = {
    "label": N_("Changements de site max par semaine"),
    "help": N_("Nombre maximum de changements de site sur toute la semaine. Vide : pas de limite."),
    "min": 0, "max": 100,
}

# Ressources dont la fiche montre une colonne de ResourceConstraint (info["resources"], voir
# HasResourceConstraint).
_TEACHER_AND_DIVISION = ("Teacher", "Division")
_TEACHER_ONLY = ("Teacher",)


class ResourceConstraint(Base):
    __tablename__ = "resource_constraints"
    # Jamais dupliqué seul (architecture.md § 15.AM) : une ligne de contraintes par ressource.
    __copyable__ = False
    # Une ligne par ressource (audit GEN-6 points 2 et 3) : la base l'impose désormais.
    _unique = [
        ("uq_resource_constraints_resource", ("resource_type", "resource_id"),
         N_("Cette ressource a déjà sa ligne de contraintes horaires.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resource_type: Mapped[str] = mapped_column(String(30), nullable=False) # 'Teacher', 'Division', 'Classroom'
    resource_id: Mapped[int] = mapped_column(Integer, nullable=False, info={"label": N_("ID ressource")})

    # Attributs Profs et Classes (Teacher / Division). `resources` : les ressources dont la fiche
    # montre la colonne, par un champ lié généré (`HasResourceConstraint`, plus bas) ;
    # `related_info` : libellé et bornes de ce champ lié, quand ils diffèrent de ceux de la colonne
    # (sans elle, le champ lié reprend le libellé et l'aide de la colonne). Ajouter une contrainte
    # horaire à l'enseignant ou à la classe, c'est ajouter ici une colonne marquée.
    max_hours_per_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True, info={"min": 0, "label": N_("Heures max par jour"), "help": N_("Nombre maximum d'heures travaillées par jour."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Max Heures par Jour"), "min": 0, "max": 12, "step": "0.5"}})
    max_hours_per_am: Mapped[Optional[float]] = mapped_column(Float, nullable=True, info={"min": 0, "label": N_("Heures max matin"), "help": N_("Nombre maximum d'heures travaillées en matinée (avant 12h)."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Max Heures par Matinée"), "min": 0, "max": 8, "step": "0.5"}})
    max_hours_per_pm: Mapped[Optional[float]] = mapped_column(Float, nullable=True, info={"min": 0, "label": N_("Heures max après-midi"), "help": N_("Nombre maximum d'heures travaillées l'après-midi (après 12h)."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Max Heures par Après-midi"), "min": 0, "max": 8, "step": "0.5"}})
    max_presence_days_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Jours de présence max"), "help": N_("Nombre maximum de jours de présence par semaine."), "resources": _TEACHER_ONLY, "related_info": {"label": N_("Max Jours Présence par Semaine"), "min": 0, "max": 6}})
    max_presence_hours_per_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True, info={"min": 0, "label": N_("Amplitude horaire max par jour"), "help": N_("Nombre maximum d'heures écoulées entre le premier et le dernier cours de la journée."), "resources": _TEACHER_ONLY, "related_info": {"label": N_("Max Heures Présence par Jour"), "min": 0, "max": 12, "step": "0.5"}})
    late_start_days_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Nombre de jours avec arrivée tardive"), "help": N_("Garantit de ne pas commencer avant l'heure définie."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Jours de démarrage tardif par Semaine"), "min": 0, "max": 6}})
    late_start_time: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, info={"label": N_("Heure d'arrivée tardive"), "help": N_("Heure minimum pour commencer, ex: 09:00"), "placeholder": "09:00", "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Heure de démarrage au plus tôt"), "type": "time", "placeholder": N_("ex: 08h30")}})
    early_end_days_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Nombre de jours avec départ anticipé"), "help": N_("Garantit de terminer au plus tard à l'heure définie."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Jours de fin précoce par Semaine"), "min": 0, "max": 6}})
    early_end_time: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, info={"label": N_("Heure de départ anticipé"), "help": N_("Heure maximum pour terminer, ex: 16:30"), "placeholder": "16:30", "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Heure de fin au plus tard"), "type": "time", "placeholder": N_("ex: 16h30")}})
    min_free_days_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Jours libres garantis"), "help": N_("Nombre minimum de jours sans aucun cours dans la semaine."), "resources": _TEACHER_ONLY, "related_info": {"label": N_("Jours libres minimum par Semaine"), "min": 0, "max": 6}})
    min_free_half_days_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Demi-journées libres garanties"), "help": N_("Nombre minimum de demi-journées sans aucun cours dans la semaine."), "resources": _TEACHER_ONLY, "related_info": {"label": N_("Demi-jours libres minimum par Semaine"), "min": 0, "max": 12}})
    max_worked_am_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Matins travaillés max"), "help": N_("Nombre maximum de matinées avec au moins un cours."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Max Matinées travaillées par Semaine"), "min": 0, "max": 6}})
    max_worked_pm_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Après-midis travaillés max"), "help": N_("Nombre maximum d'après-midis avec au moins un cours."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Max Après-midis travaillées par Semaine"), "min": 0, "max": 6}})
    only_one_half_day_per_day: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, info={"label": N_("N'avoir cours qu'une demi-journée par jour"), "help": N_("Si coché, la ressource ne travaillera jamais le matin et l'après-midi le même jour."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Ne travailler qu'une demi-journée par jour")}})
    max_gap_hours_per_week: Mapped[Optional[int]] = mapped_column(Integer, default=2, info={"min": 0, "label": N_("Heures de trou tolérées par semaine"), "help": N_("Nombre d'heures creuses tolérées entre deux cours sur une semaine complète."), "resources": _TEACHER_AND_DIVISION, "related_info": {"label": N_("Max heures creuses (trous) par Semaine"), "min": 0, "max": 20}})

    # Demi-pension (spec.md BR-006) : dispense la ressource de la règle « un service libre » (un
    # enseignant qui ne travaille que le matin, une classe d'externes). Sans service, sans effet.
    half_board_exempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={**HALF_BOARD_EXEMPT_INFO, "resources": _TEACHER_AND_DIVISION})

    # Sites distants (spec.md BR-007, règle 2) : nombre maximal de changements de site, propre à
    # chaque enseignant et à chaque classe (pas de valeur par défaut globale). Vide : pas de limite.
    max_site_changes_per_day: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={**SITE_CHANGES_PER_DAY_INFO, "resources": _TEACHER_AND_DIVISION})
    max_site_changes_per_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={**SITE_CHANGES_PER_WEEK_INFO, "resources": _TEACHER_AND_DIVISION})

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : « Contraintes de Prof Dupont » — la ressource
        visée par le couple (type, identifiant)."""
        from backend.app.modules.timetable_base.models.resource_names import resource_display_name
        resource = resource_display_name(self, self.resource_type, self.resource_id)
        return _("Contraintes de {resource}", resource=resource) if resource else str(self.id or "")


# --- Lignes de contraintes d'une ressource (audit d'architecture GEN-6 point 3, BACK-2) -----------

#: Nom de la relation vers la ligne de contraintes, sur chaque ressource qui en a une.
CONSTRAINT_RELATION = "constraint_record"


def resource_constraint_columns(resource_type: str) -> list:
    """Colonnes de ResourceConstraint montrées par la fiche de `resource_type` (info["resources"]),
    dans l'ordre de la table."""
    return [column for column in ResourceConstraint.__table__.columns if resource_type in (column.info or {}).get("resources", ())]


def _related_info(column) -> dict:
    """Libellé, aide et bornes du champ lié qui montre `column` sur la fiche de la ressource."""
    info = column.info or {}
    if "related_info" in info:
        return dict(info["related_info"])
    return {key: value for key, value in info.items() if key not in ("resources", "related_info")}


def _column_default(column):
    default = getattr(column.default, "arg", None)
    return None if callable(default) else default


def _constraint_members(target: type, resource_type: str) -> dict:
    """
    Membres qu'une ressource reçoit de `HasResourceConstraint` : la relation vers sa ligne de
    contraintes, un champ lié par colonne marquée pour son type, et la création de la ligne.
    """
    from sqlalchemy import and_
    from sqlalchemy.orm import foreign
    from sqlalchemy.orm.attributes import set_committed_value

    from backend.app.core.models.base import related_field

    def join():
        return and_(foreign(ResourceConstraint.resource_id) == target.id, ResourceConstraint.resource_type == resource_type)

    members: dict = {
        # Une relation de l'ORM, et non plus une propriété qui interroge la base à chaque lecture :
        # SQLAlchemy la garde en mémoire, et une liste la charge en lot pour toute la page
        # (`selectinload`, generic.py::serialization_loader_options). Lecture seule
        # (`viewonly`) : la ligne se crée par `_ensure_constraint_record`, elle est supprimée avec
        # la ressource (`_delete_constraint_rows`).
        CONSTRAINT_RELATION: relationship(
            ResourceConstraint, primaryjoin=join, viewonly=True, uselist=False,
            info={"after": None, "copy": False},
        ),
    }
    previous = None
    for column in resource_constraint_columns(resource_type):
        place = {"before": "display_name"} if previous is None else {"after": previous}
        members[column.name] = related_field(
            CONSTRAINT_RELATION, column.name, default=_column_default(column), info={**place, **_related_info(column)},
        )
        previous = column.name

    def _ensure_constraint_record(self):
        """
        Ligne de contraintes de la ressource, créée si elle n'existe pas encore — appelée par le
        CRUDMixin (`ensure_related_record`) avant d'écrire un champ lié, et par le formulaire pour
        afficher l'onglet des contraintes.
        """
        from sqlalchemy.orm import object_session

        session = object_session(self)
        if session is None:
            return None
        constraint = getattr(self, CONSTRAINT_RELATION)
        if constraint is None:
            constraint = ResourceConstraint(resource_type=resource_type, resource_id=self.id)
            constraint._via_crud_mixin_create = True
            session.add(constraint)
            # La relation est en lecture seule : la nouvelle ligne y est posée à la main, pour que
            # les champs liés lus ou écrits ensuite la trouvent.
            set_committed_value(self, CONSTRAINT_RELATION, constraint)
        return constraint

    members["_ensure_constraint_record"] = _ensure_constraint_record
    return members


def _delete_constraint_rows(resource_type: str):
    """
    Après la suppression d'une ressource, sa ligne de contraintes (sans clé étrangère : reliée par
    type et identifiant) part avec elle, dans la même transaction. Sans cela, elle restait
    orpheline, et sous SQLite, qui réattribue l'identifiant le plus haut une fois libéré, la
    ressource créée ensuite en héritait (vérifié par un test). Écouteur de l'ORM : toute
    suppression d'un enregistrement passe par lui, quel que soit le chemin (route générique,
    suppression groupée, cascade d'un établissement).
    """
    from sqlalchemy import delete

    def after_delete(_mapper, connection, record):
        connection.execute(delete(ResourceConstraint.__table__).where(
            ResourceConstraint.__table__.c.resource_type == resource_type,
            ResourceConstraint.__table__.c.resource_id == record.id,
        ))
    return after_delete


class HasResourceConstraint:
    """
    Ressource qui a une ligne de contraintes horaires (`ResourceConstraint`) : l'enseignant, la
    classe. Le mixin porte une seule fois ce que `Teacher` et `Division` recopiaient chacun
    (audit d'architecture GEN-6 point 3) :

    - la **relation** `constraint_record`, filtrée sur `resource_type`, chargée en lot par les
      listes (elle remplace une propriété qui refaisait sa requête à chaque lecture : 18 requêtes
      par enseignant d'une liste, audit BACK-2) ;
    - les **champs liés**, générés à partir des colonnes de `ResourceConstraint` marquées pour ce
      type (`info={"resources": ("Teacher", "Division")}`), dans l'ordre de la table : ajouter une
      contrainte horaire, c'est ajouter une colonne marquée ;
    - la **création** de la ligne (`_ensure_constraint_record`) et sa **suppression** avec la
      ressource.

    S'utilise sur l'extension d'un modèle (ou sur un modèle) qui déclare `_resource_type` :

        class TeacherTimetable(HasResourceConstraint, ModelExtension):
            __extends__ = Teacher
            _resource_type = "Teacher"

    Les membres sont posés sur la classe elle-même à sa déclaration (une extension n'apporte au
    modèle que ce qu'elle définit, voir core/modules/extension.py).
    """

    _resource_type: str

    if TYPE_CHECKING:
        # Posés par `__init_subclass__` (setattr), donc invisibles de mypy : déclarés pour lui seul,
        # ceux que lit du code typé (core/modules/extension.py, « Typage »). Le champ lié rend la
        # valeur par défaut de la colonne quand la ressource n'a pas encore de ligne.
        max_gap_hours_per_week: Optional[int]

    def __init_subclass__(cls, **kwargs):
        resource_type = cls.__dict__.get("_resource_type")
        if resource_type:
            target = cls.__dict__.get("__extends__", cls)
            for name, value in _constraint_members(target, resource_type).items():
                setattr(cls, name, value)
            from sqlalchemy import event

            event.listen(target, "after_delete", _delete_constraint_rows(resource_type))
        super().__init_subclass__(**kwargs)


from sqlalchemy import Table

subject_constraint_division_associations = Table(
    "subject_constraint_division_associations",
    Base.metadata,
    Column("constraint_id", Integer, ForeignKey("subject_to_subject_constraints.id", ondelete="CASCADE"), primary_key=True),
    Column("division_id", Integer, ForeignKey("divisions.id", ondelete="CASCADE"), primary_key=True),
)

class SubjectToSubjectConstraint(Base):
    __tablename__ = "subject_to_subject_constraints"
    # Jamais dupliqué seul (architecture.md § 15.AM) : l'unicité porte sur le couple de matières.
    __copyable__ = False
    _unique = [
        ("uix_subject_a_b", ("target_subject_a_id", "target_subject_b_id"),
         N_("Une contrainte existe déjà entre ces deux matières.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_subject_a_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Matière A")})
    target_subject_b_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Matière B")})

    is_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Optionnelle"), "help": N_("Si coché, la contrainte est traitée comme un vœu (soft) plutôt que stricte (hard).")})

    incompatible_same_half_day: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, info={"label": N_("Interdire la même demi-journée"), "help": N_("Les deux matières ne peuvent pas avoir lieu lors de la même demi-journée.")})
    incompatible_same_day: Mapped[Optional[bool]] = mapped_column(Boolean, default=True, info={"label": N_("Interdire le même jour"), "help": N_("Les deux matières ne peuvent pas avoir lieu le même jour.")})
    incompatible_two_consecutive_days: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, info={"label": N_("Interdire sur 2 jours consécutifs"), "help": N_("Les deux matières ne peuvent pas avoir lieu sur deux jours qui se suivent.")})
    min_free_half_days_between: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"min": 0, "label": N_("Demi-journées d'écart minimum"), "help": N_("Nombre entier de demi-journées qui doivent obligatoirement séparer les deux matières.")})

    prevent_consecutive_a_then_b: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, info={"label": N_("Interdire B suivant A"), "help": N_("La matière B ne doit jamais suivre immédiatement la matière A.")})
    prevent_consecutive_b_then_a: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, info={"label": N_("Interdire A suivant B"), "help": N_("La matière A ne doit jamais suivre immédiatement la matière B.")})

    max_hours_per_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True, info={"min": 0, "label": N_("Max heures par jour"), "help": N_("Nombre maximum d'heures par jour pour cette ressource.")})
    max_hours_per_half_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True, info={"min": 0, "label": N_("Max heures par demi-journée"), "help": N_("Nombre maximum d'heures par demi-journée pour cette ressource.")})

    weekly_order: Mapped[Optional[WeeklyOrderEnum]] = mapped_column(Enum(WeeklyOrderEnum), default=WeeklyOrderEnum.NONE, info={"label": N_("Ordre hebdomadaire (A/B)"), "help": N_("Séquencement imposé de A et B dans la même semaine."), "type": "select", "options": [{"label": N_("Aucun"), "value": "NONE"}, {"label": N_("A avant B"), "value": "a_before_b"}, {"label": N_("B avant A"), "value": "b_before_a"}]})
    group_course_order: Mapped[Optional[GroupCourseOrderEnum]] = mapped_column(Enum(GroupCourseOrderEnum), default=GroupCourseOrderEnum.NONE, info={"label": N_("Ordre cours de groupe"), "help": N_("Exigences de placement par rapport aux cours d'un groupe."), "type": "select", "options": [{"label": N_("Aucun"), "value": "NONE"}, {"label": N_("Groupe avant"), "value": "GROUP_BEFORE"}, {"label": N_("Groupe après"), "value": "GROUP_AFTER"}, {"label": N_("Groupe aux extrémités"), "value": "GROUP_BEFORE_OR_AFTER"}, {"label": N_("Extrémités (Quinzaine)"), "value": "GROUP_BEFORE_OR_AFTER_FORTNIGHT"}]})
    max_separation: Mapped[Optional[MaxSeparationEnum]] = mapped_column(Enum(MaxSeparationEnum), default=MaxSeparationEnum.NONE, info={"label": N_("Espacement maximum (Même matière)"), "help": N_("Empêche d'espacer deux cours d'une même matière de plus d'un certain seuil (ex: une demi-journée)."), "type": "select", "options": [{"label": N_("Aucun"), "value": "NONE"}, {"label": N_("Jours successifs"), "value": "successive_days"}, {"label": N_("Demi-journées successives"), "value": "successive_half_days"}]})

    target_subject_a: Mapped[Optional["Subject"]] = relationship("Subject", foreign_keys=[target_subject_a_id])
    target_subject_b: Mapped[Optional["Subject"]] = relationship("Subject", foreign_keys=[target_subject_b_id])
    divisions: Mapped[list["Division"]] = relationship(
        "Division",
        secondary=subject_constraint_division_associations,
        info={"label": N_("Classes concernées"), "help": N_("Si vide, la contrainte s'applique à toutes les classes. Sinon, uniquement aux classes sélectionnées.")}
    )

    @property
    def display_name(self) -> str:
        """
        Nom d'usage de la contrainte (sélecteurs, étiquettes, liens) : sa synthèse en clair, au lieu
        du numéro que donnait le repli générique (Base.display_name, faute de champ `name`). Même
        texte que `summary`, qui reste le champ affichable en colonne ou dans un formulaire —
        l'interface écarte display_name des colonnes et des formulaires.
        """
        return self.summary

    @exposed(info={"label": N_("Nature de la contrainte"), "readOnly": True})
    @property
    def summary(self) -> str:
        """
        Synthèse lisible de la contrainte, calculée à partir des seuls réglages actifs : la fiche en
        compte une quinzaine, et rien n'y signale lesquels portent effectivement la contrainte.
        Ex. « Vœu — Phys-Chimie et SVT pas la même demi-journée », « Pas Maths juste après EPS ».
        Traduite dans la langue de l'utilisateur ; un réglage sans valeur ou à « Aucun » est omis.
        """
        a = self.target_subject_a.short_name if self.target_subject_a else "A"
        b = self.target_subject_b.short_name if self.target_subject_b else "B"
        same = self.target_subject_a_id == self.target_subject_b_id
        hours = lambda value: format_duration(round(value * 60))
        rules = []

        # Incompatibilités (exclusives entre elles, voir _onchange_incompatibilities).
        if self.incompatible_same_half_day:
            rules.append(_("pas deux cours de {a} la même demi-journée", a=a) if same
                         else _("{a} et {b} pas la même demi-journée", a=a, b=b))
        if self.incompatible_same_day:
            rules.append(_("pas deux cours de {a} le même jour", a=a) if same
                         else _("{a} et {b} pas le même jour", a=a, b=b))
        if self.incompatible_two_consecutive_days:
            rules.append(_("pas de {a} deux jours de suite", a=a) if same
                         else _("{a} et {b} pas deux jours de suite", a=a, b=b))
        if self.min_free_half_days_between:
            n = self.min_free_half_days_between
            rules.append(ngettext("au moins {count} demi-journée libre entre deux cours de {a}",
                                  "au moins {count} demi-journées libres entre deux cours de {a}", n, count=n, a=a) if same
                         else ngettext("au moins {count} demi-journée libre entre {a} et {b}",
                                       "au moins {count} demi-journées libres entre {a} et {b}", n, count=n, a=a, b=b))

        # Succession immédiate (toujours synchronisée pour une matière sur elle-même).
        if same and (self.prevent_consecutive_a_then_b or self.prevent_consecutive_b_then_a):
            rules.append(_("pas deux cours de {a} à la suite", a=a))
        elif self.prevent_consecutive_a_then_b and self.prevent_consecutive_b_then_a:
            rules.append(_("pas {a} et {b} à la suite", a=a, b=b))
        elif self.prevent_consecutive_a_then_b:
            rules.append(_("pas {b} juste après {a}", a=a, b=b))
        elif self.prevent_consecutive_b_then_a:
            rules.append(_("pas {a} juste après {b}", a=a, b=b))

        # Horaires maximum (durées cumulées des deux matières).
        if self.max_hours_per_day:
            rules.append(_("au plus {h} de {a} par jour", h=hours(self.max_hours_per_day), a=a) if same
                         else _("au plus {h} cumulées de {a} et {b} par jour", h=hours(self.max_hours_per_day), a=a, b=b))
        if self.max_hours_per_half_day:
            rules.append(_("au plus {h} de {a} par demi-journée", h=hours(self.max_hours_per_half_day), a=a) if same
                         else _("au plus {h} cumulées de {a} et {b} par demi-journée", h=hours(self.max_hours_per_half_day), a=a, b=b))

        # Ordres.
        if self.weekly_order == WeeklyOrderEnum.A_BEFORE_B:
            rules.append(_("{a} avant {b} dans la semaine", a=a, b=b))
        elif self.weekly_order == WeeklyOrderEnum.B_BEFORE_A:
            rules.append(_("{b} avant {a} dans la semaine", a=a, b=b))
        if self.group_course_order == GroupCourseOrderEnum.GROUP_BEFORE:
            rules.append(_("cours de groupe de {a} avant la classe entière", a=a))
        elif self.group_course_order == GroupCourseOrderEnum.GROUP_AFTER:
            rules.append(_("cours de groupe de {a} après la classe entière", a=a))
        elif self.group_course_order == GroupCourseOrderEnum.GROUP_BEFORE_OR_AFTER:
            rules.append(_("cours de groupe de {a} tous avant ou tous après la classe entière", a=a))
        elif self.group_course_order == GroupCourseOrderEnum.GROUP_BEFORE_OR_AFTER_FORTNIGHT:
            rules.append(_("cours de groupe de {a} en miroir sur la quinzaine", a=a))
        if self.max_separation == MaxSeparationEnum.SUCCESSIVE_DAYS:
            rules.append(_("cours de {a} sur des jours successifs", a=a))
        elif self.max_separation == MaxSeparationEnum.SUCCESSIVE_HALF_DAYS:
            rules.append(_("cours de {a} sur des demi-journées successives", a=a))

        if not rules:
            return _("Aucune règle active")
        text = " ; ".join(rules)
        text = text[0].upper() + text[1:]
        return _("Vœu — {rules}", rules=text) if self.is_optional else text

    @onchange('incompatible_same_half_day', 'incompatible_same_day', 'incompatible_two_consecutive_days', 'min_free_half_days_between')
    def _onchange_incompatibilities(self, changed_field=None):
        sep_fields = ['incompatible_same_half_day', 'incompatible_same_day', 'incompatible_two_consecutive_days', 'min_free_half_days_between']
        new_sep = changed_field if changed_field and getattr(self, changed_field) else None
        
        if not new_sep:
            for f in sep_fields:
                if getattr(self, f):
                    new_sep = f
                    break
                    
        if new_sep:
            for f in sep_fields:
                if f != new_sep:
                    setattr(self, f, False if f != 'min_free_half_days_between' else None)

    @onchange('prevent_consecutive_a_then_b', 'prevent_consecutive_b_then_a')
    def _onchange_consecutive(self):
        if self.target_subject_a_id is not None and self.target_subject_b_id is not None and self.target_subject_a_id == self.target_subject_b_id:
            # Sync the two
            if getattr(self, 'prevent_consecutive_a_then_b'):
                self.prevent_consecutive_b_then_a = True
            elif getattr(self, 'prevent_consecutive_b_then_a'):
                self.prevent_consecutive_a_then_b = True
            else:
                self.prevent_consecutive_a_then_b = False
                self.prevent_consecutive_b_then_a = False

    @onchange('target_subject_a_id', 'target_subject_b_id')
    def _onchange_targets(self):
        if self.target_subject_a_id is not None and self.target_subject_b_id is not None:
            if self.target_subject_a_id == self.target_subject_b_id:
                self.weekly_order = WeeklyOrderEnum.NONE
            else:
                self.group_course_order = GroupCourseOrderEnum.NONE
                self.max_separation = MaxSeparationEnum.NONE

    @classmethod
    def _apply_business_rules(cls, vals, is_update=False, current_obj=None):
        subject_a = vals.get('target_subject_a_id', current_obj.target_subject_a_id if current_obj else None)
        subject_b = vals.get('target_subject_b_id', current_obj.target_subject_b_id if current_obj else None)

        if subject_b is None:
            raise ValueError(_("target_subject_b_id est obligatoire."))


        sep_fields = ['incompatible_same_half_day', 'incompatible_same_day', 'incompatible_two_consecutive_days', 'min_free_half_days_between']
        new_sep = None
        for f in sep_fields:
            if f in vals and vals[f]:
                new_sep = f
                break
        
        if new_sep:
            for f in sep_fields:
                if f != new_sep:
                    vals[f] = False if f != 'min_free_half_days_between' else None
        
        if subject_a is not None and subject_b is not None and subject_a == subject_b:
            if 'prevent_consecutive_a_then_b' in vals:
                vals['prevent_consecutive_b_then_a'] = vals['prevent_consecutive_a_then_b']
            elif 'prevent_consecutive_b_then_a' in vals:
                vals['prevent_consecutive_a_then_b'] = vals['prevent_consecutive_b_then_a']
            
            vals['weekly_order'] = WeeklyOrderEnum.NONE
        else:
            vals['group_course_order'] = GroupCourseOrderEnum.NONE
            vals['max_separation'] = MaxSeparationEnum.NONE

    @classmethod
    def create(cls, db, vals):
        cls._apply_business_rules(vals)
        return super().create(db, vals)

    def update(self, db, vals):
        if 'target_subject_a_id' in vals and vals['target_subject_a_id'] != self.target_subject_a_id:
            raise ValueError(_("Il n'est pas possible de modifier les matières associées après création."))
        if 'target_subject_b_id' in vals and vals['target_subject_b_id'] != self.target_subject_b_id:
            raise ValueError(_("Il n'est pas possible de modifier les matières associées après création."))

        self._apply_business_rules(vals, is_update=True, current_obj=self)
        return super().update(db, vals)


course_constraint_associations = Table(
    "course_constraint_associations",
    Base.metadata,
    Column("constraint_id", Integer, ForeignKey("course_to_course_constraints.id", ondelete="CASCADE"), primary_key=True),
    Column("course_id", Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("sequence_order", Integer, nullable=False, default=0)
)

class CourseToCourseConstraint(Base):
    __tablename__ = "course_to_course_constraints"
    __table_args__ = (
        CheckConstraint('custom_half_days > 0', name='check_custom_half_days_positive'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type: Mapped[CourseToCourseConstraintType] = mapped_column(
        Enum(CourseToCourseConstraintType), nullable=False,
        info={"label": N_("Type de contrainte"), "type": "select", "options": [
            {"value": "FORCE_SAME_SCOPE", "label": N_("Forcer dans le même périmètre")},
            {"value": "FORBID_SAME_SCOPE", "label": N_("Interdire dans le même périmètre")},
            {"value": "ORDER", "label": N_("Imposer un ordre")},
            {"value": "FORBID_CONSECUTIVE", "label": N_("Interdire qu'ils soient consécutifs")}
        ]}
    )
    scope: Mapped[Optional[CourseToCourseConstraintScope]] = mapped_column(
        Enum(CourseToCourseConstraintScope), nullable=True, default=CourseToCourseConstraintScope.SLOT,
        info={"label": N_("Périmètre"), "placeholder": N_("Ex: Journée, Demi-journée"), "requiredExpr": [["type", "in", ["FORCE_SAME_SCOPE", "FORBID_SAME_SCOPE"]]], "invisibleExpr": [["type", "not in", ["FORCE_SAME_SCOPE", "FORBID_SAME_SCOPE"]]], "type": "select", "options": [
            {"value": "SLOT", "label": N_("Même créneau")},
            {"value": "DAY", "label": N_("Même journée")},
            {"value": "HALF_DAY", "label": N_("Même demi-journée")},
            {"value": "QUINZAINE", "label": N_("Même quinzaine (A/B)")},
            {"value": "CUSTOM_HALF_DAYS", "label": N_("Fenêtre de N demi-journées")}
        ]}
    )
    custom_half_days: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True,
        info={"label": N_("Nombre de demi-journées personnalisées"), "placeholder": N_("Ex: 3"), "min": 1, "requiredExpr": [["scope", "=", "CUSTOM_HALF_DAYS"]], "invisibleExpr": [["scope", "!=", "CUSTOM_HALF_DAYS"]]}
    )
    label: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True,
        info={"label": N_("Libellé de la contrainte"), "placeholder": N_("Ex: Pas de math après sport")}
    )
    is_optional: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True,
        info={"label": N_("Est optionnel"), "description": N_("Si coché, la contrainte sera pénalisée sans empêcher la résolution.")}
    )

    courses: Mapped[list["Course"]] = relationship(
        "Course",
        secondary=course_constraint_associations,
        order_by="course_constraint_associations.c.sequence_order",
        info={"label": N_("Cours concernés"), "ordered_by": "sequence_order"}
    )

    @property
    def display_name(self) -> str:
        """
        Le libellé saisi, sinon la nature de la contrainte (« Imposer un ordre »…) : sans champ
        `name`, le nom affiché par défaut (Base.display_name) retombait sur le seul numéro, dans les
        sélecteurs comme dans l'onglet « Contraintes » de la fiche d'un cours.
        """
        if self.label:
            return self.label
        value = self.type.value if hasattr(self.type, "value") else self.type
        options = type(self).__table__.c.type.info.get("options", [])
        type_label = next((option["label"] for option in options if option["value"] == value), None)
        if type_label:
            return _(type_label)
        return str(self.id) if self.id is not None else ""

    @classmethod
    def _apply_business_rules(cls, vals, is_update=False, current_obj=None):
        ctype = vals.get('type', current_obj.type if current_obj else None)
        cscope = vals.get('scope', current_obj.scope if current_obj else None)
        chalf_days = vals.get('custom_half_days', current_obj.custom_half_days if current_obj else None)

        if ctype in [CourseToCourseConstraintType.FORCE_SAME_SCOPE, CourseToCourseConstraintType.FORBID_SAME_SCOPE] or ctype in ['FORCE_SAME_SCOPE', 'FORBID_SAME_SCOPE']:
            if not cscope:
                raise ValueError(_("Le périmètre (scope) est obligatoire pour les types FORCE_SAME_SCOPE et FORBID_SAME_SCOPE."))
        else:
            if cscope:
                raise ValueError(_("Le périmètre (scope) est interdit pour ce type de contrainte."))
            vals['scope'] = None

        if cscope == CourseToCourseConstraintScope.CUSTOM_HALF_DAYS or cscope == 'CUSTOM_HALF_DAYS':
            if not chalf_days:
                raise ValueError(_("Le nombre de demi-journées personnalisées est obligatoire lorsque le périmètre est CUSTOM_HALF_DAYS."))
        else:
            if chalf_days is not None:
                raise ValueError(_("Le nombre de demi-journées personnalisées est interdit pour ce périmètre."))
            vals['custom_half_days'] = None

    @classmethod
    def create(cls, db, vals):
        cls._apply_business_rules(vals)
        return super().create(db, vals)

    def update(self, db, vals):
        if 'type' in vals and vals['type'] != self.type:
            raise ValueError(_("Il n'est pas possible de modifier le type après création."))
        if 'scope' in vals and vals['scope'] != self.scope:
            raise ValueError(_("Il n'est pas possible de modifier le périmètre (scope) après création."))

        self._apply_business_rules(vals, is_update=True, current_obj=self)
        return super().update(db, vals)
