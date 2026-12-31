import { describe, it, expect, vi } from 'vitest';
import type { AppHost, LlmToolContext } from '../../registry';
import type { GenericRecord } from '../../../services/api';

// Schéma publié réduit : deux objets, une relation simple, une relation multiple, une énumération.
vi.mock('../context', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../context')>();
  return {
    ...actual,
    loadSchema: async () => ({
      paths: { '/api/generic/courses': { get: {} }, '/api/generic/divisions': { get: {} }, '/api/generic/students': { get: {} }, '/api/generic/users': { get: {} }, '/api/generic/wizard_x': { get: {} } },
      components: {
        schemas: {
          CourseStatus: { type: 'string', enum: ['UNPLACED', 'PLACED'] },
          courses_ReadPayload: {
            properties: {
              id: { type: 'integer', title: 'ID' },
              name: { type: 'string', title: 'Nom' },
              duration_minutes: { type: 'integer', title: 'Durée', ui_type: 'duration' },
              status: { $ref: '#/components/schemas/CourseStatus', title: 'Statut' },
              subject_id: { anyOf: [{ type: 'integer' }, { type: 'null' }], title: 'Matière', resource: 'subjects' },
              division_ids: { type: 'array', title: 'Classes', resource: 'divisions' },
              display_name: { type: 'string' },
            },
          },
          divisions_ReadPayload: { properties: { id: { type: 'integer' }, name: { type: 'string', title: 'Nom' } } },
          students_ReadPayload: {
            properties: {
              id: { type: 'integer' },
              last_name: { type: 'string', title: 'Nom' },
              division_id: { type: 'integer', title: 'Classe', resource: 'divisions' },
              birth_date: { type: 'string', title: 'Date de naissance' },
              email: { type: 'string', title: 'Courriel' },
              accompaniment_project_ids: { type: 'array', title: 'Accompagnement' },
            },
          },
        },
      },
    }),
  };
});
vi.mock('../screens', () => ({ loadScreens: async () => [], screenForResource: () => undefined }));

const { genericTools, describeFields, genericResources } = await import('./generic');

const data: Record<string, GenericRecord[]> = {
  courses: [
    { id: 1, name: 'Maths 6eA', duration_minutes: 60, status: 'PLACED', subject_id: 7, division_ids: [10] },
    { id: 2, name: 'Maths 6eB', duration_minutes: 60, status: 'UNPLACED', subject_id: 7, division_ids: [11] },
    { id: 3, name: 'EPS 6eA-6eB', duration_minutes: 120, status: 'UNPLACED', subject_id: 8, division_ids: [10, 11] },
  ],
  divisions: [{ id: 10, name: '6eA' }, { id: 11, name: '6eB' }],
  subjects: [{ id: 7, name: 'Mathématiques' }, { id: 8, name: 'EPS' }],
  students: [{ id: 5, last_name: 'Martin', division_id: 10, birth_date: '2014-03-02', email: 'e@example.fr', accompaniment_project_ids: [1] }],
};
const context: LlmToolContext = { host: {} as AppHost, readAll: async (resource) => data[resource] || [], displayName: async () => null, budget: 4000 };
const tool = (name: string) => genericTools.find((t) => t.name === name)!;
type ReadResult = {
  record?: Record<string, unknown>; records?: unknown[]; omitted_personal_fields?: string[];
  total?: number; returned?: number; truncated?: boolean; durations_in_hours?: string[];
};

describe('outils génériques de l\'assistant', () => {
  it('liste les objets lisibles, sans comptes ni assistants', async () => {
    expect(await genericResources()).toEqual(['courses', 'divisions', 'students']);
    await expect(describeFields('users')).rejects.toThrow('non accessible');
  });

  it('décrit les champs : type, relation, valeurs possibles', async () => {
    const fields = await describeFields('courses');
    expect(fields.find((f) => f.name === 'status')).toMatchObject({ type: 'enum', values: ['UNPLACED', 'PLACED'] });
    expect(fields.find((f) => f.name === 'subject_id')).toMatchObject({ type: 'integer', resource: 'subjects' });
    expect(fields.some((f) => f.name === 'display_name')).toBe(false);
  });

  it('cherche par domaine, y compris sur un champ multiple, et rend les relations par leur nom', async () => {
    const result = await tool('search_records').execute({
      resource: 'courses', domain: [['status', '=', 'UNPLACED'], ['division_ids', '=', 11]], fields: ['name', 'subject_id', 'division_ids'],
    }, context) as ReadResult;
    expect(result.total).toBe(2);
    expect(result.records).toEqual([
      { id: 2, name: 'Maths 6eB', subject_id: { id: 7, name: 'Mathématiques' }, division_ids: ['6eB'] },
      { id: 3, name: 'EPS 6eA-6eB', subject_id: { id: 8, name: 'EPS' }, division_ids: ['6eA', '6eB'] },
    ]);
  });

  it('refuse un champ ou un opérateur inconnu au lieu de tout renvoyer', async () => {
    await expect(tool('search_records').execute({ resource: 'courses', domain: [['teacher', '=', 1]] }, context)).rejects.toThrow('Champ inconnu');
    await expect(tool('search_records').execute({ resource: 'courses', domain: [['status', '~', 1]] }, context)).rejects.toThrow('Opérateur inconnu');
  });

  it('tronque au budget et le signale', async () => {
    const result = await tool('search_records').execute({ resource: 'courses' }, { ...context, budget: 150 }) as ReadResult;
    expect(result.truncated).toBe(true);
    expect(result.total).toBe(3);
    expect(result.returned).toBeLessThan(3);
  });

  it('agrège sans renvoyer de lignes, un cours multi-classes comptant dans chacune', async () => {
    const result = await tool('aggregate').execute({
      resource: 'courses', group_by: ['division_ids'], measures: [{ op: 'count' }, { op: 'sum', field: 'duration_minutes' }],
    }, context) as ReadResult;
    expect(result.records).toEqual([
      { division_ids: '6eA', count: 2, sum_duration_minutes: 3 },
      { division_ids: '6eB', count: 2, sum_duration_minutes: 3 },
    ]);
    expect(result.durations_in_hours).toEqual(['duration_minutes']);
    const total = await tool('aggregate').execute({ resource: 'courses', domain: [['status', '=', 'UNPLACED']] }, context) as ReadResult;
    expect(total.records).toEqual([{ count: 2 }]);
  });

  it('lit un enregistrement par son identifiant', async () => {
    const result = await tool('get_record').execute({ resource: 'courses', id: 1, fields: ['name', 'status'] }, context) as ReadResult;
    expect(result.record).toEqual({ id: 1, name: 'Maths 6eA', status: 'PLACED' });
    await expect(tool('get_record').execute({ resource: 'courses', id: 99 }, context)).rejects.toThrow('Aucun enregistrement');
  });

  it('omet par défaut les données personnelles, et le signale (minimisation, SEC-5 point 8)', async () => {
    const omitted = ['birth_date', 'email', 'accompaniment_project_ids'];
    const record = await tool('get_record').execute({ resource: 'students', id: 5 }, context) as ReadResult;
    expect(record.record).toEqual({ id: 5, last_name: 'Martin', division_id: { id: 10, name: '6eA' } });
    expect(record.omitted_personal_fields).toEqual(omitted);
    const search = await tool('search_records').execute({ resource: 'students' }, context) as ReadResult;
    expect(search.records).toEqual([{ id: 5, last_name: 'Martin', division_id: { id: 10, name: '6eA' } }]);
    expect(search.omitted_personal_fields).toEqual(omitted);
    // Demandé explicitement : renvoyé, et plus signalé comme omis.
    const asked = await tool('get_record').execute({ resource: 'students', id: 5, fields: ['birth_date'] }, context) as ReadResult;
    expect(asked.record).toEqual({ id: 5, birth_date: '2014-03-02' });
    expect(asked.omitted_personal_fields).toEqual(['email', 'accompaniment_project_ids']);
    // Rien de personnel dans l'objet : pas de clé.
    const course = await tool('get_record').execute({ resource: 'courses', id: 1 }, context) as ReadResult;
    expect(course.omitted_personal_fields).toBeUndefined();
  });

  it('présente les durées en heures : description, lecture, filtre et agrégat', async () => {
    const fields = await describeFields('courses');
    expect(fields.find((f) => f.name === 'duration_minutes')).toMatchObject({ type: 'duration', unit: 'heures' });
    const long = await tool('search_records').execute({
      resource: 'courses', domain: [['duration_minutes', '>=', 1.5]], fields: ['name', 'duration_minutes'],
    }, context) as ReadResult;
    expect(long.records).toEqual([{ id: 3, name: 'EPS 6eA-6eB', duration_minutes: 2 }]);
    expect(long.durations_in_hours).toEqual(['duration_minutes']);
    const record = await tool('get_record').execute({ resource: 'courses', id: 1, fields: ['duration_minutes'] }, context) as ReadResult;
    expect(record.record?.duration_minutes).toBe(1);
    const byDuration = await tool('aggregate').execute({ resource: 'courses', group_by: ['duration_minutes'], measures: [{ op: 'avg', field: 'duration_minutes' }] }, context) as ReadResult;
    expect(byDuration.records).toEqual([
      { duration_minutes: '1', avg_duration_minutes: 1 },
      { duration_minutes: '2', avg_duration_minutes: 2 },
    ]);
  });
});
