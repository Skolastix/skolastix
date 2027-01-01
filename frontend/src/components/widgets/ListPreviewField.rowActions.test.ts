/**
 * Actions par ligne d'une liste intégrée (architecture.md § 33.E) : la méthode est celle de
 * l'ENREGISTREMENT DE LA FICHE (ressource `parentResource`), avec la ligne en paramètre `row` ; la
 * fiche et les ressources renvoyées dans `mutated` sont signalées modifiées. Désactivée, la liste ne
 * montre aucune action.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';

const callInstanceMethod = vi.fn(async () => ({ status: 'ok', mutated: ['courses'] }));
vi.mock('../../services/api', () => ({ callInstanceMethod: (...args: unknown[]) => callInstanceMethod(...(args as [])) }));

import ListPreviewField from './ListPreviewField.vue';

const ROWS = [{ id: 1, course_id: 3, staff_id: 9, course_label: 'Maths 6A' }];
const PARAMS = {
  columns: [{ key: 'course_label', label: 'Cours' }],
  listConfig: { rowActions: [{ id: 'assign', label: 'Affecter', method: 'rpc_assign_staff_to_course' }] },
};

function monter(props: Partial<InstanceType<typeof ListPreviewField>['$props']> = {}) {
  return mount(ListPreviewField, {
    props: { modelValue: ROWS, widgetParams: PARAMS, parentResource: 'students', parentRecord: { id: 1 }, ...props },
    global: { stubs: { GenericList: true } },
  });
}

describe('ListPreviewField — actions par ligne', () => {
  it('appelle la méthode de la fiche avec la ligne, puis signale les ressources modifiées', async () => {
    const mutated: string[] = [];
    const listener = (e: Event) => mutated.push((e as CustomEvent).detail.resource_name);
    window.addEventListener('resource:mutated', listener);
    const list = monter().findComponent({ name: 'GenericList' });
    await list.props('rowActionHandler')(PARAMS.listConfig.rowActions[0], ROWS[0]);
    expect(callInstanceMethod).toHaveBeenCalledWith('students', 1, 'rpc_assign_staff_to_course', { kwargs: { row: ROWS[0] } });
    expect(mutated.sort()).toEqual(['courses', 'students']);
    window.removeEventListener('resource:mutated', listener);
  });

  it('désactivée : aucune action montrée', () => {
    const config = monter({ disabled: true }).findComponent({ name: 'GenericList' }).props('listConfig');
    expect(config.rowActions).toEqual([]);
  });

  it('fiche pas encore enregistrée : l’action le dit', async () => {
    const list = monter({ parentRecord: {} }).findComponent({ name: 'GenericList' });
    await expect(list.props('rowActionHandler')(PARAMS.listConfig.rowActions[0], ROWS[0])).rejects.toThrow("Enregistrez d'abord la fiche.");
  });
});
