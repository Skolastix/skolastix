// Texte comparable pour une recherche « à la Odoo » : casse et accents ignorés (« eleve » trouve
// « Élève »). NFD sépare la lettre de son diacritique, qu'on retire ensuite.
export function normalizeForSearch(text: unknown): string {
  return String(text ?? '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .trim();
}

export function matchesSearch(label: unknown, query: string): boolean {
  const q = normalizeForSearch(query);
  return !q || normalizeForSearch(label).includes(q);
}
