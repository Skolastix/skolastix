/** Titre d'un cours (resourceNames.ts::courseTitle) : sa matière, sinon son nom, sinon « Aucune matière ». */
import { describe, it, expect } from 'vitest';
import { courseTitle } from './resourceNames';

const SUBJECTS = [
  { id: 1, short_name: 'FRANCAIS', name: 'Français' },
  { id: 2, short_name: '', name: 'Sciences économiques' },
];

describe('courseTitle', () => {
  it('abrégé de la matière, sinon son nom', () => {
    expect(courseTitle({ subject_id: 1, name: 'FRANCAIS - 6E1' }, SUBJECTS)).toBe('FRANCAIS');
    expect(courseTitle({ subject_id: 2, name: 'SES - 2D1' }, SUBJECTS)).toBe('Sciences économiques');
  });

  it('sans matière (cours composé, barrette) : le nom du cours', () => {
    expect(courseTitle({ subject_id: null, name: 'Barrette LV1 6e' }, SUBJECTS)).toBe('Barrette LV1 6e');
  });

  it('ni matière ni nom : « Aucune matière »', () => {
    expect(courseTitle({ subject_id: null, name: '' }, SUBJECTS)).toBe('Aucune matière');
    expect(courseTitle({ subject_id: 9 }, undefined)).toBe('Aucune matière');
  });
});
