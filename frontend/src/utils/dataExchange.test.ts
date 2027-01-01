import { describe, expect, it } from 'vitest';
import {
  childLabel, childPath, isExpandable, MAX_PATH_DEPTH, pasteToImportUpload, templateColumns,
} from './dataExchange';
import { tsvToTable } from './clipboardTable';
import type { ExchangeField } from '../services/api';

const field = (kind: ExchangeField['kind'], resource: string | null = null): ExchangeField => ({
  name: 'x', label: 'X', kind, resource, importable: true, exportable: true, required: false,
});

function decode(base64: string): string {
  const binary = atob(base64);
  return new TextDecoder().decode(Uint8Array.from(binary, (char) => char.charCodeAt(0)));
}

describe("arbre des champs d'export", () => {
  it('construit chemins et libellés à partir du parent', () => {
    expect(childPath(null, 'school_id')).toBe('school_id');
    expect(childPath('school_id', 'name')).toBe('school_id/name');
    expect(childLabel('Établissement', 'Nom')).toBe('Établissement / Nom');
  });

  it('ne déplie que les relations, et pas au-delà de la profondeur maximale', () => {
    expect(isExpandable(field('many2one', 'schools'), null)).toBe(true);
    expect(isExpandable(field('one2many', 'class_parts'), null)).toBe(true);
    expect(isExpandable(field('column'), null)).toBe(false);
    expect(isExpandable(field('many2one', null), null)).toBe(false);
    const deep = Array.from({ length: MAX_PATH_DEPTH - 1 }, (_, i) => `r${i}`).join('/');
    expect(isExpandable(field('many2one', 'schools'), deep)).toBe(false);
  });

  it("écarte d'un modèle enregistré les chemins qui n'existent plus, sans bloquer", () => {
    const known = new Map([['last_name', 'Nom'], ['school_id/name', 'Établissement / Nom']]);
    expect(templateColumns(['last_name', 'champ_retire', 'school_id/name'], known)).toEqual({
      columns: [{ path: 'last_name', label: 'Nom' }, { path: 'school_id/name', label: 'Établissement / Nom' }],
      missing: ['champ_retire'],
    });
  });
});

describe('collage vers un fichier pour l’assistant d’import', () => {
  const columns = [{ key: 'last_name', label: 'Nom' }, { key: 'first_name', label: 'Prénom' }];

  it('associe les colonnes collées aux colonnes visibles, dans l’ordre', () => {
    const result = pasteToImportUpload('Martin\tLéa\r\nPetit\tJean\r\n', columns)!;
    expect(result.rows).toBe(2);
    expect(result.upload.filename).toBe('presse-papiers.txt');
    expect(tsvToTable(decode(result.upload.data_base64))).toEqual([
      ['last_name', 'first_name'], ['Martin', 'Léa'], ['Petit', 'Jean'],
    ]);
  });

  it("reconnaît et retire l'en-tête copié depuis la liste (Ctrl+C)", () => {
    const result = pasteToImportUpload('Nom\tPrénom\r\nMartin\tLéa', columns)!;
    expect(result.rows).toBe(1);
    expect(tsvToTable(decode(result.upload.data_base64))[1]).toEqual(['Martin', 'Léa']);
  });

  it('laisse sans en-tête (donc ignorée) une colonne collée en trop, et complète les lignes courtes', () => {
    const result = pasteToImportUpload('Martin\tLéa\tx\r\nPetit', columns)!;
    expect(tsvToTable(decode(result.upload.data_base64))).toEqual([
      ['last_name', 'first_name', ''], ['Martin', 'Léa', 'x'], ['Petit', '', ''],
    ]);
  });

  it('ne fait rien d’un collage vide', () => {
    expect(pasteToImportUpload('  \r\n', columns)).toBeNull();
    expect(pasteToImportUpload('Nom\tPrénom', columns)).toBeNull();
  });
});
