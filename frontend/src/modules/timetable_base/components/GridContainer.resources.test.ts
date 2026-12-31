/**
 * Grilles par ressource (specs/archive/proposition_visualiseur_evolutions.md § 5) : en-tête qui remplace la
 * ressource à la même place, précédente / suivante, fermeture, tuile « Ajouter une grille »,
 * annonce des ressources au-delà de 4, dépôt d'une ressource glissée sur toute la grille.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GridContainer from './GridContainer.vue';
import { useGridStore } from '../stores/grid';
import type { GridResource } from '../types';

const res = (type: string, id: number, name: string) => ({ type, id, display_name: name });
const OPTIONS = [
  { value: 'division:1', label: '6A · classe' }, { value: 'teacher:2', label: 'Prof 2 · enseignant' },
  { value: 'teacher:3', label: 'Prof 3 · enseignant' }, { value: 'teacher:9', label: 'Prof 9 · enseignant' },
  { value: 'classroom:4', label: 'Salle 104 · salle' },
];

function monter(activeResources: GridResource[]) {
  setActivePinia(createPinia());
  useGridStore().layoutMode = 'resource_grids';
  return mount(GridContainer, {
    props: {
      activeResources, timeslots: [], resourceOptions: OPTIONS,
      resourceNeighbors: { 'teacher:2': { next: 'teacher:3' }, 'teacher:3': { prev: 'teacher:2', next: 'teacher:9' } },
    },
    global: { stubs: { GridFilterBar: true, BaseGrid: true, ResizeHandle: true, BaseIcon: true,
      SearchableSelect: { name: 'SearchableSelect', props: ['modelValue', 'options', 'placeholder'], template: '<div class="ss" :data-value="modelValue"></div>' } } },
  });
}

const resourceDrag = (value: string) => ({ dataTransfer: { types: ['application/x-skolastix-resource'], getData: () => value, dropEffect: '' } });

describe('GridContainer — grilles par ressource', () => {
  it('en-tête : suivante du même type, fermeture, remplacement par le sélecteur', async () => {
    const w = monter([res('division', 1, '6A'), res('teacher', 2, 'Prof 2')]);
    const heads = w.findAll('.resource-grid-head');
    await heads[1].findAll('.rg-btn')[1].trigger('click');
    expect(w.emitted('replace-resource')).toEqual([['teacher:2', 'teacher:3']]);
    await heads[1].findAll('.rg-btn')[2].trigger('click');
    expect(w.emitted('remove-resource')).toEqual([['teacher:2']]);
    w.findAllComponents({ name: 'SearchableSelect' })[0].vm.$emit('update:modelValue', 'classroom:4');
    expect(w.emitted('replace-resource')![1]).toEqual(['division:1', 'classroom:4']);
  });

  it('moins de 4 grilles : la tuile « Ajouter une grille » propose les ressources non affichées', () => {
    const w = monter([res('division', 1, '6A')]);
    const add = w.find('.resource-grid-add');
    expect(add.exists()).toBe(true);
    const options = add.findComponent({ name: 'SearchableSelect' }).props('options').map((o: { value: string }) => o.value);
    expect(options).not.toContain('division:1');
    expect(w.find('.resource-grids-container').classes()).toContain('grid-count-2');
  });

  it('plus de 4 ressources : la dernière grille annonce les autres et peut en amener une', () => {
    const w = monter([res('division', 1, '6A'), res('teacher', 2, 'P2'), res('teacher', 3, 'P3'), res('teacher', 9, 'P9'), res('classroom', 4, 'Salle 104')]);
    expect(w.find('.resource-grid-add').exists()).toBe(false);
    const more = w.findAllComponents({ name: 'SearchableSelect' }).find((c) => String(c.props('placeholder') || '').includes('+1'));
    expect(more).toBeTruthy();
    more!.vm.$emit('update:modelValue', 'classroom:4');
    expect(w.emitted('bring-resource')).toEqual([['classroom:4', 'teacher:9']]);
  });

  it('une ressource lâchée n\'importe où sur une grille la remplace ; sur la tuile, s\'ajoute', async () => {
    const w = monter([res('division', 1, '6A')]);
    const grid = w.find('.resource-grid-wrapper');
    await grid.trigger('dragover', resourceDrag('teacher:9'));
    expect(grid.classes()).toContain('is-drop-target');
    await grid.trigger('drop', resourceDrag('teacher:9'));
    expect(w.emitted('replace-resource')).toEqual([['division:1', 'teacher:9']]);
    await w.find('.resource-grid-add').trigger('drop', resourceDrag('teacher:3'));
    expect(w.emitted('add-resource')).toEqual([['teacher:3']]);
  });

  it('un cours glissé (pas une ressource) ne déclenche pas le dépôt de ressource', async () => {
    const w = monter([res('division', 1, '6A')]);
    await w.find('.resource-grid-wrapper').trigger('drop', { dataTransfer: { types: ['text/plain'], getData: () => '7' } });
    expect(w.emitted('replace-resource')).toBeUndefined();
  });
});
