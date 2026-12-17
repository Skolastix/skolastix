import { describe, it, expect, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { defineComponent, h } from 'vue';
import ModulePanel from '../components/ModulePanel.vue';
import { activateModules, availableFrontendModules, getModulePanel, getModuleWidget, missingFrontendModules, resetModuleRegistry } from './registry';

// Critère du lot 6 (plan_modularite.md) : un panneau de module s'affiche sans modifier App.vue.
const DemoPanel = defineComponent({ props: ['panel'], setup: (props: any) => () => h('div', { class: 'demo-panel' }, `Panneau ${props.panel.id}`) });
const DemoWidget = defineComponent({ setup: () => () => h('span', 'widget') });

const loaders = {
  './demo/index.ts': async () => ({
    default: {
      panels: { DemoPlanner: async () => DemoPanel },
      widgets: { demo_slot: { component: async () => DemoWidget, contexts: ['form' as const] } },
    },
  }),
  './inactive/index.ts': async () => { throw new Error('ne doit jamais être chargé'); },
};

describe('registre des modules frontend', () => {
  beforeEach(() => resetModuleRegistry());

  it('ne charge que les modules annoncés par le serveur', async () => {
    await activateModules(['demo'], loaders);
    expect(getModulePanel('DemoPlanner')).not.toBeNull();
    expect(getModulePanel('Unknown')).toBeNull();
    expect(getModuleWidget('demo_slot', 'form')).not.toBeNull();
    expect(getModuleWidget('demo_slot', 'list')).toBeNull();
  });

  it('affiche un panneau de module dans l\'hôte générique, sans rien connaître de lui', async () => {
    await activateModules(['demo'], loaders);
    const wrapper = mount(ModulePanel, { props: { panel: { id: 'councils', component: 'DemoPlanner' } } });
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 0));
    await flushPromises();
    expect(wrapper.find('.demo-panel').text()).toBe('Panneau councils');
  });

  it('un composant inconnu ne rend rien', () => {
    const wrapper = mount(ModulePanel, { props: { panel: { id: 'x', component: 'Nothing' } } });
    expect(wrapper.find('div').exists()).toBe(false);
  });

  it('signale les dossiers frontend attendus mais absents', () => {
    expect(missingFrontendModules([
      { name: 'councils', frontend_depends: ['councils'] },
      { name: 'timetable_base', frontend_depends: [] },
    ], ['other'])).toEqual([{ module: 'councils', missing: ['councils'] }]);
    expect(availableFrontendModules(loaders)).toEqual(['demo', 'inactive']);
  });
});
