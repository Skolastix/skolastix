/**
 * Panneaux imbriqués sur téléphone (architecture.md § 15) : l'écran s'aplatit, un panneau à la fois,
 * dans l'ordre de l'arbre, avec le retour au panneau précédent.
 */
import { describe, it, expect, vi } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';

vi.mock('../composables/useViewport', () => ({ useViewport: () => ({ isPhone: ref(true) }) }));

import SplitPanel from './SplitPanel.vue';
import type { Panel } from '../types';

describe('SplitPanel sur téléphone', () => {
  it('aplatit les conteneurs : un panneau à la fois, dans l\'ordre de l\'arbre', async () => {
    const panels: Panel[] = [
      { id: 'top', layout: 'VERTICAL', panels: [
        { id: 'list', component: 'GenericList' },
        { id: 'form', component: 'GenericForm' },
      ] },
      { id: 'detail', component: 'GenericList', role: 'detail' },
    ];
    const wrapper = mount(SplitPanel, {
      props: { panels, layout: 'HORIZONTAL' },
      slots: { default: '<template #default="{ panel }"><span class="leaf">{{ panel.id }}</span></template>' },
    });
    await flushPromises();
    expect(wrapper.classes()).toContain('is-stacked');
    expect(wrapper.find('.split-panel-container.is-nested').exists()).toBe(false);
    const items = wrapper.findAll('.split-panel-item');
    expect(items.map((item) => item.find('.leaf').text())).toEqual(['list', 'form', 'detail']);
    expect(items.map((item) => (item.attributes('style') || '').includes('display: none'))).toEqual([false, true, true]);
  });
});
