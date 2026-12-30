/**
 * Champs binaires de la fiche (architecture.md § 15.AR) : une ligne de liste ne porte jamais la
 * photo ; ouverte depuis une liste, la fiche la lit sur l'enregistrement, comme état enregistré, et
 * ne l'envoie jamais à l'enregistrement tant qu'elle ne l'a pas.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import * as api from '../services/api';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchGenericActions: vi.fn(async () => []),
  fetchGenericItem: vi.fn(),
}));

const PHOTO = { filename: 'a.jpg', mime_type: 'image/jpeg', data_base64: 'AAAA' };
const FIELDS = [
  { key: 'last_name', label: 'Nom', type: 'text' },
  { key: 'photo', label: 'Photo', type: 'binary', widget: 'image' },
];

type FormVm = { localModel: Record<string, unknown>; isDirty: boolean; submitForm: () => Promise<boolean> };

async function monter(modelValue: Record<string, unknown>) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericForm, {
    props: {
      title: 'Enseignant',
      resourceKey: 'teachers',
      fields: FIELDS as never,
      modelValue,
      inline: true,
      formConfig: { editableForm: true },
      'onUpdate:modelValue': (value: Record<string, unknown>) => wrapper.setProps({ modelValue: value }),
    },
    attachTo: document.body,
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true, ImageField: true } },
  });
  await flushPromises();
  return wrapper;
}

beforeEach(() => {
  vi.mocked(api.fetchGenericItem).mockReset();
});

describe('GenericForm — champs binaires absents de la ligne', () => {
  it('lit la photo sur l\'enregistrement, sans la compter comme une saisie', async () => {
    vi.mocked(api.fetchGenericItem).mockResolvedValue({ id: 1, last_name: 'Dupont', photo: PHOTO });
    const wrapper = await monter({ id: 1, last_name: 'Dupont', photo_128_version: 'abc' });
    expect(api.fetchGenericItem).toHaveBeenCalledTimes(1);
    expect(api.fetchGenericItem).toHaveBeenCalledWith('teachers', 1);
    const vm = wrapper.vm as unknown as FormVm;
    expect(vm.localModel.photo).toEqual(PHOTO);
    expect(vm.isDirty).toBe(false);
    wrapper.unmount();
  });

  it('ne relit rien quand la fiche a déjà la valeur (`null` : pas de photo)', async () => {
    const wrapper = await monter({ id: 1, last_name: 'Dupont', photo: null });
    expect(api.fetchGenericItem).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it('n\'envoie pas la photo qu\'elle n\'a pas pu lire : elle ne l\'efface jamais', async () => {
    vi.mocked(api.fetchGenericItem).mockRejectedValue(new Error('hors ligne'));
    const wrapper = await monter({ id: 1, last_name: 'Dupont' });
    const vm = wrapper.vm as unknown as FormVm;
    vm.localModel.last_name = 'Durand';
    await flushPromises();
    await vm.submitForm();
    const payload = wrapper.emitted('submit')!.at(-1)![0] as Record<string, unknown>;
    expect(payload.last_name).toBe('Durand');
    expect('photo' in payload).toBe(false);
    wrapper.unmount();
  });
});
