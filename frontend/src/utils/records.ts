// Lecture d'une valeur non typée champ par champ (enregistrement de l'API générique, valeur d'un
// ui.json, élément d'une liste quelconque) : garde de type plutôt qu'une conversion (`as`).

/** Vrai pour un objet (tableau compris) : ses champs se lisent par leur nom, valeurs inconnues. */
export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}
