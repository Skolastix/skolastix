/**
 * Collections du store `data` en `shallowRef` (audit d'architecture FRONT-2, architecture.md
 * § 15.AQ) : les enregistrements ne sont pas enveloppés dans des proxys ; les index suivent le
 * remplacement d'une collection.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { isReactive } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { useDataStore } from './data';
import type { Course, Teacher } from '../types';

beforeEach(() => setActivePinia(createPinia()));

describe('store data — collections superficielles', () => {
  it('les enregistrements restent des objets bruts', () => {
    const store = useDataStore();
    store.setCourses([{ id: 1, timeslot_id: 12 } as unknown as Course]);
    expect(isReactive(store.courses)).toBe(false);
    expect(isReactive(store.courses[0])).toBe(false);
    expect(isReactive(store.courseMap[1])).toBe(false);
  });

  it('les index suivent le remplacement de la collection', () => {
    const store = useDataStore();
    store.setTeachers([{ id: 1, last_name: 'A' } as unknown as Teacher]);
    expect(store.teacherMap[1].last_name).toBe('A');
    store.setTeachers([{ id: 1, last_name: 'B' }, { id: 2 }] as unknown as Teacher[]);
    expect(store.teacherMap[1].last_name).toBe('B');
    expect(Object.keys(store.teacherMap)).toEqual(['1', '2']);
  });
});
