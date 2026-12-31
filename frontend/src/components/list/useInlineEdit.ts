// Édition en ligne de la liste générique (architecture.md § 15.AY) : les cellules modifiées d'une
// ligne sont gardées en brouillon et envoyées en UN seul `update-item` quand le focus quitte la
// ligne (ou tout de suite, listConfig.immediateInlineUpdate). Filets de sécurité : clic hors de la
// liste, démontage du composant, dépli de la vue arbre. Sorti de GenericList.vue (audit
// d'architecture GEN-1, étape 3) sans changement de comportement.
//
// Refus du serveur (architecture.md § 15.AX, « Refus du serveur ») : quand l'enregistrement d'un
// brouillon est refusé par la validation (`VALIDATION_ERROR` avec `details.fields`), le parent le
// signale par le `feedback` reçu avec `update-item` ; les champs cités qui sont des colonnes
// éditables affichées passent en erreur DANS LEUR CELLULE, la ligne garde la saisie refusée (son
// brouillon est remis en attente), le curseur revient dans la première cellule en erreur. Tant
// qu'une erreur reste, le brouillon n'est plus envoyé par les filets de sécurité (le serveur le
// refuserait de nouveau) ; la correction de la dernière cellule en erreur le renvoie aussitôt ;
// Échap dans une cellule en erreur rétablit sa valeur d'origine et efface l'erreur. Une saisie
// refusée encore en erreur quand la liste disparaît (démontage, autre ressource) est abandonnée, et
// la notification le dit.
import { nextTick, onMounted, onUnmounted, reactive, watch, type Ref } from 'vue';
import { $gettext } from '../../i18n';
import { fieldRefusalSummary, isApiError } from '../../services/apiError';
import { useNotificationStore } from '../../stores/notifications';
import { focusableIn } from '../../composables/useDialogFocus';
import { isEditableTarget } from './useListKeyboard';
import type { GenericListEmits, InlineSaveFeedback, ListConfig, ListItem } from './listTypes';

export interface InlineEditSource {
  // Ressource de la liste : un brouillon refusé n'appartient qu'à elle.
  title?: string;
  listConfig?: ListConfig;
}

export interface InlineEditOptions {
  // Colonne affichée et modifiable pour cette ligne : seule une telle cellule peut montrer une erreur
  // du serveur et recevoir sa correction.
  isCellEditable: (key: string, row: ListItem) => boolean;
}

/** Erreur du serveur posée sur une cellule : son message et la valeur refusée (forme JSON). */
interface CellError {
  message: string;
  refused: string;
}

/** Attribut des cellules en erreur (`data-error-cell` de GenericListRow.vue) : « identifiant de ligne|clé du champ ». */
export const ERROR_CELL_ATTRIBUTE = 'data-error-cell';
export function errorCellToken(rowId: unknown, key: string): string {
  return `${String(rowId)}|${key}`;
}

const sameValue = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

export function useInlineEdit(props: InlineEditSource, emit: GenericListEmits, rootRef: Ref<HTMLElement | null>, options: InlineEditOptions) {
  const notificationStore = useNotificationStore();

  // reactive() (pas un Map brut) : les lectures via rowSource() dans les lignes doivent redéclencher
  // un rendu quand une édition est mise en brouillon (voir updateInline ci-dessous).
  const pendingUpdates = reactive(new Map<unknown, ListItem>());
  // Valeurs de la ligne avant sa première modification : ce que rétablit Échap dans une cellule en
  // erreur (la ligne elle-même peut porter la valeur refusée : affichage optimiste du parent).
  const baselines = new Map<unknown, ListItem>();
  // Erreurs du serveur par ligne, puis par champ. Une ligne présente ici a un brouillon bloqué.
  const cellErrors = reactive(new Map<unknown, Record<string, CellError>>());
  // Changée à chaque changement de ressource : un refus qui arrive après n'est plus à cette liste.
  let generation = 0;
  let mounted = false;

  // Source de lecture d'une cellule éditable : le brouillon en attente s'il existe, sinon l'item
  // lui-même. Nécessaire car `item` peut être un proxy Vue en LECTURE SEULE (ex: lignes lues par
  // useQuery()) — le muter en place échoue silencieusement (avertissement "Set operation ... failed:
  // target is readonly", sans exception), ce qui envoyait la valeur D'AVANT l'édition au serveur.
  function rowSource(item: ListItem): ListItem {
    return pendingUpdates.get(item.id) || item;
  }

  /** Message d'erreur du serveur d'une cellule, ou null. */
  function cellError(item: ListItem, key: string): string | null {
    return cellErrors.get(item.id)?.[key]?.message ?? null;
  }

  function send(itemId: unknown) {
    const draft = pendingUpdates.get(itemId)!;
    const baseline = baselines.get(itemId);
    pendingUpdates.delete(itemId);
    baselines.delete(itemId);
    const sentIn = generation;
    const feedback: InlineSaveFeedback = { rejected: (error) => placeRejection(draft, baseline, error, sentIn) };
    emit('update-item', draft, feedback);
  }

  function flushPendingUpdate(itemId: unknown) {
    // Ligne en erreur : rien à envoyer tant qu'elle n'est pas corrigée (voir l'en-tête).
    if (pendingUpdates.has(itemId) && !cellErrors.has(itemId)) send(itemId);
  }

  // Filet de sécurité générique : envoi de TOUT brouillon d'édition en attente, pas seulement celui
  // d'une ligne précise — au démontage du composant, au dépli d'un nœud de la vue arbre
  // (useListTree.ts) et au clic hors de la liste. Nécessaire partout où focusout n'est pas un signal
  // fiable à 100 % (l'ordre exact mousedown -> blur -> réorganisation du DOM peut varier). Les lignes
  // en erreur restent en attente, affichées en erreur.
  function flushAllPendingUpdates() {
    for (const itemId of [...pendingUpdates.keys()]) flushPendingUpdate(itemId);
  }

  // La liste ne montrera plus ses lignes en erreur (démontage, autre ressource) : leurs saisies
  // refusées sont abandonnées — jamais renvoyées telles quelles, le serveur les refuserait de nouveau.
  function abandonRejectedDrafts() {
    if (cellErrors.size === 0) return;
    const messages: string[] = [];
    for (const [itemId, errors] of cellErrors) {
      messages.push(...Object.values(errors).map(error => error.message));
      pendingUpdates.delete(itemId);
      baselines.delete(itemId);
    }
    cellErrors.clear();
    notificationStore.showNotification('error', [
      $gettext('Modification abandonnée : le serveur l\'avait refusée.'), ...new Set(messages),
    ].join('\n'));
  }

  function updateInline(item: ListItem, key: string, value: unknown) {
    const current = rowSource(item);
    if (current[key] === value) return;
    if (!pendingUpdates.has(item.id)) baselines.set(item.id, { ...item });
    pendingUpdates.set(item.id, { ...current, [key]: value });
    // Erreur du serveur sur ce champ : effacée dès que la valeur n'est plus celle refusée ; la
    // dernière corrigée, la ligne est renvoyée sans attendre que le focus la quitte.
    const errors = cellErrors.get(item.id);
    if (errors?.[key] && JSON.stringify(value ?? null) !== errors[key].refused) {
      delete errors[key];
      if (Object.keys(errors).length === 0) {
        cellErrors.delete(item.id);
        flushPendingUpdate(item.id);
        return;
      }
    }
    // Voir ListConfig.immediateInlineUpdate : pas de blur à attendre pour un panneau sans coût
    // réseau par émission (list_preview) — le brouillon est de toute façon envoyé immédiatement,
    // le passage par pendingUpdates ci-dessus ne sert alors qu'à fusionner plusieurs clés modifiées
    // dans le même tick (rowSource ci-dessus).
    if (props.listConfig?.immediateInlineUpdate) {
      flushPendingUpdate(item.id);
    }
  }

  // Échap dans une cellule en erreur : la saisie de la cellule est annulée (valeur d'avant la
  // modification de la ligne) et son erreur effacée. Le brouillon disparaît s'il ne modifie plus
  // rien ; sinon il repart à la sortie de la ligne, comme tout brouillon. Rend vrai si la cellule
  // était en erreur (la touche est alors consommée).
  function cancelCellEdit(item: ListItem, key: string): boolean {
    const errors = cellErrors.get(item.id);
    if (!errors?.[key]) return false;
    delete errors[key];
    if (Object.keys(errors).length === 0) cellErrors.delete(item.id);
    const draft = pendingUpdates.get(item.id);
    if (draft) {
      const baseline = baselines.get(item.id) ?? item;
      const restored = { ...draft, [key]: baseline[key] };
      if (!cellErrors.has(item.id) && Object.keys(restored).every(name => sameValue(restored[name], baseline[name]))) {
        pendingUpdates.delete(item.id);
        baselines.delete(item.id);
      } else {
        pendingUpdates.set(item.id, restored);
      }
    }
    return true;
  }

  function placeRejection(draft: ListItem, baseline: ListItem | undefined, error: unknown, sentIn: number): boolean {
    if (!mounted || sentIn !== generation) return false;
    if (!isApiError(error, 'VALIDATION_ERROR') || error.handled || error.fields.length === 0) return false;
    const placed = error.fields.filter(entry => options.isCellEditable(entry.field, draft));
    if (placed.length === 0) return false;
    // Une nouvelle saisie de la ligne pendant la requête l'emporte : seuls ses champs qui portent
    // encore la valeur refusée passent en erreur (aucun : le parent montre le refus, comme avant).
    const newer = pendingUpdates.get(draft.id);
    const current = newer ?? draft;
    const errors: Record<string, CellError> = {};
    for (const entry of placed) {
      if (!sameValue(current[entry.field], draft[entry.field])) continue;
      // Deux erreurs sur un même champ : messages cumulés (comme la fiche).
      const message = errors[entry.field] ? `${errors[entry.field].message} ${entry.message}` : entry.message;
      errors[entry.field] = { message, refused: JSON.stringify(draft[entry.field] ?? null) };
    }
    const keys = Object.keys(errors);
    if (keys.length === 0) return false;
    if (!newer) {
      pendingUpdates.set(draft.id, draft);
      baselines.set(draft.id, baseline ?? { ...draft });
    }
    cellErrors.set(draft.id, errors);
    const others = error.fields.filter(entry => !Object.hasOwn(errors, entry.field)).map(entry => entry.message);
    notificationStore.showNotification('error', fieldRefusalSummary(keys.length, others));
    void focusErrorCell(draft.id, keys[0]);
    return true;
  }

  // Le curseur revient dans la cellule en erreur — sauf si l'utilisateur saisit déjà ailleurs, hors
  // de cette liste (champ d'une fiche voisine…) : on ne lui prend pas le focus en pleine frappe.
  async function focusErrorCell(rowId: unknown, key: string) {
    await nextTick();
    const root = rootRef.value;
    if (!root) return;
    const active = document.activeElement as HTMLElement | null;
    if (active && !root.contains(active) && isEditableTarget(active)) return;
    const token = errorCellToken(rowId, key);
    const cell = Array.from(root.querySelectorAll<HTMLElement>(`[${ERROR_CELL_ATTRIBUTE}]`))
      .find(element => element.getAttribute(ERROR_CELL_ATTRIBUTE) === token);
    if (cell) (focusableIn(cell)[0] ?? cell).focus();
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

  // La même instance de liste sert d'une ressource à l'autre (panneau d'un écran) : les saisies
  // refusées de la précédente ne lui appartiennent plus.
  watch(() => props.title, () => {
    generation += 1;
    abandonRejectedDrafts();
  });

  onMounted(() => {
    mounted = true;
    document.addEventListener('mousedown', handleMousedownOutsideList, true);
  });

  onUnmounted(() => {
    document.removeEventListener('mousedown', handleMousedownOutsideList, true);
    // Filet de sécurité : envoi de tout brouillon qui n'aurait pas été envoyé via le focusout natif —
    // celui-ci dépend de l'ordre exact des évènements du navigateur (mousedown -> blur -> démontage),
    // qui peut varier selon le navigateur ou la façon dont l'utilisateur ferme le conteneur (bouton
    // dédié, clic en dehors d'une popin, touche Échap...). Le démontage du composant est le dernier
    // moment garanti où ce brouillon existe encore, quelle que soit la cause de la fermeture.
    // Les saisies refusées encore en erreur, elles, sont abandonnées (voir l'en-tête). Un refus qui
    // arrive après le démontage est montré par le parent (le feedback rend faux).
    abandonRejectedDrafts();
    flushAllPendingUpdates();
    mounted = false;
  });

  return {
    rowSource, updateInline, commitInline: flushPendingUpdate, flushAllPendingUpdates, onRowFocusOut,
    cellError, cancelCellEdit,
  };
}

export type InlineEdit = ReturnType<typeof useInlineEdit>;
