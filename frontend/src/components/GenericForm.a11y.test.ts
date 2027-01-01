/**
 * Accessibilité du formulaire générique (audit RGAA § 2.4, architecture.md § 31) : chaque champ est
 * relié à son libellé, l'obligation est annoncée, une erreur s'affiche sous le champ et y est
 * reliée, les onglets suivent le motif WAI-ARIA.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { nextTick } from 'vue';
import GenericForm from './GenericForm.vue';
import type { FieldDef, FormConfig } from '../types/ui';

function monter(fields: FieldDef[], modelValue: Record<string, unknown> = { id: 1, nom: 'Test' }, formConfig?: FormConfig) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: { title: 'Fiche', fields, modelValue, inline: true, formConfig },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
    attachTo: document.body,
  });
}

describe('GenericForm — accessibilité des champs', () => {
  it('relie le libellé au champ (for/id) et annonce l\'obligation', () => {
    const w = monter([{ key: 'nom', label: 'Nom', type: 'text', required: true }]);
    const label = w.find('label.form-label');
    const input = w.find('input.form-input');
    expect(label.attributes('for')).toBeTruthy();
    expect(label.attributes('for')).toBe(input.attributes('id'));
    expect(input.attributes('aria-required')).toBe('true');
    // L'astérisque est masqué aux lecteurs d'écran (aria-required suffit) et la légende l'explique.
    expect(label.find('.required-indicator').attributes('aria-hidden')).toBe('true');
    expect(w.find('.form-required-legend').exists()).toBe(true);
    w.unmount();
  });

  it('relie aussi le libellé d\'un many2one (widget du registre, composant fonctionnel)', () => {
    const w = monter(
      [{ key: 'tutor_id', label: 'Tuteur', type: 'select', resource: 'teachers', widget: 'many2one_avatar', options: [{ value: 1, label: 'Prof A' }] }],
      { id: 1, tutor_id: 1 },
    );
    const label = w.find('label.form-label');
    const input = w.find('input.searchable-select-input');
    expect(input.exists()).toBe(true);
    expect(label.attributes('for')).toBe(input.attributes('id'));
    w.unmount();
  });

  it('affiche l\'erreur sous le champ, la relie et y envoie le focus', async () => {
    const w = monter([{ key: 'nom', label: 'Nom', type: 'text', required: true }], { id: 1, nom: '' });
    await w.find('form').trigger('submit');
    await nextTick();
    await nextTick();
    const input = w.find('input.form-input');
    const error = w.find('.form-field-error');
    expect(error.exists()).toBe(true);
    expect(input.attributes('aria-invalid')).toBe('true');
    expect(input.attributes('aria-describedby')).toContain(error.attributes('id'));
    expect(document.activeElement).toBe(input.element);
    w.unmount();
  });

  it('nomme un groupe par son titre', () => {
    const w = monter(
      [{ key: 'nom', label: 'Nom', type: 'text' }],
      { id: 1, nom: 'Test' },
      { fields: [{ id: 'g', type: 'group', label: 'Identification', children: ['nom'] }] },
    );
    const group = w.find('[role="group"]');
    const title = w.find('h3.group-title');
    expect(title.text()).toBe('Identification');
    expect(group.attributes('aria-labelledby')).toBe(title.attributes('id'));
    w.unmount();
  });

  it('suit le motif « onglets » : un seul arrêt, flèches, onglet sélectionné', async () => {
    const w = monter(
      [{ key: 'nom', label: 'Nom', type: 'text' }, { key: 'note', label: 'Note', type: 'text' }],
      { id: 1, nom: 'A', note: 'B' },
      { fields: [{ id: 'nb', type: 'notebook', children: [
        { id: 'p1', type: 'page', label: 'Général', children: ['nom'] },
        { id: 'p2', type: 'page', label: 'Détails', children: ['note'] },
      ] }] },
    );
    const tabs = () => w.findAll('[role="tab"]');
    expect(w.find('[role="tablist"]').exists()).toBe(true);
    expect(tabs().map(t => t.attributes('aria-selected'))).toEqual(['true', 'false']);
    expect(tabs().map(t => t.attributes('tabindex'))).toEqual(['0', '-1']);
    await w.find('[role="tablist"]').trigger('keydown', { key: 'ArrowRight' });
    expect(tabs().map(t => t.attributes('aria-selected'))).toEqual(['false', 'true']);
    expect(w.find('[role="tabpanel"]').attributes('aria-labelledby')).toBe(tabs()[1].attributes('id'));
    w.unmount();
  });
});
