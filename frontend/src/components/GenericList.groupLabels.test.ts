/**
 * Libellé d'un groupe sur une relation (`groupBy: student_id`) quand les options du champ ne sont
 * pas encore chargées : une grande ressource (les élèves d'une cité scolaire) met plusieurs
 * secondes à arriver en entier. Le groupe montre « … », puis le nom demandé au serveur pour ses
 * seules valeurs (services/displayNames.ts, comme une cellule), jamais l'identifiant brut — avant,
 * on lisait « 1 » et « 26 » au premier chargement de l'écran Aménagements.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<any>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

const NAMES: Record<string, string> = { '1': 'Arthur MOREAU', '26': 'Lina ROUSSEAU' };
const fetchDisplayName = vi.fn(async (_resource: string, id: string | number) => NAMES[String(id)]);
vi.mock('../services/displayNames', () => ({ fetchDisplayName: (r: string, id: string | number) => fetchDisplayName(r, id) }));

import GenericList from './GenericList.vue';

function monter(options: any[]) {
  setActivePinia(createPinia());
  return mount(GenericList, {
    props: {
      title: 'student_course_adjustments',
      columns: [{ key: 'student_id', label: 'Élève' }, { key: 'mode', label: 'Mode' }],
      fields: [
        { key: 'student_id', label: 'Élève', type: 'select', resource: 'students', options },
        { key: 'mode', label: 'Mode', type: 'text' },
      ] as any,
      items: [
        { id: 1, student_id: 1, mode: 'DETACHED' },
        { id: 2, student_id: 26, mode: 'DETACHED' },
        { id: 3, student_id: 26, mode: 'NOT_FOLLOWED' },
      ],
      listConfig: { groupBy: ['student_id'] },
    },
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
}

const groupTexts = (wrapper: any) => wrapper.findAll('tbody tr').map((tr: any) => tr.text().replace(/\s+/g, ' ').trim()).filter((t: string) => /\(\d\)/.test(t));

describe('GenericList — libellé d\'un groupe sur une relation', () => {
  it('options pas encore chargées : le nom demandé au serveur, jamais l\'identifiant', async () => {
    fetchDisplayName.mockClear();
    const wrapper = monter([]);
    await flushPromises();
    expect(groupTexts(wrapper)).toEqual(['Arthur MOREAU(1)', 'Lina ROUSSEAU(2)']);
    expect(fetchDisplayName.mock.calls.map((c) => String(c[1])).sort()).toEqual(['1', '26']);
    wrapper.unmount();
  });

  it('options chargées : leur libellé, sans appel au serveur', async () => {
    fetchDisplayName.mockClear();
    const wrapper = monter([{ value: 1, label: 'MOREAU Arthur' }, { value: 26, label: 'ROUSSEAU Lina' }]);
    await flushPromises();
    expect(groupTexts(wrapper)).toEqual(['MOREAU Arthur(1)', 'ROUSSEAU Lina(2)']);
    expect(fetchDisplayName).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});
