#!/usr/bin/env node
// Types TypeScript tirés du serveur (audit d'architecture SEP-3 et GEN-4, architecture.md § 5.J) :
//
//   npm run api:types
//
// 1. le serveur écrit le contrat de l'API pour l'interface (`src/types/api.contract.json`,
//    backend/app/core/api/contract.py) et le JSON Schema des `ui.json`
//    (backend/app/core/modules/ui.schema.json, ui_schema.py) — avec l'environnement Python du dépôt
//    (`backend/.venv`), l'instance de développement (tous les modules) ;
// 2. openapi-typescript en génère `src/types/api.generated.ts` et `src/types/ui.generated.ts`
//    (src/types/codegen.ts).
//
// Les quatre fichiers sont commités ; `codegen.test.ts` (Vitest) et `test_api_contract.py` (pytest)
// vérifient qu'ils suivent le code.
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { renderApiTypes, renderUiTypes } from '../src/types/codegen.ts';

const FRONTEND = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const REPO = path.resolve(FRONTEND, '..');
const TYPES = path.join(FRONTEND, 'src', 'types');
const UI_SCHEMA = path.join(REPO, 'backend', 'app', 'core', 'modules', 'ui.schema.json');

function python() {
  const candidates = [
    path.join(REPO, 'backend', '.venv', 'bin', 'python'),
    path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  ];
  const found = candidates.find((candidate) => fs.existsSync(candidate));
  if (!found) throw new Error('Environnement Python introuvable (backend/.venv) : lancer install.sh.');
  return found;
}

for (const module of ['backend.app.core.api.contract', 'backend.app.core.modules.ui_schema']) {
  const result = spawnSync(python(), ['-m', module], { cwd: REPO, stdio: 'inherit' });
  if (result.status !== 0) process.exit(result.status ?? 1);
}

const contract = JSON.parse(fs.readFileSync(path.join(TYPES, 'api.contract.json'), 'utf8'));
fs.writeFileSync(path.join(TYPES, 'api.generated.ts'), await renderApiTypes(contract));
const uiSchema = JSON.parse(fs.readFileSync(UI_SCHEMA, 'utf8'));
fs.writeFileSync(path.join(TYPES, 'ui.generated.ts'), await renderUiTypes(uiSchema));
console.log('Écrits : src/types/api.generated.ts, src/types/ui.generated.ts');
