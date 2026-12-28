/**
 * Texte long dans une cellule de liste (InlineTextArea.vue, branché par GenericListRow sur un champ
 * `multiline`) : retours à la ligne conservés, Entrée valide, Maj+Entrée va à la ligne, lecture
 * seule en texte d'une ligne avec le texte entier au survol.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import InlineTextArea from './InlineTextArea.vue';

describe('InlineTextArea', () => {
  it('garde les retours à la ligne et remonte la saisie à la validation', async () => {
    const wrapper = mount(InlineTextArea, { props: { modelValue: 'Ligne 1\nLigne 2', ariaLabel: 'Commentaire' }, attachTo: document.body });
    const area = wrapper.find('textarea');
    expect((area.element as HTMLTextAreaElement).value).toBe('Ligne 1\nLigne 2');
    expect(area.attributes('aria-label')).toBe('Commentaire');
    expect(area.attributes('title')).toBe('Ligne 1\nLigne 2');
    await area.setValue('Ligne 1\nLigne 2\nLigne 3');
    expect(wrapper.emitted('change')?.[0]).toEqual(['Ligne 1\nLigne 2\nLigne 3']);
    wrapper.unmount();
  });

  it('Entrée valide la cellule, Maj+Entrée va à la ligne', async () => {
    const wrapper = mount(InlineTextArea, { props: { modelValue: 'texte' }, attachTo: document.body });
    const area = wrapper.find('textarea');
    (area.element as HTMLTextAreaElement).focus();
    await area.trigger('focus');
    expect(area.classes()).toContain('is-editing');

    const shiftEnter = new KeyboardEvent('keydown', { key: 'Enter', shiftKey: true, cancelable: true });
    area.element.dispatchEvent(shiftEnter);
    expect(shiftEnter.defaultPrevented).toBe(false);
    expect(document.activeElement).toBe(area.element);

    const enter = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true });
    area.element.dispatchEvent(enter);
    expect(enter.defaultPrevented).toBe(true);
    expect(document.activeElement).not.toBe(area.element);
    wrapper.unmount();
  });

  it('en lecture seule, un texte d\'une ligne avec le texte entier au survol', () => {
    const wrapper = mount(InlineTextArea, { props: { modelValue: 'Ligne 1\nLigne 2', disabled: true } });
    expect(wrapper.find('textarea').exists()).toBe(false);
    const text = wrapper.find('.inline-text-readonly');
    expect(text.text()).toContain('Ligne 1');
    expect(text.attributes('title')).toBe('Ligne 1\nLigne 2');
    wrapper.unmount();
  });
});
