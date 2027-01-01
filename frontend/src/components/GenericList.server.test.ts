/**
 * Liste servie par le serveur (audit SEP-5 temps 2, architecture.md § 15.AT) : GenericList ne filtre,
 * ne trie, ne regroupe ni ne pagine plus dans le navigateur — elle décrit ce qu'elle veut voir
 * (domaine, ordre, page, projection, regroupement) et affiche ce que le serveur renvoie. Sélection
 * « les N lignes correspondantes » sur le domaine, groupes et sous-totaux par `read_group`, lignes
 * d'un groupe au dépliage, filtre refusé par le serveur (400) affiché sans casser l'écran.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const searchGenericList = vi.fn();
const searchAllGenericList = vi.fn();
const searchGenericIds = vi.fn();
const readGroup = vi.fn();

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: true, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
  searchGenericList: (...args: unknown[]) => searchGenericList(...args),
  searchAllGenericList: (...args: unknown[]) => searchAllGenericList(...args),
  searchGenericIds: (...args: unknown[]) => searchGenericIds(...args),
  readGroup: (...args: unknown[]) => readGroup(...args),
}));

import GenericList from './GenericList.vue';
import { ApiError } from '../services/apiError';

// 95 cours fictifs : la page n'en montre que 30.
const ROWS = Array.from({ length: 95 }, (_, index) => ({
  id: index + 1,
  name: `Cours ${index + 1}`,
  subject_id: (index % 3) + 1,
  duration_minutes: 60,
  relation_names: { subject_id: [(index % 3) + 1, ['Maths', 'Français', 'Anglais'][index % 3]] },
}));

const FIELDS = [
  { key: 'name', label: 'Nom', type: 'text', sortable: true, filterable: true, groupable: false },
  { key: 'subject_id', label: 'Matière', type: 'select', resource: 'subjects', sortable: true, filterable: true, groupable: true },
  { key: 'duration_minutes', label: 'Durée', type: 'number', sortable: true, filterable: true, groupable: true, aggregator: 'sum' },
  // Champ calculé sans expression SQL : ni triable, ni filtrable, ni regroupable.
  { key: 'hours', label: 'Heures', type: 'number', sortable: false, filterable: false, groupable: false },
];

interface SearchParams { offset?: number; limit?: number; domain?: unknown[]; fields?: string[] }

function page(params: SearchParams) {
  const offset = params.offset ?? 0;
  const limit = params.limit ?? 30;
  return { total: ROWS.length, items: ROWS.slice(offset, offset + limit) };
}

async function monter(props: Record<string, unknown> & { listConfig?: Record<string, unknown> } = {}, provide: Record<string, unknown> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'courses',
      columns: [
        { key: 'name', label: 'Nom' }, { key: 'subject_id', label: 'Matière' },
        { key: 'duration_minutes', label: 'Durée' }, { key: 'hours', label: 'Heures' },
      ],
      fields: FIELDS as InstanceType<typeof GenericList>['$props']['fields'],
      source: { resource: 'courses', fields: ['id', 'name', 'subject_id', 'duration_minutes', 'hours'] },
      bulkDelete: true,
      ...props,
      listConfig: { editableInline: false, ...(props.listConfig || {}) },
    },
    attachTo: document.body,
    global: {
      stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } },
      provide,
    },
  });
  await settle();
  return wrapper;
}

// TanStack Query notifie ses abonnés par lots, dans une tâche différée : on laisse passer les
// promesses ET les minuteries.
async function settle() {
  for (let i = 0; i < 6; i += 1) {
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
}

type Wrapper = VueWrapper;
const lignes = (w: Wrapper) => w.findAll('tr.body-tr').map((tr) => tr.text().replace(/\s+/g, ' ').trim());
// Nom de chaque ligne affichée (case « Sélectionner « … » » : le nom de l'enregistrement).
const noms = (w: Wrapper) => w.findAll('tr.body-tr .checkbox-td input').map((input) => input.attributes('aria-label'));
const badge = (w: Wrapper) => w.find('.pagination-left .toolbar-badge').text();

beforeEach(() => {
  document.body.innerHTML = '';
  searchGenericList.mockReset().mockImplementation(async (_resource: string, params: SearchParams) => page(params));
  searchAllGenericList.mockReset().mockImplementation(async () => ({ total: ROWS.length, items: ROWS }));
  searchGenericIds.mockReset().mockResolvedValue(ROWS.map(row => row.id));
  readGroup.mockReset();
});

describe('GenericList — liste servie par le serveur', () => {
  it('demande une page : projection, sans domaine ni ordre, et affiche le total du serveur', async () => {
    const w = await monter();
    const [resource, params] = searchGenericList.mock.calls[0];
    expect(resource).toBe('courses');
    expect(params).toMatchObject({ offset: 0, limit: 30, domain: [], order: null, fields: ['id', 'name', 'subject_id', 'duration_minutes', 'hours'] });
    expect(lignes(w)).toHaveLength(30);
    expect(badge(w)).toBe('30 éléments sur 95');
    // La page suivante est préchargée.
    expect(searchGenericList.mock.calls.some(([, p]) => p.offset === 30)).toBe(true);
    w.unmount();
  });

  it('trie au serveur ; une colonne que le serveur ne trie pas n\'est pas présentée comme triable', async () => {
    const w = await monter();
    const headers = w.findAll('.th-content');
    // « Heures » (calculé sans SQL) : pas de bouton de tri, pas d'entonnoir.
    expect(headers[3].find('button.th-sort-btn').exists()).toBe(false);
    expect(headers[3].find('.th-filter-btn').exists()).toBe(false);
    searchGenericList.mockClear();
    await headers[1].trigger('click');
    await settle();
    expect(searchGenericList.mock.calls[0][1]).toMatchObject({ order: 'subject_id', offset: 0 });
    await headers[1].trigger('click');
    await settle();
    expect(searchGenericList.mock.calls.at(-1)?.[1]).toMatchObject({ order: 'subject_id desc' });
    searchGenericList.mockClear();
    await headers[3].trigger('click');
    await settle();
    expect(searchGenericList).not.toHaveBeenCalled();
    w.unmount();
  });

  it('page suivante : skip/limit au serveur', async () => {
    const w = await monter();
    searchGenericList.mockClear();
    await w.find('button[aria-label="Page suivante"]').trigger('click');
    await settle();
    expect(noms(w)[0]).toContain('Cours 31');
    expect(badge(w)).toBe('30 éléments sur 95');
    w.unmount();
  });

  it('« Sélectionner les N lignes correspondantes » : la sélection porte sur le domaine, et l\'action la reçoit', async () => {
    const w = await monter();
    await w.find('thead .checkbox-th input').setValue(true);
    await settle();
    const lien = w.find('.select-all-link');
    expect(lien.text()).toContain('Sélectionner les 95 lignes correspondantes');
    await lien.trigger('click');
    await settle();
    expect(searchGenericIds).toHaveBeenCalledWith('courses', { filters: undefined, domain: [] });
    expect(w.find('.selection-badge').text()).toContain('95 sélectionné(s)');
    // Suppression groupée : toutes les lignes, chargées (page) ou non (identifiant seul).
    await w.find('.list-actions-menu button').trigger('click');
    const supprimer = Array.from(document.querySelectorAll<HTMLButtonElement>('.dropdown-menu-item'))
      .find((button) => button.textContent?.includes('Supprimer'));
    expect(supprimer?.textContent).toContain('Supprimer les 95 lignes sélectionnées');
    supprimer!.click();
    await flushPromises();
    const emitted = w.emitted('delete-many')?.[0]?.[0] as Array<Record<string, unknown>>;
    expect(emitted).toHaveLength(95);
    expect(emitted[0]).toMatchObject({ id: 1, name: 'Cours 1' });
    expect(emitted[94]).toEqual({ id: 95 });
    // La sélection est annoncée au parent (fiche groupée) : tous les identifiants.
    expect((w.emitted('selection-change')?.at(-1)?.[0] as unknown[]).length).toBe(95);
    w.unmount();
  });

  it('regroupement : groupes et sous-totaux par read_group, lignes d\'un groupe chargées au dépliage', async () => {
    readGroup.mockResolvedValue({
      length: 2,
      groups: [
        { subject_id: [1, 'Maths'], __count: 32, 'duration_minutes:sum': 1920, __domain: [['subject_id', '=', 1]] },
        { subject_id: null, __count: 3, 'duration_minutes:sum': 180, __domain: [['subject_id', '=', false]] },
      ],
    });
    const w = await monter({ listConfig: { groupBy: ['subject_id'] } });
    const [resource, params] = readGroup.mock.calls[0];
    expect(resource).toBe('courses');
    expect(params).toMatchObject({ groupby: ['subject_id'], aggregates: ['duration_minutes:sum'], offset: 0, limit: 30 });
    const groupes = w.findAll('tr.group-header-tr');
    expect(groupes.map((tr) => tr.find('.group-label-content').text().replace(/\s+/g, ''))).toEqual(['Maths(32)', 'Aucunevaleur(3)']);
    // Sous-total de la colonne agrégeable, calculé par le serveur ; aucun pour « Heures » (sans agrégat).
    expect(groupes.map((tr) => tr.findAll('.group-subtotal-td').map((td) => td.text().replace(/\D/g, '')))).toEqual([['1920', ''], ['180', '']]);
    // Total : nombre de lignes du domaine (une requête d'une ligne).
    expect(searchGenericList.mock.calls.some(([, p]) => p.limit === 1 && p.fields?.[0] === 'id')).toBe(true);
    expect(lignes(w)).toHaveLength(0);
    searchGenericList.mockClear();
    await w.findAll('.group-toggle-btn')[0].trigger('click');
    await settle();
    // Autant de lignes que la taille de page choisie (30), puis « Voir plus » pour la suite.
    const call = searchGenericList.mock.calls.find(([, p]) => p.limit === 30);
    expect(call?.[1]).toMatchObject({ domain: [['subject_id', '=', 1]], offset: 0, limit: 30 });
    expect(lignes(w).length).toBe(30);
    expect(w.find('.group-more-btn').text()).toContain('Voir plus (65 autres lignes)');
    searchGenericList.mockClear();
    await w.find('.group-more-btn').trigger('click');
    await settle();
    expect(searchGenericList.mock.calls[0][1]).toMatchObject({ domain: [['subject_id', '=', 1]], limit: 60 });
    w.unmount();
  });

  it('regroupement : la ligne demandée par l\'URL (?id=) est sélectionnée à l\'ouverture', async () => {
    readGroup.mockResolvedValue({
      length: 1,
      groups: [{ subject_id: [1, 'Maths'], __count: 32, 'duration_minutes:sum': 1920, __domain: [['subject_id', '=', 1]] }],
    });
    const w = await monter({ listConfig: { groupBy: ['subject_id'] }, initialSelectedIds: ['4'] });
    expect(w.emitted('selection-change')?.at(-1)?.[0]).toEqual([4]);
    w.unmount();
  });

  it('?id= hors de la page : sélectionné s\'il existe (vérifié au serveur), ignoré sinon — pas de sélection fantôme', async () => {
    // Le serveur ne connaît que la ligne 50 (hors de la première page) ; 999 n'existe pas.
    searchAllGenericList.mockImplementation(async () => ({ total: 1, items: [{ id: 50 }] }));
    const w = await monter({ initialSelectedIds: ['50', '999'], listConfig: { allowMultiSelect: true } });
    const [resource, params] = searchAllGenericList.mock.calls[0];
    expect(resource).toBe('courses');
    expect(params).toMatchObject({ filters: { ids: '50,999' }, fields: ['id'] });
    expect(w.emitted('selection-change')?.at(-1)?.[0]).toEqual([50]);
    w.unmount();

    searchAllGenericList.mockImplementation(async () => ({ total: 0, items: [] }));
    const v = await monter({ initialSelectedIds: ['999'] });
    expect(v.emitted('initial-selection-applied')).toBeTruthy();
    expect(v.emitted('selection-change')?.at(-1)?.[0] ?? []).toEqual([]);
    v.unmount();
  });

  it('groupes dépliés d\'office : leurs premières lignes arrivent avec les groupes (expand), sans requête par groupe', async () => {
    const groupe = (id: number, nom: string, count: number, size: number) => ({
      subject_id: [id, nom], __count: count, 'duration_minutes:sum': 60 * count, __domain: [['subject_id', '=', id]],
      __records: ROWS.filter((row) => row.subject_id === id).slice(0, size),
    });
    readGroup.mockImplementation(async (_resource: string, params: { expand?: { limit: number } }) => ({
      length: 3, groups: [groupe(1, 'Maths', 32, params.expand?.limit ?? 0), groupe(2, 'Français', 32, params.expand?.limit ?? 0), groupe(3, 'Anglais', 31, params.expand?.limit ?? 0)],
    }));
    const w = await monter({ listConfig: { groupBy: ['subject_id'], autoExpandLevel: 1, defaultOrder: 'name desc' } });
    // Une seule requête de groupes, avec les lignes : taille de page, ordre et projection de la liste.
    expect(readGroup).toHaveBeenCalledTimes(1);
    expect(readGroup.mock.calls[0][1]).toMatchObject({
      groupby: ['subject_id'], limit: 30,
      expand: { limit: 30, orderby: 'name desc', fields: ['id', 'name', 'subject_id', 'duration_minutes', 'hours'], maxGroups: 50 },
    });
    // Aucune lecture de lignes par groupe (seulement le nombre total de lignes, une ligne).
    expect(searchGenericList.mock.calls.every(([, p]) => p.limit === 1)).toBe(true);
    expect(lignes(w)).toHaveLength(90);
    expect(w.findAll('.group-more-btn').map((b) => b.text())).toEqual([
      'Voir plus (2 autres lignes)', 'Voir plus (2 autres lignes)', 'Voir plus (1 autres lignes)']);
    // Replier puis déplier un groupe : ses lignes sont déjà là.
    searchGenericList.mockClear();
    await w.findAll('.group-toggle-btn')[0].trigger('click');
    await settle();
    expect(lignes(w)).toHaveLength(60);
    await w.findAll('.group-toggle-btn')[0].trigger('click');
    await settle();
    expect(lignes(w)).toHaveLength(90);
    expect(searchGenericList).not.toHaveBeenCalled();
    // « Voir plus » : une taille de page de plus, au dépliage ordinaire.
    await w.findAll('.group-more-btn')[0].trigger('click');
    await settle();
    expect(searchGenericList.mock.calls[0][1]).toMatchObject({ domain: [['subject_id', '=', 1]], order: 'name desc', limit: 60 });
    // Taille de page changée : une nouvelle requête de groupes, avec autant de lignes par groupe.
    readGroup.mockClear();
    await w.find('.per-page-selector select').setValue('10');
    await settle();
    expect(readGroup.mock.calls.at(-1)?.[1]).toMatchObject({ limit: 10, expand: { limit: 10 } });
    w.unmount();
  });

  it('garde-fou : au-delà de autoExpandMaxGroups groupes, aucun n\'est déplié d\'office', async () => {
    readGroup.mockResolvedValue({
      length: 3,
      groups: [1, 2, 3].map((id) => ({ subject_id: [id, `M${id}`], __count: 1, __domain: [['subject_id', '=', id]] })),
    });
    const w = await monter({ listConfig: { groupBy: ['subject_id'], autoExpandLevel: 1, autoExpandMaxGroups: 2 } });
    expect(readGroup.mock.calls[0][1]).toMatchObject({ expand: { maxGroups: 2 } });
    expect(w.findAll('.group-toggle-btn').map((b) => b.attributes('aria-expanded'))).toEqual(['false', 'false', 'false']);
    expect(searchGenericList.mock.calls.every(([, p]) => p.limit === 1)).toBe(true);
    w.unmount();
  });

  it('deux niveaux : le premier sans lignes ; les sous-groupes dépliés d\'office arrivent avec leurs lignes', async () => {
    readGroup.mockImplementation(async (_resource: string, params: { groupby: string[]; domain?: unknown[] }) => (
      params.groupby[0] === 'subject_id'
        ? { length: 1, groups: [{ subject_id: [1, 'Maths'], __count: 2, __domain: [['subject_id', '=', 1]] }] }
        : { length: 1, groups: [{ duration_minutes: 60, __count: 2, __domain: [...(params.domain || []), ['duration_minutes', '=', 60]], __records: ROWS.slice(0, 2) }] }
    ));
    const w = await monter({ listConfig: { groupBy: ['subject_id', 'duration_minutes'], autoExpandLevel: 2 } });
    expect(readGroup.mock.calls[0][1].expand).toBeNull();
    expect(readGroup.mock.calls[1][1]).toMatchObject({ groupby: ['duration_minutes'], expand: { limit: 30 } });
    expect(readGroup).toHaveBeenCalledTimes(2);
    expect(lignes(w)).toHaveLength(2);
    expect(searchGenericList.mock.calls.every(([, p]) => p.limit === 1)).toBe(true);
    w.unmount();
  });

  it('filtre que le serveur refuse (400) : un message clair, et de quoi retirer les filtres', async () => {
    searchGenericList.mockImplementation(async (_resource: string, params: SearchParams) => {
      if (params.domain?.length) throw new ApiError('« hours » est calculé : il ne se filtre pas côté serveur.', { status: 400, code: 'VALIDATION_ERROR' });
      return page(params);
    });
    const w = await monter({ initialListState: { domain: [['hours', '>', 2]] } });
    const message = w.find('.list-error');
    expect(message.exists()).toBe(true);
    expect(message.text()).toContain('Ce filtre ne peut pas être appliqué');
    expect(message.text()).toContain('il ne se filtre pas côté serveur');
    expect(w.find('table').exists()).toBe(false);
    await w.find('.list-error-action').trigger('click');
    await settle();
    expect(w.find('.list-error').exists()).toBe(false);
    expect(lignes(w)).toHaveLength(30);
    w.unmount();
  });

  it('« correspond à » : proposé pour une liste servie par le serveur, envoyé tel quel', async () => {
    const tagFields = [{ key: 'name', label: 'Nom', type: 'text' }, { key: 'color', label: 'Couleur', type: 'text' }];
    const fields = [...FIELDS, { key: 'tag_ids', label: 'Étiquettes', type: 'multiselect', resource: 'tags', filterable: true }];
    const w = await monter({
      fields,
      columns: [{ key: 'name', label: 'Nom' }, { key: 'tag_ids', label: 'Étiquettes' }],
    }, { resolveResourceFields: (r: string) => (r === 'tags' ? tagFields : []) });
    await w.findAll('.th-filter-btn')[1].trigger('click');
    await flushPromises();
    const operator = document.querySelector<HTMLSelectElement>('.domain-operator-select')!;
    expect(Array.from(operator.options).map(o => o.textContent)).toContain('correspond à');
    operator.value = 'any';
    operator.dispatchEvent(new Event('change'));
    await flushPromises();
    const subField = document.querySelector<HTMLSelectElement>('.domain-any-block .domain-condition-row .domain-field-select')!;
    subField.value = 'color';
    subField.dispatchEvent(new Event('change'));
    await flushPromises();
    const subInput = document.querySelector<HTMLInputElement>('.domain-any-block input.domain-value-input')!;
    subInput.value = 'bleu';
    searchGenericList.mockClear();
    subInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await settle();
    expect(JSON.stringify(searchGenericList.mock.calls[0][1].domain)).toBe(JSON.stringify([['tag_ids', 'any', [['color', '=', 'bleu']]]]));
    w.unmount();
  });

  it('brouillons d\'une saisie directe : en tête de la page, hors domaine et hors ordre', async () => {
    const w = await monter({ draftRows: [{ id: 'new_1', name: 'Nouveau' }] });
    expect(noms(w)[0]).toContain('Nouveau');
    expect(lignes(w)).toHaveLength(31);
    w.unmount();
  });
});
