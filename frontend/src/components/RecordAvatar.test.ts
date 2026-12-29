/**
 * Avatar d'un enregistrement (RecordAvatar.vue) : sa photo en rond, sinon ses initiales.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import RecordAvatar from './RecordAvatar.vue';

describe('RecordAvatar', () => {
  it('montre la photo (valeur binaire générique) en image décorative', () => {
    const w = mount(RecordAvatar, { props: { image: { mime_type: 'image/png', data_base64: 'AAAA' }, name: 'Ada Lovelace' } });
    expect(w.find('img').attributes('src')).toBe('data:image/png;base64,AAAA');
    expect(w.attributes('aria-hidden')).toBe('true');
  });

  it('sans photo, montre les initiales du nom sur une couleur de la palette, stable pour un même nom', () => {
    expect(mount(RecordAvatar, { props: { image: null, name: 'Jean-Paul Martin' } }).text()).toBe('JP');
    const a = mount(RecordAvatar, { props: { name: 'Ada Lovelace' } });
    expect(a.text()).toBe('AL');
    const color = (a.element as HTMLElement).style.backgroundColor;
    expect(color).not.toBe('');
    expect((mount(RecordAvatar, { props: { name: 'Ada Lovelace' } }).element as HTMLElement).style.backgroundColor).toBe(color);
  });

  it('prend la taille demandée (24 px par défaut)', () => {
    expect((mount(RecordAvatar, { props: { name: 'A' } }).element as HTMLElement).style.width).toBe('24px');
    expect((mount(RecordAvatar, { props: { name: 'A', size: 32 } }).element as HTMLElement).style.height).toBe('32px');
  });
});
