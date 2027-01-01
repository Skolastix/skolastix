/**
 * Barre du haut et sélecteur de base (specs/spec.md, « Barre du haut », « Aide et forum »,
 * « Choisir sa base ») : menu générique PopoverMenu, menus « Aide » et du compte, sélecteur de base,
 * bandeau « un autre onglet a ouvert une autre base ».
 */
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';
import { defineComponent, h } from 'vue';
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import PopoverMenu from '../PopoverMenu.vue';
import HelpMenu from './HelpMenu.vue';
import AccountMenu from './AccountMenu.vue';
import DatabaseSwitcher from '../DatabaseSwitcher.vue';
import DatabaseChangedBanner from '../DatabaseChangedBanner.vue';
import { languages } from '../../i18n';
import { resetTabDatabaseForTests } from '../../services/dbSession';
import { resetUnsavedChangesForTests } from '../../composables/useUnsavedChanges';
import { useDemoInstance } from '../../composables/useDemoInstance';

let wrapper: VueWrapper | null = null;

function press(target: Element, key: string) {
  target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
}
const panel = (selector = '.popover-menu-panel') => document.body.querySelector<HTMLElement>(selector);

function jsonResponse(body: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body } as Response;
}

beforeEach(() => {
  setActivePinia(createPinia());
  // Menus du compte : pas d'instance de démonstration, pas de notifications push.
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.startsWith('/api/ui/language')) return jsonResponse({ demo_instance: false });
    if (url.startsWith('/api/ui/push-config') || url.includes('push')) return jsonResponse({ enabled: false });
    return jsonResponse({});
  }));
});

afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
  document.body.innerHTML = '';
  vi.unstubAllGlobals();
});

describe('PopoverMenu', () => {
  function mountMenu() {
    const Host = defineComponent({
      render: () => h(PopoverMenu, { label: 'Menu' }, {
        trigger: () => 'Ouvrir',
        default: () => [
          h('button', { role: 'menuitem', tabindex: -1 }, 'Un'),
          h('button', { role: 'menuitem', tabindex: -1 }, 'Deux'),
        ],
      }),
    });
    wrapper = mount(Host, { attachTo: document.body });
    return wrapper.find('button').element as HTMLButtonElement;
  }

  it('ouvre sur la première entrée, parcourt aux flèches, et Échap rend le focus au bouton', async () => {
    const trigger = mountMenu();
    trigger.click();
    await flushPromises();
    expect(trigger.getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement?.textContent).toBe('Un');

    press(panel()!, 'ArrowDown');
    expect(document.activeElement?.textContent).toBe('Deux');
    press(panel()!, 'ArrowDown');
    expect(document.activeElement?.textContent).toBe('Un');

    press(panel()!, 'Escape');
    await flushPromises();
    expect(panel()).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it('se ferme au clic extérieur, pas au clic dans un panneau rattaché', async () => {
    const trigger = mountMenu();
    trigger.click();
    await flushPromises();
    const owner = panel()!.getAttribute('data-popover-owner')!;
    const attached = document.createElement('div');
    attached.setAttribute('data-popover-owner', owner);
    document.body.appendChild(attached);

    attached.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    await flushPromises();
    expect(panel()).not.toBeNull();

    document.body.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    await flushPromises();
    expect(panel()).toBeNull();
  });
});

describe('HelpMenu', () => {
  async function open(props: Record<string, unknown>) {
    wrapper = mount(HelpMenu, { props: { helpTarget: null, databaseSlug: 'timetable', ...props }, attachTo: document.body });
    await wrapper.find('button').trigger('click');
    await flushPromises();
    return Array.from(panel()!.querySelectorAll<HTMLAnchorElement>('a'));
  }

  it('propose l\'aide de l\'écran, le guide, le forum et les nouveautés, dans un nouvel onglet', async () => {
    const links = await open({ helpTarget: 'school-head-guide#91-visualiseur-grille-edt', screenTitle: 'Visualiseur' });
    expect(links[0].textContent).toContain('Aide sur « Visualiseur »');
    expect(links[0].href).toBe('https://skolastix.app/guide/latest/school-head-guide#91-visualiseur-grille-edt');
    const hrefs = links.map((link) => link.href);
    expect(hrefs).toContain('https://skolastix.app/guide/latest/school-head-guide');
    expect(hrefs).toContain('https://skolastix.discourse.group/');
    expect(hrefs).toContain('https://skolastix.app/news/');
    expect(hrefs.some((href) => href.includes('how-the-software-computes'))).toBe(false);
    links.forEach((link) => {
      expect(link.target).toBe('_blank');
      expect(link.rel).toContain('noopener');
      expect(link.textContent).toContain('(nouvel onglet)');
    });
  });

  it('n\'affiche pas de ligne d\'aide sans clé help, et montre version et base en pied', async () => {
    const links = await open({ helpTarget: null });
    expect(links.some((link) => link.textContent?.includes('Aide sur'))).toBe(false);
    expect(panel()!.querySelector('.help-menu-version')!.textContent).toMatch(/^Skolastix \d+\.\d+\.\d+ · base « timetable »$/);
  });

  it('copie version, base et navigateur pour un message du forum', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText }, userAgent: 'TestAgent' });
    await open({ helpTarget: null, databaseName: 'Collège Jean Jaurès' });
    (panel()!.querySelector('.help-menu-copy') as HTMLButtonElement).click();
    await flushPromises();
    expect(writeText.mock.calls[0][0]).toContain('Base : Collège Jean Jaurès (timetable)');
    expect(writeText.mock.calls[0][0]).toContain('TestAgent');
  });
});

describe('AccountMenu', () => {
  const who = { display_name: 'Marie Curie', email: 'marie@example.fr', is_admin: false };

  async function open(whoAmI = who) {
    languages.value = { fr: 'Français', en: 'English', de: 'Deutsch' };
    wrapper = mount(AccountMenu, { props: { whoAmI }, attachTo: document.body });
    await wrapper.find('button').trigger('click');
    await flushPromises();
  }

  it('montre les initiales, le nom et l\'adresse, sans console pour un non-administrateur', async () => {
    await open();
    expect(wrapper!.find('.topbar-account-avatar').text()).toBe('MC');
    expect(panel()!.textContent).toContain('marie@example.fr');
    expect(panel()!.querySelector('a[href="/admin"]')).toBeNull();
  });

  it('propose la console d\'administration à un administrateur', async () => {
    await open({ ...who, is_admin: true });
    expect(panel()!.querySelector('a[href="/admin"]')).not.toBeNull();
  });

  it('change de thème par des boutons radio et le mémorise sur l\'appareil', async () => {
    await open();
    const radios = Array.from(panel()!.querySelectorAll<HTMLButtonElement>('.account-menu-segmented [role="menuitemradio"]'));
    expect(radios.map((r) => r.textContent?.trim())).toEqual(['Clair', 'Sombre', 'Contrasté']);
    radios[2].click();
    await flushPromises();
    expect(document.documentElement.getAttribute('data-theme')).toBe('strict');
    expect(localStorage.getItem('skolastix.theme')).toBe('strict');
    expect(radios[2].getAttribute('aria-checked')).toBe('true');
    radios[0].click();
    await flushPromises();
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false);
  });

  it('ouvre le sous-menu des langues à Flèche droite, chaque langue dans sa langue, et y revient à Échap', async () => {
    await open();
    const row = panel()!.querySelector<HTMLButtonElement>('[aria-haspopup="menu"]')!;
    row.focus();
    press(row, 'ArrowRight');
    await flushPromises();
    const submenu = panel('.account-menu-languages')!;
    const entries = Array.from(submenu.querySelectorAll<HTMLElement>('[role="menuitemradio"]'));
    expect(entries.map((e) => e.querySelector('[lang]')!.getAttribute('lang'))).toEqual(['fr', 'en', 'de']);
    expect(entries[0].getAttribute('aria-checked')).toBe('true');
    expect(document.activeElement).toBe(entries[0]);

    press(submenu, 'Escape');
    await flushPromises();
    expect(panel('.account-menu-languages')).toBeNull();
    expect(panel('.account-menu-panel')).not.toBeNull();
    expect(document.activeElement).toBe(row);
  });
});

describe('AccountMenu — me déconnecter de tous mes appareils', () => {
  const who = { display_name: 'Marie Curie', email: 'marie@example.fr', is_admin: false };
  const everywhere = () => Array.from(panel()?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])
    .find((item) => item.textContent?.includes('Me déconnecter de tous mes appareils'));

  async function open() {
    wrapper = mount(AccountMenu, { props: { whoAmI: who }, attachTo: document.body });
    await wrapper.find('button').trigger('click');
    await flushPromises();
  }

  it('suit « Se déconnecter » et demande confirmation avant d\'agir', async () => {
    await open();
    const items = Array.from(panel()!.querySelectorAll<HTMLElement>('[role="menuitem"]')).map((item) => item.textContent?.trim());
    expect(items.slice(-2)).toEqual(['Se déconnecter', 'Me déconnecter de tous mes appareils']);

    everywhere()!.click();
    await flushPromises();
    const dialog = document.body.querySelector<HTMLElement>('[role="alertdialog"]');
    expect(dialog?.textContent).toContain('sur cet appareil et sur tous les autres');
    expect((fetch as ReturnType<typeof vi.fn>).mock.calls.some(([url]) => String(url).includes('logout-everywhere'))).toBe(false);

    // Annuler : rien n'est envoyé.
    Array.from(dialog!.querySelectorAll<HTMLButtonElement>('button')).find((b) => b.textContent?.trim() === 'Annuler')!.click();
    await flushPromises();
    expect(document.body.querySelector('[role="alertdialog"]')).toBeNull();
    expect((fetch as ReturnType<typeof vi.fn>).mock.calls.some(([url]) => String(url).includes('logout-everywhere'))).toBe(false);
  });

  it('confirmé, envoie la demande puis revient à l\'écran de connexion', async () => {
    const location = { href: '/emploi-du-temps' };
    const original = Object.getOwnPropertyDescriptor(window, 'location');
    Object.defineProperty(window, 'location', { value: location, configurable: true });
    onTestFinished(() => { if (original) Object.defineProperty(window, 'location', original); });
    sessionStorage.setItem('skolastix.llm', 'conversation');
    const baseFetch = fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>;
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => (String(url).includes('logout-everywhere')
      ? new Response(JSON.stringify({ status: 'success' }), { status: 200 })
      : baseFetch(url, init)));
    vi.stubGlobal('fetch', fetchMock);
    await open();
    everywhere()!.click();
    await flushPromises();
    Array.from(document.body.querySelectorAll<HTMLButtonElement>('[role="alertdialog"] button'))
      .find((b) => b.textContent?.trim() === 'Me déconnecter partout')!.click();
    await flushPromises();

    const call = fetchMock.mock.calls.find(([url]) => String(url).includes('/api/auth/logout-everywhere'));
    expect(call?.[1]?.method).toBe('POST');
    expect(location.href).toBe('/login');
    expect(sessionStorage.getItem('skolastix.llm')).toBeNull();
  });

  it('est absent de l\'instance de démonstration (compte partagé)', async () => {
    const demo = useDemoInstance();
    demo.value = true;
    try {
      await open();
      expect(everywhere()).toBeUndefined();
    } finally {
      demo.value = false;
    }
  });
});

describe('DatabaseSwitcher', () => {
  const summary = (slug: string, school: string, uai: string, year: string, label: string) => ({
    slug, label, school_year: year, schools: [{ name: school, uai }],
  });

  function wire(body: unknown) {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => (url === '/api/instance/my-databases' ? jsonResponse(body) : jsonResponse({}))));
  }

  beforeEach(() => {
    document.cookie = 'skolastix_db=jj-2026; path=/';
    resetTabDatabaseForTests();
    resetUnsavedChangesForTests();
  });

  async function open() {
    wrapper = mount(DatabaseSwitcher, { attachTo: document.body });
    await flushPromises();
    await wrapper.find('button').trigger('click');
    await flushPromises();
  }

  it('affiche la base ouverte : établissement, année et nom', async () => {
    wire({ databases: [summary('jj-2026', 'Collège Jean Jaurès', '0751234A', '2026', 'Emploi du temps')], local_identity: false });
    wrapper = mount(DatabaseSwitcher, { attachTo: document.body });
    await flushPromises();
    const text = wrapper.find('.database-switcher-text').text();
    expect(text).toContain('Collège Jean Jaurès');
    expect(text).toContain('2026-2027');
    expect(text).toContain('Emploi du temps');
    expect(wrapper.find('.database-switcher-badge').text()).toBe('JJ');
  });

  it('compte local : une seule base, et le menu explique pourquoi', async () => {
    wire({ databases: [summary('jj-2026', 'Collège Jean Jaurès', '0751234A', '2026', 'Emploi du temps')], local_identity: true });
    await open();
    expect(panel()!.textContent).toContain('Votre mot de passe ne vaut que pour cette base');
    expect(panel()!.textContent).not.toContain('Toutes mes bases');
    const entry = panel()!.querySelector('[role="menuitemradio"]')!;
    expect(entry.getAttribute('aria-checked')).toBe('true');
  });

  it('regroupe par établissement et ouvre une autre base sur le même écran, sans la fiche', async () => {
    wire({
      databases: [
        summary('jj-2026', 'Collège Jean Jaurès', '0751234A', '2026', 'Emploi du temps'),
        summary('jj-2027', 'Collège Jean Jaurès', '0751234A', '2027', 'Préparation'),
        summary('vh-2026', 'Lycée Victor Hugo', '0759876B', '2026', 'Emploi du temps'),
      ],
      local_identity: false,
    });
    const assigned: string[] = [];
    vi.stubGlobal('location', { pathname: '/timetable_root/timetable_viewer', search: '?ids=4', set href(v: string) { assigned.push(v); }, get href() { return ''; } });
    await open();
    const groups = Array.from(panel()!.querySelectorAll('.database-switcher-group')).map((g) => g.textContent);
    expect(groups[0]).toContain('Collège Jean Jaurès');
    expect(groups[1]).toContain('Lycée Victor Hugo');
    expect(panel()!.querySelector('.database-switcher-search')).toBeNull(); // pas de recherche sous 8 bases

    const target = Array.from(panel()!.querySelectorAll<HTMLButtonElement>('[role="menuitemradio"]'))
      .find((entry) => entry.textContent?.includes('Préparation'))!;
    target.click();
    await flushPromises();
    expect(document.cookie).toContain('skolastix_db=jj-2027');
    expect(assigned).toEqual(['/timetable_root/timetable_viewer']);
  });

  it('propose une recherche au-delà de 7 bases', async () => {
    wire({
      databases: Array.from({ length: 8 }, (_, i) => summary(`b${i}`, `Collège ${i}`, `075000${i}A`, '2026', 'Emploi du temps')),
      local_identity: false,
    });
    await open();
    expect(panel()!.querySelector('.database-switcher-search input')).not.toBeNull();
    expect(document.activeElement).toBe(panel()!.querySelector('.database-switcher-search input'));
  });
});

describe('DatabaseChangedBanner', () => {
  beforeEach(() => {
    document.cookie = 'skolastix_db=jj-2026; path=/';
    resetTabDatabaseForTests();
  });

  it('apparaît quand un autre onglet change de base, et « Revenir à cette base » remet la base de l\'onglet', async () => {
    wrapper = mount(DatabaseChangedBanner, { props: { databaseName: 'Collège Jean Jaurès' }, attachTo: document.body });
    expect(wrapper.find('.database-changed-banner').exists()).toBe(false);

    document.cookie = 'skolastix_db=vh-2026; path=/'; // un autre onglet
    window.dispatchEvent(new Event('focus'));
    await flushPromises();
    expect(wrapper.find('.database-changed-banner').text()).toContain('Collège Jean Jaurès');

    await wrapper.find('button').trigger('click');
    await flushPromises();
    expect(document.cookie).toContain('skolastix_db=jj-2026');
    expect(wrapper.find('.database-changed-banner').exists()).toBe(false);
  });
});
