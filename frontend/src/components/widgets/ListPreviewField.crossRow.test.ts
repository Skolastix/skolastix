/**
 * Cohérence entre lignes d'un aperçu de liste (ListPreviewField.vue, `crossRowExclusiveColumn`),
 * telle que l'assistant « Décomposer le cours » la déclare sur la colonne des classes
 * (`division_targets`, entrées `{ id, mode }`) : une classe ne porte qu'un mode dans tout le
 * tableau, et un dédoublement est limité à deux lignes.
 *
 * Régression corrigée : une classe ajoutée arrive avec le premier mode (« Partie de classe ») ;
 * elle évinçait la même classe des autres lignes, si bien qu'un dédoublement sur deux lignes était
 * impossible à saisir. Elle prend désormais le mode qu'elle porte déjà ailleurs.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import ListPreviewField from './ListPreviewField.vue';

const PARAMS = {
  columns: [{ key: 'division_targets', label: 'Classes' }],
  listConfig: { editableInline: true },
  crossRowExclusiveColumn: 'division_targets',
  crossRowMaxRowsByMode: { HALF_GENDER: 2, HALF_ALPHA: 2 },
};

type Ligne = { id: number; division_targets: { id: number; mode: string }[] };

function monter(lignes: Ligne[]) {
  return mount(ListPreviewField, {
    props: { modelValue: lignes, widgetParams: PARAMS },
    global: { stubs: { GenericList: true } },
  });
}

function editer(lignes: Ligne[], ligneModifiee: Ligne): Ligne[] {
  const w = monter(lignes);
  w.findComponent({ name: 'GenericList' }).vm.$emit('update-item', ligneModifiee);
  const emis = w.emitted('update:modelValue')!;
  return emis[emis.length - 1][0] as Ligne[];
}

describe('ListPreviewField — cohérence des modes entre lignes', () => {
  it('une classe ajoutée prend le mode qu’elle porte déjà sur une autre ligne', () => {
    const lignes = [
      { id: 1, division_targets: [{ id: 7, mode: 'HALF_GENDER' }] },
      { id: 2, division_targets: [] },
    ];
    const resultat = editer(lignes, { id: 2, division_targets: [{ id: 7, mode: 'CLASS_PART' }] });
    expect(resultat[0].division_targets).toEqual([{ id: 7, mode: 'HALF_GENDER' }]);
    expect(resultat[1].division_targets).toEqual([{ id: 7, mode: 'HALF_GENDER' }]);
  });

  it('vaut aussi pour la classe entière', () => {
    const lignes = [
      { id: 1, division_targets: [{ id: 7, mode: 'WHOLE_CLASS' }] },
      { id: 2, division_targets: [] },
    ];
    const resultat = editer(lignes, { id: 2, division_targets: [{ id: 7, mode: 'CLASS_PART' }] });
    expect(resultat.map((l) => l.division_targets)).toEqual([
      [{ id: 7, mode: 'WHOLE_CLASS' }],
      [{ id: 7, mode: 'WHOLE_CLASS' }],
    ]);
  });

  it('changer le mode d’une classe déjà présente aligne toujours les autres lignes', () => {
    const lignes = [
      { id: 1, division_targets: [{ id: 7, mode: 'CLASS_PART' }] },
      { id: 2, division_targets: [{ id: 7, mode: 'CLASS_PART' }] },
    ];
    const resultat = editer(lignes, { id: 2, division_targets: [{ id: 7, mode: 'HALF_ALPHA' }] });
    expect(resultat[0].division_targets).toEqual([]);
    expect(resultat[1].division_targets).toEqual([{ id: 7, mode: 'HALF_ALPHA' }]);
  });

  it('une classe absente des autres lignes garde le mode choisi', () => {
    const lignes = [
      { id: 1, division_targets: [{ id: 7, mode: 'HALF_GENDER' }] },
      { id: 2, division_targets: [] },
    ];
    const resultat = editer(lignes, { id: 2, division_targets: [{ id: 8, mode: 'CLASS_PART' }] });
    expect(resultat[1].division_targets).toEqual([{ id: 8, mode: 'CLASS_PART' }]);
    expect(resultat[0].division_targets).toEqual([{ id: 7, mode: 'HALF_GENDER' }]);
  });

  it('le dédoublement reste limité à deux lignes', () => {
    const lignes = [
      { id: 1, division_targets: [{ id: 7, mode: 'HALF_GENDER' }] },
      { id: 2, division_targets: [{ id: 7, mode: 'HALF_GENDER' }] },
      { id: 3, division_targets: [] },
    ];
    const resultat = editer(lignes, { id: 3, division_targets: [{ id: 7, mode: 'CLASS_PART' }] });
    const lignesEnDedoublement = resultat.filter((l) => l.division_targets.some((e) => e.id === 7));
    expect(lignesEnDedoublement).toHaveLength(2);
    expect(resultat[2].division_targets).toEqual([{ id: 7, mode: 'HALF_GENDER' }]);
  });
});
