// Builds site/guide/ from the user guides (user_doc/), one folder per documentation version, before
// each `vitepress dev|build`. The guides are republished, never copied by hand: site/guide/ is
// generated (git-ignored) and rebuilt from scratch each time.
//
// Versions (newest first, as the "Votre version" selector lists them):
// - latest: the newest release tag without a pre-release suffix (v1.2.0, not v1.3.0-beta.1) —
//   or, while no version is published, the working tree (main);
// - one folder per tag vX.Y.Z, read from git (`git archive`), frozen;
// - dev: the working tree (main in CI), only once latest is a tag.
// guide/versions.json describes them for config.mts (sidebars, selector).
//
// The guides exist in French only. The English part of the site gets a copy of every version in
// en/guide/<id>/ (also generated, git-ignored): same French text, marked lang="fr" so browsers
// offer to translate it, under a "French only" notice and the English menus. Both locales thus
// have the same pages, which the language menu and the language detection rely on.
//
// What is adapted in each guide:
// - each guide gets a readable page name (GUIDES), and links between guides follow;
// - links to anything else the site does not serve (`../install.sh`, a guide missing from that
//   version…) point to the file on GitHub at the same version, so a frozen version never breaks
//   the build with a dead link;
// - frontmatter: `source` (the "edit on GitHub" link) for latest and dev only; `search: false` on
//   every version but latest (in both languages), so the search does not list the same paragraph
//   once per version.
// Anchors (`#2-installation-et-démarrage`) are left as is: config.mts computes heading ids the way
// GitHub does.
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, posix, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_URL = 'https://github.com/Skolastix/skolastix'

/**
 * Known guides: page name on the site (in English, like every URL of the site, whatever the
 * language), sidebar label and group per language. Others keep their file name.
 */
const GUIDES = {
  'chef_etablissement_doc.md': {
    slug: 'school-head-guide',
    label: { fr: "Guide du chef d'établissement", en: 'School head guide' },
    group: { fr: 'Utiliser', en: 'Use' },
  },
  'tablette_et_telephone.md': {
    slug: 'tablet-and-phone',
    label: { fr: 'Sur tablette et téléphone', en: 'On tablet and phone' },
    group: { fr: 'Utiliser', en: 'Use' },
  },
  'comment_le_logiciel_calcule.md': {
    slug: 'how-the-software-computes',
    label: { fr: 'Comment le logiciel calcule', en: 'How the software computes' },
    group: { fr: 'Utiliser', en: 'Use' },
  },
  'superadmin_doc.md': {
    slug: 'super-administrator-guide',
    label: { fr: 'Guide du super-administrateur', en: 'Super-administrator guide' },
    group: { fr: 'Installer et administrer', en: 'Install and administer' },
  },
  'choisir_un_fournisseur_llm.md': {
    slug: 'choosing-an-llm-provider',
    label: { fr: 'Choisir un fournisseur de LLM', en: 'Choosing an LLM provider' },
    group: { fr: 'Installer et administrer', en: 'Install and administer' },
  },
}
const OTHER_GROUP = { fr: 'Autres guides', en: 'Other guides' }
const SEMVER_TAG = /^v(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$/
const FRENCH_ONLY_NOTICE =
  '::: info Available in French only\n' +
  'This guide has not been translated yet. Your browser can translate the page; questions in ' +
  'English are welcome on [the forum](https://skolastix.discourse.group/).\n' +
  ':::\n'

const siteDir = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const repoDir = resolve(siteDir, '..')
const targetRoot = join(siteDir, 'guide')
const englishRoot = join(siteDir, 'en', 'guide')

function git(args, options = {}) {
  return execFileSync('git', ['-C', repoDir, ...args], { maxBuffer: 512 * 1024 * 1024, ...options })
}

/** Release tags, newest first (SemVer order: v1.0.0 > v1.0.0-rc.1 > v0.9.0). */
function releaseTags() {
  const parsed = git(['tag', '--list', 'v*']).toString().split('\n')
    .map((tag) => tag.trim())
    .map((tag) => ({ tag, match: SEMVER_TAG.exec(tag) }))
    .filter(({ match }) => match)
    .map(({ tag, match }) => ({ tag, numbers: match.slice(1, 4).map(Number), prerelease: match[4] ?? null }))
  return parsed.sort((a, b) => {
    for (let i = 0; i < 3; i++) if (a.numbers[i] !== b.numbers[i]) return b.numbers[i] - a.numbers[i]
    if (a.prerelease === b.prerelease) return 0
    if (a.prerelease === null) return -1
    if (b.prerelease === null) return 1
    return b.prerelease.localeCompare(a.prerelease, 'en', { numeric: true })
  })
}

/** Extracts user_doc/ as it is at `tag` into a temporary folder; null if the tag has none. */
function extractUserDoc(tag) {
  const tmp = mkdtempSync(join(tmpdir(), 'skolastix-doc-'))
  try {
    const archive = git(['archive', tag, 'user_doc'], { stdio: ['ignore', 'pipe', 'ignore'] })
    execFileSync('tar', ['-x', '-C', tmp], { input: archive })
  } catch {
    rmSync(tmp, { recursive: true, force: true })
    return null
  }
  return { dir: join(tmp, 'user_doc'), cleanup: () => rmSync(tmp, { recursive: true, force: true }) }
}

const pageSlug = (file) => GUIDES[file]?.slug ?? file.replace(/\.md$/, '')

/** Rewrites one relative link target of a guide (see the header comment). */
function rewriteLink(target, { sourceDir, guideFiles, gitRef }) {
  if (/^([a-z]+:|#|\/)/i.test(target)) return target
  const [path, anchor = ''] = target.split(/(?=#)/)
  const repoPath = posix.normalize(posix.join('user_doc', path))
  const inUserDoc = repoPath.startsWith('user_doc/') ? repoPath.slice('user_doc/'.length) : null
  if (inUserDoc && guideFiles.has(inUserDoc)) return `./${pageSlug(inUserDoc)}${anchor}`
  if (inUserDoc?.startsWith('screenshots/') && existsSync(join(sourceDir, inUserDoc))) return target
  const kind = path.endsWith('/') ? 'tree' : 'blob'
  return `${REPO_URL}/${kind}/${gitRef}/${repoPath}${anchor}`
}

/** Writes one markdown page with its frontmatter (a list of `key: value` lines). */
function writePage(file, frontmatter, markdown) {
  writeFileSync(file, `---\n${frontmatter.join('\n')}\n---\n\n${markdown}`)
}

/**
 * Writes one documentation version into guide/<id>/ (French) and en/guide/<id>/ (English copy)
 * and returns its description for versions.json.
 */
function writeVersion({ id, labels, tag = null, sourceDir, gitRef, editable, searchable }) {
  const frenchDir = join(targetRoot, id)
  const englishDir = join(englishRoot, id)
  mkdirSync(frenchDir, { recursive: true })
  mkdirSync(englishDir, { recursive: true })
  const guideFiles = new Set(readdirSync(sourceDir).filter((name) => name.endsWith('.md')))
  const searchLines = searchable ? [] : ['search: false']
  const pages = []
  for (const file of guideFiles) {
    const markdown = readFileSync(join(sourceDir, file), 'utf8')
      .replace(/(\]\()([^)\s]+)(\))/g, (all, open, target, close) =>
        open + rewriteLink(target, { sourceDir, guideFiles, gitRef }) + close)
    const editLine = editable ? `source: user_doc/${file}` : 'editLink: false'
    const slug = pageSlug(file)
    writePage(join(frenchDir, `${slug}.md`), [editLine, ...searchLines], markdown)
    // English copy, indexed like the French one: technical terms (TRMD, STS-web, install.sh…) are
    // the same in both languages.
    writePage(join(englishDir, `${slug}.md`), [editLine, ...searchLines],
      `${FRENCH_ONLY_NOTICE}\n<div lang="fr">\n\n${markdown}\n\n</div>\n`)
    const title = /^#\s+(.+)$/m.exec(markdown)?.[1] ?? slug
    pages.push({
      slug,
      labels: GUIDES[file]?.label ?? { fr: title, en: title },
      groups: GUIDES[file]?.group ?? OTHER_GROUP,
    })
  }
  if (existsSync(join(sourceDir, 'screenshots'))) {
    cpSync(join(sourceDir, 'screenshots'), join(frenchDir, 'screenshots'), { recursive: true })
    cpSync(join(sourceDir, 'screenshots'), join(englishDir, 'screenshots'), { recursive: true })
  }
  const order = Object.values(GUIDES).map((guide) => guide.slug)
  const rank = (slug) => (order.includes(slug) ? order.indexOf(slug) : order.length)
  pages.sort((a, b) => rank(a.slug) - rank(b.slug) || a.labels.fr.localeCompare(b.labels.fr, 'fr'))

  for (const [lang, dir] of [['fr', frenchDir], ['en', englishDir]]) {
    const list = pages.map((page) => `- [${page.labels[lang]}](./${page.slug})`).join('\n')
    writePage(join(dir, 'index.md'), [`title: Documentation — ${labels[lang]}`, 'editLink: false', ...searchLines],
      `# Documentation — ${labels[lang]}\n\n${lang === 'en' ? FRENCH_ONLY_NOTICE.replace('This guide has', 'These guides have') + '\n' : ''}${list}\n`)
  }
  return { id, labels, tag, pages }
}

rmSync(targetRoot, { recursive: true, force: true })
rmSync(englishRoot, { recursive: true, force: true })
mkdirSync(targetRoot, { recursive: true })

const tags = releaseTags()
const latestTag = tags.find((tag) => tag.prerelease === null)?.tag ?? null
const workingTree = { sourceDir: join(repoDir, 'user_doc'), gitRef: 'main', editable: true }
const versions = []

if (latestTag) {
  const extracted = extractUserDoc(latestTag)
  if (extracted) {
    const label = `latest (${latestTag})`
    versions.push(writeVersion({ id: 'latest', labels: { fr: label, en: label }, tag: latestTag,
      sourceDir: extracted.dir, gitRef: latestTag, editable: true, searchable: true }))
    extracted.cleanup()
  }
}
if (versions.length === 0) {
  versions.push(writeVersion({ id: 'latest',
    labels: { fr: 'latest (en développement, aucune version publiée)', en: 'latest (in development, no version released yet)' },
    ...workingTree, searchable: true }))
}
for (const { tag, prerelease } of tags) {
  const extracted = extractUserDoc(tag)
  if (!extracted) continue
  const labels = prerelease ? { fr: `${tag} (pré-version)`, en: `${tag} (pre-release)` } : { fr: tag, en: tag }
  versions.push(writeVersion({ id: tag, labels, tag, sourceDir: extracted.dir, gitRef: tag, editable: false, searchable: false }))
  extracted.cleanup()
}
if (latestTag) {
  versions.push(writeVersion({ id: 'dev', labels: { fr: 'en développement (main)', en: 'in development (main)' },
    ...workingTree, searchable: false }))
}

writeFileSync(join(targetRoot, 'versions.json'), `${JSON.stringify(versions, null, 2)}\n`)
console.log(`sync-docs: ${versions.map((version) => version.id).join(', ')} → site/guide/ et site/en/guide/`)
