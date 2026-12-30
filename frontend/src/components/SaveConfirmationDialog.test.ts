/**
 * Boîte « Confirmer l'enregistrement » (architecture.md § 33.F) : un groupe de boutons radio par
 * effet, le choix proposé pré-sélectionné ; « Enregistrer » résout avec les choix, « Annuler » avec
 * null.
 */
import { describe, expect, it } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import SaveConfirmationDialog from './SaveConfirmationDialog.vue';
import { askSaveConfirmation } from '../composables/useSaveConfirmation';

const SPEC = {
  title: 'Changement de dates du projet',
  message: 'Ces lignes ont leurs propres dates.',
  items: [{ key: 'line:7', label: 'Maths 4A — détaché', detail: 'déborde de la nouvelle période', choices: [{ value: 'shrink', label: 'Raccourcir' }, { value: 'detach', label: 'Détacher du projet' }], default: 'shrink' }],
};

function monter() {
  return mount(SaveConfirmationDialog, {
    attachTo: document.body,
    global: { stubs: { BaseModal: { props: ['modelValue', 'title'], template: '<div v-if="modelValue"><h2>{{ title }}</h2><slot /><slot name="footer" /></div>' } } },
  });
}

describe('SaveConfirmationDialog', () => {
  it('présente les effets, le défaut coché, et résout avec le choix fait', async () => {
    const w = monter();
    const answer = askSaveConfirmation(SPEC);
    await flushPromises();
    expect(w.text()).toContain('Changement de dates du projet');
    expect(w.text()).toContain('déborde de la nouvelle période');
    const radios = w.findAll('input[type="radio"]');
    expect((radios[0].element as HTMLInputElement).checked).toBe(true);
    await radios[1].setValue(true);
    await w.findAll('button').find(b => b.text() === 'Enregistrer')!.trigger('click');
    await expect(answer).resolves.toEqual({ 'line:7': 'detach' });
    w.unmount();
  });

  it('« Annuler » résout avec null', async () => {
    const w = monter();
    const answer = askSaveConfirmation(SPEC);
    await flushPromises();
    await w.findAll('button').find(b => b.text() === 'Annuler')!.trigger('click');
    await expect(answer).resolves.toBeNull();
    w.unmount();
  });

  it('effets seulement annoncés (sans choix) : une liste, et bouton d\'alerte pour une suppression', async () => {
    const w = monter();
    const answer = askSaveConfirmation({
      title: 'Cours retirés de la grille',
      items: [{ key: 'course:7', label: 'Maths - 6e A', detail: 'Lundi 08h00', choices: [] }],
      confirmLabel: 'Supprimer et retirer de la grille',
      danger: true,
    });
    await flushPromises();
    expect(w.find('ul.save-confirmation-list').text()).toContain('Maths - 6e A');
    expect(w.find('ul.save-confirmation-list').text()).toContain('Lundi 08h00');
    expect(w.findAll('fieldset')).toHaveLength(0);
    const confirm = w.findAll('button').find(b => b.text() === 'Supprimer et retirer de la grille')!;
    expect(confirm.classes().join(' ')).toContain('danger');
    await confirm.trigger('click');
    await expect(answer).resolves.toEqual({});
    w.unmount();
  });
});
