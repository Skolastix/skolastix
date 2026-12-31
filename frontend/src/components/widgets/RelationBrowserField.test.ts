/**
 * Relation parcourue (RelationBrowserField.vue) : le bouton résume ce qui est lié (« 12
 * éléments », suivi de la loupe), sur le modèle du bouton intelligent d'Odoo (audit § 3.5). Son
 * nom accessible reprend ce résumé, précédé de l'action (« Gérer » ou « Consulter »). Vide et en
 * lecture seule, le champ affiche « — ».
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import RelationBrowserField from './RelationBrowserField.vue';

vi.mock('../../services/api', () => ({
  fetchAllGenericItems: vi.fn(async () => ({ items: [] })),
}));

async function monter(props: Partial<InstanceType<typeof RelationBrowserField>['$props']> = {}) {
  const w = mount(RelationBrowserField, {
    props: {
      modelValue: [],
      field: { resource: 'teachers', label: 'Incompatibilités' },
      ...props,
    },
    global: { stubs: { GenericListModal: true } },
  });
  await flushPromises();
  return w;
}

describe('RelationBrowserField — résumé de la relation', () => {
  it('affiche le nombre d’éléments liés suivi de la loupe', async () => {
    const w = await monter({ modelValue: [1, 2, 3] });
    const bouton = w.find('button');
    expect(bouton.attributes('type')).toBe('button');
    expect(bouton.find('.relation-browser-summary').text()).toBe('3 éléments');
    expect(bouton.find('svg').attributes('aria-hidden')).toBe('true');
  });

  it('accorde le singulier', async () => {
    const w = await monter({ modelValue: [7] });
    expect(w.find('.relation-browser-summary').text()).toBe('1 élément');
  });

  it('nomme le bouton par l’action et le résumé', async () => {
    const edition = await monter({ modelValue: [1, 2] });
    expect(edition.find('button').attributes('aria-label')).toBe('Gérer : 2 éléments');
    const lecture = await monter({ modelValue: [1, 2], disabled: true });
    expect(lecture.find('button').attributes('aria-label')).toBe('Consulter : 2 éléments');
  });

  // Paire singulier / pluriel (RelationBrowserField.vue) ; le schéma des ui.json la déclare en texte.
  const COUNT_LABEL = ['%{n} élève', '%{n} élèves'] as unknown as string;

  it('nomme la cible quand l’appelant fournit countLabel', async () => {
    const w = await monter({
      modelValue: Array.from({ length: 12 }, (_, i) => i + 1),
      widgetParams: { countLabel: COUNT_LABEL },
    });
    expect(w.find('.relation-browser-summary').text()).toBe('12 élèves');
    const un = await monter({ modelValue: [1], widgetParams: { countLabel: COUNT_LABEL } });
    expect(un.find('.relation-browser-summary').text()).toBe('1 élève');
  });

  it('affiche « — » quand la relation est vide en lecture seule', async () => {
    const w = await monter({ modelValue: [], disabled: true });
    expect(w.find('button').exists()).toBe(false);
    expect(w.find('.relation-browser-empty').text()).toBe('—');
  });

  it('garde le bouton quand la relation est vide mais modifiable', async () => {
    const w = await monter({ modelValue: [] });
    expect(w.find('.relation-browser-summary').text()).toBe('0 élément');
    expect(w.find('button').attributes('aria-label')).toBe('Gérer : 0 élément');
  });

  it('ouvre la popin au clic', async () => {
    const w = await monter({ modelValue: [1] });
    await w.find('button').trigger('click');
    expect(w.findComponent({ name: 'GenericListModal' }).exists()).toBe(true);
  });
});
