/**
 * Sélection demandée de l'extérieur (URL `?id=`, duplication) : la liste défile jusqu'à la ligne
 * sélectionnée quand elle est hors de vue, et ne bouge pas quand elle est déjà visible
 * (GenericList.vue, `revealSelectedRow`, 2026-12-31).
 */
import { afterEach, describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import type { FieldDef } from './list/listTypes';

const FIELDS: FieldDef[] = [{ key: 'name', label: 'Nom', type: 'text' }];
const ITEMS = Array.from({ length: 20 }, (_, i) => ({ id: i + 1, name: `Classe ${i + 1}` }));

// Pas de mise en page dans happy-dom : la ligne sélectionnée est placée à `rowTop` px sous le haut
// de la zone défilante, haute de 400 px.
function layout(rowTop: number) {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const top = this.classList.contains('selected-row') ? rowTop : 0;
    return { top, bottom: top + 44, left: 0, right: 0, width: 0, height: 44, x: 0, y: top, toJSON: () => ({}) } as DOMRect;
  });
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(400);
  // Sans débordement, happy-dom ramène scrollTop à 0 : on relève la valeur écrite.
  const written: number[] = [];
  vi.spyOn(Element.prototype, 'scrollTop', 'get').mockReturnValue(0);
  vi.spyOn(Element.prototype, 'scrollTop', 'set').mockImplementation((value: number) => { written.push(value); });
  return written;
}

async function monter(initialSelectedIds: number[]) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: { title: 'divisions', columns: [{ key: 'name', label: 'Nom' }], fields: FIELDS, items: ITEMS, initialSelectedIds },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
  await flushPromises();
  return wrapper;
}

afterEach(() => vi.restoreAllMocks());

describe('ligne sélectionnée de l\'extérieur amenée à l\'écran', () => {
  it('défile jusqu\'à une ligne hors de vue, placée au milieu de la zone', async () => {
    const written = layout(900);
    const wrapper = await monter([18]);
    expect(wrapper.find('tr.selected-row').exists()).toBe(true);
    expect(written).toEqual([900 - 200 + 22]);
    wrapper.unmount();
  });

  it('ne bouge pas quand la ligne est déjà visible', async () => {
    const written = layout(120);
    const wrapper = await monter([3]);
    expect(written).toEqual([]);
    wrapper.unmount();
  });
});
