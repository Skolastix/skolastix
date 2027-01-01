/**
 * Comportement commun des listes de choix à recherche (audit d'architecture GEN-6 point 4,
 * architecture.md § 15.AZ) : ouverture, clavier, clic à l'extérieur, entrées de pied d'une relation.
 * SearchableSelect et SearchableMultiSelect ont leurs propres tests (valeur, étiquettes).
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { defineComponent, h, ref } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';

vi.mock('../modules/registry', () => ({ getAppHost: () => ({ openRecordForm: vi.fn(), navigate: vi.fn(), notify: vi.fn() }) }));
vi.mock('../services/api', () => ({
  fetchGenericList: vi.fn(),
  apiFetch: vi.fn(async () => ({ ok: true, json: async () => ({ groups: { read: true, write: true, create: true, unlink: true } }) })),
}));

import { useSearchableDropdown, type DropdownOption, type SearchableDropdownOptions } from './useSearchableDropdown';

const OPTIONS: DropdownOption[] = [{ value: 1, label: 'Alpha' }, { value: 2, label: 'Bêta' }, { value: 3, label: 'Gamma' }];
const SPEC = ref({ components: { schemas: { groups_CreatePayload: { required: ['name'], properties: { name: { type: 'string' } } } } } });

let wrapper: VueWrapper | null = null;
afterEach(() => { wrapper?.unmount(); wrapper = null; document.body.innerHTML = ''; });

function host(options: Partial<SearchableDropdownOptions>, props: Record<string, unknown> = {}) {
  const chosen: DropdownOption[] = [];
  const resetQuery = vi.fn();
  const Host = defineComponent({
    setup() {
      const dropdown = useSearchableDropdown({ options: OPTIONS, ...props } as never, {
        idPrefix: 't', currentValueOptions: () => [], resetQuery, onChoose: (o) => chosen.push(o), onCreated: () => {}, ...options,
      });
      return { dropdown };
    },
    render() {
      const d = this.dropdown;
      return h('div', [
        h('div', { ref: d.containerRef as never }, [
          h('input', {
            value: d.searchQuery.value,
            onFocus: d.handleFocus,
            onInput: (e: Event) => { d.searchQuery.value = (e.target as HTMLInputElement).value; },
            onKeydown: (e: KeyboardEvent) => {
              if (e.key === 'ArrowDown') d.navigateOptions(1);
              if (e.key === 'ArrowUp') d.navigateOptions(-1);
              if (e.key === 'Enter') d.selectHighlighted();
              if (e.key === 'Escape') d.onEscape(e);
            },
          }),
        ]),
        d.isOpen.value ? h('ul', { ref: d.dropdownRef as never }, [
          ...d.filteredOptions.value.map((o, i) => h('li', { class: i === d.highlightedIndex.value ? 'on' : '' }, o.label)),
          ...d.actionEntries.value.map((e, i) => h('li', { class: d.filteredOptions.value.length + i === d.highlightedIndex.value ? 'on' : '' }, e.label)),
        ]) : null,
        h('button', { class: 'outside' }, 'ailleurs'),
      ]);
    },
  });
  wrapper = mount(Host, {
    attachTo: document.body,
    global: { provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(SPEC as never) } },
  });
  return { wrapper, chosen, resetQuery };
}

const items = () => wrapper!.findAll('li').map(li => li.text());
const highlighted = () => wrapper!.find('li.on').text();

describe('useSearchableDropdown', () => {
  it('ouvre au focus, parcourt les options au clavier en boucle et choisit par Entrée', async () => {
    const { chosen } = host({});
    const input = wrapper!.find('input');
    await input.trigger('focus');
    expect(items()).toEqual(['Alpha', 'Bêta', 'Gamma']);
    expect(highlighted()).toBe('Alpha');
    await input.trigger('keydown', { key: 'ArrowUp' });
    expect(highlighted()).toBe('Gamma');
    await input.trigger('keydown', { key: 'ArrowDown' });
    await input.trigger('keydown', { key: 'ArrowDown' });
    expect(highlighted()).toBe('Bêta');
    await input.trigger('keydown', { key: 'Enter' });
    expect(chosen.map(o => o.value)).toEqual([2]);
  });

  it('focus d’ouverture d’une fenêtre (data-focus-silent) : la liste reste repliée, une fois', async () => {
    host({});
    const input = wrapper!.find('input');
    (input.element as HTMLInputElement).dataset.focusSilent = 'true';
    await input.trigger('focus');
    expect(wrapper!.find('ul').exists()).toBe(false);
    expect((input.element as HTMLInputElement).dataset.focusSilent).toBeUndefined();
    await input.trigger('focus');
    expect(wrapper!.find('ul').exists()).toBe(true);
  });

  it('filtre sans accents ; Échap et le clic à l’extérieur ferment la liste', async () => {
    const { resetQuery } = host({});
    const input = wrapper!.find('input');
    await input.trigger('focus');
    await input.setValue('beta');
    expect(items()).toEqual(['Bêta']);
    await input.trigger('keydown', { key: 'Escape' });
    expect(wrapper!.find('ul').exists()).toBe(false);
    expect(resetQuery).toHaveBeenCalledTimes(1);
    await input.trigger('focus');
    expect(wrapper!.find('ul').exists()).toBe(true);
    document.querySelector<HTMLButtonElement>('.outside')!.click();
    await flushPromises();
    expect(wrapper!.find('ul').exists()).toBe(false);
  });

  it('relation : sans les valeurs déjà choisies, entrées de pied atteintes au clavier', async () => {
    host({ excluded: () => [1] }, { relation: { resource: 'groups' } });
    const input = wrapper!.find('input');
    await input.trigger('focus');
    await flushPromises();
    expect(items()).toEqual(['Bêta', 'Gamma', 'Rechercher plus…', 'Créer et modifier…']);
    await input.trigger('keydown', { key: 'ArrowUp' });
    expect(highlighted()).toBe('Créer et modifier…');
  });

  it('« Rechercher plus… » sur une saisie sans résultat : seulement si demandé (choix unique)', async () => {
    host({ searchMoreOnQuery: true }, { relation: { resource: 'groups' }, options: [] });
    let input = wrapper!.find('input');
    await input.trigger('focus');
    await input.setValue('zzz');
    await flushPromises();
    expect(items()).toContain('Rechercher plus…');
    wrapper!.unmount();
    host({}, { relation: { resource: 'groups' }, options: [] });
    input = wrapper!.find('input');
    await input.trigger('focus');
    await input.setValue('zzz');
    await flushPromises();
    expect(items()).not.toContain('Rechercher plus…');
    expect(items()).toContain('Créer « zzz »');
  });
});
