def _add_marker(db, ids, params, values):
    return {**values, "demo_marker": "module de démonstration"}


VALUE_EXTENDERS = {"timetable_teacher": _add_marker}
