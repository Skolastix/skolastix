/**
 * Relation possédée (OwnedRelationField.vue), rendu étiquettes + crayon (`one2many_tags`).
 *
 * `widgetParams.columns` (une seule syntaxe, utils/relationColumns.ts) décrit les colonnes de la
 * fenêtre de liste ouverte par le crayon : elles deviennent son listConfig.columns. Le tableau en
 * lecture qu'affichaient autrefois ces colonnes à la place des étiquettes est remplacé par le widget
 * one2many en lecture seule (liste intégrée).
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import OwnedRelationField from './OwnedRelationField.vue';
import GenericForm from '../GenericForm.vue';
import { getWidgetForContext } from './registry';
import { createPinia, setActivePinia } from 'pinia';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../../services/resourceSchema';
import type { GenericRow } from '../../services/api';
import type { FieldDef, ListConfig } from '../../types/ui';

// Réglages reçus par la liste intégrée (bouchon : ses props sont lues telles quelles).
type PreviewColumn = FieldDef & { visible?: boolean; relationParent?: { id: number } };
interface PreviewParams { columns: PreviewColumn[]; listConfig: ListConfig }

const fetchGenericList = vi.fn(async (_r: string, _s: number, _l: number, _school: unknown, filters: { ids: string }) => ({
  total: 0, items: String(filters.ids).split(',').map((id) => ({ id: Number(id), display_name: `Salle requise ${id}` })),
}));
vi.mock('../../services/api', () => ({
  fetchAllGenericItems: vi.fn(async () => ({ items: [] })),
  fetchGenericList: (...args: Parameters<typeof fetchGenericList>) => fetchGenericList(...args),
}));

async function monter(props: Partial<InstanceType<typeof OwnedRelationField>['$props']> = {}) {
  const w = mount(OwnedRelationField, {
    props: {
      // Lignes déjà « riches » (dicts) : le widget ne refait pas de requête pour les charger.
      modelValue: [{ id: 1, last_name: 'Bernard', mef_id: 3 }, { last_name: 'Nouvel', mef_id: 3 }],
      field: { resource: 'students', parentField: 'division_id', label: 'Élèves' },
      parentRecord: { id: 9 },
      widgetParams: undefined,
      ...props,
    },
    global: { stubs: { GenericListModal: true } },
  });
  await flushPromises();
  return w;
}

describe('OwnedRelationField — étiquettes et fenêtre de liste', () => {
  it('affiche des étiquettes, même avec des colonnes déclarées', async () => {
    const w = await monter({ widgetParams: { columns: [{ key: 'last_name' }] } });
    expect(w.find('table').exists()).toBe(false);
    expect(w.find('.owned-relation-tags').exists()).toBe(true);
  });

  it('passe les colonnes déclarées à la fenêtre de liste, dans leur ordre', async () => {
    const w = await monter({ widgetParams: { columns: [
      { key: 'mef_id', label: 'MEF' }, { key: 'last_name' }, { key: 'age', optional: 'hide' },
    ] } });
    await w.find('button.btn-edit-related').trigger('click');
    const config = w.findComponent({ name: 'GenericListModal' }).props('listConfig');
    expect(Object.keys(config.columns)).toEqual(['mef_id', 'last_name', 'age']);
    expect(config.columns.mef_id).toEqual({ visibleByDefault: true, label: 'MEF' });
    expect(config.columns.age.visibleByDefault).toBe(false);
  });

  it('passe aussi les options de sous-liste à la fenêtre (texte d\'ajout, droits conditionnels)', async () => {
    const w = await monter({ widgetParams: { createText: 'Ajouter un élève', edit: false } });
    await w.find('button.btn-edit-related').trigger('click');
    expect(w.findComponent({ name: 'GenericListModal' }).props('listConfig')).toEqual({
      addLabel: 'Ajouter un élève', editableInline: false, disableEditModal: true,
    });
  });

  it('garde le listConfig déclaré sans colonnes', async () => {
    const w = await monter({ widgetParams: { listConfig: { disableAdd: true } } });
    await w.find('button.btn-edit-related').trigger('click');
    expect(w.findComponent({ name: 'GenericListModal' }).props('listConfig')).toEqual({ disableAdd: true });
  });
});

describe('OwnedRelationField — étiquettes glissables (dragType, dragField)', () => {
  // Les besoins de salle d'un cours dans la fiche T : la valeur glissée est la salle de la ligne,
  // pas l'id de la ligne possédée.
  const besoins = {
    modelValue: [11, 12],
    liveSync: true,
    field: { resource: 'course_classroom_requirements', parentField: 'course_id', label: 'Salles', options: [
      { value: 11, label: 'Salle 104', classroom_id: 4 },
      { value: 12, label: 'Labos ×2', classroom_id: 7 },
    ] },
  };
  const glisser = () => {
    const data: Record<string, string> = {};
    return { data, dataTransfer: { setData: (type: string, value: string) => { data[type] = value; }, effectAllowed: '' } };
  };

  it('pose « type:valeur du champ » sur un glisser, en copie', async () => {
    const w = await monter({ ...besoins, dragType: 'classroom', dragField: 'classroom_id' });
    const tags = w.findAll('.tag-badge');
    expect(tags.map(t => t.attributes('draggable'))).toEqual(['true', 'true']);
    const event = glisser();
    await tags[1].trigger('dragstart', { dataTransfer: event.dataTransfer });
    expect(event.data).toEqual({ 'application/x-skolastix-resource': 'classroom:7' });
    expect(event.dataTransfer.effectAllowed).toBe('copy');
  });

  it('ne rend rien glissable sans dragType', async () => {
    const w = await monter(besoins);
    expect(w.findAll('.tag-badge').every(t => t.attributes('draggable') === undefined)).toBe(true);
  });

  it('ne rend pas glissable une ligne nouvelle (pas encore de valeur)', async () => {
    const w = await monter({ dragType: 'student', dragField: 'id' });
    expect(w.findAll('.tag-badge').map(t => t.attributes('draggable'))).toEqual(['true', undefined]);
  });
});

describe('OwnedRelationField — bouton crayon / œil', () => {
  it('est un vrai bouton nommé par aria-label, « Modifier » ou « Consulter »', async () => {
    const w = await monter({ widgetParams: undefined });
    const bouton = w.find('button.btn-edit-related');
    expect(bouton.attributes('type')).toBe('button');
    expect(bouton.attributes('aria-label')).toBe('Modifier');
    const lecture = await monter({ widgetParams: undefined, disabled: true });
    expect(lecture.find('button.btn-edit-related').attributes('aria-label')).toBe('Consulter');
  });
});

/**
 * Widget « one2many » (prop `embedded`, posée par widgets/registry.ts) : la liste éditable est
 * intégrée à la fiche, par le widget list_preview, en brouillon — mêmes lignes en mémoire et même remontée
 * `update:modelValue` que la popin. Les colonnes viennent du schéma de la ressource enfant.
 */
describe('OwnedRelationField — widget « one2many » (liste éditable dans la fiche)', () => {
  const SPEC = {
    value: {
      components: {
        schemas: {
          students_CreatePayload: {
            required: ['last_name'],
            properties: {
              last_name: { type: 'string', title: 'Nom' },
              is_boarder: { type: 'boolean', title: 'Interne', default: false },
              division_id: { type: 'integer', title: 'Classe', resource: 'divisions' },
              display_name: { type: 'string' },
            },
          },
        },
      },
    },
  };

  async function monterListe(props: Partial<InstanceType<typeof OwnedRelationField>['$props']> = {}) {
    const w = mount(OwnedRelationField, {
      props: {
        modelValue: [{ id: 1, last_name: 'Bernard', is_boarder: true }],
        field: { resource: 'students', parentField: 'division_id', label: 'Élèves' },
        parentRecord: { id: 9 },
        embedded: true,
        ...props,
      },
      global: {
        stubs: { GenericListModal: true, ListPreviewField: true },
        provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(SPEC as never) },
      },
    });
    await flushPromises();
    return w;
  }

  it('affiche la liste intégrée à la place des étiquettes et sans bouton de fenêtre', async () => {
    const w = await monterListe();
    const liste = w.findComponent({ name: 'ListPreviewField' });
    expect(liste.exists()).toBe(true);
    expect(liste.props('modelValue')).toEqual([{ id: 1, last_name: 'Bernard', is_boarder: true }]);
    expect(w.find('.owned-relation-tags').exists()).toBe(false);
    expect(w.find('button.btn-edit-related').exists()).toBe(false);
  });

  it('tire les colonnes du schéma enfant, sans la clé parent ni display_name', async () => {
    const w = await monterListe();
    const params: PreviewParams = w.findComponent({ name: 'ListPreviewField' }).props('widgetParams');
    expect(params.columns.map((c) => c.key)).toEqual(['last_name', 'is_boarder']);
    expect(params.columns[1].type).toBe('boolean');
    expect(params.listConfig.editableInline).toBe(true);
    expect(params.listConfig.allowMultiSelect).toBe(false);
  });

  it('respecte widgetParams.columns (ordre, libellés) et laisse en lecture une colonne calculée', async () => {
    const w = await monterListe({
      widgetParams: { columns: [{ key: 'age', label: 'Âge' }, { key: 'last_name', label: 'Élève' }] },
    });
    const cols: PreviewColumn[] = w.findComponent({ name: 'ListPreviewField' }).props('widgetParams').columns;
    expect(cols.map((c) => [c.key, c.label])).toEqual([['age', 'Âge'], ['last_name', 'Élève']]);
    expect(cols[0].readOnly).toBe(true);
    expect(cols[1].required).toBe(true);
  });

  it('poignée (widget handle) : colonne en tête, sans tri, lignes rangées par rang', async () => {
    const w = await monterListe({
      modelValue: [{ id: 1, last_name: 'B', age: 2 }, { id: 2, last_name: 'A', age: 1 }],
      widgetParams: { columns: [{ key: 'age', label: 'Rang', widget: 'handle' }, { key: 'last_name' }] },
    });
    const liste = w.findComponent({ name: 'ListPreviewField' });
    const cols: PreviewColumn[] = liste.props('widgetParams').columns;
    expect(cols.map((c) => [c.key, c.label, c.sortable])).toEqual([['age', 'Rang', false], ['last_name', 'Nom', false]]);
    expect(liste.props('modelValue').map((r: GenericRow) => r.id)).toEqual([2, 1]);
  });

  it('poignée : une ligne ajoutée prend le rang suivant', async () => {
    const w = await monterListe({
      modelValue: [{ id: 1, last_name: 'B', age: 1 }, { id: 2, last_name: 'A', age: 2 }],
      widgetParams: { columns: [{ key: 'age', widget: 'handle' }, { key: 'last_name' }] },
    });
    const liste = w.findComponent({ name: 'ListPreviewField' });
    liste.vm.$emit('update:modelValue', [...liste.props('modelValue'), { id: 3, last_name: 'C', age: null }]);
    await flushPromises();
    const emitted = w.emitted<[GenericRow[]]>('update:modelValue')!.at(-1)![0];
    expect(emitted.map((r) => [r.last_name, r.age])).toEqual([['B', 1], ['A', 2], ['C', 3]]);
  });

  it('masque au départ une colonne optional « hide », sans la retirer du choix des colonnes', async () => {
    const w = await monterListe({
      widgetParams: { columns: [{ key: 'last_name' }, { key: 'is_boarder', optional: 'hide' }] },
    });
    const params: PreviewParams = w.findComponent({ name: 'ListPreviewField' }).props('widgetParams');
    expect(params.columns.map((c) => [c.key, c.visible])).toEqual([['last_name', true], ['is_boarder', false]]);
    expect(params.columns[1]).not.toHaveProperty('optional');
    expect(params.listConfig.showGroupByWidget).toBe(false);
    expect(params.listConfig.showFilterWidget).toBe(false);
  });

  it('remonte une ligne ajoutée avec un id provisoire « new_… » et les valeurs par défaut', async () => {
    const w = await monterListe();
    const liste = w.findComponent({ name: 'ListPreviewField' });
    // ListPreviewField numérote une ligne ajoutée en continuant les ids numériques (ici 2), qu'un
    // enregistrement réel pourrait porter : le widget doit la convertir en ligne à créer.
    liste.vm.$emit('update:modelValue', [
      { id: 1, last_name: 'Bernard', is_boarder: true },
      { id: 2, last_name: null, is_boarder: null },
    ]);
    await flushPromises();
    const emis = w.emitted<[GenericRow[]]>('update:modelValue')!;
    const derniere = emis[emis.length - 1][0];
    expect(derniere[0]).toEqual({ id: 1, last_name: 'Bernard', is_boarder: true });
    expect(String(derniere[1].id)).toMatch(/^new_/);
    expect(derniere[1].is_boarder).toBe(false);
  });

  it('remonte une modification et une suppression telles quelles', async () => {
    const w = await monterListe({
      modelValue: [{ id: 1, last_name: 'Bernard' }, { id: 4, last_name: 'Martin' }],
    });
    const liste = w.findComponent({ name: 'ListPreviewField' });
    liste.vm.$emit('update:modelValue', [{ id: 4, last_name: 'Martin-Durand' }]);
    await flushPromises();
    const emis = w.emitted('update:modelValue')!;
    expect(emis[emis.length - 1][0]).toEqual([{ id: 4, last_name: 'Martin-Durand' }]);
  });

  it("applique les options de sous-liste d'Odoo à la liste intégrée", async () => {
    const w = await monterListe({
      parentRecord: { id: 9, closed: true },
      modelValue: [{ id: 1, last_name: 'Bernard' }, { id: 2, last_name: 'Martin' }],
      widgetParams: {
        createText: 'Ajouter un élève',
        create: [['closed', '=', false]],
        delete: false,
        edit: [['closed', '=', true]],
        decorations: { muted: [['parent.closed', '=', true]] },
        defaultOrder: 'last_name desc',
        columns: [{ key: 'last_name' }, { key: 'is_boarder', aggregator: 'avg' }],
      },
    });
    const liste = w.findComponent({ name: 'ListPreviewField' });
    const { listConfig, columns }: PreviewParams = liste.props('widgetParams');
    expect(listConfig).toMatchObject({
      addLabel: 'Ajouter un élève', disableAdd: true, disableDelete: true,
      decorations: { muted: [['parent.closed', '=', true]] }, decorationParent: { id: 9, closed: true }, showColumnTotals: true,
    });
    expect(listConfig.editableInline).toBe(true);
    // L'ordre est appliqué au chargement du brouillon, pas à chaque ajout.
    expect(listConfig.defaultOrder).toBeUndefined();
    expect(liste.props('modelValue').map((r: GenericRow) => r.last_name)).toEqual(['Martin', 'Bernard']);
    // Chaque colonne connaît la fiche (`parent` du domaine d'une cellule) ; sans agrégat, pas de total.
    expect(columns.every((c) => c.relationParent?.id === 9)).toBe(true);
    expect(columns.find((c) => c.key === 'last_name')!.hideTotal).toBe(true);
  });

  it('préremplit une ligne ajoutée avec le contexte (default_…) évalué sur la fiche', async () => {
    const w = await monterListe({
      parentRecord: { id: 9, last_name: 'Bernard' },
      widgetParams: { context: { default_last_name: { expr: 'model.last_name' } } },
    });
    const liste = w.findComponent({ name: 'ListPreviewField' });
    liste.vm.$emit('update:modelValue', [...liste.props('modelValue'), { id: 2, last_name: null, is_boarder: null }]);
    await flushPromises();
    const emis = w.emitted<[GenericRow[]]>('update:modelValue')!;
    expect(emis[emis.length - 1][0][1].last_name).toBe('Bernard');
  });

  it('transmet la lecture seule à la liste intégrée', async () => {
    const w = await monterListe({ disabled: true });
    expect(w.findComponent({ name: 'ListPreviewField' }).props('disabled')).toBe(true);
  });

  it('garde les étiquettes en cellule de liste (liveSync)', async () => {
    const w = await monterListe({ liveSync: true, modelValue: [1] });
    expect(w.findComponent({ name: 'ListPreviewField' }).exists()).toBe(false);
    expect(w.find('.owned-relation-tags').exists()).toBe(true);
  });
});

/**
 * Défaut d'une relation possédée dans une fiche : la liste intégrée (comme le one2many d'Odoo),
 * avec ou sans `widget: "one2many"` ; les étiquettes se demandent par `widget: "one2many_tags"` ;
 * en cellule de liste, aucun des deux widgets ne s'applique (les étiquettes restent).
 */
describe('Widgets « one2many » et « one2many_tags » du registre', () => {
  function monterFiche(widget?: string) {
    setActivePinia(createPinia());
    const champ: FieldDef = {
      key: 'line_ids', label: 'Lignes', type: 'multiselect',
      resource: 'teacher_aras', parentField: 'teacher_id', ...(widget ? { widget } : {}),
    };
    return mount(GenericForm, {
      props: { title: 'Fiche', fields: [champ], modelValue: { id: 1, line_ids: [] }, inline: true },
      global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true, ListPreviewField: true, GenericListModal: true } },
    });
  }

  it('affiche la relation possédée en liste intégrée', async () => {
    const w = monterFiche('one2many');
    await flushPromises();
    const champ = w.findComponent(OwnedRelationField);
    expect(champ.exists()).toBe(true);
    expect(champ.props('embedded')).toBe(true);
    expect(w.findComponent({ name: 'ListPreviewField' }).exists()).toBe(true);
  });

  it('affiche aussi la liste intégrée sans widget déclaré (défaut)', async () => {
    const w = monterFiche();
    await flushPromises();
    expect(w.findComponent(OwnedRelationField).props('embedded')).toBe(true);
  });

  it('garde les étiquettes avec one2many_tags', async () => {
    const w = monterFiche('one2many_tags');
    await flushPromises();
    const champ = w.findComponent(OwnedRelationField);
    expect(champ.props('embedded')).toBe(false);
    expect(w.find('.owned-relation-tags').exists()).toBe(true);
  });

  it('en cellule de liste, seul one2many_tags s\'applique (le défaut)', () => {
    expect(getWidgetForContext('one2many', 'list')).toBeNull();
    expect(getWidgetForContext('one2many_tags', 'list')).not.toBeNull();
    expect(getWidgetForContext('one2many', 'form')).not.toBeNull();
  });
});

describe('OwnedRelationField — nom des étiquettes (audit FRONT-1)', () => {
  it('sans options ni nom dans la fiche : lu par identifiant, en une requête ; le nom de la fiche prime', async () => {
    fetchGenericList.mockClear();
    const w = mount(OwnedRelationField, {
      props: {
        modelValue: [11, 12],
        liveSync: true,
        field: { key: 'classroom_requirement_ids', resource: 'course_classroom_requirements', parentField: 'course_id' },
        parentRecord: { id: 9, relation_names: { classroom_requirement_ids: [[12, 'Salle 101']] } },
      },
      global: { stubs: { GenericListModal: true } },
    });
    await flushPromises();
    await new Promise(resolve => setTimeout(resolve, 0));
    await flushPromises();
    expect(fetchGenericList).toHaveBeenCalledTimes(1);
    expect(fetchGenericList.mock.calls[0][4]).toEqual({ ids: '11', fields: 'display_name' });
    expect(w.findAll('.owned-relation-tags .tag-badge, .owned-relation-tags span').map(t => t.text()).join('|')).toContain('Salle requise 11');
    expect(w.text()).toContain('Salle 101');
  });
});
