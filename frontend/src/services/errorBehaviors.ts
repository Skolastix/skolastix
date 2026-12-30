// Comportements par code d'erreur (audit d'architecture SEP-6 point 4, architecture.md § 15.AU).
//
// Certains codes appellent plus qu'un message : `PLACEMENT_CONFLICT` ouvre la fenêtre de conflit
// (module timetable_base), `WRITE_TOKEN_STALE` explique que les données ont été rechargées (socle),
// `SOLVE_LEASE_LOST` laisse au bilan du calcul le soin de le dire (module timetable_solver)… Chaque
// comportement est enregistré UNE fois, par celui qui le connaît : le socle ici ou dans App.vue, un
// module par son branchement `errorBehaviors` (modules/registry.ts, `AppHooks`). Les écrans n'en
// savent rien : ils passent l'erreur à `showError` (stores/notifications.ts, `AppHost.notifyError`),
// qui lance le comportement du code, ou affiche le message s'il n'y en a pas.
import { ApiError } from './apiError';

/** Prend en charge une erreur ; rend `false` pour la laisser afficher comme un message ordinaire
 *  (ex. : une fenêtre de conflit impossible à ouvrir faute de détails). */
export type ApiErrorBehavior = (error: ApiError) => boolean | void;

const behaviors = new Map<string, ApiErrorBehavior>();

export function registerErrorBehavior(code: string, behavior: ApiErrorBehavior): void {
  if (behaviors.has(code) && behaviors.get(code) !== behavior) {
    console.warn(`Comportement d'erreur « ${code} » déclaré deux fois : le dernier l'emporte.`);
  }
  behaviors.set(code, behavior);
}

export function registerErrorBehaviors(map: Record<string, ApiErrorBehavior>): void {
  for (const [code, behavior] of Object.entries(map)) registerErrorBehavior(code, behavior);
}

/** Lance le comportement enregistré pour le code de l'erreur. Rend vrai si l'erreur est prise en
 *  charge (l'appelant n'affiche alors rien) ; une erreur déjà prise en charge ne l'est pas deux fois. */
export function runErrorBehavior(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false;
  if (error.handled) return true;
  const behavior = behaviors.get(error.code);
  if (!behavior) return false;
  if (behavior(error) === false) return false;
  error.handled = true;
  return true;
}

/** Pour les tests. */
export function resetErrorBehaviors(): void {
  behaviors.clear();
}
