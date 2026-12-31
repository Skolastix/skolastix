// Nom des enregistrements liés, lu dans la ligne (architecture.md § 18.D) : le serveur renvoie,
// avec chaque ligne de l'API générique, une clé `relation_names` qui donne le nom de chaque valeur
// de relation, comme Odoo (`[id, display_name]`) :
//
//   { subject_id: [3, 'Mathématiques'], teacher_ids: [[1, 'DUPONT Jean'], [2, 'MARTIN Léa']] }
//
// Les champs eux-mêmes ne changent pas (`subject_id: 3`, `teacher_ids: [1, 2]`). La paire porte
// l'identifiant : quand la valeur d'un formulaire change, l'ancien nom ne s'affiche jamais pour la
// nouvelle valeur. Ce nom est la seule source d'une valeur absente des options d'un widget (source
// filtrée, droit de lecture restreint, options pas encore chargées) — il n'y a plus de route qui
// donne le nom d'un enregistrement à la demande.
import { $gettext } from '../i18n';
import { isRecord } from './records';

/** Clé de la ligne qui porte le nom des enregistrements liés (core/api/relation_names.py). */
export const RELATION_NAMES_KEY = 'relation_names';

type NamePair = [unknown, string];

function isPair(value: unknown): value is NamePair {
  return Array.isArray(value) && value.length === 2 && typeof value[1] === 'string' && !Array.isArray(value[0]);
}

/** Noms connus des valeurs du champ `field` de la ligne `record`, par identifiant (en texte). */
export function relationNamesOf(record: unknown, field: string | undefined): Record<string, string> {
  const byField = isRecord(record) ? record[RELATION_NAMES_KEY] : undefined;
  const entry = field && isRecord(byField) ? byField[field] : undefined;
  if (!Array.isArray(entry)) return {};
  const pairs: NamePair[] = isPair(entry) ? [entry] : entry.filter(isPair);
  const names: Record<string, string> = {};
  for (const [id, name] of pairs) names[String(id)] = name;
  return names;
}

/** Nom de la valeur `id` du champ `field` de la ligne, s'il y figure. */
export function relationNameOf(record: unknown, field: string | undefined, id: unknown): string | undefined {
  if (id === null || id === undefined || id === '') return undefined;
  return relationNamesOf(record, field)[String(id)];
}

/** Libellé d'une valeur dont on ne connaît pas le nom : « Élément n° 12 ». */
export function fallbackRelationLabel(id: unknown): string {
  return $gettext('Élément n° %{id}', { id: String(id) });
}
