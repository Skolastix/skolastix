/**
 * Conversion du schéma en champs et colonnes des écrans génériques (audit d'architecture GEN-1),
 * sortie d'App.vue : fonctions pures, testées seules.
 */
import { describe, expect, it } from 'vitest';
import { shallowRef } from 'vue';
import { createResourceSchema, type OpenApiSpec } from '../services/resourceSchema';
import { accessAwareFormConfig, accessAwareListConfig, buildColumnsConfig, buildFormFields, configuredColumnKeys, configuredFieldKeys } from './screenFields';

const schema = createResourceSchema(shallowRef<OpenApiSpec | null>({
  components: {
    schemas: {
      rooms_CreatePayload: {
        required: ['name'],
        properties: {
          name: { type: 'string', title: 'Nom' },
          opens_at: { type: 'string', ui_type: 'time', title: 'Ouverture' },
          site_id: { anyOf: [{ type: 'integer', resource: 'sites' }, { type: 'null' }], title: 'Site' },
          notes: { type: 'string', hidden: true },
        },
      },
      rooms_ReadPayload: {
        properties: {
          id: { type: 'integer', title: 'ID' },
          name: { type: 'string', title: 'Nom' },
          capacity: { type: 'integer', title: 'Capacité' },
          external_id: { type: 'string', title: 'Identifiant externe' },
          write_user_id: { anyOf: [{ type: 'integer', resource: 'users' }, { type: 'null' }], title: 'Modifié par' },
          // Champ calculé stocké (lien) : en lecture seule, regroupable au serveur.
          grade_id: { anyOf: [{ type: 'integer', resource: 'ref_grades' }, { type: 'null' }], title: 'Niveau', readOnly: true },
          // Champ calculé sans expression SQL : jamais regroupable.
          label: { type: 'string', title: 'Libellé', readOnly: true, groupable: false },
        },
      },
    },
  },
}));

describe('champs et colonnes tirés du schéma', () => {
  it('colonnes : sans les champs techniques, sauf ceux que la vue nomme', () => {
    expect(buildColumnsConfig(schema, 'rooms', []).map((c) => c.key)).toEqual(['name', 'capacity', 'grade_id', 'label']);
    expect(buildColumnsConfig(schema, 'rooms', [], new Set(['id'])).map((c) => c.key)).toEqual(['id', 'name', 'capacity', 'grade_id', 'label']);
    expect(buildColumnsConfig(schema, 'rooms', []).find((c) => c.key === 'capacity')?.width).toBe(100);
  });

  it('champs : requis, relation sans options, heures fournies, champs d\'audit en lecture seule', () => {
    const fields = buildFormFields(schema, 'rooms', new Set(), [{ value: '08:00', label: '8h' }]);
    expect(fields.map((f) => f.key)).toEqual(['name', 'opens_at', 'site_id', 'write_user_id', 'grade_id']);
    expect(fields[0]).toMatchObject({ required: true, type: 'text' });
    expect(fields.find((f) => f.key === 'site_id')).toMatchObject({ resource: 'sites', options: undefined });
    expect(fields.find((f) => f.key === 'write_user_id')).toMatchObject({ technical: true, readOnly: true, resource: 'users' });
    // Champ calculé stocké : proposé au regroupement, hors d'une fiche générée (2026-12-31).
    expect(fields.find((f) => f.key === 'grade_id')).toMatchObject({ technical: true, readOnly: true, groupable: true, resource: 'ref_grades' });
    // `external_id` n'entre que nommé par la vue.
    expect(buildFormFields(schema, 'rooms', new Set(['external_id'])).some((f) => f.key === 'external_id')).toBe(true);
  });

  it('clés demandées par les panneaux, droits fusionnés dans la configuration', () => {
    const panels = [
      { listConfig: { columns: { id: {}, name: {} } } },
      { formConfig: { fields: [{ key: 'name' }, { type: 'group' as const, children: ['external_id'] }] } },
    ];
    expect([...configuredColumnKeys(panels)]).toEqual(['id', 'name']);
    expect([...configuredFieldKeys(panels)]).toEqual(['name', 'external_id']);
    expect(accessAwareListConfig({ listConfig: { editableInline: true }, access: { readOnly: true } })).toMatchObject({ editableInline: false, disableAdd: true });
    expect(accessAwareFormConfig({ formConfig: { editableForm: true } })).toEqual({ editableForm: true });
  });
});
