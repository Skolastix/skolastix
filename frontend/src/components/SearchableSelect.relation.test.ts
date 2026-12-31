/**
 * Many2one (SearchableSelect avec `relation`, audit § 3.2 et § 3.1) : la valeur reste affichée au
 * focus, recherche limitée avec entrées de pied, création rapide, ouverture de la fiche liée,
 * valeur hors liste affichée.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { ref } from 'vue';
import SearchableSelect from './SearchableSelect.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';
import type { Screen } from '../services/screens';

const openRecordForm = vi.fn(async () => null);
const navigate = vi.fn();
vi.mock('../modules/registry', () => ({ getAppHost: () => ({ openRecordForm, navigate, notify: vi.fn() }) }));
vi.mock('../services/screens', () => ({
  loadScreens: vi.fn(async () => [{ id: 'groups', path: ['root', 'groups'], resources: ['groups'], panels: [] }]),
  screenForResource: (screens: Screen[], r: string) => screens.find((s) => s.resources.includes(r)),
  screenUrl: (screen: Screen, o: { ids: number[] }) => `/${screen.path.join('/')}?id=${o.ids.join(',')}`,
}));
const createGenericItem = vi.fn(async (_r: string, payload: Record<string, unknown>) => ({ id: 99, display_name: payload.name }));
vi.mock('../services/api', () => ({
  fetchGenericList: vi.fn(),
  createGenericItem: (r: string, p: Record<string, unknown>) => createGenericItem(r, p),
  apiFetch: vi.fn(async () => ({
    ok: true,
    json: async () => ({ groups: { read: true, write: true, create: true, unlink: true } }),
  })),
}));

const OPTIONS = Array.from({ length: 12 }, (_, i) => ({ value: i + 1, label: i === 0 ? 'Élèves de 6A' : `Groupe ${i + 1}` }));
const SPEC = ref({ components: { schemas: { groups_CreatePayload: { required: ['name'], properties: { name: { type: 'string' } } } } } });

let w: VueWrapper | null = null;
function monter(props: Partial<InstanceType<typeof SearchableSelect>['$props']> = {}) {
  w = mount(SearchableSelect, {
    props: { modelValue: 1, options: OPTIONS, relation: { resource: 'groups' }, ariaLabel: 'Groupe', ...props },
    global: { provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(SPEC as never) }, stubs: { GenericListModal: true } },
    attachTo: document.body,
  });
  return w;
}
const input = () => w!.find('input').element as HTMLInputElement;
const optionTexts = () => Array.from(document.body.querySelectorAll('[role="option"]')).map(o => o.textContent?.trim());

beforeEach(() => { openRecordForm.mockClear(); navigate.mockClear(); createGenericItem.mockClear(); });
afterEach(() => { w?.unmount(); w = null; });

describe('SearchableSelect — many2one', () => {
  it('garde la valeur affichée au focus', async () => {
    monter();
    await flushPromises();
    expect(input().value).toBe('Élèves de 6A');
    await w!.find('input').trigger('focus');
    expect(input().value).toBe('Élèves de 6A');
  });

  it('cherche sans accents, limite à 8 résultats et ajoute les entrées de pied', async () => {
    monter({ modelValue: null });
    await flushPromises();
    await w!.find('input').trigger('focus');
    await w!.find('input').setValue('groupe');
    const texts = optionTexts();
    expect(texts.filter(t => t?.startsWith('Groupe'))).toHaveLength(8);
    expect(texts).toContain('Rechercher plus…');
    expect(texts).toContain('Créer « groupe »');
    expect(texts).toContain('Créer et modifier…');
    await w!.find('input').setValue('eleves');
    expect(optionTexts()[0]).toBe('Élèves de 6A');
  });

  it('crée rapidement par le libellé et choisit la nouvelle valeur', async () => {
    monter({ modelValue: null });
    await flushPromises();
    await w!.find('input').trigger('focus');
    await w!.find('input').setValue('Atelier');
    const entry = Array.from(document.body.querySelectorAll<HTMLElement>('[role="option"]')).find(o => o.textContent?.includes('Créer « Atelier »'))!;
    entry.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    await flushPromises();
    expect(createGenericItem).toHaveBeenCalledWith('groups', { name: 'Atelier' });
    expect(w!.emitted('update:modelValue')?.at(-1)).toEqual([99]);
  });

  it('émet commit après une création (valeur posée hors de la liste déroulante)', async () => {
    monter({ modelValue: null });
    await flushPromises();
    await w!.find('input').trigger('focus');
    await w!.find('input').setValue('Atelier');
    const entry = Array.from(document.body.querySelectorAll<HTMLElement>('[role="option"]')).find(o => o.textContent?.includes('Créer « Atelier »'))!;
    entry.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    await flushPromises();
    expect(w!.emitted('update:modelValue')?.at(-1)).toEqual([99]);
    expect(w!.emitted('commit')).toHaveLength(1);
  });

  it('n\'émet pas commit pour un choix direct dans la liste', async () => {
    monter({ modelValue: null });
    await flushPromises();
    await w!.find('input').trigger('focus');
    const first = document.body.querySelector<HTMLElement>('[role="option"]')!;
    first.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    await flushPromises();
    expect(w!.emitted('update:modelValue')).toBeTruthy();
    expect(w!.emitted('commit')).toBeUndefined();
  });

  it('masque les créations avec noCreate', async () => {
    monter({ modelValue: null, relation: { resource: 'groups', params: { noCreate: true } } });
    await flushPromises();
    await w!.find('input').trigger('focus');
    await w!.find('input').setValue('Atelier');
    expect(optionTexts().some(t => t?.startsWith('Créer'))).toBe(false);
  });

  it('ouvre la fiche liée en fenêtre, ou sur son écran avec openTarget « current »', async () => {
    monter();
    await flushPromises();
    const open = w!.find('button.open-btn');
    expect(open.attributes('aria-label')).toBe('Ouvrir « Élèves de 6A »');
    await open.trigger('click');
    await flushPromises();
    expect(openRecordForm).toHaveBeenCalledWith('groups', { id: 1, readOnly: false });
    w!.unmount();

    monter({ relation: { resource: 'groups', params: { openTarget: 'current' } } });
    await flushPromises();
    await w!.find('button.open-btn').trigger('click');
    await flushPromises();
    expect(navigate).toHaveBeenCalledWith('/root/groups?id=1');
  });

  it('masque le bouton d\'ouverture avec noOpen', async () => {
    monter({ relation: { resource: 'groups', params: { noOpen: true } } });
    await flushPromises();
    expect(w!.find('button.open-btn').exists()).toBe(false);
  });

  it('affiche une valeur hors liste avec le nom lu dans la ligne, signalée', async () => {
    monter({ modelValue: 500, relation: { resource: 'groups', labels: { '500': 'Groupe archivé' } } });
    await flushPromises();
    expect(input().value).toBe('Groupe archivé');
    expect(input().classList.contains('is-out-of-list')).toBe(true);
    expect(input().getAttribute('title')).toBe('Valeur hors de la liste proposée');
  });

  it('valeur hors liste sans nom connu : « Élément n° … », sans requête au serveur', async () => {
    const { apiFetch } = await import('../services/api');
    vi.mocked(apiFetch).mockClear();
    monter({ modelValue: 500 });
    await flushPromises();
    expect(input().value).toBe('Élément n° 500');
    expect(vi.mocked(apiFetch).mock.calls.filter((c) => String(c[0]).includes('/500'))).toEqual([]);
  });

  it('« Rechercher plus… » : une valeur hors des options prend le nom de la ligne choisie', async () => {
    monter({ modelValue: null });
    await flushPromises();
    await w!.find('input').trigger('focus');
    const entry = Array.from(document.body.querySelectorAll<HTMLElement>('[role="option"]')).find(o => o.textContent?.includes('Rechercher plus'))!;
    entry.click();
    await flushPromises();
    const modal = w!.findComponent({ name: 'GenericListModal' });
    expect(modal.exists()).toBe(true);
    modal.vm.$emit('select', [700], [{ id: 700, display_name: 'Groupe lointain' }]);
    await flushPromises();
    expect(w!.emitted('update:modelValue')?.at(-1)).toEqual([700]);
    await w!.setProps({ modelValue: 700 });
    expect(input().value).toBe('Groupe lointain');
  });
});
