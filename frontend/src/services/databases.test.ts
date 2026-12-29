// Libellés, initiales, regroupement et recherche du sélecteur de base (services/databases.ts).
import { describe, expect, it } from 'vitest';
import {
  databaseDetail, databaseInitials, groupDatabases, matchesDatabase, schoolsLabel, schoolYearLabel, type DatabaseSummary,
} from './databases';

function base(slug: string, schools: string[], year: string | null, label: string | null = null, uai: string[] = []): DatabaseSummary {
  return { slug, label, school_year: year, schools: schools.map((name, i) => ({ name, uai: uai[i] ?? null })) };
}

describe('libellés d\'une base', () => {
  it('écrit l\'année scolaire à partir du millésime de septembre', () => {
    expect(schoolYearLabel('2026')).toBe('2026-2027');
    expect(schoolYearLabel(null)).toBe('');
    expect(schoolYearLabel('abc')).toBe('');
  });

  it('montre l\'établissement, l\'année et le nom de la base', () => {
    const database = base('clg-jj-2026', ['Collège Jean Jaurès'], '2026', 'Emploi du temps');
    expect(schoolsLabel(database)).toBe('Collège Jean Jaurès');
    expect(databaseDetail(database)).toBe('2026-2027 · Emploi du temps');
  });

  it('retombe sur le nom technique sans établissement saisi ni nom', () => {
    const database = base('neuve', [], null);
    expect(schoolsLabel(database)).toBe('neuve');
    expect(databaseDetail(database)).toBe('');
  });

  it('montre le nom technique en deuxième ligne quand la base n\'a pas de nom', () => {
    expect(databaseDetail(base('clg-jj-2026', ['Collège Jean Jaurès'], '2026'))).toBe('2026-2027 · clg-jj-2026');
  });

  it('réunit les établissements d\'une cité scolaire', () => {
    expect(schoolsLabel(base('cite', ['Collège Jean Moulin', 'Lycée Jean Moulin'], '2026'))).toBe('Collège Jean Moulin · Lycée Jean Moulin');
  });
});

describe('initiales de la pastille', () => {
  it('écarte le type d\'établissement et les mots de liaison', () => {
    expect(databaseInitials(base('a', ['Collège Jean Jaurès'], '2026'))).toBe('JJ');
    expect(databaseInitials(base('b', ['Lycée polyvalent de la Plaine'], '2026'))).toBe('PL');
    expect(databaseInitials(base('c', ["Lycée Jean-Baptiste d'Alembert"], '2026'))).toBe('JB');
  });

  it('garde deux lettres d\'un nom d\'un seul mot, ou du nom technique', () => {
    expect(databaseInitials(base('a', ['Collège Voltaire'], '2026'))).toBe('VO');
    expect(databaseInitials(base('timetable', [], null))).toBe('TI');
  });
});

describe('regroupement et recherche', () => {
  const databases = [
    base('vh-2026', ['Lycée Victor Hugo'], '2026', 'Emploi du temps', ['0759876B']),
    base('jj-2025', ['Collège Jean Jaurès'], '2025', 'Emploi du temps', ['0751234A']),
    base('jj-2027', ['Collège Jean Jaurès'], '2027', 'Préparation', ['0751234A']),
    base('neuve', [], null),
  ];

  it('regroupe par établissement, années récentes d\'abord, bases sans établissement en dernier', () => {
    const groups = groupDatabases(databases);
    expect(groups.map((g) => g.label)).toEqual(['Collège Jean Jaurès', 'Lycée Victor Hugo', '']);
    expect(groups[0].databases.map((d) => d.slug)).toEqual(['jj-2027', 'jj-2025']);
    expect(groups[0].codes).toBe('0751234A');
  });

  it('cherche dans l\'établissement, le code UAI, l\'année et le nom, sans accents ni casse', () => {
    expect(databases.filter((d) => matchesDatabase(d, 'jaures 2027')).map((d) => d.slug)).toEqual(['jj-2027']);
    expect(databases.filter((d) => matchesDatabase(d, '0759876')).map((d) => d.slug)).toEqual(['vh-2026']);
    expect(databases.filter((d) => matchesDatabase(d, 'préparation')).map((d) => d.slug)).toEqual(['jj-2027']);
    expect(databases.filter((d) => matchesDatabase(d, '  '))).toHaveLength(4);
  });
});
