// Conversion du schéma publié en champs de fiche et en colonnes de liste, pour les écrans génériques
// (audit d'architecture GEN-1 : sortie d'App.vue avec le contrôleur d'écran, useListFormScreen.ts).
// Fonctions pures : elles ne lisent que le service de schéma (services/resourceSchema.ts) et ce qu'on
// leur passe.
import { interfaceTypeOf, jsonTypeOf, relationTarget, type ObjectSchema, type ResourceSchema } from '../services/resourceSchema';
import { relationNameOf } from '../utils/relationNames';
import { measureTextWidth } from '../utils/measureText';
import type { FieldType } from '../types/ui';
import type { Panel } from '../types';

/** Une ligne de liste ou un enregistrement, tel que l'API générique le renvoie. */
export type ScreenRecord = Record<string, unknown>;

/** Ce que les écrans lisent d'un panneau : celui du ui.json, enrichi des droits par /api/ui/menus
 *  (`Panel`, types/index.ts), plus le nom de la relation d'une fiche ouverte par une relation. */
export type ScreenPanelConfig = Partial<Panel> & { relationName?: string };

// ==========================================
// CHAMPS TECHNIQUES (voir backend/app/core/models/base.py — AUDIT_COLUMNS)
// ==========================================
// `id` et les quatre champs d'audit existent sur toutes les ressources, mais n'ont d'intérêt que
// ponctuellement (audit, support, débogage) : les afficher d'office ajouterait cinq colonnes de
// bruit à chaque liste et cinq champs à chaque formulaire. Ils sont donc écartés de la génération
// automatique — et RÉINTRODUITS dès qu'une vue les nomme explicitement dans `listConfig.columns`
// ou `formConfig.fields` (ui.json).
// `external_id` : identifiant externe (import et export génériques, architecture.md § 29.H).
export const TECHNICAL_FIELD_KEYS = new Set(['id', 'create_user_id', 'write_user_id', 'create_date', 'write_date', 'external_id']);
// Champs d'audit (models/base.py::AUDIT_COLUMNS) : toujours dans les champs du modèle — triables,
// filtrables, regroupables —, jamais affichés d'office (voir buildFormFields).
const AUDIT_FIELD_KEYS = ['create_date', 'write_date', 'create_user_id', 'write_user_id'];

// Clés réellement demandées par la configuration d'une vue. Les colonnes sont un objet
// {clé: config} ; les champs de formulaire, un arbre (groupes, onglets, pages) dont les feuilles
// sont soit une chaîne, soit un objet à `key` — d'où le parcours récursif.
function collectConfiguredKeys(node: unknown, into = new Set<string>()): Set<string> {
  if (!node) return into;
  if (typeof node === 'string') {
    into.add(node);
    return into;
  }
  if (Array.isArray(node)) {
    node.forEach(child => collectConfiguredKeys(child, into));
    return into;
  }
  if (typeof node === 'object') {
    const record = node as ScreenRecord;
    if (typeof record.key === 'string') into.add(record.key);
    ['children', 'pages', 'fields', 'elements'].forEach(prop => {
      if (record[prop]) collectConfiguredKeys(record[prop], into);
    });
  }
  return into;
}

type PanelOrPanels = ScreenPanelConfig | ScreenPanelConfig[] | null | undefined;

// `panels` : un panneau, ou l'ensemble des panneaux d'un onglet — les métadonnées de champ sont
// portées par la RESSOURCE, pas par le panneau : un champ technique réclamé par la liste doit être
// résolu même quand c'est le formulaire voisin qui consomme cette configuration (sans quoi la
// colonne s'afficherait sans son libellé ni son caractère non modifiable).
export function configuredColumnKeys(panels: PanelOrPanels): Set<string> {
  const list = Array.isArray(panels) ? panels : [panels];
  return new Set(list.flatMap((p) => Object.keys(p?.listConfig?.columns || {})));
}

export function configuredFieldKeys(panels: PanelOrPanels): Set<string> {
  const list = Array.isArray(panels) ? panels : [panels];
  const keys = new Set<string>();
  list.forEach((p) => collectConfiguredKeys(p?.formConfig?.fields, keys));
  return keys;
}

/** Colonne générée pour GenericList. */
export interface ScreenColumn { key: string; label: string; width?: number }

// Configurations dynamiques de colonnes pour GenericList. Largeur : mesure réelle (canvas) dans la
// police de l'interface (`--font-sans`, voir utils/measureText.ts), la même que le texte affiché en
// cellule (.body-td, 13px). `requestedKeys` : clés explicitement nommées par le panneau (voir
// TECHNICAL_FIELD_KEYS) — seules celles-là ramènent un champ technique dans la liste des candidats.
export function buildColumnsConfig(schema: ResourceSchema, model: string, items: ScreenRecord[], requestedKeys: Set<string> = new Set()): ScreenColumn[] {
  const readSchema = schema.schema(model, 'ReadPayload');
  if (!readSchema || !readSchema.properties) return [];
  const columns: ScreenColumn[] = [];
  for (const [key, prop] of Object.entries(readSchema.properties)) {
    // display_name et les champs de support (info={"hidden": True}) ne sont jamais des colonnes.
    // Les champs techniques (id, audit) ne le sont que si la vue les demande explicitement.
    if (key === 'display_name' || prop.hidden === true) continue;
    if (TECHNICAL_FIELD_KEYS.has(key) && !requestedKeys.has(key)) continue;

    let colWidth = prop.list_width;
    if (!colWidth && prop.widget === 'relation_browser') {
      // Un bouton résumé « 12 élèves » + loupe (voir RelationBrowserField.vue, audit § 3.5) :
      // jamais de calcul par contenu, qui se baserait sur la liste des libellés liés
      // (potentiellement très longue) alors que la cellule n'affiche que ce résumé.
      colWidth = 120;
    }
    if (!colWidth) {
      const { type: baseType, format: baseFormat } = jsonTypeOf(prop);

      if (baseType === 'boolean') colWidth = 100;
      // prop.ui_type, jamais key === 'color' : un champ nommé "color" sans "type": "color"
      // explicite côté backend doit rester un champ texte brut (voir architecture.md).
      else if (prop.ui_type === 'color') colWidth = 80;
      else if (prop.ui_type === 'duration') colWidth = 100;
      // prop.ui_type en repli : un TransientModel (ex: TrmdLine) n'a pas de "type" JSON-Schema
      // réel (Optional[Any], voir generic.py::make_pydantic_model) — seul ui_type porte
      // l'information "nombre" pour ces champs.
      else if (baseType === 'integer' || baseType === 'number' || prop.ui_type === 'number') colWidth = 100;
      else if (baseFormat === 'date-time' || baseFormat === 'date') colWidth = 160;
      else {
        // Calcul dynamique basé sur le contenu réel des données — largeur de texte mesurée
        // (measureTextWidth), pas une estimation par nombre de caractères.
        let maxTextWidth = measureTextWidth(prop.title || key);
        for (const item of (items || []).slice(0, 100)) {
          const val = item[key];
          if (val === undefined || val === null) continue;
          let strVal: string;
          // Clé étrangère : le nom lu dans la ligne (`relation_names`).
          if (relationTarget(prop)) {
            const nameOf = (v: unknown) => relationNameOf(item, key, v) ?? String(v);
            strVal = Array.isArray(val) ? val.map(nameOf).join(', ') : nameOf(val);
          } else {
            strVal = Array.isArray(val) ? val.join(', ') : String(val);
          }
          maxTextWidth = Math.max(maxTextWidth, measureTextWidth(strVal));
        }
        // + 60px pour marges/icônes de l'en-tête (padding, indicateur de tri) — voir .header-th
        // (min 150px, max 500px)
        colWidth = Math.min(Math.max(Math.ceil(maxTextWidth) + 60, 150), 500);
      }
    }
    // Largeur manquante : GenericList fera un width: auto.
    columns.push({ key, label: prop.title || key, width: colWidth || undefined });
  }
  return columns;
}

/** Champ de fiche généré pour GenericForm / GenericList (forme libre, lue par les widgets) ; son type
 *  est l'un de ceux du registre des widgets (`FieldType`, types/ui.ts). */
export type ScreenField = ScreenRecord & { key: string; label: string; type: FieldType };

// Description d'un champ technique (voir TECHNICAL_FIELD_KEYS), lue dans le schéma de LECTURE.
function technicalFieldDef(readSchema: ObjectSchema | undefined, key: string): ScreenField | null {
  const prop = readSchema?.properties?.[key];
  if (!prop) return null;
  const isDate = jsonTypeOf(prop).format === 'date-time';
  const technicalResource = relationTarget(prop);
  return {
    key,
    label: prop.title || key,
    // Une date-heure s'affiche telle quelle (type 'text') : c'est déjà la convention des autres
    // horodatages du produit (ex. last_login_at). `dateTime` la signale au regroupement, qui la
    // découpe par jour, semaine, mois… (GenericList.vue). Une clé étrangère est un 'select' comme
    // n'importe quelle autre relation : son nom vient de la ligne (`relation_names`), ses choix du
    // serveur.
    type: technicalResource ? 'select' : (isDate ? 'text' : 'number'),
    dateTime: isDate,
    technical: true,
    resource: technicalResource,
    readOnly: true,
    nullable: true,
    sortable: prop.sortable !== false,
    filterable: prop.filterable !== false,
    groupable: prop.groupable !== false,
  };
}

// Configurations dynamiques de champs pour GenericForm. `requestedKeys` : champs TECHNIQUES que la
// vue réclame explicitement (voir TECHNICAL_FIELD_KEYS). `timeOptions` : options des champs
// horaires (`type: time`), fournies par un module (branchement `formTimeOptions`).
export function buildFormFields(
  schema: ResourceSchema,
  model: string,
  requestedKeys: Set<string>,
  timeOptions: { value: string; label: string }[] = [],
): ScreenField[] {
  const createSchema = schema.schema(model);
  if (!createSchema || !createSchema.properties) return [];
  const fields: ScreenField[] = [];
  const requiredFields = createSchema.required || [];
  for (const [key, prop] of Object.entries(createSchema.properties)) {
    // On masque l'ID, display_name et les champs de support (info={"hidden": True}).
    if (key === 'id' || key === 'display_name' || prop.hidden === true) continue;

    // Type d'interface lu par le service de schéma : un champ facultatif (`anyOf`) garde son type,
    // son format (une date reste une date) et sa ressource liée.
    const derived = interfaceTypeOf(prop);
    let fieldType = derived.type;
    const resourceName = derived.resource;
    // Une relation n'a pas d'options : ses choix sont cherchés au serveur par le widget
    // (`name_search`, audit FRONT-1), le nom de sa valeur vient de la ligne (`relation_names`).
    let options = resourceName ? undefined : (prop.options || undefined);
    if (fieldType === 'time') { fieldType = 'select'; options = timeOptions; }

    fields.push({
      key,
      label: prop.title || key,
      // info={"label": None} côté modèle (voir generic.py::_apply_label) : libellé explicitement
      // supprimé, à distinguer d'un libellé non déclaré — ne concerne que la fiche (GenericForm) ;
      // les colonnes de liste gardent le nom du champ.
      labelHidden: prop.label === null,
      type: fieldType as FieldType,
      // required_field (voir teacher.py::discipline_lines) : clé backend dédiée, distincte du
      // `required` JSON-Schema réservé — côté frontend, un seul et même `required`.
      required: requiredFields.includes(key) || prop.required_field === true,
      requiredExpr: prop.requiredExpr,
      readOnly: prop.readOnly,
      readOnlyExpr: prop.readOnlyExpr,
      invisibleExpr: prop.invisibleExpr,
      placeholder: prop.placeholder || '',
      min: prop.min,
      max: prop.max,
      step: prop.step,
      options,
      resource: resourceName,
      parentField: prop.parentField,
      // false uniquement si le backend l'affirme explicitement (colonne SQL nullable=False).
      nullable: prop.nullable !== false,
      default: prop.default,
      help: prop.help,
      widget: prop.widget,
      widgetParams: prop.widgetParams,
      // Unité d'un nombre (GenericForm, `unitLabel` / `unitFactor`) et groupe de la fiche générée
      // par SingleRecordForm (`formGroup`, ex. rubrique de la page de réglages).
      unitLabel: prop.unitLabel,
      unitFactor: prop.unitFactor,
      formGroup: prop.formGroup,
      // Champ sur toute la largeur de la fiche (info={"fullWidth": True}, ex. les élèves d'un cours).
      fullWidth: prop.fullWidth === true,
      // Texte long (colonne `Text`, generic.py) : zone sur plusieurs lignes.
      multiline: prop.multiline === true,
      // Capacités publiées par le modèle pour chaque champ, comme `fields_get` d'Odoo
      // (generic.py::_publish_capabilities) : triable, filtrable, regroupable.
      sortable: prop.sortable !== false,
      filterable: prop.filterable !== false,
      groupable: prop.groupable !== false,
      // Durée dont 0 minute est une valeur valide (« modalité non utilisée ») : option « Aucune ».
      durationIncludeZero: prop.durationIncludeZero === true,
    });
  }
  // Champs techniques : lus dans le schéma de LECTURE, le seul qui les porte (l'API ne les accepte
  // ni en création ni en mise à jour). Toujours en lecture seule. `technical` les retire seulement de
  // la fiche générée sans mise en page (GenericForm.vue) ; `id` et `external_id` n'y entrent que
  // nommés par la vue.
  const readSchema = schema.schema(model, 'ReadPayload');
  [...AUDIT_FIELD_KEYS, ...requestedKeys].forEach(key => {
    if (!TECHNICAL_FIELD_KEYS.has(key)) return;
    if (fields.some((f) => f.key === key)) return;
    const field = technicalFieldDef(readSchema, key);
    if (field) fields.push(field);
  });
  // Champs calculés STOCKÉS (et autres champs en lecture seule qui ont une expression SQL : champs
  // liés) : absents du schéma de création, ils se trient, se filtrent et se regroupent pourtant au
  // serveur (architecture.md § 5.I) — comme chez Odoo, la liste les propose donc au regroupement
  // (`listConfig.groupBy`, sélecteur) et au filtre (2026-12-31 : le niveau d'une classe). Comme les
  // champs techniques, ils ne sont pas des saisies : une fiche ne les montre que si sa mise en page
  // les nomme. Un champ calculé sans expression SQL est publié non regroupable : il reste dehors.
  for (const [key, prop] of Object.entries(readSchema?.properties || {})) {
    if (key === 'id' || key === 'display_name' || prop.hidden === true || TECHNICAL_FIELD_KEYS.has(key)) continue;
    if (prop.readOnly !== true || prop.groupable === false || fields.some((f) => f.key === key)) continue;
    const derived = interfaceTypeOf(prop);
    fields.push({
      key,
      label: prop.title || key,
      type: derived.type as FieldType,
      resource: derived.resource,
      technical: true,
      readOnly: true,
      nullable: prop.nullable !== false,
      help: prop.help,
      widget: prop.widget,
      widgetParams: prop.widgetParams,
      unitLabel: prop.unitLabel,
      unitFactor: prop.unitFactor,
      sortable: prop.sortable !== false,
      filterable: prop.filterable !== false,
      groupable: true,
    });
  }
  return fields;
}

// Lecture seule automatique pilotée par les droits (voir architecture.md, moteur de droits) :
// /api/ui/menus calcule panel.access.readOnly par panneau — fusionné dans les drapeaux
// listConfig/formConfig déjà existants (architecture.md §15.E/W), jamais un nouveau mécanisme.
export function accessAwareListConfig(panel: ScreenPanelConfig | null | undefined): ScreenRecord | undefined {
  if (!panel?.access?.readOnly) return panel?.listConfig;
  return { ...panel.listConfig, editableInline: false, disableAdd: true, disableDelete: true };
}
export function accessAwareFormConfig(panel: ScreenPanelConfig | null | undefined): ScreenRecord | undefined {
  if (!panel?.access?.readOnly) return panel?.formConfig;
  return { ...panel.formConfig, editableForm: false, deletable: false };
}
