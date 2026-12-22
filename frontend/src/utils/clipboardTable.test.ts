import { describe, expect, it } from 'vitest';
import { tableToTsv, tsvToTable } from './clipboardTable';

describe('tableToTsv', () => {
  it('sépare par des tabulations et termine les lignes comme Excel', () => {
    expect(tableToTsv(['Nom', 'Prénom'], [['Martin', 'Léa'], ['Petit', null]])).toBe('Nom\tPrénom\r\nMartin\tLéa\r\nPetit\t');
  });

  it('met entre guillemets une cellule qui contient une tabulation, un retour à la ligne ou un guillemet', () => {
    expect(tableToTsv(['A'], [['un\tdeux'], ['ligne 1\nligne 2'], ['dit "oui"']]))
      .toBe('A\r\n"un\tdeux"\r\n"ligne 1\nligne 2"\r\n"dit ""oui"""');
  });

  it('neutralise une valeur qui ressemble à une formule', () => {
    expect(tableToTsv(['A'], [['=SOMME(A1)'], ['+33 6'], ['@x'], ['-1'], ['normal']]))
      .toBe("A\r\n'=SOMME(A1)\r\n'+33 6\r\n'@x\r\n'-1\r\nnormal");
  });
});

describe('tsvToTable', () => {
  it("relit ce que tableToTsv écrit, y compris guillemets, retours à la ligne et formules", () => {
    const header = ['Nom', 'Note'];
    const rows = [['Martin; Léa', 'dit "bonjour"\nsur deux lignes'], ['=1+1', '']];
    expect(tsvToTable(tableToTsv(header, rows))).toEqual([header, ...rows]);
  });

  it('accepte les fins de ligne Unix et ignore les lignes vides finales', () => {
    expect(tsvToTable('A\tB\n1\t2\n\n')).toEqual([['A', 'B'], ['1', '2']]);
  });
});
