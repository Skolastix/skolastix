from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship, validates

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, exposed

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.timetable_base.models.classroom import Classroom
    from backend.app.modules.timetable_base.models.course import Course


class CourseClassroomRequirement(Base):
    """
    Remplace l'ancienne table course_classrooms (M2M, PK composite qui interdisait toute
    multiplicité) — une exigence de salle d'un cours, précise ou de groupe, avec un nombre de
    salles nécessaires (quantity, toujours 1 pour une salle-feuille précise). Peut être attachée
    à un cours parent (avant même que ses enfants existent — voir _cascade_decrement_parent_group_line)
    ou à un cours enfant.
    """
    __tablename__ = "course_classroom_requirements"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("classroom",)
    # Jamais dupliqué seul (architecture.md § 15.AM) : l'unicité porte sur le couple cours/salle (recopiée avec son cours).
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True, info={"label": N_("Cours")})
    # Immuable après création (voir _validate_classroom_id_immutable) : seule quantity peut
    # évoluer sur une ligne existante — "résoudre" une exigence de groupe en une salle précise se
    # fait toujours en créant une NOUVELLE ligne (voir room_solver.py::_write_back_classroom_assignment),
    # jamais en réattribuant classroom_id sur la ligne existante.
    classroom_id: Mapped[int] = mapped_column(Integer, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True, info={"label": N_("Salle ou groupe de salles"), "readOnlyExpr": [["id", "!=", False]]})
    # readOnlyExpr référence classroom_is_group (champ calculé ci-dessous, jamais stocké) : sur une
    # salle-feuille précise (pas un groupe), quantity vaut toujours 1 (voir _validate_leaf_quantity)
    # — le champ doit donc être en lecture seule dans ce cas, pas seulement rejeté après coup.
    # `["id", "!=", False]` en tête (même garde que classroom_id ci-dessus ; l'identifiant
    # provisoire « new_… » d'une ligne pas encore créée vaut « faux » dans une condition, voir
    # utils/fieldExpressions.ts) : classroom_is_group est calculé côté serveur, donc absent du
    # brouillon local d'une ligne pas encore créée ('new_...') — sans cette garde, quantity
    # resterait bloqué en lecture seule tant que la ligne n'a pas fait un premier aller-retour
    # serveur, empêchant de choisir un groupe de salles ET sa quantité dans le même geste. Le
    # garde-fou métier réel reste _validate_leaf_quantity ci-dessous, qui s'applique quoi qu'il
    # arrive à la création.
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, info={"label": N_("Nombre de salles"), "min": 1, "readOnlyExpr": [["id", "!=", False], ["classroom_is_group", "=", False]]})

    # Attribut Python transitoire, PAS une colonne (pas de Mapped[...]/mapped_column) : jamais
    # persisté, jamais présent sur une ligne rechargée depuis la base. Passé explicitement par
    # l'appelant (room_solver.py::_write_back_classroom_assignment) à la création d'une ligne de
    # RÉSOLUTION (une unité de besoin déjà décomptée une fois lors de la création de la ligne de
    # groupe d'origine) pour empêcher _cascade_decrement_parent_group_line de décompter cette même
    # unité une seconde fois auprès d'un ancêtre. Sans ce flag explicite, rien ne permettrait de
    # distinguer "cette ligne représente un besoin neuf" (à décompter) de "cette ligne ne fait que
    # préciser un besoin déjà décompté" (à ne pas décompter à nouveau) — les deux se traduisent,
    # côté ORM, par un CourseClassroomRequirement.create() identique.
    _skip_ancestor_decrement: bool = False

    # Attribut Python transitoire, comme le précédent : ligne écrite par un CALCUL (sortie du moteur
    # CLASSROOM_ASSIGNMENT, pipeline « Optimiser »), passée explicitement par l'appelant
    # (classroom_assignment_common.py::write_back_classroom_assignment_requirements). Le contrôle de
    # double réservation (_check_room_not_double_booked) ne vaut que pour la SAISIE MANUELLE : le
    # résultat d'un calcul n'est pas revalidé à l'enregistrement (décision du 2026-12-29, audit
    # d'architecture SEP-1, liste « Écarté »). Un champ commençant par « _ » n'est jamais accepté de
    # l'API générique : un utilisateur ne peut pas s'en servir pour passer outre.
    _solver_result: bool = False

    _unique = [
        ("uq_course_classroom_requirement", ("course_id", "classroom_id"),
         N_("Cette salle est déjà demandée pour ce cours.")),
    ]

    course: Mapped["Course"] = relationship("Course", back_populates="classroom_requirements")
    # viewonly : Course est le seul propriétaire au sens CRUDMixin (collection possédée sur
    # Course.classroom_requirements) — exposer cette relation en écriture depuis Classroom
    # permettrait à un Classroom.update() d'écraser les exigences de TOUS les autres cours
    # utilisant cette salle et absents de la liste soumise.
    classroom: Mapped["Classroom"] = relationship("Classroom", back_populates="classroom_requirements", viewonly=True)

    @property
    def display_name(self) -> str:
        room_name = self.classroom.name if self.classroom else str(self.classroom_id)
        return f"{room_name} x{self.quantity}" if self.quantity > 1 else room_name

    # Champ calculé, jamais stocké — exposé uniquement pour que quantity.readOnlyExpr (ci-dessus)
    # puisse le lire par ligne (condition `["classroom_is_group", "=", False]`) côté liste : `model` n'y porte que les
    # champs de CETTE ligne (classroom_id est un simple id, pas l'objet Classroom complet), donc le
    # fait "est-ce un groupe" doit être embarqué directement sur la ligne pour être disponible à
    # l'évaluation de la condition sans aller-retour serveur supplémentaire.
    # info={"hidden": True} : marqueur générique (pas un nom de champ en dur côté frontend, voir
    # GenericListModal.vue) — jamais sa propre colonne visible, seulement une donnée de support
    # pour la condition readOnlyExpr d'un AUTRE champ.
    @exposed(info={"hidden": True}, depends=("classroom.children_classrooms",))
    @property
    def classroom_is_group(self) -> bool:
        return bool(self.classroom.children_classrooms)

    @constrains('quantity', 'classroom_id')
    def _validate_leaf_quantity(self, db: Session):
        if not self.classroom.children_classrooms and self.quantity != 1:
            raise ValueError(_("Une exigence sur une salle précise (pas un groupe) ne peut porter que sur une seule salle (quantity=1)."))

    @constrains('course_id', 'classroom_id')
    def _check_room_not_double_booked(self, db: Session):
        """
        Double réservation d'une salle en saisie manuelle (audit d'architecture du 2026-12-29,
        SEP-1, vérifié en vague 1) : une exigence sur une salle-FEUILLE ajoutée SEULE à un cours
        déjà placé (`POST /api/generic/course_classroom_requirements` : liste intégrée des salles,
        import) n'était pas contrôlée — `Course.validate_placement_conflicts` ne se déclenche que
        quand le COURS change (créneau, durée, `classroom_requirement_ids`…). Même règle que lui
        (`Course._conflict_query_builder` : même jour, heures qui se recouvrent, hiérarchie,
        alternance A/B, périodes), restreinte à cette salle ; même erreur
        (`PlacementConflictError`, cours gênants listés).

        Pas de contrôle pour une exigence de GROUPE de salles (sa faisabilité relève du calcul,
        comme dans validate_placement_conflicts), pour un cours non placé, ni pour une ligne écrite
        par un calcul (`_solver_result`, voir sa définition).
        """
        if self._solver_result:
            return
        course = self.course
        if course is None or course.timeslot_id is None or self.classroom is None:
            return
        if self.classroom.children_classrooms:
            return
        from backend.app.modules.timetable_base.models.course import Course, PlacementConflictError
        from backend.app.modules.timetable_base.models.timeslot import Timeslot

        timeslot = db.get(Timeslot, course.timeslot_id)
        if timeslot is None:
            return
        start = timeslot.minutes_from_midnight
        conflict_query = course._conflict_query_builder(db, timeslot, start, start + course.duration_minutes)
        blocking = conflict_query(Course.classroom_requirements.any(CourseClassroomRequirement.classroom_id == self.classroom_id)).all()
        if not blocking:
            return
        room = {"type": "classroom", "id": self.classroom_id, "name": self.classroom.display_name}
        raise PlacementConflictError(
            _("Conflit : La salle est déjà occupée sur ce créneau (chevauchement)"),
            [{
                "course_id": other.id,
                "name": other.display_name,
                "pinned": bool(other.is_pinned),
                "timeslot_id": other.timeslot_id,
                "week_type": getattr(other.week_type, "value", other.week_type),
                "duration_minutes": other.duration_minutes,
                "resources": [room],
            } for other in blocking],
            course=course,
        )

    @validates('classroom_id')
    def _validate_classroom_id_immutable(self, key, value):
        """
        Rejette un changement RÉEL de classroom_id sur une ligne déjà persistée — pas sa simple
        présence dans les vals soumis. GenericListModal.vue::onUpdateItem soumet TOUJOURS la ligne
        entière (tous ses champs, classroom_id inclus) à chaque édition, y compris pour un simple
        changement de `quantity` seule (bug constaté : un check sur la seule présence de la clé
        rejetait alors ce cas légitime à tort).

        `@validates` (natif SQLAlchemy), pas `@constrains` (le mécanisme propre à ce projet) :
        volontaire, pas un oubli. `@constrains` s'exécute tard (après TOUS les setattr, dans une
        boucle sur dir(instance) triée alphabétiquement) — `_cascade_decrement_parent_group_line`
        ('c' < 'v') s'exécute AVANT ce contrôle et fait sa propre requête, qui déclenche un
        autoflush : la valeur déjà modifiée est alors flushée en base avant que ce contrôle ne
        s'exécute, et plus rien ne distingue alors "valeur inchangée" de "valeur changée puis
        flushée" (vérifié empiriquement : `get_history(passive=PASSIVE_OFF)` retombait à
        has_changes()=False après cet autoflush intermédiaire, laissant passer un changement réel).
        `@validates` s'exécute de façon synchrone à l'instant du setattr lui-même, avant tout ce
        qui suit (donc avant tout risque d'autoflush) — `self.classroom_id` y vaut encore
        l'ANCIENNE valeur au moment de la comparaison.
        """
        if sa_inspect(self).transient:
            return value  # première affectation, à la création : toujours autorisée
        if self.classroom_id == value:
            return value  # valeur resoumise identique (ex: édition de `quantity` seule) : rien à rejeter
        raise ValueError(_("La salle ou le groupe d'une exigence ne peut plus être modifiée après création (seule la quantité l'est) — voir room_solver.py::_write_back_classroom_assignment pour le mécanisme de résolution."))

    @constrains('course_id', 'classroom_id')
    def _cascade_decrement_parent_group_line(self, db: Session):
        """
        Voir architecture.md / plan salles §1.5 : quand ce cours (typiquement un enfant) reçoit
        une nouvelle exigence de salle — précise OU de groupe, y compris un sous-groupe — qui est
        un descendant-ou-égal (closure table) d'un groupe G déjà déclaré sur son PARENT, la ligne
        de groupe du parent pour G est décrémentée d'autant (supprimée si elle atteint 0). Si
        cette exigence est elle-même une salle-feuille précise, elle est en plus recopiée sur le
        parent (comme les 6 autres relations de ressources, `Course._cascade_resources_to_parent`)
        — le parent et l'enfant partagent alors la même salle précise, ce qui est normal (même
        bloc horaire composé, pas deux réservations indépendantes — `hierarchy_overlap` les
        exclut déjà du contrôle de conflit dans le domaine COURSE_PLACEMENT).

        ⚠️ Cette cascade ne se déclenche QUE via CourseClassroomRequirement.create()/update()
        (CRUDMixin) — jamais via une écriture directe qui contournerait le chemin d'écriture
        normal (voir décision Option 1 du plan pour le write-back CLASSROOM_ASSIGNMENT).

        ⚠️ `_skip_ancestor_decrement` (voir sa définition plus haut) : quand cette ligne représente
        la RÉSOLUTION d'une unité de besoin déjà décomptée une fois (au moment de la création de
        la ligne de groupe d'origine, pas maintenant), l'étape 1 (copier la salle précise sur le
        parent) reste inconditionnelle — le parent doit toujours refléter la salle réellement
        utilisée — mais l'étape 2 (décompter l'ancêtre) doit être sautée, sous peine de compter
        deux fois la même unité de besoin (bug confirmé empiriquement, voir test_solver.py). Le
        flag est propagé tel quel à l'appel récursif de l'étape 1 : si le parent a lui-même un
        parent, la même unité ne doit pas non plus y être décomptée deux fois.
        """
        from backend.app.modules.timetable_base.models.classroom_closure import is_descendant_or_equal

        course = self.course
        if course is None or course.parent_id is None:
            return
        parent = course.parent
        if parent is None:
            return

        is_leaf = not self.classroom.children_classrooms

        # 1. Si c'est une salle-feuille précise, la recopier sur le parent (comme les 6 autres
        # relations de ressources) — sauf si déjà présente (contrainte d'unicité course/classroom).
        if is_leaf:
            already_on_parent = db.query(CourseClassroomRequirement).filter(
                CourseClassroomRequirement.course_id == parent.id,
                CourseClassroomRequirement.classroom_id == self.classroom_id,
            ).first()
            if already_on_parent is None:
                CourseClassroomRequirement.create(db, {
                    "course_id": parent.id,
                    "classroom_id": self.classroom_id,
                    "quantity": 1,
                    "_skip_ancestor_decrement": self._skip_ancestor_decrement,
                })

        if self._skip_ancestor_decrement:
            return

        # 2. Décrémenter la ligne de groupe du parent qui couvre ce classroom_id (précis ou
        # sous-groupe), s'il y en a une.
        parent_group_lines = db.query(CourseClassroomRequirement).filter(
            CourseClassroomRequirement.course_id == parent.id,
            CourseClassroomRequirement.id != self.id,
        ).all()
        for parent_line in parent_group_lines:
            if not parent_line.classroom.children_classrooms:
                continue  # pas un groupe, rien à décrémenter
            if not is_descendant_or_equal(db, parent_line.classroom_id, self.classroom_id):
                continue
            remaining = parent_line.quantity - self.quantity
            if remaining > 0:
                parent_line.update(db, {"quantity": remaining})
            else:
                parent_line.delete(db)
            break  # l'arbre étant strict, une seule ligne de groupe du parent peut couvrir ce classroom_id
