import { defineStore } from 'pinia';
import { shallowRef, computed } from 'vue';
import type { Teacher, Classroom, Division, NonTeachingStaff, Timeslot, Course, CourseClassroomRequirement } from '../types';
import { getTimeslotHour } from '../composables/useTimeslotGrid';

// Collections en `shallowRef` (audit d'architecture FRONT-2, architecture.md § 15.AQ) : un `ref` profond
// enveloppait chaque enregistrement dans un proxy et suivait chacun de ses champs (des milliers de
// cours, d'élèves…), pour rien — une collection n'est jamais modifiée sur place : elle est
// remplacée en entier par son `set…`, ce qui suffit à recalculer les index ci-dessous.
export const useDataStore = defineStore('data', () => {
  const teachers = shallowRef<Teacher[]>([]);
  const classrooms = shallowRef<Classroom[]>([]);
  const divisions = shallowRef<Division[]>([]);
  const nonTeachingStaffs = shallowRef<NonTeachingStaff[]>([]);
  const timeslots = shallowRef<Timeslot[]>([]);
  const courses = shallowRef<Course[]>([]);
  const courseClassroomRequirements = shallowRef<CourseClassroomRequirement[]>([]);
  // Sites distants (spec.md BR-007) : id, code, nom, couleur facultative.
  const sites = shallowRef<{ id: number; code: string; name: string; color?: string | null }[]>([]);

  // Dictionnaires pour un accès en O(1)
  const teacherMap = computed(() => {
    return teachers.value.reduce((map, t) => {
      map[t.id] = t;
      return map;
    }, {} as Record<number, Teacher>);
  });

  const classroomMap = computed(() => {
    return classrooms.value.reduce((map, c) => {
      map[c.id] = c;
      return map;
    }, {} as Record<number, Classroom>);
  });

  const divisionMap = computed(() => {
    return divisions.value.reduce((map, d) => {
      map[d.id] = d;
      return map;
    }, {} as Record<number, Division>);
  });

  const nonTeachingStaffMap = computed(() => {
    return nonTeachingStaffs.value.reduce((map, s) => {
      map[s.id] = s;
      return map;
    }, {} as Record<number, NonTeachingStaff>);
  });

  const timeslotMap = computed(() => {
    return timeslots.value.reduce((map, t) => {
      map[t.id] = t;
      return map;
    }, {} as Record<number, Timeslot>);
  });

  const courseMap = computed(() => {
    return courses.value.reduce((map, c) => {
      map[c.id] = c;
      return map;
    }, {} as Record<number, Course>);
  });

  // course_id -> classroom_id[] résolus (voir plan salles §1.4) — CourseClassroomRequirement.
  // classroom_id pointe soit vers une salle précise, soit vers un groupe encore non résolu ; les
  // deux sont inclus ici tels quels (pas de distinction feuille/groupe), pour l'affichage/filtrage
  // en lecture seule de la grille EDT (TimetableGrid.vue, Sidebar.vue) — remplace l'ancien
  // Course.classroom_ids (M2M directe, supprimée avec course_classrooms, voir plan salles §1.5).
  const courseClassroomIdsMap = computed(() => {
    return courseClassroomRequirements.value.reduce((map, r) => {
      (map[r.course_id] ||= []).push(r.classroom_id);
      return map;
    }, {} as Record<number, number[]>);
  });

  const siteMap = computed(() => {
    return sites.value.reduce((map, s) => {
      map[s.id] = s;
      return map;
    }, {} as Record<number, { id: number; code: string; name: string; color?: string | null }>);
  });

  // Site de chaque cours (spec.md BR-007, « Site d'un cours ») : le site commun à toutes les salles
  // qu'il demande (un groupe de salles n'a qu'un site, porté par le groupe lui-même) ; null sans
  // salle, avec une salle sans site ou avec des salles de plusieurs sites. Même règle que la
  // collecte du calcul (sites_collection.py), pour l'affichage seulement.
  const courseSiteIdMap = computed(() => {
    const result: Record<number, number | null> = {};
    for (const [courseId, classroomIds] of Object.entries(courseClassroomIdsMap.value)) {
      const siteIds = new Set(classroomIds.map(id => (classroomMap.value[id] as any)?.site_id ?? null));
      result[Number(courseId)] = siteIds.size === 1 ? [...siteIds][0] : null;
    }
    return result;
  });

  function courseSiteId(courseId: number): number | null {
    return courseSiteIdMap.value[courseId] ?? null;
  }

  // Helper pour trouver un timeslot par jour/heure en O(1)
  // Clé: `day_of_week-hour`
  const timeslotByTimeMap = computed(() => {
    return timeslots.value.reduce((map, ts) => {
      const hour = Math.round(getTimeslotHour(ts) * 100) / 100;
      const key = `${ts.day_of_week}-${hour}`;
      map[key] = ts;
      return map;
    }, {} as Record<string, Timeslot>);
  });

  function getTimeslot(day: number, hour: number) {
    const key = `${day}-${Math.round(hour * 100) / 100}`;
    return timeslotByTimeMap.value[key];
  }

  function setTeachers(data: Teacher[]) { teachers.value = data; }
  function setClassrooms(data: Classroom[]) { classrooms.value = data; }
  function setDivisions(data: Division[]) { divisions.value = data; }
  function setNonTeachingStaffs(data: NonTeachingStaff[]) { nonTeachingStaffs.value = data; }
  function setTimeslots(data: Timeslot[]) { timeslots.value = data; }
  function setCourses(data: Course[]) { courses.value = data; }
  function setCourseClassroomRequirements(data: CourseClassroomRequirement[]) { courseClassroomRequirements.value = data; }
  function setSites(data: { id: number; code: string; name: string; color?: string | null }[]) { sites.value = data; }

  return {
    teachers, classrooms, divisions, nonTeachingStaffs, timeslots, courses, courseClassroomRequirements, sites,
    teacherMap, classroomMap, divisionMap, nonTeachingStaffMap, timeslotMap, courseMap, courseClassroomIdsMap, siteMap, courseSiteIdMap,
    getTimeslot, courseSiteId,
    setTeachers, setClassrooms, setDivisions, setNonTeachingStaffs, setTimeslots, setCourses, setCourseClassroomRequirements, setSites
  };
});
