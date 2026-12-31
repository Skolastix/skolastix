/**
 * Disposition des panneaux d'un écran (ui.json, `layout`) : côte à côte par défaut, empilés avec
 * `HORIZONTAL` — le dernier panneau prend alors le reste de la hauteur — et titre facultatif
 * (`title`) en tête de chaque panneau.
 */
import { describe, it, expect } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import SplitPanel from './SplitPanel.vue';
import type { Panel } from '../types';

const PANELS: Panel[] = [
  { id: 'sites_list', component: 'GenericList', width: '100%', height: '40%', title: 'Sites' },
  { id: 'travel_list', component: 'GenericList', width: '100%', title: 'Temps de trajet' },
];

describe('SplitPanel', () => {
  it('empile les panneaux en disposition HORIZONTAL', async () => {
    const wrapper = mount(SplitPanel, { props: { panels: PANELS, layout: 'HORIZONTAL' } });
    await flushPromises();
    expect(wrapper.classes()).toContain('is-horizontal');
    const items = wrapper.findAll('.split-panel-item');
    expect(items[0].attributes('style')).toContain('height: 40%');
    expect(items[1].attributes('style')).toContain('flex-grow: 1');
    expect(items[1].attributes('style')).not.toContain('height');
    expect(wrapper.find('[role="separator"]').attributes('aria-orientation')).toBe('horizontal');
    expect(wrapper.findAll('.split-panel-title').map((h) => h.text())).toEqual(['Sites', 'Temps de trajet']);
  });

  it('pose les panneaux côte à côte par défaut', async () => {
    const panels: Panel[] = [{ id: 'a', component: 'GenericList', width: '60%' }, { id: 'b', component: 'GenericForm', width: '40%' }];
    const wrapper = mount(SplitPanel, { props: { panels } });
    await flushPromises();
    expect(wrapper.classes()).not.toContain('is-horizontal');
    expect(wrapper.findAll('.split-panel-item')[0].attributes('style')).toContain('width: 60%');
    expect(wrapper.find('[role="separator"]').attributes('aria-orientation')).toBe('vertical');
    expect(wrapper.find('.split-panel-title').exists()).toBe(false);
  });

  it('dessine un conteneur avec sa propre disposition et transmet chaque panneau à l\'écran', async () => {
    // Panneaux imbriqués (architecture.md § 15) : liste et fiche côte à côte en haut, détail en bas.
    const panels: Panel[] = [
      { id: 'top', layout: 'VERTICAL', height: '35%', panels: [
        { id: 'list', component: 'GenericList', width: '30%' },
        { id: 'form', component: 'GenericForm', width: '70%' },
      ] },
      { id: 'detail', component: 'GenericList', role: 'detail' },
    ];
    const wrapper = mount(SplitPanel, {
      props: { panels, layout: 'HORIZONTAL' },
      slots: { default: '<template #default="{ panel }"><span class="leaf">{{ panel.id }}</span></template>' },
    });
    await flushPromises();
    expect(wrapper.findAll('.leaf').map((n) => n.text())).toEqual(['list', 'form', 'detail']);
    const nested = wrapper.find('.split-panel-container.is-nested');
    expect(nested.exists()).toBe(true);
    expect(nested.classes()).not.toContain('is-horizontal');
    // Le conteneur n'est pas une carte ; ses panneaux le sont.
    expect(wrapper.find('.split-panel-item.is-container').classes()).not.toContain('is-card');
    expect(nested.findAll('.split-panel-item.is-card')).toHaveLength(2);
    // Une poignée dans chaque sens : entre le haut et le bas, entre la liste et la fiche.
    const orientations = wrapper.findAll('[role="separator"]').map((h) => h.attributes('aria-orientation'));
    expect(orientations.sort()).toEqual(['horizontal', 'vertical']);
  });
});
