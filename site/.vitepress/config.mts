import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitepress'
import { shikiThemes } from './shikiThemes'
// Forum address, written once in the application code (its "Help" menu uses it too).
import { FORUM_URL } from '../../frontend/src/externalLinks'

export const REPO_URL = 'https://github.com/Skolastix/skolastix'
/**
 * URL prefix of the site, set by the GitHub Pages workflow: "/" with the custom domain
 * (skolastix.app) and locally, "/skolastix/" on skolastix.github.io. Needed by the raw HTML links
 * of the footer, which VitePress does not rewrite.
 */
const BASE = process.env.SITE_BASE || '/'

/**
 * Heading anchors computed the way GitHub does (accents kept, punctuation dropped, spaces turned
 * into hyphens), so the anchors written in user_doc/ for GitHub keep working on the site.
 * VitePress' default slugify strips accents and turns apostrophes into hyphens instead.
 */
function githubSlugify(title: string): string {
  return title
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}\p{Pc}\- ]/gu, '')
    .replace(/ /g, '-')
}

type Lang = 'fr' | 'en'

interface DocVersion {
  id: string
  labels: Record<Lang, string>
  /** Release tag shown by this version (null: the working tree, main). */
  tag: string | null
  pages: { slug: string; labels: Record<Lang, string>; groups: Record<Lang, string> }[]
}

/** Documentation versions written by scripts/sync-docs.mjs (newest first, latest at the top). */
function readDocVersions(): DocVersion[] {
  const file = fileURLToPath(new URL('../guide/versions.json', import.meta.url))
  if (!existsSync(file)) {
    throw new Error('site/guide/versions.json absent : lancer « npm run dev » ou « npm run build », qui génèrent la documentation.')
  }
  return JSON.parse(readFileSync(file, 'utf8'))
}

const docVersions = readDocVersions()

/** URL prefix of each language: French at the root, English under /en/. */
const PREFIX: Record<Lang, string> = { fr: '/', en: '/en/' }

/** Sidebar of one documentation version in one language: its guides, grouped as sync-docs.mjs says. */
function versionSidebar(version: DocVersion, lang: Lang) {
  const prefix = PREFIX[lang]
  const groups = new Map<string, { text: string; link: string }[]>()
  for (const page of version.pages) {
    const items = groups.get(page.groups[lang]) ?? []
    items.push({ text: page.labels[lang], link: `${prefix}guide/${version.id}/${page.slug}` })
    groups.set(page.groups[lang], items)
  }
  return [
    {
      text: 'Documentation',
      items: [
        { text: lang === 'fr' ? "Vue d'ensemble" : 'Overview', link: `${prefix}documentation` },
        { text: `${lang === 'fr' ? 'Tous les guides' : 'All guides'} — ${version.labels[lang]}`, link: `${prefix}guide/${version.id}/` },
      ],
    },
    ...[...groups].map(([text, items]) => ({ text, items })),
  ]
}

function sidebar(lang: Lang) {
  const prefix = PREFIX[lang]
  const result: Record<string, ReturnType<typeof versionSidebar>> = {
    [`${prefix}documentation`]: versionSidebar(docVersions[0], lang),
  }
  for (const version of docVersions) result[`${prefix}guide/${version.id}/`] = versionSidebar(version, lang)
  return result
}

/** Read by the "Votre version" selector (theme/VersionSelect.vue). */
const selectorVersions = (lang: Lang) =>
  docVersions.map(({ id, labels, tag, pages }) => ({ id, label: labels[lang], tag, slugs: pages.map((page) => page.slug) }))

const editLinkPattern = ({ filePath, frontmatter }: { filePath: string; frontmatter: Record<string, any> }) =>
  // Guides are copies of user_doc/ (scripts/sync-docs.mjs): their `source` frontmatter names the
  // original, where corrections belong. VitePress ships this function to the browser as source
  // text, so it cannot use REPO_URL: URL inlined.
  `https://github.com/Skolastix/skolastix/edit/main/${frontmatter.source ?? `site/${filePath}`}`

const frenchTheme = {
  nav: [
    { text: 'Fonctionnalités', link: '/features' },
    { text: 'Essayer', link: '/demo' },
    { text: 'Documentation', link: '/documentation', activeMatch: '^/(documentation|guide/)' },
    { text: 'Actualités', link: '/news/', activeMatch: '^/news/' },
    { text: 'Forum', link: FORUM_URL },
  ],
  sidebar: sidebar('fr'),
  docVersions: selectorVersions('fr'),
  editLink: { pattern: editLinkPattern, text: 'Proposer une correction sur GitHub' },
  footer: {
    message: `Logiciel libre sous licence <a href="${REPO_URL}/blob/main/LICENSE">GNU AGPL v3</a> · <a href="${BASE}privacy">Confidentialité et mentions légales</a>`,
    copyright: `Code sur <a href="${REPO_URL}">GitHub</a> · Échanges sur <a href="${FORUM_URL}">le forum</a>`,
  },
  outline: { level: [2, 3], label: 'Sur cette page' },
  docFooter: { prev: 'Page précédente', next: 'Page suivante' },
  darkModeSwitchLabel: 'Apparence',
  lightModeSwitchTitle: 'Passer au thème clair',
  darkModeSwitchTitle: 'Passer au thème sombre',
  sidebarMenuLabel: 'Menu',
  returnToTopLabel: 'Haut de page',
  langMenuLabel: 'Changer de langue',
  notFound: {
    title: 'PAGE INTROUVABLE',
    quote: "Cette page n'existe pas, ou plus.",
    linkLabel: "Retour à l'accueil",
    linkText: "Retour à l'accueil",
  },
}

const englishTheme = {
  nav: [
    { text: 'Features', link: '/en/features' },
    { text: 'Try it', link: '/en/demo' },
    { text: 'Documentation', link: '/en/documentation', activeMatch: '^/en/(documentation|guide/)' },
    { text: 'News', link: '/en/news/', activeMatch: '^/en/news/' },
    { text: 'Forum', link: FORUM_URL },
  ],
  sidebar: sidebar('en'),
  docVersions: selectorVersions('en'),
  editLink: { pattern: editLinkPattern, text: 'Suggest a correction on GitHub' },
  footer: {
    message: `Free software under the <a href="${REPO_URL}/blob/main/LICENSE">GNU AGPL v3</a> license · <a href="${BASE}en/privacy">Privacy and legal notice</a>`,
    copyright: `Code on <a href="${REPO_URL}">GitHub</a> · Discussions on <a href="${FORUM_URL}">the forum</a>`,
  },
  outline: { level: [2, 3], label: 'On this page' },
  langMenuLabel: 'Change language',
}

/**
 * Site URL (e.g. https://skolastix.app/), set by the GitHub Pages workflow. When
 * known, each page declares its two language versions (hreflang), so search engines show each
 * visitor the right one; x-default (neither French nor English) is the English page.
 */
const SITE_URL = process.env.SITE_URL?.replace(/\/?$/, '/')

export default defineConfig({
  title: 'Skolastix',
  base: BASE,
  cleanUrls: true,
  // The install guides point to the local dev server (http://localhost:3000): expected.
  ignoreDeadLinks: 'localhostLinks',
  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: `${BASE}favicon.svg` }],
    // Audience measurement (Umami Cloud): its script is loaded by theme/analytics.ts.
  ],

  // Both languages have exactly the same pages (en/… mirrors the root): the language menu and the
  // language detection (theme/languageDetection.ts) switch between /page and /en/page.
  locales: {
    root: {
      label: 'Français',
      lang: 'fr-FR',
      description:
        "Suite libre de gestion d'établissement scolaire. Klepsydrix, sa première application, construit les emplois du temps.",
      themeConfig: frenchTheme,
    },
    en: {
      label: 'English',
      lang: 'en-US',
      link: '/en/',
      description:
        'Free and open-source school management suite. Its first application, Klepsydrix, builds timetables.',
      themeConfig: englishTheme,
    },
  },

  transformHead({ pageData }) {
    if (!SITE_URL || pageData.isNotFound) return []
    const path = pageData.relativePath.replace(/(^|\/)index\.md$/, '$1').replace(/\.md$/, '')
    const frenchPath = path.replace(/^en\//, '')
    const url = (lang: Lang) => SITE_URL + (lang === 'en' ? `en/${frenchPath}` : frenchPath)
    return [
      ['link', { rel: 'alternate', hreflang: 'fr', href: url('fr') }],
      ['link', { rel: 'alternate', hreflang: 'en', href: url('en') }],
      ['link', { rel: 'alternate', hreflang: 'x-default', href: url('en') }],
    ]
  },

  markdown: {
    // Coloration syntaxique aux couleurs de la charte (sarcelle, zinc), voir shikiThemes.ts.
    theme: shikiThemes,
    anchor: { slugify: githubSlugify },
    headers: { slugify: githubSlugify },
    // ```mermaid blocks become a component that loads Mermaid only on the pages that need it.
    config: (md) => {
      const defaultFence = md.renderer.rules.fence!
      md.renderer.rules.fence = (tokens, idx, options, env, self) => {
        const token = tokens[idx]
        if (token.info.trim() !== 'mermaid') return defaultFence(tokens, idx, options, env, self)
        return `<MermaidDiagram code="${encodeURIComponent(token.content)}" />`
      }
    },
  },

  themeConfig: {
    logo: '/logo.svg',
    socialLinks: [{ icon: 'github', link: REPO_URL, ariaLabel: 'GitHub' }],
    search: {
      provider: 'local',
      options: {
        locales: {
          root: {
            translations: {
              button: { buttonText: 'Rechercher', buttonAriaLabel: 'Rechercher' },
              modal: {
                noResultsText: 'Aucun résultat pour',
                resetButtonTitle: 'Effacer la recherche',
                displayDetails: 'Afficher la liste détaillée',
                backButtonTitle: 'Fermer la recherche',
                footer: { selectText: 'choisir', navigateText: 'naviguer', closeText: 'fermer' },
              },
            },
          },
        },
      },
    },
  },
})
