/**
 * Entonnoir d'un en-tête de colonne (architecture.md § 15.AO) : il ouvre « Filtre personnalisé »
 * avec une condition sur cette colonne ajoutée en ET à la fin, le curseur dans la valeur ; Entrée
 * applique le filtre et ferme la popin. Pas d'entonnoir sur une colonne qu'un filtre ne peut pas
 * porter (sous-liste…). Liste multiple : « contient le texte » sur le nom d'usage des
 * enregistrements liés, « correspond à » quand l'application fournit les champs de la ressource liée.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import type { FieldDef } from '../types/ui';

const TAGS = [
  { value: 7, label: 'Rénové', rawData: { id: 7, name: 'Rénové', color: 'vert' } },
  { value: 8, label: 'Accessible', rawData: { id: 8, name: 'Accessible', color: 'bleu' } },
];
const TAG_FIELDS = [
  { key: 'name', label: 'Nom', type: 'text' },
  { key: 'color', label: 'Couleur', type: 'text' },
];

async function monter(provide: Record<string, unknown> = {}, withOptions = true) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'sites',
      columns: [
        { key: 'name', label: 'Nom' }, { key: 'code', label: 'Code' },
        { key: 'tag_ids', label: 'Étiquettes' }, { key: 'room_ids', label: 'Salles' },
      ],
      fields: [
        { key: 'name', label: 'Nom', type: 'text' },
        { key: 'code', label: 'Code', type: 'text' },
        { key: 'tag_ids', label: 'Étiquettes', type: 'multiselect', resource: 'tags', ...(withOptions ? { options: TAGS } : {}) },
        // Sous-liste (one2many possédée) : jamais filtrable — capacité publiée par le modèle
        // (generic.py::_publish_capabilities).
        { key: 'room_ids', label: 'Salles', type: 'multiselect', resource: 'rooms', parentField: 'site_id', filterable: false },
      ] as FieldDef[],
      items: [
        { id: 1, name: 'Principal', code: 'CLG', tag_ids: [7], room_ids: [], relation_names: { tag_ids: [[7, 'Rénové']] } },
        { id: 2, name: 'Annexe', code: 'ANX', tag_ids: [8], room_ids: [], relation_names: { tag_ids: [[8, 'Accessible']] } },
        { id: 3, name: 'Annexe sud', code: 'SUD', tag_ids: [], room_ids: [] },
      ],
      listConfig: {},
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true }, provide },
  });
  await flushPromises();
  return wrapper;
}

// Lignes affichées, lues dans le nom de leur corbeille (« Supprimer « Annexe » »).
function lignesAffichees(wrapper: VueWrapper): string[] {
  return wrapper.findAll('button.btn-delete').map((b) => b.attributes('aria-label') ?? '');
}

describe('entonnoir de l\'en-tête de colonne', () => {
  it('n\'apparaît que sur les colonnes filtrables', async () => {
    const wrapper = await monter();
    const labels = wrapper.findAll('.th-filter-btn').map(b => b.attributes('aria-label'));
    expect(labels).toEqual(['Filtrer sur « Nom »', 'Filtrer sur « Code »', 'Filtrer sur « Étiquettes »']);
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

  it('liste multiple : « contient le texte » cherche dans le nom des enregistrements liés', async () => {
    const wrapper = await monter();
    await wrapper.findAll('.th-filter-btn')[2].trigger('click');
    await flushPromises();
    const operators = Array.from(document.querySelectorAll<HTMLOptionElement>('.domain-operator-select option')).map(o => o.textContent);
    // Sans fournisseur des champs de la ressource liée, pas de « correspond à ».
    expect(operators).toEqual(['contient le texte', "contient l'un de", 'ne contient aucun de', 'est vide', "n'est pas vide"]);
    const input = document.activeElement as HTMLInputElement;
    expect(input.classList.contains('domain-value-input')).toBe(true);
    input.value = 'rénov';
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await flushPromises();
    expect(lignesAffichees(wrapper)).toEqual(['Supprimer « Principal »']);
    wrapper.unmount();
  });

  it('liste multiple : « contient le texte » lit le nom porté par la ligne, sans options chargées', async () => {
    const wrapper = await monter({}, false);
    await wrapper.findAll('.th-filter-btn')[2].trigger('click');
    await flushPromises();
    const input = document.activeElement as HTMLInputElement;
    input.value = 'access';
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await flushPromises();
    expect(lignesAffichees(wrapper)).toEqual(['Supprimer « Annexe »']);
    wrapper.unmount();
  });

  // « Correspond à » (`any`, sous-filtre sur la ressource liée) n'est évalué que par le serveur
  // (audit SEP-5 temps 2) : une liste en mémoire ne le propose pas, même quand l'application fournit
  // les champs de la ressource liée. Liste servie par le serveur : GenericList.server.test.ts.
  it('liste en mémoire : pas de « correspond à », même avec les champs de la ressource liée', async () => {
    const wrapper = await monter({ resolveResourceFields: (r: string) => (r === 'tags' ? TAG_FIELDS : []) });
    await wrapper.findAll('.th-filter-btn')[2].trigger('click');
    await flushPromises();
    const operator = document.querySelector<HTMLSelectElement>('.domain-operator-select')!;
    expect(Array.from(operator.options).map(o => o.textContent)).not.toContain('correspond à');
    wrapper.unmount();
  });
});
