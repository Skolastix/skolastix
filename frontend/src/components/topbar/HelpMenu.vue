<!--
  Menu « Aide » de la barre du haut (specs/spec.md, « Aide et forum ») : aide sur l'écran affiché
  (clé `guide` des menus, ui.json), guide en ligne, forum, nouveautés, et en pied la version et la base
  à recopier dans un message du forum. Adresses : src/externalLinks.ts, jamais recopiées ici.
-->
<template>
  <PopoverMenu :label="$gettext('Aide')" trigger-class="topbar-help-trigger" panel-class="help-menu-panel">
    <template #trigger>
      <BaseIcon name="help-circle" />
      <span class="topbar-help-label">{{ $gettext('Aide') }}</span>
      <BaseIcon name="chevron-down" class="topbar-help-chevron" />
    </template>

    <template #default="{ close }">
      <template v-if="helpTarget">
        <div class="popover-menu-section" role="presentation">{{ $gettext('Sur cet écran') }}</div>
        <a role="menuitem" tabindex="-1" class="popover-menu-item" :href="guideUrl(helpTarget)" target="_blank" rel="noopener" @click="close()">
          <BaseIcon name="book-open" />
          <span class="popover-menu-item-text">
            <span>{{ screenTitle ? $gettext('Aide sur « %{screen} »', { screen: screenTitle }) : $gettext('Aide sur cet écran') }}</span>
            <small>{{ guideName(helpTarget) }}</small>
          </span>
          <span class="popover-menu-item-end"><BaseIcon name="external-link" /></span>
          <span class="sr-only">{{ $gettext('(nouvel onglet)') }}</span>
        </a>
        <div class="popover-menu-separator" role="separator"></div>
      </template>

      <a role="menuitem" tabindex="-1" class="popover-menu-item" :href="guideUrl(GUIDE_PAGES.schoolHead)" target="_blank" rel="noopener" @click="close()">
        <BaseIcon name="book-open" />
        <span class="popover-menu-item-text">{{ $gettext('Guide de l\'utilisateur') }}</span>
        <span class="popover-menu-item-end"><BaseIcon name="external-link" /></span>
        <span class="sr-only">{{ $gettext('(nouvel onglet)') }}</span>
      </a>
      <!-- Guide des petits écrans : sur téléphone seulement (règle CSS ci-dessous). -->
      <a role="menuitem" tabindex="-1" class="popover-menu-item help-menu-phone-only" :href="guideUrl(GUIDE_PAGES.tabletAndPhone)" target="_blank" rel="noopener" @click="close()">
        <BaseIcon name="book-open" />
        <span class="popover-menu-item-text">{{ $gettext('Sur tablette et téléphone') }}</span>
        <span class="popover-menu-item-end"><BaseIcon name="external-link" /></span>
        <span class="sr-only">{{ $gettext('(nouvel onglet)') }}</span>
      </a>
      <a role="menuitem" tabindex="-1" class="popover-menu-item" :href="FORUM_URL" target="_blank" rel="noopener" @click="close()">
        <BaseIcon name="message-circle" />
        <span class="popover-menu-item-text">
          <span>{{ $gettext('Forum d\'entraide') }}</span>
          <small>{{ $gettext('Poser une question, proposer une idée') }}</small>
        </span>
        <span class="popover-menu-item-end"><BaseIcon name="external-link" /></span>
        <span class="sr-only">{{ $gettext('(nouvel onglet)') }}</span>
      </a>
      <a role="menuitem" tabindex="-1" class="popover-menu-item" :href="NEWS_URL" target="_blank" rel="noopener" @click="close()">
        <BaseIcon name="megaphone" />
        <span class="popover-menu-item-text">{{ $gettext('Nouveautés') }}</span>
        <span class="popover-menu-item-end"><BaseIcon name="external-link" /></span>
        <span class="sr-only">{{ $gettext('(nouvel onglet)') }}</span>
      </a>

      <div class="popover-menu-separator" role="separator"></div>
      <div class="help-menu-footer">
        <span class="help-menu-version">{{ supportLine }}</span>
        <button type="button" role="menuitem" tabindex="-1" class="help-menu-copy" @click="copySupportInfo(close)">
          <BaseIcon name="copy" />{{ $gettext('Copier') }}
        </button>
      </div>
    </template>
  </PopoverMenu>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import PopoverMenu from '../PopoverMenu.vue';
import BaseIcon from '../BaseIcon.vue';
import { $gettext } from '../../i18n';
import { FORUM_URL, GUIDE_PAGES, NEWS_URL, appVersion, guideUrl } from '../../externalLinks';
import { useNotificationStore } from '../../stores/notifications';

const props = defineProps<{
  /** Page du guide (et ancre) de l'écran affiché, résolue par NotebooksTree.vue ; null : pas d'aide. */
  helpTarget: string | null;
  /** Titre de l'écran affiché. */
  screenTitle?: string;
  /** Base ouverte : nom technique et libellé lisible, pour le support. */
  databaseSlug: string | null;
  databaseName?: string;
}>();

const notifications = useNotificationStore();

function guideName(target: string): string {
  const page = target.split('#')[0];
  if (page === GUIDE_PAGES.tabletAndPhone) return $gettext('Guide « Sur tablette et téléphone »');
  return $gettext('Guide du chef d\'établissement');
}

const supportLine = computed(() => {
  const version = appVersion();
  const product = version ? `Skolastix ${version}` : 'Skolastix';
  return props.databaseSlug ? `${product} · ${$gettext('base « %{name} »', { name: props.databaseSlug })}` : product;
});

/** Informations utiles à un message sur le forum : version, base, navigateur. */
async function copySupportInfo(close: (restoreFocus?: boolean) => void) {
  // Libellés traduits hors des gabarits de chaîne : l'extracteur n'y lit pas les appels imbriqués.
  const databaseLabel = $gettext('Base');
  const browserLabel = $gettext('Navigateur');
  const database = props.databaseName ? `${props.databaseName} (${props.databaseSlug})` : props.databaseSlug || '?';
  const lines = [
    `Skolastix ${appVersion() || '?'}`,
    `${databaseLabel} : ${database}`,
    `${browserLabel} : ${navigator.userAgent}`,
  ];
  close(true);
  try {
    await navigator.clipboard.writeText(lines.join('\n'));
    notifications.showNotification('success', $gettext('Informations copiées : collez-les dans votre message sur le forum.'));
  } catch {
    notifications.showNotification('error', $gettext('Copie impossible dans ce navigateur.'));
  }
}
</script>

<style>
/* Non scopé : le bouton et le panneau sont rendus par PopoverMenu (panneau téléporté). */
.topbar-help-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: max(32px, var(--target-min));
  padding: 0 9px;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-text-secondary);
  font: inherit;
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  --icon-size: 17px;
}
.topbar-help-trigger:hover, .topbar-help-trigger[aria-expanded="true"] { background: var(--color-hover); color: var(--color-text); }
.topbar-help-chevron { --icon-size: 14px; color: var(--color-text-muted); }
/* Écran étroit : l'icône seule (même règle que les autres libellés de la barre). */
@media (max-width: 1023px) {
  .topbar-help-label, .topbar-help-chevron { display: none; }
  .topbar-help-trigger { width: max(32px, var(--target-min)); justify-content: center; padding: 0; }
}

.help-menu-panel { width: 320px; }
.help-menu-phone-only { display: none; }
@media (max-width: 639px) {
  .help-menu-panel { width: auto; }
  .help-menu-phone-only { display: flex; }
}
.help-menu-footer { display: flex; align-items: center; gap: 8px; padding: 4px 4px 2px 10px; color: var(--color-text-muted); font-size: var(--text-xs); }
.help-menu-version { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.help-menu-copy {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: var(--target-min);
  padding: 4px 8px;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-accent);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
  --icon-size: 13px;
}
.help-menu-copy:hover, .help-menu-copy:focus-visible { background: var(--color-hover); }
</style>
