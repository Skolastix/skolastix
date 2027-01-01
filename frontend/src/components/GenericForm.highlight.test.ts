/**
 * Mise en évidence des réglages actifs (option `highlightActive` d'un groupe ou d'un onglet).
 *
 * Constaté sur la fiche des contraintes 2 à 2 : une quinzaine de réglages, rien qui signale
 * lesquels portent effectivement la contrainte. Un champ est « actif » si sa valeur n'est pas
 * neutre (vide, null, false, liste vide, ou formConfig.neutralValues) : il ressort, les autres
 * s'estompent, et chaque onglet affiche le nombre de ses réglages actifs. Ce qui est vérifié ici :
 * la règle d'activité, son suivi en direct, les compteurs, et l'onglet ouvert d'emblée.
 */
import { describe, it, expect } from 'vitest';
import { mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import type { FieldDef, FormConfig } from '../types/ui';

const FIELDS: FieldDef[] = [
  { key: 'same_day', label: 'Même jour', type: 'boolean' },
  { key: 'gap', label: 'Écart', type: 'number' },
  { key: 'max_hours', label: 'Heures max', type: 'number' },
  { key: 'order', label: 'Ordre', type: 'text' },
];

const FORM_CONFIG: FormConfig = {
  neutralValues: ['NONE', 0],
  fields: [{
    id: 'notebook', type: 'notebook', children: [
      { id: 'p1', type: 'page', label: 'Incompatibilités', highlightActive: true,
        children: [{ id: 'g1', type: 'group', children: ['same_day', 'gap'] }] },
      { id: 'p2', type: 'page', label: 'Horaires', highlightActive: true,
        children: [{ id: 'g2', type: 'group', children: ['max_hours', 'order'] }] },
    ],
  }],
};

function monter(modelValue: Record<string, unknown>, formConfig: FormConfig = FORM_CONFIG) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: { title: 'Fiche', fields: FIELDS, modelValue, inline: true, formConfig },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
  });
}

// La classe d'état se pose sur la cellule du libellé (.form-label-cell), qui contient le <label>.
const libelles = (w: VueWrapper, cls: string) => w.findAll(`.form-label-cell.${cls} label.form-label`).map((l) => l.text().trim());
const onglets = (w: VueWrapper) => w.findAll('.form-notebook-tab').map((t) => t.text().trim());

describe('GenericForm — réglages actifs', () => {
  it('compte les réglages actifs de chaque onglet, valeurs neutres exclues', () => {
    // same_day vrai (actif), gap à 0 (neutre), max_hours 2 (actif), order « NONE » (neutre).
    const w = monter({ id: 1, same_day: true, gap: 0, max_hours: 2, order: 'NONE' });
    expect(onglets(w)).toEqual(['Incompatibilités1', 'Horaires1']);
  });

  it("ouvre d'emblée le premier onglet qui porte un réglage actif", () => {
    const w = monter({ id: 1, same_day: false, gap: 0, max_hours: 2, order: 'NONE' });
    expect(w.find('.form-notebook-tab-active').text()).toContain('Horaires');
    expect(libelles(w, 'form-field--active')).toEqual(['Heures max']);
    expect(libelles(w, 'form-field--inactive')).toEqual(['Ordre']);
  });

  it('suit la saisie en direct', async () => {
    const w = monter({ id: 1, same_day: false, gap: 0, max_hours: null, order: 'NONE' });
    expect(onglets(w)).toEqual(['Incompatibilités', 'Horaires']);
    await w.setProps({ modelValue: { id: 1, same_day: false, gap: 3, max_hours: null, order: 'NONE' } });
    expect(onglets(w)[0]).toBe('Incompatibilités1');
  });

  it("ne touche pas à un formulaire qui n'a pas demandé la mise en évidence", () => {
    const sansOption: FormConfig = { fields: [{ id: 'g', type: 'group', children: ['same_day', 'max_hours'] }] };
    const w = monter({ id: 1, same_day: true, max_hours: null }, sansOption);
    expect(w.find('.form-field--active').exists()).toBe(false);
    expect(w.find('.form-field--inactive').exists()).toBe(false);
  });
});
