// _t() : le texte français sert de clé (voir i18n.ts, architecture.md § 28.L).
import { afterEach, describe, expect, it } from 'vitest';
import { _t, locale, setMessages } from './i18n';

describe('_t', () => {
  afterEach(() => setMessages('fr', {}));

  it('rend le français tel quel, complété', () => {
    expect(_t('Enregistrer')).toBe('Enregistrer');
    expect(_t('Supprimer « {name} » ?', { name: '6A' })).toBe('Supprimer « 6A » ?');
    expect(locale()).toBe('fr-FR');
  });

  it('traduit et complète dans la langue choisie', () => {
    setMessages('en', { 'Supprimer « {name} » ?': 'Delete “{name}”?' });
    expect(_t('Supprimer « {name} » ?', { name: '6A' })).toBe('Delete “6A”?');
    expect(_t('Texte sans traduction')).toBe('Texte sans traduction');
    expect(locale()).toBe('en-GB');
  });

  it('laisse un paramètre absent visible plutôt que de le perdre', () => {
    expect(_t('Page {page} sur {total}', { page: 1 })).toBe('Page 1 sur {total}');
  });
});
