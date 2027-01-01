// @vitest-environment node
/**
 * Les types générés (audit d'architecture SEP-3 et GEN-4) suivent leurs sources : régénérés depuis
 * le contrat de l'API et le JSON Schema des `ui.json` commités, ils doivent être identiques aux
 * fichiers commités. Le serveur vérifie de son côté que ces deux sources suivent son code
 * (backend/tests/test_api_contract.py). En cas d'échec : `npm run api:types`.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { renderApiTypes, renderUiTypes } from './codegen';

const TYPES = path.dirname(fileURLToPath(import.meta.url));
const UI_SCHEMA = path.resolve(TYPES, '../../../backend/app/core/modules/ui.schema.json');
const read = (file: string) => fs.readFileSync(file, 'utf8');
const HINT = 'Types générés périmés : lancer `npm run api:types` (frontend) et commiter le résultat.';

describe('types générés depuis le serveur', () => {
  it('api.generated.ts suit api.contract.json', async () => {
    const contract = JSON.parse(read(path.join(TYPES, 'api.contract.json')));
    expect(await renderApiTypes(contract), HINT).toBe(read(path.join(TYPES, 'api.generated.ts')));
  });

  it('ui.generated.ts suit ui.schema.json', async () => {
    const schema = JSON.parse(read(UI_SCHEMA));
    expect(await renderUiTypes(schema), HINT).toBe(read(path.join(TYPES, 'ui.generated.ts')));
  });
});
