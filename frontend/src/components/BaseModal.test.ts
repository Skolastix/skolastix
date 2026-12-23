/**
 * BaseModal est un vrai dialogue (audit RGAA § 2.2, composables/useDialogFocus.ts) : rôle et nom,
 * focus placé dans la fenêtre puis rendu à l'ouverture, Échap qui ferme.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { defineComponent, h, nextTick, ref } from 'vue';
import BaseModal from './BaseModal.vue';

const Hote = defineComponent({
  setup() {
    const open = ref(false);
    return () => h('div', [
      h('button', { id: 'ouvrir', onClick: () => { open.value = true; } }, 'Ouvrir'),
      h(BaseModal, { modelValue: open.value, title: 'Filtre personnalisé', 'onUpdate:modelValue': (v: boolean) => { open.value = v; } },
        () => h('input', { id: 'champ' })),
    ]);
  },
});

describe('BaseModal — dialogue accessible', () => {
  it('est nommé par son titre, prend le focus, se ferme sur Échap et rend le focus', async () => {
    const w = mount(Hote, { attachTo: document.body });
    const ouvrir = document.getElementById('ouvrir') as HTMLButtonElement;
    ouvrir.focus();
    ouvrir.click();
    await nextTick(); await nextTick(); await nextTick();

    const dialog = document.querySelector('[role="dialog"]') as HTMLElement;
    expect(dialog).toBeTruthy();
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    const titleId = dialog.getAttribute('aria-labelledby')!;
    expect(document.getElementById(titleId)?.textContent).toBe('Filtre personnalisé');
    expect(document.activeElement?.id).toBe('champ');

    dialog.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await nextTick(); await nextTick();
    expect(document.querySelector('[role="dialog"]')).toBeNull();
    expect(document.activeElement).toBe(ouvrir);
    w.unmount();
  });

  it('nomme le bouton de fermeture', async () => {
    const w = mount(BaseModal, { props: { modelValue: true, title: 'T' }, attachTo: document.body });
    await nextTick();
    expect(document.querySelector('.btn-close')?.getAttribute('aria-label')).toBe('Fermer');
    w.unmount();
  });
});
