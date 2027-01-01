// Fichier généré par `npm run api:types` depuis backend/app/core/modules/ui.schema.json (ui_schema.py) — ne pas le modifier à la main.

export type paths = Record<string, never>;
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * ColumnConfig
         * @description Réglage d'une colonne d'une liste (`listConfig.columns.<champ>`, GenericList).
         */
        ColumnConfig: {
            visibleByDefault?: boolean;
            hidden?: boolean;
            /** @description Libellé de la colonne, à la place de celui du modèle. */
            label?: string;
            readOnly?: components["schemas"]["Condition"];
            required?: boolean;
            help?: string;
            /** @description Largeur en pixels. */
            width?: number;
            hideTotal?: boolean;
            /** @enum {string} */
            aggregator?: "sum" | "avg";
            sortable?: boolean;
            filterable?: boolean;
            listConfig?: components["schemas"]["ListConfig"];
        };
        /**
         * Condition
         * @description Condition d'interface (architecture.md § 5.F) : un booléen, ou un domaine sur l'enregistrement.
         */
        Condition: boolean | components["schemas"]["Domain"];
        /**
         * Domain
         * @description Domaine de recherche (notation préfixée d'Odoo), évalué par utils/domain.ts et par le serveur.
         */
        Domain: (("&" | "|" | "!") | [
            string,
            "=" | "!=" | ">" | "<" | ">=" | "<=" | "in" | "not in" | "like" | "ilike" | "any",
            unknown
        ])[];
        /**
         * DynamicOptionsFilter
         * @description Choix d'une relation filtrés par un champ frère (architecture.md § 15.R).
         */
        DynamicOptionsFilter: {
            sourceField: string;
            filterQueryParam: string;
            recordIdQueryParam?: string;
        };
        /**
         * FieldRef
         * @description Champ placé dans une fiche (`{"key": …}`, ou son nom seul) et ce que l'écran en surcharge.
         */
        FieldRef: {
            key: string;
            /** @description `field`, ou le type du widget (champ d'assistant). */
            type?: string;
            /** @description Libellé à la place de celui du modèle ; `null` : aucun libellé. */
            label?: string | null;
            help?: string;
            readOnly?: components["schemas"]["Condition"];
            required?: components["schemas"]["Condition"];
            invisible?: components["schemas"]["Condition"];
            readOnlyExpr?: components["schemas"]["Condition"];
            requiredExpr?: components["schemas"]["Condition"];
            invisibleExpr?: components["schemas"]["Condition"];
            widget?: string;
            widgetParams?: components["schemas"]["WidgetParams"];
            labelInline?: boolean;
            fullWidth?: boolean;
            dynamicOptionsFilter?: components["schemas"]["DynamicOptionsFilter"];
        };
        /**
         * FormConfig
         * @description Réglages d'une fiche générique (panneau `GenericForm`).
         */
        FormConfig: {
            /** @description Mise en page : champs, groupes, onglets. */
            fields?: (string | components["schemas"]["FieldRef"] | components["schemas"]["LayoutNode"] | components["schemas"]["PanelElement"])[];
            editableForm?: boolean;
            deletable?: boolean;
            duplicable?: boolean;
            autoOpenActionId?: string;
            /** @description Valeurs imposées à un nouvel enregistrement de l'écran. */
            fixedFields?: {
                [key: string]: unknown;
            };
            neutralValues?: unknown[];
            outline?: boolean;
            showModifiedBadges?: boolean;
        };
        /**
         * GridConfig
         * @description Réglages d'une grille d'emploi du temps affichée dans un panneau.
         */
        GridConfig: {
            hideSelectors?: boolean;
            hideWeekSelector?: boolean;
            hidePeriodSelector?: boolean;
        };
        /**
         * LayoutNode
         * @description Groupe, onglet, carnet d'onglets, séparateur ou saut de ligne d'une fiche (comme Odoo).
         */
        LayoutNode: {
            /** @enum {string} */
            type: "group" | "page" | "notebook" | "separator" | "newline" | "alert";
            /** @description Identifiant visé par les autres modules (`into`), retiré à la sortie. */
            id?: string;
            /** @description Titre du groupe, de l'onglet ou du séparateur. */
            label?: string;
            col?: number;
            span?: number;
            highlightActive?: boolean;
            foldable?: boolean;
            folded?: boolean;
            summary?: string;
            children?: (string | components["schemas"]["FieldRef"] | components["schemas"]["LayoutNode"] | components["schemas"]["PanelElement"])[];
            /** @enum {string} */
            severity?: "info" | "warning" | "danger";
            invisible?: components["schemas"]["Condition"];
        };
        /**
         * ListConfig
         * @description Réglages d'une liste générique (panneau `GenericList`, liste intégrée, fenêtre de liste).
         */
        ListConfig: {
            columns?: {
                [key: string]: components["schemas"]["ColumnConfig"];
            };
            editableInline?: boolean;
            allowMultiSelect?: boolean;
            disableAdd?: boolean;
            disableDelete?: boolean;
            disableEditModal?: boolean;
            disableDuplicate?: boolean;
            /** @description Texte du bouton d'ajout. */
            addLabel?: string;
            /** @description Ordre des lignes, comme `default_order` d'Odoo. */
            defaultOrder?: string;
            /** @description Décorations de ligne (`decoration-*` d'Odoo) : classe (muted, danger…) → condition sur la ligne. */
            decorations?: {
                [key: string]: components["schemas"]["Condition"];
            };
            /** @description Toutes les lignes sélectionnées au premier chargement. */
            selectAllLine?: boolean;
            /** @description false : ne pas sélectionner d'office l'unique ligne d'une liste principale qui pilote un détail ou une fiche (architecture.md § 15.E). */
            autoSelectSingle?: boolean;
            /** @description Ligne de total en pied de tableau. */
            showColumnTotals?: boolean;
            /** @description Sur-en-têtes : par colonne, ses libellés du plus englobant au plus précis. */
            columnGroups?: {
                [key: string]: string[];
            };
            /** @description Nombre de premières colonnes figées à gauche. */
            frozenColumns?: number;
            /** @description Regroupement initial : `champ` ou `champ:granularité`. */
            groupBy?: string[];
            /** @description Profondeur de regroupement dépliée au chargement. */
            autoExpandLevel?: number;
            /** @description Garde-fou de `autoExpandLevel` : au-delà de ce nombre de groupes affichés ensemble (la page de groupes, ou les sous-groupes d'un groupe), aucun n'est déplié d'office (50 par défaut). */
            autoExpandMaxGroups?: number;
            showGroupByWidget?: boolean;
            showFilterWidget?: boolean;
            predefinedFilters?: components["schemas"]["PredefinedFilter"][];
            rowActions?: components["schemas"]["RowAction"][];
            /** @description `true` : toutes les lignes, sans barre de pagination (une liste servie par le serveur lit toutes les pages). */
            disablePagination?: boolean;
            /** @description Annonce chaque changement de cellule aussitôt (liste en mémoire), sans attendre la sortie de la ligne. */
            immediateInlineUpdate?: boolean;
            /** @description Champ many2one auto-référent de la vue arbre. */
            treeBy?: string;
            filterFromMasterField?: string;
            filterByField?: string;
            /** @description Filtres d'égalité de la route de liste (`{champ: valeur}`). */
            filters?: {
                [key: string]: unknown;
            };
        };
        /**
         * MenuAction
         * @description Feuille « action » : un clic ouvre l'assistant `actionId` de `resourceKey`.
         */
        MenuAction: {
            resourceKey: string;
            actionId: string;
            /** @description Ressource : tant qu'elle est vide, l'action s'ouvre d'elle-même. */
            autoOpenWhenEmpty?: string;
        };
        /**
         * MenuNode
         * @description Entrée du menu : une rubrique (`children`), un écran (`panels`) ou une action.
         */
        MenuNode: {
            id: string;
            title: string;
            icon?: string;
            backgroundColor?: string;
            /**
             * @description Teinte du module, sur une racine du menu : un nom de la palette contrôlée (tokens.css).
             * @enum {string}
             */
            borderColor?: "teal" | "slate" | "violet" | "raspberry";
            sequence?: number;
            /** @description Balise de droits : groupes qui voient l'entrée. */
            groups?: string[];
            /** @description Page du guide en ligne (et ancre) qui traite cet écran. */
            guide?: string;
            /** @description Rubrique guidée : pastilles d'état et compteurs de ses étapes. */
            guided?: boolean;
            /** @description Étape du tableau de bord que suit ce sous-groupe d'une rubrique guidée. */
            step?: string;
            /** @description Entrée masquée sur les écrans de moins de 640 px. */
            wideScreenOnly?: boolean;
            /**
             * @description Panneaux côte à côte, ou empilés.
             * @enum {string}
             */
            layout?: "VERTICAL" | "HORIZONTAL";
            /** @description Écran de référence de ces ressources (resourceKey) : celui qu'ouvrent « Ouvrir dans l'écran », le lien vers un enregistrement lié, une tuile ou l'assistant, et dont la fiche en fenêtre reprend la mise en page — l'action par défaut d'un modèle dans Odoo. Un seul écran par ressource. */
            defaultFor?: string[];
            children?: components["schemas"]["MenuNode"][];
            panels?: components["schemas"]["PanelConfig"][];
            /** @description Feuille « action » : un clic ouvre un assistant, sans changer d'écran. */
            action?: components["schemas"]["MenuAction"];
        };
        /**
         * PanelConfig
         * @description Panneau d'un écran : un composant du socle (liste, fiche…) ou d'un module — ou un **conteneur**
         *     (architecture.md § 15, « Panneaux imbriqués ») : sans composant, il porte sa propre disposition
         *     (`layout`) et ses propres panneaux (`panels`), pour poser par exemple une liste et une fiche côte
         *     à côte au-dessus d'un tableau. Les rôles (liste principale, détail, fiche) ne dépendent pas de
         *     la place d'un panneau : l'écran lit ses panneaux à plat.
         */
        PanelConfig: {
            id: string;
            component?: string;
            /** @enum {string} */
            layout?: "VERTICAL" | "HORIZONTAL";
            panels?: components["schemas"]["PanelConfig"][];
            resourceKey?: string;
            width?: string;
            height?: string;
            title?: string;
            /** @constant */
            role?: "detail";
            placeholderText?: string;
            bare?: boolean;
            listConfig?: components["schemas"]["ListConfig"];
            formConfig?: components["schemas"]["FormConfig"];
            pivotConfig?: components["schemas"]["PivotConfig"];
            gridConfig?: components["schemas"]["GridConfig"];
            tiles?: components["schemas"]["TileConfig"][];
            recordId?: number;
            invalidates?: string[];
        };
        /**
         * PanelElement
         * @description Panneau fourni par un module, affiché dans une fiche (`"type": "panel"`).
         */
        PanelElement: {
            /** @constant */
            type: "panel";
            id?: string;
            component: string;
            resourceKey?: string;
            gridConfig?: components["schemas"]["GridConfig"];
            placeholderText?: string;
        };
        /** PivotCell */
        PivotCell: {
            /** @enum {string} */
            type: "aggregate" | "list";
            field: string;
            agg?: string;
            /** @description Cellule « liste » : fenêtre ouverte par le crayon, réglée comme une liste (colonnes, actions par ligne…). Titrée « ligne — colonne », sans ajout, suppression, barre de regroupement ni de filtre ; une case d'un seul enregistrement ouvre directement sa fiche (fenêtre large). Sans ce réglage, la fenêtre liste le champ de la cellule, modifiable. */
            detail?: components["schemas"]["ListConfig"];
        };
        /** PivotColumn */
        PivotColumn: {
            key: string;
            field: string;
            agg: string;
            label?: string;
        };
        /**
         * PivotConfig
         * @description Réglages d'un tableau croisé (panneau `GenericPivot`).
         */
        PivotConfig: {
            row: components["schemas"]["PivotDimension"] | components["schemas"]["PivotDimension"][];
            columns?: components["schemas"]["PivotColumn"][];
            matrix: components["schemas"]["PivotMatrix"];
            colorField?: string;
            allowSelection?: boolean;
            selectionLabel?: string;
            /** @description Nombre de premières colonnes figées à gauche (en-têtes de ligne puis mesures fixes). */
            frozenColumns?: number;
            /** @description Ligne de total en pied de tableau. */
            showColumnTotals?: boolean;
            /** @description Filtre fixe, appliqué à toute lecture du tableau. */
            domain?: components["schemas"]["Domain"];
            /** @description Filtres prédéfinis du bouton « Filtrer » (comme `listConfig.predefinedFilters`). */
            predefinedFilters?: components["schemas"]["PredefinedFilter"][];
            /** @description false : pas de bouton « Filtrer » (ni filtres prédéfinis, ni filtres personnalisés). */
            showFilterWidget?: boolean;
            /** @description false : pas de bouton « Colonnes » (masquer des colonnes, colonnes et lignes vides). */
            showColumnPicker?: boolean;
            /** @description Colonnes vides masquées au chargement. */
            hideEmptyColumns?: boolean;
            /** @description Lignes vides masquées au chargement. */
            hideEmptyRows?: boolean;
        };
        /** PivotDimension */
        PivotDimension: {
            field: string;
            explode?: boolean;
            label?: string;
        };
        /** PivotMatrix */
        PivotMatrix: {
            field: string;
            cell: components["schemas"]["PivotCell"];
            /** @description Champ de la ressource qui range les colonnes sous un en-tête commun (ex. le niveau d'un MEF), avec un sous-total par groupe ; chaque groupe se plie et se déplie. */
            groupBy?: string;
            /** @description Groupes de colonnes pliés au chargement (sous-total seul). */
            groupsFolded?: boolean;
            /** @description Regroupements proposés par le bouton « Regrouper les colonnes » (champs de la ressource), en plus d'« Aucun regroupement » ; `groupBy` est celui du chargement. Sans cette clé, pas de bouton. */
            groupByChoices?: string[];
            /** @description Champs de la ressource qui ordonnent les colonnes, avant leur libellé ; un lien suit l'ordre déclaré de sa cible (ex. le niveau : 6EME avant TERMINALE). */
            orderBy?: string[];
        };
        /**
         * PredefinedFilter
         * @description Filtre prédéfini du widget « Filtrer » (`listConfig.predefinedFilters`).
         */
        PredefinedFilter: {
            name: string;
            domain: components["schemas"]["Domain"];
            group?: string;
        };
        /**
         * RelationColumn
         * @description Colonne d'un widget relationnel (`widgetParams.columns`, utils/relationColumns.ts).
         */
        RelationColumn: {
            key: string;
            label?: string;
            /** @enum {string} */
            optional?: "show" | "hide";
            width?: number;
            readOnly?: components["schemas"]["Condition"];
            widget?: string;
            /** @enum {string} */
            aggregator?: "sum" | "avg";
            domain?: components["schemas"]["Domain"];
            context?: {
                [key: string]: unknown;
            };
            invisibleExpr?: components["schemas"]["Condition"];
            type?: string;
            resource?: string;
            /** @description Ce qu'une valeur vide veut dire (« Toutes »). */
            emptyText?: string;
        };
        /**
         * RowAction
         * @description Bouton sur chaque ligne d'une liste (`listConfig.rowActions`) : appelle la méthode `method`
         *     du modèle, **ou** ouvre l'enregistrement de la ligne (`open` : `new` en fenêtre, `current` sur
         *     l'écran de la ressource, comme `open_form_view` et le `target` des actions d'Odoo ; architecture.md
         *     § « Actions par ligne des listes ») ; `domain` : la ligne doit le satisfaire ; `confirm` :
         *     question posée avant l'appel.
         */
        RowAction: {
            id: string;
            label: string;
            method?: string;
            /** @enum {string} */
            open?: "new" | "current";
            icon?: string;
            domain?: components["schemas"]["Domain"];
            confirm?: string;
        };
        /** TileCategory */
        TileCategory: {
            value: unknown;
            label: string;
        };
        /** TileCenter */
        TileCenter: {
            label?: string;
        };
        /** TileCompare */
        TileCompare: {
            field: string;
            label: string;
            /** @enum {string} */
            unit?: "minutes" | "hours" | "count";
            resourceKey: string;
            allowedField: string;
            /** @enum {string} */
            allowedUnit?: "minutes" | "hours" | "count";
            allowedLabel?: string;
        };
        /**
         * TileConfig
         * @description Tuile d'un tableau de bord (panneau `GenericDashboard`, architecture.md § 28.Q).
         */
        TileConfig: {
            id: string;
            /** @description `step`, `counter`, `donut` ou `stats`. */
            type: string;
            title?: string;
            sequence?: number;
            /** @description Balise de droits : groupes qui voient la tuile. */
            groups?: string[];
            resourceKey?: string;
            screen?: string;
            /** @description false : le point à traiter ne compte pas dans le compteur du menu de son écran (il reste au tableau de bord, avec son lien). */
            badge?: boolean;
            domain?: components["schemas"]["Domain"];
            deferred?: boolean;
            step?: string;
            /** @enum {string} */
            severity?: "blocking" | "error" | "warning";
            startedDomain?: components["schemas"]["Domain"];
            detail?: components["schemas"]["TileDetail"];
            segments?: components["schemas"]["TileSegment"][];
            outside?: components["schemas"]["TileOutside"];
            center?: components["schemas"]["TileCenter"];
            /** @enum {string} */
            unit?: "minutes" | "hours" | "count";
            compare?: components["schemas"]["TileCompare"];
            field?: string;
            weightField?: string;
            groupBy?: string;
            categories?: components["schemas"]["TileCategory"][];
            overDomain?: components["schemas"]["Domain"];
            populationLabel?: string;
            /** @description Action du modèle ouverte directement sur la ligne, au clic, quand la tuile n'en compte qu'une. */
            singleRecordAction?: string;
        };
        /** TileDetail */
        TileDetail: {
            label: string;
            domain?: components["schemas"]["Domain"];
            totalDomain?: components["schemas"]["Domain"];
        };
        /** TileOutside */
        TileOutside: {
            field: string;
            label: string;
        };
        /** TileSegment */
        TileSegment: {
            field: string;
            label: string;
            tone?: string;
        };
        /** UiMove */
        UiMove: {
            into?: string;
            before?: string | string[];
            after?: string | string[];
            before_field?: string;
            after_field?: string;
        };
        /**
         * UiOperation
         * @description Une opération d'un `ui.json` : où agir (`menu`, `panel`, `path`) et quoi faire (une action).
         */
        UiOperation: {
            menu?: string;
            panel?: string;
            /** @description JSONPath (RFC 9535). */
            path?: string;
            multiple?: boolean;
            /** @enum {string} */
            collection?: "children" | "panels" | "fields" | "columns" | "tiles";
            field?: string;
            into?: string;
            before?: string | string[];
            after?: string | string[];
            before_field?: string;
            after_field?: string;
            insert?: unknown;
            attributes?: {
                [key: string]: unknown;
            };
            replace?: unknown;
            move?: components["schemas"]["UiMove"];
            remove?: boolean;
        };
        /**
         * WidgetParams
         * @description Options d'un widget (`widgetParams`) ; chaque widget lit celles qui le concernent.
         */
        WidgetParams: {
            columns?: components["schemas"]["RelationColumn"][];
            listConfig?: components["schemas"]["ListConfig"];
            domain?: components["schemas"]["Domain"];
            context?: {
                [key: string]: unknown;
            };
            decorations?: {
                [key: string]: components["schemas"]["Condition"];
            };
            defaultOrder?: string;
            createText?: string;
            create?: components["schemas"]["Condition"];
            edit?: components["schemas"]["Condition"];
            delete?: components["schemas"]["Condition"];
            /** @description Écran (id d'une feuille du menu) ouvert par le widget. */
            openScreen?: string;
            openTarget?: string;
            avatarField?: string;
            photoWidth?: number;
            photoRatio?: number;
            minField?: string;
            maxField?: string;
            includeEmpty?: boolean;
            countLabel?: string;
            crossRowExclusiveColumn?: string;
            crossRowMaxRowsByMode?: {
                [key: string]: number;
            };
            /** @description Texte affiché quand le widget n'a aucun choix à proposer (boutons radio). */
            emptyText?: string;
            /** @description Nombre de colonnes des choix (boutons radio en cartes). */
            optionColumns?: number;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type ColumnConfig = components['schemas']['ColumnConfig'];
export type Condition = components['schemas']['Condition'];
export type Domain = components['schemas']['Domain'];
export type DynamicOptionsFilter = components['schemas']['DynamicOptionsFilter'];
export type FieldRef = components['schemas']['FieldRef'];
export type FormConfig = components['schemas']['FormConfig'];
export type GridConfig = components['schemas']['GridConfig'];
export type LayoutNode = components['schemas']['LayoutNode'];
export type ListConfig = components['schemas']['ListConfig'];
export type MenuAction = components['schemas']['MenuAction'];
export type MenuNode = components['schemas']['MenuNode'];
export type PanelConfig = components['schemas']['PanelConfig'];
export type PanelElement = components['schemas']['PanelElement'];
export type PivotCell = components['schemas']['PivotCell'];
export type PivotColumn = components['schemas']['PivotColumn'];
export type PivotConfig = components['schemas']['PivotConfig'];
export type PivotDimension = components['schemas']['PivotDimension'];
export type PivotMatrix = components['schemas']['PivotMatrix'];
export type PredefinedFilter = components['schemas']['PredefinedFilter'];
export type RelationColumn = components['schemas']['RelationColumn'];
export type RowAction = components['schemas']['RowAction'];
export type TileCategory = components['schemas']['TileCategory'];
export type TileCenter = components['schemas']['TileCenter'];
export type TileCompare = components['schemas']['TileCompare'];
export type TileConfig = components['schemas']['TileConfig'];
export type TileDetail = components['schemas']['TileDetail'];
export type TileOutside = components['schemas']['TileOutside'];
export type TileSegment = components['schemas']['TileSegment'];
export type UiMove = components['schemas']['UiMove'];
export type UiOperation = components['schemas']['UiOperation'];
export type WidgetParams = components['schemas']['WidgetParams'];
export type $defs = Record<string, never>;
export type operations = Record<string, never>;
