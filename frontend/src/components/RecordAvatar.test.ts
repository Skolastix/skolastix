/**
 * Avatar d'un enregistrement (RecordAvatar.vue) : la vignette de sa photo, servie à part et chargée
 * quand elle devient visible (architecture.md § 15.AR), sinon ses initiales.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import RecordAvatar from './RecordAvatar.vue';

describe('RecordAvatar', () => {
  it('montre la vignette par son adresse, en image décorative chargée à la demande', () => {
    const w = mount(RecordAvatar, { props: { src: '/api/avatar/college/teachers/1/photo?v=abc', name: 'Ada Lovelace' } });
    const img = w.find('img');
    expect(img.attributes('src')).toBe('/api/avatar/college/teachers/1/photo?v=abc');
    expect(img.attributes('loading')).toBe('lazy');
    expect(img.attributes('alt')).toBe('');
    expect(w.attributes('aria-hidden')).toBe('true');
  });

  it('revient aux initiales si la vignette ne se charge pas, puis réessaie quand l\'adresse change', async () => {
    const w = mount(RecordAvatar, { props: { src: '/api/avatar/college/teachers/1/photo?v=abc', name: 'Ada Lovelace' } });
    await w.find('img').trigger('error');
    expect(w.find('img').exists()).toBe(false);
    expect(w.text()).toBe('AL');
    await w.setProps({ src: '/api/avatar/college/teachers/1/photo?v=def' });
    expect(w.find('img').attributes('src')).toBe('/api/avatar/college/teachers/1/photo?v=def');
  });

  it('sans photo, montre les initiales du nom sur une couleur de la palette, stable pour un même nom', () => {
    expect(mount(RecordAvatar, { props: { src: null, name: 'Jean-Paul Martin' } }).text()).toBe('JP');
    const a = mount(RecordAvatar, { props: { name: 'Ada Lovelace' } });
    expect(a.text()).toBe('AL');
    expect(a.find('img').exists()).toBe(false);
    const color = (a.element as HTMLElement).style.backgroundColor;
    expect(color).not.toBe('');
    expect((mount(RecordAvatar, { props: { name: 'Ada Lovelace' } }).element as HTMLElement).style.backgroundColor).toBe(color);
  });

  it('prend la taille demandée (24 px par défaut)', () => {
    expect((mount(RecordAvatar, { props: { name: 'A' } }).element as HTMLElement).style.width).toBe('24px');
    expect((mount(RecordAvatar, { props: { name: 'A', size: 32 } }).element as HTMLElement).style.height).toBe('32px');
  });
});
