/**
 * Éditeur de texte mis en forme (RichTextField.vue, proposition B) : barre fixe accessible (boutons
 * nommés, état « enfoncé », une seule tabulation), formats du jeu de base, lien (Ctrl+K, adresse
 * normalisée ou refusée), lecture seule nettoyée, texte d'avant la conversion mis en paragraphes.
 */
import { describe, it, expect } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import type { Editor } from '@tiptap/vue-3';
import RichTextField from './RichTextField.vue';

async function monter(props: Partial<InstanceType<typeof RichTextField>['$props']> = {}) {
  const wrapper = mount(RichTextField, {
    props: { modelValue: '<p>PPS validé</p>', inputId: 'champ', labelId: 'libelle', ...props },
    attachTo: document.body,
  });
  await flushPromises();
  return wrapper;
}

function editorOf(wrapper: VueWrapper) {
  return (wrapper.vm as unknown as { editor: Editor }).editor;
}

describe('RichTextField', () => {
  it('relie la zone à son libellé et expose une barre nommée, une seule tabulation', async () => {
    const wrapper = await monter();
    const doc = wrapper.find('.richtext-doc');
    expect(doc.attributes('role')).toBe('textbox');
    expect(doc.attributes('aria-multiline')).toBe('true');
    expect(doc.attributes('aria-labelledby')).toBe('libelle');
    expect(doc.attributes('id')).toBe('champ');
    const toolbar = wrapper.find('[role="toolbar"]');
    expect(toolbar.attributes('aria-controls')).toBe('champ');
    const buttons = toolbar.findAll('button');
    expect(buttons.map((b) => b.attributes('aria-label'))).toEqual(['Gras', 'Italique', 'Souligné', 'Liste à puces', 'Liste numérotée', 'Lien', 'Effacer la mise en forme']);
    expect(buttons.filter((b) => b.attributes('tabindex') === '0')).toHaveLength(1);
    await buttons[0].trigger('keydown', { key: 'ArrowRight' });
    expect(buttons[1].attributes('tabindex')).toBe('0');
    wrapper.unmount();
  });

  it('met en gras la sélection, marque le bouton enfoncé et remonte le HTML', async () => {
    const wrapper = await monter();
    const editor = editorOf(wrapper);
    editor.commands.selectAll();
    await wrapper.findAll('[role="toolbar"] button')[0].trigger('click');
    await flushPromises();
    expect(wrapper.emitted('update:modelValue')!.at(-1)).toEqual(['<p><strong>PPS validé</strong></p>']);
    expect(wrapper.findAll('[role="toolbar"] button')[0].attributes('aria-pressed')).toBe('true');
    wrapper.unmount();
  });

  it('pose un lien par Ctrl+K, adresse complétée, et refuse un autre protocole', async () => {
    const wrapper = await monter();
    editorOf(wrapper).commands.selectAll();
    await wrapper.find('.richtext').trigger('keydown', { key: 'k', ctrlKey: true });
    const input = wrapper.find('.richtext-link input');
    await input.setValue('javascript:alert(1)');
    await input.trigger('keydown', { key: 'Enter' });
    expect(wrapper.find('.richtext-link-error').exists()).toBe(true);
    await input.setValue('ent.example.fr/pps');
    await input.trigger('keydown', { key: 'Enter' });
    await flushPromises();
    expect(wrapper.find('.richtext-link').exists()).toBe(false);
    expect(wrapper.emitted('update:modelValue')!.at(-1)![0]).toContain('href="https://ent.example.fr/pps"');
    wrapper.unmount();
  });

  it('vide : remonte null, pas un paragraphe vide', async () => {
    const wrapper = await monter();
    editorOf(wrapper).commands.clearContent(true);
    await flushPromises();
    expect(wrapper.emitted('update:modelValue')!.at(-1)).toEqual([null]);
    wrapper.unmount();
  });

  it('en lecture seule : HTML nettoyé, sans barre ni éditeur', async () => {
    const wrapper = await monter({ disabled: true, modelValue: '<p><strong>a</strong><img src=x onerror="alert(1)"></p>' });
    expect(wrapper.find('[role="toolbar"]').exists()).toBe(false);
    const ro = wrapper.find('.richtext-readonly');
    expect(ro.html()).toContain('<strong>a</strong>');
    expect(ro.html()).not.toContain('img');
    expect(ro.attributes('aria-labelledby')).toBe('libelle');
    wrapper.unmount();
  });

  it('un texte d\'avant la conversion s\'affiche en paragraphes', async () => {
    const wrapper = await monter({ modelValue: 'ligne 1\nligne 2' });
    expect(editorOf(wrapper).getHTML()).toBe('<p>ligne 1<br>ligne 2</p>');
    wrapper.unmount();
  });
});
