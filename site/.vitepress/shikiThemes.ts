import type { ThemeRegistration } from 'shiki'

/**
 * Coloration syntaxique des blocs de code aux couleurs de la charte (frontend/src/assets/tokens.css,
 * specs/architecture.md § 30) : sarcelle, neutres zinc, un ambre pour les variables. Elle remplace
 * les thèmes github-light / github-dark de VitePress, dont le violet (#6F42C1) et les bleus (#005CC5,
 * #032F62) contredisaient la charte (aucun bleu, aucun violet).
 *
 * Mêmes portées (scopes TextMate) que les thèmes GitHub, pour une coloration aussi lisible.
 * Contrastes mesurés sur le fond des blocs (--vp-code-block-bg : #F6F6F7 en clair, #161618 en
 * sombre), tous ≥ 4,5:1 : le plus faible est l'ambre clair, à 4,65:1.
 */
type Role = 'text' | 'comment' | 'entity' | 'keyword' | 'string' | 'variable' | 'invalid' | 'muted'

const PALETTE: Record<'light' | 'dark', Record<Role, string>> = {
  light: {
    text: '#18181B',     // zinc-900, 16,4:1
    comment: '#68686F',  // zinc-500, 5,1:1
    entity: '#0F766E',   // teal-700 (accent), 5,1:1 : commandes, fonctions, clés YAML
    keyword: '#115E59',  // teal-800, 7,0:1 : mots-clés, constantes, options
    string: '#52525B',   // zinc-600, 7,2:1
    variable: '#B45309', // amber-700, 4,65:1
    invalid: '#B91C1C',  // red-700, 6,0:1
    muted: '#52525B',
  },
  dark: {
    text: '#E4E4E7',     // zinc-100, 14,2:1
    comment: '#A1A1AA',  // zinc-300, 7,1:1
    entity: '#2DD4BF',   // teal-400 (accent sombre), 9,7:1
    keyword: '#5EEAD4',  // teal-300, 12,2:1
    string: '#D4D4D8',   // zinc-200, 12,2:1
    variable: '#FBBF24', // amber-400, 10,8:1
    invalid: '#F87171',  // red-400, 6,5:1
    muted: '#A1A1AA',
  },
}

const SCOPES: [Role, string[]][] = [
  ['comment', ['comment', 'punctuation.definition.comment', 'string.comment']],
  ['keyword', ['constant', 'entity.name.constant', 'variable.other.constant', 'variable.language',
    'support', 'meta.property-name', 'string variable', 'keyword', 'storage', 'storage.type']],
  ['entity', ['entity', 'entity.name', 'entity.name.tag', 'meta.diff.range', 'markup.heading']],
  ['text', ['variable.parameter.function', 'variable.other', 'storage.modifier.package',
    'storage.modifier.import', 'markup.italic']],
  ['string', ['string', 'punctuation.definition.string', 'string punctuation.section.embedded source',
    'string.regexp', 'constant.other.reference.link', 'string.other.link', 'markup.quote']],
  ['variable', ['variable', 'markup.changed']],
  ['invalid', ['invalid.broken', 'invalid.deprecated', 'invalid.illegal', 'invalid.unimplemented',
    'markup.deleted']],
  ['muted', ['brackethighlighter.tag', 'brackethighlighter.curly', 'brackethighlighter.round']],
]

function theme(type: 'light' | 'dark'): ThemeRegistration {
  const colors = PALETTE[type]
  return {
    name: `skolastix-${type}`,
    type,
    fg: colors.text,
    bg: type === 'light' ? '#F6F6F7' : '#161618',
    tokenColors: SCOPES.map(([role, scope]) => ({ scope, settings: { foreground: colors[role] } })),
  }
}

export const shikiThemes = { light: theme('light'), dark: theme('dark') }
