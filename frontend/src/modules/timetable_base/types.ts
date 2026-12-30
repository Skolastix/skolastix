// Types métier de l'emploi du temps (enseignants, salles, classes, créneaux, cours…), propres au module
// timetable_base (audit d'architecture MOD-2 : le socle du front ne connaît plus ces types).
//
// Audit d'architecture SEP-3 : ce sont les schémas de lecture GÉNÉRÉS depuis le contrat du serveur
// (types/api.generated.ts, `npm run api:types`), plus écrits à la main — la dérive relevée par l'audit
// (`Teacher.name`, qui n'existe pas) ne peut plus se reproduire. Seul ce que la lecture de la grille
// garantit (relations toujours présentes, projection `grid` de Course) et ce que l'interface ajoute
// (morceau d'emploi du temps d'un élève) est précisé ici.
import type { Present, Provided, ReadRecord } from '../../types/api';

export type Teacher = ReadRecord<'teachers'>;
export type NonTeachingStaff = ReadRecord<'non_teaching_staffs'>;
export type Classroom = ReadRecord<'classrooms'>;
export type Division = ReadRecord<'divisions'>;
export type Timeslot = ReadRecord<'timeslots'>;
export type Group = ReadRecord<'groups'>;
export type ClassPart = ReadRecord<'class_parts'>;
export type Material = ReadRecord<'materials'>;
export type Period = ReadRecord<'periods'>;
export type CourseClassroomRequirement = ReadRecord<'course_classroom_requirements'>;

// Relations d'un cours lues par la grille (projection `grid`) : des listes, jamais absentes.
type GridCourseRelations = 'teacher_ids' | 'non_teaching_staff_ids' | 'division_ids' | 'classroom_requirement_ids'
  | 'group_ids';

// Créneau : toujours lu par la grille, `null` pour un cours non placé.
export type Course = Omit<Provided<Present<ReadRecord<'courses'>, GridCourseRelations>, 'timeslot_id'>, 'underventilated_resource_ids'> & {
  // `classroom_requirement_ids` : dict {classroom_id: quantité restante}, pas une liste plate comme
  // les autres relations (voir plan salles §1.5) — CourseClassroomRequirement.quantity oblige. Le
  // schéma le publie en objet libre.
  underventilated_resource_ids?: (Record<string, number[]> & { classroom_requirement_ids?: Record<string, number> }) | null;
  // Morceau de l'emploi du temps effectif d'un élève (filtre « Élèves » du visualiseur) : copie du
  // cours avec l'heure, la durée et les semaines du morceau. `id` reste celui du vrai cours, que la
  // fiche T et le glisser-déposer déplacent en entier. Propre à l'interface (studentTimetables.ts).
  student_piece?: { student_id: number; key: string; partial: boolean };
};
