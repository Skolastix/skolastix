/**
 * Fiche en fenêtre (audit d'architecture GEN-1, étape 4) : son voile a sa propre classe, limitée au
 * composant — plus de `.modal-overlay` global qui entrait en collision avec celui de BaseModal. Elle est
 * placée en fin de page (Teleport, 2026-12-31), comme BaseModal.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';

describe('GenericForm — fiche en fenêtre', () => {
  it('pose son propre voile, un vrai dialogue nommé par son titre', () => {
    setActivePinia(createPinia());
    const w = mount(GenericForm, {
      props: { title: 'Nouvelle salle', fields: [{ key: 'nom', label: 'Nom', type: 'text' }], modelValue: {} },
      global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
      attachTo: document.body,
    });
    // Placée en fin de page, comme BaseModal : ouverte depuis une autre fenêtre, elle passe devant.
    const overlay = document.body.querySelector<HTMLElement>(':scope > .generic-form-overlay');
    expect(overlay).not.toBeNull();
    expect(document.body.querySelector('.modal-overlay')).toBeNull();
    const dialog = overlay!.querySelector<HTMLElement>(':scope > .generic-form-modal')!;
    expect(dialog.getAttribute('role')).toBe('dialog');
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    expect(document.getElementById(dialog.getAttribute('aria-labelledby')!)!.textContent!.trim()).toBe('Nouvelle salle');
    w.unmount();
  });
});
