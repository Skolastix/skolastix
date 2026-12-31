/**
 * Boutons radio (`widget: "radio"`, RadioGroupField.vue) : un champ à options dont toutes les
 * options sont visibles, nommé par le libellé du formulaire (premier usage : « Attribuer les salles »).
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from '../GenericForm.vue';
import RadioGroupField from './RadioGroupField.vue';
import type { FieldDef } from '../../types/ui';

// `help` d'une option : lu par RadioGroupField.vue, hors du type commun des options d'un champ.
const CHAMP = {
  key: 'cible',
  label: 'Priorité de continuité des salles',
  type: 'select',
  widget: 'radio',
  options: [
    { value: 'TEACHER', label: 'Professeurs' },
    { value: 'DIVISION', label: 'Divisions', help: 'Une classe garde sa salle.' },
  ],
} as FieldDef;

function monter(modelValue: Record<string, unknown>) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: { title: 'Fiche', fields: [CHAMP], modelValue: { id: 1, ...modelValue }, inline: true },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
    attachTo: document.body,
  });
}

describe('RadioGroupField', () => {
  it('affiche toutes les options, coche la valeur courante et nomme le groupe par le libellé', () => {
    const w = monter({ cible: 'TEACHER' });
    const group = w.find('[role="radiogroup"]');
    expect(group.exists()).toBe(true);
    const radios = group.findAll('input[type="radio"]');
    expect(radios.map((r) => (r.element as HTMLInputElement).checked)).toEqual([true, false]);
    // Les deux boutons partagent un même nom : un seul coché à la fois, flèches du clavier.
    expect(radios[0].attributes('name')).toBe(radios[1].attributes('name'));
    const label = w.find('label.form-label');
    expect(group.attributes('aria-labelledby')).toBe(label.attributes('id'));
    expect(w.find('.radio-group-help').text()).toBe('Une classe garde sa salle.');
    // Plus de liste déroulante.
    expect(w.find('select').exists()).toBe(false);
    w.unmount();
  });

  it('émet la valeur de l\'option choisie', async () => {
    const w = monter({ cible: 'TEACHER' });
    await w.findAll('input[type="radio"]')[1].setValue(true);
    const emitted = w.emitted<[Record<string, unknown>]>('update:modelValue');
    expect(emitted?.[emitted.length - 1]?.[0]?.cible).toBe('DIVISION');
    w.unmount();
  });
});

describe('RadioGroupField — sur un many2one', () => {
  const types = [
    { value: 1, label: 'Trimestre', rawData: { id: 1, active: true } },
    { value: 2, label: 'Semestre', rawData: { id: 2, active: true } },
    { value: 3, label: 'Ancien', rawData: { id: 3, active: false } },
  ];

  it("propose les enregistrements chargés de la relation dans une fiche, limités par le domaine", () => {
    setActivePinia(createPinia());
    const w = mount(GenericForm, {
      props: {
        title: 'Cours', inline: true, modelValue: { id: 1, period_type_id: 3 },
        fields: [{ key: 'period_type_id', label: 'Type de période', type: 'select', resource: 'period_types', widget: 'radio', options: types, widgetParams: { domain: [['active', '=', true]] } }],
      },
      global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
    });
    // « Ancien » est hors domaine mais c'est la valeur : il reste proposé, coché.
    expect(w.findAll('.radio-group-label').map(l => l.text())).toEqual(['Trimestre', 'Semestre', 'Ancien']);
    expect((w.findAll('input[type=radio]')[2].element as HTMLInputElement).checked).toBe(true);
    w.unmount();
  });

  it('retire les choix hors domaine qui ne sont pas la valeur', () => {
    const w = mount(RadioGroupField, { props: { modelValue: 1, field: { options: types }, widgetParams: { domain: [['active', '=', true]] } } });
    expect(w.findAll('.radio-group-label').map(l => l.text())).toEqual(['Trimestre', 'Semestre']);
  });
});
