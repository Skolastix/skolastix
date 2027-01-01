/**
 * Many2many (SearchableMultiSelect avec `relation`, audit § 3.1) : valeurs choisies exclues de la
 * liste, sélection fermante, étiquettes à la couleur de l'enregistrement, valeurs hors liste.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import SearchableMultiSelect from './SearchableMultiSelect.vue';

vi.mock('../modules/registry', () => ({ getAppHost: () => ({ openRecordForm: vi.fn(), navigate: vi.fn(), notify: vi.fn() }) }));
vi.mock('../services/screens', () => ({ loadScreens: vi.fn(async () => []), screenForResource: () => undefined, screenUrl: () => '' }));
vi.mock('../services/api', () => ({
  fetchGenericList: vi.fn(),
  createGenericItem: vi.fn(),
  apiFetch: vi.fn(async () => ({
    ok: true,
    json: async () => ({ parts: { read: true, write: true, create: false, unlink: true } }),
  })),
}));

const OPTIONS = [
  { value: 1, label: '6A – Groupe 1', rawData: { color: '#0F766E' } },
  { value: 2, label: '6A – Groupe 2', rawData: {} },
  { value: 3, label: '6B – Groupe 1', rawData: {} },
];

let w: VueWrapper | null = null;
function monter(props: Partial<InstanceType<typeof SearchableMultiSelect>['$props']> = {}) {
  w = mount(SearchableMultiSelect, {
    props: { modelValue: [1], options: OPTIONS, relation: { resource: 'parts' }, ariaLabel: 'Parties', ...props },
    global: { stubs: { GenericListModal: true } },
    attachTo: document.body,
  });
  return w;
}
const optionTexts = () => Array.from(document.body.querySelectorAll('[role="option"]')).map(o => o.textContent?.trim());

afterEach(() => { w?.unmount(); w = null; });

describe('SearchableMultiSelect — many2many', () => {
  it('exclut les valeurs choisies et ferme la liste après un choix', async () => {
    monter();
    await flushPromises();
    await w!.find('input').trigger('focus');
    expect(optionTexts()).not.toContain('6A – Groupe 1');
    expect(optionTexts()).toContain('6A – Groupe 2');
    // Sans droit de création : ni « Créer « … » » ni « Créer et modifier… ».
    expect(optionTexts().some(t => t?.startsWith('Créer'))).toBe(false);
    const second = Array.from(document.body.querySelectorAll<HTMLElement>('[role="option"]')).find(o => o.textContent?.includes('6A – Groupe 2'))!;
    second.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    await flushPromises();
    expect(w!.emitted('update:modelValue')?.[0]).toEqual([[1, 2]]);
    expect(document.body.querySelector('[role="listbox"]')).toBeNull();
  });

  it('colore l\'étiquette d\'un enregistrement qui a une couleur, texte lisible', async () => {
    monter();
    await flushPromises();
    const tag = w!.find('.tag-badge');
    expect(tag.classes()).toContain('is-colored');
    expect(tag.attributes('style')).toContain('--tag-bg: #0F766E');
    expect(tag.attributes('style')).toContain('--tag-fg: #FFFFFF');
  });

  it('affiche une valeur hors liste au lieu de la masquer, avec le nom lu dans la ligne', async () => {
    monter({ modelValue: [1, 42, 43], relation: { resource: 'parts', labels: { '42': 'Partie supprimée' } } });
    await flushPromises();
    const tags = w!.findAll('.tag-badge');
    expect(tags).toHaveLength(3);
    expect(tags[1].text()).toContain('Partie supprimée');
    expect(tags[1].classes()).toContain('is-out-of-list');
    // Sans nom connu : « Élément n° 43 », jamais « … » en attente d'une requête.
    expect(tags[2].text()).toContain('Élément n° 43');
  });

  it('sans relation, garde le comportement d\'origine (cocher sans fermer)', async () => {
    monter({ relation: undefined });
    await w!.find('input').trigger('focus');
    expect(optionTexts()).toContain('6A – Groupe 1');
    const second = Array.from(document.body.querySelectorAll<HTMLElement>('[role="option"]')).find(o => o.textContent?.includes('6A – Groupe 2'))!;
    second.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    await flushPromises();
    expect(document.body.querySelector('[role="listbox"]')).not.toBeNull();
  });
});
