/**
 * Groupe repliable, unité d'un champ nombre et case en ligne (architecture.md, « Groupe
 * repliable » ; specs/archive/proposition_assistants_calcul.md) : les paramètres avancés des assistants de
 * calcul, mais utilisables par tout formulaire.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { nextTick } from 'vue';
import GenericForm from './GenericForm.vue';
import type { FieldDef, FormElement, LayoutNode } from '../types/ui';

const DUREE: FieldDef = { key: 'duree', label: 'Durée maximale', type: 'number', unitLabel: 'min', unitFactor: 60, min: 1, max: 43200 };
const ARRET: FieldDef = { key: 'arret', label: 'Arrêt sans amélioration', type: 'number', unitLabel: 's', min: 1 };

function monter(fields: FieldDef[], layout: FormElement[], modelValue: Record<string, unknown>) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: { title: 'Fiche', fields, modelValue: { id: 1, ...modelValue }, inline: true, formConfig: { fields: layout } },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
    attachTo: document.body,
  });
}

function pli(children: FormElement[], extra: Partial<LayoutNode> = {}): LayoutNode {
  return { type: 'group', label: 'Paramètres avancés', foldable: true, col: 1, children, ...extra };
}

describe('GenericForm — groupe repliable', () => {
  it('est replié à l\'ouverture, avec son résumé, et se déplie au clic', async () => {
    const w = monter([DUREE, ARRET], [pli([{ key: 'duree' }, { key: 'arret' }], {
      summary: 'jusqu\'à {duree}, arrêt après {arret}',
    })], { duree: 3600, arret: 30 });
    const toggle = w.find('button.form-fold-toggle');
    const body = w.find('.form-fold-body');
    expect(toggle.attributes('aria-expanded')).toBe('false');
    expect(toggle.attributes('aria-controls')).toBe(body.attributes('id'));
    expect((body.element as HTMLElement).style.display).toBe('none');
    // Les valeurs telles que les champs les affichent : 3600 s saisies en minutes.
    expect(w.find('.form-fold-summary').text()).toBe('— jusqu\'à 60 min, arrêt après 30 s');
    // Rendus mais masqués : la validation et les erreurs de champ les voient.
    expect(body.find('input').exists()).toBe(true);

    await toggle.trigger('click');
    expect(toggle.attributes('aria-expanded')).toBe('true');
    expect((w.find('.form-fold-body').element as HTMLElement).style.display).toBe('grid');
    expect(w.find('.form-fold-summary').exists()).toBe(false);
    w.unmount();
  });

  it('peut être déplié d\'office (folded: false)', () => {
    const w = monter([ARRET], [pli([{ key: 'arret' }], { folded: false })], { arret: 30 });
    expect(w.find('button.form-fold-toggle').attributes('aria-expanded')).toBe('true');
    w.unmount();
  });

  it('n\'est pas affiché quand aucun de ses champs n\'est visible', () => {
    const w = monter([ARRET], [pli([{ key: 'arret', invisibleExpr: [['selection', '=', false]] }])], { arret: 30 });
    expect(w.find('.form-fold').exists()).toBe(false);
    w.unmount();
  });

  it('se rouvre sur un champ obligatoire vide qu\'il cache, et y envoie le focus', async () => {
    const w = monter([{ ...ARRET, required: true }], [pli([{ key: 'arret' }])], { arret: null });
    await w.find('form').trigger('submit');
    await nextTick();
    await nextTick();
    expect(w.find('button.form-fold-toggle').attributes('aria-expanded')).toBe('true');
    expect(document.activeElement).toBe(w.find('.form-fold-body input').element);
    w.unmount();
  });

  it('se rouvre quand le navigateur juge invalide un champ qu\'il cache', async () => {
    const w = monter([ARRET], [pli([{ key: 'arret' }])], { arret: 0 });
    // L'événement `invalid` ne remonte pas : le formulaire l'écoute en capture.
    w.find('.form-fold-body input').element.dispatchEvent(new Event('invalid'));
    await nextTick();
    expect(w.find('button.form-fold-toggle').attributes('aria-expanded')).toBe('true');
    w.unmount();
  });
});

describe('GenericForm — unité d\'un champ nombre', () => {
  it('affiche l\'unité dans le champ et convertit saisie et bornes', async () => {
    const model = { duree: 3600 };
    const w = monter([DUREE], [{ key: 'duree' }], model);
    const input = w.find('input[type="number"]');
    const unit = w.find('.form-input-unit');
    expect(unit.text()).toBe('min');
    expect(input.attributes('aria-describedby')).toContain(unit.attributes('id'));
    expect((input.element as HTMLInputElement).value).toBe('60');
    // Bornes dans l'unité affichée, arrondies vers l'intérieur (1 s → 1 min, 43200 s → 720 min).
    expect(input.attributes('min')).toBe('1');
    expect(input.attributes('max')).toBe('720');
    // Le libellé reste relié au champ, malgré l'enveloppe de l'unité.
    expect(w.find('label.form-label').attributes('for')).toBe(input.attributes('id'));

    await input.setValue('15');
    const emitted = w.emitted<[Record<string, unknown>]>('update:modelValue');
    const last = emitted?.[emitted.length - 1]?.[0];
    expect(last?.duree).toBe(900);
    w.unmount();
  });
});

describe('GenericForm — case en ligne', () => {
  it('met la case avant son libellé et l\'aide en clair, reliée au champ', () => {
    const w = monter(
      [{ key: 'deplacer', label: 'Déplacer d\'autres cours', type: 'boolean', labelInline: true, help: 'Seulement si nécessaire.' }],
      [{ key: 'deplacer' }],
      { deplacer: false },
    );
    const row = w.find('.form-check-inline');
    expect(row.exists()).toBe(true);
    const input = row.find('input[type="checkbox"]');
    const label = row.find('label.form-check-label');
    expect(label.text()).toBe('Déplacer d\'autres cours');
    expect(label.attributes('for')).toBe(input.attributes('id'));
    const help = row.find('.form-check-help');
    expect(help.text()).toBe('Seulement si nécessaire.');
    expect(input.attributes('aria-describedby')).toContain(help.attributes('id'));
    // Ni colonne de libellé à gauche, ni infobulle « ? ».
    expect(w.find('.form-label-cell').exists()).toBe(false);
    expect(w.findComponent({ name: 'BaseTooltip' }).exists()).toBe(false);
    w.unmount();
  });
});
