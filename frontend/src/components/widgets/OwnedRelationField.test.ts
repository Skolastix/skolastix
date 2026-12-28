/**
 * Relation possédée (OwnedRelationField.vue) : affichage en liste.
 *
 * Avec `widgetParams.columns`, le champ affiche ses lignes sous forme de tableau (une ligne par
 * enregistrement lié, colonnes choisies, libellés des clés étrangères résolus) au lieu des tags.
 * L'édition ne change pas : cliquer une ligne ouvre la popin d'édition, seul chemin pour ajouter,
 * modifier ou supprimer — retirer une ligne d'une relation possédée supprime l'enregistrement, il
 * n'y a donc volontairement pas de bouton « retirer » dans le tableau.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import OwnedRelationField from './OwnedRelationField.vue';
import GenericForm from '../GenericForm.vue';
import { getWidgetForContext } from './registry';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../../services/api', () => ({
  fetchAllGenericItems: vi.fn(async (resource: string) => (
    resource === 'mefs'
      ? { items: [{ id: 3, display_name: '6EME GENERALE' }] }
      : { items: [] }
  )),
}));

const COLUMNS = [
  { key: 'last_name', label: 'Nom' },
  { key: 'mef_id', label: 'MEF', resource: 'mefs' },
];

async function monter(props: any = {}) {
  const w = mount(OwnedRelationField, {
    props: {
      // Lignes déjà « riches » (dicts) : le widget ne refait pas de requête pour les charger.
      modelValue: [{ id: 1, last_name: 'Bernard', mef_id: 3 }, { last_name: 'Nouvel', mef_id: 3 }],
      field: { resource: 'students', parentField: 'division_id', label: 'Élèves' },
      parentRecord: { id: 9 },
      widgetParams: { columns: COLUMNS },
      ...props,
    },
    global: { stubs: { GenericListModal: true } },
  });
  await flushPromises();
  return w;
}

describe('OwnedRelationField — affichage en liste', () => {
  it('affiche un tableau avec les colonnes demandées et les libellés résolus', async () => {
    const w = await monter();
    expect(w.findAll('th').map(th => th.text())).toEqual(['Nom', 'MEF']);
    const lignes = w.findAll('tbody tr');
    expect(lignes).toHaveLength(2);
    expect(lignes[0].findAll('td').map(td => td.text())).toEqual(['Bernard', '6EME GENERALE']);
    expect(w.find('.owned-relation-tags').exists()).toBe(false);
  });

  it('distingue une ligne pas encore enregistrée', async () => {
    const w = await monter();
    expect(w.findAll('tbody tr')[1].classes()).toContain('owned-relation-row-new');
  });

  it("ouvre la popin d'édition au clic sur une ligne", async () => {
    const w = await monter();
    expect(w.findComponent({ name: 'GenericListModal' }).exists()).toBe(false);
    await w.findAll('tbody tr')[0].trigger('click');
    expect(w.findComponent({ name: 'GenericListModal' }).exists()).toBe(true);
  });

  it('garde les tags sans colonnes configurées', async () => {
    const w = await monter({ widgetParams: undefined });
    expect(w.find('table').exists()).toBe(false);
    expect(w.find('.owned-relation-tags').exists()).toBe(true);
  });
});

describe('OwnedRelationField — colonne de durée', () => {
  it('affiche une durée en minutes au format heures', async () => {
    const w = mount(OwnedRelationField, {
      props: {
        modelValue: [{ id: 1, total_weekly_duration_minutes: 270 }],
        field: { resource: 'mef_services', parentField: 'subject_id', label: 'Services MEF' },
        parentRecord: { id: 2 },
        widgetParams: { columns: [{ key: 'total_weekly_duration_minutes', label: 'Durée', type: 'duration' }] },
      },
      global: { stubs: { GenericListModal: true } },
    });
    await flushPromises();
    expect(w.find('tbody td').text()).toBe('4h30');
  });
});

describe('OwnedRelationField — tableau en lecture au clavier', () => {
  it("ouvre la popin d'édition par Entrée ou Espace sur une ligne focalisable", async () => {
    const w = await monter();
    const ligne = w.findAll('tbody tr')[0];
    expect(ligne.attributes('tabindex')).toBe('0');
    await ligne.trigger('keydown', { key: 'Enter' });
    expect(w.findComponent({ name: 'GenericListModal' }).exists()).toBe(true);
  });

  it('ouvre aussi la popin par Espace', async () => {
    const w = await monter();
    await w.findAll('tbody tr')[0].trigger('keydown', { key: ' ' });
    expect(w.findComponent({ name: 'GenericListModal' }).exists()).toBe(true);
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

  async function monterListe(props: any = {}) {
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
        provide: { openApiSpec: SPEC, fkOptionsCache: { value: {} } },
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
    const params = w.findComponent({ name: 'ListPreviewField' }).props('widgetParams');
    expect(params.columns.map((c: any) => c.key)).toEqual(['last_name', 'is_boarder']);
    expect(params.columns[1].type).toBe('boolean');
    expect(params.listConfig.editableInline).toBe(true);
    expect(params.listConfig.allowMultiSelect).toBe(false);
  });

  it('respecte widgetParams.columns (ordre, libellés) et laisse en lecture une colonne calculée', async () => {
    const w = await monterListe({
      widgetParams: { columns: [{ key: 'age', label: 'Âge' }, { key: 'last_name', label: 'Élève' }] },
    });
    const cols = w.findComponent({ name: 'ListPreviewField' }).props('widgetParams').columns;
    expect(cols.map((c: any) => [c.key, c.label])).toEqual([['age', 'Âge'], ['last_name', 'Élève']]);
    expect(cols[0].readOnly).toBe(true);
    expect(cols[1].required).toBe(true);
  });

  it('masque au départ une colonne optional « hide », sans la retirer du choix des colonnes', async () => {
    const w = await monterListe({
      widgetParams: { columns: [{ key: 'last_name' }, { key: 'is_boarder', optional: 'hide' }] },
    });
    const params = w.findComponent({ name: 'ListPreviewField' }).props('widgetParams');
    expect(params.columns.map((c: any) => [c.key, c.visible])).toEqual([['last_name', true], ['is_boarder', false]]);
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
    const emis = w.emitted('update:modelValue')!;
    const derniere = emis[emis.length - 1][0] as any[];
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
    const champ: any = {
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

  it("ne s'applique pas en cellule de liste", () => {
    expect(getWidgetForContext('one2many', 'list')).toBeNull();
    expect(getWidgetForContext('one2many_tags', 'list')).toBeNull();
    expect(getWidgetForContext('one2many', 'form')).not.toBeNull();
  });
});
