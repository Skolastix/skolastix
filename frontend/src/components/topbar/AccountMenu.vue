<!--
  Menu du compte (barre du haut, specs/spec.md « Barre du haut ») : identité, apparence (thème),
  langue en sous-menu, notifications, installation, mot de passe, console d'administration,
  déconnexion, déconnexion de tous ses appareils (après confirmation ; absente sur l'instance de
  démonstration, dont le compte est partagé). Le bouton est une pastille aux initiales.

  Sous-menu « Langue » : à côté du menu sur un écran large ; sur téléphone, à la place du menu, avec
  une ligne « ‹ Langue » pour revenir (pas de place à côté). Ouvert au clic, à Entrée ou à Flèche
  droite, jamais au seul survol ; Flèche gauche ou Échap y ramène. Chaque langue est écrite dans sa
  propre langue (attribut `lang`), suivie de son nom dans la langue de l'interface.
-->
<template>
  <ConfirmModal
    :show="confirmEverywhere"
    :title="$gettext('Me déconnecter de tous mes appareils')"
    :message="$gettext('Vous serez déconnecté partout où votre compte est ouvert : sur cet appareil et sur tous les autres (autre navigateur, tablette, téléphone, poste partagé). Il faudra vous reconnecter.')"
    :confirm-label="$gettext('Me déconnecter partout')"
    @confirm="logoutEverywhere"
    @cancel="confirmEverywhere = false"
  />
  <PopoverMenu
    ref="menuRef"
    :label="whoAmI ? $gettext('Compte : %{name}', { name: whoAmI.display_name }) : $gettext('Compte')"
    trigger-class="topbar-account-trigger"
    panel-class="account-menu-panel"
    @close="onMenuClose"
  >
    <template #trigger>
      <span class="topbar-account-avatar" aria-hidden="true">{{ initials }}</span>
      <BaseIcon name="chevron-down" class="topbar-account-chevron" />
    </template>

    <template #default="{ close, ownerId }">
      <!-- Téléphone : la liste des langues remplace le menu. -->
      <template v-if="languageOpen && stacked">
        <button type="button" role="menuitem" tabindex="-1" class="popover-menu-item account-menu-back" @click="closeLanguages(true)" @keydown="onBackKeydown">
          <BaseIcon name="chevron-left" />{{ $gettext('Langue') }}
        </button>
        <div class="popover-menu-separator" role="separator"></div>
        <div role="group" :aria-label="$gettext('Langue')">
          <button
            v-for="option in languageOptions"
            :key="option.code"
            type="button"
            role="menuitemradio"
            tabindex="-1"
            class="popover-menu-item account-menu-language"
            :aria-checked="option.code === language ? 'true' : 'false'"
            @click="chooseLanguage(option.code, close)"
            @keydown="onStackedLanguageKeydown"
          >
            <span class="popover-menu-item-text account-menu-language-text">
              <span :lang="option.code">{{ option.label }}</span>
              <small v-if="option.translated">{{ option.translated }}</small>
            </span>
            <span v-if="option.code === language" class="popover-menu-item-end"><BaseIcon name="check" /></span>
          </button>
        </div>
      </template>

      <template v-else>
        <div class="account-menu-identity">
          <span class="topbar-account-avatar account-menu-avatar" aria-hidden="true">{{ initials }}</span>
          <span class="account-menu-identity-text">
            <span class="account-menu-name">{{ whoAmI?.display_name || '…' }}</span>
            <span v-if="whoAmI?.email" class="account-menu-email">{{ whoAmI.email }}</span>
          </span>
        </div>
        <div class="popover-menu-separator" role="separator"></div>

        <div class="account-menu-row" role="group" :aria-label="$gettext('Apparence')">
          <span class="account-menu-row-label" aria-hidden="true">{{ $gettext('Apparence') }}</span>
          <span class="account-menu-segmented">
            <button
              v-for="option in themeOptions"
              :key="option.value"
              type="button"
              role="menuitemradio"
              tabindex="-1"
              :aria-checked="option.value === theme ? 'true' : 'false'"
              :class="{ active: option.value === theme }"
              @click="setTheme(option.value)"
            ><BaseIcon :name="option.icon" />{{ option.label }}</button>
          </span>
        </div>

        <button
          ref="languageRowRef"
          type="button"
          role="menuitem"
          tabindex="-1"
          class="popover-menu-item"
          aria-haspopup="menu"
          :aria-expanded="languageOpen ? 'true' : 'false'"
          @click="toggleLanguages"
          @keydown="onLanguageRowKeydown"
        >
          <BaseIcon name="globe" />
          <span class="popover-menu-item-text">{{ $gettext('Langue') }}</span>
          <span class="popover-menu-item-end">{{ currentLanguageLabel }}<BaseIcon name="chevron-right" /></span>
        </button>

        <div class="popover-menu-separator" role="separator"></div>
        <!-- Notifications de l'appareil (architecture.md § 32.E) : seulement si l'instance les propose. -->
        <a v-if="pushAvailable" role="menuitem" tabindex="-1" class="popover-menu-item" href="/notifications">
          <BaseIcon name="bell" /><span class="popover-menu-item-text">{{ $gettext('Notifications') }}</span>
        </a>
        <!-- Installer Skolastix comme application (architecture.md § 32.D) ; absent une fois installé. -->
        <button v-if="!appInstalled" type="button" role="menuitem" tabindex="-1" class="popover-menu-item" @click="onInstallApp(close)">
          <BaseIcon name="download" /><span class="popover-menu-item-text">{{ $gettext('Installer l\'application') }}</span>
        </button>
        <!-- Instance de démonstration : le compte est partagé, son mot de passe ne se change pas. -->
        <a v-if="!demoInstance" role="menuitem" tabindex="-1" class="popover-menu-item" href="/password-change">
          <BaseIcon name="key" /><span class="popover-menu-item-text">{{ $gettext('Changer mon mot de passe') }}</span>
        </a>

        <template v-if="whoAmI?.is_admin">
          <div class="popover-menu-separator" role="separator"></div>
          <a role="menuitem" tabindex="-1" class="popover-menu-item" href="/admin">
            <BaseIcon name="shield" /><span class="popover-menu-item-text">{{ $gettext('Console d\'administration') }}</span>
          </a>
        </template>

        <div class="popover-menu-separator" role="separator"></div>
        <button type="button" role="menuitem" tabindex="-1" class="popover-menu-item" @click="logout">
          <BaseIcon name="log-out" /><span class="popover-menu-item-text">{{ $gettext('Se déconnecter') }}</span>
        </button>
        <!-- Toutes les sessions du compte, celle-ci comprise (User.session_epoch, architecture.md § 17.D). -->
        <button v-if="!demoInstance" type="button" role="menuitem" tabindex="-1" class="popover-menu-item" @click="askLogoutEverywhere(close)">
          <BaseIcon name="monitor-smartphone" /><span class="popover-menu-item-text">{{ $gettext('Me déconnecter de tous mes appareils') }}</span>
        </button>
      </template>

      <!-- Écran large : sous-menu à côté du menu, rattaché à lui pour le clic extérieur. -->
      <Teleport to="body">
        <div
          v-if="languageOpen && !stacked"
          ref="languagePanelRef"
          class="popover-menu-panel account-menu-languages"
          role="menu"
          :aria-label="$gettext('Langue')"
          :data-popover-owner="ownerId"
          :style="languageStyle"
          @keydown="onLanguagePanelKeydown"
        >
          <button
            v-for="option in languageOptions"
            :key="option.code"
            type="button"
            role="menuitemradio"
            tabindex="-1"
            class="popover-menu-item account-menu-language"
            :aria-checked="option.code === language ? 'true' : 'false'"
            @click="chooseLanguage(option.code, close)"
          >
            <span class="popover-menu-item-text account-menu-language-text">
              <span :lang="option.code">{{ option.label }}</span>
              <small v-if="option.translated">{{ option.translated }}</small>
            </span>
            <span v-if="option.code === language" class="popover-menu-item-end"><BaseIcon name="check" /></span>
          </button>
        </div>
      </Teleport>
    </template>
  </PopoverMenu>
</template>

<script setup lang="ts">
import { computed, nextTick, ref } from 'vue';
import PopoverMenu from '../PopoverMenu.vue';
import BaseIcon from '../BaseIcon.vue';
import ConfirmModal from '../ConfirmModal.vue';
import { $gettext, changeLanguage, language, languages } from '../../i18n';
import { logoutEverywhere as requestLogoutEverywhere, saveLanguage } from '../../services/api';
import { fetchPushConfig, installApp, isInstalled } from '../../services/pwa';
import { useDemoInstance } from '../../composables/useDemoInstance';
import { useFloatingDropdown } from '../../composables/useFloatingDropdown';
import { useTheme, type Theme } from '../../composables/useTheme';
import { useViewport } from '../../composables/useViewport';
import { useNotificationStore } from '../../stores/notifications';

const props = defineProps<{
  whoAmI: { display_name: string; email: string | null; is_admin: boolean } | null;
}>();

const menuRef = ref<InstanceType<typeof PopoverMenu> | null>(null);
const { theme, setTheme } = useTheme();
const { isPhone } = useViewport();
const demoInstance = useDemoInstance();
const notifications = useNotificationStore();
const appInstalled = isInstalled();
const pushAvailable = ref(false);
fetchPushConfig().then((config) => { pushAvailable.value = config.enabled; }).catch(() => undefined);

/** Deux lettres du nom affiché (prénom et nom), ou une icône de repli. */
const initials = computed(() => {
  const words = (props.whoAmI?.display_name || '').split(/[\s\-]+/).filter(Boolean);
  if (!words.length) return '?';
  return (words.length >= 2 ? words[0][0] + words[words.length - 1][0] : words[0].slice(0, 2)).toLocaleUpperCase();
});

const themeOptions = computed<{ value: Theme; label: string; icon: string }[]>(() => [
  { value: 'light', label: $gettext('Clair'), icon: 'sun' },
  { value: 'dark', label: $gettext('Sombre'), icon: 'moon' },
  // Thème `strict` des feuilles de style : fort contraste, angles droits.
  { value: 'strict', label: $gettext('Contrasté'), icon: 'contrast' },
]);

// ---------- Langue ----------
const languageOpen = ref(false);
const stacked = isPhone; // téléphone : la liste remplace le menu
const languageRowRef = ref<HTMLElement | null>(null);
const languagePanelRef = ref<HTMLElement | null>(null);
const wideLanguageOpen = computed(() => languageOpen.value && !stacked.value);
const { dropdownStyle: languageStyle } = useFloatingDropdown(languageRowRef, languagePanelRef, wideLanguageOpen, {
  placement: 'left-start', matchAnchorWidth: false, fitViewportHeight: true,
});

const currentLanguageLabel = computed(() => languages.value[language.value] || language.value);

/** Langues proposées : nom dans la langue elle-même, puis dans celle de l'interface s'il diffère. */
const languageOptions = computed(() => {
  let names: Intl.DisplayNames | null = null;
  try {
    names = new Intl.DisplayNames([language.value], { type: 'language' });
  } catch {
    names = null;
  }
  return Object.entries(languages.value).map(([code, label]) => {
    const inInterface = names?.of(code) ?? '';
    const translated = inInterface && inInterface.toLocaleLowerCase() !== label.toLocaleLowerCase()
      ? inInterface.charAt(0).toLocaleUpperCase() + inInterface.slice(1)
      : '';
    return { code, label, translated };
  });
});

function languageItems(): HTMLElement[] {
  const root = stacked.value ? menuRef.value?.panelRef : languagePanelRef.value;
  return Array.from(root?.querySelectorAll<HTMLElement>('.account-menu-language') ?? []);
}

async function openLanguages() {
  languageOpen.value = true;
  await nextTick();
  await nextTick(); // positionnement du panneau (useFloatingDropdown)
  const entries = languageItems();
  (entries.find((item) => item.getAttribute('aria-checked') === 'true') ?? entries[0])?.focus({ preventScroll: true });
}

async function closeLanguages(restoreFocus = false) {
  languageOpen.value = false;
  if (!restoreFocus) return;
  await nextTick();
  languageRowRef.value?.focus({ preventScroll: true });
}

function toggleLanguages() {
  if (languageOpen.value) closeLanguages(true);
  else openLanguages();
}

function onLanguageRowKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowRight') {
    event.preventDefault();
    openLanguages();
  }
}

function moveWithin(event: KeyboardEvent, entries: HTMLElement[]): boolean {
  const current = entries.indexOf(document.activeElement as HTMLElement);
  const step = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0;
  if (step) {
    entries[(current + step + entries.length) % entries.length]?.focus({ preventScroll: true });
    return true;
  }
  if (event.key === 'Home' || event.key === 'End') {
    entries[event.key === 'Home' ? 0 : entries.length - 1]?.focus({ preventScroll: true });
    return true;
  }
  return false;
}

/** Sous-menu à côté du menu (téléporté : ses touches ne remontent pas au menu principal). */
function onLanguagePanelKeydown(event: KeyboardEvent) {
  if (moveWithin(event, languageItems())) {
    event.preventDefault();
  } else if (event.key === 'ArrowLeft' || event.key === 'Escape') {
    event.preventDefault();
    event.stopPropagation();
    closeLanguages(true);
  } else if (event.key === 'Tab') {
    languageOpen.value = false;
    menuRef.value?.close(true);
  }
}

/** Téléphone : Flèche gauche et Échap reviennent au menu, au lieu de le fermer. */
function onStackedLanguageKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowLeft' || event.key === 'Escape') {
    event.preventDefault();
    closeLanguages(true);
  }
}

function onBackKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' || event.key === 'ArrowLeft') {
    event.preventDefault();
    closeLanguages(true);
  }
}

async function chooseLanguage(code: string, close: (restoreFocus?: boolean) => void) {
  languageOpen.value = false;
  close(true);
  if (code !== language.value) await changeLanguage(code, saveLanguage);
}

function onMenuClose() {
  languageOpen.value = false;
}

// ---------- Actions ----------
async function onInstallApp(close: (restoreFocus?: boolean) => void) {
  close(true);
  const howTo = await installApp();
  if (howTo) notifications.showNotification('info', howTo, { action: { label: $gettext('Compris'), handler: () => undefined } });
}

/** Après toute déconnexion : données de session de l'interface (conversation de l'assistant, module
 * llm_base) effacées, retour à l'écran de connexion. */
function leaveToLogin() {
  sessionStorage.clear();
  window.location.href = '/login';
}

async function logout() {
  try {
    await fetch('/api/auth/logout', { method: 'POST' });
  } finally {
    leaveToLogin();
  }
}

// « Me déconnecter de tous mes appareils » : demande d'abord confirmation (le menu se ferme).
const confirmEverywhere = ref(false);

function askLogoutEverywhere(close: (restoreFocus?: boolean) => void) {
  close(false);
  confirmEverywhere.value = true;
}

async function logoutEverywhere() {
  confirmEverywhere.value = false;
  try {
    await requestLogoutEverywhere();
  } catch (error) {
    // Refus (instance de démonstration, base indisponible) : on reste connecté, le message dit pourquoi.
    notifications.showError(error, $gettext('La déconnexion de tous vos appareils a échoué.'));
    return;
  }
  leaveToLogin();
}
</script>

<style>
/* Non scopé : le bouton et les panneaux sont rendus par PopoverMenu (panneaux téléportés). */
.topbar-account-trigger {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  min-height: max(32px, var(--target-min));
  padding: 2px 6px 2px 2px;
  border: 1px solid transparent;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--color-text-muted);
  font: inherit;
  cursor: pointer;
}
.topbar-account-trigger:hover, .topbar-account-trigger[aria-expanded="true"] { background: var(--color-hover); }
.topbar-account-chevron { --icon-size: 14px; }
.topbar-account-avatar {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--color-accent-subtle);
  color: var(--color-on-accent-subtle);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  flex-shrink: 0;
}
@media (max-width: 639px) {
  .topbar-account-chevron { display: none; }
  .topbar-account-trigger { padding: 2px; justify-content: center; min-width: var(--target-min); }
}

.account-menu-panel { width: 340px; }
@media (max-width: 639px) { .account-menu-panel { width: auto; } }

.account-menu-identity { display: flex; align-items: center; gap: 10px; padding: 8px 10px 9px; }
.account-menu-avatar { width: 36px; height: 36px; font-size: 13px; }
.account-menu-identity-text { display: flex; flex-direction: column; min-width: 0; }
.account-menu-name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.account-menu-email { color: var(--color-text-muted); font-size: var(--text-xs); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.account-menu-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 5px 10px; }
.account-menu-row-label { color: var(--color-text-secondary); font-size: var(--text-xs); }
.account-menu-segmented { display: inline-flex; border: 1px solid var(--color-border-strong); border-radius: var(--radius-control); overflow: hidden; }
.account-menu-segmented button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: var(--target-min);
  padding: 4px 8px;
  border: none;
  border-left: 1px solid var(--color-border-strong);
  background: transparent;
  color: var(--color-text-secondary);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
  --icon-size: 13px;
}
.account-menu-segmented button:first-child { border-left: none; }
.account-menu-segmented button:hover, .account-menu-segmented button:focus-visible { background: var(--color-hover); }
.account-menu-segmented button:focus-visible { outline-offset: -2px; }
.account-menu-segmented button.active { background: var(--color-accent-subtle); color: var(--color-on-accent-subtle); font-weight: 600; }

.account-menu-languages { min-width: 200px; max-width: 260px; }
.account-menu-language-text { flex-direction: row; align-items: baseline; gap: 8px; }
.account-menu-back { font-weight: 600; }
</style>
