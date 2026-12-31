/**
 * Contenu d'une entrée du menu (MenuEntry.vue), employé par NotebooksTree.vue à tous les niveaux :
 * l'icône « lancer » dépend de la seule clé `action` de l'entrée, jamais de son niveau ni de sa
 * rubrique ; pastille et compteur s'affichent quand on les lui passe.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import MenuEntry from './MenuEntry.vue';

describe('MenuEntry', () => {
  it("porte l'icône « lancer » si et seulement si l'entrée ouvre un assistant", () => {
    const wizard = mount(MenuEntry, { props: { node: { title: 'Générer les cours', action: { resourceKey: 'x', actionId: 'y' } } } });
    const screen = mount(MenuEntry, { props: { node: { title: 'TRMD' } } });
    expect(wizard.find('.menu-wizard-icon').exists()).toBe(true);
    expect(screen.find('.menu-wizard-icon').exists()).toBe(false);
    expect(screen.find('.menu-label').text()).toBe('TRMD');
  });

  it("affiche la pastille d'état et le compteur reçus, avec leur texte pour les lecteurs d'écran", () => {
    const wrapper = mount(MenuEntry, {
      props: {
        node: { title: 'Liste des services' },
        state: 'running',
        badge: { count: 14, severity: 'error', labels: ['Services sans enseignant : 14 (à corriger)'] },
      },
    });
    expect(wrapper.find('.menu-step-running').exists()).toBe(true);
    expect(wrapper.find('.menu-badge-error').text()).toContain('14');
    expect(wrapper.text()).toContain('En cours');
    expect(wrapper.text()).toContain('Services sans enseignant : 14 (à corriger)');
    // Infobulle : ce que compte le compteur, point par point, et où le traiter.
    expect(wrapper.find('.menu-badge').attributes('title')).toBe(
      'Points à traiter, repris du tableau de bord :\n• Services sans enseignant : 14 (à corriger)\nOuvrez l’écran pour les traiter.');
  });
});
