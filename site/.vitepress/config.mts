import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitepress'

export const REPO_URL = 'https://github.com/Skolastix/skolastix'
export const FORUM_URL = 'https://skolastix.discourse.group/'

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

interface DocVersion {
  id: string
  label: string
  /** Release tag shown by this version (null: the working tree, main). */
  tag: string | null
  pages: { slug: string; label: string; group: string }[]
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

/** Sidebar of one documentation version: its guides, grouped as sync-docs.mjs says. */
function versionSidebar(version: DocVersion) {
  const groups = new Map<string, { text: string; link: string }[]>()
  for (const page of version.pages) {
    const items = groups.get(page.group) ?? []
    items.push({ text: page.label, link: `/guide/${version.id}/${page.slug}` })
    groups.set(page.group, items)
  }
  return [
    {
      text: 'Documentation',
      items: [
        { text: "Vue d'ensemble", link: '/documentation' },
        { text: `Tous les guides — ${version.label}`, link: `/guide/${version.id}/` },
      ],
    },
    ...[...groups].map(([text, items]) => ({ text, items })),
  ]
}

const sidebar: Record<string, ReturnType<typeof versionSidebar>> = {
  '/documentation': versionSidebar(docVersions[0]),
}
for (const version of docVersions) sidebar[`/guide/${version.id}/`] = versionSidebar(version)

export default defineConfig({
  lang: 'fr-FR',
  title: 'Skolastix',
  description:
    "Suite libre de gestion d'établissement scolaire. Klepsydrix, sa première application, construit les emplois du temps.",
  // Set by the GitHub Pages workflow (e.g. "/skolastix/"); "/" locally and with a custom domain.
  base: process.env.SITE_BASE || '/',
  cleanUrls: true,
  // The install guides point to the local dev server (http://localhost:3000): expected.
  ignoreDeadLinks: 'localhostLinks',
  head: [['link', { rel: 'icon', type: 'image/svg+xml', href: `${process.env.SITE_BASE || '/'}favicon.svg` }]],

  markdown: {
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
    nav: [
      { text: 'Fonctionnalités', link: '/fonctionnalites' },
      { text: 'Essayer', link: '/demo' },
      { text: 'Documentation', link: '/documentation', activeMatch: '^/(documentation|guide/)' },
      { text: 'Actualités', link: '/actualites/', activeMatch: '^/actualites/' },
      { text: 'Forum', link: FORUM_URL },
    ],
    sidebar,
    // Read by the "Votre version" selector (theme/VersionSelect.vue).
    docVersions: docVersions.map(({ id, label, tag, pages }) => ({ id, label, tag, slugs: pages.map((page) => page.slug) })),
    socialLinks: [{ icon: 'github', link: REPO_URL, ariaLabel: 'Dépôt GitHub' }],

    editLink: {
      // Guides are copies of user_doc/ (scripts/sync-docs.mjs): their `source` frontmatter names
      // the original, where corrections belong. VitePress ships this function to the browser as
      // source text, so it cannot use REPO_URL: URL inlined.
      pattern: ({ filePath, frontmatter }) =>
        `https://github.com/Skolastix/skolastix/edit/main/${frontmatter.source ?? `site/${filePath}`}`,
      text: 'Proposer une correction sur GitHub',
    },
    footer: {
      message: `Logiciel libre sous licence <a href="${REPO_URL}/blob/main/LICENSE">GNU AGPL v3</a>.`,
      copyright: `Code sur <a href="${REPO_URL}">GitHub</a> · Échanges sur <a href="${FORUM_URL}">le forum</a>`,
    },

    search: {
      provider: 'local',
      options: {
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

    outline: { level: [2, 3], label: 'Sur cette page' },
    docFooter: { prev: 'Page précédente', next: 'Page suivante' },
    darkModeSwitchLabel: 'Apparence',
    lightModeSwitchTitle: 'Passer au thème clair',
    darkModeSwitchTitle: 'Passer au thème sombre',
    sidebarMenuLabel: 'Menu',
    returnToTopLabel: 'Haut de page',
    langMenuLabel: 'Langue',
    notFound: {
      title: 'PAGE INTROUVABLE',
      quote: "Cette page n'existe pas, ou plus.",
      linkLabel: "Retour à l'accueil",
      linkText: "Retour à l'accueil",
    },
  },
})
