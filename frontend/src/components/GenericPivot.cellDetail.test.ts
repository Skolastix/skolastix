/**
 * GenericPivot : fenêtre du crayon d'une cellule « liste » réglée par l'écran (`matrix.cell.detail`,
 * 2026-12-31). Une case de plusieurs enregistrements ouvre une liste titrée « ligne — colonne », aux
 * colonnes déclarées, sans ajout ni suppression ; une case d'un seul enregistrement ouvre directement
 * sa fiche, en grand. Sans `detail`, la fenêtre reste celle d'avant (champ de la cellule, modifiable).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import { VueQueryPlugin, QueryClient } from '@tanstack/vue-query';

const openRecordForm = vi.fn(async () => null);
vi.mock('../modules/registry', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../modules/registry')>()),
  getAppHost: () => ({ openRecordForm, navigate: vi.fn() }),
}));
vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchAllGenericItems: async () => ({ items: [
    // Case Français / 6A : deux enregistrements ; case Maths / 6A : un seul.
    { id: 1, subject_id: 10, class_id: 20, teacher_ids: [7], relation_names: { subject_id: [10, 'Français'], class_id: [20, '6A'], teacher_ids: [[7, 'Marie']] } },
    { id: 2, subject_id: 10, class_id: 20, teacher_ids: [8], relation_names: { subject_id: [10, 'Français'], class_id: [20, '6A'], teacher_ids: [[8, 'Paul']] } },
    { id: 3, subject_id: 11, class_id: 20, teacher_ids: [7], relation_names: { subject_id: [11, 'Maths'], class_id: [20, '6A'], teacher_ids: [[7, 'Marie']] } },
  ] }),
  fetchGenericActions: async () => [],
}));

import GenericPivot from './GenericPivot.vue';
import GenericListModal from './GenericListModal.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';

const spec = {
  components: {
    schemas: {
      lessons_CreatePayload: {
        properties: {
          subject_id: { title: 'Matière', resource: 'subjects' },
          class_id: { title: 'Classe', resource: 'classes' },
          teacher_ids: { title: 'Professeurs', resource: 'teachers' },
        },
      },
    },
  },
};

function monter(cell: Record<string, unknown>) {
  return mount(GenericPivot, {
    props: { resourceKey: 'lessons', pivotConfig: { row: { field: 'subject_id' }, matrix: { field: 'class_id', cell } } as never },
    global: {
      plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]],
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(spec) as never) },
      stubs: { BaseIcon: true, GenericListModal: true },
    },
  });
}

// Crayon de la case de la ligne `subject` (une seule colonne : 6A).
async function crayon(w: ReturnType<typeof monter>, subject: string) {
  const row = w.findAll('tbody tr').find((tr) => tr.find('td').text().trim() === subject)!;
  await row.find('.btn-edit-cell').trigger('click');
  await flushPromises();
}

const DETAIL = { columns: { subject_id: { visibleByDefault: true } }, rowActions: [{ id: 'detail', label: 'Détail', open: 'new' }] };

describe('GenericPivot — fenêtre du crayon réglée par l\'écran', () => {
  beforeEach(() => openRecordForm.mockClear());

  it('case de plusieurs enregistrements : liste titrée « ligne — colonne », sans ajout ni suppression', async () => {
    const w = monter({ type: 'list', field: 'teacher_ids', detail: DETAIL });
    await flushPromises();
    await crayon(w, 'Français');
    const modal = w.findComponent(GenericListModal);
    expect(modal.props('title')).toBe('Français — 6A');
    expect(modal.props('ids')).toEqual([1, 2]);
    expect(modal.props('listConfig')).toMatchObject({
      disableAdd: true, disableDelete: true, editableInline: false, showGroupByWidget: false, showFilterWidget: false,
      columns: DETAIL.columns, rowActions: DETAIL.rowActions,
    });
    expect(openRecordForm).not.toHaveBeenCalled();
    w.unmount();
  });

  it('case d\'un seul enregistrement : sa fiche, en grand, sans liste', async () => {
    const w = monter({ type: 'list', field: 'teacher_ids', detail: DETAIL });
    await flushPromises();
    await crayon(w, 'Maths');
    expect(openRecordForm).toHaveBeenCalledWith('lessons', { id: 3, wide: true });
    expect(w.findComponent(GenericListModal).exists()).toBe(false);
    w.unmount();
  });

  it('sans réglage : la fenêtre d\'avant (champ de la cellule, modifiable), même pour un seul enregistrement', async () => {
    const w = monter({ type: 'list', field: 'teacher_ids' });
    await flushPromises();
    await crayon(w, 'Maths');
    const modal = w.findComponent(GenericListModal);
    expect(modal.props('title')).toBe('Professeurs');
    expect(modal.props('listConfig')).toMatchObject({ editableInline: true, columns: { teacher_ids: { visibleByDefault: true } } });
    expect(openRecordForm).not.toHaveBeenCalled();
    w.unmount();
  });
});
