// Outils de l'assistant fournis par le module timetable_base (point d'extension `llmTools` du
// registre, voir specs/archive/reflexion_integration_llm.md §6.E) : ce que les outils génériques ne savent pas
// faire, parce qu'il faut croiser cours, créneaux, classes, groupes et salles. Lecture seule, par le
// cache partagé (context.readAll), avec les droits de l'utilisateur.
import type { LlmTool, LlmToolContext } from '../registry';
import type { GenericRecord } from '../../services/api';
import type { ReadRecord } from '../../types/api';
import { isRecord } from '../../utils/records';

const DAY_NAMES = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];

function hhmm(minutes: number): string {
  return `${Math.floor(minutes / 60)}h${String(minutes % 60).padStart(2, '0')}`;
}

function parseTime(value: unknown): number | null {
  if (typeof value === 'number') return value;
  const match = /^(\d{1,2})\s*[h:](\d{2})?$/.exec(String(value ?? '').trim());
  return match ? Number(match[1]) * 60 + Number(match[2] || 0) : null;
}

/** Deux alternances se recouvrent-elles ? W : toutes les semaines ; Q : quinzaine pas encore fixée. */
export function weeksOverlap(a: string | null | undefined, b: string | null | undefined): boolean {
  if (!a || !b || a === 'W' || b === 'W' || a === 'Q' || b === 'Q') return true;
  return a === b;
}

/** Enregistrements d'une ressource typée, sous son schéma de lecture (contrat du serveur) : ceux que
 *  `context.readAll` rend, tels que la route générique les lit. */
async function readTyped<Resource extends string>(context: LlmToolContext, resource: Resource): Promise<ReadRecord<Resource>[]> {
  return (await context.readAll(resource)) as ReadRecord<Resource>[];
}

async function byId<T extends { id: number } = GenericRecord>(records: Promise<T[]>): Promise<Map<number, T>> {
  return new Map((await records).map((item) => [item.id, item]));
}

const text = (value: unknown): string => (typeof value === 'string' ? value : '');
const nameOf = (item: unknown): string | null => (isRecord(item)
  ? text(item.name) || [item.first_name, item.last_name].filter(Boolean).join(' ') || text(item.code) || `#${item.id}`
  : null);

/** Cours d'une ressource : directement, ou par une partie de classe ou un groupe (classe). */
async function coursesOf(context: LlmToolContext, kind: string, id: number): Promise<ReadRecord<'courses'>[]> {
  const courses = await readTyped(context, 'courses');
  switch (kind) {
    case 'teacher':
      return courses.filter((course) => (course.teacher_ids || []).includes(id));
    case 'classroom': {
      const requirements = (await readTyped(context, 'course_classroom_requirements')).filter((r) => r.classroom_id === id);
      const ids = new Set(requirements.map((r) => r.course_id));
      return courses.filter((course) => ids.has(course.id));
    }
    case 'group':
      return courses.filter((course) => (course.group_ids || []).includes(id));
    case 'division': {
      const parts = new Set((await readTyped(context, 'class_parts')).filter((part) => part.division_id === id).map((part) => part.id));
      const groups = new Set((await readTyped(context, 'groups')).filter((group) => (group.class_part_ids || []).some((p: number) => parts.has(p))).map((g) => g.id));
      return courses.filter((course) => (course.division_ids || []).includes(id)
        || (course.class_part_ids || []).some((p: number) => parts.has(p))
        || (course.group_ids || []).some((g: number) => groups.has(g)));
    }
    default:
      throw new Error(`Type de ressource inconnu : ${kind}. Attendu : division, group, teacher, classroom.`);
  }
}

const getTimetable: LlmTool<{ kind: string; id: number; week?: string }, { placed?: number }> = {
  name: 'get_timetable',
  description: 'Emploi du temps d\'une classe (division), d\'un groupe, d\'un enseignant ou d\'une salle : cours placés par jour et heure, avec matière, alternance (W : toutes les semaines, A, B), classes, enseignants et salles ; plus le nombre de cours non placés. Une classe inclut les cours de ses parties et de ses groupes.',
  parameters: {
    type: 'object',
    properties: {
      kind: { type: 'string', enum: ['division', 'group', 'teacher', 'classroom'] },
      id: { type: 'integer' },
      week: { type: 'string', enum: ['A', 'B'], description: 'Ne garder qu\'une semaine (facultatif)' },
    },
    required: ['kind', 'id'],
  },
  async execute(args, context) {
    const [courses, timeslots, subjects, divisions, teachers, classrooms, requirements] = await Promise.all([
      coursesOf(context, args.kind, args.id), byId(readTyped(context, 'timeslots')), byId(context.readAll('subjects')),
      byId(context.readAll('divisions')), byId(context.readAll('teachers')), byId(context.readAll('classrooms')), readTyped(context, 'course_classroom_requirements'),
    ]);
    const roomsByCourse = new Map<number, string[]>();
    for (const requirement of requirements) {
      const list = roomsByCourse.get(requirement.course_id) || [];
      list.push(nameOf(classrooms.get(requirement.classroom_id)) || `#${requirement.classroom_id}`);
      roomsByCourse.set(requirement.course_id, list);
    }
    const placed = courses.filter((course) => course.timeslot_id && (!args.week || weeksOverlap(course.week_type, args.week)));
    // Séances triées par jour puis heure (clé de tri hors du résultat).
    const sessions = placed.map((course) => {
      const slot = course.timeslot_id != null ? timeslots.get(course.timeslot_id) : undefined;
      const start = slot?.minutes_from_midnight ?? 0;
      return {
        sortKey: (slot?.day_of_week ?? 9) * 1440 + start,
        session: {
          course_id: course.id,
          day: slot ? DAY_NAMES[slot.day_of_week % 7] ?? slot.day_of_week_str : null,
          day_of_week: slot?.day_of_week,
          start: hhmm(start),
          end: hhmm(start + (course.duration_minutes || 0)),
          subject: nameOf(course.subject_id != null ? subjects.get(course.subject_id) : undefined),
          name: course.name,
          week: course.week_type,
          classes: (course.division_ids || []).map((d: number) => nameOf(divisions.get(d))),
          teachers: (course.teacher_ids || []).map((t: number) => nameOf(teachers.get(t))),
          rooms: roomsByCourse.get(course.id) || [],
        },
      };
    }).sort((a, b) => a.sortKey - b.sortKey).map(({ session }) => session);
    return {
      kind: args.kind, id: args.id,
      placed: sessions.length,
      unplaced: courses.filter((course) => !course.timeslot_id).length,
      sessions,
    };
  },
  summarize: (args, result) => `Lu : emploi du temps (${args.kind} ${args.id}, ${result.placed ?? 0} cours placés)`,
};

/** Paramètres de find_free_rooms (vérifiés contre `parameters`, harness.ts). */
type FindFreeRoomsArgs = { day_of_week: number; start: string; duration_hours?: number; week?: string; min_capacity?: number };

const findFreeRooms: LlmTool<FindFreeRoomsArgs, { day?: string; from?: string; free_count?: number }> = {
  name: 'find_free_rooms',
  description: 'Salles libres sur une plage horaire d\'un jour (et une semaine A ou B si besoin), avec capacité, type et site. Un groupe de salles n\'est pas une salle : il est exclu.',
  parameters: {
    type: 'object',
    properties: {
      day_of_week: { type: 'integer', description: '1 = lundi … 6 = samedi' },
      start: { type: 'string', description: 'Heure de début, ex. "10h00" ou "10:00"' },
      duration_hours: { type: 'number', description: 'Durée en heures (1 par défaut ; 1.5 pour 1h30)' },
      week: { type: 'string', enum: ['W', 'A', 'B'], description: 'W (par défaut) : toutes les semaines' },
      min_capacity: { type: 'integer' },
    },
    required: ['day_of_week', 'start'],
  },
  async execute(args, context) {
    const start = parseTime(args.start);
    if (start === null) throw new Error(`Heure illisible : ${args.start}. Exemple : "10h00".`);
    // En heures, comme toutes les durées présentées au modèle (outils génériques, glossaire).
    const hours = args.duration_hours ?? 1;
    if (!(hours > 0 && hours <= 12)) throw new Error(`Durée invalide : ${args.duration_hours}. Une durée en heures, entre 0 et 12 (ex. 1.5 pour 1h30).`);
    const end = start + Math.round(hours * 60);
    const week = args.week || 'W';
    const [courses, timeslots, classrooms, requirements, sites, types] = await Promise.all([
      readTyped(context, 'courses'), byId(readTyped(context, 'timeslots')), readTyped(context, 'classrooms'),
      readTyped(context, 'course_classroom_requirements'), byId(context.readAll('sites')), byId(context.readAll('ref_classroom_types')).catch(() => new Map<number, GenericRecord>()),
    ]);
    const coursesById = new Map(courses.map((course) => [course.id, course]));
    const busy = new Set<number>();
    for (const requirement of requirements) {
      const course = coursesById.get(requirement.course_id);
      const slot = course?.timeslot_id ? timeslots.get(course.timeslot_id) : null;
      if (!course || !slot || slot.day_of_week !== args.day_of_week || !weeksOverlap(course.week_type, week)) continue;
      const courseStart = slot.minutes_from_midnight;
      if (courseStart < end && start < courseStart + (course.duration_minutes || 0)) busy.add(requirement.classroom_id);
    }
    const free = classrooms
      .filter((room) => !(room.children_classroom_ids || []).length && !busy.has(room.id))
      .filter((room) => !args.min_capacity || (room.capacity ?? 0) >= args.min_capacity)
      .map((room) => ({
        id: room.id, name: room.name || room.code, capacity: room.capacity ?? null,
        type: nameOf(room.ref_classroom_type_id != null ? types.get(room.ref_classroom_type_id) : undefined),
        site: nameOf(room.site_id != null ? sites.get(room.site_id) : undefined),
      }));
    return { day: DAY_NAMES[args.day_of_week % 7], from: hhmm(start), to: hhmm(end), week, free_count: free.length, busy_count: busy.size, rooms: free };
  },
  summarize: (args, result) => `Lu : salles libres ${result.day ?? ''} ${result.from ?? args.start} (${result.free_count ?? 0})`,
};

const tools: LlmTool[] = [getTimetable, findFreeRooms];
export default tools;
