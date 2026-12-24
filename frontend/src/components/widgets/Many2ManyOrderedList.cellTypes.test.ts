/**
 * Cellules modifiables de Many2ManyOrderedList en mode association (architecture.md § 33.H) : leur
 * type vient du schéma publié du modèle des lignes — date, liste de choix d'une énumération, case à
 * cocher, texte, nombre — et la valeur envoyée garde ce type. Toutes ces colonnes étaient des champs
 * numériques (les dates s'y affichaient vides).
 */
import { describe, it, expect, vi } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import Many2ManyOrderedList from './Many2ManyOrderedList.vue';

// Le serveur renvoie la ligne complète mise à jour.
const updateGenericItem = vi.fn(async (_r: string, id: number, vals: any) => ({ ...ROW, id, ...vals }));
vi.mock('../../modules/registry', () => ({ getAppHost: () => ({ navigate: vi.fn() }) }));
vi.mock('../../services/api', () => ({
  fetchAllGenericItems: vi.fn(async () => ({ items: [] })),
  createGenericItem: vi.fn(),
  updateGenericItem: (...args: any[]) => updateGenericItem(...(args as [string, number, any])),
  deleteGenericItem: vi.fn(),
  apiFetch: vi.fn(async () => ({ ok: false, json: async () => ({}) })),
}));

const SPEC = { components: { schemas: { student_course_adjustments_CreatePayload: { properties: {
  mode: { anyOf: [{ $ref: '#/x' }, { type: 'null' }], options: [{ value: 'DETACHED', label: 'Détaché' }, { value: 'NOT_FOLLOWED', label: 'Non suivi' }], ui_type: 'select' },
  begin_date: { anyOf: [{ type: 'string', format: 'date' }, { type: 'null' }] },
  comment: { anyOf: [{ type: 'string' }, { type: 'null' }] },
  pinned: { type: 'boolean' },
  quantity: { type: 'integer' },
} } } } };

const ROW = { id: 7, course_id: 3, mode: 'DETACHED', begin_date: '2026-09-01', comment: 'FLS', pinned: false, quantity: 2 };

function monter() {
  setActivePinia(createPinia());
  return mount(Many2ManyOrderedList, {
    props: {
      modelValue: [7],
      field: { resource: 'student_course_adjustments', options: [{ value: 7, label: 'Ligne', rawData: ROW }] },
      widgetParams: {
        pickResource: 'courses', pickField: 'course_id', parentField: 'student_id',
        // Première colonne : le cours (libellé de la ligne dans les noms accessibles des cellules).
        columns: [{ key: 'course_id', label: 'Cours' }, ...['mode', 'begin_date', 'comment', 'pinned', 'quantity'].map(key => ({ key, label: key, editable: true }))],
      },
    },
    global: { provide: { openApiSpec: ref(SPEC), fkOptionsCache: ref({}) } },
    attachTo: document.body,
  });
}

const cell = (w: any, key: string) => w.find(`[aria-label="${key} — 3"]`);

describe('Many2ManyOrderedList — cellules typées', () => {
  it('rend chaque colonne avec le contrôle de son type et sa valeur', async () => {
    const w = monter();
    await flushPromises();
    expect(cell(w, 'mode').element.tagName).toBe('SELECT');
    expect((cell(w, 'mode').element as HTMLSelectElement).value).toBe('DETACHED');
    expect(cell(w, 'begin_date').attributes('type')).toBe('date');
    expect((cell(w, 'begin_date').element as HTMLInputElement).value).toBe('2026-09-01');
    expect(cell(w, 'comment').attributes('type')).toBe('text');
    expect(cell(w, 'pinned').attributes('type')).toBe('checkbox');
    expect(cell(w, 'quantity').attributes('type')).toBe('number');
    w.unmount();
  });

  it('envoie une valeur du bon type', async () => {
    const w = monter();
    await flushPromises();
    await cell(w, 'mode').setValue('NOT_FOLLOWED');
    expect(updateGenericItem).toHaveBeenLastCalledWith('student_course_adjustments', 7, { mode: 'NOT_FOLLOWED' });
    await cell(w, 'begin_date').setValue('');
    expect(updateGenericItem).toHaveBeenLastCalledWith('student_course_adjustments', 7, { begin_date: null });
    await cell(w, 'pinned').setValue(true);
    expect(updateGenericItem).toHaveBeenLastCalledWith('student_course_adjustments', 7, { pinned: true });
    await cell(w, 'quantity').setValue('3');
    expect(updateGenericItem).toHaveBeenLastCalledWith('student_course_adjustments', 7, { quantity: 3 });
    w.unmount();
  });
});
