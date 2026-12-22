"""
Nom affiché d'un cours (Course.display_name, voir course.py) : son nom enregistré, ou à défaut le
nom que compute_name lui aurait donné (« Matière - Classes, Groupes - Professeurs »).

Ce qui est vérifié ici : le repli, qui évite qu'un cours sans nom — un cours enfant créé sans
toucher à ses ressources, ou inséré directement en base comme les données de démonstration —
s'affiche par son seul numéro dans les listes et les sélecteurs (constaté dans l'onglet « Cours »
de la fiche d'une salle) ; et que compute_name enregistre toujours le même nom qu'avant.
Objets en mémoire, sans base : le nom ne dépend que des relations déjà chargées.
"""
# Chargement des modules (relations entre modèles) avant de construire des objets en mémoire.
import backend.app.core.api.generic  # noqa: F401
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import Group
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course


def _course(**values) -> Course:
    return Course(
        is_composed=values.pop("is_composed", False),
        subject_relation=values.pop("subject", Subject(name="Mathématiques")),
        divisions=values.pop("divisions", [Division(name="6A")]),
        groups=values.pop("groups", [Group(name="6AG1")]),
        teachers=values.pop("teachers", [Teacher(last_name="Dupont")]),
        **values,
    )


def test_nom_enregistre_prioritaire():
    assert _course(name="Pôle Sciences").display_name == "Pôle Sciences"


def test_cours_sans_nom_affiche_le_nom_construit():
    assert _course(name=None).display_name == "Mathématiques - 6A, 6AG1 - Dupont"


def test_cours_compose_sans_nom():
    assert _course(name=None, is_composed=True).display_name == "Composé : Mathématiques"


def test_cours_sans_matiere_ni_ressource():
    course = _course(name=None, subject=None, divisions=[], groups=[], teachers=[])
    assert course.display_name == "Cours"


def test_compute_name_enregistre_le_meme_nom():
    course = _course(name=None)
    course.compute_name(db=None)
    assert course.name == "Mathématiques - 6A, 6AG1 - Dupont"
