/**
 * Mini-grille de l'assistant « Décomposer le cours » (specs/proposition_decomposition_cours.md, P3) :
 * à l'étape 1, l'aperçu calculé au serveur à chaque réglage et le bilan de ce qui sera créé ; à
 * l'étape 2, les séances du brouillon modifiées au clavier, à la souris (échange) et par une ressource
 * glissée depuis une Fiche T — rien n'est jamais écrit, seul le brouillon change.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { computed, ref } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../../../services/api', () => ({ callInstanceMethod: vi.fn() }));
vi.mock('../composables/useTimeslotGrid', () => ({ useTimeslotGrid: () => ({ currentStandardDuration: ref(30) }) }));
const CACHE: Record<string, unknown[]> = {
  teachers: [{ id: 1, display_name: 'L. MARTIN' }, { id: 2, display_name: 'A. DUPONT' }],
  subjects: [{ id: 10, name: 'PC', color: '#4338CA' }, { id: 11, name: 'SVT', color: '#15803D' }],
  groups: [{ id: 5, display_name: 'G1', class_part_ids: [50] }, { id: 6, display_name: 'G2', class_part_ids: [60] }],
};
vi.mock('../../../composables/useGenericCache', () => ({
  useGenericCache: (name: string) => ({ items: computed(() => CACHE[name] || []) }),
  genericCacheKey: (name: string) => [name],
}));

import CourseCompositionGrid from './CourseCompositionGrid.vue';
import * as api from '../../../services/api';

const callInstanceMethod = vi.mocked(api.callInstanceMethod);

const ROWS = [
  { subject_id: 10, teacher_ids: [1], group_ids: [5], duration_minutes: 60, parent_timeslot_offset: 0, week_type: 'W' },
  { subject_id: 11, teacher_ids: [2], group_ids: [6], duration_minutes: 60, parent_timeslot_offset: 0, week_type: 'W' },
];
const PARENT = { id: 7, duration_minutes: 120, composition_mapping: [{ id: 1 }], composition_side_by_side: true, teacher_ids: [1, 2], group_ids: [5, 6], class_part_ids: [50, 60, 70] };
const PopinStub = { name: 'CoursePopin', props: { courses: Array, draft: Boolean, readOnly: Boolean }, emits: ['patch', 'close'], template: '<div class="popin" />' };

function monter(props: Record<string, unknown>) {
  setActivePinia(createPinia());
  return mount(CourseCompositionGrid, { props: { parentRecord: PARENT, ...props }, global: { stubs: { CoursePopin: PopinStub } } });
}

beforeEach(() => callInstanceMethod.mockReset());

describe('CourseCompositionGrid — aperçu (étape 1)', () => {
  it('demande l\'aperçu au serveur avec les réglages, dessine les séances et le bilan', async () => {
    vi.useFakeTimers();
    callInstanceMethod.mockResolvedValue({ children_vals: [{ ...ROWS[0], pending_class_parts: [{ label: 'Partie de classe à créer : 1G1 / PC' }] }, ROWS[1]] });
    const w = monter({ widgetParams: { mode: 'preview' } });
    vi.advanceTimersByTime(350);
    vi.useRealTimers();
    await flushPromises();
    expect(callInstanceMethod).toHaveBeenCalledWith('courses', 7, 'rpc_preview_composition', expect.objectContaining({
      kwargs: expect.objectContaining({ side_by_side: true, mapping: [{ id: 1 }] }),
    }));
    expect(w.findAll('.cg-card').map(c => c.find('b').text())).toEqual(['PC', 'SVT']);
    expect(w.findAll('.cg-lane-title').map(t => t.text())).toEqual(['L. MARTIN', 'A. DUPONT']);
    expect(w.find('.cg-summary').text()).toContain('Partie de classe à créer : 1G1 / PC');
    expect(w.find('.cg-side').exists()).toBe(false);
  });
});

describe('CourseCompositionGrid — séances du brouillon (étape 2)', () => {
  it('au clavier : décaler, changer la durée et la semaine, sans dépasser le cours', async () => {
    const w = monter({ widgetParams: { mode: 'edit' }, modelValue: ROWS });
    const card = w.findAll('.cg-card')[0];
    await card.trigger('keydown', { key: 'ArrowDown' });
    expect((w.emitted('update:modelValue')![0][0] as typeof ROWS)[0].parent_timeslot_offset).toBe(1);
    await card.trigger('keydown', { key: 'ArrowUp', shiftKey: true });
    expect((w.emitted('update:modelValue')![1][0] as typeof ROWS)[0].duration_minutes).toBe(30);
    await card.trigger('keydown', { key: 'a' });
    expect((w.emitted('update:modelValue')![2][0] as typeof ROWS)[0].week_type).toBe('A');
    // Déjà en haut : pas plus haut que le début du cours.
    await card.trigger('keydown', { key: 'ArrowUp' });
    expect(w.emitted('update:modelValue')).toHaveLength(3);
  });

  it('une ressource glissée depuis une Fiche T et posée sur une séance la lui donne', async () => {
    const w = monter({ widgetParams: { mode: 'edit' }, modelValue: ROWS });
    const dataTransfer = { getData: () => 'teacher:2', types: ['application/x-skolastix-resource'] };
    await w.findAll('.cg-card')[0].trigger('drop', { dataTransfer });
    expect((w.emitted('update:modelValue')![0][0] as typeof ROWS)[0].teacher_ids).toEqual([1, 2]);
  });

  it('Fiches T : la séance choisie (modifiable) et le cours, ses ressources non portées surlignées', async () => {
    const w = monter({ widgetParams: { mode: 'edit' }, modelValue: ROWS });
    await w.findAll('.cg-card')[1].trigger('click');
    const popins = w.findAllComponents(PopinStub);
    expect(popins).toHaveLength(2);
    expect(popins[0].props('courses')[0]).toMatchObject({ id: -2, subject_id: 11 });
    popins[0].vm.$emit('patch', 'duration_minutes', 90);
    expect((w.emitted('update:modelValue')![0][0] as typeof ROWS)[1].duration_minutes).toBe(90);
    // La partie 70 n'est portée par aucune séance (50 et 60 le sont par les groupes G1 et G2).
    expect(popins[1].props('readOnly')).toBe(true);
    expect(popins[1].props('courses')[0]).toMatchObject({
      decomposition_status: 'PARTIALLY_VENTILATED', underventilated_resource_ids: { class_part_ids: [70] },
    });
  });
});
