/**
 * Boutons radio dont les choix viennent d'une ressource filtrée par un champ frère
 * (`dynamicOptionsFilter`) : organisations de l'assistant « Décomposer le cours »
 * (specs/proposition_decomposition_cours.md, P1-2 et P1-4) — explication et pictogramme par choix,
 * texte d'attente tant qu'il n'y en a aucun, choix en cartes sur plusieurs colonnes.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import RadioGroupField from './RadioGroupField.vue';

const fetchGenericList = vi.fn();
vi.mock('../../services/api', () => ({ fetchGenericList: (...args: unknown[]) => fetchGenericList(...args) }));

const SOURCE = { resource: 'composition_mode_options', filterQueryParam: 'mapping', recordIdQueryParam: 'course_id', recordId: 7 };

beforeEach(() => fetchGenericList.mockReset());

describe('RadioGroupField — choix lus dans une ressource', () => {
  it('charge les choix avec leur explication et leur pictogramme', async () => {
    fetchGenericList.mockResolvedValue({ items: [
      { id: 1, name: 'Côte à côte', help: 'Toutes en même temps.', image: 'data:image/svg+xml,x' },
      { id: 3, name: 'Échange à mi-cours' },
    ] });
    const w = mount(RadioGroupField, { props: { modelValue: 3, dynamicSource: { ...SOURCE, filterValue: [{ id: 1 }] }, widgetParams: { optionColumns: 3 } } });
    await flushPromises();
    expect(fetchGenericList).toHaveBeenCalledWith('composition_mode_options', 0, 50, undefined, { mapping: [{ id: 1 }], course_id: 7 });
    expect(w.findAll('.radio-group-label').map(l => l.text())).toEqual(['Côte à côte', 'Échange à mi-cours']);
    expect(w.find('.radio-group-help').text()).toBe('Toutes en même temps.');
    expect(w.find('img.radio-group-image').attributes('alt')).toBe('');
    expect((w.findAll('input[type=radio]')[1].element as HTMLInputElement).checked).toBe(true);
    expect(w.find('.radio-group-field').classes()).toContain('radio-group-field--cards');
  });

  it("affiche le texte d'attente tant qu'aucun choix n'est possible", async () => {
    fetchGenericList.mockResolvedValue({ items: [] });
    const w = mount(RadioGroupField, { props: { dynamicSource: { ...SOURCE, filterValue: [] }, widgetParams: { emptyText: 'Choisissez un public.' } } });
    await flushPromises();
    expect(w.find('.radio-group-empty').text()).toBe('Choisissez un public.');
    expect(w.findAll('input[type=radio]')).toHaveLength(0);
  });

  it('recharge les choix quand le contenu du champ frère change', async () => {
    vi.useFakeTimers();
    fetchGenericList.mockResolvedValue({ items: [] });
    const w = mount(RadioGroupField, { props: { dynamicSource: { ...SOURCE, filterValue: [] } } });
    await flushPromises();
    fetchGenericList.mockResolvedValue({ items: [{ id: 1, name: 'Côte à côte' }] });
    await w.setProps({ dynamicSource: { ...SOURCE, filterValue: [{ id: 1, teacher_ids: [4] }] } });
    vi.advanceTimersByTime(350);
    vi.useRealTimers();
    await flushPromises();
    expect(w.findAll('.radio-group-label').map(l => l.text())).toEqual(['Côte à côte']);
  });
});
