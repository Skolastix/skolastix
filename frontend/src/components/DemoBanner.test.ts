/**
 * Bandeau d'instance de démonstration publique (specs/architecture.md §27.I) : affiché seulement si
 * le serveur publie `demo_instance: true` (GET /api/ui/language), et sa hauteur retirée de celle de
 * l'application (classe `demo-instance` sur <html>, voir main.css).
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

async function monter(demoInstance: boolean) {
  vi.resetModules(); // le réglage est lu une fois par chargement de page : un module neuf par test
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ language: 'fr', demo_instance: demoInstance }) })));
  const { default: DemoBanner } = await import('./DemoBanner.vue');
  const wrapper = mount(DemoBanner);
  await flushPromises();
  return wrapper;
}

describe('DemoBanner', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    document.documentElement.classList.remove('demo-instance');
  });

  it('avertit le visiteur sur une instance de démonstration', async () => {
    const wrapper = await monter(true);
    expect(wrapper.text()).toContain('Instance de démonstration publique');
    expect(document.documentElement.classList.contains('demo-instance')).toBe(true);
    expect(fetch).toHaveBeenCalledWith('/api/ui/language');
  });

  it("n'affiche rien sur une instance ordinaire", async () => {
    const wrapper = await monter(false);
    expect(wrapper.find('.demo-banner').exists()).toBe(false);
    expect(document.documentElement.classList.contains('demo-instance')).toBe(false);
  });
});
