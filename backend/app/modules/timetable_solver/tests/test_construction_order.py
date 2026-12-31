"""
Ordre de construction « les cours les plus contraints d'abord » (lot 3, roadmap.md ;
course_placement_common.py::order_courses_for_construction) : données pures, sans base.
"""
from backend.app.modules.timetable_solver.models.course_placement_common import (
    CourseData,
    PreferenceData,
    TimeslotData,
    _unsuited_minutes_by_resource,
    construction_order_key,
    order_courses_for_construction,
)

# Lundi 8 h-12 h, quatre créneaux d'une heure.
SLOTS = [TimeslotData(id=i + 1, day_of_week=1, minutes_from_midnight=480 + 60 * i, absolute_end_of_day=720, noon_boundary_minutes=720)
         for i in range(4)]


def _course(id, duration=60, teachers=(), divisions=(), move_penalized=False):
    return CourseData(id=id, duration_minutes=duration, teacher_ids=list(teachers), division_ids=list(divisions),
                      all_division_ids=list(divisions), move_penalized=move_penalized)


def _unsuited(resource_type, resource_id, slot_id):
    return PreferenceData(id=slot_id * 100 + resource_id, resource_type=resource_type, resource_id=resource_id,
                          timeslot_id=slot_id, preference_level="Unsuited")


def test_creneaux_possibles_duree_et_indisponibilites():
    # Enseignant 7 indisponible à 9 h ; un cours de 2 h ne peut commencer qu'à 8 h, 9 h ou 10 h
    # (fin de journée à 12 h), et pas à 8 h ni 9 h si 9 h est indisponible : reste 10 h.
    unsuited = _unsuited_minutes_by_resource([_unsuited("Teacher", 7, 2)], SLOTS)
    assert construction_order_key(_course(1, 120, teachers=[7]), unsuited, SLOTS)[0] == 1
    assert construction_order_key(_course(2, 60, teachers=[7]), unsuited, SLOTS)[0] == 3
    assert construction_order_key(_course(3, 60, teachers=[8]), unsuited, SLOTS)[0] == 4
    # Une préférence qui n'est pas une indisponibilité stricte ne compte pas.
    soft = PreferenceData(id=1, resource_type="Teacher", resource_id=8, timeslot_id=1, preference_level="Undesirable")
    assert construction_order_key(_course(4, 60, teachers=[8]), _unsuited_minutes_by_resource([soft], SLOTS), SLOTS)[0] == 4


def test_ordre_le_plus_contraint_d_abord_puis_le_plus_long_puis_le_plus_de_ressources():
    preferences = [_unsuited("Division", 1, 1), _unsuited("Division", 1, 2)]
    free_short = _course(10, 60, divisions=[2])
    free_long = _course(11, 120, divisions=[2])
    free_long_two_teachers = _course(12, 120, teachers=[5, 6], divisions=[2])
    constrained = _course(13, 60, divisions=[1])  # 2 créneaux possibles sur 4
    ordered = order_courses_for_construction([free_short, free_long, free_long_two_teachers, constrained], preferences, SLOTS)
    # Les cours de 2 h n'ont que 3 débuts possibles : ils passent avant le cours libre de 1 h (4).
    assert [c.id for c in ordered] == [13, 12, 11, 10]


def test_gel_souple_la_selection_reste_en_tete():
    frozen_constrained = _course(20, 60, divisions=[1], move_penalized=True)
    selected_free = _course(21, 60, divisions=[2])
    ordered = order_courses_for_construction([frozen_constrained, selected_free], [_unsuited("Division", 1, 1)], SLOTS)
    assert [c.id for c in ordered] == [21, 20]
