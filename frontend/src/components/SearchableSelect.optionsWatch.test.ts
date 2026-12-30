/**
 * Libellé affiché quand les options arrivent ou changent, sans `watch` profond sur les options
 * (audit d'architecture FRONT-2, architecture.md § 15.AQ : chaque option porte l'enregistrement lié
 * complet, `rawData` ; 281 ms par cellule mesurés avec 827 cours).
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { reactive } from 'vue';
import SearchableSelect from './SearchableSelect.vue';

vi.mock('../services/api', () => ({ fetchGenericList: vi.fn(), apiFetch: vi.fn() }));

let w: VueWrapper | null = null;
afterEach(() => { w?.unmount(); w = null; });
const input = () => w!.find('input').element as HTMLInputElement;

describe('SearchableSelect — options remplacées', () => {
  it('la valeur choisie prend son libellé quand les options arrivent', async () => {
    w = mount(SearchableSelect, { props: { modelValue: 2, options: [] }, attachTo: document.body });
    await flushPromises();
    expect(input().value).toBe('');
    await w.setProps({ options: [{ value: 1, label: 'Un' }, { value: 2, label: 'Deux', rawData: { id: 2, notes: 'x' } }] });
    expect(input().value).toBe('Deux');
  });

  it('un libellé renommé (nouveau tableau d\'options) est repris', async () => {
    w = mount(SearchableSelect, { props: { modelValue: 2, options: [{ value: 2, label: 'Deux' }] }, attachTo: document.body });
    await flushPromises();
    await w.setProps({ options: [{ value: 2, label: 'Deux (renommé)' }] });
    expect(input().value).toBe('Deux (renommé)');
  });

  it('un champ de l\'enregistrement lié modifié sur place ne réécrit pas la saisie', async () => {
    const options = reactive([{ value: 2, label: 'Deux', rawData: { id: 2, notes: 'a' } }]);
    w = mount(SearchableSelect, { props: { modelValue: 2, options }, attachTo: document.body });
    await flushPromises();
    await w.find('input').setValue('De');
    options[0].rawData.notes = 'b';
    await flushPromises();
    expect(input().value).toBe('De');
  });
});
