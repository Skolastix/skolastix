// Édition en ligne de la liste générique (architecture.md § 15.AY) : les cellules modifiées d'une
// ligne sont gardées en brouillon et envoyées en UN seul `update-item` quand le focus quitte la
// ligne (ou tout de suite, listConfig.immediateInlineUpdate). Filets de sécurité : clic hors de la
// liste, démontage du composant, dépli de la vue arbre. Sorti de GenericList.vue (audit
// d'architecture GEN-1, étape 3) sans changement de comportement.
import { onMounted, onUnmounted, reactive, type Ref } from 'vue';
import type { GenericListEmits, ListConfig, ListItem } from './listTypes';

export interface InlineEditSource {
  listConfig?: ListConfig;
}

export function useInlineEdit(props: InlineEditSource, emit: GenericListEmits, rootRef: Ref<HTMLElement | null>) {
  // reactive() (pas un Map brut) : les lectures via rowSource() dans les lignes doivent redéclencher
  // un rendu quand une édition est mise en brouillon (voir updateInline ci-dessous).
  const pendingUpdates = reactive(new Map<unknown, ListItem>());

  // Source de lecture d'une cellule éditable : le brouillon en attente s'il existe, sinon l'item
  // lui-même. Nécessaire car `item` peut être un proxy Vue en LECTURE SEULE (ex: lignes lues par
  // useQuery()) — le muter en place échoue silencieusement (avertissement "Set operation ... failed:
  // target is readonly", sans exception), ce qui envoyait la valeur D'AVANT l'édition au serveur.
  function rowSource(item: ListItem): ListItem {
    return pendingUpdates.get(item.id) || item;
  }

  function flushPendingUpdate(itemId: unknown) {
    if (pendingUpdates.has(itemId)) {
      emit('update-item', pendingUpdates.get(itemId)!);
      pendingUpdates.delete(itemId);
    }
  }

  // Filet de sécurité générique : envoi de TOUT brouillon d'édition en attente, pas seulement celui
  // d'une ligne précise — au démontage du composant, au dépli d'un nœud de la vue arbre
  // (useListTree.ts) et au clic hors de la liste. Nécessaire partout où focusout n'est pas un signal
  // fiable à 100 % (l'ordre exact mousedown -> blur -> réorganisation du DOM peut varier).
  function flushAllPendingUpdates() {
    for (const [, draft] of pendingUpdates) {
      emit('update-item', draft);
    }
    pendingUpdates.clear();
  }

  function updateInline(item: ListItem, key: string, value: unknown) {
    const current = rowSource(item);
    if (current[key] === value) return;
    pendingUpdates.set(item.id, { ...current, [key]: value });
    // Voir ListConfig.immediateInlineUpdate : pas de blur à attendre pour un panneau sans coût
    // réseau par émission (list_preview) — le brouillon est de toute façon envoyé immédiatement,
    // le passage par pendingUpdates ci-dessus ne sert alors qu'à fusionner plusieurs clés modifiées
    // dans le même tick (rowSource ci-dessus).
    if (props.listConfig?.immediateInlineUpdate) {
      flushPendingUpdate(item.id);
    }
  }

  function onRowFocusOut(item: ListItem, event: FocusEvent) {
    const tr = event.currentTarget as HTMLElement;
    // Le focus passe d'un champ à un autre de la même ligne : on attend, pour envoyer toutes ses
    // modifications en un seul PATCH. Le <tr> lui-même ne compte pas (focalisable depuis la
    // navigation au clavier, useListKeyboard.ts) : revenir sur la ligne, au clic sur une cellule non
    // éditable comme au clavier, c'est quitter l'édition — le brouillon part.
    if (event.relatedTarget && event.relatedTarget !== tr && tr.contains(event.relatedTarget as Node)) {
      return;
    }
    flushPendingUpdate(item.id);
  }

  // Un clic qui commence EN DEHORS de ce panneau entier signale sans ambiguïté que l'utilisateur en a
  // fini avec l'édition en cours, indépendamment de la fiabilité du focusout natif de la ligne éditée
  // elle-même. Mousedown plutôt que click : au plus tôt, avant qu'un widget voisin ne consomme/stoppe
  // la propagation de son propre clic.
  //
  // Exclusion .options-dropdown/.swatch-overlay : les popups de SearchableSelect/
  // SearchableMultiSelect (options-dropdown) et ColorSwatchPicker (swatch-overlay) sont
  // <Teleport to="body">, donc physiquement hors de la liste même quand ils appartiennent à UNE de
  // ses lignes — sans cette exclusion, choisir une 2e option d'un multiselect ou une couleur serait vu
  // comme "quitter la liste" et enverrait prématurément le brouillon en cours AVANT que le nouveau
  // choix ne soit pris en compte, cassant le fusionnement de plusieurs modifications de la même ligne
  // en un seul PATCH.
  function handleMousedownOutsideList(event: MouseEvent) {
    if (pendingUpdates.size === 0) return;
    const target = event.target as HTMLElement;
    if (target.closest('.options-dropdown') || target.closest('.swatch-overlay')) return;
    if (rootRef.value && !rootRef.value.contains(target)) {
      flushAllPendingUpdates();
    }
  }

  onMounted(() => {
    document.addEventListener('mousedown', handleMousedownOutsideList, true);
  });

  onUnmounted(() => {
    document.removeEventListener('mousedown', handleMousedownOutsideList, true);
    // Filet de sécurité : envoi de tout brouillon qui n'aurait pas été envoyé via le focusout natif —
    // celui-ci dépend de l'ordre exact des évènements du navigateur (mousedown -> blur -> démontage),
    // qui peut varier selon le navigateur ou la façon dont l'utilisateur ferme le conteneur (bouton
    // dédié, clic en dehors d'une popin, touche Échap...). Le démontage du composant est le dernier
    // moment garanti où ce brouillon existe encore, quelle que soit la cause de la fermeture.
    flushAllPendingUpdates();
  });

  return { rowSource, updateInline, commitInline: flushPendingUpdate, flushAllPendingUpdates, onRowFocusOut };
}

export type InlineEdit = ReturnType<typeof useInlineEdit>;
