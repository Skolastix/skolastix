import { describe, expect, it } from 'vitest';
import { safeNext } from './safeNext';

// Mêmes cas que backend/tests/test_auth_redirect.py::TestSafeNext : une seule règle des deux côtés.
describe('safeNext', () => {
  it.each([
    '/',
    '/emplois-du-temps',
    '/admin?tab=bases#x',
    '/cours/12?next=/autre',
    '/chemin:avec:deux-points',
  ])('garde un chemin de l’application : %s', (value) => {
    expect(safeNext(value)).toBe(value);
  });

  it.each([
    'https://site-piege.example',
    'http://site-piege.example/login',
    '//site-piege.example',
    '/\\site-piege.example',
    'javascript:alert(1)',
    'JaVaScRiPt:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'site-piege.example',
    '',
    '/\t/site-piege.example',
    '/\n/site-piege.example',
    '/\u0000',
  ])('refuse une autre destination : %j', (value) => {
    expect(safeNext(value)).toBe('/');
  });

  it('rend la destination par défaut demandée', () => {
    expect(safeNext(null, '/admin')).toBe('/admin');
    expect(safeNext(undefined)).toBe('/');
    expect(safeNext('https://x.example', '/admin')).toBe('/admin');
  });
});
