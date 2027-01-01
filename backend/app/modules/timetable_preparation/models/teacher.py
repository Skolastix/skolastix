"""
Volumes horaires annexes (ARA, ARE, missions, autres établissements), totaux d'heures, plafond HSA,
incompatibilités et préférences de niveau des enseignants (module timetable_preparation).
"""
from typing import TYPE_CHECKING, Optional, cast

from sqlalchemy import Boolean, Column, ForeignKey, Integer, Table
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, exposed
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.teacher import Teacher, TeacherDiscipline

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.ref_external_school import RefExternalSchool
    from backend.app.modules.timetable_preparation.models.ref_ara import RefAra
    from backend.app.modules.timetable_preparation.models.ref_are import RefAre
    from backend.app.modules.timetable_preparation.models.ref_pacte_mission import RefPacteMission
    from backend.app.modules.timetable_preparation.models.ref_particular_mission import RefParticularMission

# Incompatibilité entre deux enseignants (portée : jamais dans la même équipe pédagogique, voir
# backend/app/modules/timetable_preparation/models/teacher_assignment_solver.py) — stockée dans UN SEUL sens (teacher_id ->
# incompatible_teacher_id) ; Teacher._mirror_incompatibilities maintient le sens inverse en
# écriture directe sur cette table (pas de contrainte d'ordre canonique a<b ici, contrairement à
# ClassPartLink : la relation ORM self-référentielle a besoin d'un sens fixe pour rester simple à
# écrire via le mécanisme générique de collection _ids, voir CRUDMixin).
teacher_incompatibilities = Table(
    "teacher_incompatibilities",
    Base.metadata,
    Column("teacher_id", Integer, ForeignKey("teachers.id", ondelete="CASCADE"), primary_key=True),
    Column("incompatible_teacher_id", Integer, ForeignKey("teachers.id", ondelete="CASCADE"), primary_key=True),
)


# Objets de liaison à volume horaire (teacher_id CASCADE, ref_*_id RESTRICT) — dans ce fichier
# plutôt que dans un fichier dédié par classe, comme le reste du projet (MefService/MefDivision
# dans mef.py, ServiceRepartition/Alignment dans service.py) : un fichier par objet N-à-N/de
# liaison n'est pas la convention ici, il vit avec son modèle propriétaire.
class TeacherAra(Base):
    __tablename__ = "teacher_aras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    ref_ara_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_aras.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("ARA")})
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Durée"), "type": "duration"})

    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="ara_lines")
    ref_ara: Mapped["RefAra"] = relationship("RefAra")

    @constrains('duration_minutes')
    def _validate_duration(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.duration_minutes, "La durée de la ligne ARA")


class TeacherAre(Base):
    __tablename__ = "teacher_ares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    ref_are_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_ares.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("ARE")})
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Durée"), "type": "duration"})

    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="are_lines")
    ref_are: Mapped["RefAre"] = relationship("RefAre")

    @constrains('duration_minutes')
    def _validate_duration(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.duration_minutes, "La durée de la ligne ARE")


class TeacherParticularMission(Base):
    __tablename__ = "teacher_particular_missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    ref_particular_mission_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_particular_missions.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Mission particulière")})
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Durée"), "type": "duration"})

    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="particular_mission_lines")
    ref_particular_mission: Mapped["RefParticularMission"] = relationship("RefParticularMission")

    @constrains('duration_minutes')
    def _validate_duration(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.duration_minutes, "La durée de la ligne mission particulière")


class TeacherPacteMission(Base):
    __tablename__ = "teacher_pacte_missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    ref_pacte_mission_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_pacte_missions.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Mission Pacte")})
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Durée"), "type": "duration"})

    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="pacte_mission_lines")
    ref_pacte_mission: Mapped["RefPacteMission"] = relationship("RefPacteMission")

    @constrains('duration_minutes')
    def _validate_duration(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.duration_minutes, "La durée de la ligne mission Pacte")


class TeacherOtherSchool(Base):
    __tablename__ = "teacher_other_schools"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    ref_external_school_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_external_schools.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Autre établissement")})
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Durée"), "type": "duration"})

    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="other_school_lines")
    ref_external_school: Mapped["RefExternalSchool"] = relationship("RefExternalSchool")

    @constrains('duration_minutes')
    def _validate_duration(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.duration_minutes, "La durée de la ligne autre établissement")


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    # Vu avec ce qu'y ajoute timetable_base, dont ce module dépend (courses…).
    from backend.app.modules.timetable_base.models.teacher import TeacherTimetable

    _TeacherExtension = TeacherTimetable
else:
    _TeacherExtension = ModelExtension


class TeacherPlanning(_TeacherExtension):
    __extends__ = Teacher

    # Plafond HSA (palier 2 de capacité, voir backend/app/modules/timetable_preparation/models/teacher_assignment_solver.py) — distinct
    # de l'apport déclaré par discipline (TeacherDiscipline.duration_minutes, palier 1), qui n'a
    # pas d'équivalent scalaire ici (remplace l'ancien max_weekly_hours, retiré, voir plus bas).
    max_hsa_duration_minutes = mapped_column(Integer, nullable=False, default=120, server_default="120", info={"after": "last_name", "label": N_("Plafond HSA"), "type": "duration"})
    is_temporary_support = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"after": ["support_type_id", "is_board_member"], "label": N_("Support temporaire (suppléant...)")})
    # Lignes de volumes horaires annexes (ARA, ARE, discipline, missions, service ailleurs) —
    # relations 1-N possédées : détectées automatiquement par le moteur générique (parentField,
    # voir architecture.md §15.J) et exposées en popin CRUD via OwnedRelationField, sans widget
    # dédié à écrire.
    ara_lines = relationship("TeacherAra", back_populates="teacher", passive_deletes="all", info={"copy": True, "after": "subject_ids", "label": N_("Lignes ARA")})
    are_lines = relationship("TeacherAre", back_populates="teacher", passive_deletes="all", info={"copy": True, "after": "ara_line_ids", "label": N_("Lignes ARE")})
    particular_mission_lines = relationship("TeacherParticularMission", back_populates="teacher", passive_deletes="all", info={"copy": True, "after": "discipline_line_ids", "label": N_("Lignes Missions particulières")})
    pacte_mission_lines = relationship("TeacherPacteMission", back_populates="teacher", passive_deletes="all", info={"copy": True, "after": "particular_mission_line_ids", "label": N_("Lignes Missions Pacte")})
    other_school_lines = relationship("TeacherOtherSchool", back_populates="teacher", passive_deletes="all", info={"copy": True, "after": "pacte_mission_line_ids", "label": N_("Lignes Autres établissements")})
    # Relation possédée (voir architecture.md §15.J) : une ligne par RefGrade existant, générée
    # automatiquement à la création (voir Teacher.create()/RefGrade.create() ci-dessous).
    grade_preference_lines = relationship("TeacherGradePreference", back_populates="teacher", passive_deletes="all", info={"copy": True, "after": "other_school_line_ids", "label": N_("Préférences par niveau")})
    # Relation indépendante many2many (widget relation_browser, voir architecture.md §15.J.1) —
    # symétrique par construction (voir _mirror_incompatibilities ci-dessous), jamais many2one.
    incompatible_teachers = relationship(
        "Teacher", secondary=teacher_incompatibilities,
        primaryjoin="Teacher.id == teacher_incompatibilities.c.teacher_id",
        secondaryjoin="Teacher.id == teacher_incompatibilities.c.incompatible_teacher_id",
        info={"after": "grade_preference_line_ids", "label": N_("Incompatibilités (équipe pédagogique)"), "resource": "teachers", "widget": "many2many_tags_avatar"},
    )

    @constrains("incompatible_teacher_ids")
    def _mirror_incompatibilities(self, db: Session):
        """
        teacher_incompatibilities n'est stockée que dans un sens (self -> incompatible_teachers,
        voir la déclaration de la table) — cette méthode maintient le sens inverse visible pour
        chaque enseignant lié, en écriture DIRECTE sur la table d'association (pas via la
        relation ORM de l'autre enseignant, pour ne pas redéclencher cette même méthode en
        cascade sur lui). Une incompatibilité doit être visible des deux côtés, quel que soit
        celui des deux enseignants édité en premier (portée §4.4 de la proposition : jamais dans
        la même équipe pédagogique).
        """
        if any(t.id == self.id for t in self.incompatible_teachers):
            raise ValueError(_("Un enseignant ne peut pas être déclaré incompatible avec lui-même."))

        from sqlalchemy import delete, insert, select
        current_ids = {t.id for t in self.incompatible_teachers}
        mirrored_ids = {
            row[0] for row in db.execute(
                select(teacher_incompatibilities.c.teacher_id)
                .where(teacher_incompatibilities.c.incompatible_teacher_id == self.id)
            ).all()
        }
        to_add = current_ids - mirrored_ids
        to_remove = mirrored_ids - current_ids
        if to_add:
            db.execute(insert(teacher_incompatibilities), [
                {"teacher_id": tid, "incompatible_teacher_id": self.id} for tid in to_add
            ])
        if to_remove:
            db.execute(delete(teacher_incompatibilities).where(
                teacher_incompatibilities.c.teacher_id.in_(to_remove),
                teacher_incompatibilities.c.incompatible_teacher_id == self.id,
            ))

    @classmethod
    def create(cls, db: Session, vals: dict, **kwargs):
        """
        Cascade de création symétrique à RefGrade.create() (même patron que
        MefService/MefDivision -> Service, architecture.md §15.G) : un nouvel enseignant reçoit
        automatiquement une ligne TeacherGradePreference (priorité neutre 2, aucun plafond de
        classes) pour chaque RefGrade déjà existant.
        """
        instance = super().create(db, vals, **kwargs)
        from backend.app.modules.base_school.models.ref_grade import RefGrade
        from backend.app.modules.timetable_preparation.models.teacher_grade_preference import TeacherGradePreference
        for ref_grade in db.query(RefGrade).all():
            TeacherGradePreference.generate_default(db, instance, ref_grade)
        return instance

    @property
    def _discipline_majeure_id(self) -> Optional[int]:
        """
        Discipline dont l'apport (discipline_lines) est le plus important pour ce professeur —
        toujours calculée sur l'ENSEMBLE de ses lignes, jamais filtrée par discipline.
        Sert de référence pour ventiler ARE/ARA/missions/dons de service à une discipline précise
        quand l'apport d'un enseignant est réparti sur plusieurs disciplines (voir spec.md — TODO
        d'origine : "l'ARE/ARA/mission particulière/mission PACTE/dons de service sont rattachés
        à la discipline dont l'apport est le plus important").
        """
        # `Teacher.discipline_lines` est une liste de `TeacherDiscipline` (invariante : non
        # redéclarable en `list[TeacherDisciplinePlanning]`) ; les lignes portent bien
        # `duration_minutes` (TeacherDisciplinePlanning, plus bas).
        lines = cast("list[TeacherDisciplinePlanning]", self.discipline_lines)
        if not lines:
            return None
        return max(lines, key=lambda l: l.duration_minutes or 0).discipline_id

    def _sum_lines_by_own_discipline(self, lines, discipline_id: Optional[int] = None) -> int:
        """Chaque ligne porte sa propre discipline_id (ex: discipline_lines) — filtrage ligne à
        ligne, pas de recours à la discipline majeure. Sans discipline : toutes les lignes."""
        if discipline_id is None:
            return sum(l.duration_minutes or 0 for l in lines)
        return sum(l.duration_minutes or 0 for l in lines if l.discipline_id == discipline_id)

    def _sum_lines_by_discipline_majeure(self, lines, discipline_id: Optional[int] = None) -> int:
        """Ces lignes (ARE/ARA/missions/dons de service) ne portent aucune discipline propre —
        attribuées en bloc à la discipline majeure du professeur (tout ou rien). Sans discipline :
        toutes les lignes."""
        if discipline_id is not None and discipline_id != self._discipline_majeure_id:
            return 0
        return sum(l.duration_minutes or 0 for l in lines)

    def durations_for_discipline(self, discipline_id: int) -> dict[str, int]:
        """
        Part de CETTE discipline dans les volumes horaires annexes du professeur — pour la synthèse
        TRMD (trmd_synthesis.py) et la capacité de l'affectation automatique
        (teacher_assignment_solver.py) : heures dans la discipline (ses lignes), ARE, ARA, missions et
        heures données à un autre établissement (toutes, si c'est sa discipline majeure ; rien
        sinon). Les champs stockés du même nom, eux, totalisent toutes les disciplines.
        """
        return {
            "discipline_duration_minutes": self._sum_lines_by_own_discipline(self.discipline_lines, discipline_id),
            "are_duration_minutes": self._sum_lines_by_discipline_majeure(self.are_lines, discipline_id),
            "ara_duration_minutes": self._sum_lines_by_discipline_majeure(self.ara_lines, discipline_id),
            "particular_mission_duration_minutes": self._sum_lines_by_discipline_majeure(self.particular_mission_lines, discipline_id),
            "pacte_mission_duration_minutes": self._sum_lines_by_discipline_majeure(self.pacte_mission_lines, discipline_id),
            "other_school_duration_minutes": self._sum_lines_by_discipline_majeure(self.other_school_lines, discipline_id),
        }

    # Volumes horaires et heures du professeur : champs calculés STOCKÉS (core/models/stored.py,
    # architecture.md § 5.I) — des colonnes tenues à jour par l'ORM quand une ligne, un cours ou ce
    # qu'il lit change, donc triables, filtrables et regroupables au serveur (points à traiter
    # « enseignants en sous-service / sur-service » du tableau de bord). Totaux de TOUTES les
    # disciplines ; la part d'une discipline se lit par `durations_for_discipline`.
    @exposed(store=True, depends=("discipline_lines.duration_minutes",),
             info={"after": None, "label": N_("Heures dans sa discipline"), "type": "duration", "readOnly": True})
    @property
    def discipline_duration_minutes(self) -> int:
        return self._sum_lines_by_own_discipline(self.discipline_lines)

    @exposed(store=True, depends=("are_lines.duration_minutes",),
             info={"after": "discipline_duration_minutes", "label": N_("ARE"), "type": "duration", "readOnly": True})
    @property
    def are_duration_minutes(self) -> int:
        return self._sum_lines_by_discipline_majeure(self.are_lines)

    @exposed(store=True, depends=("ara_lines.duration_minutes",),
             info={"after": "are_duration_minutes", "label": N_("ARA"), "type": "duration", "readOnly": True})
    @property
    def ara_duration_minutes(self) -> int:
        return self._sum_lines_by_discipline_majeure(self.ara_lines)

    @exposed(store=True, depends=("particular_mission_lines.duration_minutes",),
             info={"after": "ara_duration_minutes", "label": N_("Mission particulière"), "type": "duration", "readOnly": True})
    @property
    def particular_mission_duration_minutes(self) -> int:
        return self._sum_lines_by_discipline_majeure(self.particular_mission_lines)

    @exposed(store=True, depends=("pacte_mission_lines.duration_minutes",),
             info={"after": "particular_mission_duration_minutes", "label": N_("Mission Pacte"), "type": "duration", "readOnly": True})
    @property
    def pacte_mission_duration_minutes(self) -> int:
        return self._sum_lines_by_discipline_majeure(self.pacte_mission_lines)

    @exposed(store=True, depends=("other_school_lines.duration_minutes",),
             info={"after": "pacte_mission_duration_minutes", "label": N_("Heures données à un autre établissement"), "type": "duration", "readOnly": True})
    @property
    def other_school_duration_minutes(self) -> int:
        return self._sum_lines_by_discipline_majeure(self.other_school_lines)

    # Ce que lisent les heures enseignées (Course.week_fraction compris) : durée, alternance,
    # périodes et leurs dates, cours enfants (un cours composé ne compte que par ses enfants).
    _TAUGHT_DEPENDS = (
        "courses.duration_minutes", "courses.week_type", "courses.children",
        "courses.periods.start_date", "courses.periods.end_date",
        "courses.period_type.periods.start_date", "courses.period_type.periods.end_date",
    )
    _WEIGHTED_DEPENDS = _TAUGHT_DEPENDS + ("courses.weighting_coefficient_ref.weighting_coefficient",)

    @exposed(store=True, depends=_TAUGHT_DEPENDS,
             info={"after": "other_school_duration_minutes", "label": N_("Heures enseignées (brutes)"), "type": "duration", "readOnly": True})
    @property
    def taught_raw_duration_minutes(self) -> int:
        """Moyenne hebdomadaire des cours réels (placés ou non) rattachés au professeur, hors cours
        composés parents (voir Course.children) : seuls les cours SANS enfant portent une durée
        réelle. Un cours une semaine sur deux compte pour moitié, un cours d'une partie de l'année
        pour sa part de l'année (Course.week_fraction) — comme le besoin, qui compte une
        répartition « une semaine sur deux » pour moitié. Arrondi une seule fois, sur la somme."""
        return round(sum(c.duration_minutes * c.week_fraction() for c in self.courses if not c.children))

    @exposed(store=True, depends=_WEIGHTED_DEPENDS,
             info={"after": "taught_raw_duration_minutes", "label": N_("Heures enseignées (pondérées)"), "type": "duration", "readOnly": True})
    @property
    def taught_weighted_duration_minutes(self) -> int:
        def coefficient(course) -> float:
            return course.weighting_coefficient_ref.weighting_coefficient if course.weighting_coefficient_ref else 1.0
        return round(sum(c.duration_minutes * c.week_fraction() * coefficient(c) for c in self.courses if not c.children))

    # Déclaré APRÈS les champs qu'il additionne (stockés eux aussi, recalculés avant lui dans le
    # même passage) ; ses dépendances sont la réunion des leurs.
    @exposed(store=True, depends=_WEIGHTED_DEPENDS + (
                 "discipline_lines.duration_minutes", "are_lines.duration_minutes", "ara_lines.duration_minutes",
                 "other_school_lines.duration_minutes",
             ),
             info={"after": "taught_weighted_duration_minutes", "label": N_("HSA (surservice, si > 0) / Sous-service (si < 0)"), "type": "duration", "readOnly": True})
    @property
    def hsa_duration_minutes(self) -> int:
        """
        > 0 : surservice, HSA à payer. < 0 : sous-service. ARE et ARA sont toutes deux AJOUTÉES
        (jamais décrémentées) : ce sont deux crédits qui comptent comme du service déjà rendu
        sans passer par un vrai Course, donc réduisent d'autant l'écart par rapport à l'apport
        déclaré (ORS) une fois additionnées au volume de cours réellement enseigné. CSD (heures
        données à un autre établissement) compte de la même façon : c'est du service délivré,
        ailleurs. Volontairement PAS l'image miroir exacte du plafond de capacité de
        teacher_assignment_solver.py (voir teacher-assignment-proposal.md §5.2/§6) : cette propriété est
        une vérité rétrospective sur les Course réels, l'autre un plafond heuristique qui guide
        l'algorithme en amont — les deux n'ont pas besoin de coïncider.
        """
        return (
            self.taught_weighted_duration_minutes
            + self.are_duration_minutes + self.ara_duration_minutes + self.other_school_duration_minutes
            - self.discipline_duration_minutes
        )


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _TeacherDisciplineExtension = TeacherDiscipline
else:
    _TeacherDisciplineExtension = ModelExtension


class TeacherDisciplinePlanning(_TeacherDisciplineExtension):
    __extends__ = TeacherDiscipline

    duration_minutes = mapped_column(Integer, nullable=False, default=0, server_default="0", info={"after": "discipline_id", "label": N_("Durée"), "type": "duration"})

    @constrains('duration_minutes')
    def _validate_duration(self, db: Session):
        from backend.app.modules.timetable_base.models.time_utils import validate_multiple_of_standard_timeslot
        validate_multiple_of_standard_timeslot(db, self.duration_minutes, "La durée de la ligne discipline")
