// Panneaux imbriqués (architecture.md § 15, « Panneaux imbriqués ») : un panneau peut être un
// conteneur, sans composant, qui porte sa propre disposition (`layout`) et ses propres panneaux
// (`panels`). Le dessin suit l'arbre (SplitPanel.vue) ; tout le reste — rôles liste principale,
// détail, fiche, ressources d'un écran, tuiles — lit les panneaux **à plat**, dans l'ordre : la
// place d'un panneau ne change pas son rôle.

/** Vrai pour un conteneur (panneaux imbriqués), faux pour un panneau qui affiche un composant. */
export function isPanelContainer(panel: object | null | undefined): boolean {
  return Array.isArray((panel as { panels?: unknown } | null | undefined)?.panels);
}

/** Les panneaux d'un écran à plat : chaque conteneur remplacé par ses panneaux, dans l'ordre. */
export function flattenPanels<T extends object>(panels: readonly T[] | null | undefined): T[] {
  const flat: T[] = [];
  for (const panel of panels || []) {
    if (!panel) continue;
    if (isPanelContainer(panel)) flat.push(...flattenPanels((panel as { panels: T[] }).panels));
    else flat.push(panel);
  }
  return flat;
}
