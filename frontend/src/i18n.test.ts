// Traduction de l'interface (vue3-gettext) : le texte français sert de clé (voir i18n.ts,
// architecture.md § 28.L).
import { afterEach, describe, expect, it } from 'vitest';
import { $gettext, $ngettext, $pgettext, locale, setMessages } from './i18n';

describe('$gettext', () => {
  afterEach(() => setMessages('fr', {}));

  it('rend le français tel quel, complété', () => {
    expect($gettext('Enregistrer')).toBe('Enregistrer');
    expect($gettext('Supprimer « %{name} » ?', { name: '6A' })).toBe('Supprimer « 6A » ?');
    expect(locale()).toBe('fr-FR');
  });

  it('traduit et complète dans la langue choisie', () => {
    setMessages('en', { 'Supprimer « %{name} » ?': 'Delete “%{name}”?' });
    expect($gettext('Supprimer « %{name} » ?', { name: '6A' })).toBe('Delete “6A”?');
    expect($gettext('Texte sans traduction')).toBe('Texte sans traduction');
    expect(locale()).toBe('en-GB');
  });

  it("n'échappe pas les paramètres : Vue le fait une fois, à l'affichage", () => {
    expect($gettext('Supprimer « %{name} » ?', { name: 'R&D <b>' })).toBe('Supprimer « R&D <b> » ?');
  });

  it('accorde le pluriel selon la langue (français : 0 et 1 au singulier)', () => {
    expect($ngettext('%{n} élément', '%{n} éléments', 0, { n: 0 })).toBe('0 élément');
    expect($ngettext('%{n} élément', '%{n} éléments', 2, { n: 2 })).toBe('2 éléments');
    setMessages('en', { '%{n} élément': ['%{n} item', '%{n} items'] });
    expect($ngettext('%{n} élément', '%{n} éléments', 0, { n: 0 })).toBe('0 items');
    expect($ngettext('%{n} élément', '%{n} éléments', 1, { n: 1 })).toBe('1 item');
  });

  it('distingue deux sens d’un même texte par leur contexte', () => {
    setMessages('en', { Ouvrir: { menu: 'Open', session: 'Start' } });
    expect($pgettext('menu', 'Ouvrir')).toBe('Open');
    expect($pgettext('session', 'Ouvrir')).toBe('Start');
  });
});
