[Architecture technique](../architecture.md) › § 29

## 29. Import et Export Génériques (`core/data_exchange/`)

Chantier : [plan_import_export.md](../archive/plan_import_export.md). Fonctionnel : spec.md, « Import et export
de données ». Lot 0 (droits sur toute lecture) : § 18.M.

### A. Découpage

| Fichier | Rôle |
|---|---|
| `core/data_exchange/formats/` | Lecteurs et écrivains **purs** (CSV, XLSX, ODS, TSV) : contenu ↔ en-tête et lignes, sans base ni modèle |
| `core/data_exchange/fields.py` | Catalogue des champs exportables et importables, **déduit du modèle** |
| `core/data_exchange/export.py` | Lignes d'un export, lues avec les droits de l'utilisateur |
| `core/data_exchange/external_ids.py` | Identifiants externes : complétion des lignes insérées en SQL brut, recherche (§ H) |
| `core/data_exchange/importer.py` | Moteur d'import : correspondance, conversions, relations, tout ou rien (§ I) |
| `core/data_exchange/wizard.py` | Assistant d'import (`wizard_data_imports`), conduit par `GenericWizard.vue` (§ J) |
| `core/data_exchange/settings.py` | Paramètre système `DATA_IMPORT_MAX_ROWS` |
| `core/models/export_template.py`, `core/models/data_import_mapping.py` | Modèles d'export, correspondances mémorisées (§ K) |
| `core/api/generic.py` | Routes `GET …/{ressource}/exchange_fields`, `GET …/{ressource}/import_action`, `POST …/{ressource}/export` |
| `frontend/src/components/DropdownMenuButton.vue` | Bouton à menu déroulant, partagé par les menus « Actions » de la liste et de la fiche, et par « Imprimer » (pied de page de la fiche) |
| `frontend/src/components/DataExportDialog.vue` | Export avec choix des colonnes et modèles d'export (§ K) |
| `frontend/src/utils/clipboardTable.ts` | Tableau ↔ texte séparé par des tabulations (presse-papiers) |
| `frontend/src/utils/dataExchange.ts` | Arbre des champs exportables, collage → fichier d'import (§ K) |

### B. Formats purs (patron § 15.AB)

Même séparation que les flux tiers : le lecteur ne connaît ni modèle ni règle métier, se teste sans
base (`test_data_exchange_formats.py`, 23 tests en moins d'une seconde) et lève une exception dédiée
(`DataExchangeFormatError`, une `ValueError`) dont le message est affichable tel quel.

- **CSV** : séparateur détecté (`csv.Sniffer`, repli sur le caractère le plus fréquent de la première
  ligne), UTF-8 avec ou sans BOM, repli Windows-1252 (fichier d'un Excel français). Écriture en UTF-8
  avec BOM, point-virgule et virgule décimale.
- **XLSX** : `openpyxl`, lecture `read_only` (pas de chargement complet) et `data_only` (valeur calculée,
  jamais la formule). Les dates reviennent en `datetime` : l'import les ramène à la date.
- **ODS** : `odfpy`. Les répétitions de cellules et de lignes (`number-columns-repeated`,
  `number-rows-repeated`, par lesquelles LibreOffice décrit le vide jusqu'au bout de la feuille :
  16 384 colonnes, un million de lignes) sont bornées et ne comptent que si une valeur les suit.
- **TSV** : le texte du presse-papiers des tableurs ; même écriture côté navigateur
  (`clipboardTable.ts`) et côté serveur (`tsv_format.py`).
- **Archives** : XLSX et ODS sont des ZIP. `check_archive` refuse une archive de plus de 200 Mo
  décompressée ou dont le taux de compression dépasse 200 (« bombe ZIP »), avant toute lecture.
- **Lignes** : la première ligne non vide est l'en-tête ; les lignes vides sont retirées, les lignes
  courtes complétées.

**Injection de formules.** Une cellule de texte qui commence par `=`, `+`, `-` ou `@` serait exécutée
par un tableur. Chaque écrivain la neutralise à sa façon : apostrophe en tête en CSV et TSV
(convention des tableurs, invisible à l'affichage), type texte forcé en XLSX (`cell.data_type = "s"` :
sans cela `openpyxl` enregistre toute chaîne commençant par `=` comme une formule) ; une cellule ODS
de type texte n'est jamais une formule. À la lecture, l'apostrophe ajoutée est retirée
(`unneutralize`) : un export se réimporte à l'identique.

### C. Catalogue des champs, déduit du modèle

`model_fields(model)` suit les règles du schéma publié (`make_pydantic_model`) et son ordre
(`field_order`, `ordered_names`) : un champ ajouté par un module y figure d'office, à sa place. Exclus :
`id`, les colonnes `private`, les binaires (type `LargeBinary` ou `info["type"]` binaire/image). Les
champs d'audit et calculés (`@exposed`) sont exportables mais pas importables. Un many2one est
reconnu par sa clé étrangère ; un champ lié qui recopie une clé étrangère (`ClassPart.division_id`,
la classe de la partition) connaît sa cible (`_related_target`), pour exporter son nom. Les libellés
sont ceux des modèles, traduits (`gettext`) ; les options `{value, label}` d'un champ de sélection
donnent les libellés exportés.

`resolve_path(model, "teacher_id/email")` résout un chemin : relations traversées puis champ final ;
`champ/id` désigne l'identifiant externe de la cible (lot 2).

### D. Export

`export_table(db, model, paths=…, ids=… | domain=…)` :
- **lignes désignées** (`ids`) : `browse()`, qui refuse un lot incomplet ; **recherche** (`domain`) :
  `read()`, qui filtre. L'interface envoie toujours des identifiants — la sélection, ou la liste
  filtrée telle qu'affichée : le filtrage de l'écran est évalué dans le navigateur (§ 15, filtres
  personnalisés), le serveur ne pourrait pas le reproduire ;
- **relations** : préchargées en une requête par niveau (`selectinload` en chaîne), avec les règles de
  lecture de l'utilisateur (§ 18.M). L'erreur d'un many2one illisible ne concerne que le chargement à
  la demande (`state.lazy_loaded_from`) : un chargement groupé laisse vide la cible illisible ;
- **noms affichés** : lus par lot en mode système (`_Names`), comme partout (§ 18.D) ;
- **valeurs** : affichées (libellé d'option, nom de la cible, noms séparés par « , ») ; un export
  compatible import (lot 2) écrit à la place les valeurs que l'import relira.

**Route** : `POST /api/generic/{ressource}/export` (`ExportPayload` : `fields`, `ids` ou `domain`,
`format`, `labels`, `import_compatible`). Deux contrôles, dans cet ordre : groupe « Export de
données » (`_require_exchange_group`, 403 avec le nom du groupe), puis droit de lecture sur le modèle
(`_check_class_access`). Réponse : le fichier, nommé par le serveur (`<ressource>_<date>_<heure>.<ext>`,
en-tête `Content-Disposition`), enregistré côté navigateur par le même `saveResponseAsFile` que
l'impression. Les routes d'échange sont enregistrées avant `/{item_id}` (sinon `exchange_fields`
serait pris pour un identifiant) et seulement pour les modèles réels (pas les `TransientModel`).

**Capacités** : `whoami` renvoie `capabilities: {export, import}` ; l'interface n'affiche le menu
« Importer / Exporter » qu'à qui peut s'en servir, le serveur revérifie à chaque appel.

### E. Interface

- **Section « Importer / Exporter »** du menu « Actions » de la liste (`GenericList.vue`, § 15.AK ;
  intitulé selon les capacités du compte : « Importer / Exporter », « Exporter » ou « Importer »).
  C'était d'abord un menu à part, pour lequel `DropdownMenuButton.vue` avait été extrait de
  `ReportPrintMenu.vue`. Absente d'une liste transitoire (`list_preview`, `title` vide). Infobulle
  et compteur sur le modèle de l'impression (sélection, sinon toute la liste).
- **Colonnes exportées** : les colonnes visibles qui correspondent à un champ du modèle, avec leurs
  libellés d'écran (`labels`).
- **Ctrl+C** (`copySelectionToClipboard`) : seulement pour la liste que l'utilisateur vient de toucher
  (`pointerdown` suivi par chaque liste : plusieurs listes sont affichées côte à côte en
  maître/détail, et toutes écoutent le clavier de la fenêtre), avec une sélection, sans texte
  sélectionné à l'écran, hors champ de saisie, et avec la capacité `export`.

### F. Mise à niveau des bases : ajouts du socle

Le socle n'a pas de numéro de version comme un module : une base existante ne recevait une colonne
ou un groupe du socle qu'à la prochaine montée de version d'un module. `upgrade.py::detect_core_changes`
compare désormais la base aux modèles (`schema.py::missing_schema`, lecture seule : tables et
colonnes) et aux groupes que calcule `compute_rights` ; `plan_for` l'ajoute au plan (`Plan.core_changes`),
qui déclenche alors la mise à niveau habituelle (sauvegarde, ajouts automatiques, droits). C'est ce
qui crée les deux groupes du lot 1 — et la colonne `external_id` du lot 2 — sur les bases existantes.

### G. Limites connues

- **Ctrl+V associe par position** : les colonnes collées doivent suivre l'ordre des colonnes visibles
  de la liste ; un champ obligatoire absent de ces colonnes (l'établissement d'un enseignant, par
  exemple) fait échouer le test, avec son libellé — passer alors par un fichier.
- **Une seule relation one2many par import** : un fichier ne peut remplir qu'une relation à plusieurs
  lignes à la fois (refus explicite sinon).
- **Lignes enfants cachées** : un import ne garde ni ne supprime un enfant one2many que
  l'utilisateur ne peut pas lire.
- **Un identifiant externe par enregistrement** (D2) : deux logiciels tiers ne peuvent pas désigner la
  même ligne chacun avec son propre code.
- **Champ lié qui recopie une clé étrangère** : exporté par le nom de sa cible, il ne passe pas en
  `champ/id` dans un export compatible import (rarement importable : ces champs sont le plus souvent
  en lecture seule).
- **Chromium installé en snap** : un test Playwright ne peut pas relire le fichier téléchargé (le
  navigateur confiné n'écrit pas dans le dossier de Playwright) ; `data-export.spec.ts` vérifie donc
  la réponse du serveur et l'événement de téléchargement.

### H. Identifiants externes : une colonne `external_id` par table

**Décision** ([plan](../archive/plan_import_export.md), D1 et D2) : des identifiants externes façon Odoo, mais
dans **une colonne de chaque table**, plutôt qu'une table de correspondances (`ir_model_data`). La
suppression est automatique, la recherche se fait sur la table du modèle, sans écouteur ni
identifiant orphelin à nettoyer ; on renonce à plusieurs identifiants par enregistrement, un cas rare
ici (les échanges nationaux ont leurs assistants et leurs colonnes d'identifiants). Écartés aussi :
l'identifiant technique seul (un export de la base A réimporté dans B mettrait à jour les mauvais
enregistrements, sans erreur) et des clés primaires en UUID (migration de toutes les clés étrangères,
de l'API, du solveur, sans régler le cas des fichiers d'un autre logiciel).

- **Déclaration unique** sur `Base` (`declared_attr`, comme les champs d'audit, § 25) :
  `String(255)`, `unique=True`, nullable en base pour pouvoir être ajoutée à une table existante.
- **Attribué dès la création** par une valeur par défaut calculée côté Python (`_new_external_id`,
  qui lit le nom de la table dans `context.current_column`) : `__auto__.<table>_<12 hexadécimaux>`.
  L'ORM comme une insertion Core (`core/modules/data.py`) l'appliquent. **L'export ne fait donc que
  lire** — écart voulu avec Odoo, qui crée ses identifiants au moment de l'export (une écriture
  pendant une lecture : date de modification changée, mode exclusif, utilisateur en lecture seule
  qui écrit).
- **Insertions SQL brutes** (jeu de démonstration, tables qui viennent de recevoir la colonne) :
  `external_ids.backfill_external_ids` les complète, **en une requête par table**, le suffixe aléatoire
  étant tiré par le moteur pour chaque ligne (`lower(hex(randomblob(6)))` sous SQLite,
  `substr(md5(random()::text), 1, 12)` sous PostgreSQL ; repli ligne par ligne ailleurs). Une requête
  par ligne prenait des minutes sur la base de démonstration. Appelé à la fin de chaque mise à niveau
  (`upgrade.apply_plan`) et du jeu de démonstration ; filet de sécurité à l'export compatible
  (`ensure_external_ids`). Ces écritures sont des requêtes Core : ni date de modification ni auteur
  ne changent, et le mode exclusif (qui contrôle les objets de l'ORM au flush) ne s'en mêle pas.
- **Jamais modifiable par l'API générique** : absent des schémas de création et de modification
  (`EXTERNAL_ID_COLUMN`, même traitement que `AUDIT_COLUMNS`) et filtré par `clean_payload` ; masqué
  d'office dans les écrans (`App.vue::TECHNICAL_FIELD_KEYS`). Seuls l'import et le chargeur des données
  de modules le fixent.
- **Piège rencontré au démarrage** : le schéma de l'API, construit au chargement, lisait un paramètre
  système en chargeant l'objet entier, donc toutes ses colonnes, AVANT la mise à niveau de la base par
  défaut ; ajouter une colonne au socle empêchait le serveur de démarrer.
  `SystemSetting.get_system_setting_value` ne lit plus que la colonne `value`.

### I. Moteur d'import (`core/data_exchange/importer.py`)

- **Cibles** (`resolve_target`) : `id` (identifiant externe), un champ importable, `champ/id` (cible
  désignée par son identifiant externe), `relation/champ` et `relation/id` pour l'enfant d'une
  relation one2many possédée. Champ calculé, cible en double, plusieurs relations one2many dans un
  même import : refusés avant toute lecture (`ImportMappingError`).
- **Correspondance proposée** (`suggest_mapping`) : nom technique, puis libellé, après normalisation
  (accents et casse retirés) ; une cible ne sert qu'une fois.
- **Regroupement** : une ligne dont les colonnes du parent sont vides continue l'enregistrement
  précédent ; ses colonnes d'enfant forment une commande one2many.
- **Conversions** (`convert_scalar`) selon le type Python de la colonne : booléens (oui/non, vrai/faux,
  1/0, x…), entiers et décimaux (virgule ou point, espaces de milliers), dates (`JJ/MM/AAAA`,
  `AAAA-MM-JJ`, `datetime` d'un classeur), heures, sélections (valeur, libellé ou membre d'énumération),
  texte (un code saisi comme nombre dans un tableur, `12.0`, redevient `12`). Le type d'un champ lié
  est celui de la colonne cible.
- **Relations** (`_Resolver`) : par nom affiché, parmi les identifiants **lisibles** (requête filtrée
  par § 18.M), noms lus en mode système par lot ; nom exact, puis sans la casse ; introuvable ou ambigu
  → erreur qui conseille la colonne `…/id`. Par identifiant externe : `find_by_external_id` lit la
  colonne sans filtre (requête sur la table, pas sur l'entité), puis `db.get()` vérifie que
  l'utilisateur peut lire l'enregistrement — sinon « introuvable », sans révéler qu'il existe.
- **Écriture** : `Model.create()` ou `instance.update()`, donc droits, `@constrains`, cascades, mode
  exclusif — aucune règle métier réécrite. Un champ obligatoire absent d'une création est signalé par
  son libellé (`_missing_required`) plutôt que par l'erreur brute de la base.
- **One2many** : commandes de `CRUDMixin._apply_owned_collection_commands` (dict avec `id` : mise à
  jour, sans `id` : création, enfant absent : suppression). Par défaut, les enfants existants que le
  fichier ne mentionne pas sont repassés en identifiants nus (« garder tel quel ») ;
  `replace_children` les laisse de côté, donc les supprime, et le rapport les compte. Seuls les
  enfants **lisibles** sont concernés : un enfant caché n'est ni gardé ni supprimé par l'import.
- **Tout ou rien, toutes les erreurs** : chaque enregistrement est isolé dans un `begin_nested()` ;
  à la fin, la moindre erreur (ou le mode Test) annule la transaction (`db.rollback()`). Deux
  conditions, découvertes en écrivant les tests :
  - `CRUDMixin` appelait `db.rollback()` sur toute erreur d'écriture, ce qui annule la transaction
    ENTIÈRE, savepoints compris : il ne le fait plus à l'intérieur d'un point de sauvegarde
    (`_rollback_unless_nested`), où l'appelant décide ;
  - **piège du pilote Python de SQLite** : en mode de transaction historique, il n'ouvre une
    transaction qu'avant une écriture ; un `SAVEPOINT` en première instruction devient la transaction
    elle-même, et son `RELEASE` la VALIDE — le test « à blanc » écrivait pour de bon.
    `database.ensure_transaction_begun(db)` ouvre une vraie transaction (`BEGIN`) avant les points de
    sauvegarde. Sans effet sur PostgreSQL. À appeler par tout code futur qui utilise
    `begin_nested()` sur une session fraîche.
- **Plafond** : paramètre système du socle `DATA_IMPORT_MAX_ROWS` (`core/data_exchange/settings.py`,
  déclaré avec les modèles du socle), 10 000 lignes par défaut, contrôlé avant toute écriture.

### J. Assistant d'import (`core/data_exchange/wizard.py`) et export compatible import

- **`WizardDataImport`** (`wizard_data_imports`), `TransientModel` du socle conduit par
  `GenericWizard.vue` — aucun composant dédié. `GenericList.vue` l'ouvre dans une `BaseModal` depuis le
  menu « Importer / Exporter » ; l'enregistrement initial reçoit `target_resource`, que chaque étape repasse au
  serveur (`rpcParams`), comme le fichier (patron § 15.AB : le fichier transite par le formulaire).
- **Étapes construites pour la ressource** : `GET /api/generic/{ressource}/import_action` (groupe
  « Import de données » exigé) renvoie l'action, dont la liste des champs de la correspondance
  (`importable_targets`) dépend du modèle ; l'option « Remplacer les lignes enfants » n'apparaît que
  si le modèle a une relation one2many. La correspondance est un `list_preview` éditable (colonne
  « Champ » à options statiques) : le widget existant suffit.
- **Appels** : `rpc_analyze` (en-têtes, exemple de valeur, correspondance proposée), `rpc_test` (import
  à blanc), `rpc_import` (import réel) — même calcul (`import_table`). Chacun exige le groupe
  (`AccessDeniedError` → 403), et le droit d'écriture sur l'assistant, que `core/security.json` donne
  au groupe d'import (clé `access`). Le rapport est rendu en HTML (erreurs par ligne et colonne), et
  aussi renvoyé structuré (`test_report`, `result_report`) pour les tests.
- **Après l'import**, la liste émet `resource:mutated` : App.vue recharge la liste et ses caches.
- **Export compatible import** (menu « Exporter pour réimporter ») : `compatible_paths` ajoute la
  colonne `id`, passe les relations en `champ/id`, ajoute `relation/id` devant les colonnes d'enfants ;
  `_child_rows` écrit une ligne par enfant one2many, colonnes du parent sur la première seulement —
  exactement ce que l'import relit (`test_data_exchange_import.py::TestOne2many::test_round_trip…`).
- **Mise à niveau** : `detect_core_changes` compare aussi les droits voulus aux lignes
  `ir_model_access` en base. Un assistant du socle n'a pas de table : sans cette comparaison, ses
  droits n'arrivaient sur une base existante qu'à la prochaine mise à niveau d'un module (constaté
  en vérifiant l'assistant dans le navigateur).

### K. Lot 3 : choix des colonnes, modèles d'export, correspondances mémorisées, Ctrl+V

- **Fenêtre d'export** (`frontend/src/components/DataExportDialog.vue`) : seul composant propre au
  chantier, parce qu'un téléchargement de fichier et un arbre chargé au fil des dépliages ne rentrent
  pas dans `GenericWizard.vue` (qui ne sait que renvoyer du JSON d'une étape à l'autre). L'arbre lit
  `GET /api/generic/{ressource}/exchange_fields` de la liste, puis de chaque cible dépliée (droit de
  lecture sur la cible exigé) ; profondeur bornée à trois (`utils/dataExchange.ts::MAX_PATH_DEPTH`).
  La logique pure (chemins, libellés, colonnes d'un modèle dont un chemin a disparu, collage) est dans
  `utils/dataExchange.ts`, testée par Vitest. Le suivi des relations côté serveur est celui du § D (une
  requête par niveau, droits du § 18.M).
- **Modèles d'export** (`core/models/export_template.py`, ressource générique `export_templates`) :
  patron de `CustomFilter` — propriétaire injecté par `create()` (anti-usurpation), jamais réassigné
  par `update()`, invariant vérifié par un `@constrains()`, chemins validés à l'enregistrement par
  `resolve_path`. Droits dans `core/security.json` : le groupe « Export de données » lit ses modèles et
  ceux partagés (`["|", user_id = user.id, is_shared]`) et n'écrit que les siens (`user_id = user.id`,
  deux lignes de droits) ; Consultation lit les siens et ceux partagés (override). Exempté du mode
  exclusif (préférence d'affichage), non importable. L'interface passe par l'API générique (lecture,
  création, suppression) : aucune route dédiée.
- **Correspondances mémorisées** (`core/models/data_import_mapping.py`) : clé (ressource, empreinte
  SHA-256 de l'en-tête normalisé — accents, casse, espaces). Écrites après un import **réussi**
  (`wizard._remember_mapping`), relues par `rpc_analyze` (`_remembered_mapping`, qui écarte un chemin
  devenu invalide) ; mémoire technique, lue et écrite en mode système, partagée par la base.
- **Ctrl+V** (`list/useListDataExchange.ts::onPaste`, événement `paste` du document) : mêmes conditions que Ctrl+C
  (liste que l'utilisateur vient de toucher, pas de champ de saisie) plus la capacité `import`.
  `pasteToImportUpload` transforme le collage en fichier texte séparé par des tabulations dont
  l'en-tête porte les **noms techniques** des colonnes visibles — que `suggest_mapping` reconnaît à
  coup sûr, là où les libellés d'écran (`label` d'une colonne) peuvent différer de ceux du modèle. Une
  première ligne égale aux en-têtes de la liste est retirée. Le fichier est passé à l'assistant **à son
  ouverture** (`openImportWizard({data_file})`) : `GenericWizard.vue` ne lit son état initial qu'une
  fois, à sa création.
- **`acting_user(db)`** (`core/access_control.py`) : depuis que les `@constrains` tournent en mode
  système (§ 18.M), `current_user(db)` y vaut `None` ; un contrôle qui dépend de la PERSONNE (ex.
  `CustomFilter._validate_domain`, qui compile un domaine `user.id` pour l'auteur du filtre) lit
  `acting_user`, l'utilisateur pour le compte duquel `sudo` travaille. Jamais pour un contrôle de
  droits. Seul cas trouvé dans le code (recherche des lectures de l'utilisateur courant).

### L. Tests

- `backend/tests/test_export_templates.py` : modèles privés et partagés (visibilité, modification et
  suppression par l'auteur seul, propriétaire jamais usurpé), chemins validés, chemin disparu toléré ;
  correspondance mémorisée après un import réussi puis reproposée pour le même en-tête (à la casse
  près), rien de mémorisé après un échec.
- `frontend/src/utils/dataExchange.test.ts` : chemins et libellés de l'arbre, profondeur, colonnes
  d'un modèle dont un chemin a disparu, collage (association par position, en-tête retiré, colonnes en
  trop, collage vide).
- `frontend/e2e/data-paste-and-templates.spec.ts` : coller trois lignes ouvre l'assistant, test puis
  import ; modèle d'export enregistré, réappliqué, et colonnes exportées en conséquence.
- `backend/tests/test_external_ids.py` : colonne sur toutes les tables des modèles, attribution à la
  création (ORM et Core), unicité entre deux bases, balayage idempotent, ajout de la colonne et de
  l'index à une base existante, ni modifiable par l'API ni perdue à la mise à jour, export sans
  écriture.
- `backend/tests/test_data_exchange_import.py` : correspondance, création et mise à jour, réimport sans
  doublon, identifiant inconnu puis resynchronisation, identifiant en double, relations (nom exact,
  identifiant, introuvable, ambigu, many2many), conversions, tout ou rien avec erreurs des lignes
  suivantes, mode Test (y compris le piège SQLite), plafond, modèle non importable, one2many (ajout,
  remplacement compté, aller-retour d'un export compatible), droits, champ obligatoire nommé ;
  savepoints sous PostgreSQL quand il est configuré.
- `frontend/e2e/data-import.spec.ts` : import valide (test puis import, liste rafraîchie), fichier
  fautif (erreurs, rien d'écrit), réimport par `id` qui met à jour.
- `backend/tests/test_data_exchange_formats.py` : allers-retours des quatre formats, types, CSV
  (séparateurs, encodages, guillemets), neutralisation des formules, feuilles, répétitions ODS,
  fichiers abîmés, archives trop grosses et bombe ZIP.
- `backend/tests/test_data_exchange_export.py` : catalogue (libellés, exclusions, champ ajouté par un
  module, chemins), valeurs affichées, ordre demandé, collections, champ lié, suivi de relations, coût
  borné (une requête par niveau), droits (lot désigné incomplet refusé, recherche filtrée, cible
  illisible).
- `backend/tests/test_data_exchange_rights.py` : par HTTP, avec un compte connecté — groupe et droit de
  lecture exigés, domaine appliqué, formats, catalogue, capacités de `whoami`, Admin impliquant les
  deux groupes.
- `backend/tests/test_modules_upgrade.py::TestCoreChanges` : détection puis application des ajouts du
  socle.
- `frontend/src/utils/clipboardTable.test.ts` et `frontend/src/components/GenericList.dataExchange.test.ts`
  (menu selon la capacité, colonnes et ordre exportés, Ctrl+C).
