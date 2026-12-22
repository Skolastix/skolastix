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
