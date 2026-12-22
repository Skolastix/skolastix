"""
Rapports du module `timetable_base` : emplois du temps (par ressource) et liste des cours. Leurs
gabarits (`*.html`, `*.css`) sont dans ce dossier, empilés au-dessus de ceux du socle
(`backend/app/core/reports/templates/`, voir reports/base.py::LayeredTemplateLoader).
"""
from . import course_list, timetable

REPORTS = [course_list.REPORT, *timetable.ALL_REPORTS]
