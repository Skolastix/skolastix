// Audience measurement with Umami Cloud (specs/architecture.md §27.G, page privacy.md).
//
// The script is loaded from here rather than from the <head> of config.mts, so that it receives
// the visitor identifier: a random value kept in local storage for 12 months at most, counted
// from its creation and never extended (CNIL exemption, which allows 13 months). It links the
// visits of one browser over time, for return-visit statistics only.
//
// The visitor can refuse the measurement on the privacy page (AnalyticsOptOut.vue): the script is
// then not loaded, and the identifier is deleted.

/** Site declared in Umami Cloud: public, it appears in every page. */
const UMAMI_WEBSITE_ID = 'cdfe168f-f5a8-4cc0-84bd-7d5078344c30'
const UMAMI_SCRIPT_URL = 'https://cloud.umami.is/script.js'
/** Only the real site sends anything: local runs (npm run dev, preview) and forks stay silent. */
const COUNTED_DOMAINS = 'skolastix.app'

/** Set by the opt-out; also read by the Umami script itself before every send. */
export const OPT_OUT_KEY = 'umami.disabled'
const VISITOR_KEY = 'skolastix-visitor'
const VISITOR_LIFETIME_MONTHS = 12

/** Origin of the visit, kept across the language redirect (sessionStorage: this tab only). */
const REFERRER_KEY = 'skolastix-referrer'
/** Name of the window function the Umami script calls before each send (data-before-send). */
const BEFORE_SEND = 'skolastixBeforeSend'

interface StoredVisitor {
  id: string
  /** ISO date after which a new identifier replaces this one. */
  expires: string
}

export function isOptedOut(): boolean {
  try {
    return localStorage.getItem(OPT_OUT_KEY) !== null
  } catch {
    return false
  }
}

/** Refuse (true) or accept again (false) the measurement in this browser. */
export function setOptedOut(optedOut: boolean): void {
  try {
    if (optedOut) {
      localStorage.setItem(OPT_OUT_KEY, '1')
      localStorage.removeItem(VISITOR_KEY)
    } else {
      localStorage.removeItem(OPT_OUT_KEY)
      startAnalytics()
    }
  } catch {
    // storage disabled: no identifier was ever kept
  }
}

function readVisitor(): StoredVisitor | null {
  try {
    const visitor = JSON.parse(localStorage.getItem(VISITOR_KEY) ?? 'null') as StoredVisitor | null
    if (typeof visitor?.id !== 'string' || !(new Date(visitor.expires).getTime() > Date.now())) return null
    return visitor
  } catch {
    return null
  }
}

/** The identifier of this browser, created on the first visit and renewed once it has expired. */
function visitorId(): string | undefined {
  const current = readVisitor()
  if (current) return current.id
  if (typeof crypto?.randomUUID !== 'function') return undefined
  const expires = new Date()
  expires.setMonth(expires.getMonth() + VISITOR_LIFETIME_MONTHS)
  const visitor: StoredVisitor = { id: crypto.randomUUID(), expires: expires.toISOString() }
  try {
    localStorage.setItem(VISITOR_KEY, JSON.stringify(visitor))
  } catch {
    return undefined // storage disabled: measured without identifier, like a new visitor each time
  }
  return visitor.id
}

/**
 * Called just before the language detection sends the visitor to the other language: the next page
 * would see the page left as its referrer, and the real origin of the visit (search engine, forum,
 * link in an e-mail…) would be lost.
 */
export function keepReferrerAcrossRedirect(): void {
  try {
    if (document.referrer && new URL(document.referrer).origin !== window.location.origin) {
      sessionStorage.setItem(REFERRER_KEY, document.referrer)
    }
  } catch {
    // storage disabled: the redirected visit is counted as internal
  }
}

/** The origin kept by keepReferrerAcrossRedirect(), handed to the first page view only. */
function takeKeptReferrer(): string | undefined {
  try {
    const referrer = sessionStorage.getItem(REFERRER_KEY) ?? undefined
    sessionStorage.removeItem(REFERRER_KEY)
    return referrer
  } catch {
    return undefined
  }
}

/**
 * Loads the Umami script, once, unless the visitor refused the measurement. Called when the app
 * starts (theme/index.ts) and when the visitor accepts the measurement again. The script then
 * counts the current page and every page change of the single-page app on its own.
 */
export function startAnalytics(): void {
  if (isOptedOut()) return
  const id = visitorId()
  if (document.querySelector(`script[src="${UMAMI_SCRIPT_URL}"]`)) {
    // Accepted again after a refusal on this page: the script, already there, still holds the
    // identifier deleted by the refusal.
    if (id) (window as { umami?: { identify(id: string): void } }).umami?.identify(id)
    return
  }
  const script = document.createElement('script')
  script.defer = true
  script.src = UMAMI_SCRIPT_URL
  script.dataset.websiteId = UMAMI_WEBSITE_ID
  script.dataset.domains = COUNTED_DOMAINS
  if (id) script.dataset.distinctId = id
  let keptReferrer = takeKeptReferrer()
  if (keptReferrer) {
    // The first page view (an event without name) carries the origin of the visit.
    ;(window as unknown as Record<string, unknown>)[BEFORE_SEND] = (type: string, payload: Record<string, unknown>) => {
      if (keptReferrer && type === 'event' && !payload.name) {
        payload.referrer = keptReferrer
        keptReferrer = undefined
      }
      return payload
    }
    script.dataset.beforeSend = BEFORE_SEND
  }
  document.head.appendChild(script)
}
