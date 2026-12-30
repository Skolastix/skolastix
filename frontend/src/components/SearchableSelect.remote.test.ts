/**
 * Choix d'une relation cherchés au serveur (audit FRONT-1, architecture.md § 15.AS) : rien n'est
 * demandé tant que la liste n'est pas ouverte ; à l'ouverture, `name_search` sans saisie ; à la
 * frappe, après une courte pause, une seule requête ; le surplus annonce « Rechercher plus… » ; le
 * nom d'une valeur que la ligne ne donne pas est lu par identifiant ; many2many : valeurs choisies
 * exclues au serveur, couleur des étiquettes lue par identifiant.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { shallowRef } from 'vue';
import SearchableSelect from './SearchableSelect.vue';
import SearchableMultiSelect from './SearchableMultiSelect.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';
import { resetRelatedRecords } from '../services/relatedRecords';
import { SEARCH_DEBOUNCE_MS } from '../composables/useRelationAutocomplete';

vi.mock('../modules/registry', () => ({ getAppHost: () => ({ openRecordForm: vi.fn(), navigate: vi.fn(), notify: vi.fn() }) }));
vi.mock('../services/screens', () => ({ loadScreens: vi.fn(async () => []), screenForResource: () => undefined, screenUrl: () => '' }));

const SUBJECTS = Array.from({ length: 12 }, (_, i) => [i + 1, i === 2 ? 'FRANCAIS' : `Matière ${i + 1}`] as [number, string]);
const nameSearchCalls: URL[] = [];
const listCalls: Array<{ resource: string; filters: Record<string, unknown> }> = [];
vi.mock('../services/api', () => ({
  createGenericItem: vi.fn(),
  apiFetch: vi.fn(async (url: string) => {
    const parsed = new URL(url, 'http://x');
    if (parsed.pathname.endsWith('/name_search')) {
      nameSearchCalls.push(parsed);
      const q = (parsed.searchParams.get('q') || '').toLowerCase();
      const excluded: number[] = JSON.parse(parsed.searchParams.get('domain') || '[]').flatMap((t: [string, string, number[]]) => (t[1] === 'not in' ? t[2] : []));
      const limit = Number(parsed.searchParams.get('limit'));
      return { ok: true, json: async () => SUBJECTS.filter(([id, name]) => name.toLowerCase().includes(q) && !excluded.includes(id)).slice(0, limit) };
    }
    return { ok: true, json: async () => ({ subjects: { read: true, write: true, create: true, unlink: true } }) };
  }),
  fetchGenericList: vi.fn(async (resource: string, _s: number, _l: number, _school: unknown, filters: Record<string, unknown>) => {
    listCalls.push({ resource, filters });
    return { total: 0, items: String(filters.ids).split(',').map((id) => ({ id: Number(id), display_name: `Nom ${id}`, color: '#2E7D32' })) };
  }),
}));

const SPEC = shallowRef({ components: { schemas: {
  subjects_CreatePayload: { properties: { name: { type: 'string' }, code: { type: 'string' } }, required: ['name', 'code'] },
  subjects_ReadPayload: { properties: { id: {}, display_name: {}, color: {} } },
} } } as never);

let w: VueWrapper | null = null;
function monter(component: typeof SearchableSelect | typeof SearchableMultiSelect, props: Record<string, unknown>) {
  // Les deux widgets partagent ces props ; le type de `mount` ne sait pas les unir.
  const mountAny = mount as (c: unknown, options: Record<string, unknown>) => VueWrapper;
  w = mountAny(component, {
    props: { options: [], relation: { resource: 'subjects', remote: true }, ariaLabel: 'Matière', ...props },
    global: { provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(SPEC) }, stubs: { GenericListModal: true } },
    attachTo: document.body,
  });
  return w;
}
const optionTexts = () => Array.from(document.body.querySelectorAll('[role="option"]')).map(o => o.textContent?.trim());

beforeEach(() => {
  nameSearchCalls.length = 0;
  listCalls.length = 0;
  resetRelatedRecords();
});
afterEach(() => {
  w?.unmount();
  w = null;
  vi.useRealTimers();
});

describe('SearchableSelect — choix cherchés au serveur', () => {
  it('ne demande rien fermé ; à l\'ouverture, name_search sans saisie, 8 choix et « Rechercher plus… »', async () => {
    monter(SearchableSelect, { modelValue: null });
    await flushPromises();
    expect(nameSearchCalls).toHaveLength(0);
    await w!.find('input').trigger('focus');
    await new Promise(resolve => setTimeout(resolve, 5));
    await flushPromises();
    expect(nameSearchCalls).toHaveLength(1);
    expect(nameSearchCalls[0].searchParams.get('q')).toBe('');
    expect(nameSearchCalls[0].searchParams.get('limit')).toBe('9');
    const texts = optionTexts();
    expect(texts.filter(t => t?.startsWith('Matière') || t === 'FRANCAIS')).toHaveLength(8);
    expect(texts).toContain('Rechercher plus…');
  });

  it('à la frappe, une seule requête après la pause, sans second filtre local', async () => {
    vi.useFakeTimers();
    monter(SearchableSelect, { modelValue: null });
    await w!.find('input').trigger('focus');
    await vi.advanceTimersByTimeAsync(1);
    await w!.find('input').setValue('f');
    await w!.find('input').setValue('fr');
    await w!.find('input').setValue('fran');
    await vi.advanceTimersByTimeAsync(SEARCH_DEBOUNCE_MS - 10);
    expect(nameSearchCalls.map(u => u.searchParams.get('q'))).toEqual(['']);
    await vi.advanceTimersByTimeAsync(20);
    await flushPromises();
    expect(nameSearchCalls.map(u => u.searchParams.get('q'))).toEqual(['', 'fran']);
    expect(optionTexts()[0]).toBe('FRANCAIS');
    // Saisie gardée pendant l'arrivée des résultats (la valeur choisie ne la remplace pas).
    expect((w!.find('input').element as HTMLInputElement).value).toBe('fran');
  });

  it('domaine du champ envoyé au serveur ; rien en lecture seule', async () => {
    monter(SearchableSelect, { modelValue: null, relation: { resource: 'subjects', remote: true, domain: [['code', '=', 'FR']] } });
    await w!.find('input').trigger('focus');
    await new Promise(resolve => setTimeout(resolve, 5));
    expect(JSON.parse(nameSearchCalls[0].searchParams.get('domain')!)).toEqual([['code', '=', 'FR']]);
    w!.unmount();
    nameSearchCalls.length = 0;
    monter(SearchableSelect, { modelValue: 3, disabled: true, relation: { resource: 'subjects', remote: true, labels: { 3: 'FRANCAIS' } } });
    await flushPromises();
    expect(w!.text()).toContain('FRANCAIS');
    expect(nameSearchCalls).toHaveLength(0);
    expect(listCalls).toHaveLength(0);
  });

  it('nom d\'une valeur que la ligne ne donne pas : lu par identifiant, en lot', async () => {
    monter(SearchableSelect, { modelValue: 5, disabled: true });
    await flushPromises();
    await new Promise(resolve => setTimeout(resolve, 5));
    await flushPromises();
    expect(listCalls).toEqual([{ resource: 'subjects', filters: { ids: '5', fields: 'display_name' } }]);
    expect(w!.text()).toContain('Nom 5');
  });
});

describe('SearchableMultiSelect — choix cherchés au serveur', () => {
  it('exclut les valeurs choisies au serveur et colore les étiquettes d\'après l\'enregistrement lu', async () => {
    monter(SearchableMultiSelect, { modelValue: [1, 2], relation: { resource: 'subjects', remote: true, labels: { 1: 'Matière 1', 2: 'Matière 2' } } });
    await flushPromises();
    await new Promise(resolve => setTimeout(resolve, 5));
    await flushPromises();
    // Noms déjà donnés par la ligne : la couleur est lue (le nom vient toujours avec, sans surcoût).
    expect(listCalls).toEqual([{ resource: 'subjects', filters: { ids: '1,2', fields: 'display_name,color' } }]);
    expect(w!.find('.tag-badge.is-colored').exists()).toBe(true);
    await w!.find('input').trigger('focus');
    await new Promise(resolve => setTimeout(resolve, 5));
    await flushPromises();
    expect(JSON.parse(nameSearchCalls[0].searchParams.get('domain')!)).toEqual([['id', 'not in', [1, 2]]]);
    expect(optionTexts()).not.toContain('Matière 1');
  });
});
