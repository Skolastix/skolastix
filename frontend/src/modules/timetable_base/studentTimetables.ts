// Emploi du temps effectif d'élèves (spec.md, « Filtre par élève ») : réponses du serveur et morceaux
// prêts pour la grille. Servi au filtre « Élèves » du visualiseur (timetable.ts, état partagé) et à
// l'onglet « Emploi du temps » de la fiche Élève (TimetableView.vue, état propre à la fiche, dont
// les watch s'arrêtent avec elle). Ne lit rien de timetable.ts : les cours sont passés en paramètre.
import { computed, ref, watch } from 'vue';
import type { Ref } from 'vue';
import type { Course } from './types';
import * as timetableApi from './api';
import { $gettext } from '../../i18n';
import { errorMessage } from '../../services/apiError';

export function useStudentTimetables(studentIds: Ref<number[]>, courses: Ref<Course[]>, onError: (message: string) => void) {
  // Recalculé par le serveur à chaque changement d'un cours (déplacement, durée, semaine…) : même
  // calcul et même mise en forme que l'impression.
  const studentTimetables = ref<Record<number, timetableApi.StudentTimetable>>({});
  let fetchToken = 0;
  async function refresh() {
    const ids = [...studentIds.value];
    const token = ++fetchToken;
    if (ids.length === 0) { studentTimetables.value = {}; return; }
    try {
      const results = await Promise.all(ids.map(id => timetableApi.fetchStudentTimetable(id)));
      if (token !== fetchToken) return;
      studentTimetables.value = Object.fromEntries(results.map(r => [r.student.id, r]));
    } catch (err: unknown) {
      if (token === fetchToken) onError(errorMessage(err, $gettext('Impossible de charger l\'emploi du temps de l\'élève.')));
    }
  }
  // Signature des cours : ce qui change l'emploi du temps d'un élève.
  const coursesSignature = computed(() => courses.value
    .map(c => `${c.id}:${c.timeslot_id}:${c.duration_minutes}:${c.week_type}`).join('|'));
  watch([studentIds, coursesSignature], () => { refresh(); }, { immediate: true });

  /** Morceaux des élèves, prêts pour la grille : copie du cours, heure et durée du morceau. */
  const studentCourses = computed<Course[]>(() => {
    const byId = new Map(courses.value.map(c => [c.id, c]));
    return studentIds.value.flatMap(studentId => (studentTimetables.value[studentId]?.fragments || []).flatMap(f => {
      const course = byId.get(f.course_id);
      if (!course) return [];
      return [{
        ...course,
        timeslot_id: f.timeslot_id,
        duration_minutes: f.duration_minutes,
        week_type: f.week_type,
        student_piece: { student_id: studentId, key: `${studentId}-${f.course_id}-${f.timeslot_id}-${f.week_type}`, partial: f.partial },
      }];
    }));
  });

  return { studentTimetables, studentCourses };
}
