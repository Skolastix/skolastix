// Garde des jetons de design (R1 de l'audit specs/archive/audit_design_rgaa.md, architecture.md § 30) :
// aucune couleur écrite en dur hors de assets/tokens.css. Les composants n'emploient que les
// jetons sémantiques (--color-*), si bien que changer de charte ne touche qu'un fichier.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { describe, expect, it } from 'vitest';

const SRC = __dirname;

/** Fichiers autorisés à contenir des couleurs littérales, avec la raison. */
const ALLOWED: Record<string, string> = {
  'assets/tokens.css': 'le fichier des jetons lui-même',
  'utils/recordColors.ts': "couleurs DONNÉES choisies par l'utilisateur et stockées en base",
  'components/widgets/WebcamCaptureModal.vue': "repères dessinés sur l'image de la caméra, indépendants du thème",
  'modules/llm_base/copy.ts': 'HTML collé dans une autre application : styles en ligne obligatoires',
};
/** Dossiers hors périmètre : panneaux du visualiseur d'emploi du temps (audit, § 0). */
const ALLOWED_DIRS = ['modules/timetable_base/', 'modules/timetable_solver/'];

const COLOR = /#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|:\s*(?:white|black)\s*[;!}]/;

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return walk(path);
    return /\.(vue|ts|css)$/.test(name) && !name.endsWith('.test.ts') ? [path] : [];
  });
}

/** Retire les commentaires (CSS, JS, HTML), où citer une couleur reste permis. */
function stripComments(source: string): string {
  // Chaque commentaire est remplacé par ses seuls retours à la ligne : les numéros de ligne
  // signalés restent ceux du fichier.
  const blank = (comment: string) => comment.replace(/[^\n]/g, '');
  return source
    .replace(/\/\*[\s\S]*?\*\//g, blank)
    .replace(/<!--[\s\S]*?-->/g, blank)
    .replace(/(^|[^:'"])\/\/.*$/gm, '$1');
}

describe('jetons de design', () => {
  it("n'écrit aucune couleur en dur hors de assets/tokens.css", () => {
    const offenders: string[] = [];
    for (const path of walk(SRC)) {
      const rel = relative(SRC, path).split('\\').join('/');
      if (rel in ALLOWED || ALLOWED_DIRS.some((dir) => rel.startsWith(dir))) continue;
      stripComments(readFileSync(path, 'utf8')).split('\n').forEach((line, index) => {
        if (COLOR.test(line)) offenders.push(`${rel}:${index + 1}  ${line.trim()}`);
      });
    }
    expect(offenders).toEqual([]);
  });

  it("n'emploie que des variables CSS définies", () => {
    const defined = new Set<string>();
    const used = new Map<string, string>();
    for (const path of walk(SRC)) {
      const source = readFileSync(path, 'utf8');
      for (const match of source.matchAll(/(--[a-z0-9-]+)\s*:/g)) defined.add(match[1]);
      for (const match of source.matchAll(/setProperty\('(--[a-z0-9-]+)'/g)) defined.add(match[1]);
      // Variables posées par une liaison de style Vue : :style="{ '--per-row': … }"
      for (const match of source.matchAll(/'(--[a-z0-9-]+)'\s*:/g)) defined.add(match[1]);
      for (const match of source.matchAll(/var\((--[a-z0-9-]+)/g)) {
        if (!used.has(match[1])) used.set(match[1], relative(SRC, path));
      }
    }
    const missing = [...used].filter(([name]) => !defined.has(name)).map(([name, file]) => `${name} (${file})`);
    expect(missing).toEqual([]);
  });
});
