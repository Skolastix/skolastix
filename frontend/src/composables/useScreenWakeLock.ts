// Verrou d'écran (Screen Wake Lock API) — voir specs/architecture.md § 26.H, « Mise en veille », et
// specs/archive/plan_pwa_mobile.md, « Hors lots ».
//
// Pendant un calcul dans le navigateur, une mise en veille de l'ordinateur ou de la tablette suspend
// la page et son Web Worker : le calcul s'arrête. Garder l'écran allumé empêche aussi la mise en
// veille automatique du système faute d'activité.
//
// Le navigateur RELÂCHE de lui-même le verrou dès que la page est masquée (autre onglet au premier
// plan, fenêtre réduite, changement d'application) : on le reprend au retour sur la page, tant que
// l'appelant ne l'a pas rendu. Sans prise en charge (navigateur ancien, page non sécurisée), tout
// est sans effet : l'appelant n'a rien à tester.

interface WakeLockSentinelLike {
  released: boolean;
  release(): Promise<void>;
  addEventListener(type: 'release', listener: () => void): void;
}

interface WakeLockLike {
  request(type: 'screen'): Promise<WakeLockSentinelLike>;
}

function wakeLockApi(): WakeLockLike | null {
  if (typeof navigator === 'undefined') return null;
  return (navigator as Navigator & { wakeLock?: WakeLockLike }).wakeLock ?? null;
}

export function isScreenWakeLockSupported(): boolean {
  return wakeLockApi() !== null;
}

export function useScreenWakeLock() {
  // Nombre de demandes en cours : deux calculs ne tournent jamais ensemble aujourd'hui, mais un
  // compteur évite qu'un appelant rende le verrou d'un autre.
  let holders = 0;
  let sentinel: WakeLockSentinelLike | null = null;
  let pending: Promise<void> | null = null;

  async function request(): Promise<void> {
    const api = wakeLockApi();
    if (!api || holders === 0 || (sentinel && !sentinel.released)) return;
    if (typeof document !== 'undefined' && document.visibilityState !== 'visible') return;
    if (pending) return pending;
    pending = (async () => {
      try {
        const lock = await api.request('screen');
        if (holders === 0) {
          // Rendu entre la demande et la réponse.
          await lock.release();
          return;
        }
        sentinel = lock;
      } catch {
        // Refus (page masquée au même instant, économie d'énergie, politique du navigateur) :
        // le bandeau reste le seul garde-fou, rien à signaler à l'utilisateur.
      } finally {
        pending = null;
      }
    })();
    return pending;
  }

  function onVisibilityChange() {
    if (document.visibilityState === 'visible') void request();
  }

  async function acquire(): Promise<void> {
    holders += 1;
    if (holders === 1 && typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', onVisibilityChange);
    }
    await request();
  }

  async function release(): Promise<void> {
    if (holders === 0) return;
    holders -= 1;
    if (holders > 0) return;
    if (typeof document !== 'undefined') {
      document.removeEventListener('visibilitychange', onVisibilityChange);
    }
    if (pending) await pending;
    const lock = sentinel;
    sentinel = null;
    if (lock && !lock.released) {
      try {
        await lock.release();
      } catch {
        // Déjà relâché par le navigateur.
      }
    }
  }

  return { acquire, release };
}
