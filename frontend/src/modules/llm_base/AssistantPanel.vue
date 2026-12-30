<template>
  <!-- Panneau latéral droit de l'assistant (spec §7) : pleine hauteur, largeur réglable par la
       poignée commune (bordure gauche), l'écran se resserre au lieu de passer dessous. -->
  <Transition name="assistant-slide">
    <aside
      v-if="assistant.open"
      class="assistant-panel"
      :style="{ width: `${assistant.width}px` }"
      :aria-label="$gettext('Assistant IA')"
    >
      <ResizeHandle edge="left" :dragging="dragging" @start="startResize" />

      <header class="assistant-header">
        <span class="assistant-title">
          <BaseIcon name="sparkles" class="assistant-mark" aria-hidden="true" />{{ $gettext('Assistant IA') }}
          <!-- Statut de la fonctionnalité, annoncé avec le titre (texte, pas seulement une couleur). -->
          <span class="assistant-experimental">{{ $gettext('Fonctionnalité expérimentale') }}</span>
        </span>
        <span class="assistant-spacer"></span>
        <button
          v-if="assistant.entries.length"
          type="button"
          class="assistant-icon-btn"
          :title="$gettext('Effacer la conversation')"
          :aria-label="$gettext('Effacer la conversation')"
          :disabled="assistant.busy"
          @click="clearConversation"
        ><BaseIcon name="trash" /></button>
        <button type="button" class="assistant-icon-btn" :title="$gettext('Fermer')" :aria-label="$gettext('Fermer')" @click="assistant.open = false"><BaseIcon name="x" /></button>
      </header>

      <div v-if="contextLine" class="assistant-context">{{ contextLine }}</div>

      <!-- Configuration absente ou compte sans accès (spec §6.G). -->
      <div v-if="blocked" class="assistant-body">
        <div class="assistant-setup">
          <template v-if="assistant.statusError">
            <p class="assistant-setup-title">{{ $gettext("L'assistant est indisponible") }}</p>
            <p>{{ assistant.statusError }}</p>
          </template>
          <template v-else-if="assistant.status && !assistant.status.allowed">
            <p class="assistant-setup-title">{{ $gettext("L'assistant n'est pas ouvert à votre compte") }}</p>
            <p>{{ $gettext("Demandez à l'administrateur de la base de vous ajouter au groupe « Assistant ».") }}</p>
          </template>
          <template v-else>
            <p class="assistant-setup-title">{{ $gettext("L'assistant n'est pas configuré") }}</p>
            <template v-if="assistant.status?.is_admin">
              <p>{{ $gettext("Renseignez les trois paramètres système de cette base : adresse du service, clé d'accès et modèle.") }}</p>
              <a href="#" class="assistant-link" @click.prevent="openSettings"><BaseIcon name="cog" aria-hidden="true" />{{ $gettext('Ouvrir les paramètres système') }}</a>
            </template>
            <p v-else>{{ $gettext("Demandez à l'administrateur de la base de renseigner l'adresse du service, la clé d'accès et le modèle dans les paramètres système.") }}</p>
            <div class="assistant-warning">
              <BaseIcon name="shield" class="assistant-warning-icon" aria-hidden="true" />
              <span>{{ $gettext("Le modèle reçoit des données personnelles d'élèves, de leurs responsables et des personnels. Il doit être hébergé sur une infrastructure qualifiée SecNumCloud et convenir, au regard du RGPD et de la sécurité, au traitement de ces données. Albert, la plateforme de la DINUM, répond à ces exigences.") }}</span>
            </div>
            <a :href="PROVIDER_GUIDE_URL" class="assistant-link" target="_blank" rel="noopener noreferrer"><BaseIcon name="external-link" aria-hidden="true" />{{ $gettext('Choisir un fournisseur conforme') }}</a>
            <p v-if="assistant.status?.is_admin" class="assistant-note">{{ $gettext('Réservé aux administrateurs de la base.') }}</p>
          </template>
        </div>
      </div>

      <template v-else>
        <div ref="bodyRef" class="assistant-body" aria-live="polite">
          <template v-if="!assistant.entries.length">
            <p class="assistant-empty">
              {{ $gettext("Posez une question sur les données de l'établissement ou sur le fonctionnement du logiciel.") }}
            </p>
            <!-- Information des utilisateurs (RGPD ; audit d'architecture, SEC-5 point 8) : ce qui
                 part chez le fournisseur du modèle. Rappelée en bref dans le pied du panneau. -->
            <p class="assistant-privacy">
              <BaseIcon name="info" aria-hidden="true" />
              <span>{{ privacyNotice }}</span>
            </p>
          </template>
          <template v-for="(entry, index) in assistant.entries" :key="entry.id">
            <!-- Actions sous les bulles (visibles au survol ou au focus clavier) : modifier une
                 question, réessayer après une erreur, copier une réponse. -->
            <div v-if="entry.kind === 'user'" class="assistant-turn assistant-turn-user" :class="{ editing: editingTurn && editingTurn === entry.turn }">
              <div class="assistant-msg-user">{{ entry.text }}</div>
              <div v-if="entry.turn && !assistant.busy" class="assistant-actions">
                <button type="button" class="assistant-action" :title="$gettext('Modifier la question')" :aria-label="$gettext('Modifier la question')" @click="startEdit(entry)"><BaseIcon name="edit" /></button>
              </div>
            </div>
            <div v-else-if="entry.kind === 'trace'" class="assistant-trace"><BaseIcon name="database" aria-hidden="true" />{{ entry.text }}</div>
            <div v-else-if="entry.kind === 'error'" class="assistant-turn">
              <div class="assistant-error">{{ entry.text }}</div>
              <div v-if="entry.turn && index === assistant.entries.length - 1 && !assistant.busy" class="assistant-actions assistant-actions-visible">
                <button type="button" class="assistant-action assistant-action-labelled" @click="retry(entry)"><BaseIcon name="refresh" aria-hidden="true" />{{ $gettext('Réessayer') }}</button>
              </div>
            </div>
            <div v-else class="assistant-turn">
              <ChatMarkdown class="assistant-msg-ai" :text="entry.text" :resolve-link="resolveLink" />
              <div class="assistant-actions">
                <button
                  type="button"
                  class="assistant-action"
                  :title="copiedId === entry.id ? $gettext('Copié') : $gettext('Copier la réponse')"
                  :aria-label="$gettext('Copier la réponse')"
                  @click="copy(entry)"
                ><BaseIcon :name="copiedId === entry.id ? 'check' : 'copy'" /></button>
              </div>
            </div>
          </template>
          <div v-if="assistant.busy" class="assistant-busy">{{ $gettext("L'assistant réfléchit…") }}</div>
        </div>

        <div v-if="editingTurn" class="assistant-editing">
          <BaseIcon name="edit" aria-hidden="true" />
          <span>{{ $gettext('Modification de la question : la suite de la conversation sera effacée.') }}</span>
          <button type="button" class="assistant-editing-cancel" @click="cancelEdit">{{ $gettext('Annuler') }}</button>
        </div>
        <form class="assistant-input" @submit.prevent="send">
          <textarea
            ref="inputRef"
            v-model="draft"
            rows="2"
            :placeholder="$gettext('Posez une question…')"
            :aria-label="$gettext('Votre question')"
            @keydown.enter.exact.prevent="send"
            @keydown.esc="cancelEdit"
          ></textarea>
          <button type="submit" class="assistant-send" :disabled="assistant.busy || !draft.trim()" :title="$gettext('Envoyer')" :aria-label="$gettext('Envoyer')"><BaseIcon name="send" /></button>
        </form>
        <footer class="assistant-footer">
          {{ footerText }}
        </footer>
      </template>
    </aside>
  </Transition>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue';
import ResizeHandle from '../../components/ResizeHandle.vue';
import BaseIcon from '../../components/BaseIcon.vue';
import { useResizableWidth } from '../../composables/useDragResize';
import { getAppHost } from '../registry';
import { $gettext } from '../../i18n';
import { downloadReport } from '../../services/api';
import ChatMarkdown, { type ResolvedLink } from './ChatMarkdown';
import { assistant, clearConversation, MAX_PANEL_RATIO, MIN_PANEL_WIDTH } from './state';
import { ask, currentScreenContext, restartFrom } from './conversation';
import { copyAnswer } from './copy';
import type { Entry } from './state';
import { loadScreens, resolveInternalLink, screenIcon, type Screen } from './screens';
import { PROVIDER_GUIDE_URL } from './links';

const host = getAppHost();
const draft = ref('');
const bodyRef = ref<HTMLElement | null>(null);
const inputRef = ref<HTMLTextAreaElement | null>(null);
const screens = ref<Screen[]>([]);
const contextLine = ref('');

const widthRef = computed({ get: () => assistant.width, set: (value: number) => { assistant.width = value; } });
const { dragging, start: startResize } = useResizableWidth({
  width: widthRef as any,
  edge: 'left',
  min: MIN_PANEL_WIDTH,
  max: () => Math.max(MIN_PANEL_WIDTH, Math.floor(window.innerWidth * MAX_PANEL_RATIO)),
});

const blocked = computed(() => !!assistant.statusError || !assistant.status || !assistant.status.allowed || !assistant.status.configured);

const footerText = computed(() => {
  const status = assistant.status;
  return [
    status?.provider, status?.model,
    $gettext('questions et données consultées transmises au fournisseur'),
    $gettext('les réponses peuvent contenir des erreurs'),
  ].filter(Boolean).join(' · ');
});

const privacyNotice = computed(() => {
  const provider = assistant.status?.provider;
  return provider
    ? $gettext("Vos questions, et les données que l'assistant consulte pour y répondre, sont transmises au fournisseur du modèle (%{provider}), qui rédige la réponse. N'y écrivez que ce qui est utile à la question.", { provider })
    : $gettext("Vos questions, et les données que l'assistant consulte pour y répondre, sont transmises au fournisseur du modèle, qui rédige la réponse. N'y écrivez que ce qui est utile à la question.");
});

// L'écran se resserre de la largeur du panneau (AppHost.setSidePanelWidth).
watch(() => [assistant.open, assistant.width] as const, ([open, width]) => {
  host.setSidePanelWidth(open ? width : 0);
  if (open) nextTick(() => inputRef.value?.focus());
}, { immediate: true });

watch(() => assistant.entries.length, () => nextTick(() => {
  if (bodyRef.value) bodyRef.value.scrollTop = bodyRef.value.scrollHeight;
}));

async function refreshContext() {
  if (!assistant.open) return;
  const context = await currentScreenContext();
  const parts = [context.screenTitle, context.recordLabel].filter(Boolean);
  contextLine.value = parts.length ? $gettext('Vous regardez : %{where}', { where: parts.join(' › ') }) : '';
}
watch(() => [assistant.open, host.selection.leafId.value, host.selection.record.value?.id], refreshContext, { immediate: true });

function resolveLink(href: string, label: string): ResolvedLink | null {
  const report = /^skolastix-report:([A-Za-z0-9_]+)(?:\?ids=([0-9,]*))?$/.exec(href.trim());
  if (report) {
    const ids = (report[2] || '').split(',').filter(Boolean).map(Number);
    return {
      kind: 'download',
      icon: 'download',
      label,
      open: () => { downloadReport(report[1], ids).catch((error) => host.notify('error', String(error?.message || error))); },
    };
  }
  const internal = resolveInternalLink(href, screens.value);
  if (!internal) return null;
  return { kind: 'screen', icon: screenIcon(internal.screen, internal.hasIds), label, open: () => host.navigate(internal.url) };
}

async function openSettings() {
  const list = screens.value.length ? screens.value : await loadScreens().catch(() => []);
  const settings = list.find((screen) => screen.id === 'system_settings_setting');
  if (settings) host.navigate('/' + settings.path.join('/'));
}

// Modification d'une question : la zone de saisie reprend son texte ; l'envoi efface ce tour et la
// suite de la conversation, puis pose la question modifiée.
const editingTurn = ref<string | null>(null);
const copiedId = ref<number | null>(null);

function startEdit(entry: Entry) {
  if (!entry.turn || assistant.busy) return;
  editingTurn.value = entry.turn;
  draft.value = entry.text;
  nextTick(() => inputRef.value?.focus());
}

function cancelEdit() {
  if (!editingTurn.value) return;
  editingTurn.value = null;
  draft.value = '';
}

async function retry(entry: Entry) {
  if (entry.turn) await restartFrom(entry.turn);
}

async function copy(entry: Entry) {
  try {
    await copyAnswer(entry.text);
    copiedId.value = entry.id;
    setTimeout(() => { if (copiedId.value === entry.id) copiedId.value = null; }, 1500);
  } catch {
    host.notify('error', $gettext('Copie impossible : le navigateur refuse l\'accès au presse-papiers.'));
  }
}

async function send() {
  const question = draft.value;
  if (!question.trim() || assistant.busy) return;
  draft.value = '';
  const turn = editingTurn.value;
  editingTurn.value = null;
  if (turn) await restartFrom(turn, question);
  else await ask(question);
}

// Conversation effacée pendant une modification : plus rien à modifier.
watch(() => assistant.entries.length, (length) => { if (!length) editingTurn.value = null; });

onMounted(() => {
  loadScreens().then((list) => { screens.value = list; }).catch(() => {});
});
onBeforeUnmount(() => host.setSidePanelWidth(0));
</script>

<style scoped>
.assistant-panel {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  z-index: 900;
  display: flex;
  flex-direction: column;
  /* Blanc, comme le menu latéral et les cartes (audit § 5) : un fond teinté y faisait un troisième
     gris-vert, différent de celui du fond de page. */
  background: var(--color-surface);
  border-left: 1px solid var(--color-border);
  box-shadow: var(--shadow-md);
  color: var(--color-text);
  font-size: var(--text-md);
  /* Jamais plus large que l'écran (largeur réglée à la poignée, en style en ligne). */
  max-width: 100vw;
}

/* Téléphone (architecture.md § 32.C) : pleine largeur, par-dessus l'application (qui ne se resserre
   plus, NotebooksTree.vue) ; pas de poignée. */
@media (max-width: 639px) {
  .assistant-panel { width: 100vw !important; border-left: 0; }
  .assistant-panel > :deep(.resize-handle) { display: none; }
}

.assistant-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-border);
}
.assistant-title { font-weight: 600; display: inline-flex; align-items: center; flex-wrap: wrap; gap: 6px; min-width: 0; }
/* Étiquette « Fonctionnalité expérimentale » : couleurs d'avertissement (un statut, pas une erreur). */
.assistant-experimental {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border: 1px solid var(--color-warning-border);
  border-radius: var(--radius-pill);
  background: var(--color-warning-bg);
  color: var(--color-warning);
  font-size: var(--text-xs);
  font-weight: 600;
  white-space: nowrap;
}
.assistant-panel { --icon-size: 16px; }
.assistant-mark { color: var(--color-accent); }
.assistant-icon-btn, .assistant-send { display: inline-flex; align-items: center; justify-content: center; }
.assistant-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--color-accent);
  text-decoration: none;
  margin: 4px 0 10px;
}
.assistant-link:hover { text-decoration: underline; }
.assistant-warning-icon { margin-right: 6px; vertical-align: -3px; }
.assistant-note { color: var(--color-text-secondary); font-size: var(--text-sm); }
.assistant-spacer { flex: 1; }
.assistant-icon-btn {
  background: none;
  border: none;
  cursor: pointer;
  color: var(--color-text-secondary);
  padding: 4px 6px;
  border-radius: var(--radius-control);
  font-size: var(--text-md);
}
.assistant-icon-btn:hover:not(:disabled) { background: var(--color-bg-subtle); color: var(--color-text); }
.assistant-icon-btn:disabled { opacity: 0.4; cursor: default; }

.assistant-context {
  padding: 6px 12px;
  border-bottom: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.assistant-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  line-height: 1.5;
}
.assistant-empty { color: var(--color-text-secondary); margin: 0; }
.assistant-privacy { display: flex; gap: 6px; align-items: flex-start; margin: 0; font-size: var(--text-sm); color: var(--color-text-secondary); }
.assistant-privacy svg { flex: none; margin-top: 2px; }
.assistant-msg-user {
  align-self: flex-end;
  max-width: 85%;
  background: var(--color-bg-subtle);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  padding: 6px 10px;
  white-space: pre-wrap;
}
.assistant-turn { display: flex; flex-direction: column; }
.assistant-turn-user { align-items: flex-end; }
.assistant-turn-user.editing .assistant-msg-user { outline: 2px solid var(--color-accent); outline-offset: 1px; }
.assistant-actions { display: flex; gap: 2px; margin-top: 2px; opacity: 0; transition: opacity 0.12s; --icon-size: 14px; }
.assistant-turn:hover .assistant-actions,
.assistant-actions:focus-within,
.assistant-actions-visible { opacity: 1; }
.assistant-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: none;
  border: none;
  border-radius: var(--radius-control);
  padding: 3px 5px;
  color: var(--color-text-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.assistant-action:hover { background: var(--color-bg-subtle); color: var(--color-text); }
.assistant-action-labelled { color: var(--color-accent); }
/* Écran tactile : pas de survol, les actions restent visibles. */
@media (hover: none) { .assistant-actions { opacity: 1; } }
.assistant-editing {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 12px -4px;
  padding: 4px 8px;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  background: var(--color-bg-subtle);
  border-radius: var(--radius-control) var(--radius-control) 0 0;
  --icon-size: 13px;
}
.assistant-editing span { flex: 1; }
.assistant-editing-cancel { background: none; border: none; color: var(--color-accent); cursor: pointer; font-size: var(--text-xs); }
.assistant-trace { color: var(--color-text-secondary); font-size: var(--text-xs); display: flex; align-items: center; gap: 6px; --icon-size: 13px; }
.assistant-error {
  color: var(--color-danger);
  border: 1px solid currentColor;
  border-radius: var(--radius-control);
  padding: 6px 10px;
  font-size: var(--text-sm);
}
.assistant-busy { color: var(--color-text-secondary); font-style: italic; font-size: var(--text-sm); }

.assistant-setup { display: flex; flex-direction: column; gap: 10px; }
.assistant-setup p { margin: 0; }
.assistant-setup-title { font-weight: 600; }
.assistant-warning {
  background: var(--color-bg-subtle);
  border-left: 3px solid var(--color-warning);
  padding: 8px 10px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.assistant-input {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  margin: 8px 12px 4px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  padding: 6px 8px;
}
.assistant-input:focus-within { border-color: var(--color-accent); }
.assistant-input textarea {
  flex: 1;
  border: none;
  resize: none;
  background: transparent;
  color: var(--color-text);
  font: inherit;
  max-height: 160px;
}
.assistant-send {
  background: var(--color-accent);
  color: var(--color-text-on-accent);
  border: none;
  border-radius: var(--radius-control);
  width: 30px;
  height: 30px;
  cursor: pointer;
}
.assistant-send:disabled { opacity: 0.4; cursor: default; }
.assistant-footer { padding: 0 12px 8px; font-size: var(--text-xs); color: var(--color-text-secondary); }

.assistant-slide-enter-active,
.assistant-slide-leave-active { transition: transform 0.18s ease, opacity 0.18s ease; }
.assistant-slide-enter-from,
.assistant-slide-leave-to { transform: translateX(24px); opacity: 0; }
</style>

<style>
/* Rendu des réponses (ChatMarkdown) : non scopé, le contenu est produit par une fonction de rendu. */
.assistant-markdown p { margin: 0 0 6px; }
.assistant-markdown p:last-child { margin-bottom: 0; }
.assistant-markdown ul, .assistant-markdown ol { margin: 0 0 6px; padding-left: 20px; }
.assistant-markdown h4, .assistant-markdown h5, .assistant-markdown h6 { margin: 6px 0 4px; font-size: var(--text-md); }
.assistant-markdown code { background: var(--color-bg-subtle); border-radius: var(--radius-control); padding: 0 4px; font-size: var(--text-xs); }
.assistant-markdown pre { background: var(--color-bg-subtle); border-radius: var(--radius-control); padding: 8px; overflow-x: auto; }
.assistant-table-wrapper { overflow-x: auto; margin: 0 0 6px; }
.assistant-markdown table { border-collapse: collapse; font-size: var(--text-sm); }
.assistant-markdown th, .assistant-markdown td { border: 1px solid var(--color-border); padding: 3px 8px; text-align: left; }
.assistant-markdown th { background: var(--color-bg-subtle); font-weight: 600; }
.assistant-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  padding: 1px 8px;
  margin: 2px 2px 2px 0;
  color: var(--color-accent);
  text-decoration: none;
  font-size: var(--text-sm);
}
.assistant-chip:hover { border-color: var(--color-accent); }
.assistant-chip { --icon-size: 14px; }
</style>
