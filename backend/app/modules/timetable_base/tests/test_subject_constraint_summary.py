"""
Synthèse d'une contrainte 2 à 2 (SubjectToSubjectConstraint.summary, module timetable_base) :
un texte calculé à partir des seuls réglages actifs, pour comprendre d'un coup d'œil ce que fait
une contrainte — la fiche en compte une quinzaine sans rien qui signale lesquels sont actifs.
Objets en mémoire, sans base : la synthèse ne lit que la contrainte et ses deux matières.
"""
import backend.app.core.api.generic  # noqa: F401  (charge les modules et leurs relations)
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.timetable_base.models.constraint import (
    GroupCourseOrderEnum,
    MaxSeparationEnum,
    SubjectToSubjectConstraint,
    WeeklyOrderEnum,
)

MATHS = Subject(id=1, short_name="Maths")
EPS = Subject(id=8, short_name="EPS")


def _constraint(a=EPS, b=MATHS, **values) -> SubjectToSubjectConstraint:
    defaults = dict(
        is_optional=False, incompatible_same_half_day=False, incompatible_same_day=False,
        incompatible_two_consecutive_days=False, min_free_half_days_between=None,
        prevent_consecutive_a_then_b=False, prevent_consecutive_b_then_a=False,
        max_hours_per_day=None, max_hours_per_half_day=None, weekly_order=WeeklyOrderEnum.NONE,
        group_course_order=GroupCourseOrderEnum.NONE, max_separation=MaxSeparationEnum.NONE,
    )
    defaults.update(values)
    return SubjectToSubjectConstraint(
        target_subject_a=a, target_subject_b=b, target_subject_a_id=a.id, target_subject_b_id=b.id, **defaults,
    )


def test_succession_dans_un_sens():
    assert _constraint(prevent_consecutive_a_then_b=True).summary == "Pas Maths juste après EPS"


def test_succession_dans_les_deux_sens():
    summary = _constraint(prevent_consecutive_a_then_b=True, prevent_consecutive_b_then_a=True).summary
    assert summary == "Pas EPS et Maths à la suite"


def test_voeu_et_incompatibilite():
    assert _constraint(is_optional=True, incompatible_same_half_day=True).summary == \
        "Vœu — EPS et Maths pas la même demi-journée"


def test_horaires_cumules_au_format_heures():
    assert _constraint(max_hours_per_day=1.5).summary == "Au plus 1h30 cumulées de EPS et Maths par jour"


def test_matiere_sur_elle_meme_et_pluriel():
    assert _constraint(a=EPS, b=EPS, min_free_half_days_between=1).summary == \
        "Au moins 1 demi-journée libre entre deux cours de EPS"
    assert _constraint(a=EPS, b=EPS, min_free_half_days_between=4).summary == \
        "Au moins 4 demi-journées libres entre deux cours de EPS"


def test_plusieurs_regles_reunies():
    summary = _constraint(incompatible_same_day=True, weekly_order=WeeklyOrderEnum.A_BEFORE_B).summary
    assert summary == "EPS et Maths pas le même jour ; EPS avant Maths dans la semaine"


def test_aucune_regle_active():
    assert _constraint().summary == "Aucune règle active"


def test_nom_d_usage_identique_a_la_synthese():
    # display_name (sélecteurs, étiquettes, liens) affichait le numéro de la contrainte (repli
    # générique, faute de champ `name`) : il reprend désormais la même synthèse que `summary`.
    constraint = _constraint(prevent_consecutive_a_then_b=True)
    assert constraint.display_name == constraint.summary == "Pas Maths juste après EPS"
