from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
    from backend.app.modules.timetable_base.models.ref_classroom_type import RefClassroomType
    from backend.app.modules.timetable_base.models.site import Site


class Classroom(Base):
    __tablename__ = "classrooms"

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — voir Teacher pour le
    # commentaire complet, même patron mutualisé sur les 7 ressources liées à un cours.
    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_classroom",
        },
    ]

    # Suppression : les cours placés qui demandent cette salle quittent la grille, dans la même
    # transaction (audit SEP-4, voir placement_impact.py).
    def _placed_courses_filter(self):
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
        return Course.classroom_requirements.any(CourseClassroomRequirement.classroom_id == self.id)

    def delete_confirmations(self, db: Session, **kwargs):
        from backend.app.core.models.base import merge_confirmations
        from backend.app.modules.timetable_base.models.placement_impact import unplace_confirmation
        return merge_confirmations(super().delete_confirmations(db, **kwargs), unplace_confirmation(db, self, self._placed_courses_filter()))

    def delete(self, db: Session, **kwargs):
        from backend.app.modules.timetable_base.models.placement_impact import unplace_courses
        self._check_instance_access(db, "unlink")
        unplace_courses(db, self._placed_courses_filter())
        return super().delete(db, **kwargs)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la salle"), "placeholder": N_("ex: S101")})
    name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom de la salle"), "placeholder": N_("ex: Salle 101")})
    # Nullable = capacité illimitée (ex: un groupe de salles "toutes équivalentes, pas de limite
    # connue") — condition posée pour l'homogénéité de groupe (_validate_capacity_homogeneity) :
    # NULL est une valeur comparable à part entière, pas une absence de contrainte.
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={"label": N_("Capacité de places"), "min": 1, "max": 200})

    ref_classroom_type_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_classroom_types.id", ondelete="RESTRICT"), nullable=True, info={"label": N_("Type de salle")})
    # Groupe de salles auquel cette salle appartient (arbre, profondeur arbitraire — voir
    # classroom_closure.py pour la closure table qui maintient l'arbre à jour). NULL = salle
    # racine (autonome, ou groupe de plus haut niveau).
    parent_classroom_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Groupe de salle")})

    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})
    site_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Site / Bâtiment")})

    # Relations de navigation
    school: Mapped[Optional["School"]] = relationship("School")
    site: Mapped[Optional["Site"]] = relationship("Site", back_populates="classrooms")
    ref_classroom_type: Mapped[Optional["RefClassroomType"]] = relationship("RefClassroomType")
    parent_classroom: Mapped[Optional["Classroom"]] = relationship("Classroom", remote_side=[id], foreign_keys=[parent_classroom_id], back_populates="children_classrooms")
    # hidden : relation AUTO-RÉFÉRENTE (Classroom -> Classroom) — exposer children_classroom_ids
    # comme colonne de liste/formulaire instancie un OwnedRelationField par salle dont
    # field.resource === "classrooms", identique à la ressource de la liste elle-même. Toute
    # mutation d'UNE salle (n'importe quel champ) dispatche resource:mutated('classrooms'), que
    # CHAQUE widget de colonne children_classroom_ids de CHAQUE AUTRE salle réagit à tort à ce
    # signal (voir OwnedRelationField.vue::onResourceMutated, qui ne filtre que par nom de
    # ressource, pas par ligne concernée) — sur une liste de N salles, ça déclenche N requêtes de
    # rechargement en cascade à chaque édition, se ré-alimentant en boucle. Déjà redondant de
    # toute façon avec parent_classroom_id (même relation vue de l'autre sens) et avec la vue
    # arbre de la liste (listConfig.treeBy) qui affiche déjà cette hiérarchie visuellement.
    children_classrooms: Mapped[list["Classroom"]] = relationship("Classroom", back_populates="parent_classroom", foreign_keys=[parent_classroom_id], info={"label": N_("Salles du groupe"), "hidden": True})
    # viewonly : Course est le seul propriétaire de CourseClassroomRequirement au sens CRUDMixin
    # (voir course_classroom_requirement.py).
    classroom_requirements: Mapped[list["CourseClassroomRequirement"]] = relationship("CourseClassroomRequirement", back_populates="classroom", viewonly=True, info={"label": N_("Cours utilisant cette salle"), "readOnly": True})

    @constrains()
    def _ensure_closure_reflexive_row(self, db: Session):
        """
        S'exécute à CHAQUE create()/update() (pas seulement quand parent_classroom_id change) :
        garantit que toute salle, même créée sans parent_classroom_id dans les vals (le cas le
        plus courant), a bien sa ligne réflexive (id, id, 0) dans classroom_closure — condition
        pour que leaf_classroom_ids_under/is_descendant_or_equal fonctionnent même pour une salle
        qui n'a jamais eu de parent ni d'enfant. Opération idempotente et bon marché (un SELECT +
        un INSERT conditionnel), volontairement inconditionnelle plutôt que scopée à un champ.
        """
        from backend.app.modules.timetable_base.models.classroom_closure import ensure_reflexive_row
        ensure_reflexive_row(db, self.id)

    @constrains('parent_classroom_id')
    def _validate_and_sync_classroom_tree(self, db: Session):
        """
        Détection de cycle (topologie d'arbre stricte, jamais un graphe) + maintenance de la
        closure table (classroom_closure.py) à chaque changement de parent_classroom_id, y
        compris la première affectation et la remise à NULL (détachement).
        """
        from backend.app.modules.timetable_base.models.classroom_closure import detect_cycle, reparent_subtree

        if self.parent_classroom_id is not None:
            if self.parent_classroom_id == self.id:
                raise ValueError(_("Une salle ne peut pas être son propre groupe parent."))
            if detect_cycle(db, self.id, self.parent_classroom_id):
                raise ValueError(_("Ce lien créerait un cycle dans l'arbre des groupes de salles."))

        reparent_subtree(db, self.id, self.parent_classroom_id)

        # Un groupe ne peut pas avoir de type de salle — nettoyage silencieux, jamais un rejet
        # (l'opération de rattachement d'un enfant ne doit jamais échouer pour cette raison).
        if self.parent_classroom_id is not None:
            new_parent = db.get(Classroom, self.parent_classroom_id)
            if new_parent is not None and new_parent.ref_classroom_type_id is not None:
                new_parent.update(db, {"ref_classroom_type_id": None})

    @constrains('ref_classroom_type_id')
    def _validate_group_has_no_type(self, db: Session):
        """Symétrique de ce qui précède : si cette salle a déjà des enfants (c'est un groupe) et
        qu'on tente de lui affecter un type, le type est ignoré silencieusement plutôt qu'un rejet."""
        if self.ref_classroom_type_id is not None and self.children_classrooms:
            self.update(db, {"ref_classroom_type_id": None})

    def _group_site_error(self, db: Session, group: "Classroom") -> ValueError:
        from backend.app.modules.timetable_base.models.site import Site

        def site_name(site_id):
            site = db.get(Site, site_id) if site_id is not None else None
            return site.name if site is not None else _("sans site")

        return ValueError(_(
            "La salle « {room} » ({room_site}) ne peut pas appartenir au groupe « {group} » ({group_site}) : "
            "toutes les salles d'un groupe sont sur le même site. Changez le site du groupe : il s'applique à toutes ses salles.",
            room=self.name, room_site=site_name(self.site_id), group=group.name, group_site=site_name(group.site_id),
        ))

    # Un seul site par groupe de salles (spec.md §10, BR-007) : toutes les salles d'un groupe,
    # sous-groupes compris, ont le même site, ou aucune n'en a. C'est ce qui donne un site connu,
    # dès le placement, à un cours qui demande un groupe. Les deux méthodes s'exécutent dans
    # l'ordre alphabétique (_run_constraints) : rattachement d'abord, puis suivi du site.
    @constrains('parent_classroom_id')
    def _site_a_join_group(self, db: Session):
        """Rattachement à un groupe : une salle sans site prend celui du groupe ; une salle d'un
        autre site (ou un groupe sans site recevant une salle qui en a un) est refusée."""
        if self.parent_classroom_id is None:
            return
        group = db.get(Classroom, self.parent_classroom_id)
        if group is None or group.site_id == self.site_id:
            return
        if self.site_id is None:
            self.update(db, {"site_id": group.site_id})
            return
        raise self._group_site_error(db, group)

    @constrains('site_id')
    def _site_b_follow_group(self, db: Session):
        """Changement de site : refusé pour une salle membre d'un groupe d'un autre site ; reporté
        sur toutes les salles et sous-groupes d'un groupe (récursivement, par leur propre update)."""
        if self.parent_classroom_id is not None:
            group = db.get(Classroom, self.parent_classroom_id)
            if group is not None and group.site_id != self.site_id:
                raise self._group_site_error(db, group)
        for child in self.children_classrooms:
            if child.site_id != self.site_id:
                child.update(db, {"site_id": self.site_id})

    @constrains('capacity', 'parent_classroom_id')
    def _validate_capacity_homogeneity(self, db: Session):
        """Toutes les salles d'un même groupe (mêmes enfants directs d'un même parent) doivent
        avoir la même capacité, ou être toutes NULL (illimitée) — jamais un mélange."""
        if self.parent_classroom_id is None:
            return
        siblings = db.query(Classroom).filter(
            Classroom.parent_classroom_id == self.parent_classroom_id,
            Classroom.id != self.id,
        ).all()
        for sibling in siblings:
            if (sibling.capacity is None) != (self.capacity is None):
                raise ValueError(_("Toutes les salles d'un même groupe doivent être soit toutes à capacité illimitée, soit toutes à la même capacité numérique."))
            if sibling.capacity is not None and sibling.capacity != self.capacity:
                raise ValueError(_("Capacité incohérente dans ce groupe de salles (attendu {capacity}).", capacity=sibling.capacity))
