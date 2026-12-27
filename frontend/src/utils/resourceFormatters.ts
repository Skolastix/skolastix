import { useDataStore } from '../stores/data';
import { $gettext } from '../i18n';

export function getTeacherName(teachers: any[] | undefined, id: number): string {
  const store = useDataStore();
  return store.teacherMap[id]?.display_name || $gettext('Enseignant inconnu');
}

export function getDivisionName(divisions: any[] | undefined, id: number): string {
  const store = useDataStore();
  return store.divisionMap[id]?.display_name || $gettext('Classe inconnue');
}

export function getClassroomName(classrooms: any[] | undefined, id: number | null): string {
  if (id === null) return $gettext('Non affectée');
  const store = useDataStore();
  return store.classroomMap[id]?.display_name || $gettext('Salle inconnue');
}

// Type de donnée d'une ressource glissée (enseignant, classe, personnel) vers une grille par
// ressource ; valeur « type:id ». Distinct de text/plain, qui porte l'identifiant d'un cours glissé.
export const RESOURCE_DRAG_MIME = 'application/x-skolastix-resource';

export function onCourseDragStart(event: DragEvent, courseId: number) {
  if (event.dataTransfer) {
    event.dataTransfer.setData('text/plain', courseId.toString());
    event.dataTransfer.effectAllowed = 'move';
  }
}

export function getNonTeachingStaffName(staffs: any[] | undefined, id: number): string {
  const store = useDataStore();
  return store.nonTeachingStaffMap[id]?.display_name || $gettext('Personnel inconnu');
}
