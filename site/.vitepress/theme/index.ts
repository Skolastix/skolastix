import { h } from 'vue'
import { inBrowser } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import AnalyticsOptOut from './AnalyticsOptOut.vue'
import DemoVideo from './DemoVideo.vue'
import FunctionalMap from './FunctionalMap.vue'
import MermaidDiagram from './MermaidDiagram.vue'
import VersionSelect from './VersionSelect.vue'
import { startAnalytics } from './analytics'
import { setupLanguageDetection } from './languageDetection'
import './custom.css'

export default {
  extends: DefaultTheme,
  // The version selector sits above the content of every documentation page; it hides itself
  // elsewhere.
  Layout: () => h(DefaultTheme.Layout, null, { 'doc-before': () => h(VersionSelect) }),
  enhanceApp({ app, router, siteData }) {
    app.component('MermaidDiagram', MermaidDiagram)
    app.component('AnalyticsOptOut', AnalyticsOptOut)
    app.component('DemoVideo', DemoVideo)
    app.component('FunctionalMap', FunctionalMap)
    if (inBrowser) {
      // A visitor sent to the other language is counted there, not on the page being left.
      if (!setupLanguageDetection(router, siteData.value.base)) startAnalytics()
    }
  },
} satisfies Theme
