/**
 * Règle des imports du front (audit d'architecture MOD-2, architecture.md § 28.J), pendant de
 * backend/tests/test_architecture.py :
 *
 * 1. le socle (tout `src/` hors `src/modules/<module>/`) n'importe jamais un module ;
 * 2. un module (`src/modules/<module>/`, du nom de son module serveur) n'importe que lui-même et les
 *    modules dont il dépend, directement ou non — les `depends` des manifestes du serveur
 *    (backend/app/modules/<module>/__manifest__.py) ;
 * 3. tout dossier de module du front a son module serveur.
 *
 * `src/modules/registry.ts` est le registre du socle (contrat `AppHost`/`AppHooks`, panneaux,
 * widgets) : il appartient au socle, tout le monde peut l'importer. Les imports analysés sont ceux du
 * code ET des tests : `import`/`export … from`, `import()` et `vi.mock()` (un test du socle qui simule
 * un fichier de module en dépend aussi). Les découvertes par motif (`import.meta.glob`, ex. les
 * `index.ts` des modules dans registry.ts, leurs catalogues dans i18n.ts) ne sont pas des imports :
 * c'est le mécanisme qui rend un module optionnel.
 */
import fs from 'node:fs';
import path from 'node:path';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import { parse as parseSfc } from 'vue/compiler-sfc';

const SRC = path.resolve(__dirname);
const MODULES = path.join(SRC, 'modules');
const BACKEND_MODULES = path.resolve(SRC, '../../backend/app/modules');

/**
 * Imports du socle vers un module tolérés, chacun avec sa raison. VIDE : toute entrée ajoutée ici est
 * une dette à résorber (par un branchement de l'hôte, un panneau ou un widget enregistré…).
 * Forme : « fichier du socle (relatif à src/) → fichier du module importé (relatif à src/) ».
 */
const CORE_EXCEPTIONS: Record<string, string> = {};

function sourceFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return ['node_modules', 'pkg', 'i18n'].includes(entry.name) ? [] : sourceFiles(full);
    return /\.(vue|ts|js)$/.test(entry.name) && !entry.name.endsWith('.d.ts') ? [full] : [];
  });
}

/** Code TypeScript d'un fichier (les blocs <script> d'un composant Vue). */
function scriptOf(file: string): string {
  const code = fs.readFileSync(file, 'utf-8');
  if (!file.endsWith('.vue')) return code;
  const { descriptor } = parseSfc(code, { filename: file });
  return [descriptor.script?.content, descriptor.scriptSetup?.content].filter(Boolean).join('\n');
}

/** Spécificateurs relatifs importés par un fichier. */
function importsOf(file: string): string[] {
  const source = ts.createSourceFile(file, scriptOf(file), ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const found: string[] = [];
  const visit = (node: ts.Node) => {
    if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
      found.push(node.moduleSpecifier.text);
    } else if (ts.isCallExpression(node) && node.arguments.length && ts.isStringLiteralLike(node.arguments[0])) {
      const callee = node.expression;
      const isDynamicImport = callee.kind === ts.SyntaxKind.ImportKeyword;
      const isViMock = ts.isPropertyAccessExpression(callee) && ts.isIdentifier(callee.expression)
        && callee.expression.text === 'vi' && ['mock', 'doMock', 'importActual'].includes(callee.name.text);
      if (isDynamicImport || isViMock) found.push(node.arguments[0].text);
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return found.filter((spec) => spec.startsWith('.'));
}

/** Module propriétaire d'un fichier (chemin relatif à src/) ; null : le socle. */
function ownerOf(relative: string): string | null {
  const parts = relative.split('/');
  return parts[0] === 'modules' && parts.length > 2 ? parts[1] : null;
}

/** `depends` des manifestes du serveur (dictionnaires Python littéraux). */
function serverManifests(): Record<string, string[]> {
  const manifests: Record<string, string[]> = {};
  for (const entry of fs.readdirSync(BACKEND_MODULES, { withFileTypes: true })) {
    const file = path.join(BACKEND_MODULES, entry.name, '__manifest__.py');
    if (!entry.isDirectory() || !fs.existsSync(file)) continue;
    const text = fs.readFileSync(file, 'utf-8');
    const depends = /["']depends["']\s*:\s*\[([^\]]*)\]/.exec(text);
    manifests[entry.name] = depends ? [...depends[1].matchAll(/["']([^"']+)["']/g)].map((m) => m[1]) : [];
  }
  return manifests;
}

function closure(name: string, manifests: Record<string, string[]>, seen = new Set<string>()): Set<string> {
  for (const dependency of manifests[name] || []) {
    if (!seen.has(dependency)) {
      seen.add(dependency);
      closure(dependency, manifests, seen);
    }
  }
  return seen;
}

/** Tous les imports relatifs de src/ : { fichier, cible } relatifs à src/. */
function allImports(): Array<{ file: string; target: string }> {
  return sourceFiles(SRC).flatMap((file) => {
    const relative = path.relative(SRC, file).split(path.sep).join('/');
    return importsOf(file).map((spec) => ({
      file: relative,
      target: path.relative(SRC, path.resolve(path.dirname(file), spec)).split(path.sep).join('/'),
    }));
  });
}

describe('règle des imports du front (audit MOD-2)', () => {
  const imports = allImports();
  const manifests = serverManifests();
  const frontendModules = fs.readdirSync(MODULES, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name);

  it('analyse bien les imports (garde-fou du test lui-même)', () => {
    expect(imports.length).toBeGreaterThan(500);
    expect(imports.some(({ file, target }) => file === 'App.vue' && target === 'modules/registry')).toBe(true);
    expect(frontendModules).toContain('timetable_base');
    expect(manifests.timetable_base).toContain('base_school');
  });

  it('le socle n\'importe aucun module', () => {
    const offenders = imports
      .filter(({ file, target }) => ownerOf(file) === null && ownerOf(target) !== null)
      .map(({ file, target }) => `${file} → ${target}`)
      .filter((line) => !(line in CORE_EXCEPTIONS));
    expect(offenders).toEqual([]);
  });

  it('les exceptions du socle sont encore utiles', () => {
    const lines = new Set(imports.map(({ file, target }) => `${file} → ${target}`));
    expect(Object.keys(CORE_EXCEPTIONS).filter((line) => !lines.has(line))).toEqual([]);
  });

  it('un module n\'importe que les modules dont il dépend', () => {
    const offenders = imports.flatMap(({ file, target }) => {
      const owner = ownerOf(file);
      const imported = ownerOf(target);
      if (!owner || !imported || imported === owner) return [];
      return closure(owner, manifests).has(imported) ? [] : [`${file} → ${target} (${imported} absent des dépendances de ${owner})`];
    });
    expect(offenders).toEqual([]);
  });

  it('chaque dossier de module du front a son module serveur', () => {
    expect(frontendModules.filter((name) => !(name in manifests))).toEqual([]);
  });
});
