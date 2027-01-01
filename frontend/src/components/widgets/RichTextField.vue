<template>
  <!-- Texte mis en forme (colonne RichText, ui_type « richtext » ; specs/archive/proposition_texte_mis_en_forme.md,
       proposition B) : une barre fixe au-dessus de la zone, un petit jeu de formats. En lecture
       seule, le HTML nettoyé (utils/richText.ts), sans éditeur ni barre. -->
  <div
    v-if="disabled"
    :id="inputId"
    class="richtext-readonly"
    :aria-labelledby="labelId"
    :aria-label="labelId ? undefined : ariaLabel"
    :aria-describedby="describedBy"
    v-html="readonlyHtml"
  ></div>
  <div v-else class="richtext" :class="{ 'is-focused': focused, 'is-invalid': invalid }" @keydown="onKeydown">
    <div
      class="richtext-toolbar"
      role="toolbar"
      :aria-label="$gettext('Mise en forme')"
      :aria-controls="inputId"
      @keydown="onToolbarKeydown"
    >
      <template v-for="(button, index) in buttons" :key="button.id">
        <span v-if="button.separatorBefore" class="richtext-separator" aria-hidden="true"></span>
        <button
          ref="buttonRefs"
          type="button"
          class="richtext-button"
          :class="{ 'is-active': button.active() }"
          :aria-pressed="button.toggle ? button.active() : undefined"
          :aria-label="button.label"
          :title="button.shortcut ? `${button.label} (${button.shortcut})` : button.label"
          :tabindex="index === focusIndex ? 0 : -1"
          @mousedown.prevent
          @click="button.run()"
        >
          <span v-if="button.text" class="richtext-glyph" :class="`glyph-${button.id}`" aria-hidden="true">{{ button.text }}</span>
          <BaseIcon v-else :name="button.icon" />
        </button>
      </template>
    </div>

    <!-- Lien : adresse de la sélection (bouton ou Ctrl+K). https, http, mailto ; une adresse sans
         protocole reçoit https. Dans le flux, entre la barre et le texte : jamais coupée par le bas
         d'un volet, jamais posée sur le texte sélectionné. -->
    <div v-if="linkOpen" class="richtext-link" role="dialog" :aria-label="$gettext('Lien')" @keydown.esc.stop.prevent="closeLink(true)">
      <label :for="`${inputId || uid}-link`" class="richtext-link-label">{{ $gettext('Adresse') }}</label>
      <input
        :id="`${inputId || uid}-link`"
        ref="linkInput"
        v-model="linkUrl"
        type="text"
        inputmode="url"
        class="form-input"
        :aria-invalid="linkError ? 'true' : undefined"
        :aria-describedby="linkError ? `${inputId || uid}-link-error` : undefined"
        placeholder="https://"
        @keydown.enter.prevent="applyLink"
      />
      <p v-if="linkError" :id="`${inputId || uid}-link-error`" class="richtext-link-error">{{ linkError }}</p>
      <div class="richtext-link-actions">
        <button v-if="hasLink" type="button" class="btn btn-secondary btn-sm" @click="removeLink">{{ $gettext('Retirer le lien') }}</button>
        <button type="button" class="btn btn-secondary btn-sm" @click="closeLink(true)">{{ $gettext('Annuler') }}</button>
        <button type="button" class="btn btn-primary btn-sm" @click="applyLink">{{ $gettext('Appliquer') }}</button>
      </div>
    </div>
    <EditorContent :editor="editor" class="richtext-content" />
  </div>
</template>

<script setup lang="ts">
// Éditeur TipTap (ProseMirror, licence MIT) chargé à la demande : GenericForm l'importe par
// defineAsyncComponent, seuls les écrans qui ont un texte mis en forme le téléchargent. Le schéma de
// l'éditeur (extensions activées ci-dessous) est un premier nettoyage : ce qu'il ne connaît pas
// (police, couleur, image, titre) disparaît à la saisie comme au collage. Le serveur nettoie de
// nouveau à l'enregistrement (core/richtext.py).
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue';
import { EditorContent, useEditor } from '@tiptap/vue-3';
import StarterKit from '@tiptap/starter-kit';
import { $gettext } from '../../i18n';
import BaseIcon from '../BaseIcon.vue';
import type { FieldWidgetProps } from './fields/fieldWidget';
import { looksLikeHtml, normalizeLinkUrl, plainToHtml, sanitizeRichText } from '../../utils/richText';

// Éditeur du type `richtext` du registre (widgets/fields/fieldWidget.ts) : contrat commun des types
// simples, dont l'accessibilité (architecture.md § 31). En cellule de liste : RichTextCell.vue.
const props = defineProps<Omit<FieldWidgetProps, 'modelValue'> & { modelValue?: string | null }>();

const emit = defineEmits<{ (e: 'update:modelValue', value: string | null): void }>();

const uid = useId();
const focused = ref(false);

/** Contenu à donner à l'éditeur : HTML nettoyé, ou texte d'avant la conversion mis en paragraphes. */
function toEditorHtml(value: string | null | undefined): string {
  if (!value) return '';
  return sanitizeRichText(looksLikeHtml(value) ? value : plainToHtml(value));
}

const readonlyHtml = computed(() => toEditorHtml(props.modelValue));

// Dernière valeur émise : la valeur reçue en retour ne doit pas réécrire l'éditeur (curseur perdu).
let lastEmitted: string | null | undefined;

const editor = useEditor({
  content: toEditorHtml(props.modelValue),
  extensions: [
    StarterKit.configure({
      // Jeu de formats de base (décision du 29 décembre 2026) : ni titre, ni citation, ni code, ni
      // barré, ni trait horizontal. Gardés : paragraphe, retour à la ligne, gras, italique, souligné,
      // listes, lien, historique.
      heading: false,
      blockquote: false,
      code: false,
      codeBlock: false,
      strike: false,
      horizontalRule: false,
      // Pas de paragraphe vide ajouté d'office en fin de texte : il serait enregistré.
      trailingNode: false,
      link: {
        openOnClick: false,
        autolink: true,
        defaultProtocol: 'https',
        HTMLAttributes: { target: '_blank', rel: 'noopener noreferrer nofollow' },
        isAllowedUri: (url: string) => normalizeLinkUrl(url) === url,
      },
    }),
  ],
  editorProps: {
    attributes: {
      class: 'richtext-doc',
      role: 'textbox',
      'aria-multiline': 'true',
      ...(props.inputId ? { id: props.inputId } : {}),
      ...(props.labelId ? { 'aria-labelledby': props.labelId } : props.ariaLabel ? { 'aria-label': props.ariaLabel } : {}),
      ...(props.describedBy ? { 'aria-describedby': props.describedBy } : {}),
      ...(props.invalid ? { 'aria-invalid': 'true' } : {}),
    },
  },
  onUpdate: ({ editor: current }) => {
    const value = current.isEmpty ? null : current.getHTML();
    lastEmitted = value;
    emit('update:modelValue', value);
  },
  onFocus: () => { focused.value = true; },
  onBlur: () => { focused.value = false; },
});

watch(() => props.modelValue, (value) => {
  const current = editor.value;
  if (!current || value === lastEmitted) return;
  const html = toEditorHtml(value);
  if (html !== current.getHTML()) current.commands.setContent(html, { emitUpdate: false });
  lastEmitted = value;
});

onBeforeUnmount(() => editor.value?.destroy());

// ---------- Barre ----------
interface ToolbarButton {
  id: string;
  label: string;
  shortcut?: string;
  text?: string;
  icon?: string;
  toggle?: boolean;
  separatorBefore?: boolean;
  active: () => boolean;
  run: () => void;
}

const chain = () => editor.value!.chain().focus();
const isActive = (name: string) => !!editor.value?.isActive(name);

const buttons = computed<ToolbarButton[]>(() => [
  { id: 'bold', label: $gettext('Gras'), shortcut: 'Ctrl+B', text: 'B', toggle: true, active: () => isActive('bold'), run: () => chain().toggleBold().run() },
  { id: 'italic', label: $gettext('Italique'), shortcut: 'Ctrl+I', text: 'I', toggle: true, active: () => isActive('italic'), run: () => chain().toggleItalic().run() },
  { id: 'underline', label: $gettext('Souligné'), shortcut: 'Ctrl+U', text: 'U', toggle: true, active: () => isActive('underline'), run: () => chain().toggleUnderline().run() },
  { id: 'bullet', label: $gettext('Liste à puces'), icon: 'list', toggle: true, separatorBefore: true, active: () => isActive('bulletList'), run: () => chain().toggleBulletList().run() },
  { id: 'ordered', label: $gettext('Liste numérotée'), icon: 'list-ordered', toggle: true, active: () => isActive('orderedList'), run: () => chain().toggleOrderedList().run() },
  { id: 'link', label: $gettext('Lien'), shortcut: 'Ctrl+K', icon: 'link', toggle: true, separatorBefore: true, active: () => isActive('link'), run: () => openLink() },
  { id: 'clear', label: $gettext('Effacer la mise en forme'), icon: 'remove-formatting', active: () => false, run: () => chain().unsetAllMarks().clearNodes().run() },
]);

// Une seule touche de tabulation pour toute la barre (motif « toolbar » de l'ARIA) : Tab y entre sur le
// dernier bouton utilisé, les flèches passent d'un bouton à l'autre, Début et Fin vont aux extrémités.
const focusIndex = ref(0);
const buttonRefs = ref<HTMLButtonElement[]>([]);

function onToolbarKeydown(event: KeyboardEvent) {
  const count = buttons.value.length;
  const moves: Record<string, number> = { ArrowRight: focusIndex.value + 1, ArrowLeft: focusIndex.value - 1, Home: 0, End: count - 1 };
  if (!(event.key in moves)) return;
  event.preventDefault();
  focusIndex.value = (moves[event.key] + count) % count;
  buttonRefs.value[focusIndex.value]?.focus();
}

// ---------- Lien ----------
const linkOpen = ref(false);
const linkUrl = ref('');
const linkError = ref('');
const linkInput = ref<HTMLInputElement | null>(null);
const hasLink = computed(() => isActive('link'));

function openLink() {
  const current = editor.value;
  if (!current) return;
  linkUrl.value = (current.getAttributes('link').href as string) || '';
  linkError.value = '';
  linkOpen.value = true;
  nextTick(() => linkInput.value?.focus());
}

function closeLink(refocus: boolean) {
  linkOpen.value = false;
  if (refocus) editor.value?.commands.focus();
}

function applyLink() {
  const href = normalizeLinkUrl(linkUrl.value);
  if (!linkUrl.value.trim()) { removeLink(); return; }
  if (!href) {
    linkError.value = $gettext('Adresse refusée : seules les adresses https, http et mailto sont acceptées.');
    return;
  }
  const current = editor.value!;
  if (current.state.selection.empty && !current.isActive('link')) {
    // Pas de sélection : l'adresse devient elle-même le texte du lien.
    chain().insertContent({ type: 'text', text: linkUrl.value.trim(), marks: [{ type: 'link', attrs: { href } }] }).run();
  } else {
    chain().extendMarkRange('link').setLink({ href }).run();
  }
  closeLink(false);
}

function removeLink() {
  chain().extendMarkRange('link').unsetLink().run();
  closeLink(false);
}

// Ctrl+K (ou Cmd+K) dans la zone : la fenêtre de lien, comme les traitements de texte.
function onKeydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k' && !linkOpen.value) {
    event.preventDefault();
    openLink();
  }
}

defineExpose({ editor });
</script>

<style scoped>
.richtext {
  position: relative;
  width: 100%;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  transition: border-color var(--transition-fast);
}
.richtext:hover:not(.is-focused) { border-color: var(--color-text-muted); }
.richtext.is-focused {
  border-color: var(--color-focus-ring);
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 1px;
}
.richtext.is-invalid { border-color: var(--color-danger); }

.richtext-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  padding: 4px 6px;
  border-bottom: 1px solid var(--color-border);
  background: var(--color-bg-subtle);
  border-radius: var(--radius-control) var(--radius-control) 0 0;
}
.richtext-separator { width: 1px; height: 18px; background: var(--color-border); margin: 0 4px; }
.richtext-button {
  width: var(--target-min, 28px);
  height: var(--target-min, 28px);
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 5px;
  background: none;
  color: var(--color-text-secondary);
  cursor: pointer;
}
.richtext-button:hover { background: var(--color-hover); color: var(--color-text); }
.richtext-button.is-active {
  background: var(--color-accent-subtle);
  color: var(--color-on-accent-subtle);
  box-shadow: inset 0 0 0 1px var(--color-accent);
}
.richtext-button:focus-visible { outline: 2px solid var(--color-focus-ring); outline-offset: -2px; }
.richtext-glyph { font-size: 15px; font-weight: 700; line-height: 1; }
.glyph-italic { font-style: italic; font-family: Georgia, serif; }
.glyph-underline { text-decoration: underline; }

.richtext-content :deep(.richtext-doc) {
  min-height: calc(3 * 1.5em + 18px);
  max-height: 360px;
  overflow-y: auto;
  padding: 8px 12px 10px;
  outline: none;
  color: var(--color-text);
  font-size: var(--text-md);
  line-height: 1.5;
}

/* Contenu : même rendu en saisie et en lecture seule. */
.richtext-content :deep(.richtext-doc) :is(p),
.richtext-readonly :deep(p) { margin: 0 0 6px; }
.richtext-content :deep(.richtext-doc) :is(ul, ol),
.richtext-readonly :deep(ul),
.richtext-readonly :deep(ol) { margin: 0 0 6px; padding-left: 22px; }
.richtext-content :deep(.richtext-doc) li p,
.richtext-readonly :deep(li p) { margin: 0 0 2px; }
.richtext-content :deep(.richtext-doc) a,
.richtext-readonly :deep(a) { color: var(--color-accent); text-decoration: underline; }
.richtext-content :deep(.richtext-doc) > :last-child,
.richtext-readonly :deep(> :last-child) { margin-bottom: 0; }

.richtext-readonly {
  width: 100%;
  padding: 4px 0;
  color: var(--color-text);
  font-size: var(--text-md);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.richtext-link {
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-border);
  background: var(--color-surface);
}
.richtext-link-label { display: block; margin-bottom: 4px; font-size: var(--text-sm); color: var(--color-text-secondary); }
.richtext-link-error { margin: 6px 0 0; color: var(--color-danger); font-size: var(--text-sm); }
.richtext-link-actions { display: flex; justify-content: flex-end; gap: 6px; margin-top: 10px; }
</style>
