/**
 * Pages du routeur chargées à la demande (audit d'architecture FRONT-6 point 3, architecture.md
 * § 15.AQ) : le fichier d'entrée ne contient ni App.vue ni les pages hors application.
 */
import { describe, it, expect } from 'vitest';
import { routes } from './routes';
import mainSource from './main.ts?raw';

describe('routeur', () => {
  it('chaque page, App.vue comprise, est un import() à la demande', () => {
    expect(routes.length).toBeGreaterThanOrEqual(9);
    for (const route of routes) expect(typeof route.component).toBe('function');
    expect(routes.at(-1)?.path).toBe('/:pathMatch(.*)*');
  });

  it('main.ts n\'importe statiquement aucune page', () => {
    const staticImports = [...mainSource.matchAll(/^import .* from '([^']+)'/gm)].map(m => m[1]);
    expect(staticImports.filter(path => path.endsWith('App.vue') || path.startsWith('./pages/'))).toEqual([]);
  });
});
