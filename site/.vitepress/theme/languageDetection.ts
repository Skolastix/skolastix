// Picks the site language (French at the root, English under /en/) from the visitor's browser.
// GitHub Pages only serves static files: it cannot read the Accept-Language header, so the choice
// is made in the browser, at the first page load:
// - a language the visitor chose before (stored in localStorage) wins;
// - otherwise, the first of the browser's preferred languages that is French or English;
// - otherwise (Spanish, German…), English.
// If the page is not in that language, the visitor is sent to the same page in the other language
// (both languages have the same pages, see config.mts). Every page then viewed records its
// language as the visitor's choice, so switching with the language menu sticks. Search engine
// robots are never redirected: they index both languages, linked by the hreflang tags.
import { keepReferrerAcrossRedirect } from './analytics'
import type { Router } from 'vitepress'

export type Lang = 'fr' | 'en'

const STORAGE_KEY = 'skolastix-lang'
const ROBOT = /bot|crawl|spider|slurp|lighthouse|facebookexternalhit|embedly|preview/i

/** Language of a path relative to the site base ("en/…" is English, the rest French). */
export function languageOf(relativePath: string): Lang {
  return /^en(\/|$)/.test(relativePath) ? 'en' : 'fr'
}

/** First French or English entry of the browser's preferred languages; English if none. */
export function preferredLanguage(browserLanguages: readonly string[]): Lang {
  for (const language of browserLanguages) {
    const code = language.toLowerCase()
    if (code.startsWith('fr')) return 'fr'
    if (code.startsWith('en')) return 'en'
  }
  return 'en'
}

/** The same page in the other language, as a path relative to the site base. */
export function counterpartPath(relativePath: string, target: Lang): string {
  const frenchPath = relativePath.replace(/^en(\/|$)/, '')
  return target === 'en' ? `en/${frenchPath}` : frenchPath
}

function readChoice(): Lang | null {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    return stored === 'fr' || stored === 'en' ? stored : null
  } catch {
    return null // storage disabled (private browsing settings…): detect every time
  }
}

function recordChoice(lang: Lang): void {
  try {
    localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    // storage disabled: nothing to remember
  }
}

/**
 * Called once, in the browser, when the app starts (theme/index.ts). Returns true when it is
 * redirecting the visitor to the other language: the page is about to be left.
 */
export function setupLanguageDetection(router: Router, base: string): boolean {
  const relative = (pathname: string) => (pathname.startsWith(base) ? pathname.slice(base.length) : pathname.replace(/^\//, ''))
  const current = relative(window.location.pathname)

  if (!ROBOT.test(navigator.userAgent)) {
    const browserLanguages = navigator.languages?.length ? navigator.languages : [navigator.language]
    const wanted = readChoice() ?? preferredLanguage(browserLanguages)
    if (wanted !== languageOf(current)) {
      const { search, hash } = window.location
      // The next page would see this one as its referrer: keep the real origin of the visit.
      keepReferrerAcrossRedirect()
      window.location.replace(`${base}${counterpartPath(current, wanted)}${search}${hash}`)
      return true
    }
  }

  recordChoice(languageOf(current))
  const previousHook = router.onAfterRouteChange
  router.onAfterRouteChange = async (to) => {
    await previousHook?.(to)
    recordChoice(languageOf(relative(new URL(to, window.location.origin).pathname)))
  }
  return false
}
