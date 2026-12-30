/**
 * Source de données d'une liste (audit SEP-5 temps 2, architecture.md § 15.AT) : combinaison des
 * domaines envoyés au serveur, ordre, date-heure filtrée par jour local, libellés des groupes de dates.
 */
import { describe, it, expect } from 'vitest';
import { andDomain, formatDateGroupLabel, normalizeDomain, orderString, orDomain, serverDomainOf } from './listData';
import { evaluateDomain, type DomainCondition, type DomainNode } from '../utils/domain';

describe('combinaison de domaines', () => {
  const A: DomainCondition = ['a', '=', 1];
  const B: DomainCondition = ['b', '=', 2];
  const C: DomainCondition = ['c', '=', 3];

  it('ramène des termes implicitement en ET à une expression', () => {
    expect(normalizeDomain([A, B])).toEqual(['&', A, B]);
    expect(normalizeDomain(['|', A, B])).toEqual(['|', A, B]);
    expect(normalizeDomain([A, '|', B, C])).toEqual(['&', A, '|', B, C]);
    expect(normalizeDomain([A])).toEqual([A]);
  });

  it('un OU de filtres à plusieurs termes garde le sens de chacun', () => {
    // (a=1 et b=2) ou c=3 — et non (a=1 ou b=2) et c=3.
    const domain = orDomain([A, B], [C]);
    expect(domain).toEqual(['|', '&', A, B, C]);
    expect(evaluateDomain({ a: 0, b: 0, c: 3 }, domain)).toBe(true);
    expect(evaluateDomain({ a: 1, b: 2, c: 0 }, domain)).toBe(true);
    expect(evaluateDomain({ a: 1, b: 0, c: 0 }, domain)).toBe(false);
  });

  it('le ET ignore les domaines vides', () => {
    expect(andDomain(null, [A], [], undefined, ['|', B, C])).toEqual([A, '|', B, C]);
    expect(andDomain()).toEqual([]);
    expect(orDomain([], null)).toEqual([]);
  });
});

describe('ordre envoyé au serveur', () => {
  it('la colonne triée, sinon l\'ordre par défaut de l\'écran', () => {
    expect(orderString({ key: 'name', desc: false })).toBe('name');
    expect(orderString({ key: 'name', desc: true }, 'begin_date desc')).toBe('name desc');
    expect(orderString(null, ' begin_date desc, id ')).toBe('begin_date desc, id');
    expect(orderString(null)).toBeNull();
  });
});

describe('date-heure filtrée par jour', () => {
  process.env.TZ = 'Europe/Paris';
  const isDateTime = (field: string) => field === 'create_date';

  it('devient l\'intervalle du jour local, en UTC', () => {
    // Le 28 décembre à Paris (UTC+1) va du 27 à 23h UTC au 28 à 23h UTC.
    expect(serverDomainOf([['create_date', '=', '2026-12-28']], isDateTime)).toEqual(
      ['&', ['create_date', '>=', '2026-12-27T23:00:00'], ['create_date', '<', '2026-12-28T23:00:00']],
    );
    expect(serverDomainOf([['create_date', '>', '2026-12-28']], isDateTime)).toEqual([['create_date', '>=', '2026-12-28T23:00:00']]);
    expect(serverDomainOf([['create_date', '<=', '2026-12-28']], isDateTime)).toEqual([['create_date', '<', '2026-12-28T23:00:00']]);
    expect(serverDomainOf(['|', ['create_date', '!=', '2026-12-28'], ['name', '=', 'x']], isDateTime)).toEqual(
      ['|', '|', ['create_date', '<', '2026-12-27T23:00:00'], ['create_date', '>=', '2026-12-28T23:00:00'], ['name', '=', 'x']],
    );
  });

  it('ne touche ni une date simple ni une valeur qui n\'est pas un jour', () => {
    const domain: DomainNode = [['begin_date', '=', '2026-12-28'], ['create_date', '=', '2026-12-28T10:00:00']];
    expect(serverDomainOf(domain, isDateTime)).toEqual(domain);
  });
});

describe('libellé d\'un groupe de dates', () => {
  it('lit la valeur tronquée (mémoire) comme le premier jour de la période (serveur)', () => {
    expect(formatDateGroupLabel('2026-03', 'month')).toBe('Mars 2026');
    expect(formatDateGroupLabel('2026-03-01', 'month')).toBe('Mars 2026');
    expect(formatDateGroupLabel('2026-01-01', 'year')).toBe('2026');
    expect(formatDateGroupLabel('2026-12-28', 'week')).toBe('W53 2026');
    expect(formatDateGroupLabel('2026-12-28', 'day')).toBe('2026-12-28');
  });
});
