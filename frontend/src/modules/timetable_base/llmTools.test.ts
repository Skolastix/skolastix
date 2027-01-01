import { describe, it, expect } from 'vitest';
import type { AppHost, LlmToolContext } from '../registry';
import type { GenericRecord, GenericRow } from '../../services/api';
import tools, { weeksOverlap } from './llmTools';

// Lundi 8h et 10h ; classe 6eA (10) avec une partie (100) réunie en groupe (500) avec une partie de 6eB.
// Lignes lues par les outils ; celles d'une table de liaison n'ont pas d'identifiant.
const data: Record<string, GenericRow[]> = {
  timeslots: [{ id: 1, day_of_week: 1, minutes_from_midnight: 480 }, { id: 2, day_of_week: 1, minutes_from_midnight: 600 }],
  subjects: [{ id: 7, name: 'Mathématiques' }, { id: 8, name: 'Anglais' }],
  divisions: [{ id: 10, name: '6eA' }, { id: 11, name: '6eB' }],
  class_parts: [{ id: 100, division_id: 10 }, { id: 101, division_id: 11 }],
  groups: [{ id: 500, class_part_ids: [100, 101] }],
  teachers: [{ id: 3, first_name: 'Ada', last_name: 'Martin' }],
  classrooms: [{ id: 20, name: 'B12', capacity: 30 }, { id: 21, name: 'B14', capacity: 24 }, { id: 22, name: 'Bâtiment B', children_classroom_ids: [20, 21] }],
  sites: [],
  ref_classroom_types: [],
  courses: [
    { id: 1, subject_id: 7, timeslot_id: 1, duration_minutes: 120, week_type: 'W', division_ids: [10], teacher_ids: [3] },
    { id: 2, subject_id: 8, timeslot_id: 2, duration_minutes: 60, week_type: 'A', group_ids: [500], teacher_ids: [] },
    { id: 3, subject_id: 8, timeslot_id: null, duration_minutes: 60, week_type: 'W', division_ids: [10] },
  ],
  course_classroom_requirements: [{ course_id: 1, classroom_id: 20 }, { course_id: 2, classroom_id: 21 }],
};
const context: LlmToolContext = { host: {} as AppHost, readAll: async (r) => (data[r] || []) as GenericRecord[], displayName: async () => null, budget: 10000 };
const tool = (name: string) => tools.find((t) => t.name === name)!;
// Résultats des outils, lus champ par champ.
type TimetableResult = {
  placed: number; unplaced: number;
  sessions: Array<{ day: string; start: string; end: string; subject: string; week: string; teachers: string[]; rooms: string[] }>;
};
type FreeRoomsResult = { to: string; rooms: Array<{ name: string }> };

describe('outils de l\'assistant du module timetable_base', () => {
  it('alternances : W et Q recouvrent tout, A et B s\'excluent', () => {
    expect(weeksOverlap('A', 'B')).toBe(false);
    expect(weeksOverlap('A', 'W')).toBe(true);
    expect(weeksOverlap('Q', 'B')).toBe(true);
  });

  it('emploi du temps d\'une classe : ses cours, ceux de ses parties et de ses groupes', async () => {
    const result = await tool('get_timetable').execute({ kind: 'division', id: 10 }, context) as TimetableResult;
    expect(result.placed).toBe(2);
    expect(result.unplaced).toBe(1);
    expect(result.sessions.map((s) => `${s.day} ${s.start}-${s.end} ${s.subject} ${s.week}`)).toEqual([
      'lundi 8h00-10h00 Mathématiques W',
      'lundi 10h00-11h00 Anglais A',
    ]);
    expect(result.sessions[0].teachers).toEqual(['Ada Martin']);
    expect(result.sessions[0].rooms).toEqual(['B12']);
    const weekB = await tool('get_timetable').execute({ kind: 'division', id: 10, week: 'B' }, context) as TimetableResult;
    expect(weekB.placed).toBe(1);
  });

  it('salles libres : chevauchement horaire et alternance, groupes de salles exclus', async () => {
    const at9 = await tool('find_free_rooms').execute({ day_of_week: 1, start: '9h00' }, context) as FreeRoomsResult;
    expect(at9.rooms.map((r) => r.name)).toEqual(['B14']);
    const at10B = await tool('find_free_rooms').execute({ day_of_week: 1, start: '10h00', week: 'B' }, context) as FreeRoomsResult;
    expect(at10B.rooms.map((r) => r.name)).toEqual(['B12', 'B14']);
    const big = await tool('find_free_rooms').execute({ day_of_week: 1, start: '10:00', week: 'A', min_capacity: 25 }, context) as FreeRoomsResult;
    expect(big.rooms.map((r) => r.name)).toEqual(['B12']);
    await expect(tool('find_free_rooms').execute({ day_of_week: 1, start: 'midi' }, context)).rejects.toThrow('Heure illisible');
    // Durée en heures : de 8h00 à 10h00, B12 est prise par le cours de 8h (2 heures).
    const twoHours = await tool('find_free_rooms').execute({ day_of_week: 1, start: '8h00', duration_hours: 2 }, context) as FreeRoomsResult;
    expect(twoHours.to).toBe('10h00');
    expect(twoHours.rooms.map((r) => r.name)).toEqual(['B14']);
    await expect(tool('find_free_rooms').execute({ day_of_week: 1, start: '8h00', duration_hours: 90 }, context)).rejects.toThrow('Durée invalide');
  });
});
