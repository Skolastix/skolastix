/**
 * Destination après connexion (`?next=`), si c'est un chemin de CETTE application ; `fallback`
 * sinon. Audit d'architecture du 2026-12-29, SEC-4 « redirection ouverte » : sans contrôle,
 * `/login?next=https://site-piege.example` renvoyait l'utilisateur, fraîchement connecté, vers un
 * site qui imite Skolastix ; `next=javascript:…` placé dans un lien exécutait du code.
 *
 * Règle unique, la même que `safe_next()` côté serveur (backend/app/core/api/auth_endpoints.py) :
 * le chemin commence par `/`, mais ni par `//` ni par `/\` (que les navigateurs lisent comme une
 * adresse d'un autre site), et ne contient aucun caractère de contrôle (le navigateur retire
 * tabulations et sauts de ligne d'une adresse : `/\t/site.example` deviendrait `//site.example`).
 */
export function safeNext(value: string | null | undefined, fallback = '/'): string {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\')) {
    return fallback;
  }
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f]/.test(value)) return fallback;
  return value;
}

/** `next` de l'adresse de la page, contrôlé par `safeNext`. */
export function nextFromLocation(fallback = '/'): string {
  return safeNext(new URLSearchParams(window.location.search).get('next'), fallback);
}
