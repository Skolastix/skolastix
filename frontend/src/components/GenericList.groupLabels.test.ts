/**
 * Libellé d'un groupe sur une relation (`groupBy: student_id`) quand les options du champ ne sont
 * pas encore chargées (une grande ressource, les élèves d'une cité scolaire, met plusieurs secondes
 * à arriver en entier) ou n'ont pas la valeur (droit de lecture restreint) : le nom lu dans les
 * lignes (`relation_names`, utils/relationNames.ts), comme la cellule, sans aucune requête —
 * jamais l'identifiant brut (avant, on lisait « 1 » et « 26 » au premier chargement de l'écran
 * Aménagements), ni une requête par valeur (audit FRONT-6, point 1).
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const apiFetch = vi.fn<(...args: unknown[]) => Promise<{ ok: boolean; json: () => Promise<unknown> }>>(async () => ({ ok: true, json: async () => ({}) }));
vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  apiFetch: (...args: unknown[]) => apiFetch(...args),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import type { FieldDef } from '../types/ui';

const ROWS = [
  { id: 1, student_id: 1, mode: 'DETACHED', relation_names: { student_id: [1, 'Arthur MOREAU'] } },
  { id: 2, student_id: 26, mode: 'DETACHED', relation_names: { student_id: [26, 'Lina ROUSSEAU'] } },
  { id: 3, student_id: 26, mode: 'NOT_FOLLOWED', relation_names: { student_id: [26, 'Lina ROUSSEAU'] } },
];

function monter(options: NonNullable<FieldDef['options']>, items: Array<Record<string, unknown>> = ROWS, groupBy = 'student_id') {
  setActivePinia(createPinia());
  return mount(GenericList, {
    props: {
      title: 'student_course_adjustments',
      columns: [{ key: 'student_id', label: 'Élève' }, { key: 'mode', label: 'Mode' }],
      fields: [
        { key: 'student_id', label: 'Élève', type: 'select', resource: 'students', options },
        { key: 'teacher_ids', label: 'Professeurs', type: 'multiselect', resource: 'teachers', options: [] },
        { key: 'mode', label: 'Mode', type: 'text' },
      ] as FieldDef[],
      items,
      listConfig: { groupBy: [groupBy] },
    },
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
}

const groupTexts = (wrapper: VueWrapper) => wrapper.findAll('tbody tr').map((tr) => tr.text().replace(/\s+/g, ' ').trim()).filter((t: string) => /\(\d\)/.test(t));

describe('GenericList — libellé d\'un groupe sur une relation', () => {
  it('options pas encore chargées : le nom lu dans les lignes, sans requête', async () => {
    apiFetch.mockClear();
    const wrapper = monter([]);
    await flushPromises();
    expect(groupTexts(wrapper)).toEqual(['Arthur MOREAU(1)', 'Lina ROUSSEAU(2)']);
    expect(apiFetch.mock.calls.filter((c) => String(c[0]).includes('display_name'))).toEqual([]);
    wrapper.unmount();
  });

  it('options chargées : leur libellé', async () => {
    const wrapper = monter([{ value: 1, label: 'MOREAU Arthur' }, { value: 26, label: 'ROUSSEAU Lina' }]);
    await flushPromises();
    expect(groupTexts(wrapper)).toEqual(['MOREAU Arthur(1)', 'ROUSSEAU Lina(2)']);
    wrapper.unmount();
  });

  it('many2many : la ligne dans le groupe de chacune de ses valeurs, avec leur nom', async () => {
    const wrapper = monter([], [
      { id: 1, teacher_ids: [3, 4], relation_names: { teacher_ids: [[3, 'DUPONT Jean'], [4, 'MARTIN Léa']] } },
      { id: 2, teacher_ids: [4], relation_names: { teacher_ids: [[4, 'MARTIN Léa']] } },
    ], 'teacher_ids');
    await flushPromises();
    expect(groupTexts(wrapper).sort()).toEqual(['DUPONT Jean(1)', 'MARTIN Léa(2)']);
    wrapper.unmount();
  });

  it('valeur sans option ni nom dans la ligne : « Élément n° … », jamais l\'identifiant brut', async () => {
    const wrapper = monter([], [{ id: 1, student_id: 7, mode: 'DETACHED' }]);
    await flushPromises();
    expect(groupTexts(wrapper)).toEqual(['Élément n° 7(1)']);
    wrapper.unmount();
  });
});
