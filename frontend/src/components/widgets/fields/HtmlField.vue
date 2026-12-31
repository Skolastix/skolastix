<template>
  <!-- Contenu HTML en lecture seule (message d'un assistant…), fiche seulement (types simples du
       registre, fieldWidget.ts) : jamais un champ de saisie, aucune valeur remontée.

       ⚠️ `v-html` : ce contenu s'EXÉCUTE. Le contrat est que seul le serveur produit un champ
       `type: 'html'`, et qu'il y échappe toute valeur interpolée (backend/app/core/html_text.py::esc,
       vérifié de bout en bout par tests/test_wizard_html_escaping.py). Ne jamais alimenter un champ
       de ce type depuis une saisie de l'utilisateur côté navigateur, où cette garantie n'existe pas.
       `data-icon` : icône du jeu commun posée en tête de l'élément (utils/htmlIcons.ts). -->
  <div class="form-html-content" v-html="decorateHtmlIcons((modelValue as string | null) || '')"></div>
</template>

<script setup lang="ts">
import { decorateHtmlIcons } from '../../../utils/htmlIcons';
import type { FieldWidgetProps } from './fieldWidget';

defineProps<FieldWidgetProps>();
</script>

<style scoped>
.form-html-content {
  width: 100%;
  line-height: 1.5;
  color: var(--color-text);
}

/* Encart dans un champ html produit par le serveur (architecture.md, « Encart ») : un cadre titré
   de lignes courtes, dont les avertissements. Classes partagées, pour que le serveur n'écrive ni
   style ni icône dans son HTML. */
.form-html-content :deep(.form-callout) {
  border: 1px solid var(--color-border);
  background: var(--color-bg-subtle);
  border-radius: var(--radius-container);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.form-html-content :deep(.form-callout-title) {
  margin: 0 0 2px;
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: .05em;
  text-transform: uppercase;
  color: var(--color-text-muted);
}
.form-html-content :deep(.form-callout p) {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}
.form-html-content :deep(.form-callout .is-warning) {
  color: var(--color-warning);
}
/* Ligne marquée `data-icon` (utils/htmlIcons.ts) : l'icône en retrait, alignée sur la première ligne
   du texte ; elle prend la couleur de la ligne (avertissement en orange). */
.form-html-content :deep([data-icon]) {
  position: relative;
  padding-left: 22px;
}
.form-html-content :deep(.form-html-icon) {
  position: absolute;
  left: 0;
  top: 0.2em;
  --icon-size: 14px;
  width: 14px;
  height: 14px;
}
.form-html-content :deep([data-icon]:not(.is-warning) .form-html-icon) {
  color: var(--color-text-muted);
}
.form-html-content :deep(.form-callout a) {
  color: var(--color-accent);
}
/* Encadré sémantique d'un assistant (backend/app/core/html_text.py::callout_html) : le serveur dit
   ce que c'est (`sk-callout is-info | is-warning | is-danger | is-success`), l'interface en décide
   l'apparence avec les jetons de la charte, thème sombre compris. `sk-danger-text` : une phrase
   d'alerte, sans cadre. Aucune couleur n'est écrite dans le HTML du serveur. */
.form-html-content :deep(.sk-callout) {
  border-left: 4px solid var(--color-border-strong);
  background: var(--color-bg-subtle);
  border-radius: var(--radius-control);
  padding: 12px 16px;
  margin: 0 0 16px 0;
}
.form-html-content :deep(.sk-callout:last-child) {
  margin-bottom: 0;
}
.form-html-content :deep(.sk-callout > :last-child) {
  margin-bottom: 0;
}
.form-html-content :deep(.sk-callout ul) {
  margin: 4px 0 0 0;
  padding-left: 20px;
}
.form-html-content :deep(.sk-callout.is-info) {
  border-left-color: var(--color-info);
  background: var(--color-info-bg);
}
.form-html-content :deep(.sk-callout.is-warning) {
  border-left-color: var(--color-warning);
  background: var(--color-warning-bg);
}
.form-html-content :deep(.sk-callout.is-danger) {
  border-left-color: var(--color-danger);
  background: var(--color-danger-bg);
}
.form-html-content :deep(.sk-callout.is-success) {
  border-left-color: var(--color-success);
  background: var(--color-success-bg);
}
.form-html-content :deep(.sk-danger-text) {
  color: var(--color-danger);
}
</style>
