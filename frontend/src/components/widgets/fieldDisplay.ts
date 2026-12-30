// Afficheur commun des types simples (audit d'architecture GEN-3, architecture.md § 15.AW) : la valeur
// d'un champ en texte, comme ses éditeurs la montrent — libellé d'une option, Oui/Non, nom d'une
// relation, nombre dans son unité. Pendant des éditeurs du registre (widgets/registry.ts) pour ce qui
// ne s'affiche qu'en texte : résumé d'un groupe replié de la fiche (FormLayoutGrid), cellules de la
// table de Many2ManyOrderedList.
//
// Module sans composant : Many2ManyOrderedList.vue, que le registre importe, peut l'importer sans
// cycle.
import { $gettext } from '../../i18n';
import { relationNameOf } from '../../utils/relationNames';

/** Ce que l'afficheur lit d'un champ (FormField de la fiche, colonne, propriété du schéma). */
export interface DisplayField {
  key?: string;
  type?: string;
  options?: Array<{ value: unknown; label: string }>;
  resource?: string;
  unitLabel?: string;
  unitFactor?: number;
}

/** Valeur d'un nombre telle que son champ l'affiche : convertie par `unitFactor`, arrondie au centième. */
export function displayedNumber(field: DisplayField | undefined, value: unknown): unknown {
  if (value === null || value === undefined || value === '') return value;
  const factor = field?.unitFactor || 1;
  return factor === 1 ? value : Math.round((Number(value) / factor) * 100) / 100;
}

/** Valeur saisie dans l'unité affichée → valeur stockée (`unitFactor`), arrondie au millième. */
export function storedNumber(field: DisplayField | undefined, input: string): number | null {
  if (input === '') return null;
  return Math.round(Number(input) * (field?.unitFactor || 1) * 1000) / 1000;
}

/**
 * Valeur d'un champ en texte. `record` : l'enregistrement qui porte la valeur, où se lit le nom
 * d'une relation (`relation_names`, utils/relationNames.ts). Une valeur absente donne une chaîne
 * vide : à l'appelant de dire ce qu'elle veut dire (« — », « Toutes »…). Une liste : ses valeurs,
 * séparées par des virgules.
 */
export function formatFieldValue(field: DisplayField | undefined, value: unknown, record?: Record<string, unknown> | null): string {
  if (value === null || value === undefined) return '';
  if (field?.type === 'boolean' || typeof value === 'boolean') return value ? $gettext('Oui') : $gettext('Non');
  const single = (item: unknown): string => {
    const option = field?.options?.find((candidate) => candidate.value === item);
    if (option) return option.label;
    if (field?.resource) return relationNameOf(record, field.key, item) ?? String(item);
    if (field?.type === 'number') {
      const shown = displayedNumber(field, item);
      return field.unitLabel ? `${shown} ${field.unitLabel}` : String(shown);
    }
    return String(item);
  };
  return Array.isArray(value) ? value.map(single).join(', ') : single(value);
}
