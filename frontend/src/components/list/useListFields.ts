// Champs de la liste générique (architecture.md § 15.AY) : définition d'un champ, widget d'une
// cellule, valeur affichée (copie, tri et filtre en mémoire, libellés des groupes). Sorti de
// GenericList.vue (audit d'architecture GEN-1, étape 3) sans changement de comportement.
import { resolveWidget, type ResolvedWidget } from '../widgets/registry';
import { richTextToPlain } from '../../utils/richText';
import { relationNameOf } from '../../utils/relationNames';
import type { ListField, ListItem } from './listTypes';

export interface ListFieldsSource {
  fields?: ListField[];
}

export function useListFields(props: ListFieldsSource) {
  function getFieldDef(key: string): ListField | undefined {
    return props.fields?.find(f => f.key === key);
  }

  // Champ découpé par jour, semaine, mois… au regroupement : une date, ou une date-heure (`dateTime`,
  // champs techniques — voir composables/screenFields.ts::technicalFieldDef).
  function isDateGroupField(field: ListField | undefined): boolean {
    return field?.type === 'date' || field?.dateTime === true;
  }

  // Widget d'une cellule (widgets/registry.ts::resolveWidget) : celui déclaré par le champ, sinon le
  // défaut de sa nature relationnelle, sinon celui de son type (types simples, audit GEN-3) ; une
  // colonne sans type prend celui que sa valeur indique (registry.ts::listCellType).
  function cellWidget(key: string, item: ListItem | undefined): ResolvedWidget {
    const field = getFieldDef(key);
    return resolveWidget(field?.widget, field, 'list', item?.[key])!;
  }

  function getDisplayValue(item: ListItem, key: string): string {
    const val = item[key];
    if (val === undefined || val === null) return '';
    const fieldDef = getFieldDef(key);
    if (fieldDef && (fieldDef.options || fieldDef.resource)) {
      // Libellé d'une option, sinon, pour une relation, le nom lu dans la ligne (`relation_names`).
      const labelOf = (v: unknown): string | undefined => fieldDef.options?.find(o => String(o.value) === String(v))?.label
        ?? (fieldDef.resource ? relationNameOf(item, key, v) : undefined);
      if (Array.isArray(val)) return val.map(v => labelOf(v) ?? String(v)).join(', ');
      const label = labelOf(val);
      if (label !== undefined) return label;
    }
    // Texte mis en forme : son texte brut (copie, tri, filtre local), jamais ses balises.
    if (fieldDef?.type === 'richtext') return richTextToPlain(String(val));
    return String(val);
  }

  return { getFieldDef, isDateGroupField, cellWidget, getDisplayValue };
}

export type ListFields = ReturnType<typeof useListFields>;
