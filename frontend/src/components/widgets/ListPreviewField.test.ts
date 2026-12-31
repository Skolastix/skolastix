/**
 * Aperçu de liste (ListPreviewField.vue) en lecture seule : `disabled` coupe toute interaction —
 * sélection multiple, ajout, suppression et édition dans les cellules (audit § 3.5) —, quel que
 * soit le listConfig déclaré par l'appelant.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import ListPreviewField from './ListPreviewField.vue';

const LIGNES = [{ id: 1, name: 'A' }, { id: 2, name: 'B' }];
const PARAMS = {
  columns: [{ key: 'name', label: 'Nom' }],
  listConfig: { editableInline: true, allowMultiSelect: true, disableAdd: false, disableDelete: false },
};

function monter(props: Partial<InstanceType<typeof ListPreviewField>['$props']> = {}) {
  return mount(ListPreviewField, {
    props: { modelValue: LIGNES, widgetParams: PARAMS, ...props },
    global: { stubs: { GenericList: true } },
  });
}

describe('ListPreviewField — lecture seule', () => {
  it('force le listConfig en lecture seule quand disabled', () => {
    const config = monter({ disabled: true }).findComponent({ name: 'GenericList' }).props('listConfig');
    expect(config).toMatchObject({
      allowMultiSelect: false,
      editableInline: false,
      disableAdd: true,
      disableDelete: true,
    });
  });

  it('laisse passer le listConfig de l’appelant hors lecture seule', () => {
    const config = monter().findComponent({ name: 'GenericList' }).props('listConfig');
    expect(config).toMatchObject({
      allowMultiSelect: true,
      editableInline: true,
      disableAdd: false,
      disableDelete: false,
    });
  });

  it('ignore tout ajout, suppression, édition ou sélection en lecture seule', () => {
    const w = monter({ disabled: true });
    const liste = w.findComponent({ name: 'GenericList' });
    liste.vm.$emit('add');
    liste.vm.$emit('delete', LIGNES[0]);
    liste.vm.$emit('update-item', { id: 1, name: 'Z' });
    liste.vm.$emit('selection-change', [1]);
    expect(w.emitted('update:modelValue')).toBeUndefined();
  });

  it('ajoute et supprime des lignes hors lecture seule', () => {
    const w = monter();
    const liste = w.findComponent({ name: 'GenericList' });
    liste.vm.$emit('add');
    liste.vm.$emit('delete', LIGNES[0]);
    const emis = w.emitted('update:modelValue')!;
    expect(emis[0][0]).toEqual([...LIGNES, { id: 3, name: null }]);
    expect(emis[1][0]).toEqual([LIGNES[1]]);
  });
});

describe('ListPreviewField — fiche transmise aux colonnes', () => {
  it('pose la fiche qui contient la liste sur chaque colonne (le `parent` des domaines)', () => {
    const fiche = { id: 9, group_ids: [4, 5] };
    const columns = monter({ parentRecord: fiche }).findComponent({ name: 'GenericList' }).props('columns') as Array<Record<string, unknown>>;
    expect(columns[0].relationParent).toEqual(fiche);
  });
});
