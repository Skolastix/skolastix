/**
 * Boutons radio (`widget: "radio"`, RadioGroupField.vue) : un champ à options dont toutes les
 * options sont visibles, nommé par le libellé du formulaire (premier usage : « Attribuer les salles »).
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from '../GenericForm.vue';

const CHAMP: any = {
  key: 'cible',
  label: 'Priorité de continuité des salles',
  type: 'select',
  widget: 'radio',
  options: [
    { value: 'TEACHER', label: 'Professeurs' },
    { value: 'DIVISION', label: 'Divisions', help: 'Une classe garde sa salle.' },
  ],
};

function monter(modelValue: Record<string, any>) {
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
    const emitted = w.emitted('update:modelValue') as any[][] | undefined;
    expect(emitted?.[emitted.length - 1]?.[0]?.cible).toBe('DIVISION');
    w.unmount();
  });
});
