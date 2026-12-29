import { describe, expect, it } from 'vitest';
import { isoWeekOf, localDateOfTimestamp, mondayOfWeek } from './date';

// Fuseau en avance sur UTC : c'est là que l'ancien calcul (toISOString) tombait sur le dimanche.
process.env.TZ = 'Europe/Paris';

describe('regroupement par semaine', () => {
  it('trouve le lundi de la semaine, en heure locale', () => {
    expect(mondayOfWeek('2026-12-30')).toBe('2026-12-28');
    expect(mondayOfWeek('2026-12-28')).toBe('2026-12-28');
    expect(mondayOfWeek('2027-01-03')).toBe('2026-12-28');
    // Semaines des changements d'heure.
    expect(mondayOfWeek('2026-03-29')).toBe('2026-03-23');
    expect(mondayOfWeek('2026-10-25')).toBe('2026-10-19');
  });

  it("numérote la semaine comme Odoo (semaine ISO, année de la semaine)", () => {
    expect(isoWeekOf('2026-12-28')).toEqual({ week: 53, year: 2026 });
    expect(isoWeekOf('2027-01-04')).toEqual({ week: 1, year: 2027 });
    expect(isoWeekOf('2024-12-30')).toEqual({ week: 1, year: 2025 });
    expect(isoWeekOf('2021-01-01')).toEqual({ week: 53, year: 2020 });
    expect(isoWeekOf('2026-10-26')).toEqual({ week: 44, year: 2026 });
  });
});

describe('jour local d\'un horodatage du serveur', () => {
  it('lit un horodatage sans fuseau comme UTC', () => {
    expect(localDateOfTimestamp('2026-12-28T22:56:32.726050')).toBe('2026-12-28');
    // 23h30 UTC le 28 décembre : déjà le 29 à Paris.
    expect(localDateOfTimestamp('2026-12-28T23:30:00')).toBe('2026-12-29');
  });

  it('respecte un fuseau explicite', () => {
    expect(localDateOfTimestamp('2026-12-28T23:30:00Z')).toBe('2026-12-29');
    expect(localDateOfTimestamp('2026-12-29T00:30:00+01:00')).toBe('2026-12-29');
  });
});
