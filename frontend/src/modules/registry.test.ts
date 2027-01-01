import { describe, it, expect, beforeEach, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { defineComponent, h, ref } from 'vue';
import ScreenView from '../components/ScreenView.vue';
import { isModulePage, loadModuleLlmTools,
  activateModules, availableFrontendModules, getModuleHooks, getModuleOverlays, getPanel, getModuleWidget,
  registerPanels,
  missingFrontendModules, resetModuleRegistry, setAppHost,
} from './registry';
import type { AppHost } from './registry';
import type { QueryClient } from '@tanstack/vue-query';

// Critère du lot 6 (specs/archive/plan_modularite.md) : un panneau de module s'affiche sans modifier App.vue.
const DemoPanel = defineComponent({ props: ['panel'], setup: (props) => () => h('div', { class: 'demo-panel' }, `Panneau ${props.panel.id}`) });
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
    expect(getPanel('DemoPlanner')).not.toBeNull();
    expect(getPanel('Unknown')).toBeNull();
    expect(getModuleWidget('demo_slot', 'form')).not.toBeNull();
    expect(getModuleWidget('demo_slot', 'list')).toBeNull();
  });

  it('affiche un panneau de module dans l\'hôte générique, sans rien connaître de lui', async () => {
    await activateModules(['demo'], loaders);
    const wrapper = mount(ScreenView, { props: { panel: { id: 'councils', component: 'DemoPlanner', width: '100%' } } });
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 0));
    await flushPromises();
    expect(wrapper.find('.demo-panel').text()).toBe('Panneau councils');
  });

  // Audit GEN-1 : un seul registre de panneaux, pour le socle comme pour les modules.
  it('affiche un panneau du socle par le même registre que ceux des modules', async () => {
    registerPanels('socle', { CoreList: async () => defineComponent({ props: { panel: { type: Object, required: true } }, setup: (props) => () => h('section', { class: 'core-list' }, String(props.panel.resourceKey)) }) });
    await activateModules(['demo'], loaders);
    expect(getPanel('CoreList')).not.toBeNull();
    expect(getPanel('DemoPlanner')).not.toBeNull();
    const wrapper = mount(ScreenView, { props: { panel: { id: 'teachers_list', component: 'CoreList', resourceKey: 'teachers', width: '100%' } } });
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 0));
    await flushPromises();
    expect(wrapper.find('.core-list').text()).toBe('teachers');
  });

  it('refuse un panneau de module qui reprend le nom d\'un panneau du socle', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const CoreList = defineComponent({ props: ['panel'], setup: () => () => h('section', { class: 'core' }) });
    registerPanels('socle', { GenericList: async () => CoreList });
    const first = getPanel('GenericList');
    await activateModules(['rogue'], {
      './rogue/index.ts': async () => ({ default: { panels: { GenericList: async () => DemoPanel, RoguePanel: async () => DemoPanel } } }),
    });
    expect(getPanel('GenericList')).toBe(first);
    expect(getPanel('RoguePanel')).not.toBeNull();
    expect(warn).toHaveBeenCalledWith(expect.stringContaining('« GenericList » déjà enregistré par socle'));
    warn.mockRestore();
  });

  it('un composant inconnu ne rend rien', () => {
    const wrapper = mount(ScreenView, { props: { panel: { id: 'x', component: 'Nothing', width: '100%' } } });
    expect(wrapper.find('div').exists()).toBe(false);
  });

  it('déclare les pages des modules', async () => {
    await activateModules(['grid'], {
      './grid/index.ts': async () => ({ default: { panels: { GridPage: async () => ({}) }, pages: ['GridPage'] } }),
    });
    expect(isModulePage('GridPage')).toBe(true);
    expect(isModulePage('GenericList')).toBe(false);
    resetModuleRegistry();
    expect(isModulePage('GridPage')).toBe(false);
  });

  it('signale les dossiers frontend attendus mais absents', () => {
    expect(missingFrontendModules([
      { name: 'councils', frontend_depends: ['councils'] },
      { name: 'timetable_base', frontend_depends: [] },
    ], ['other'])).toEqual([{ module: 'councils', missing: ['councils'] }]);
    expect(availableFrontendModules(loaders)).toEqual(['demo', 'inactive']);
  });

  it('monte les couches d\'un module et lui transmet l\'hôte, dont il reçoit les branchements', async () => {
    const host: AppHost = {
      loading: ref(false), reloadData: () => {}, notify: () => {}, notifyError: () => {}, dismissNotification: () => {}, queryClient: {} as QueryClient,
      invalidateResource: () => {}, loadUiSchema: async () => ({}),
      selection: { resourceKey: ref('schools'), selectedIds: ref([]), record: ref({}), leafId: ref(undefined) },
      navigate: () => {}, setSidePanelWidth: () => {}, openRecordForm: async () => null,
      triggerAction: async () => {}, deleteRecords: async () => false,
    };
    setAppHost(host);
    let received: AppHost | null = null;
    const Overlay = defineComponent({ setup: () => () => h('div', 'couche') });
    await activateModules(['solver'], {
      './solver/index.ts': async () => ({
        default: {
          overlays: { SolverOverlay: async () => Overlay },
          setup: (appHost: AppHost) => {
            received = appHost;
            return { fetchScore: async () => null, start: () => { appHost.loading.value = true; } };
          },
        },
      }),
    });
    expect(received).toBe(host);
    expect(Object.keys(getModuleOverlays())).toEqual(['SolverOverlay']);
    expect(getModuleHooks('fetchScore')).toHaveLength(1);
    expect(getModuleHooks('rpcOverride')).toHaveLength(0);
    for (const start of getModuleHooks('start')) start();
    expect(host.loading.value).toBe(true);
  });

  it('sans module, aucun branchement ni couche : l\'application fait sans', async () => {
    await activateModules([], loaders);
    expect(Object.keys(getModuleOverlays())).toEqual([]);
    expect(getModuleHooks('fetchHeatmap')).toEqual([]);
  });

  it('ne charge les outils d\'assistant d\'un module qu\'à la demande, et refuse un nom en double', async () => {
    let downloads = 0;
    const tool = (name: string) => ({ name, description: name, parameters: { type: 'object', properties: {} }, execute: async () => name });
    await activateModules(['planning', 'rooms', 'silent'], {
      './planning/index.ts': async () => ({ default: { llmTools: async () => { downloads += 1; return { default: [tool('get_timetable')] }; } } }),
      './rooms/index.ts': async () => ({ default: { llmTools: async () => ({ default: [tool('find_free_rooms'), tool('get_timetable')] }) } }),
      './silent/index.ts': async () => ({ default: {} }),
    });
    expect(downloads).toBe(0);
    const tools = await loadModuleLlmTools();
    expect(downloads).toBe(1);
    expect(tools.map((t) => t.name).sort()).toEqual(['find_free_rooms', 'get_timetable']);
  });
});
