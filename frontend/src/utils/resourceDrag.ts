// Glisser d'une étiquette de ressource (option `dragType` de SearchableMultiSelect et
// d'OwnedRelationField) vers une zone qui l'accepte (ex. une grille par ressource du module
// timetable_base). Mécanisme du socle : aucune donnée métier ici (audit d'architecture MOD-2) ; les
// noms des enseignants, classes et salles de la grille sont lus par le module
// (modules/timetable_base/resourceNames.ts).

// Type de donnée d'une ressource glissée (enseignant, classe, salle, personnel) ; valeur « type:id ».
// Distinct de text/plain, qui porte l'identifiant d'un cours glissé.
export const RESOURCE_DRAG_MIME = 'application/x-skolastix-resource';

// Début du glisser d'une étiquette de ressource : jamais `text/plain`, que d'autres zones lisent.
export function startResourceDrag(event: DragEvent, dragType: string, value: unknown) {
  if (!event.dataTransfer) return;
  event.dataTransfer.setData(RESOURCE_DRAG_MIME, `${dragType}:${value}`);
  event.dataTransfer.effectAllowed = 'copy';
}
