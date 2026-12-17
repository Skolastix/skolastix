"""
Rapports du bloc provisoire. Leur code et leurs gabarits vivent encore dans `backend/app/reports/`
(avec le moteur d'impression du socle) : ils rejoindront ce dossier quand les blocs seront séparés
(plan_modularite.md, lot 8).
"""
from backend.app.reports import course_list, timetable

REPORTS = [course_list.REPORT, *timetable.ALL_REPORTS]
