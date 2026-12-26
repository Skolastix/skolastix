/**
 * Entonnoir d'un en-tête de colonne (architecture.md § 15.AO) : il ouvre « Filtre personnalisé »
 * avec une condition sur cette colonne ajoutée en ET à la fin, le curseur dans la valeur ; Entrée
 * applique le filtre et ferme la popin. Pas d'entonnoir sur une colonne qu'un filtre ne peut pas
 * porter (many2many…).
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

import GenericList from './GenericList.vue';

async function monter() {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'sites',
      columns: [{ key: 'name', label: 'Nom' }, { key: 'code', label: 'Code' }, { key: 'tag_ids', label: 'Étiquettes' }],
      fields: [
        { key: 'name', label: 'Nom', type: 'text' },
        { key: 'code', label: 'Code', type: 'text' },
        { key: 'tag_ids', label: 'Étiquettes', type: 'multiselect' },
      ] as any,
      items: [
        { id: 1, name: 'Principal', code: 'CLG', tag_ids: [] },
        { id: 2, name: 'Annexe', code: 'ANX', tag_ids: [] },
        { id: 3, name: 'Annexe sud', code: 'SUD', tag_ids: [] },
      ],
      listConfig: {},
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
  await flushPromises();
  return wrapper;
}

// Lignes affichées, lues dans le nom de leur corbeille (« Supprimer « Annexe » »).
function lignesAffichees(wrapper: any): string[] {
  return wrapper.findAll('button.btn-delete').map((b: any) => b.attributes('aria-label'));
}

describe('entonnoir de l\'en-tête de colonne', () => {
  it('n\'apparaît que sur les colonnes filtrables', async () => {
    const wrapper = await monter();
    const labels = wrapper.findAll('.th-filter-btn').map(b => b.attributes('aria-label'));
    expect(labels).toEqual(['Filtrer sur « Nom »', 'Filtrer sur « Code »']);
    wrapper.unmount();
  });

  it('ajoute la colonne en ET, met le curseur dans la valeur, et Entrée filtre', async () => {
    const wrapper = await monter();
    expect(lignesAffichees(wrapper)).toHaveLength(3);

    // Premier filtre sur le nom.
    await wrapper.findAll('.th-filter-btn')[0].trigger('click');
    await flushPromises();
    let input = document.activeElement as HTMLInputElement;
    expect(input.classList.contains('domain-value-input')).toBe(true);
    expect(document.querySelector<HTMLSelectElement>('.domain-operator-select')!.value).toBe('ilike');
    input.value = 'annexe';
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await flushPromises();
    expect(document.querySelector('.domain-group.is-root')).toBeNull(); // popin fermée
    expect(lignesAffichees(wrapper)).toHaveLength(2);
    expect(lignesAffichees(wrapper).every(t => t.includes('Annexe'))).toBe(true);
    // Le clic sur l'entonnoir n'a pas trié la colonne.
    expect(wrapper.find('th[aria-sort]').exists()).toBe(false);

    // Second filtre, sur le code : ajouté à la fin, en ET avec le premier.
    await wrapper.findAll('.th-filter-btn')[1].trigger('click');
    await flushPromises();
    const fieldSelects = Array.from(document.querySelectorAll<HTMLSelectElement>('.domain-field-select')).map(s => s.value);
    expect(fieldSelects).toEqual(['name', 'code']);
    expect(document.querySelector('.domain-connector-btn.is-active')!.textContent).toBe('ET');
    input = document.activeElement as HTMLInputElement;
    expect(input).toBe(document.querySelectorAll('.domain-value-input')[1]);
    input.value = 'sud';
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await flushPromises();
    expect(lignesAffichees(wrapper)).toHaveLength(1);
    expect(lignesAffichees(wrapper)[0]).toContain('Annexe sud');
    wrapper.unmount();
  });
});
