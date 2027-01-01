import enum
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Column, Enum, ForeignKey, Integer, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from sqlalchemy.orm import Session

    from backend.app.modules.base_school.models.period import Period
    from backend.app.modules.timetable_base.models.timeslot import Timeslot


class WeekType(str, enum.Enum):
    A = "A"
    B = "B"
    W = "W"

class PreferenceLevel(str, enum.Enum):
    """
    Les 4 niveaux réellement utilisés (voir BrushPalette.vue) — Unsuited (rouge, contrainte dure
    d'indisponibilité), Undesirable (orange, pénalité douce), Preferred (vert, bonus doux), Neutral
    (gomme, aucun effet). Convertit en enum un champ auparavant un String(15) libre.
    """
    UNSUITED = "Unsuited"
    UNDESIRABLE = "Undesirable"
    PREFERRED = "Preferred"
    NEUTRAL = "Neutral"

# Table de jointure Many-to-Many pour Preference <-> Period
preference_periods = Table(
    "preference_periods",
    Base.metadata,
    Column("preference_id", Integer, ForeignKey("resource_preferences.id", ondelete="CASCADE"), primary_key=True),
    Column("period_id", Integer, ForeignKey("periods.id", ondelete="CASCADE"), primary_key=True)
)

class ResourcePreference(Base):
    __tablename__ = "resource_preferences"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("timeslot",)
    # Jamais dupliqué seul (architecture.md § 15.AM) : grille de vœux d'une ressource, fusionnée à l'écriture.
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resource_type: Mapped[str] = mapped_column(String(30), nullable=False) # 'Teacher', 'Classroom', 'Division', 'NonTeachingStaff', 'Course'
    resource_id: Mapped[int] = mapped_column(Integer, nullable=False)
    timeslot_id: Mapped[int] = mapped_column(Integer, ForeignKey("timeslots.id", ondelete="CASCADE"), nullable=False)
    # values_callable : indispensable dès qu'un membre a un .name différent de son .value (ex.
    # UNSUITED="Unsuited") — sans lui, SQLAlchemy stocke/relit .name (ex. "UNSUITED") alors que
    # tout le reste du code (comparaisons Python type `level == "Neutral"`, options ci-dessous,
    # BrushPalette.vue, et les INSERT bruts de init_demo.py) écrit/attend .value ("Unsuited").
    # WeekType n'a jamais eu ce problème (A="A", B="B", W="W" : .name == .value par coïncidence).
    preference_level: Mapped[Any] = mapped_column(Enum(PreferenceLevel, name="preference_level_enum", values_callable=lambda enum_cls: [e.value for e in enum_cls]), nullable=False, info={
        "label": N_("Niveau"), "type": "select",
        "options": [
            {"value": "Preferred", "label": N_("Préféré")},
            {"value": "Undesirable", "label": N_("Indésirable")},
            {"value": "Unsuited", "label": N_("Indisponible")},
            {"value": "Neutral", "label": N_("Neutre")},
        ],
    })
    week_type: Mapped[Any] = mapped_column(Enum(WeekType, name="week_type_enum"), nullable=False, default=WeekType.W) # 'A', 'B', 'W'

    # Navigation
    timeslot: Mapped[Optional["Timeslot"]] = relationship("Timeslot")
    periods: Mapped[list["Period"]] = relationship("Period", secondary=preference_periods, info={"label": N_("Périodes")})

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : la ressource et le créneau, « Prof Dupont —
        Mercredi 08h00 »."""
        from backend.app.modules.timetable_base.models.resource_names import resource_display_name
        parts = [resource_display_name(self, self.resource_type, self.resource_id), self.timeslot.display_name if self.timeslot else ""]
        return " — ".join(part for part in parts if part) or str(self.id or "")

    @staticmethod
    def _validate_course_preference_scope(resource_type, week_type, has_periods: bool):
        """
        Une préférence de type Course s'applique obligatoirement à toutes les semaines et à
        l'année entière (voir attribution_week_type_auto.md, Échange 9) : l'IHM dédiée
        (onglet « Contraintes fixes » de la fiche Cours, panneau `courses_preference_grid`,
        ui.json) masque déjà les sélecteurs de semaine et de période pour ce type de ressource. Ce garde-fou empêche toute autre voie d'écriture
        (CRUD générique, script) de créer un état que plus rien dans l'application ne gère
        depuis le retrait de la propagation Course -> ResourcePreference (Échange 8).
        """
        if resource_type != "Course":
            return
        wt = week_type.value if hasattr(week_type, "value") else week_type
        if wt != "W":
            raise ValueError(_("Une préférence de cours s'applique obligatoirement à toutes les semaines (W) : le type de semaine n'est pas modifiable pour ce type de ressource."))
        if has_periods:
            raise ValueError(_("Une préférence de cours s'applique obligatoirement à l'année entière : aucune période ne peut y être associée."))

    @constrains('resource_type', 'week_type', 'period_ids')
    def validate_course_preference_scope(self, db):
        # Couvre le chemin update() (create() ne passe jamais par CRUDMixin.create() — voir
        # _validate_course_preference_scope appelé explicitement en tête de create() ci-dessous).
        self._validate_course_preference_scope(self.resource_type, self.week_type, bool(self.periods))

    @classmethod
    def create(cls, db: "Session", vals: dict):
        """
        Surcharge de create pour implémenter l'upsert, la scission et le nettoyage Neutral.
        """
        level = vals.get("preference_level")
        resource_type = vals.get("resource_type")
        resource_id = vals.get("resource_id")
        timeslot_id = vals.get("timeslot_id")
        week_type = vals.get("week_type", "W")
        period_ids = vals.get("period_ids", [])
        is_annual = not period_ids

        # create() ne passe jamais par CRUDMixin.create() (construction directe des instances
        # plus bas) : @constrains ne s'y déclenche donc jamais, d'où cet appel explicite.
        cls._validate_course_preference_scope(resource_type, week_type, bool(period_ids))

        # 1. Récupérer toutes les préférences existantes pour ce créneau/ressource
        existings = db.query(cls).filter(
            cls.resource_type == resource_type,
            cls.resource_id == resource_id,
            cls.timeslot_id == timeslot_id
        ).all()

        # 2. Déterminer si un type de période est concerné
        from backend.app.modules.base_school.models.period import Period
        period_type_id = None
        school_id = None

        # Récupérer le school_id de la ressource
        if resource_type == "Teacher":
            from backend.app.modules.base_school.models.teacher import Teacher
            res = db.query(Teacher).filter_by(id=resource_id).first()
            if res:
                school_id = res.school_id
        elif resource_type == "NonTeachingStaff":
            from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
            res = db.query(NonTeachingStaff).filter_by(id=resource_id).first()
            if res:
                school_id = res.school_id
        elif resource_type == "Classroom":
            from backend.app.modules.timetable_base.models.classroom import Classroom
            res = db.query(Classroom).filter_by(id=resource_id).first()
            if res:
                school_id = res.school_id
        elif resource_type == "Division":
            from backend.app.modules.base_school.models.division import Division
            res = db.query(Division).filter_by(id=resource_id).first()
            if res:
                school_id = res.school_id
        elif resource_type == "Course":
            from sqlalchemy import select

            from backend.app.modules.timetable_base.models.course import Course
            res = db.execute(select(Course).filter_by(id=resource_id)).scalars().first()
            if res:
                school_id = res.school_id

        if period_ids:
            first_p = db.query(Period).filter(Period.id == period_ids[0]).first()
            if first_p:
                period_type_id = first_p.period_type_id
        else:
            for ext in existings:
                if ext.periods:
                    period_type_id = ext.periods[0].period_type_id
                    break

        # 3. Évaluation de la grille et reconstruction
        final_prefs = [] # liste de tuples (w, lvl, list_of_pids)

        if school_id and period_type_id:
            # On a des périodes spécifiques d'un type donné
            type_periods = db.query(Period).filter_by(
                school_id=school_id,
                period_type_id=period_type_id
            ).all()
            
            grid: dict[tuple[str, int], Any] = {}
            for w in ["A", "B"]:
                for p in type_periods:
                    matched_level = "Neutral"
                    best_score = -1
                    for ext in existings:
                        ext_w = ext.week_type.value if hasattr(ext.week_type, "value") else ext.week_type
                        covers_w = (ext_w == "W" or ext_w == w)
                        covers_p = (not ext.periods or p.id in [item.id for item in ext.periods])
                        if covers_w and covers_p:
                            score = 0
                            if ext_w != "W":
                                score += 2
                            if ext.periods:
                                score += 1
                            if score > best_score:
                                best_score = score
                                matched_level = ext.preference_level
                    grid[(w, p.id)] = matched_level

            # Appliquer le nouveau niveau sur les cellules cibles
            target_weeks = ["A", "B"] if week_type == "W" else [week_type]
            target_p_ids = [p.id for p in type_periods] if is_annual else period_ids

            for w in target_weeks:
                for pid in target_p_ids:
                    grid[(w, pid)] = level

            # Supprimer tous les existants pour repartir propre
            for ext in existings:
                ext.delete(db)

            # Reconstruire les candidats
            candidates: list[tuple[str, Any, frozenset[int]]] = []
            for w in ["A", "B"]:
                levels_in_w = set(grid[(w, p.id)] for p in type_periods)
                for lvl in levels_in_w:
                    if lvl == "Neutral":
                        continue
                    pids = [p.id for p in type_periods if grid[(w, p.id)] == lvl]
                    if len(pids) == len(type_periods):
                        candidates.append((w, lvl, frozenset()))
                    elif pids:
                        candidates.append((w, lvl, frozenset(pids)))

            # Fusionner A et B en W si possible
            by_key: dict[tuple[Any, frozenset[int]], list[str]] = {}
            for w, lvl, pids in candidates:
                by_key.setdefault((lvl, pids), []).append(w)

            for (lvl, pids), weeks in by_key.items():
                if len(weeks) == 2:
                    final_prefs.append(("W", lvl, list(pids)))
                else:
                    final_prefs.append((weeks[0], lvl, list(pids)))

        else:
            # Cas sans dimension de période (uniquement semaine A/B/W)
            week_grid: dict[str, Any] = {}
            for w in ["A", "B"]:
                matched_level = "Neutral"
                best_score = -1
                for ext in existings:
                    ext_w = ext.week_type.value if hasattr(ext.week_type, "value") else ext.week_type
                    covers_w = (ext_w == "W" or ext_w == w)
                    if covers_w:
                        score = 1 if ext_w != "W" else 0
                        if score > best_score:
                            best_score = score
                            matched_level = ext.preference_level
                week_grid[w] = matched_level

            # Appliquer la cible
            target_weeks = ["A", "B"] if week_type == "W" else [week_type]
            for w in target_weeks:
                week_grid[w] = level

            # Supprimer existants
            for ext in existings:
                ext.delete(db)

            # Reconstruire candidats
            week_candidates: list[tuple[str, Any]] = []
            for w in ["A", "B"]:
                lvl = week_grid[w]
                if lvl != "Neutral":
                    week_candidates.append((w, lvl))

            # Fusionner A et B en W
            by_lvl: dict[Any, list[str]] = {}
            for w, lvl in week_candidates:
                by_lvl.setdefault(lvl, []).append(w)

            for lvl, weeks in by_lvl.items():
                if len(weeks) == 2:
                    final_prefs.append(("W", lvl, []))
                else:
                    final_prefs.append((weeks[0], lvl, []))

        # 4. Créer les nouveaux enregistrements
        created_instances = []
        for w, lvl, pids in final_prefs:
            pref = cls(
                resource_type=resource_type,
                resource_id=resource_id,
                timeslot_id=timeslot_id,
                preference_level=lvl,
                week_type=w
            )
            if pids:
                pref.periods = db.query(Period).filter(Period.id.in_(pids)).all()
            pref._via_crud_mixin_create = True
            db.add(pref)
            created_instances.append(pref)

        # 5. Retourner l'instance principale
        main_instance = None
        for inst in created_instances:
            inst_w = inst.week_type.value if hasattr(inst.week_type, "value") else inst.week_type
            req_w = week_type.value if hasattr(week_type, "value") else week_type
            if inst_w == req_w:
                main_instance = inst
                break
        if not main_instance and created_instances:
            main_instance = created_instances[0]

        db.flush()
        if main_instance:
            db.refresh(main_instance)
        return main_instance

    def update(self, db: "Session", vals: dict):
        """
        Surcharge de update pour nettoyer la ligne si le niveau devient Neutral.
        """
        level = vals.get("preference_level", self.preference_level)
        if level == "Neutral" or not level:
            self.delete(db)
            return None
            
        return super().update(db, vals)


