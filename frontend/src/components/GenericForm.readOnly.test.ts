/**
 * Champ en lecture seule (info={"readOnly": True}) dans une fiche SANS mise en page déclarée
 * (architecture.md § 33.H) : désactivé, comme dans une mise en page déclarée. La mise en page
 * automatique le laissait modifiable (ex. les dates effectives d'une ligne d'emploi du temps aménagé).
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';

const FIELDS: any[] = [
  { key: 'begin_date', label: 'Date de début', type: 'date' },
  { key: 'effective_begin_date', label: 'Début effectif', type: 'date', readOnly: true },
];

function monter(formConfig?: any) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: { title: 'Ligne', fields: FIELDS, modelValue: { id: 1, begin_date: null, effective_begin_date: '2026-09-01' }, inline: true, formConfig },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
  });
}

const input = (w: any, key: string) => w.find(`input[id$="-f-${key}"]`).element as HTMLInputElement;

describe('GenericForm — lecture seule', () => {
  it('mise en page automatique : le champ en lecture seule est désactivé, les autres non', () => {
    const w = monter();
    expect(input(w, 'effective_begin_date').disabled).toBe(true);
    expect(input(w, 'effective_begin_date').value).toBe('2026-09-01');
    expect(input(w, 'begin_date').disabled).toBe(false);
  });

  it('mise en page déclarée : même comportement', () => {
    const w = monter({ fields: ['begin_date', 'effective_begin_date'] });
    expect(input(w, 'effective_begin_date').disabled).toBe(true);
    expect(input(w, 'begin_date').disabled).toBe(false);
  });
});
