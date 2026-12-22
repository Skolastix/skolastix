// Copies the user guides from user_doc/ into site/guide/ before each `vitepress dev|build`, so the
// site always publishes the guides as they are in the repository, without a second copy to keep
// in sync by hand. site/guide/ is generated: it is git-ignored and rebuilt from scratch each time.
//
// What is adapted on the way:
// - each guide gets a readable page name (PAGE_NAMES), and links between guides follow;
// - links to repository files outside user_doc/ (`../install.sh`, `../deploy/...`) point to GitHub,
//   since the site only contains the guides;
// - a `source` frontmatter field names the original file, for the "edit on GitHub" link.
// Anchors (`#2-installation-et-démarrage`) are left as is: config.mts computes heading ids the way
// GitHub does.
import { cpSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_BLOB_URL = 'https://github.com/Skolastix/skolastix/blob/main'

/** Page name on the site for each guide; a guide not listed keeps its file name. */
const PAGE_NAMES = {
  'chef_etablissement_doc.md': 'chef-etablissement.md',
  'superadmin_doc.md': 'super-administrateur.md',
  'comment_le_logiciel_calcule.md': 'comment-le-logiciel-calcule.md',
  'choisir_un_fournisseur_llm.md': 'choisir-un-fournisseur-llm.md',
}

const siteDir = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const sourceDir = resolve(siteDir, '..', 'user_doc')
const targetDir = join(siteDir, 'guide')

rmSync(targetDir, { recursive: true, force: true })
mkdirSync(targetDir, { recursive: true })

const guides = readdirSync(sourceDir).filter((name) => name.endsWith('.md'))
for (const name of guides) {
  let markdown = readFileSync(join(sourceDir, name), 'utf8')
  markdown = markdown.replace(/\]\(\.\.\/([^)\s]+)\)/g, `](${REPO_BLOB_URL}/$1)`)
  markdown = markdown.replace(/\]\(([\w-]+\.md)(#[^)\s]*)?\)/g, (link, file, anchor = '') =>
    `](./${PAGE_NAMES[file] ?? file}${anchor})`,
  )
  const frontmatter = `---\nsource: user_doc/${name}\n---\n\n`
  writeFileSync(join(targetDir, PAGE_NAMES[name] ?? name), frontmatter + markdown)
}
cpSync(join(sourceDir, 'screenshots'), join(targetDir, 'screenshots'), { recursive: true })

console.log(`sync-docs: ${guides.length} guides copiés depuis user_doc/ vers site/guide/`)
