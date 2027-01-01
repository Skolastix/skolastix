/**
 * Mini-liste de relation (Many2ManyOrderedList.vue), affichage « liste » du many2many : poignées
 * de réordonnancement, retrait annulable (audit § 3.3).
 *
 * Les poignées ne s'affichent que si l'ordre est réellement enregistré, c'est-à-dire si une
 * colonne `widget: "handle"` nomme la colonne de la table d'association qui le porte. Sans elle, réordonner ne changerait que
 * l'affichage local et l'ordre serait perdu à l'enregistrement — un contrôle trompeur (constaté sur
 * l'onglet Cours de la fiche d'un groupe).
 */
import { describe, it, expect, vi } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import Many2ManyOrderedList from './Many2ManyOrderedList.vue';
import { useNotificationStore } from '../../stores/notifications';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../../services/resourceSchema';
import { resetRelatedRecords } from '../../services/relatedRecords';
import type { Screen } from '../../services/screens';
import type { RelationWidgetParams } from '../../utils/relationColumns';

const navigate = vi.fn();
vi.mock('../../modules/registry', () => ({ getAppHost: () => ({ navigate }) }));
vi.mock('../../services/screens', () => ({
  loadScreens: vi.fn(async () => [{ id: 'subjects_constraints_tab', path: ['ressources_root', 'subjects_setting', 'subjects_constraints_tab'] }]),
  screenById: (screens: Screen[], id: string) => screens.find((s) => s.id === id),
  screenForResource: () => undefined,
  screenUrl: (screen: Screen, options: { ids: number[] }) => `/${screen.path.join('/')}${options.ids.length ? `?id=${options.ids.join(',')}` : ''}`,
}));

// Enregistrements liés lus par identifiant (services/relatedRecords.ts, audit FRONT-1).
const RECORDS: Record<number, Record<string, unknown>> = {
  1: { id: 1, display_name: 'Maths avant EPS', division_ids: [4], relation_names: { division_ids: [[4, '6A']] } },
  2: { id: 2, display_name: 'Pas le lundi', division_ids: [], relation_names: {} },
};
const fetchGenericList = vi.fn(async (_resource: string, _skip: number, _limit: number, _school: unknown, filters: { ids: string }) => ({
  total: 0, items: String(filters.ids).split(',').map((id) => RECORDS[Number(id)]).filter(Boolean),
}));
vi.mock('../../services/api', () => ({
  fetchAllGenericItems: vi.fn(async () => ({ items: [] })),
  fetchGenericList: (...args: Parameters<typeof fetchGenericList>) => fetchGenericList(...args),
  apiFetch: vi.fn(async () => ({ ok: false, json: async () => ({}) })),
}));

const FIELD = {
  resource: 'courses',
  options: [
    { value: 1, label: 'Cours 1', rawData: {} },
    { value: 2, label: 'Cours 2', rawData: {} },
  ],
};

function monter(props: Partial<InstanceType<typeof Many2ManyOrderedList>['$props']> = {}) {
  const pinia = createPinia();
  setActivePinia(pinia);
  return mount(Many2ManyOrderedList, {
    props: { modelValue: [1, 2], field: FIELD, ...props },
    global: { plugins: [pinia] },
    attachTo: document.body,
  });
}

const HANDLE = { columns: [{ key: 'sequence_order', widget: 'handle' }] };

describe('Many2ManyOrderedList — poignées et retrait', () => {
  it("masque la poignée quand invisibleExpr est vrai pour la fiche (contrainte qui n'est pas « Imposer un ordre »)", () => {
    const params: RelationWidgetParams = { columns: [{ key: 'sequence_order', widget: 'handle', invisibleExpr: [['type', '!=', 'ORDER']] }] };
    expect(monter({ widgetParams: params, parentRecord: { type: 'FORBID_CONSECUTIVE' } }).findAll('.drag-handle')).toHaveLength(0);
    expect(monter({ widgetParams: params, parentRecord: { type: 'ORDER' } }).findAll('.drag-handle')).toHaveLength(2);
  });

  it("n'affiche pas la colonne poignée comme une colonne de données", () => {
    const w = monter({ widgetParams: HANDLE });
    expect(w.findAll('thead th').map(th => th.text())).not.toContain('sequence_order');
  });

  it('n\'affiche pas de poignée sans colonne d\'ordre', () => {
    const w = monter({ widgetParams: {} });
    expect(w.findAll('.drag-handle')).toHaveLength(0);
    expect(w.find('th.order-col').exists()).toBe(false);
  });

  it('réordonne au clavier : Espace saisit, flèche déplace, Espace pose ; position annoncée', async () => {
    const w = monter({ widgetParams: HANDLE });
    const handles = w.findAll('.drag-handle');
    expect(handles).toHaveLength(2);
    expect(handles[1].attributes('aria-label')).toBe('Déplacer « Cours 2 »');

    await handles[1].trigger('keydown', { key: ' ' });
    expect(handles[1].attributes('aria-pressed')).toBe('true');
    await w.findAll('.drag-handle')[1].trigger('keydown', { key: 'ArrowUp' });
    expect(w.text()).toContain('Cours 2, position 1 sur 2');
    // Rien n'est émis tant que la ligne n'est pas posée.
    expect(w.emitted('update:modelValue')).toBeUndefined();
    await w.findAll('.drag-handle')[0].trigger('keydown', { key: ' ' });
    expect(w.emitted('update:modelValue')?.[0]).toEqual([[2, 1]]);
    w.unmount();
  });

  it('Échap annule le déplacement en cours', async () => {
    const w = monter({ widgetParams: HANDLE });
    await w.findAll('.drag-handle')[1].trigger('keydown', { key: ' ' });
    await w.findAll('.drag-handle')[1].trigger('keydown', { key: 'ArrowUp' });
    await w.findAll('.drag-handle')[0].trigger('keydown', { key: 'Escape' });
    expect(w.findAll('tbody tr')[0].text()).toContain('Cours 1');
    expect(w.emitted('update:modelValue')).toBeUndefined();
    w.unmount();
  });

  it('retire une ligne sans ouvrir son écran, et « Annuler » la remet à sa place', async () => {
    navigate.mockClear();
    const w = monter({ widgetParams: { openScreen: 'subjects_constraints_tab' } });
    const remove = w.findAll('.delete-btn')[0];
    expect(remove.attributes('aria-label')).toBe('Retirer « Cours 1 »');
    await remove.trigger('click');
    await flushPromises();
    expect(navigate).not.toHaveBeenCalled();
    expect(w.emitted('update:modelValue')?.[0]).toEqual([[2]]);

    const store = useNotificationStore();
    const notif = store.notifications.find(n => n.action)!;
    expect(notif.message).toBe('« Cours 1 » retiré.');
    store.runAction(notif.id);
    await flushPromises();
    expect(w.emitted('update:modelValue')?.[1]).toEqual([[1, 2]]);
    w.unmount();
  });

  it('n\'affiche aucun contrôle en lecture seule, même avec une poignée', () => {
    const w = monter({ widgetParams: HANDLE, disabled: true });
    expect(w.findAll('.drag-handle')).toHaveLength(0);
    // Ni bouton de retrait, ni sélecteur d'ajout : la liste n'est plus qu'une consultation.
    expect(w.findAll('.delete-btn')).toHaveLength(0);
    expect(w.find('th.actions-col').exists()).toBe(false);
    expect(w.find('.add-container').exists()).toBe(false);
  });

  it("options de sous-liste : domaine de l'ajout, contexte, création et retrait conditionnels, décorations", () => {
    const field = {
      resource: 'courses',
      options: [
        { value: 1, label: 'Cours 1', rawData: { id: 1, level: 'A', closed: true } },
        { value: 2, label: 'Cours 2', rawData: { id: 2, level: 'B' } },
        { value: 3, label: 'Cours 3', rawData: { id: 3, level: 'A' } },
        { value: 4, label: 'Cours 4', rawData: { id: 4, level: 'B' } },
      ],
    };
    const w = monter({
      modelValue: [1],
      field,
      parentRecord: { level: 'A', locked: false },
      widgetParams: {
        domain: [['level', '=', { field: 'model.level' }]],
        context: { default_level: { field: 'model.level' } },
        delete: [['locked', '=', true]],
        createText: 'Ajouter un cours',
        decorations: { muted: [['closed', '=', true]] },
      },
    });
    const add = w.findComponent({ name: 'SearchableSelect' });
    expect(add.props('options').map((o: { value: unknown }) => o.value)).toEqual([3]);
    expect(add.props('relation')).toMatchObject({ defaults: { level: 'A' }, allowedIds: [1, 3] });
    expect(add.props('placeholder')).toBe('Ajouter un cours');
    expect(w.findAll('.delete-btn')).toHaveLength(0);
    expect(w.find('tbody tr').classes()).toContain('decoration-muted');
    const locked = monter({ field, parentRecord: { locked: true }, widgetParams: { create: false, delete: [['locked', '=', true]] } });
    expect(locked.find('.add-container').exists()).toBe(false);
    expect(locked.findAll('.delete-btn')).toHaveLength(2);
  });

  it('en lecture seule, la ligne « aucun élément » ne compte que les colonnes de données', () => {
    const w = monter({ modelValue: [], disabled: true, widgetParams: { columns: [{ key: 'label', label: 'X' }] } });
    expect(w.find('.empty-state').attributes('colspan')).toBe('1');
  });

  it('garde la ligne « aucun élément » sur toute la largeur du tableau', () => {
    const w = monter({ modelValue: [], widgetParams: { columns: [{ key: 'label', label: 'X' }] } });
    // Une colonne de données + la colonne d'action, pas de colonne d'ordre.
    expect(w.find('.empty-state').attributes('colspan')).toBe('2');
  });
});

describe('Many2ManyOrderedList — liste en consultation', () => {
  const CONTRAINTES = {
    resource: 'subject_to_subject_constraints',
    options: [
      { value: 1, label: '1', rawData: { id: 1, division_ids: [], is_optional: false } },
      { value: 3, label: '3', rawData: { id: 3, division_ids: [], is_optional: true } },
    ],
  };
  const COLONNES = [
    { key: 'division_ids', label: 'Classes concernées', emptyText: 'Toutes' },
    { key: 'is_optional', label: 'Optionnelle' },
  ];

  function consulter(widgetParams: RelationWidgetParams) {
    return mount(Many2ManyOrderedList, {
      props: { modelValue: [1, 3], field: CONTRAINTES, disabled: true, widgetParams },
      global: { plugins: [createPinia()] },
    });
  }

  it('affiche emptyText pour une valeur vide et Oui/Non pour un booléen', () => {
    const w = consulter({ columns: COLONNES });
    const cellules = w.findAll('tbody tr')[0].findAll('td').map(td => td.text());
    expect(cellules).toEqual(['Toutes', 'Non']);
    expect(w.findAll('tbody tr')[1].findAll('td')[1].text()).toBe('Oui');
  });

  it('affiche le libellé d\'un champ à liste de choix, pas sa valeur technique', () => {
    const field = {
      resource: 'course_to_course_constraints',
      options: [{ value: 1, label: 'Maths avant EPS', rawData: { id: 1, type: 'ORDER' } }],
    };
    // Schéma publié du modèle cible : `options` du champ `type` (ui_type « select »).
    const openApiSpec = ref({ components: { schemas: { course_to_course_constraints_CreatePayload: { properties: {
      type: { ui_type: 'select', options: [{ value: 'ORDER', label: 'Imposer un ordre' }] },
    } } } } });
    const w = mount(Many2ManyOrderedList, {
      props: { modelValue: [1], field, disabled: true, widgetParams: { columns: [{ key: 'label', label: 'Libellé' }, { key: 'type', label: 'Type' }] } },
      global: { plugins: [createPinia()], provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(openApiSpec as never) } },
    });
    expect(w.findAll('tbody tr')[0].findAll('td').map(td => td.text())).toEqual(['Maths avant EPS', 'Imposer un ordre']);
  });

  it("ouvre l'écran de gestion sur la ligne cliquée (openScreen)", async () => {
    navigate.mockClear();
    const w = consulter({ columns: COLONNES, openScreen: 'subjects_constraints_tab' });
    await w.findAll('tbody tr')[1].trigger('click');
    await flushPromises();
    expect(navigate).toHaveBeenCalledWith('/ressources_root/subjects_setting/subjects_constraints_tab?id=3');
  });

  it("ouvre l'écran tel quel, sans liste d'identifiants, par le lien sous la liste", async () => {
    navigate.mockClear();
    const w = consulter({ columns: COLONNES, openScreen: 'subjects_constraints_tab' });
    await w.find('.m2m-open-screen').trigger('click');
    await flushPromises();
    expect(navigate).toHaveBeenCalledWith('/ressources_root/subjects_setting/subjects_constraints_tab');
  });

  it('sans openScreen, ni lien ni ligne cliquable', () => {
    const w = consulter({ columns: COLONNES });
    expect(w.find('.m2m-open-screen').exists()).toBe(false);
    expect(w.find('.m2m-row-link').exists()).toBe(false);
  });
});

describe('Many2ManyOrderedList — lignes lues par identifiant (audit FRONT-1)', () => {
  it('sans options : les colonnes déclarées des seules valeurs, en une requête ; noms des relations de la ligne lue', async () => {
    resetRelatedRecords();
    fetchGenericList.mockClear();
    const spec = ref({ components: { schemas: {
      course_to_course_constraints_ReadPayload: { properties: { id: {}, display_name: {}, division_ids: { resource: 'divisions' } } },
    } } });
    const w = mount(Many2ManyOrderedList, {
      props: {
        modelValue: [1, 2],
        field: { key: 'constraint_ids', resource: 'course_to_course_constraints' },
        disabled: true,
        widgetParams: { columns: [{ key: 'label', label: 'Libellé' }, { key: 'division_ids', label: 'Classes', emptyText: 'Toutes' }] },
      },
      global: { plugins: [createPinia()], provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(spec as never) } },
    });
    await flushPromises();
    await new Promise(resolve => setTimeout(resolve, 0));
    await flushPromises();
    expect(fetchGenericList).toHaveBeenCalledTimes(1);
    expect(fetchGenericList.mock.calls[0][0]).toBe('course_to_course_constraints');
    expect(fetchGenericList.mock.calls[0][4]).toEqual({ ids: '1,2', fields: 'display_name,division_ids' });
    expect(w.findAll('tbody tr').map(tr => tr.findAll('td').map(td => td.text()))).toEqual([
      ['Maths avant EPS', '6A'],
      ['Pas le lundi', 'Toutes'],
    ]);
  });
});
