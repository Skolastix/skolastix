/**
 * Ligne ajoutée à une liste en saisie directe mais pas encore enregistrée : elle porte un
 * identifiant provisoire « new_… » (App.vue, GenericListModal.vue) tant que le serveur ne lui a pas
 * donné le sien. Elle n'existe que dans la page : l'abandonner la retire de la page, sans
 * confirmation ni appel au serveur (architecture.md § 15.AJ).
 */
export function isDraftRecord(item: { id?: unknown } | null | undefined): boolean {
  return typeof item?.id === 'string' && item.id.startsWith('new_');
}
