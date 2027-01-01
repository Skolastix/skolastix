// Noms des ressources de la grille (enseignant, classe, salle, personnel), lus dans les données du
// module (stores/data.ts), et début du glisser d'un cours. Sortis du socle (ex. utils/
// resourceFormatters.ts, audit d'architecture MOD-2) : les widgets génériques ne dépendent plus des
// données de l'emploi du temps.
import { useDataStore } from './stores/data';
import { $gettext } from '../../i18n';

export function getTeacherName(_teachers: unknown, id: number): string {
  const store = useDataStore();
  return store.teacherMap[id]?.display_name || $gettext('Enseignant inconnu');
}

export function getDivisionName(_divisions: unknown, id: number): string {
  const store = useDataStore();
  return store.divisionMap[id]?.display_name || $gettext('Classe inconnue');
}

export function getClassroomName(_classrooms: unknown, id: number | null): string {
  if (id === null) return $gettext('Non affectée');
  const store = useDataStore();
  return store.classroomMap[id]?.display_name || $gettext('Salle inconnue');
}

export function getNonTeachingStaffName(_staffs: unknown, id: number): string {
  const store = useDataStore();
  return store.nonTeachingStaffMap[id]?.display_name || $gettext('Personnel inconnu');
}

/** Titre d'un cours (carte de la grille et du volet, fiche T, messages de conflit) : sa matière
 *  (abrégé, sinon nom), sinon son propre nom — un cours composé comme une barrette de langues n'a pas
 *  de matière, mais un nom (« Barrette LV1 6e ») —, « Aucune matière » à défaut. */
export function courseTitle(
  course: { subject_id?: number | null; name?: string | null },
  subjects: ReadonlyArray<{ id: number; short_name?: string | null; name?: string | null }> | undefined,
): string {
  const subject = course.subject_id == null ? undefined : subjects?.find((s) => s.id === course.subject_id);
  return subject?.short_name || subject?.name || course.name || $gettext('Aucune matière');
}

export function onCourseDragStart(event: DragEvent, courseId: number) {
  if (event.dataTransfer) {
    event.dataTransfer.setData('text/plain', courseId.toString());
    event.dataTransfer.effectAllowed = 'move';
  }
}
