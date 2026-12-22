import { createContentLoader } from 'vitepress'

export interface Post {
  title: string
  url: string
  date: string
  description: string
}

// Every site/en/news/*.md (English news) except the index, newest first. Each post gives
// `title`, `date` (YYYY-MM-DD) and `description` in its frontmatter. Same file names as the French
// news (site/news/), so the language menu finds the translation.
export default createContentLoader('en/news/*.md', {
  transform(pages): Post[] {
    return pages
      .filter((page) => !page.url.endsWith('/en/news/'))
      .map((page) => ({
        title: page.frontmatter.title,
        url: page.url,
        // YAML reads `date: 2026-12-22` as a Date object (midnight UTC).
        date: new Date(page.frontmatter.date).toISOString().slice(0, 10),
        description: page.frontmatter.description ?? '',
      }))
      .sort((a, b) => b.date.localeCompare(a.date))
  },
})
