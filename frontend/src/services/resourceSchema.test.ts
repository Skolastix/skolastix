/**
 * Service de lecture du schéma (audit GEN-2, services/resourceSchema.ts) : un seul endroit
 * interprète le contrat du serveur (`anyOf` d'un champ facultatif, `resource`, `options`, `ui_type`),
 * et une clé d'injection typée le partage.
 */
import { describe, it, expect } from 'vitest';
import { defineComponent, h, shallowRef } from 'vue';
import { mount } from '@vue/test-utils';
import {
  RESOURCE_SCHEMA_KEY, createResourceSchema, interfaceTypeOf, jsonTypeOf, nonNullBranch, provideResourceSchema,
  relationFieldsOf, relationTarget, schemaOf, useResourceSchema, type OpenApiSpec,
} from './resourceSchema';

const SPEC: OpenApiSpec = {
  components: {
    schemas: {
      courses_CreatePayload: {
        required: ['name'],
        properties: {
          name: { type: 'string', title: 'Nom' },
          subject_id: { anyOf: [{ type: 'integer', resource: 'subjects' }, { type: 'null' }], title: 'Matière' },
          teacher_ids: { anyOf: [{ type: 'array', items: { type: 'integer' } }, { type: 'null' }], resource: 'teachers', ui_type: 'multiselect' },
          start_date: { anyOf: [{ type: 'string', format: 'date' }, { type: 'null' }] },
          duration_minutes: { anyOf: [{ type: 'integer' }, { type: 'null' }], ui_type: 'duration' },
          week_type: { anyOf: [{ $ref: '#/components/schemas/WeekType' }, { type: 'null' }], options: [{ value: 'A', label: 'Semaine A' }] },
          days: { type: 'array', ui_type: 'multiselect', options: [{ value: 1, label: 'Lundi' }] },
          is_pinned: { type: 'boolean' },
        },
      },
      courses_ReadPayload: { properties: { id: { type: 'integer' }, display_name: {} } },
      groups_CreatePayload: { copyable: false, properties: {} },
    },
  },
};

describe('fonctions pures', () => {
  it('lit un schéma par ressource et par nature', () => {
    expect(schemaOf(SPEC, 'courses')?.required).toEqual(['name']);
    expect(schemaOf(SPEC, 'courses', 'ReadPayload')?.properties).toHaveProperty('display_name');
    expect(schemaOf(SPEC, 'inconnue')).toBeUndefined();
    expect(schemaOf(null, 'courses')).toBeUndefined();
  });

  it('déballe un champ facultatif (anyOf) : branche, type, format, ressource liée', () => {
    const props = SPEC.components!.schemas!.courses_CreatePayload.properties!;
    expect(nonNullBranch(props.subject_id)).toEqual({ type: 'integer', resource: 'subjects' });
    expect(nonNullBranch(props.week_type)).toEqual({ $ref: '#/components/schemas/WeekType' });
    expect(relationTarget(props.subject_id)).toBe('subjects');
    expect(relationTarget(props.teacher_ids)).toBe('teachers');
    expect(relationTarget(props.name)).toBeUndefined();
    expect(jsonTypeOf(props.start_date)).toEqual({ type: 'string', format: 'date' });
  });

  it('donne le type d\'interface de chaque champ', () => {
    const props = SPEC.components!.schemas!.courses_CreatePayload.properties!;
    expect(interfaceTypeOf(props.name)).toMatchObject({ type: 'text' });
    expect(interfaceTypeOf(props.subject_id)).toMatchObject({ type: 'select', resource: 'subjects' });
    expect(interfaceTypeOf(props.teacher_ids)).toMatchObject({ type: 'multiselect', resource: 'teachers' });
    expect(interfaceTypeOf(props.start_date)).toMatchObject({ type: 'date' });
    expect(interfaceTypeOf(props.duration_minutes)).toMatchObject({ type: 'duration' });
    expect(interfaceTypeOf(props.week_type)).toMatchObject({ type: 'select' });
    // Choix multiple déclaré parmi des valeurs fixes : reste multiple.
    expect(interfaceTypeOf(props.days)).toMatchObject({ type: 'multiselect' });
    expect(interfaceTypeOf(props.is_pinned)).toMatchObject({ type: 'boolean' });
  });

  it('liste les relations d\'une ressource', () => {
    expect(relationFieldsOf(schemaOf(SPEC, 'courses'))).toEqual([
      { key: 'subject_id', resource: 'subjects' },
      { key: 'teacher_ids', resource: 'teachers' },
    ]);
  });
});

describe('service et clé d\'injection typée', () => {
  it('suit le schéma chargé après coup', () => {
    const spec = shallowRef<OpenApiSpec | null>(null);
    const service = createResourceSchema(spec);
    expect(service.loaded.value).toBe(false);
    expect(service.properties('courses')).toEqual({});
    spec.value = SPEC;
    expect(service.loaded.value).toBe(true);
    expect(service.relationOf('courses', 'subject_id')).toBe('subjects');
    expect(service.property('courses', 'display_name', 'ReadPayload')).toEqual({});
    expect(service.isCopyable('courses')).toBe(true);
    expect(service.isCopyable('groups')).toBe(false);
  });

  it('est partagé par l\'application ; sans application, un service vide', () => {
    let seen: ReturnType<typeof useResourceSchema> | null = null;
    const Child = defineComponent({ setup() { seen = useResourceSchema(); return () => h('span'); } });
    const Parent = defineComponent({ setup() { provideResourceSchema(shallowRef(SPEC)); return () => h(Child); } });
    mount(Parent);
    expect(seen!.relationOf('courses', 'teacher_ids')).toBe('teachers');

    mount(Child);
    expect(seen!.loaded.value).toBe(false);

    mount(Child, { global: { provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(shallowRef(SPEC)) } } });
    expect(seen!.isCopyable('groups')).toBe(false);
  });
});

describe('champs d\'une ligne de liste', () => {
  it('lit le schéma de ligne quand il existe (sans colonne binaire), sinon celui de lecture', () => {
    const service = createResourceSchema(shallowRef<OpenApiSpec | null>({ components: { schemas: {
      teachers_ReadPayload: { properties: { id: {}, photo: {}, photo_128_version: {} } },
      teachers_ListRow: { properties: { id: {}, photo_128_version: {} } },
      subjects_ReadPayload: { properties: { id: {}, color: {} } },
    } } }));
    expect(Object.keys(service.listProperties('teachers'))).toEqual(['id', 'photo_128_version']);
    expect(Object.keys(service.listProperties('subjects'))).toEqual(['id', 'color']);
  });
});
