/**
 * Autocomplétion commune des relations (architecture.md § 31.E, audit § 3.1) : recherche sans
 * accents, valeurs exclues, 8 résultats ; règle de la création rapide.
 */
import { describe, it, expect } from 'vitest';
import { MAX_RESULTS, filterRelationOptions, quickCreateFieldOf } from './useRelationAutocomplete';

const OPTIONS = [
  { value: 1, label: 'Élève Dupont' },
  { value: 2, label: 'eleve Martin' },
  { value: 3, label: 'Professeur Durand' },
  ...Array.from({ length: 20 }, (_, i) => ({ value: 100 + i, label: `Groupe ${i}` })),
];

describe('filterRelationOptions', () => {
  it('ignore la casse et les accents', () => {
    expect(filterRelationOptions(OPTIONS, 'ELEVE').items.map(o => o.value)).toEqual([1, 2]);
    expect(filterRelationOptions(OPTIONS, 'élè').items.map(o => o.value)).toEqual([1, 2]);
  });

  it('exclut les valeurs déjà choisies et limite le nombre de résultats', () => {
    expect(filterRelationOptions(OPTIONS, 'eleve', new Set(['1'])).items.map(o => o.value)).toEqual([2]);
    const limited = filterRelationOptions(OPTIONS, 'groupe', new Set(), MAX_RESULTS);
    expect(limited.items).toHaveLength(8);
    expect(limited.total).toBe(20);
  });
});

describe('quickCreateFieldOf', () => {
  const spec = (schema: Record<string, unknown>) => ({ components: { schemas: { things_CreatePayload: schema } } });

  it('rend le seul champ obligatoire de type texte', () => {
    expect(quickCreateFieldOf(spec({ required: ['name'], properties: { name: { type: 'string' }, code: { type: 'string' } } }), 'things')).toBe('name');
  });

  it('refuse plusieurs champs obligatoires, un champ non texte ou une relation', () => {
    expect(quickCreateFieldOf(spec({ required: ['code', 'name'], properties: { code: { type: 'string' }, name: { type: 'string' } } }), 'things')).toBeNull();
    expect(quickCreateFieldOf(spec({ required: ['n'], properties: { n: { type: 'integer' } } }), 'things')).toBeNull();
    expect(quickCreateFieldOf(spec({ required: ['school_id'], properties: { school_id: { type: 'string', resource: 'schools' } } }), 'things')).toBeNull();
  });

  it('compte required_field et ignore un champ obligatoire qui a une valeur par défaut', () => {
    expect(quickCreateFieldOf(spec({ required: ['name', 'kind'], properties: { name: { type: 'string' }, kind: { type: 'string', default: 'x' } } }), 'things')).toBe('name');
    expect(quickCreateFieldOf(spec({ required: ['name'], properties: { name: { type: 'string' }, lines: { anyOf: [{ type: 'array' }], required_field: true } } }), 'things')).toBeNull();
  });

  it('rend null sans schéma', () => {
    expect(quickCreateFieldOf(null, 'things')).toBeNull();
  });
});
