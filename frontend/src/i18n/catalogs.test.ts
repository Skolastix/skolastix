// Catalogues de traduction de l'interface (voir specs/architecture.md § 28.L).
//
// 1. Relevé de contrôle par un VRAI analyseur (compilateur de Vue et de TypeScript) : chaque texte
//    passé à `$gettext`, `$ngettext`, `$pgettext` ou `$npgettext` doit figurer dans le `.po` de son
//    catalogue, pour chaque langue. Le relevé de vue3-gettext (`npm run i18n:extract`) n'analyse pas
//    vraiment la syntaxe et peut sauter un texte sans prévenir (specs/archive/plan_traductions.md § 12) : ce
//    test le rattrape. En cas d'échec, lancer `npm run i18n:extract`, puis traduire.
// 2. Le premier argument est toujours un texte littéral : ni variable, ni concaténation (le relevé ne
//    les verrait pas).
// 3. Le greffon Vite compile les `.po` exactement comme `vue-gettext-compile`.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import PO from 'pofile';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import { parse as parseSfc } from 'vue/compiler-sfc';
import { compilePo } from '../../vite-plugin-po';
import { isRecord } from '../utils/records';

const FRONTEND = path.resolve(__dirname, '../..');
const SRC = path.join(FRONTEND, 'src');

/** Position des arguments : texte, pluriel, contexte. */
const KEYWORDS: Record<string, { msgid: number; plural?: number; context?: number }> = {
  $gettext: { msgid: 0 },
  $ngettext: { msgid: 0, plural: 1 },
  $pgettext: { context: 0, msgid: 1 },
  $npgettext: { context: 0, msgid: 1, plural: 2 },
};

interface Found { file: string; msgid?: string; plural?: string; context?: string; error?: string }

function sourceFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === 'node_modules' || entry.name === 'pkg' ? [] : sourceFiles(full);
    return /\.(vue|ts)$/.test(entry.name) && !/\.test\.ts$/.test(entry.name) && !entry.name.endsWith('.d.ts') ? [full] : [];
  });
}

function literal(node: ts.Node | undefined): string | undefined {
  if (node && (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node))) return node.text;
  return undefined;
}

function scan(code: string, file: string, found: Found[]): void {
  const source = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node)) {
      const callee = node.expression;
      const name = ts.isIdentifier(callee) ? callee.text : ts.isPropertyAccessExpression(callee) ? callee.name.text : '';
      const spec = Object.hasOwn(KEYWORDS, name) ? KEYWORDS[name] : undefined;
      if (spec) {
        const msgid = literal(node.arguments[spec.msgid]);
        const plural = spec.plural === undefined ? undefined : literal(node.arguments[spec.plural]);
        const context = spec.context === undefined ? undefined : literal(node.arguments[spec.context]);
        if (msgid === undefined || (spec.plural !== undefined && plural === undefined) || (spec.context !== undefined && context === undefined)) {
          found.push({ file, error: `${name}(${node.arguments.map((a) => a.getText(source)).join(', ').slice(0, 80)}) : texte non littéral` });
        } else {
          found.push({ file, msgid, plural, context });
        }
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
}

// Nœuds de l'arbre d'un gabarit (@vue/compiler-core) lus champ par champ : texte d'une expression
// (`content.content` d'une interpolation, `exp.content` d'une directive), enfants et branches.
const expressionText = (value: unknown) => (isRecord(value) && typeof value.content === 'string' ? value.content : '');
const nodeList = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);

function templateExpressions(node: unknown, out: string[]): void {
  if (!isRecord(node)) return;
  if (node.type === 5 && expressionText(node.content)) out.push(expressionText(node.content)); // {{ }}
  for (const prop of nodeList(node.props)) {
    if (isRecord(prop) && prop.type === 7 && expressionText(prop.exp)) out.push(expressionText(prop.exp)); // :attr, v-if, @event…
  }
  for (const child of nodeList(node.children)) templateExpressions(child, out);
  for (const branch of nodeList(node.branches)) templateExpressions(branch, out);
}

function collect(): Found[] {
  const found: Found[] = [];
  for (const file of sourceFiles(SRC)) {
    const relative = path.relative(FRONTEND, file);
    const code = fs.readFileSync(file, 'utf-8');
    if (!file.endsWith('.vue')) {
      scan(code, relative, found);
      continue;
    }
    const { descriptor } = parseSfc(code, { filename: file });
    for (const block of [descriptor.script, descriptor.scriptSetup]) if (block) scan(block.content, relative, found);
    if (descriptor.template?.ast) {
      const expressions: string[] = [];
      templateExpressions(descriptor.template.ast, expressions);
      for (const expression of expressions) scan(expression, relative, found);
    }
  }
  return found;
}

/** Dossier du catalogue d'un fichier source : commun, ou celui de son module. */
function catalogDir(file: string): string {
  const match = file.match(/^src\/modules\/([^/]+)\//);
  return match ? path.join(SRC, 'modules', match[1], 'i18n') : path.join(SRC, 'i18n');
}

function poFiles(dir: string): string[] {
  return fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => f.endsWith('.po')).map((f) => path.join(dir, f)) : [];
}

describe('catalogues de traduction de l\'interface', () => {
  const found = collect();

  it('ne passe que des textes littéraux aux fonctions de traduction', () => {
    expect(found.length).toBeGreaterThan(400); // le relevé de contrôle voit bien le code
    expect(found.filter((f) => f.error).map((f) => `${f.file} : ${f.error}`)).toEqual([]);
  });

  it('a chaque texte dans le .po de son catalogue, pour chaque langue', () => {
    const missing: string[] = [];
    const cache = new Map<string, Set<string>>();
    for (const item of found.filter((f) => !f.error)) {
      const files = poFiles(catalogDir(item.file));
      if (!files.length) missing.push(`${item.file} : aucun catalogue (${catalogDir(item.file)})`);
      for (const poFile of files) {
        if (!cache.has(poFile)) {
          const po = PO.parse(fs.readFileSync(poFile, 'utf-8'));
          cache.set(poFile, new Set(po.items.filter((i) => !i.obsolete).map((i) => `${i.msgctxt || ''}\u0004${i.msgid}\u0004${i.msgid_plural || ''}`)));
        }
        const key = `${item.context || ''}\u0004${item.msgid}\u0004${item.plural || ''}`;
        if (!cache.get(poFile)!.has(key)) missing.push(`${path.relative(FRONTEND, poFile)} : ${JSON.stringify(item.msgid)} (${item.file})`);
      }
    }
    expect([...new Set(missing)]).toEqual([]);
  });

  it('compile les .po comme vue-gettext-compile', () => {
    const catalogs = [path.join(SRC, 'i18n'), ...fs.readdirSync(path.join(SRC, 'modules')).map((m) => path.join(SRC, 'modules', m, 'i18n'))]
      .filter((dir) => poFiles(dir).length);
    expect(catalogs.length).toBeGreaterThan(0);
    const workdir = fs.mkdtempSync(path.join(os.tmpdir(), 'klepsydrix-po-'));
    try {
      for (const dir of catalogs) {
        for (const poFile of poFiles(dir)) {
          const language = path.basename(poFile, '.po');
          const config = path.join(workdir, 'gettext.config.cjs');
          fs.writeFileSync(config, `module.exports = ${JSON.stringify({ output: { path: dir, locales: [language], flat: true, jsonPath: path.join(workdir, 'out.json') } })};`);
          execFileSync('npx', ['vue-gettext-compile', '--config', config], { cwd: FRONTEND, stdio: 'pipe' });
          const reference = JSON.parse(fs.readFileSync(path.join(workdir, 'out.json'), 'utf-8'))[language];
          expect(compilePo(fs.readFileSync(poFile, 'utf-8'))).toEqual(reference);
        }
      }
    } finally {
      fs.rmSync(workdir, { recursive: true, force: true });
    }
  }, 60_000);
});
