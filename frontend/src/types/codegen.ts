// Génération des types TypeScript tirés du serveur (audit d'architecture SEP-3 et GEN-4,
// architecture.md § 5.J et § 28.R) — utilisée par `npm run api:types` (scripts/api-types.mjs) et
// par le test qui vérifie que les fichiers commités sont à jour (codegen.test.ts). Jamais importée par
// l'application.
//
// - `api.generated.ts` : depuis `api.contract.json`, le contrat de l'API pour l'interface (routes
//   spécifiques, modèles « cœur », backend/app/core/api/contract.py) ;
// - `ui.generated.ts` : depuis `backend/app/core/modules/ui.schema.json`, le JSON Schema des
//   `ui.json` (backend/app/core/modules/ui_schema.py), présenté à openapi-typescript comme les
//   schémas d'un document OpenAPI 3.1 (dont les schémas SONT du JSON Schema 2020-12).
import openapiTS, { astToString } from 'openapi-typescript';
import type { OpenAPI3 } from 'openapi-typescript';

const HEADER = (source: string) => `// Fichier généré par \`npm run api:types\` depuis ${source} — ne pas le modifier à la main.\n\n`;

// Mêmes options pour les deux fichiers : un type par schéma exporté sous son nom (`ListConfig`,
// `teachers_ReadPayload`), sans le préfixe `Schema` ; une valeur par défaut ne rend pas une clé
// obligatoire (le contrat n'en porte pas, le schéma des écrans non plus).
const OPTIONS = {
  rootTypes: true,
  rootTypesNoSchemaPrefix: true,
  rootTypesKeepCasing: true,
  defaultNonNullable: false,
  silent: true,
} as const;

/** Types de l'API, depuis le contrat (document OpenAPI réduit). */
export async function renderApiTypes(contract: OpenAPI3): Promise<string> {
  const ast = await openapiTS(contract, OPTIONS);
  return HEADER('src/types/api.contract.json (backend/app/core/api/contract.py)') + astToString(ast);
}

/** Types des écrans (`ui.json`), depuis leur JSON Schema (`$defs`). */
export async function renderUiTypes(uiSchema: { $defs: Record<string, unknown> }): Promise<string> {
  const schemas = JSON.parse(JSON.stringify(uiSchema.$defs).replaceAll('"#/$defs/', '"#/components/schemas/'));
  const document = {
    openapi: '3.1.0',
    info: { title: 'ui.json', version: '1' },
    paths: {},
    components: { schemas },
  } as OpenAPI3;
  const ast = await openapiTS(document, OPTIONS);
  return HEADER('backend/app/core/modules/ui.schema.json (ui_schema.py)') + astToString(ast);
}
