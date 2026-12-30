/**
 * Fiche en fenêtre (audit d'architecture GEN-1, étape 4) : son voile a sa propre classe, limitée au
 * composant — plus de `.modal-overlay` global qui entrait en collision avec celui de BaseModal.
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
    expect(w.find('.generic-form-overlay').exists()).toBe(true);
    expect(w.find('.modal-overlay').exists()).toBe(false);
    const dialog = w.find('.generic-form-overlay > .generic-form-modal');
    expect(dialog.attributes('role')).toBe('dialog');
    expect(dialog.attributes('aria-modal')).toBe('true');
    expect(w.find(`#${dialog.attributes('aria-labelledby')}`).text()).toBe('Nouvelle salle');
    w.unmount();
  });
});
