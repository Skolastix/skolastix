/**
 * Titre de groupe servant de libellé : un groupe titré dont le seul élément est un champ sans
 * libellé (`label: null`, typiquement une liste pleine largeur) affiche l'aide « ? » de ce
 * champ à côté de son titre — sans quoi elle disparaissait avec le libellé (fiche Élève, onglet
 * Accompagnement).
 */
import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import type { FieldDef, LayoutNode } from '../types/ui';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchGenericActions: vi.fn(async () => []),
}));

const CHAMPS: FieldDef[] = [
  { key: 'notes', label: 'Notes', type: 'text', help: 'Aide des notes.' },
  { key: 'nom', label: 'Nom', type: 'text' },
];

function monter(groupe: Partial<LayoutNode>) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: {
      title: 'Fiche',
      fields: CHAMPS,
      modelValue: { id: 1, notes: '', nom: '' },
      inline: true,
      formConfig: { fields: [{ id: 'g', type: 'group', label: 'Notes de suivi', col: 1, ...groupe }] },
    },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
  });
}

describe('GenericForm — aide dans le titre de groupe', () => {
  it("affiche l'aide du champ sans libellé à côté du titre, hors du titre lui-même", () => {
    const w = monter({ children: [{ key: 'notes', label: null }] });
    const row = w.find('.group-title-row');
    expect(row.exists()).toBe(true);
    expect(row.find('h3.group-title').text()).toBe('Notes de suivi');
    const tooltip = row.findComponent({ name: 'BaseTooltip' });
    expect(tooltip.exists()).toBe(true);
    // Même id que l'aide d'un champ libellé : l'aria-describedby du champ la retrouve.
    const helpId = tooltip.props('id') as string;
    expect(helpId).toMatch(/-f-notes-help$/);
    expect(w.find(`[aria-describedby~="${helpId}"]`).exists()).toBe(true);
  });

  it('garde un titre simple quand le champ a son libellé', () => {
    const w = monter({ children: [{ key: 'notes' }] });
    expect(w.find('.group-title-row').exists()).toBe(false);
    expect(w.find('h3.group-title').exists()).toBe(true);
  });

  it('garde un titre simple quand le groupe contient plusieurs éléments', () => {
    const w = monter({ children: [{ key: 'notes', label: null }, { key: 'nom' }] });
    expect(w.find('.group-title-row').exists()).toBe(false);
  });
});
