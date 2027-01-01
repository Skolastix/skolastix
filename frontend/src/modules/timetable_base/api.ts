// Appels d'API propres au module timetable_base (audit d'architecture MOD-2) : les gestes de la
// grille, méthodes de `Course`, et l'emploi du temps effectif d'un élève, méthode de lecture de
// `Student` — toutes appelées par le mécanisme générique (`/call/<méthode>`) : le module n'a plus de
// route propre. Le socle (services/api.ts) ne garde que l'API générique.
import { callClassMethod, callInstanceMethod } from '../../services/api';
import type { Course } from './types';

// ==========================================
// GESTES DE LA GRILLE (audit d'architecture GEN-5)
// ==========================================
// Méthodes de `Course` appelées par le mécanisme générique (`/call/<méthode>`, comme toute action
// d'un modèle ; backend/app/modules/timetable_base/models/course_placement_actions.py) : même jeton
// d'écriture, même mode exclusif, même enveloppe d'erreur que le reste de l'API. Un chevauchement
// lève une `ApiError` de code `PLACEMENT_CONFLICT` (`details.conflicts`, `details.course`), que le
// module timetable_base présente dans sa fenêtre de conflit (services/errorBehaviors.ts).

/** Cours touchés par un geste, et leurs enfants, sérialisés comme par l'API générique. */
export interface PlacementResult {
  status: string;
  courses: Course[];
}

function callCourseMethod(courseId: number, method: string, kwargs: Record<string, unknown>): Promise<PlacementResult> {
  return callInstanceMethod('courses', courseId, method, { kwargs });
}

/** « Réinitialiser » : tous les cours retirés de la grille et désépinglés. */
export async function resetTimetable(): Promise<{ status: string }> {
  return callClassMethod('courses', 'reset_placements');
}

/** Place, retire (`timeslotId: null`) ou épingle un cours, en une transaction. */
export async function updateCourse(
  courseId: number,
  timeslotId: number | null,
  isPinned?: boolean,
  weekType?: 'A' | 'B'
): Promise<PlacementResult> {
  const vals: Record<string, unknown> = { timeslot_id: timeslotId };
  if (isPinned !== undefined) vals.is_pinned = isPinned;
  if (weekType !== undefined) vals.week_type = weekType;
  return callCourseMethod(courseId, 'set_placement', vals);
}

/** Cours qui empêche un placement (`details.conflicts` d'une erreur `PLACEMENT_CONFLICT`). */
export interface PlacementConflict {
  course_id: number;
  name: string;
  pinned: boolean;
  timeslot_id: number | null;
  week_type: string;
  duration_minutes: number;
  resources: { type: 'teacher' | 'non_teaching_staff' | 'classroom' | 'division' | 'class_part' | 'detached_student'; id: number | null; name: string }[];
}

/** Le cours refusé et la place demandée (`details.course` d'une erreur `PLACEMENT_CONFLICT`). */
export interface PlacementConflictCourse {
  id: number;
  timeslot_id: number | null;
  week_type: string;
  duration_minutes: number;
}

/** Retire les cours gênants puis place le cours, en une seule transaction (tout ou rien) — avec
 *  sa nouvelle durée s'il s'agit d'un changement de durée à la souris, et la saisie de sa fiche
 *  (`values`) si le refus venait de son enregistrement. */
export async function placeCourseDisplacing(courseId: number, timeslotId: number, displaceIds: number[], weekType?: 'A' | 'B', durationMinutes?: number, values?: Record<string, unknown>) {
  return callCourseMethod(courseId, 'place_displacing', {
    timeslot_id: timeslotId, displace_ids: displaceIds, week_type: weekType ?? null, duration_minutes: durationMinutes ?? null,
    ...(values ? { values } : {}),
  });
}

/** Change la durée d'un cours placé (bord bas), et son créneau pour le bord haut. */
export async function resizeCourse(courseId: number, durationMinutes: number, timeslotId?: number) {
  return callCourseMethod(courseId, 'set_placement', timeslotId !== undefined
    ? { timeslot_id: timeslotId, duration_minutes: durationMinutes }
    : { duration_minutes: durationMinutes });
}

export interface StudentTimetable {
  date: string;
  student: { id: number; name: string; division: string | null; groups: string[] };
  fragments: { course_id: number; timeslot_id: number; duration_minutes: number; week_type: 'W' | 'A' | 'B'; kind: string; partial: boolean }[];
}

/** Emploi du temps effectif d'un élève (filtre « Élèves » du visualiseur, onglet « Emploi du temps »
 *  de sa fiche), règles de l'impression : méthode de lecture `timetable` de l'élève
 *  (backend/app/modules/timetable_base/models/student.py), droits de lecture des élèves et des cours. */
export async function fetchStudentTimetable(studentId: number): Promise<StudentTimetable> {
  return callInstanceMethod('students', studentId, 'timetable');
}

export interface CoursePlace {
  id: number;
  timeslot_id: number | null;
  week_type: string;
  duration_minutes: number;
}

/** « Annuler » d'un geste de la grille : remet les cours à leur place d'avant, en une transaction. */
export async function restoreCoursePlaces(places: CoursePlace[]): Promise<PlacementResult> {
  return callClassMethod('courses', 'restore_places', { kwargs: { places } });
}

/** « Inverser A et B » : les cours en semaine A passent en B et inversement, en une transaction. */
export async function swapCourseWeeks(courseIds: number[]): Promise<PlacementResult> {
  return callClassMethod('courses', 'swap_weeks', { kwargs: { course_ids: courseIds } });
}

/** Échange deux cours : celui-ci prend la place visée, l'autre l'ancienne place de celui-ci. */
export async function swapCourses(courseId: number, otherId: number, timeslotId: number, weekType?: 'A' | 'B') {
  return callCourseMethod(courseId, 'swap_with', { other_id: otherId, timeslot_id: timeslotId, week_type: weekType ?? null });
}
