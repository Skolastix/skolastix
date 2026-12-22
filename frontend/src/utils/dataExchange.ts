// Logique pure de l'import et de l'export génériques côté navigateur (voir architecture.md § 29) :
// arbre des champs exportables (fenêtre d'export avec choix des colonnes) et préparation d'un collage
// (Ctrl+V) en fichier pour l'assistant d'import. Sans composant ni appel réseau : testable seul.
import type { ExchangeField } from '../services/api';
import { tableToTsv, tsvToTable } from './clipboardTable';

// Profondeur maximale d'un chemin d'export (`classe/établissement/nom`) : au-delà, l'arbre devient
// illisible et le besoin réel est rare.
export const MAX_PATH_DEPTH = 3;

export interface ExportColumn {
  path: string;
  label: string;
}

export function childPath(parentPath: string | null, name: string): string {
  return parentPath ? `${parentPath}/${name}` : name;
}

export function childLabel(parentLabel: string | null, label: string): string {
  return parentLabel ? `${parentLabel} / ${label}` : label;
}

export function pathDepth(path: string): number {
  return path.split('/').length;
}

// Un champ se déplie s'il désigne d'autres enregistrements (relation simple ou multiple) et que la
// profondeur le permet.
export function isExpandable(field: ExchangeField, parentPath: string | null): boolean {
  const isRelation = field.kind === 'many2one' || field.kind === 'many2many' || field.kind === 'one2many';
  const depth = parentPath ? pathDepth(parentPath) : 0;
  return isRelation && !!field.resource && depth + 1 < MAX_PATH_DEPTH;
}

export function exportableFields(fields: ExchangeField[]): ExchangeField[] {
  return fields.filter((field) => field.exportable);
}

// Colonnes d'un modèle d'export enregistré : les chemins gardés dans l'ordre, ceux qui n'existent
// plus (champ d'un module retiré) écartés et rendus à part pour être signalés, jamais bloquants.
export function templateColumns(paths: string[], known: Map<string, string>): { columns: ExportColumn[]; missing: string[] } {
  const columns: ExportColumn[] = [];
  const missing: string[] = [];
  for (const path of paths) {
    const label = known.get(path);
    if (label) columns.push({ path, label });
    else missing.push(path);
  }
  return { columns, missing };
}

function normalize(text: string): string {
  return text.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
}

function utf8ToBase64(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let binary = '';
  bytes.forEach((byte) => { binary += String.fromCharCode(byte); });
  return btoa(binary);
}

// Collage (Ctrl+V) → fichier pour l'assistant d'import. Les colonnes collées sont associées, dans
// l'ordre, aux colonnes visibles de la liste : l'en-tête du fichier reprend leurs noms techniques,
// que l'assistant reconnaît d'office. Une première ligne collée identique aux libellés des colonnes
// (copiée avec Ctrl+C depuis la liste) est l'en-tête : elle n'est pas importée. Colonnes collées en
// trop : sans en-tête, donc ignorées. Rien d'exploitable : null.
export function pasteToImportUpload(text: string, columns: { key: string; label: string }[]):
  { upload: { filename: string; mime_type: string; data_base64: string }; rows: number } | null {
  let rows = tsvToTable(text).filter((row) => row.some((cell) => cell.trim() !== ''));
  if (!rows.length || !columns.length) return null;
  const labels = columns.map((column) => normalize(column.label));
  if (rows[0].every((cell, index) => index >= labels.length || normalize(cell) === labels[index])) {
    rows = rows.slice(1);
  }
  if (!rows.length) return null;
  const width = Math.max(...rows.map((row) => row.length));
  const header = Array.from({ length: width }, (_, index) => columns[index]?.key ?? '');
  const padded = rows.map((row) => [...row, ...Array(width - row.length).fill('')]);
  return {
    upload: {
      filename: 'presse-papiers.txt',
      mime_type: 'text/tab-separated-values',
      data_base64: utf8ToBase64(tableToTsv(header, padded)),
    },
    rows: padded.length,
  };
}
