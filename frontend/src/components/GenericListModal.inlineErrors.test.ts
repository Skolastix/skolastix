/**
 * Fenêtre de liste (GenericListModal, par ex. la relation d'une cellule de liste) : un enregistrement
 * en ligne refusé passe par le même chemin que la liste d'un écran (list/useInlineEdit.ts,
 * `feedback.rejected`) — la liste montre le refus dans ses cellules, la fenêtre ne notifie alors rien ;
 * une nouvelle ligne refusée reste, avec sa saisie. Sinon, la notification d'avant.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { ref } from 'vue';
import GenericListModal from './GenericListModal.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';
import { ApiError } from '../services/apiError';
import { useNotificationStore } from '../stores/notifications';

const refusal = new ApiError('Données invalides.', {
  status: 422, code: 'VALIDATION_ERROR', details: { fields: [{ field: 'label', label: 'Libellé', message: 'Libellé trop long.' }] },
});
const updateGenericItem = vi.fn(async () => { throw refusal; });
const createGenericItem = vi.fn(async () => { throw refusal; });
vi.mock('../services/api', () => ({
  fetchAllGenericItems: async () => ({ total: 1, items: [{ id: 1, label: 'A' }] }),
  updateGenericItem: (...args: unknown[]) => updateGenericItem(...(args as [])),
  createGenericItem: (...args: unknown[]) => createGenericItem(...(args as [])),
}));

function monter() {
  setActivePinia(createPinia());
  // Ressource que le serveur ne sait pas chercher : lignes lues en mémoire, enregistrées en direct.
  return mount(GenericListModal, {
    props: { resourceKey: 'groups', ids: [1] },
    global: {
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref({ components: { schemas: {} } }) as never) },
      stubs: {
        BaseModal: { template: '<div><slot /></div>' },
        GenericList: { name: 'GenericList', props: ['items'], emits: ['update-item', 'add'], template: '<ul><li v-for="i in items" :key="i.id">{{ i.label }}</li></ul>' },
      },
    },
  });
}

describe('GenericListModal — enregistrement en ligne refusé', () => {
  it('refus montré dans les cellules : pas de notification, la nouvelle ligne reste', async () => {
    const w = monter();
    await flushPromises();
    const list = w.findComponent({ name: 'GenericList' });
    list.vm.$emit('add');
    await flushPromises();
    const draft = (list.props('items') as Array<Record<string, unknown>>)[0];
    const rejected = vi.fn(() => true);
    list.vm.$emit('update-item', { ...draft, label: 'Très long' }, { rejected });
    await flushPromises();
    expect(rejected).toHaveBeenCalledWith(refusal);
    expect(useNotificationStore().notifications).toHaveLength(0);
    expect((list.props('items') as unknown[]).length).toBe(2);
  });

  it('refus que la liste ne montre pas : notification, et la nouvelle ligne retirée comme avant', async () => {
    const w = monter();
    await flushPromises();
    const list = w.findComponent({ name: 'GenericList' });
    list.vm.$emit('add');
    await flushPromises();
    const draft = (list.props('items') as Array<Record<string, unknown>>)[0];
    list.vm.$emit('update-item', { ...draft, label: 'Très long' }, { rejected: () => false });
    await flushPromises();
    expect(useNotificationStore().notifications.map((n) => n.message)).toEqual(['Données invalides.']);
    expect((list.props('items') as unknown[]).length).toBe(1);
    list.vm.$emit('update-item', { id: 1, label: 'B' }, { rejected: () => false });
    await flushPromises();
    expect(updateGenericItem).toHaveBeenCalled();
    expect((list.props('items') as Array<Record<string, unknown>>)[0]).toMatchObject({ id: 1, label: 'A' });
  });
});
