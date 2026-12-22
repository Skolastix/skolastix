import { h } from 'vue'
import { inBrowser } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import MermaidDiagram from './MermaidDiagram.vue'
import VersionSelect from './VersionSelect.vue'
import { setupLanguageDetection } from './languageDetection'
import './custom.css'

export default {
  extends: DefaultTheme,
  // The version selector sits above the content of every documentation page; it hides itself
  // elsewhere.
  Layout: () => h(DefaultTheme.Layout, null, { 'doc-before': () => h(VersionSelect) }),
  enhanceApp({ app, router, siteData }) {
    app.component('MermaidDiagram', MermaidDiagram)
    if (inBrowser) setupLanguageDetection(router, siteData.value.base)
  },
} satisfies Theme
