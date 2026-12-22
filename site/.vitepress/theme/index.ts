import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import MermaidDiagram from './MermaidDiagram.vue'
import VersionSelect from './VersionSelect.vue'
import './custom.css'

export default {
  extends: DefaultTheme,
  // The version selector sits above the content of every documentation page; it hides itself
  // elsewhere.
  Layout: () => h(DefaultTheme.Layout, null, { 'doc-before': () => h(VersionSelect) }),
  enhanceApp({ app }) {
    app.component('MermaidDiagram', MermaidDiagram)
  },
} satisfies Theme
