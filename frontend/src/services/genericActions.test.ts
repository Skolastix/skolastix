/**
 * Actions d'un modèle en cache TanStack Query (audit d'architecture GEN-6 point 4, architecture.md
 * § 15.AY) : la liste, la fiche et le tableau croisé d'une même ressource ne les demandent qu'une fois
 * par session ; relues après `invalidateGenericActions` (changement de base, module activé).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { defineComponent, h } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';

const fetchGenericActions = vi.fn();

vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  fetchGenericActions: (resource: string) => fetchGenericActions(resource),
}));

import { invalidateGenericActions, useGenericActions } from './genericActions';
import { QUERY_CLIENT_CONFIG } from './queryClientConfig';

// Un consommateur des actions d'une ressource (liste, fiche, tableau croisé).
const Consumer = defineComponent({
  props: { resource: { type: String, default: '' } },
  setup(props) {
    const actions = useGenericActions(() => props.resource);
    return () => h('span', actions.value.map((action) => action.id).join(','));
  },
});

function mountWith(client: QueryClient, resource: string) {
  return mount(Consumer, { props: { resource }, global: { plugins: [[VueQueryPlugin, { queryClient: client }]] } });
}

beforeEach(() => {
  fetchGenericActions.mockReset();
  fetchGenericActions.mockImplementation(async (resource: string) => [{ id: `${resource}_action`, type: 'wizard' }]);
});

describe('useGenericActions', () => {
  it('une seule requête par ressource et par session, quel que soit le nombre de consommateurs', async () => {
    const client = new QueryClient();
    const list = mountWith(client, 'teachers');
    await flushPromises();
    expect(list.text()).toBe('teachers_action');
    // La fiche de la même ressource, ouverte ensuite : servie par le cache.
    const form = mountWith(client, 'teachers');
    await flushPromises();
    expect(form.text()).toBe('teachers_action');
    expect(fetchGenericActions).toHaveBeenCalledTimes(1);
    // Une autre ressource : sa propre requête.
    const other = mountWith(client, 'rooms');
    await flushPromises();
    expect(other.text()).toBe('rooms_action');
    expect(fetchGenericActions).toHaveBeenCalledTimes(2);
  });

  it('métadonnée : un écran remonté ne les relit pas, avec les réglages de l\'application (décision n° 19)', async () => {
    const client = new QueryClient(QUERY_CLIENT_CONFIG);
    mountWith(client, 'teachers').unmount();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 5));
    const again = mountWith(client, 'teachers');
    await flushPromises();
    expect(again.text()).toBe('teachers_action');
    expect(fetchGenericActions).toHaveBeenCalledTimes(1);
  });

  it('suit la ressource affichée, vide sans ressource ou en cas d’erreur', async () => {
    const client = new QueryClient();
    const wrapper = mountWith(client, '');
    await flushPromises();
    expect(wrapper.text()).toBe('');
    expect(fetchGenericActions).not.toHaveBeenCalled();
    await wrapper.setProps({ resource: 'teachers' });
    await flushPromises();
    expect(wrapper.text()).toBe('teachers_action');
    fetchGenericActions.mockRejectedValueOnce(new Error('403'));
    await wrapper.setProps({ resource: 'secret' });
    await flushPromises();
    expect(wrapper.text()).toBe('');
  });

  it('relues après invalidation (changement de base, module activé ou désactivé)', async () => {
    const client = new QueryClient();
    const wrapper = mountWith(client, 'teachers');
    await flushPromises();
    fetchGenericActions.mockImplementation(async () => [{ id: 'module_action', type: 'wizard' }]);
    await invalidateGenericActions(client);
    await flushPromises();
    expect(fetchGenericActions).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toBe('module_action');
  });
});
