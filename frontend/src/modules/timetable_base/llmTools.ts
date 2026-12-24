// Outils de l'assistant fournis par le module timetable_base (point d'extension `llmTools` du
// registre, voir specs/archive/reflexion_integration_llm.md §6.E) : ce que les outils génériques ne savent pas
// faire, parce qu'il faut croiser cours, créneaux, classes, groupes et salles. Lecture seule, par le
// cache partagé (context.readAll), avec les droits de l'utilisateur.
import type { LlmTool, LlmToolContext } from '../registry';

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

async function byId(context: LlmToolContext, resource: string): Promise<Map<number, any>> {
  return new Map((await context.readAll(resource)).map((item) => [item.id, item]));
}

const nameOf = (item: any) => item?.name || [item?.first_name, item?.last_name].filter(Boolean).join(' ') || item?.code || (item ? `#${item.id}` : null);

/** Cours d'une ressource : directement, ou par une partie de classe ou un groupe (classe). */
async function coursesOf(context: LlmToolContext, kind: string, id: number): Promise<any[]> {
  const courses = await context.readAll('courses');
  switch (kind) {
    case 'teacher':
      return courses.filter((course) => (course.teacher_ids || []).includes(id));
    case 'classroom': {
      const requirements = (await context.readAll('course_classroom_requirements')).filter((r) => r.classroom_id === id);
      const ids = new Set(requirements.map((r) => r.course_id));
      return courses.filter((course) => ids.has(course.id));
    }
    case 'group':
      return courses.filter((course) => (course.group_ids || []).includes(id));
    case 'division': {
      const parts = new Set((await context.readAll('class_parts')).filter((part) => part.division_id === id).map((part) => part.id));
      const groups = new Set((await context.readAll('groups')).filter((group) => (group.class_part_ids || []).some((p: number) => parts.has(p))).map((g) => g.id));
      return courses.filter((course) => (course.division_ids || []).includes(id)
        || (course.class_part_ids || []).some((p: number) => parts.has(p))
        || (course.group_ids || []).some((g: number) => groups.has(g)));
    }
    default:
      throw new Error(`Type de ressource inconnu : ${kind}. Attendu : division, group, teacher, classroom.`);
  }
}

const getTimetable: LlmTool = {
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
      coursesOf(context, args.kind, args.id), byId(context, 'timeslots'), byId(context, 'subjects'),
      byId(context, 'divisions'), byId(context, 'teachers'), byId(context, 'classrooms'), context.readAll('course_classroom_requirements'),
    ]);
    const roomsByCourse = new Map<number, string[]>();
    for (const requirement of requirements) {
      const list = roomsByCourse.get(requirement.course_id) || [];
      list.push(nameOf(classrooms.get(requirement.classroom_id)) || `#${requirement.classroom_id}`);
      roomsByCourse.set(requirement.course_id, list);
    }
    const placed = courses.filter((course) => course.timeslot_id && (!args.week || weeksOverlap(course.week_type, args.week)));
    const sessions = placed.map((course) => {
      const slot = timeslots.get(course.timeslot_id);
      const start = slot?.minutes_from_midnight ?? 0;
      return {
        course_id: course.id,
        day: slot ? DAY_NAMES[slot.day_of_week % 7] ?? slot.day_of_week_str : null,
        day_of_week: slot?.day_of_week,
        start: hhmm(start),
        end: hhmm(start + (course.duration_minutes || 0)),
        _sort: (slot?.day_of_week ?? 9) * 1440 + start,
        subject: nameOf(subjects.get(course.subject_id)),
        name: course.name,
        week: course.week_type,
        classes: (course.division_ids || []).map((d: number) => nameOf(divisions.get(d))),
        teachers: (course.teacher_ids || []).map((t: number) => nameOf(teachers.get(t))),
        rooms: roomsByCourse.get(course.id) || [],
      };
    }).sort((a, b) => a._sort - b._sort).map(({ _sort, ...rest }) => rest);
    return {
      kind: args.kind, id: args.id,
      placed: sessions.length,
      unplaced: courses.filter((course) => !course.timeslot_id).length,
      sessions,
    };
  },
  summarize: (args, result) => `Lu : emploi du temps (${args.kind} ${args.id}, ${result?.placed ?? 0} cours placés)`,
};

const findFreeRooms: LlmTool = {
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
      context.readAll('courses'), byId(context, 'timeslots'), context.readAll('classrooms'),
      context.readAll('course_classroom_requirements'), byId(context, 'sites'), byId(context, 'ref_classroom_types').catch(() => new Map()),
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
        type: nameOf(types.get(room.ref_classroom_type_id)), site: nameOf(sites.get(room.site_id)),
      }));
    return { day: DAY_NAMES[args.day_of_week % 7], from: hhmm(start), to: hhmm(end), week, free_count: free.length, busy_count: busy.size, rooms: free };
  },
  summarize: (args, result) => `Lu : salles libres ${result?.day ?? ''} ${result?.from ?? args.start} (${result?.free_count ?? 0})`,
};

export default [getTimetable, findFreeRooms] satisfies LlmTool[];
