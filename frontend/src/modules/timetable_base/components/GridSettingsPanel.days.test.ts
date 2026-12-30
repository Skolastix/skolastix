/**
 * Réglage « Jours » du panneau de la grille (spec.md, « Filtres Cumulatifs » § 5) : une case par
 * jour, cochée s'il est affiché ; décocher le masque ; le dernier jour affiché ne se décoche pas ;
 * la pastille de l'engrenage signale un jour masqué.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GridSettingsPanel from './GridSettingsPanel.vue';
import { useGridStore } from '../stores/grid';

const DAYS = [{ value: 1, label: 'Lundi' }, { value: 2, label: 'Mardi' }, { value: 3, label: 'Mercredi' }];

async function ouvrir(days = DAYS) {
  const w = mount(GridSettingsPanel, {
    props: { days },
    attachTo: document.body,
    global: { stubs: { BaseIcon: true, BaseToggle: true } },
  });
  await w.find('.grid-settings-trigger').trigger('click');
  return w;
}

const dayInputs = () => [...document.body.querySelectorAll<HTMLInputElement>('.gs-days input[type="checkbox"]')];

describe('GridSettingsPanel — jours affichés', () => {
  beforeEach(() => {
    localStorage.clear();
    document.body.innerHTML = '';
    setActivePinia(createPinia());
  });

  it('une case par jour, toutes cochées par défaut', async () => {
    const w = await ouvrir();
    const inputs = dayInputs();
    expect(inputs.map(i => i.closest('label')!.textContent!.trim())).toEqual(['Lundi', 'Mardi', 'Mercredi']);
    expect(inputs.every(i => i.checked)).toBe(true);
    expect(w.find('.grid-settings-dot').exists()).toBe(false);
    w.unmount();
  });

  it('décocher un jour le masque, le recocher l\'affiche', async () => {
    const w = await ouvrir();
    const store = useGridStore();
    const mercredi = dayInputs()[2];
    mercredi.checked = false;
    mercredi.dispatchEvent(new Event('change'));
    expect(store.hiddenDays).toEqual([3]);
    await w.vm.$nextTick();
    expect(w.find('.grid-settings-dot').exists()).toBe(true);
    mercredi.checked = true;
    mercredi.dispatchEvent(new Event('change'));
    expect(store.hiddenDays).toEqual([]);
    w.unmount();
  });

  it('le dernier jour affiché ne se décoche pas', async () => {
    const store = useGridStore();
    store.hiddenDays = [1, 2];
    const w = await ouvrir();
    const mercredi = dayInputs()[2];
    expect(mercredi.checked).toBe(true);
    mercredi.checked = false;
    mercredi.dispatchEvent(new Event('change'));
    expect(store.hiddenDays).toEqual([1, 2]);
    expect(mercredi.checked).toBe(true);
    w.unmount();
  });

  it('pas de réglage « Jours » pour une grille d\'un seul jour', async () => {
    const w = await ouvrir([{ value: 1, label: 'Lundi' }]);
    expect(dayInputs()).toHaveLength(0);
    w.unmount();
  });

  it('« Rétablir les réglages par défaut » réaffiche tous les jours', async () => {
    const store = useGridStore();
    store.hiddenDays = [3];
    const w = await ouvrir();
    (document.body.querySelector('.gs-footer .gs-link') as HTMLButtonElement).click();
    expect(store.hiddenDays).toEqual([]);
    w.unmount();
  });
});
