/**
 * Disposition des panneaux d'un écran (ui.json, `layout`) : côte à côte par défaut, empilés avec
 * `HORIZONTAL` — le dernier panneau prend alors le reste de la hauteur — et titre facultatif
 * (`title`) en tête de chaque panneau.
 */
import { describe, it, expect } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import SplitPanel from './SplitPanel.vue';

const PANELS = [
  { id: 'sites_list', component: 'GenericList', width: '100%', height: '40%', title: 'Sites' },
  { id: 'travel_list', component: 'GenericList', width: '100%', title: 'Temps de trajet' },
];

describe('SplitPanel', () => {
  it('empile les panneaux en disposition HORIZONTAL', async () => {
    const wrapper = mount(SplitPanel, { props: { panels: PANELS as any, layout: 'HORIZONTAL' } });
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
    const panels = [{ id: 'a', component: 'GenericList', width: '60%' }, { id: 'b', component: 'GenericForm', width: '40%' }];
    const wrapper = mount(SplitPanel, { props: { panels: panels as any } });
    await flushPromises();
    expect(wrapper.classes()).not.toContain('is-horizontal');
    expect(wrapper.findAll('.split-panel-item')[0].attributes('style')).toContain('width: 60%');
    expect(wrapper.find('[role="separator"]').attributes('aria-orientation')).toBe('vertical');
    expect(wrapper.find('.split-panel-title').exists()).toBe(false);
  });
});
