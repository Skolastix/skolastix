<template>
  <div class="page-shell">
    <div class="page-card">
      <BaseLogo size="lg" class="page-logo" />
      <h1>{{ $gettext('Notifications') }}</h1>

      <p v-if="loading" class="hint">{{ $gettext('Chargement en cours...') }}</p>
      <p v-else-if="!config?.enabled" class="hint">{{ $gettext('Les notifications ne sont pas disponibles sur cette instance.') }}</p>
      <p v-else-if="!supported" class="hint">{{ $gettext('Ce navigateur ne sait pas recevoir de notifications.') }}</p>
      <template v-else>
        <p v-if="needsInstall" class="hint">
          {{ $gettext('Sur iPhone et iPad, ajoutez d\'abord Skolastix à l\'écran d\'accueil (bouton Partager, puis « Sur l\'écran d\'accueil »), puis ouvrez-le depuis son icône pour activer les notifications.') }}
        </p>
        <p v-else-if="permission === 'denied'" class="hint">
          {{ $gettext('Les notifications sont bloquées pour ce site dans les réglages du navigateur : autorisez-les, puis revenez ici.') }}
        </p>

        <section class="block">
          <h2>{{ $gettext('Cet appareil') }}</h2>
          <template v-if="thisDevice">
            <p class="hint">{{ $gettext('Cet appareil reçoit les notifications cochées :') }}</p>
            <label v-for="event in config.events" :key="event.code" class="event-row">
              <BaseCheckbox :model-value="!thisDevice.disabled_events.includes(event.code)" @update:model-value="toggleEvent(event.code, $event)" />
              {{ event.label }}
            </label>
            <div class="actions">
              <BaseButton variant="secondary" :loading="busy === 'test'" @click="test">{{ $gettext('Envoyer un essai') }}</BaseButton>
              <BaseButton variant="flat" :loading="busy === 'remove'" @click="remove(thisDevice)">{{ $gettext('Désactiver sur cet appareil') }}</BaseButton>
            </div>
          </template>
          <BaseButton v-else :disabled="needsInstall || permission === 'denied'" :loading="busy === 'subscribe'" @click="activate">
            {{ $gettext('Activer sur cet appareil') }}
          </BaseButton>
        </section>

        <section v-if="otherDevices.length" class="block">
          <h2>{{ $gettext('Autres appareils') }}</h2>
          <ul class="devices">
            <li v-for="device in otherDevices" :key="device.id">
              <span>{{ device.label || $gettext('Appareil') }}</span>
              <BaseButton variant="flat" size="sm" @click="remove(device)">{{ $gettext('Retirer') }}</BaseButton>
            </li>
          </ul>
        </section>
      </template>

      <div v-if="message" class="state-message" :class="{ error: messageIsError }" role="status">{{ message }}</div>
      <a class="back-link" href="/"><BaseIcon name="arrow-left" /> {{ $gettext('Retour à l\'application') }}</a>
    </div>
  </div>
</template>

<script setup lang="ts">
// Notifications du compte, appareil par appareil (spec.md, « Tablette et téléphone » ;
// architecture.md § 32.E). La permission du navigateur n'est demandée qu'au clic sur « Activer ».
import { computed, onMounted, ref } from 'vue';
import BaseButton from '../components/BaseButton.vue';
import BaseCheckbox from '../components/BaseCheckbox.vue';
import BaseIcon from '../components/BaseIcon.vue';
import BaseLogo from '../components/BaseLogo.vue';
import { setPageScreen } from '../composables/usePageTitle';
import { $gettext } from '../i18n';
import {
  currentPushEndpoint, fetchPushConfig, fetchPushDevices, needsHomeScreenInstall, pushSupported,
  removePushDevice, sendTestNotification, subscribeThisDevice, type PushConfig, type PushDevice,
} from '../services/pwa';

setPageScreen($gettext('Notifications'));

const loading = ref(true);
const config = ref<PushConfig | null>(null);
const devices = ref<PushDevice[]>([]);
const endpoint = ref<string | null>(null);
const busy = ref<'' | 'subscribe' | 'remove' | 'test' | 'events'>('');
const message = ref('');
const messageIsError = ref(false);
const supported = pushSupported();
const needsInstall = needsHomeScreenInstall();
const permission = ref<NotificationPermission | null>(supported ? Notification.permission : null);

const thisDevice = computed(() => devices.value.find((d) => d.endpoint === endpoint.value) || null);
const otherDevices = computed(() => devices.value.filter((d) => d.endpoint !== endpoint.value));

function say(text: string, error = false) {
  message.value = text;
  messageIsError.value = error;
}

async function refresh() {
  devices.value = await fetchPushDevices();
  endpoint.value = await currentPushEndpoint();
}

async function run(kind: typeof busy.value, action: () => Promise<void>) {
  busy.value = kind;
  say('');
  try {
    await action();
  } catch (e) {
    const denied = e instanceof Error && e.message === 'permission-denied';
    say(denied ? $gettext('Notifications refusées : rien ne sera envoyé à cet appareil.') : (e instanceof Error ? e.message : String(e)), true);
  } finally {
    busy.value = '';
    if (supported) permission.value = Notification.permission;
  }
}

const activate = () => run('subscribe', async () => {
  await subscribeThisDevice(config.value!);
  await refresh();
  say($gettext('Notifications activées sur cet appareil.'));
});

const toggleEvent = (code: string, enabled: boolean) => run('events', async () => {
  const disabled = new Set(thisDevice.value?.disabled_events || []);
  if (enabled) disabled.delete(code); else disabled.add(code);
  await subscribeThisDevice(config.value!, [...disabled]);
  await refresh();
});

const remove = (device: PushDevice) => run('remove', async () => {
  await removePushDevice(device);
  await refresh();
});

const test = () => run('test', async () => {
  await sendTestNotification();
  say($gettext('Essai envoyé : la notification arrive dans quelques secondes, si Skolastix n\'est pas au premier plan.'));
});

onMounted(async () => {
  try {
    config.value = await fetchPushConfig();
    if (config.value.enabled && supported) await refresh();
  } catch (e) {
    say(e instanceof Error ? e.message : String(e), true);
  } finally {
    loading.value = false;
  }
});
</script>

<style scoped>
.page-shell { min-height: var(--app-height); display: flex; align-items: center; justify-content: center; background: var(--color-bg-subtle); padding: var(--spacing-lg); box-sizing: border-box; }
.page-card { width: 480px; max-width: 100%; background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-container); box-shadow: var(--shadow-lg); padding: var(--spacing-xl); box-sizing: border-box; }
.page-logo { margin-bottom: var(--spacing-lg); }
h1 { font-size: var(--text-lg); font-weight: 500; color: var(--color-text-secondary); margin: 0 0 var(--spacing-md); }
h2 { font-size: var(--text-md); font-weight: 600; color: var(--color-text); margin: 0 0 var(--spacing-sm); }
.block { margin-top: var(--spacing-lg); }
.hint { font-size: var(--text-sm); color: var(--color-text-muted); margin: 0 0 var(--spacing-md); }
.event-row { display: flex; align-items: center; gap: var(--spacing-sm); min-height: var(--target-min); font-size: var(--text-md); color: var(--color-text); }
.actions { display: flex; flex-wrap: wrap; gap: var(--spacing-sm); margin-top: var(--spacing-md); }
.devices { list-style: none; margin: 0; padding: 0; }
.devices li { display: flex; align-items: center; justify-content: space-between; gap: var(--spacing-sm); min-height: var(--target-min); border-bottom: 1px solid var(--color-border); font-size: var(--text-md); }
.state-message { margin-top: var(--spacing-md); font-size: var(--text-md); color: var(--color-text); }
.state-message.error { color: var(--color-danger); }
.back-link { display: block; margin-top: var(--spacing-lg); font-size: var(--text-md); color: var(--color-accent); text-decoration: none; }
.back-link:hover { text-decoration: underline; }
</style>
