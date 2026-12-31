[Architecture technique](../architecture.md) › § 28

## 28. Modularité (modules façon Odoo)

Chantier terminé, conduit selon [archive/plan_modularite.md](../archive/plan_modularite.md) : un socle
technique (`core`) et des modules qui ajoutent ou modifient modèles, écrans, rapports, droits et
traductions sans toucher au code des autres.

### A. Isofonctionnalité pendant le chantier (outil retiré)

Pendant le chantier (branche 004), une règle absolue s'appliquait : avec tous les modules installés,
l'application devait rester **strictement identique** à celle d'avant. Un outil
(`backend/tools/iso_reference.py`, avec ses écarts acceptés dans `iso_accepted.json` et ses captures
Playwright) enregistrait l'état observable de l'application (schéma de l'API, menus par profil,
contenu des bases, rapports, exports, problème envoyé au solveur, captures de chaque page) et
comparait chaque lot à la référence du lot 0. La règle a été levée à partir de la branche 005, le
produit évoluant désormais librement ; l'outil a été retiré le 22 décembre 2026 (il reste dans
l'historique git).

Deux corrections faites pour obtenir des enregistrements stables restent valables dans le code :

- `CRUDMixin._extra_fields` (champs calculés exposés) était construit par un `set` : leur ordre dans
  le schéma, donc dans les écrans construits à partir du modèle, changeait à chaque démarrage pour dix
  objets (cours, classes, enseignants, élèves, services…). Il suit désormais l'ordre de définition ;
  `sqla_to_dict` fait de même pour les clés d'une réponse ;
- `init_db._all_tablenames()` parcourait deux ensembles : la numérotation des lignes de droits
  créées à l'initialisation changeait d'une base à l'autre. La liste est désormais triée.

### B. Le mécanisme (`backend/app/core/modules/`)

**Où vivent les modules.** Un module est un dossier de `backend/app/modules/` (ou d'un dossier listé
par `modules_paths` dans `instance.yaml`) qui contient au moins `__manifest__.py` et `__init__.py`.
Les dossiers supplémentaires sont greffés au paquet `backend.app.modules` : un module tiers s'importe
lui aussi comme `backend.app.modules.<nom>`. La clé `modules` d'`instance.yaml` dit lesquels charger ;
leurs dépendances suivent d'office.

**Le socle et les modules métier.** `backend/app/` se lit à deux niveaux :

1. **Socle ou métier.** `core/` est le socle : technique, sans aucun mot de métier, toujours chargé,
   absent de la liste des modules. `modules/` contient tout le métier, un dossier par module.
   `main.py` assemble l'application. Les dépendances vont toujours vers le bas : le socle n'importe
   aucun module, un module n'importe que ceux dont il dépend (`backend/tests/test_architecture.py`).
2. **Dans le socle, un dossier par rôle :**

| Dossier | Contenu |
|---|---|
| `core/` (fichiers à la racine) | Configuration, bases de données, sessions, authentification, CSRF, droits, journaux, envoi de courriels |
| `core/models/` | Modèles du socle (comptes, droits, filtres enregistrés, paramètres système) et `Base`/`CRUDMixin`, dont héritent tous les modèles métier |
| `core/api/` | Routes du socle : API générique, connexion, interface (`ui.json`), rapports, administration de l'instance |
| `core/reports/` | Moteur d'impression et mise en page commune ; chaque module y ajoute ses rapports |
| `core/pdf/` | Rendu PDF (WeasyPrint) dans des process dédiés |
| `core/i18n/` | Traductions et catalogue du socle |
| `core/modules/` | La machinerie des modules (manifestes, chargement, extensions, montées de version, purge) — pas des modules |

Chaque module reprend ce découpage à son échelle (`models/`, `wizards/`, `reports/`, routes,
`ui.json`…). À côté du socle et des modules, `demo/init_demo.py` remplit une base de démonstration :
il dépend de tous les modules, n'appartient donc ni au socle ni à aucun d'eux, et reste dans
`backend/app/` parce qu'il est livré (`install.sh`, premier lancement de la version Windows). Les
outils de développement, jamais livrés, sont dans `backend/tools/`.

Jusqu'au 22 décembre 2026, `models/`, `api/` et `reports/` étaient à la racine de `backend/app/` (et `init_demo.py` dans `core/`),
héritage du découpage par rôle de la V1 : pendant le chantier, ils ont porté le métier non encore
détaché (le « bloc provisoire » `timetable_base`, scindé au lot 8 en `base_school` et
`timetable_base`, § J), puis seulement du socle. Ils ont alors rejoint `core/`. Les journaux de
connexion s'écrivent depuis sous le nom `backend.app.core.api.auth_endpoints` ; les filtres fail2ban
acceptent l'ancien et le nouveau nom (§ 17.H).

**Chargement** (`load_modules()`, idempotent). Il est déclenché à la fin de
`backend/app/core/models/__init__.py` : tout code qui importe les modèles — API, solveur, scripts, tests —
voit donc les mêmes classes, extensions comprises. Étapes : lire les manifestes (`ast.literal_eval`,
sans exécuter le module), refuser une dépendance absente ou un cycle, vérifier les bibliothèques de
`python_depends` (jamais installées automatiquement), trier — par profondeur dans l'arbre des
dépendances puis par nom, comme Odoo, pour que l'ordre ne dépende jamais de la liste —, importer chaque
module, puis contrôler les places des champs ajoutés. Une erreur (`ModuleError`) empêche le démarrage et
nomme le module. `generic.py` et `init_db.py` ne font plus aucune découverte par `pkgutil`.

```bash
python -m backend.app.core.modules list               # modules chargés, dans l'ordre
python -m backend.app.core.modules extensions Teacher # extensions appliquées à un modèle
```

**`ModelExtension`.** Une classe qui déclare `__extends__ = Modèle` complète ce modèle, qui reste le
même objet Python :

- ses **champs** (colonnes, relations, `related_field`, champs `@exposed`) sont ajoutés au modèle —
  SQLAlchemy accepte qu'on ajoute un attribut mappé à une classe déjà déclarée, avant la configuration
  des mappers. Pour un `TransientModel`, l'extension complète `_fields` et `_field_info` ;
- ses **méthodes et attributs** passent devant ceux du modèle : une copie de l'extension est insérée en
  tête de `__bases__`, et ce que le modèle définissait lui-même sous le même nom descend dans une couche
  intermédiaire. Chaque `super()` passe ainsi au suivant : `Modèle → Ext2 → Ext1 → couche d'origine →
  Base`.

Deux détails de CPython sont en jeu, isolés dans `extension.py` et couverts par les tests :

- Python n'accepte en tête de `__bases__` qu'une classe de même disposition mémoire que l'actuelle. La
  copie insérée dérive donc de la première classe sans dictionnaire d'instance de la chaîne du modèle
  (`Inspectable` pour un modèle SQLAlchemy, `object` pour un `TransientModel`) ;
- `super()` sans argument lit la cellule `__class__` de la fonction. Les fonctions de la copie sont
  recopiées avec une nouvelle cellule (la classe d'origine est encore en cours de création quand
  l'extension s'applique), celles qui descendent dans la couche intermédiaire voient la leur réécrite.

Règles contrôlées à la déclaration : colonne ajoutée facultative ou dotée d'un `server_default` ;
méthode surchargée qui relaie `**kwargs` ; pas deux modules pour le même champ ; place déclarée
(`info={"after": "<champ>"}`, ou `None` pour la fin) ; pas de redéfinition d'un champ existant.

**Ordre des champs.** Un champ ajouté par un module irait en fin de table, donc en fin d'écran pour
tous les écrans construits à partir du modèle. `generic.py::make_pydantic_model` ordonne colonnes,
champs dérivés et relations avec `ordered_names()`, qui place chaque champ ajouté après celui qu'il
désigne. La clé `after` n'est jamais publiée dans le schéma.

**Écrans** (`core/modules/ui.py`). Le `ui.json` d'un module est une liste d'opérations — où (`menu`,
`panel`, `path` en JSONPath RFC 9535, bibliothèque `python-jsonpath`) et quoi (`insert`, `attributes`,
`replace`, `move`, `remove`) — appliquées dans l'ordre des dépendances, une fois, au premier appel de
`/api/ui/menus`. Le bloc provisoire n'a qu'une opération : insérer l'arbre complet à la racine. Le
chargeur note sur chaque menu et panneau le module qui l'a créé (clé interne `__module__`), ce qui
traduit la forme courte `"panel": "module.id"` en un filtre JSONPath. Pour viser onglets et groupes,
les 47 qui n'avaient pas d'`id` en ont reçu un. En interne, tous les champs de formulaire sont des
objets `{"key": …}` (un filtre sur `key` les trouve tous). **La réponse envoyée à l'interface ne
change pas** : clés internes et `id` des onglets et groupes en sont retirés, et un champ resté sans
propriété reprend sa forme courte. Une rubrique devenue vide (`children: []`) est masquée par le
filtre des droits, ce qui permettra à un module de créer une rubrique que d'autres remplissent.

**Ordre des menus et des tuiles : `sequence`** (depuis le 2026-12-24). Par défaut, des menus voisins gardent l'ordre
des opérations, réglé par `before`/`after` ; quand plusieurs modules remplissent la même rubrique, chacun
doit alors nommer les entrées des autres (Référentiels en était arrivé à des listes `after` de vingt
identifiants, dont certains avaient quitté la rubrique). Une rubrique dont **toutes** les entrées portent
un entier `sequence` les range par ordre croissant, une fois toutes les opérations appliquées
(`UiAssembler.order`, avant la validation) : un module y place son entrée sans connaître les autres.
Mélanger les deux dans une rubrique empêche le démarrage, avec les entrées en cause et leurs modules — un
ordre à moitié déclaré dépendrait encore de celui des modules. Une rubrique sans aucune `sequence` est
inchangée. **La même règle range les tuiles d'un tableau de bord** (§ 28.Q), par la même fonction
(`UiAssembler._sort_by_sequence`) : une seule définition de `sequence` dans les `ui.json`. Entiers
espacés de 10, pour qu'un module puisse s'intercaler.

```json
{"menu": "base_school.ref_staff_root", "insert": [{"id": "ref_inspectors_setting", "title": "Inspecteurs",
  "sequence": 50, "panels": […]}]}
```

Premier emploi : **Paramètres › Référentiels**, rangés en quatre sous-rubriques créées par `base_school`
(Enseignement, Personnels, Postes et moyens, Territoire), chacune remplie par plusieurs modules —
`base_school`, `base_school_french`, `timetable_base`, `timetable_preparation`. Une sous-rubrique qu'aucun
module actif ne remplit est masquée (ci-dessus) : sans le module français, il ne reste que Enseignement
(Disciplines, Niveaux, Modalités de cours), Personnels (Civilités) et Territoire (Pays, Villes, Autres
établissements).

**Rapports.** Le registre (`reports/__init__.py::REGISTRY`) est assemblé, au premier accès, à partir
du paquet `reports` de chaque module : `REPORTS` (ajouter), `HIDE` (masquer), `VALUE_EXTENDERS`
(compléter les données passées au gabarit). Les gabarits sont empilés par
`reports/base.py::LayeredTemplateLoader` : le socle en bas, puis le dossier `reports/` de chaque module.
Dans un gabarit de module, `{% extends "timetable.html" %}` (son propre nom) désigne la version du
dessous, comme `super()`. Un bloc inconnu de la version héritée empêche le démarrage (Jinja l'ignorerait
en silence). Le gabarit d'emploi du temps a reçu des blocs plus fins, sans rien changer au document :
`school_marker`, `page_title`, `hour_header`, `day_header`, `hour_column`, `course_content` — leurs
noms font désormais contrat avec les modules.

**Points d'entrée.** `hooks.py` : `on_startup(app)` et `on_shutdown(app)` (ordre inverse), appelés par
le cycle de vie de l'application ; `pre_install`/`post_install` au lot 2. `routes.py` : un `router`
inclus avec les mêmes dépendances que les routes applicatives, contrôlé par `route_guard`.

**Traductions.** `core/i18n.py::_()` existe dès maintenant : les nouveaux messages s'écrivent
`_("Droit {operation} refusé", operation=…)`. Tant qu'aucune langue n'est ajoutée, il renvoie le texte
français complété.

**Tests.** `backend/tests/test_modules_mechanism.py` : manifeste et ordre, `ModelExtension` sur une base
déclarative isolée (deux extensions empilées, `super()` en méthode d'instance et de classe, les cinq
règles), opérations sur les écrans et leurs erreurs, et un test qui vérifie que tout fichier
définissant un modèle, une extension, un assistant ou un rapport est bien importé. Le module de
démonstration `backend/tests/module_fixtures/demo_extension` étend un modèle (colonne, champ calculé,
contrôle, surcharge de `update`), un écran, un rapport, ajoute une route et un point d'entrée ; il est
chargé dans un processus séparé, la liste des modules étant figée pour un processus.

### C. Faire évoluer les bases existantes (lot 2)

**`ir_modules`** (`core/modules/state.py`) : une table technique par base — nom, version, état
(`installed`, ou `removed` pour un module retiré de la liste, dont la ligne reste pour que son retour
soit une mise à niveau et non une seconde installation). C'est une `Table` SQLAlchemy, pas un modèle :
invisible de l'API générique et des droits.

**Quand.** Au démarrage, pour chaque base de l'instance ; puis à la première requête pour une base
créée, restaurée ou dupliquée ensuite (`database.py::resolve_database`). Le résultat est mémorisé
par processus : une base à jour ne coûte qu'une lecture de `ir_modules`, une seule fois. Une base en
retard est sauvegardée (`db_admin_ops.backup_database`), mise à niveau, et restaurée en cas d'échec :
elle reste alors indisponible (503, `DATABASE_UPGRADE_FAILED`, motif dans les journaux) sans gêner les
autres. Avec `auto_upgrade: false`, une base en retard répond `DATABASE_UPGRADE_REQUIRED` jusqu'à :

```bash
python -m backend.app.core.modules sync --db college-x   # ou --all
```

**Comment** (`core/modules/upgrade.py`). Le plan est calculé avant toute écriture (modules nouveaux,
mis à niveau, inscrits sans installation, retirés), puis appliqué en quatre temps, chaque fois dans
l'ordre des dépendances, dans une seule transaction :

1. `hooks.pre_install(db)` des modules nouveaux, scripts `migrations/vX_Y_Z/pre_*.py` des autres ;
2. ajouts automatiques (`schema.py`) : tables, colonnes, clés étrangères, index manquants — une
   colonne `unique` reçoit un index unique séparé (SQLite refuse `ADD COLUMN … UNIQUE`) ; une règle
   d'unicité nommée (`_unique`, § 5.K) absente devient un index unique du même nom, après un examen de
   toutes les tables concernées qui refuse la mise à niveau, en listant les doublons, si l'une en a ;
   `rebuild_sqlite_table()` est fourni aux scripts qui doivent recréer une table SQLite ;
   `drop_column()` supprime une colonne, clé étrangère comprise : SQLite refuse alors `DROP COLUMN`,
   et la table est recréée d'après sa propre définition, sans la colonne ni sa clause `FOREIGN KEY`
   (`schools.academie_id`, base_school_french 1.4.0) ;
3. données `data/*.json` puis `hooks.post_install(db)` des modules nouveaux ; données suivies
   (`"update": true`) puis scripts `post_*.py` des autres ;
4. droits (`security.py`), puis versions dans `ir_modules`.

Un script de migration expose `migrate(db, installed_version)`. Sont joués ceux des versions
postérieures à la version installée, jusqu'à celle du manifeste incluse, comparées comme des versions
(`packaging`) ; un dossier mal nommé ou plus récent que le manifeste est une erreur. Une base ne
redescend jamais de version.

**Base neuve.** `init_db.init_prod_data()` crée le schéma puis installe tous les modules
(`install_new_database`). Le `post_install` du bloc provisoire est l'ancien contenu d'`init_prod_data`
(`init_db.seed_reference_data`), joué dans le même ordre : les identifiants ne changent pas.

**Bases d'avant les modules** (sans table `ir_modules`, ou table vide : schéma créé hors installation,
comme dans les tests). Elles sont inscrites avec le bloc `timetable_base` en 1.0.0, sans rien rejouer
d'autre que les ajouts automatiques et la reprise des droits. **Modules extraits** : si la base
contient le module d'origine dans une version antérieure à `extracted_from.version`, le module extrait
est inscrit en 1.0.0 sans installation, puis ses migrations suivantes s'appliquent. Chaque extraction
fait donc monter la version de `timetable_base`.

**Données initiales** (`data.py`). `{"model", "key", "update", "records"}` ; références
`{"ref": "<table>", "key": "<valeur>"}` résolues par la clé déclarée pour cette table. Une clé peut
être composée (`"key": ["name", "zip_code"]`, les villes livrées par `base_school_french`), désignée
alors par une liste de valeurs. Une référence vers la nomenclature d'un autre module, dont aucun
fichier du module ne déclare la clé, nomme sa colonne : `{"ref": "ref_countries", "key": "FR",
"field": "code"}`. Fichiers dans l'ordre alphabétique, sauf qu'un fichier passe après ceux du module
dont il désigne les lignes (`ref_cities.json` après `ref_departments.json`). Écriture directe dans la
table, comme les anciennes insertions SQL : une donnée livrée n'a pas d'auteur, certaines
nomenclatures refusent la création par l'API — et les champs calculés par une règle `@constrains`
ne le sont pas : le fichier les porte (`department_id` des villes livrées).

**Droits** (`security.py`, `core/security.json`). Les droits par défaut (tout pour Admin, lecture pour
Consultation, sur chaque objet de chaque module) sont calculés en mémoire, puis complétés par le
`security.json` du socle — objets sensibles fermés à Consultation, domaine des filtres personnels —
et celui de chaque module : `groups` (avec `implies`), `access`, `override` (remplace toutes les
règles déjà rassemblées pour un couple groupe-modèle ; motif obligatoire ; Admin ne se restreint pas ;
deux modules sans lien de dépendance ne remplacent pas la même règle). Chaque ligne porte le `module`
qui l'a livrée — celui qui possède l'objet pour une ligne par défaut —, dans une colonne technique,
jamais publiée (`info={"private": True}`). L'écriture se fait **en place** : une ligne existante
garde son identifiant ; celles d'un administrateur (`module` vide, `is_system_generated` faux) ne sont
jamais touchées. La reprise d'une base d'avant les modules revient à reconnaître ses lignes générées
(`is_system_generated`) par leur groupe et leur modèle, et à leur donner leur `module`.
`init_db.seed_admin_access()`/`seed_readonly_access()` restent, pour les tests, comme calcul limité à
un groupe.

**La liste `modules` d'`instance.yaml`** est désormais obligatoire : sans elle, le serveur refuse de
démarrer et affiche la ligne à ajouter. `instance.example.yaml` et le gabarit Windows listent tous les
modules (un test le vérifie). Pour une installation existante, `install.sh` et le lanceur Windows
appellent `ensure-config` (`instance_file.py`) : la ligne est ajoutée la première fois avec tous les
modules ; ensuite, seul un module extrait d'un module listé est ajouté, une fois, et les vraies
nouveautés sont signalées. `modules_acknowledged` retient ce qui a déjà été proposé, pour ne jamais
remettre un module que l'administrateur a retiré. Le fichier est complété comme du texte : ses
commentaires sont conservés.

**Tests** (`backend/tests/test_modules_upgrade.py`, SQLite et PostgreSQL) : une base d'avant les
modules est inscrite sans réinstallation (un réglage supprimé par l'établissement le reste, les droits
gardent leurs identifiants, une saisie d'administrateur n'est pas touchée) ; avec le module
`module_fixtures/demo_upgrade` : ajout à une base existante (table, colonne unique, données,
`post_install`, groupe impliqué, `access` et `override`), migration 1.0 → 1.1, retrait puis retour sans
réinstallation, et échec d'une migration suivi de la restauration de la base.

### D. Premier module extrait : `timetable_french` (lot 3)

`backend/app/modules/timetable_french/` porte la **remontée vers STS-web** : audit et export
(`models/sts_audit.py`, `models/sts_export.py` et le schéma `models/emp_sts.xsd`, venus de `core/`),
l'assistant « Remonter vers STS-web » (`wizards/sts_export.py`), et les attributs qu'ils lisent,
ajoutés par extension :

| Modèle | Ajouté par `timetable_french` |
|---|---|
| `Subject`, `Division`, `MefService`, `Service`, `Course` | `is_excluded_from_sts` (trois niveaux d'exclusion volontaire) — miroir `Service` ← `MefService`, recopié sur les cours générés |
| `Course` | `election_method_id` et sa relation, `is_in_sts_scope`, `is_exported_to_sts` |
| `Modality`, `RefWeightingCoefficient` | `is_sts_compliant` et sa protection (mêmes contrôles que `StsComplianceMixin`, exposés en `check_create`/`check_update`/`check_delete`) |

Ses écrans (`ui.json`) remettent à leur place le filtre prédéfini des classes, la colonne et les deux
champs du cours, et l'entrée « Remonter vers STS-web » du menu Pré-rentrée. Ses données (`data/`)
livrent les neuf modalités de la nomenclature nationale et la conformité des pondérations ; le bloc
ne fournit plus que la modalité par défaut « CG ».

Trois points d'extension ont été ajoutés au bloc pour l'occasion, sans rien changer à son
comportement : `WizardCourseGeneration._course_vals_from_service()` (valeurs recopiées du service sur
chaque cours généré), `Service._MEF_SERVICE_MIRROR_FIELDS` complétable par une extension, et un filtre
prédéfini vide dans la liste des classes, où le module insère le sien.

`timetable_base` passe en 1.1.0 et `timetable_french` déclare `extracted_from` : une base créée avant
l'extraction l'inscrit sans réinstallation. La synchronisation des droits garde l'identifiant d'une
ligne dont l'objet change de module (ici `wizard_sts_exports`).

**Tests avec et sans le module.** Les tests d'un module vivent dans son dossier `tests/` (ici
`test_sts_export.py`, et le test d'échappement du rapport d'audit, déplacés sans changer leurs
vérifications). `backend/app/modules/conftest.py` ignore les tests des modules que l'instance ne
charge pas. Les fixtures communes sont remontées dans `backend/conftest.py`. `pytest.ini` (à la racine)
fixe la racine des tests et le mode d'import `importlib`, avec les paquets d'espace de noms : sans
cela, pytest importerait les paquets des modules une seconde fois sous un autre nom, ce qui rejouerait
leurs extensions. La suite se lance deux fois :

```bash
backend/.venv/bin/python -m pytest                                          # tous les modules
SKOLASTIX_CONFIG=<instance.yaml listant seulement timetable_base> backend/.venv/bin/python -m pytest
```

Le jeu de démonstration (`init_demo.py`) suppose tous les modules installés.

La CI fait les deux passes à chaque poussée (§ 27.K) : la passe réduite y charge `base_school` et
`timetable_base`. Un fichier de tests dont les données de départ supposent un module (par exemple
`School.uai`, ajouté par `base_school_french`) le déclare par `requires_modules`, au niveau du
fichier (`pytestmark = pytest.mark.requires_modules(...)`, il n'est alors même pas importé) ou du
test. Où ranger un test (module ou `backend/tests/`) : § 28.S, point 4.

La suite de tests désactive la mise à niveau automatique (`backend/conftest.py`) : les tests qui
démarrent l'application réelle vérifient les bases du dossier configuré — en développement, celles du
développeur —, et le passage « sans module » les aurait mises à niveau dans un sens, le passage complet
dans l'autre (constaté). Les tests de la mise à niveau tournent dans leurs propres processus.

### E. `base_school_french` : identifiants nationaux, carrière, imports (lot 4)

`backend/app/modules/base_school_french/` regroupe ce dont une application de notes aurait aussi
besoin en France :

- **onze nomenclatures** (académies, modes d'élection, fonctions, supports et types de support,
  diplômes, corps, grades, modalités d'affectation et de service, inspecteurs), leurs fichiers de
  modèles déplacés dans `models/`, avec `StsComplianceMixin` ;
- **les attributs français** des objets communs, ajoutés par extension (voir le plan, § 6.3) :
  `School` (UAI, académie, codes nature et catégorie…), `Subject.code_nomenclature`, `Teacher`
  (EPP et carrière : corps, grade, échelon, poste, dernière inspection — dix relations comprises),
  `Student` (INE, INE BEA, ELENOET, identifiant SIECLE), `Parent`, `Mef.code_national`,
  `election_method_id` sur `MefService`, `Service` (champ miroir) et `StudentSpecialtyChoice`,
  `RefCity.insee_code`, `RefExternalSchool.rne_code` ;
- **les règles de nommage de STS-web** (`models/naming.py`, `models/sts_naming.py`) : contrôles des
  noms de groupes et des codes de classes, et assainissement des noms générés ;
- **les imports SIECLE et STS-web, l'export SIECLE et OMOGEN** (`wizards/`), avec leurs utilitaires
  venus de `core/` (`eleves_*`, `sts_flux`, `ref_lookup`, `zip_xml`, schéma XSD) ;
- **les valeurs** des nomenclatures nationales (`data/*.json`) : civilités, régimes, responsables
  légaux, dispositifs d'accompagnement, niveaux, diplômes, corps, grades, modalités, fonctions,
  supports, modes d'élection — mêmes lignes, même ordre que l'ancien `init_db.py`.
  S'y ajoutent en 1.3.0 la liste des académies (`ref_academies.json`, codes BCN, `"update": true`),
  jusque-là créées une à une par l'import STS-web, et en 1.4.0 les départements avec leur académie
  (`ref_departments.json`) et les villes que leur code postal place dans un autre département
  (`ref_cities.json`) — voir spec.md, cas particulier `RefDepartement`.

**Codes nationaux obligatoires.** `School.uai`, `Subject.code_nomenclature` et `Mef.code_national`
deviennent facultatifs en base — le module doit pouvoir être retiré — et restent obligatoires :
une règle `@constrains` du module les exige, et `info={"required": True}` les publie dans le schéma
exactement comme une colonne obligatoire (même astérisque, pas de bouton d'effacement). Les bases
existantes passent par la migration `timetable_base/migrations/v1_2_0` :
`schema.relax_not_null()` fait un `DROP NOT NULL` sur PostgreSQL et, sur SQLite, recrée la table à
partir de sa propre définition (`sqlite_master`) — et non des modèles chargés, pour ne perdre aucune
colonne d'un module absent.

`schema.set_foreign_key_ondelete()` suit le même principe pour la règle `ON DELETE` d'une clé
étrangère : contrainte supprimée puis recréée sous son nom sur PostgreSQL, table recréée depuis
`sqlite_master` sur SQLite. Première utilisation : `base_school/migrations/v1_5_0` (élève sans
classe, spec.md §6ter), où `students.division_id` devient facultatif et passe de `CASCADE` à
`SET NULL` — supprimer une classe rend ses élèves « sans classe » au lieu de les supprimer.
Le changement de classe clôt les rattachements de l'élève aux parties de l'ancienne classe
(`Student._close_class_part_links_outside_division`, une cascade en mode système comme toute
contrainte).

**Points d'extension ajoutés au bloc**, sans effet sur son comportement :
`Group._sanitize_generated_name()` (préfixe d'un nom de groupe généré),
`WizardStsImport._programme_entry()` (valeurs tirées d'un programme du flux ; `timetable_french`
y ajoute l'horaire hebdomadaire, arrondi au pas de la grille), et l'`info` des relations à liste
intégrée (`Mef.mef_services`, `Student.specialty_choices`), où le module réinsère sa colonne
« Modalité d'élection » (`models/inline_columns.py`). Écrans : les champs français de la fiche
enseignant (dont l'onglet « Dossier administratif » entier), la colonne du détail des services, les
quatre assistants et les onze nomenclatures du menu reprennent leur place (`ui.json`, généré à
partir des positions d'origine). Les champs ajoutés par un module peuvent désormais se placer après
le champ d'un module chargé plus tard (`ordered_names`).

`timetable_base` passe en 1.2.0 ; `timetable_french` dépend désormais de `base_school_french`.

**Renommage de `RefLevel` en `RefTeacherRank`** (version 1.1.0 du module) : table
`ref_teacher_ranks`, `Teacher.rank_id`, `rank_entry_date` et la relation `rank`. Le script
`migrations/v1_1_0/pre_rename_ref_levels.py` renomme la table (en retirant les anciens index, recréés
sous leur nouveau nom par les ajouts automatiques), les colonnes, les lignes de droits et les filtres
enregistrés ; il est joué avant les ajouts automatiques et testé sur une base à l'ancien schéma
(SQLite, PostgreSQL). Le menu garde son identifiant, donc l'adresse de la page ; les libellés ne
changent pas. Les lignes de droits par défaut étant créées dans l'ordre des noms techniques, celle de
cet objet change de rang dans une base neuve.

**Garde-fou.** Un module que l'instance ne charge pas ne peut plus appliquer ses extensions, même si
son code est importé par erreur (`extension.ALLOWED_MODULES`) : constaté avec un test qui importait
le flux STS dans le passage « sans module ».

**Tests.** Les tests des imports, de l'export SIECLE et du flux STS ont rejoint le module, avec leurs
fichiers XML d'exemple. Vingt fichiers de `backend/tests/` construisent leurs données avec des codes
nationaux : ils portent le marqueur `requires_modules("base_school_french")` et sont ignorés sans ce
module (238 tests passent alors, 749 sont ignorés). Scinder ces données de départ fait partie du
lot 8.

### F. `timetable_preparation` : préparation de la rentrée (lot 5)

`backend/app/modules/timetable_preparation/` regroupe tout ce qui prépare la rentrée avant le
placement des cours :

- **dix-sept objets** déplacés : répartitions et alignements des services
  (`models/service_planning.py`, avec les fonctions de synchronisation qui les entretiennent),
  budgets et synthèse TRMD, lignes de volumes annexes des enseignants (ARA, ARE, missions, autres
  établissements — `models/teacher.py`), préférences par niveau, pondérations par intervenant,
  configurations des groupes de spécialité, contraintes de regroupement des élèves, et cinq
  nomenclatures (ARA, ARE, missions Pacte et particulières, pondérations) ;
- **les attributs** des objets communs, par extension : durées, effectif réduit, pondération,
  alignement et verrouillage des enseignants de `Service` (et ses actions « Aligner » /
  « Désaligner »), durées et pondération de `MefService`, plafond HSA, support temporaire,
  incompatibilités et les neuf totaux d'heures de `Teacher`, durée de `TeacherDiscipline`, mission
  et pondérations de `Course`, critères de répartition de `Student`, `Subject.is_etp`,
  `Discipline.trmd_budgets`, et la création des préférences par niveau avec chaque `RefGrade` ;
- **les assistants** de génération des cours, d'affectation des enseignants (et son solveur à flot
  de coût minimal, venu de `solver/`), de création des groupes de spécialité et de répartition des
  élèves ;
- **les écrans** : les cinq tableaux des services, le TRMD, les groupes de spécialité, les
  regroupements d'élèves, les quatre assistants, cinq nomenclatures, et les champs de la fiche
  enseignant (dont l'onglet « Préférences d'affectation ») et du cours.

**Points d'extension ajoutés au bloc**, sans effet sur son comportement :
`MefService._mirror_vals_for_services()` (valeurs répercutées sur les services d'un gabarit), et la
liste intégrée des matières d'une MEF, où le module réinsère ses colonnes
(`models/inline_columns.py`).

**Douze colonnes obligatoires** passées dans le module reçoivent une valeur par défaut en base,
identique à leur défaut applicatif (plan, § 6.2) : on peut encore créer services, gabarits,
enseignants et matières sans le module. Migration des bases existantes :
`timetable_base/migrations/v1_3_0` (`schema.set_server_default()`, même principe que
`relax_not_null()`). `timetable_base` passe en 1.3.0 ; `timetable_french` dépend désormais de
`timetable_preparation` et de `base_school_french`, comme prévu au plan.

**Ancres de repli.** Quand l'ordre d'origine mêle les éléments de plusieurs modules facultatifs, une
place peut désigner une liste d'ancres, la première présente l'emportant : `info={"after": [...]}`
pour un champ, `"after": [...]` / `"before": [...]` dans `ui.json` (à défaut, en fin ou en tête). Les
menus insérés par les modules désignent ainsi tous leurs prédécesseurs d'origine, du plus proche au
plus lointain : l'ordre d'origine se reconstitue quel que soit le jeu de modules. Une colonne française
d'un écran de préparation est insérée par `timetable_french`, qui dépend des deux. Un test démarre
chaque combinaison valide de modules (`test_every_valid_module_combination_starts`).

**Plus de compatibilité (audit MOD-4).** `backend.app.core.models` retrouvait, à la demande, une classe
déplacée dans un module chargé (PEP 562). Cette porte est réservée depuis le 2026-12-30 aux modèles du
socle : un modèle métier s'importe depuis son module, et demander un modèle métier à `core.models` lève
une `ImportError` qui donne le bon chemin (§ 28.S).

**Tests.** Six fichiers de tests propres à la préparation ont rejoint le module. Un fichier dont le
marqueur de niveau module `requires_modules` n'est pas satisfait n'est même pas importé (ses imports
peuvent viser les classes de ces modules). Sans les modules extraits, 245 tests passent ; avec tous,
1201.

### G. Frontend : modules miroirs (lot 6)

Un module qui a ses propres composants graphiques fournit un dossier miroir
`frontend/src/modules/<nom>/index.ts`, du même nom que son module backend, qui déclare ses panneaux
et ses widgets (voir `frontend/src/modules/registry.ts`). Vite découvre seul ces dossiers
(`import.meta.glob('./*/index.ts')`) : ajouter un module revient à ajouter son dossier. Chaque module
forme un fichier séparé, téléchargé seulement si le serveur l'annonce comme chargé.

- **Annonce par le serveur** : `GET /api/ui/modules` (route technique, hors du schéma publié) liste les
  modules chargés et leurs `frontend_depends`. Au démarrage, `App.vue` active les modules annoncés
  (`activateModules`) et signale par une notification tout dossier frontend attendu mais absent de
  l'interface compilée (`missingFrontendModules`).
- **Panneaux** : un registre unique pour le socle et les modules (§ 15.AV) ; `components/ScreenView.vue`
  (ex-`ModulePanel.vue`) rend tout panneau d'après son nom. Un module ajoute donc un type de panneau
  sans toucher `App.vue` ; un nom déjà pris (par le socle ou un autre module) est refusé.
- **Widgets** : `components/widgets/registry.ts::getWidgetForContext` cherche dans le registre des
  modules un widget qu'il ne connaît pas.
- **Couches** (`overlays`, lot 7) : composants sans propriétés, montés en permanence à la racine
  d'App.vue (ex. : la progression d'un calcul). Ils lisent l'état de leur module et l'hôte
  (`getAppHost()`).
- **Branchements** (`setup(host)`, lot 7) : appelé une fois à l'activation, avec l'hôte
  (`AppHost` : indicateur `loading`, rechargement des données, notifications), il renvoie des
  branchements (`AppHooks`, tous facultatifs) qu'App.vue appelle à des moments précis : démarrage,
  remplacement d'un RPC d'assistant, traitement lancé en arrière-plan, aide au placement, score et
  message après une modification à la main, cours déplacé, données changées ; depuis le lot 8 aussi
  rechargement des données du module, ressource modifiée, changement de feuille, impact d'une
  suppression (confirmé dans la boîte d'App.vue, puis appliqué) et options des champs horaires ; et
  le placement automatique d'une sélection de cours (`placeCourses(courseIds, { origin, softFreeze,
  silent })`, fourni par `timetable_solver` : sans `silent`, l'assistant de placement s'ouvre sur la
  sélection par `triggerAction` ; avec `silent`, le calcul part sans assistant, dans le mode
  d'exécution courant, par le même chemin que l'assistant — `rpcOverride`, sinon le RPC puis
  `backgroundJobStarted`). Sans module qui les fournit, l'application fait sans. App.vue active les modules **avant** le premier
  chargement des données, dont le score dépend. L'hôte prête aussi le cache des requêtes et la
  sélection en cours (ressource, lignes, enregistrement, feuille) ; depuis l'audit MOD-2, plus les
  établissements ni les types de période, qu'un module charge lui-même (§ 15.AV). Branchement
  `durationStep` (MOD-2) : le pas du champ générique « durée ».
- **Règle des imports** (audit MOD-2, `src/architecture.test.ts`) : le socle n'importe aucun module ; un
  module n'importe que ses dépendances (`depends` des manifestes du serveur). Voir § 15.AV.
- **Pages** (`pages`, lot 8) : panneaux qui occupent toute leur page (la grille). Leur feuille n'est pas
  un écran générique de liste et de formulaire ; App.vue recharge les données des modules quand on y
  revient.

Activer ou désactiver un module livré ne demande jamais de recompiler l'interface, compilée avec les
composants de tous les modules livrés. Un module tiers avec ses propres composants graphiques
demanderait une recompilation (hors périmètre, plan § 5.10).

Tests : `frontend/src/modules/registry.test.ts` (un panneau de module, déclaré par un faux module,
s'affiche dans l'hôte générique ; un module non annoncé n'est jamais chargé ; dossiers manquants
signalés). La comparaison à la référence normalise désormais la console du navigateur (messages
distincts, sans les traces de pile, dont les noms de fichiers changent à chaque compilation).

### H. `timetable_solver` : le calcul automatique (lot 7)

`backend/app/modules/timetable_solver/` porte tout le calcul automatique de l'emploi du temps :

- **les moteurs** (`models/`, venu de `backend/app/solver/`) : orchestration, SolverForge et son
  espace de travail Rust (`models/solverforge_engine/rust/`, dossier de compilation compris),
  Timefold (`models/timefold_engine/`, importé seulement s'il est choisi). Aucun modèle de données :
  rien n'y est importé au chargement du module, chaque fichier l'est à l'usage. Le déplacement
  touche les scripts qui en connaissent le chemin (`build_solverforge.sh`, `install.sh`, paquet
  Windows) ; le binaire WebAssembly compilé depuis le nouvel emplacement est identique, octet pour
  octet ;
- **les trois assistants** (placement des cours, attribution des salles, optimisation —
  `wizards/`) et leurs entrées de menu ;
- **les routes du calcul**, toutes sous `/api/solver`, son espace de noms — `timetable_routes.py`
  (`status`, `score`, `courses/{id}/heatmap`, `stop` : sous `/api/timetable` jusqu'au 2026-12-30,
  voir « Routes en double » au § 28.S) et `solver_routes.py` (calcul dans le navigateur) ;
- **ses points d'entrée** (`hooks.py`) : contrôle de cohérence du moteur et du mode d'exécution au
  démarrage, arrêt propre des calculs en cours à l'arrêt (appelé dans un thread) ;
- **ses réglages** (`models/config.py`), section `timetable_solver:` d'`instance.yaml` ;
- **sa partie frontend**, `frontend/src/modules/timetable_solver/`.

**Réglages d'instance d'un module** (`core/modules/instance_config.py`, plan § 5.12). Un module
décrit ses réglages par un modèle pydantic et les lit avec `module_config(nom, Modèle, legacy)`.
`Settings` garde les clés qu'il ne connaît pas (`extra="allow"`, aussi dans `server:`) : la section
du module y est relue. Priorité, de la plus forte à la plus faible : variable d'environnement
`TIMETABLE_SOLVER__<RÉGLAGE>`, variable d'environnement de l'ancien nom, section du module,
ancien nom dans `instance.yaml`, valeur par défaut. Une clé inconnue dans la section est refusée
au démarrage (`extra="forbid"`). Le socle ne connaît plus aucun réglage du calcul.

| Réglage (`timetable_solver:`) | Ancien nom, toujours lu | Défaut |
|---|---|---|
| `engine` | `SOLVER_ENGINE` | `solverforge` |
| `execution_mode` | `SOLVER_EXECUTION_MODE` | `client` |
| `time_limit_seconds`, `unimproved_time_limit_seconds` | `SOLVER_TIME_LIMIT_SECONDS`, `SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS` | 300, 10 |
| `course_placement_ceiling_seconds` | `SOLVER_COURSE_PLACEMENT_CEILING_SECONDS` | 300 |
| `optimize_max_compute_ceiling_seconds`, `optimize_default_max_compute_seconds`, `optimize_default_max_no_progress_seconds` | `SOLVER_OPTIMIZE_…` | 43200, 3600, 900 |
| `max_concurrent_solves` | `SOLVER_MAX_CONCURRENT_SOLVES` | nombre de cœurs |
| `jvm_max_heap_mb` | `SOLVER_JVM_MAX_HEAP_MB` | 2048 |
| `shutdown_timeout_seconds` | `server.shutdown_solver_timeout_seconds` | 60 |

**Partie frontend.** Le module frontend contient la couche de progression
(`SolverProgressOverlay.vue`), le suivi d'une résolution serveur (sondage de `/status`), le calcul
dans le navigateur (`useClientSolve.ts`, `workers/`, binaire `wasm-solver/pkg/`), l'aide au
placement et le score du mode client (`useLocalHeatmap.ts`, § 26.I), le score et les alertes après
une modification à la main (`scoreDetail.ts`, `scoreComparison.ts`), et ses appels à l'API
(`api.ts`). Il se branche sur l'application par les
deux points d'extension ajoutés au registre (§ 28.G) : une couche (`overlays`) et des
branchements (`setup`, voir `solver.ts`). App.vue n'en connaît plus rien ; la grille non plus,
qui reçoit seulement une fonction d'aide au placement et l'indication qu'un score existe.

**Sans le module**, on place les cours à la main : aucun menu de calcul, aucune requête vers les
routes du calcul, pas de score ni d'interrupteur « Placement assisté » sur la grille (vérifié
dans le navigateur, avec une copie de base). Avec le module, rien ne change (comparaison à la
référence, captures d'écran comprises).

`timetable_base` est passé en 1.4.0 (extraction). Tests : `test_solver.py`,
`test_rules_enforced_by_both_engines.py` et `test_solver_config.py` (réglages : anciens noms,
priorités, clé inconnue ; cohérence au démarrage) sont dans le module ; les tests des routes du
calcul restés ailleurs portent le marqueur `requires_modules("timetable_solver")` et n'importent
le code du module qu'à l'intérieur des tests (importer son paquet chargerait ses assistants même
sans lui). `pytest.ini` ne parcourt ni le code Rust ni les scripts manuels du hook Java
(`norecursedirs`).

### I. Paramètres système déclarés par les modules (fin du lot 4)

`SystemSetting` (`models/system_setting.py`) reste un objet du socle — sa table, son écran, la lecture
et l'écriture d'une valeur, le refus d'une clé que personne n'a déclarée (`@constrains`) — mais ne
connaît plus aucune clé métier. Chaque module déclare les siennes :

```python
declare_setting("SIECLE_GROUP_EXPORT_SEQ", "Dernier envoi SIECLE des élèves et groupes", read_only=True, after=["SCHOOL_YEAR"], section="import_export")
```

- **le bloc** (`modules/timetable_base/models/system_settings.py`) : grille horaire, nommage des
  parties de classe et des groupes, année scolaire, avec leurs contrôles (jour de la semaine, année,
  récréations, changement du pas horaire et ses effets sur les cours placés, suppression interdite,
  invalidation du cache de la grille) — par extension de `SystemSetting` ;
- **`timetable_preparation`** : la mutualisation de l'effectif réduit ;
- **`base_school_french`** : le compteur d'envois SIECLE et ses méthodes.

Ce qui est publié est calculé à partir des déclarations, dans l'ordre que fixent leurs places (même
mécanisme que les champs, `ordered_names`) : la liste des clés et leurs libellés, `requiredExpr` et
`readOnlyExpr`. La colonne `key` devient un simple texte en base (même longueur, `VARCHAR(49)`) ; le
schéma la publie toujours comme l'énumération `SystemSettingKey` des clés déclarées
(`info={"python_type": …}`, lu par `generic.py`). Une valeur d'un module retiré reste en base.
**Type de saisie déclaré** (`declare_setting(..., value_type="boolean" | "number" | "select" |
"time" | "json", options=[{value, label}], min=, max=, unit=)`, « text » par défaut). Le socle
contrôle la valeur à l'écriture (`_validate_value_for_key` de base : `true` / `false`, entier
positif dans ses bornes, heure de la journée en minutes après minuit, texte JSON, valeur parmi les
options ; une valeur vide reste l'affaire de `required`). Un module ajoute donc un paramètre sans
toucher le frontend.

**Page de réglages** (2026-12-28, [archive/proposition_parametres_systeme.md](../archive/proposition_parametres_systeme.md),
proposition E). L'écran **Paramètres › Réglages** (`system_settings_setting`, identifiant gardé :
l'encart du solveur et l'assistant IA y renvoient) n'est plus une liste de la table, mais une fiche :

- **Rubriques déclarées** : `declare_setting_section(id, libellé, sequence=)` — chaque module déclare
  les siennes, rangées par `sequence` (année scolaire 10, grille horaire 20, nommage des parties de
  classe 30 et des groupes 40, demi-pension et sites 50, pré-rentrée 60, import et export 80,
  assistant IA 90, administration 100). `declare_setting(..., section=, help=, default=,
  placeholder=)` range le paramètre, lui donne son aide et sa valeur par défaut (texte stocké, lue
  quand la ligne manque). Le libellé redevient court : le préfixe « [Grille horaire] : » est la
  rubrique. `display_name` d'une ligne reste « Rubrique : libellé ».
- **Ressource virtuelle** `system_settings_form` (`SystemSettingsForm`, `TransientModel`, même
  fichier) : un enregistrement unique (`id` 1) dont chaque paramètre déclaré est un champ. Ses
  `_fields` et `_field_info` sont recalculés à chaque déclaration (les modules déclarent à l'import,
  avant la construction du schéma) : libellé, aide, type (`clock_time` pour une heure, résumé pour un
  JSON, widget `secret` pour un secret), `unitLabel`, `min`/`max`, obligatoire, lecture seule, et
  `formGroup` (libellé de la rubrique, traduit comme tout texte affiché, `DISPLAY_KEYS`). Chaque
  champ est inscrit au nom du module qui le déclare (`_FIELD_OWNERS`) : un module désactivé dans une
  base n'y publie ni n'écrit ses paramètres (`activation.py`), sans code propre.
- **Lecture** : valeurs de la table, typées (booléen, entier, objet JSON), ou valeur par défaut ;
  secrets masqués (`_api_masked_values`, comme la table). **Écriture** : seuls les paramètres
  modifiés, chacun par `SystemSetting.update` (ou `create` si la ligne manque) avec les contrôles des
  modules, dans la transaction de la requête — une erreur n'en enregistre aucun. Le message d'erreur
  nomme le paramètre par son libellé, pas par sa clé. Un paramètre en lecture seule, ou JSON, n'est
  jamais écrit par ce chemin. Droits : ceux de `system_settings` s'appliquent à chaque écriture ;
  le Gestionnaire lit la page, sans écrire (`core/security.json`).
- **Écran** : panneau générique `SingleRecordForm.vue` (`resourceKey`, `recordId`, `invalidates`) —
  la fiche d'un enregistrement unique, sans liste. Sans `formConfig.fields`, la disposition se déduit
  des `formGroup` des champs (un groupe titré par rubrique). Après enregistrement, `resource:mutated`
  part pour la ressource et pour celles d'`invalidates` (`system_settings`, que relisent la grille
  horaire et l'assistant). Options génériques de `GenericForm` employées ici :
  `formConfig.outline` (sommaire des groupes titrés du premier niveau, défilement jusqu'au groupe,
  nombre de champs modifiés) et `formConfig.showModifiedBadges` (badge « Modifié » d'une fiche
  ordinaire). Leur référence est l'état enregistré de la fiche (`pristineValues`) :
  `initialModelValue`, qui sert à l'édition groupée, suit la saisie dans une fiche reliée par
  `v-model`. `JsonSummaryField` accepte un `unitLabel` (« 20 séquences »), `ClockTimeField` prend le
  cadre des champs dans une fiche, l'API frontend gagne `fetchGenericItem`, et la route de mise à
  jour ne recharge (`db.refresh`) qu'un objet réellement en base.
- **Supprimé** : le widget `SystemSettingValueField.vue`, qui choisissait la saisie ligne par ligne
  dans une liste, et la liste brute elle-même. La partie secrète est devenue le widget générique
  `secret` (`SecretField.vue`).

Tests : `backend/tests/test_settings_form.py`, `test_secret_settings.py`, `timetable_base/tests/test_half_board.py`
(types publiés) ; `GenericForm.outline.test.ts`, `SingleRecordForm.test.ts`, `SecretField.test.ts`.

**Paramètres secrets** (`declare_setting(..., secret=True)`, ex. une clé d'API) : la valeur ne quitte
jamais le serveur en clair. Aucune clé livrée ne l'utilise encore ; le premier usage prévu est la clé
d'accès au LLM ([archive/reflexion_integration_llm.md](../archive/reflexion_integration_llm.md) § 5).

- **Lecture** : l'API générique renvoie un masque (`mask_secret_value` : vide si aucune valeur,
  `••••` et les 4 derniers caractères à partir de 16 caractères, `••••••••` en deçà). Le
  mécanisme est générique : `sqla_to_dict` applique le `_api_masked_values()` de tout objet qui en
  déclare un, et `make_update_endpoint` retire d'une écriture un champ renvoyé égal à son masque
  (le client n'a jamais eu la vraie valeur : « inchangé »), avant que le modèle et ses extensions ne
  le voient. Une valeur vide efface le secret.
- **Filtre** : un filtre sur `value` ne trouve jamais une ligne secrète
  (`SystemSetting._apply_domain`), sans quoi on pourrait deviner la valeur par essais successifs.
- **Clé** : celle d'un paramètre secret ne peut pas être changée (la valeur deviendrait lisible sous
  une autre clé).
- **Code serveur** : `get_system_setting_value` lit la valeur en clair.
- **Écran** : un paramètre secret est publié dans la page de réglages avec le widget `secret`
  (`SecretField.vue`) : saisie masquée, vide, avec le masque enregistré en indication, un œil pour
  relire la saisie en cours et un bouton « Effacer ».
- **Droits** : rien de propre aux secrets. Comme tout objet du socle, `system_settings` n'est
  modifiable que par le groupe Admin ; Consultation lit, et ne voit donc que le masque.

Tests : `backend/tests/test_secret_settings.py`.

### J. Lot 8 : un socle sans métier, puis `base_school` et `timetable_base`

Avant de séparer `base_school` et `timetable_base`, le socle cesse de connaître le métier :

- **valeurs magiques des domaines de droits** : `core/access_control.py` ne connaît plus que
  `user.id` et `user.group_ids` ; `register_magic_value()` permet à un module d'ajouter les siennes.
  Le bloc déclare `user.teacher.id`, `user.student.id`, `user.non_teaching_staff.id`,
  `user.parent.id` (`modules/base_school/models/user_accounts.py`) ;
- **comptes et personnes** : les relations `User.teacher` / `non_teaching_staff` / `student` /
  `parent` sont ajoutées par extension depuis le même fichier, et `HasUserAccount` trouve les
  modèles-personnes parmi ses propres sous-classes au lieu d'une liste écrite en dur ;
- **exceptions métier** : `core/error_handlers.py` ne connaît plus `CompositionError` ; depuis
  l'enveloppe d'erreur unique (SEP-6, § 18.J), une exception de module hérite d'`AppError` et son
  module déclare son code (`declare_error_code`) — la liste `HTTP_EXCEPTIONS` d'un paquet de module a
  disparu ;
- **données initiales** : le contenu de base d'une base neuve (réglages, grille, modalité « CG »,
  pondérations) est passé de `core/init_db.py` au `post_install` du bloc
  (`modules/timetable_base/hooks.py`) ; `init_db.py` ne fait plus que créer le schéma, installer les
  modules et poser les droits.

`backend/tests/test_architecture.py` fige les règles de dépendance, en analysant le code (imports
placés dans des fonctions compris) : le socle n'importe aucun module ni aucun modèle métier (sauf le
jeu de démonstration, script hors ligne, justifié par écrit) ; le code du bloc n'importe aucun module
extrait, ni le code des moteurs (réservé à `timetable_solver`) ; un module n'importe que lui-même et
ses dépendances.

**La séparation (lot 8).** Le bloc est scindé en deux modules, et chaque fichier a rejoint le sien :

| Module | Contenu | Dépend de |
|---|---|---|
| `base_school` (« Établissement ») | Établissements, disciplines, matières et familles, enseignants, personnels, élèves et responsables, classes, partitions, parties de classe (et leurs liens) et groupes, MEF, services, périodes, vacances, nomenclatures générales ; personnes rattachées aux comptes (`user_accounts.py`) ; année scolaire et nommage des parties de classe et des groupes (`settings.py`) | — |
| `timetable_base` (« Emploi du temps ») | Cours, créneaux et grille horaire (et son assistant, `wizards/grid_settings.py`), salles et sites, matériels, alternances, calendrier des semaines, modalités, vœux, contraintes, composition des cours, placement à la main (méthodes de `Course`, `models/course_placement_actions.py`, et emploi du temps effectif d'un élève, `Student.timetable` — appelées par `/call/`, le module n'a plus de route propre depuis le 2026-12-30), rapports « emploi du temps » et « liste des cours » (`reports/`, gabarits compris) | `base_school` |

`backend/app/core/models/` ne garde que le socle (`base.py`, comptes, droits, filtres, paramètres système) ;
`backend/app/core/reports/` ne garde que le moteur et la mise en page commune (`layout.html`, `base.css`).
`base_school_french` dépend désormais du seul `base_school`, comme prévu au plan.

**Ce que `timetable_base` ajoute aux objets de `base_school`** (extensions, `timetable_base/models/`) :
les cours de l'enseignant, de la classe, du groupe, de la matière, de la famille et du personnel ; la
matière et la salle préférées de l'enseignant, la salle préférée de la classe ; leurs limites horaires
(champs tirés de `ResourceConstraint`) ; le poids pédagogique de la matière et les limites de
l'établissement ; l'action « Imprimer l'emploi du temps » ; le refus de supprimer une partie de classe
utilisée par un cours et l'exclusion de son nettoyage automatique (`ClassPart._is_in_use`, point
d'extension de `base_school`).

**Place « avant ».** Le premier champ d'un genre (ex. : `course_ids`, première liste de l'enseignant)
n'a aucun champ derrière lequel se placer : une extension peut désormais déclarer
`info={"before": "<champ>"}` à la place de `after` (`core/modules/extension.py::field_place`).

**Écart au plan.** `ClassPartLink` (liens entre parties de classe) reste dans `base_school` : chaque
partie de classe le crée à sa création, et les groupes s'en servent ; le plan le plaçait dans
`timetable_base`.

**Paramètres et données initiales.** `base_school` déclare l'année scolaire et le nommage, placés
derrière les paramètres de la grille (ancre de repli) : la liste reste dans l'ordre d'avant. Les
valeurs d'une base neuve sont posées par `base_school/hooks.py::seed_school_settings`, appelé par le
`post_install` de `timetable_base` à leur place d'avant (mêmes identifiants), ou par celui de
`base_school` quand `timetable_base` n'est pas chargé.

**Bases existantes.** `timetable_base` passe en 1.5.0 et `base_school` est inscrit sans installation
(module extrait). Le script `timetable_base/migrations/v1_5_0` donne à `subjects.pedagogic_weight`,
obligatoire, une valeur par défaut en base (même principe qu'en 1.3.0).

**Menus.** `base_school` crée la rubrique « Établissement » (`school_root` : classes, groupes,
enseignants, personnels, matières, MEF, élèves) et « Paramètres » (comptes, paramètres système,
établissements, disciplines, périodes, référentiels généraux). `timetable_base` crée « Emploi du
temps » et y **déplace** classes, groupes, enseignants, personnels et matières (`move`), en leur
ajoutant les onglets « Vœux et contraintes », ainsi que la grille horaire et trois référentiels dans
« Paramètres ». `timetable_preparation` crée « Pré-rentrée » et y déplace MEF et élèves ;
`base_school_french` met ses imports dans « Établissement », d'où `timetable_french` les ramène dans
« Pré-rentrée ». Avec tous les modules, « Établissement » est vide, donc masqué : le menu est identique à
celui d'avant (comparaison à la référence). Avec `base_school` seul : « Établissement » et
« Paramètres ».

**Interface : module frontend `timetable_base`** (`frontend/src/modules/timetable_base/`). La grille
d'emploi du temps et la saisie des vœux ont quitté `App.vue` (environ 440 lignes) : panneaux
`TimetableGrid` et `PreferenceGrid` (mêmes noms dans `ui.json`, rendus par `ModulePanel`, devenu
`ScreenView` avec le registre unique des panneaux, § 15.AV), Fiche T en
couche (`overlays`), état et placement à la main dans `timetable.ts` (cours, créneaux, ressources,
filtres, sélection, score, déplacer, retirer, verrouiller, réinitialiser), listes propres à la grille
chargées pendant son affichage (`useTimetableLists.ts`), composants dans `components/`. `App.vue` ne
connaît plus l'emploi du temps : il appelle les branchements du module (rechargement, ressource
modifiée, changement de feuille, impact d'une suppression, options des champs horaires) et lui prête,
par l'hôte, son cache de requêtes, les établissements et types de période (depuis l'audit MOD-2, le
module les charge lui-même, § 15.AV), et la sélection en cours dans les écrans génériques. Sans le module (`base_school` seul), rien de l'emploi du temps n'est
téléchargé ni appelé. La page d'accueil est la première feuille du menu ; l'assistant de grille horaire
n'est lancé d'office que si son menu existe (depuis l'audit MOD-2, déclaré dans `ui.json` :
`action.autoOpenWhenEmpty`, § 15.AV).

**Tests.** La suite se lance avec `base_school` seul (252 tests), avec `base_school` et
`timetable_base`, puis avec tous les modules. Les données de départ des tests qui ne dépendent pas de
l'emploi du temps ne posent le pas horaire que si `timetable_base` est chargé
(`db_test_utils.seed_standard_timeslot_duration`) ; les tests qui prennent les cours pour exemple sont
marqués `requires_modules("timetable_base")`. Le test des combinaisons de modules vérifie aussi les
rubriques du menu, `base_school` seul compris.

### K. Relecture du mécanisme (17 décembre 2026)

Une relecture indépendante a trouvé, et ces défauts ont été corrigés avec un test chacun :

- **blocage du serveur si une mise à niveau échoue** : le verrou des états de base n'était pas
  réentrant, or la restauration qui suit un échec reprend ce verrou (`forget`). Verrou réentrant ;
  test par le chemin du serveur (`ensure_database_ready`) ;
- la **sauvegarde** d'une base était supprimée même si sa restauration échouait : elle est désormais
  conservée (et signalée dans les journaux) ;
- avec `auto_upgrade: false`, l'état « à mettre à niveau » restait mémorisé après un `sync` lancé dans
  un autre processus : il n'est plus mémorisé ;
- une **base neuve dont l'installation échoue** voit son schéma retiré, au lieu de passer ensuite
  pour une base d'avant les modules sans ses données initiales ;
- `remove`/`move` sur plusieurs cibles (`"multiple": true`) visaient les mauvais éléments après la
  première suppression : les cibles sont traitées de la dernière à la première ;
- `ensure-config` corrompait une liste `modules` écrite en ligne (`[a, b]`) ou non indentée ;
- `rebuild_sqlite_table` faisait réécrire par SQLite les clés étrangères des autres tables vers la
  table temporaire : ordre sûr (nouvelle table, copie, suppression, renommage) ;
- règle 5 étendue aux attributs ordinaires (une méthode ne peut pas remplacer une colonne) ; une
  place `after` doit désigner un champ du même genre (colonne, champ calculé, liste).

`core/time_utils.py` (pas horaire, jours de la semaine) a rejoint le bloc
(`modules/timetable_base/models/time_utils.py`) : aucun fichier du socle ne s'en servait.

### L. Traductions (lot 9, puis catalogues séparés)

**Principe.** Le texte **français sert de clé** : tant qu'une langue n'est pas choisie, rien ne
change. Les traductions sont dans des fichiers `.po` (format gettext, ouverts par Poedit ou Weblate),
**un par module, là où il se trouve**, et **séparés entre serveur et interface** (chantier
[archive/plan_traductions.md](../archive/plan_traductions.md)) :

| Côté | Fichiers | Relevé par | Utilisé par |
|---|---|---|---|
| Serveur, socle | `backend/app/core/i18n/<langue>.po` | Babel | `core/i18n` |
| Serveur, module | `backend/app/modules/<module>/i18n/<langue>.po` | Babel + nos extracteurs | `core/i18n` |
| Interface, commun | `frontend/src/i18n/<langue>.po` | `vue-gettext-extract` | vue3-gettext |
| Interface, module | `frontend/src/modules/<module>/i18n/<langue>.po` | `vue-gettext-extract` | vue3-gettext, chargé à l'activation du module |

Le serveur ne contient, ne relève ni ne sert aucun texte de l'interface : il ne lui fournit que la
**langue** de l'utilisateur. Un texte présent des deux côtés (« Enregistrer ») est traduit dans chacun.
Chaque côté utilise l'outil gettext standard de son écosystème : **Babel** (serveur) et
**vue3-gettext** (interface). Langues proposées : `core/i18n::LANGUAGES` (français, anglais).

**Langue de chaque requête.** `User.language` (colonne du socle, vide = langue de l'instance,
`language:` d'`instance.yaml`, `fr` par défaut). Elle est `private` : l'API générique ne la lit ni ne
l'écrit ; l'utilisateur la choisit depuis le menu de son compte (`PUT /api/ui/preferences`, limitée à
ce champ de son propre compte, même contournement étroit du moteur de droits que le changement de
mot de passe). `LanguageMiddleware` ouvre la langue de la requête d'après le navigateur
(`Accept-Language`) ; `current_db_user` la remplace par celle du compte. Le code métier n'a rien à
transmettre : `_()` la lit (objet mutable dans un `ContextVar`, que les dépendances synchrones,
exécutées dans un fil de travail, peuvent modifier). La colonne est ajoutée aux bases existantes par
la montée de `base_school` en 1.1.0.

**Écrire un texte traduisible.**

| Où | Comment | Pourquoi |
|---|---|---|
| Serveur, code exécuté pendant une requête | `_("Droit « {operation} » refusé sur {tablename}.", operation=…, tablename=…)` | Traduit tout de suite, dans la langue de l'utilisateur. Jamais de f-string (un texte complété ne se traduit plus) |
| Serveur, texte évalué au chargement (libellés `info={"label": …}`, `__actions__`, `declare_setting`, constantes) | `N_("Libellé")` | Évalué une fois, au démarrage, sans utilisateur : marqué pour le relevé, traduit à l'affichage (`_lt` chez Odoo, `gettext_lazy` chez Django) |
| Serveur, message fixe d'exception | `raise ValueError(_("Texte."))` | |
| Serveur, pluriel | `ngettext("{count} cours", "{count} cours", n, count=n)` | Forme choisie selon la règle de la langue (en-tête du `.po`) ; sans traduction, règle du français (0 et 1 au singulier) |
| Serveur, même texte et deux sens | `pgettext("menu", "Ouvrir")` | Le contexte distingue les traductions |
| Gabarits de rapports | `{{ _("Aucun cours à afficher.") }}`, `{{ ngettext(…) }}` | Fonctions globales de Jinja |
| `ui.json`, `data/*.json`, `__manifest__.py` | Rien à écrire | Nos extracteurs relèvent les valeurs des clés d'affichage |
| Interface, gabarit | `{{ $gettext('Supprimer « %{name} » ?', { name }) }}` | Paramètres `%{nom}` ; TypeScript vérifie que chacun est fourni |
| Interface, script | `import { $gettext } from '…/i18n'` | Mêmes fonctions, utilisables aussi hors composant |
| Interface, pluriel et contexte | `$ngettext('%{n} élément', '%{n} éléments', n, { n })`, `$pgettext('menu', 'Ouvrir')` | |
| Heures, durées, dates, nombres | `formatTime`, `formatDuration`, `formatDate`, `formatDateTime`, `formatNumber` (`frontend/src/utils/format.ts`) ; `format_time`… (`core/i18n`) | Jamais de format écrit à la main, voir plus bas |

Le premier argument d'une fonction de traduction est **toujours un texte littéral** : ni variable, ni
concaténation (`$gettext('a' + 'b')` serait relevé « a »). Côté interface, un appel placé dans un
gabarit de chaîne lui-même imbriqué dans un autre (`` `${a ? `${b}` : c} ${$gettext('…')}` ``)
échappe à `vue-gettext-extract` : le texte passe en obsolète au relevé suivant. Sortir l'appel dans
une variable ; le test `src/i18n/catalogs.test.ts` signale le cas.

**Traduction à la sortie.** Les structures assemblées une fois restent en français et ne sont jamais
modifiées : menus (`/api/ui/menus`), actions (`/api/generic/<ressource>/actions`) et schéma sont
traduits pour chaque requête (`translate_tree`, une copie par langue pour le schéma). Le schéma
traduit est servi par `GET /api/ui/schema` (authentifié) ; le schéma public `/api/openapi.json` reste
en français. Les **valeurs livrées** par les données des modules (`data/*.json` : « Demi-pensionnaire »,
modalités…) sont traduites à l'affichage tant que l'établissement ne les a pas modifiées
(`translate_delivered_values`, dans `sqla_to_dict`). Les **rapports** sortent dans la langue de celui
qui imprime (textes, jours, date d'édition). Un message d'erreur non marqué est encore traduit à la
sortie s'il figure tel quel au catalogue (`translate_detail`).

**Interface.** `main.ts` installe vue3-gettext (`createGettext`, `i18n.ts`) et attend `initI18n()`
avant le montage : connecté, la langue effective du compte (`GET /api/ui/preferences`) ; avant la
connexion, celle que le serveur déduit du navigateur (`GET /api/ui/language`, publique : l'écran de
connexion en a besoin, aucune donnée de base). Les `.po` de l'interface sont **compilés avec elle**
par un greffon Vite (`frontend/vite-plugin-po.ts`), aux règles de `vue-gettext-compile` (entrées
`fuzzy`, obsolètes et non traduites écartées ; un test vérifie l'égalité avec la commande) : un
fichier par langue et par module, que le navigateur ne télécharge que pour la langue de
l'utilisateur, et pour un module seulement s'il est activé (`modules/registry.ts::activateModules`
appelle `loadModuleCatalog`). En français, rien n'est téléchargé. Le greffon évite des fichiers JSON
intermédiaires à produire avant chaque compilation : ni `install.sh` ni le paquet Windows n'ont
besoin des outils gettext. Changer de langue enregistre le choix puis recharge la page.

**Heures, durées, dates et nombres.** Une seule fonction par type de format et par côté, dans la
langue de l'utilisateur. Le **français** garde exactement ses conventions (« 08h30 », « 8h30 » dans
les en-têtes de la grille, « 1h30 », « 2h00 » sur les cartes de cours, « 17/12/2026 à 15h47 », nombres
bruts), écrites explicitement : les formats standard du français donneraient « 08:30 ». Les **autres
langues** prennent les formats standard (`Intl` dans le navigateur, Babel et ses données CLDR sur le
serveur ; anglais britannique : « 08:30 », « 17/12/2026, 15:47 », « 1,234.5 »). Les **durées** n'ont
pas de format standard compact : un modèle traduisible (`%{h}h%{m}` côté interface, `{h}h{m}` côté
serveur ; en anglais, même forme qu'en français, « 1h30 », choix de l'utilisateur). Ne changent **jamais** de format : les échanges (dates ISO, minutes
depuis minuit, valeur des `<input type="time">`), les fichiers administratifs (STS-web, SIECLE), les
noms de fichiers, et les textes **enregistrés en base** (nom d'une répartition :
`time_utils.minutes_to_hours`). Limite connue : les champs natifs du navigateur (date, nombre)
suivent la langue du navigateur, pas celle de l'application.

**Mettre à jour les catalogues.**

```bash
python -m backend.app.core.i18n extract   # serveur : relevé par Babel, fusion des .po (traductions gardées)
python -m backend.app.core.i18n stats     # serveur : traduits / total, par fichier
cd frontend && npm run i18n:extract       # interface : relevé par vue-gettext-extract, un catalogue par module
```

- **Serveur** (`core/i18n/extract.py`) : Babel relève le Python (`_`, `gettext`, `N_`, `ngettext`,
  `pgettext`, `npgettext`), les gabarits (`jinja2.ext:babel_extract`) et, par nos extracteurs branchés
  sur Babel (`core/i18n/extractors.py`, comme Odoo branche son extracteur de vues XML), `ui.json`,
  `data/*.json` et `__manifest__.py` (dictionnaire lu par `ast.literal_eval`, donc sans `N_()`). Un
  texte du socle n'est écrit que dans le `.po` du socle ; un texte présent dans plusieurs modules, dans
  chacun ; un texte qui change de fichier garde sa traduction. La fusion est celle de Babel
  (`Catalog.update`) : un texte légèrement modifié garde sa traduction, marquée `fuzzy` (« à relire »,
  non utilisée tant qu'un traducteur ne l'a pas validée).
- **Interface** (`frontend/scripts/i18n-extract.mjs`) : lance `vue-gettext-extract` une fois par
  catalogue, avec sa propre configuration. Il exige **GNU gettext** (`msgmerge` ; `apt install
  gettext`), sur les seuls postes qui relèvent les textes. Le script crée lui-même un `.po` absent
  (laissé à `msginit`, l'outil recopierait chaque texte français comme traduction anglaise).
- **Défaut connu du relevé de vue3-gettext** : il n'analyse pas vraiment la syntaxe et ne reconnaît une
  chaîne qu'après `(` ou `,`. Une virgule suivie d'un guillemet dans une autre chaîne ou un commentaire
  (`"a,"`), ou un appel placé dans un gabarit littéral juste après une virgule
  (`` notify('error', `🚨 ${$gettext('…')}`) ``), lui fait sauter des textes **sans prévenir**. Le test
  `frontend/src/i18n/catalogs.test.ts` le rattrape : il relève les textes avec un vrai analyseur
  (compilateurs de Vue et de TypeScript) et exige que chacun figure dans le `.po` de son catalogue.
- **Textes non traduits** (audit SEP-6, 2026-12-30) : `backend/tests/test_untranslated_texts.py`
  parcourt l'arbre syntaxique de chaque fichier Python du socle et des modules et refuse une chaîne
  française écrite telle quelle (1) comme valeur d'une clé d'interface — `label`, `title`,
  `submitLabel`, `help`, `message` —, y compris en argument d'une fonction du même fichier dont le
  paramètre porte ce nom (`sts_audit._anomalie(…, message, …)`), (2) dans une fonction qui produit
  un champ `*_html`, (3) dans un fragment HTML porteur de texte, constante de module comprise.
  Exceptions déclarées dans le test : données de démonstration, lignes de commande, manifestes
  (relevés par `extract_manifest`), et une liste `ALLOWED` motivée. `submitLabel` (bouton d'une étape
  d'assistant) et `selectionLabel` (compteur de `GenericPivot`) ont rejoint `DISPLAY_KEYS` :
  `N_("Suivant")` était relevé mais jamais traduit à la sortie.
- **Tests de catalogues à jour**, des deux côtés (`test_i18n.py::TestExtraction::test_catalogs_are_up_to_date`,
  `catalogs.test.ts`) : un texte ajouté au code sans relevé fait échouer les tests ; le message dit
  quelle commande lancer.

**Isofonctionnalité.** En français, tout est identique à la référence : textes et formats inchangés,
routes nouvelles hors du schéma publié, colonne `users.language` invisible (seul écart : le schéma de
la base, accepté). Les pluriels convertis gardent en français les deux formes du texte d'origine
(« séance(s) ») : choix confirmé par l'utilisateur (18 décembre 2026) ; seules les autres langues
accordent. Un nouveau pluriel peut, lui, écrire ses deux vraies formes françaises.

**Tests.** `backend/tests/test_i18n.py` : catalogues (lecture et écriture par Babel, échappements,
`fuzzy`), fusion (texte modifié, texte qui change de catalogue), relevé (toutes les sources,
répartition par module, catalogues à jour), choix de la langue (navigateur, compte, instance), `_()`,
pluriels et contextes, formats dans les deux langues, traduction des arbres, messages d'erreur, valeurs
livrées, routes, et le critère du lot 9 : deux utilisateurs d'une même base voient l'un le français,
l'autre l'anglais, écrans et rapports compris. Interface : `i18n.test.ts` (traduction, paramètres,
pluriels, contextes, chargement du catalogue d'un module, rien en français), `utils/format.test.ts`,
`i18n/catalogs.test.ts`.

**Pas encore fait** : les textes français *enregistrés en base* (nom d'un cours composé,
« Composé : … ») restent dans la langue de celui qui les a créés ; les traductions anglaises, produites
automatiquement, attendent une relecture humaine.

### M. Activation des modules base par base (lot 10)

Les modules restent des **modules d'instance** (choix B du plan, § 4) : mêmes classes et mêmes tables
dans toutes les bases. Une base peut en revanche **désactiver** un module chargé ; il y est alors
*masqué*, jamais désinstallé. Tout est dans `core/modules/activation.py`.

**État.** Colonne `ir_modules.active` (vraie par défaut, ajoutée aux bases existantes par la montée de
`base_school` en 1.2.0). `inactive_modules(db)` la lit **une fois par session** (une requête) et la
garde dans `db.info` : le réglage vaut dès la requête suivante, sans redémarrage ni cache à vider
entre processus. Seuls comptent les modules chargés par l'instance.

**Ce que retire un module inactif, et où :**

| Quoi | Où | Comment |
|---|---|---|
| Menus, écrans, champs ajoutés aux écrans des autres | `ui.py::assembled_ui(inactive)` | Arbre assemblé sans les opérations du module, mémorisé par ensemble de modules inactifs |
| Champs dans les écrans construits à partir du modèle | `GET /api/ui/schema` → `filter_openapi()` | Retire ses ressources (routes et schémas), les champs qu'il ajoute (`_FIELD_OWNERS`, noms publiés), ses clés de paramètres système ; une copie par ensemble, puis une traduction par langue. `/api/openapi.json` reste celui de l'instance |
| Droits | `security.py::compute_rights(inactive=…)`, appelé par `sync_rights` | Ni droits par défaut sur ses objets, ni règles de son `security.json` ; un `override` qu'il posait disparaît et la règle d'origine revient. Ses groupes restent, avec leurs membres |
| API | `resource_guard` (chaque route générique), `module_guard` (chaque route de `routes.py`) | 403 « Le module … n'est pas activé dans cette base » |
| Écritures | `generic.py`, création et modification | Un champ d'un module inactif est ignoré : il garde sa valeur (un formulaire renvoie l'enregistrement complet) |
| Méthodes appelables (`/call/…`) | `_check_rpc_access` | Refus si la méthode n'existe que par une couche du module |
| Actions | `GET …/actions` | `__actions__` relu dans la chaîne des classes sans les couches du module (`active_attribute`), puis sans les actions qui ouvrent l'un de ses rapports ou assistants |
| Rapports | `reports/__init__.py::available_reports(inactive)`, `render_html` | Registre, `HIDE`, `VALUE_EXTENDERS` et couches de gabarits sans le module ; un rapport à lui répond 403 |
| Interface | `GET /api/ui/modules` | Ne l'annonce pas : ses composants ne sont pas chargés |

**Règles** (`check_change`) : un module dont dépend un module actif ne se désactive pas ; un module ne
s'active pas tant qu'un module dont il dépend est inactif. `set_module_active()` écrit l'état puis
resynchronise les droits, dans la transaction de l'appelant.

**Console** (`api/instance_endpoints.py`, `pages/AdminConsole.vue`) :
`GET /api/instance/admin/databases/{slug}/modules` et `PUT …/modules/{nom}` (`{"active": bool}`),
pour un super-administrateur ou un administrateur de la base (`require_admin_of`). La base est
d'abord mise à niveau si besoin (`ensure_database_ready`). Un refus des règles répond 409 avec le
message. Dans la console, un interrupteur par module, appliqué aussitôt.

**Règles d'un module inactif sur les modèles partagés** (audit d'architecture du 2026-12-29, MOD-1).
Un module inactif n'applique plus ses règles dans la base qui l'a désactivé — avant, désactiver
`base_school_french` y interdisait encore de créer un établissement sans code UAI, un champ pourtant
retiré des écrans :
- **contrôles `@constrains`** : `CRUDMixin._run_constraints` cherche chaque méthode couche par couche
  dans la chaîne des classes (`base.py::_active_constraint_methods`) et saute une couche dont le
  module est inactif (`activation.class_module`) ; la définition du dessous, s'il y en a une, reprend
  sa place — comme `active_attribute` pour `__actions__`. Seules les fonctions sont examinées
  (jamais une propriété ou une relation, qu'un `getattr` évaluait) ;
- **surcharges d'écriture** : `create`, `update`, `delete`, `copy`, `default_get` et
  `delete_confirmations` d'une extension (`ModelExtension`) sont enveloppées à l'application de
  l'extension (`extension.py::_gate_by_activation`) : si le module est inactif dans la base de la
  session reçue (`db`), l'appel passe directement à `super(couche, …)`, comme si le module n'était
  pas là (ex. la protection STS-web des modalités, `RefCityFrench.create` qui place une ville en
  France). L'état est lu une fois par session (`inactive_modules`), comme ailleurs.

**Limite qui reste** (plan, § 4) : les autres méthodes qu'un module ajoute ou surcharge sur un modèle
*partagé* (un calcul appelé par un autre module, une propriété) restent celles du module chargé ; de
même, les valeurs de paramètres système d'un module inactif restent listées dans l'écran des
paramètres. Des règles incompatibles entre deux clients demandent deux instances. Tests :
`test_modules_activation.py::TestInactiveModuleRules` (contrôles appliqués module actif, ignorés
module inactif pour l'établissement, la matière, le MEF ; contrôles du socle maintenus ; surcharges
`create`/`default_get`/`delete` rendues à `super()`).

**Isofonctionnalité.** Avec tous les modules actifs, rien ne change : chaque filtre a un chemin direct
quand l'ensemble des modules inactifs est vide (schéma, actions, rapports), et l'arbre des menus est
assemblé exactement comme avant.

**Tests** (`backend/tests/test_modules_activation.py`) : règles de dépendance, lecture une fois par
session, droits retirés puis rendus à l'identique, assemblage des menus sans chaque module (et sans
tous ceux qui en dépendent), schéma filtré sans toucher à celui de l'instance, écritures, actions,
rapports, et un parcours complet par l'API (module désactivé, route refusée, champ masqué qui garde
sa valeur, retour sans perte).

### N. Purge d'un module retiré (`core/modules/purge.py`)

Retirer un module de la liste `modules` d'`instance.yaml` ne supprime rien (§ C) : il revient sans
perte. La **purge** efface d'une base ce qu'il y avait apporté ; elle est explicite, base par base :

```bash
python -m backend.app.core.modules purge timetable_french --db college-x         # compte rendu seulement
python -m backend.app.core.modules purge timetable_french --db college-x --yes   # purge
```

**Conditions**, vérifiées avant toute écriture : le module n'est plus chargé par l'instance ; la base
a constaté son retrait (`ir_modules.state = removed`, après une synchronisation) ; son code est
toujours sur le disque ; aucun autre module encore présent dans la base (installé ou retiré) n'en
dépend — ceux-là se purgent d'abord.

**Ce qui lui appartient** est relevé dans le processus de la commande, jamais dans le serveur : les
modules de l'instance sont chargés et le schéma qu'ils décrivent est noté ; les modules dont dépend
le module à purger, s'ils ne sont plus chargés, sont importés ; puis le module lui-même. La
différence est exactement ce qu'il apporte : tables (modèles et tables d'association), colonnes
ajoutées aux tables des autres, ressources (pour les droits), clés de paramètres système. Les groupes
sont ceux de son `security.json`.

**Ce qui est supprimé**, dans une transaction, après une sauvegarde gardée (dossier `backups/` à côté
des bases SQLite ; fichier de `pg_dump` sinon) et restaurée au moindre échec : ses lignes de droits
(par `module` et par ressource), ses groupes et ce qui les désigne (membres, groupes impliqués), les
valeurs de ses paramètres système, ses colonnes ajoutées, ses tables, puis sa ligne d'`ir_modules` —
s'il revient, c'est une installation neuve. En SQLite, une colonne qui porte une clé étrangère ou un
index ne se supprime pas en place : la table est recréée à partir de **sa propre définition**
(`sqlite_master`), privée de ces colonnes et des contraintes qui les citent, comme `relax_not_null`
(§ C) — les colonnes d'un module que l'instance ne charge pas sont ainsi conservées. Une contrainte
ou un index sur plusieurs colonnes dont une seule est à supprimer arrête la purge (cas à traiter à la
main). Aucune référence orpheline nouvelle n'est acceptée (`PRAGMA foreign_key_check`, comparé avant
et après).

**Ce qui reste** : les lignes qu'il avait livrées dans les tables d'autres modules (`data/*.json`,
`post_install`). Elles sont devenues des données comme les autres, que d'autres enregistrements
peuvent désigner.

**Tests** (`backend/tests/test_modules_upgrade.py::TestPurge`, SQLite et PostgreSQL) : avec le module
`demo_upgrade` (tables, colonne unique et clé étrangère ajoutées à `materials`, groupe impliqué,
`access` et `override`, paramètre système) : refus tant qu'il est chargé puis tant que la base n'a
pas constaté son retrait, compte rendu sans `--yes`, purge complète sans toucher au reste (mêmes
droits, mêmes paramètres qu'avant son installation), puis retour par une installation neuve.

### O. Langue du destinataire dans les rapports (lot 11)

**Donnée.** `document_language` (« Langue pour les documents », facultative) sur les quatre modèles de
personnes de `base_school` — `Teacher`, `NonTeachingStaff`, `Student`, `Parent` —, déclarée une fois
dans `base_school/models/document_language.py` : la colonne (`document_language_column()`, liste de
choix des langues proposées, chacune sous son propre nom) et son contrôle (`HasDocumentLanguage`,
déclaré avant `Base` comme `HasUserAccount`). Ajoutée aux bases existantes par la montée de
`base_school` en 1.3.0. Dans le formulaire des enseignants (décrit dans `ui.json`), elle termine le
groupe « Données administratives » ; les autres formulaires, construits à partir du modèle, la montrent
en dernier.

**Déclaration.** `ReportDef.language_field` : un chemin d'attributs à partir de l'objet imprimé sur une
page (`"document_language"`, ou `"responsable.document_language"`). Contrôlé au premier accès au
registre (`reports/__init__.py::_check_language_field`) : chaque étape existe, les étapes
intermédiaires désignent **un** enregistrement (jamais une liste), la dernière une colonne.
`reports/base.py::recipient_language(language_field, record)` suit le chemin et rend une langue
proposée, ou `None` (langue de celui qui imprime). Les emplois du temps d'un enseignant et d'un
personnel déclarent `document_language`.

**Rendu, page par page.** Le rapport rédige chaque page dans sa langue : `timetable.py` calcule ce qui
en dépend (jours, heures, titre) une fois par langue, sous `use_language`, et le place dans la page ;
il annonce les langues employées dans `page_languages`. Le gabarit appelle `page_language(page.language)`
au début de chaque page : les textes qu'il écrit lui-même (`_("Horaire")`) suivent. `render_html`
rend le gabarit sous sa propre langue courante (`use_language`), si bien que ce changement ne touche
ni le nom du fichier ni le reste de la requête.

**En-tête répété.** « Édité le… — Page » vit dans `@page { @top-right }` (§ 22). Quand une page au
moins n'est pas dans la langue de celui qui imprime, il suit chaque page par le même mécanisme que
l'établissement : chaque page dépose son libellé (`.page-printed-marker`, `string-set`), lu par
`string(printed-label, first)`. Sinon le libellé reste écrit une fois dans la feuille de style, et le
document est identique à celui d'avant le lot 11.

**Non fait** (aucun rapport n'en a besoin aujourd'hui) : un chemin qui désigne **plusieurs**
destinataires (deux responsables d'un élève) et produirait une page pour chacun ; il est refusé au
démarrage.

**Tests** (`backend/tests/test_reports_recipient_language.py`) : une page par destinataire dans sa
langue (textes calculés et texte du gabarit), en-tête par page, document dans une seule langue
inchangé, destinataire anglophone imprimé seul, rapport sans `language_field`, langue de la requête
intacte après le rendu, valeur refusée, chemins contrôlés. Vérifié aussi sur le PDF réel : un document
de trois pages porte « Édité le… », « Printed on… », « Édité le… ».

### P. Assistant conversationnel (module `llm_base`, lots 0 à 7 de la spec LLM archivée)

Conception, choix et lots : [archive/reflexion_integration_llm.md](../archive/reflexion_integration_llm.md). Fonctionnel :
`spec.md`, « Assistant ». Ce qui suit décrit les mécanismes en place.

**Deux modules miroirs.** `backend/app/modules/llm_base/` (paramètres, relais, état, skills,
documentation, groupe « Assistant ») et `frontend/src/modules/llm_base/` (panneau, harnais, outils
génériques), déclaré par `frontend_depends`. `llm_base` ne dépend que du socle.

**Paramètres.** `models/settings.py` déclare `LLM_ENDPOINT`, `LLM_API_KEY` (`secret=True`, §28.I),
`LLM_MODEL` et `LLM_DAILY_TOKEN_QUOTA`, placés en fin de liste (ancres de repli). `hooks.py::post_install` pose les valeurs
d'Albert (clé vide), écrit tout de suite le groupe « Assistant » (`sync_rights(only_groups=…)` : les
groupes des modules ne sont sinon écrits qu'après `post_install`) et y range tous les comptes ;
`models/user.py` y ajoute chaque compte créé.

**Changer l'adresse du fournisseur efface la clé** (`SystemSettingLlm.create`/`update`, 22 décembre
2026). Le relais envoie la clé à l'adresse configurée (en-tête `Authorization`) : masquer la clé à
l'écran ne suffisait pas, car qui peut modifier les paramètres sans lire la clé n'avait qu'à mettre
l'adresse de son propre serveur pour la recevoir à la question suivante. Toute nouvelle adresse
efface donc `LLM_API_KEY`, par l'une des trois voies possibles : modifier la valeur, recréer la
ligne après l'avoir supprimée, renommer une autre ligne en `LLM_ENDPOINT`. L'effacement passe par
`sudo` (qui change l'adresse n'a pas forcément le droit d'écrire la clé). Une barre finale ajoutée ou
retirée ne compte pas comme un changement (`read_config` la retire). Conséquence pour
l'administrateur : changer d'abord l'adresse, puis saisir la clé du nouveau fournisseur.

**Relais (`routes.py`, `provider.py`).** `GET /api/llm/status` (configuration, droit, fenêtre de
contexte lue dans `/v1/models` du fournisseur, mise en cache une heure) et `POST /api/llm/chat`. Routes
`async` : paramètres et droits lus dans un thread (`run_in_threadpool`), session fermée **avant**
l'appel au fournisseur, client `httpx.AsyncClient` partagé (un par boucle d'événements), une seule
nouvelle tentative si le fournisseur a fermé la connexion gardée ouverte. Le relais impose le modèle
configuré, ajoute la clé, limite le débit par compte (30 par minute, `core/rate_limit.py`, qui accepte
désormais des bornes propres à chaque usage) et la taille (200 messages, 64 outils, 1,5 million de
caractères), traduit les erreurs du fournisseur (clé refusée, modèle inconnu, quota, délai) et ne
journalise qu'une ligne de métadonnées par échange. La raison que donne le fournisseur
(`provider.py::provider_reason` : `error.message`, `error.metadata.raw` d'OpenRouter, `detail` ; une
ligne de 300 caractères au plus, jamais de HTML, clé retirée) part **au journal** ; elle n'est plus
jointe au message affiché depuis l'audit d'architecture (SEC-4) : elle faisait de l'assistant une
sonde du réseau de l'instance.

**Fournisseurs autorisés par l'instance** (audit d'architecture du 2026-12-29, SEC-4 « SSRF »,
§24.F). `config.py` lit la section `llm_base:` d'`instance.yaml` (`module_config`) :
`allowed_hosts` (Albert, `albert.api.etalab.gouv.fr`, par défaut) et `allow_private_addresses`
(faux). L'administrateur d'un établissement ne choisit `LLM_ENDPOINT` que parmi ces hôtes
(`SystemSettingLlm._validate_value_for_key`, qui cite les hôtes possibles) ; `chat_completion` la
revérifie à chaque appel (une adresse enregistrée avant la liste n'est plus contactée), et
`context_window` rend la valeur prudente sans appel. Le client `httpx` partagé passe par
`AsyncGuardedTransport` : connexion seulement vers une adresse publique, vérifiée après résolution
DNS, sauf `allow_private_addresses`.

**Prompt imposé par le relais (`prompt.py`).** Le relais compose le prompt système (rôle, périmètre,
règles, liens, glossaire, contexte, skills des modules actifs) et le place en tête ; le schéma de la
requête n'admet pas le rôle `system` (422). Sans cela, `/api/llm/chat` serait un accès généraliste au
modèle pour qui l'appelle directement, avec la clé de la base. Le navigateur envoie le champ
`context` (`screen_title`, `record_label`, `resource` contrôlé par motif, `record_id`, `language`
`fr`/`en`) ; chaque texte est ramené à une ligne de 120 caractères au plus et cité entre guillemets.

**Quota quotidien (`models/usage.py`).** Table brute `llm_usage` (compte, jour, requêtes, jetons de la
question et de la réponse) — pas un modèle ORM, que l'API générique exposerait. Le relais refuse
(429) un compte qui a atteint `LLM_DAILY_TOKEN_QUOTA` avant d'appeler le fournisseur, puis ajoute
l'`usage` renvoyé, dans une session ouverte après l'appel. En base plutôt qu'en mémoire : le quota
survit à un redémarrage et vaut pour tous les workers. Paramètre absent ou vide : valeur par défaut,
jamais « sans plafond ». Module en 1.1.0 : la table vient des ajouts automatiques, le paramètre d'une
migration `post_` pour les bases où le module était installé. `GET /api/llm/status` renvoie
`daily_token_quota` et `tokens_used_today`.

**Connaissance (`knowledge.py`).** `GET /api/llm/skills`, `/skills/{nom}` : procédures Markdown des
modules actifs (`<module>/llm/skills/*.md`, en-tête `name`/`description`). `POST /api/llm/docs/search` (la
recherche dans le corps, jamais dans l'URL : rédigée d'après la question, elle peut citer un nom, et
le journal d'accès d'uvicorn ou un proxy recopient les URL) :
BM25 en Python pur sur `user_doc/*.md` et les `doc/*.md` des modules actifs, découpés par section (fil
des titres), racinisation minimale du français, index reconstruit quand un fichier change.

**Extensions du socle frontend (`modules/registry.ts`).**

- `llmTools` : contrat `LlmTool` (nom, description, schéma JSON, `execute(args, context)`,
  `summarize`) et `LlmToolContext` (`readAll`, `displayName`, `budget`), dans le socle pour qu'un module
  métier déclare ses outils sans dépendre de `llm_base` ; fichier chargé à la demande
  (`loadModuleLlmTools`), nom en double refusé.
- `topbarItems` : composants ajoutés à la barre du haut (`NotebooksTree.vue`).
- `banners` (2026-12-29) : bandeaux montés sous la barre du haut, après ceux du socle (« autre base
  ouverte », « nouvelle version ») — ex. `SolverRunningBanner.vue` du module `timetable_solver` (§9.K).
- `AppHost.navigate(url)` : même chemin qu'un retour navigateur (`App.vue::restoreFromLocation`).
- `AppHost.setSidePanelWidth(px)` : variable `--module-side-panel-width`, que `.shell` retranche de sa
  largeur ; l'écran se resserre au lieu de passer sous le panneau.
- `BaseIcon.vue` : icônes au trait du jeu commun (§ 30.C), réutilisées par le panneau (étincelles,
  corbeille, croix, bouclier, base de données, liste, grille, envoi…) ; taille réglable par la
  variable CSS `--icon-size`.

**Panneau (`AssistantPanel.vue`).** Les traces des outils d'une même question tiennent sur une ligne,
sans répéter le verbe (`state.ts::appendTrace`). Un lien vers un écran porte l'icône de ce qu'il
ouvre, déduite du composant du premier panneau de la feuille (`screens.ts::screenIcon` : liste,
grille d'emploi du temps ou de préférences, tableau croisé, fiche quand le lien vise des
enregistrements précis) ; un rapport, l'icône de téléchargement. L'état « non configuré » renvoie à
`user_doc/choisir_un_fournisseur_llm.md` sur GitHub (`links.ts`).

**Actions sur les bulles.** Chaque question ouvre un **tour** (`state.ts::newTurn`), dont l'identifiant
est porté par sa bulle, son message « user » de l'historique et l'erreur éventuelle, et conservé dans
le `sessionStorage` ; `relayChat` le retire avant l'envoi. `truncateFromTurn` efface la question et la
suite, bulles et historique (en coupant au premier message d'un des tours effacés : celui du tour
peut manquer, après un échec ou un allègement par `compactHistory`) ; `conversation.ts::restartFrom`
s'en sert pour **réessayer** (même question, bouton sous la dernière erreur) et **modifier une
question** (la zone de saisie reprend son texte, un bandeau prévient que la suite sera effacée).
**Copier** (`copy.ts`) produit, depuis l'analyse du Markdown, du texte brut (liens par leur libellé,
tableaux en colonnes séparées par des tabulations) et du HTML échappé ; l'API du presse-papiers est
essayée d'abord, puis, si elle est refusée (navigateur intégré, permission), une sélection hors écran
copiée par `execCommand('copy')`.

**Harnais (`harness.ts`, `conversation.ts`).** Boucle d'au plus 8 appels au modèle par question ;
paramètres vérifiés contre le schéma JSON de l'outil ; erreurs d'outil renvoyées au modèle ; résultat
hors budget remplacé par une consigne ; historique allégé près de la fenêtre (résultats d'outils
anciens, puis échanges anciens) ; tour inachevé retiré de l'historique en cas d'erreur. Le
navigateur ne compose pas le prompt : `prompt.ts` ne produit que le contexte de l'écran, et le relais
reçoit une copie de l'historique à chaque appel.

**Outils.** Génériques (`tools/generic.ts`, `tools/navigation.ts`) : `list_resources`,
`describe_resource` (schéma publié, libellés des options, aide des champs), `search_records`,
`get_record`, `aggregate`, `list_screens`, `list_reports`, `load_skill`, `search_documentation`. Lecture
par le cache partagé (`queryClient.fetchQuery(genericCacheKey(…))`), filtrage par `evaluateDomain`,
relations rendues par leur nom, budget de taille (20 % de la fenêtre, 3 caractères par jeton), champs
personnels exclus des valeurs par défaut, durées (`ui_type` « duration », stockées en minutes)
rendues en heures dans les valeurs, les filtres (valeur donnée en heures) et les agrégats, avec la
liste `durations_in_hours` dans chaque résultat. Métier : `timetable_base` (`get_timetable`,
`find_free_rooms`), `timetable_solver` (`get_score`, `explain_placement` sur `fetchHeatmap`,
`get_solver_status`). Une ressource générique n'a pas besoin d'outil propre : le TRMD
(`trmd_syntheses`, `timetable_preparation`) est lu par les outils génériques, sans dossier frontend.

**Domaines côté interface (`utils/domain.ts`).** `evaluateDomain` suit désormais la notation d'Odoo sur
un champ multiple (`*_ids` : « = » et « in » testent l'appartenance) et pour `false` (valeur vide) :
nécessaire aux recherches de l'assistant et aux listes ouvertes par ses liens.

**Rendu (`markdown.ts`, `ChatMarkdown.ts`).** Markdown restreint analysé en blocs puis rendu en nœuds
Vue, jamais par `innerHTML` ; un lien n'est actif que si `screens.ts::resolveInternalLink` (écran
présent dans `/api/ui/menus` de l'utilisateur) ou le motif `skolastix-report:` le reconnaît.

**Évaluation.** `llm_base/reference/questions.yaml` (30 questions) et `backend/tools/llm_reference.py`,
qui les pose dans un vrai navigateur (Playwright) et vérifie les outils appelés. Les skills candidats
attendent ce passage dans `<module>/llm/skill_drafts/` (non chargés).

Tests : `llm_base/tests/` (relais, erreurs, journal, installation, skills, documentation),
`frontend/src/modules/llm_base/*.test.ts` (harnais, outils, Markdown, conversation), `llmTools.test.ts`
des modules métier, `registry.test.ts`, `utils/domain.test.ts`.

**Restes** (feuille de route, « Assistant IA » ; conception : lots 8 à 10 de la spec archivée).
L'**écriture par l'assistant** se branchera sur les mécanismes ci-dessus sans les contourner :

- le contrat `LlmTool` (`modules/registry.ts`) reçoit la notion d'outil d'écriture, dont l'exécution
  passe par une confirmation de l'utilisateur dans le panneau avant tout appel ; le harnais
  (`harness.ts::runTurn`) suspend le tour le temps de cette confirmation, et un refus revient au
  modèle comme résultat de l'outil ;
- les écritures passent par l'API générique et les routes métier existantes, avec la session de
  l'utilisateur : droits, validations (aucun chevauchement strict) et jeton d'écriture
  (`check_write_token`) s'appliquent tels quels ; un refus 409 est montré, jamais contourné ;
- outils génériques (créer, modifier, supprimer) dans `llm_base`, outils métier (déplacer un cours…)
  dans le `llmTools` de chaque module ;
- `prompt.py` : la règle « tu ne peux rien modifier » devient « propose, l'utilisateur confirme » ;
  le périmètre reste imposé par le relais ;
- le jeu de questions de référence reçoit des questions d'écriture, dont des tentatives d'injection
  qui cherchent à déclencher une écriture.

Avant toute mise en service : le passage des 30 questions sur gpt-oss-120b et l'écriture des skills
utiles (lot 8). Ensuite, les pièces jointes en lecture (lot 9), converties dans le navigateur.

### Q. Tableau de bord : tuiles génériques déclarées dans `ui.json`

*Statut : implémenté (décembre 2026), première version.* Fonctionnel : `spec.md`, « Tableau de bord ».

**Vocabulaire.** Les éléments du tableau de bord s'appellent des **tuiles** (`tiles`), jamais des
« widgets » : dans ce code, un widget est un **widget de champ** de formulaire
(`components/widgets/registry.ts`, clé `widgets` des dossiers miroirs, § 28.G).

**Principe.** Trois couches, chacune réutilisant un mécanisme qui existe déjà :

| Couche | Ce qu'elle porte | Mécanisme réutilisé |
|---|---|---|
| Socle (frontend) | Le panneau générique `GenericDashboard` et quatre types de tuiles, sans aucun métier | panneaux génériques comme `GenericPivot` (§ 15.L), cache `genericCacheKey`, registre des modules miroirs (§ 28.G) |
| `ui.json` des modules | L'**instanciation** des tuiles et leurs paramètres : ressource, domaine, écran à ouvrir, champs à sommer… | opérations `insert` (§ 28.B), filtrage par droits (§ 18.H), traductions (§ 28.L) |
| Modèles des modules | La **donnée** : champs calculés, et `TransientModel` pour ce qui n'est pas une ligne d'une table | API générique (§ 5), `@exposed`, `TransientModel` (comme `TrmdLine`) |

Il n'y a ni route ni registre Python propres au tableau de bord : une tuile lit une ressource de
l'API générique, comme une liste.

**Le constat qui le permet : la tuile et la liste qu'elle ouvre posent la même question au serveur.**
Depuis le 2026-12-30 (§ 15.AT), une liste d'une ressource envoie son domaine au serveur
(`?domain=`), et une tuile demande le nombre de lignes du même domaine à la même route
(`services/tileData.ts` : `?domain=&fields=id&limit=1`, son `total`). Elle obtient donc **le même
nombre que la liste qu'elle ouvre**, par construction : c'est l'invariant fonctionnel de la spec (« le
nombre affiché égale le nombre de lignes de la liste ouverte »). Un domaine sur un champ que le serveur
ne filtre pas (champ calculé sans expression SQL, ni valeur stockée, ni méthode de recherche, § 5.I :
aucun point à traiter aujourd'hui) serait compté dans le navigateur sur les seules colonnes du
domaine, avec `utils/domain.ts::evaluateDomain` ; une ressource virtuelle (TRMD…), lue entière.
Les heures des enseignants, les salles à attribuer d'un cours, les effectifs des classes et la
conformité d'un service de demi-pension sont des champs stockés depuis le 2026-12-30, et les cours
sans accompagnant d'un projet d'accompagnement déclarent une méthode de recherche (§ 5.I point 6,
décision n° 20 du suivi de l'audit) : tous comptés au serveur, et leurs listes s'ouvrent filtrées.
*(Avant le 2026-12-30, la tuile téléchargeait toute la ressource et la filtrait dans le navigateur,
comme la liste.)*
`evaluateDomain` suit la sémantique d'Odoo sur une relation multiple (`*_ids`) : `["teacher_ids", "=",
false]` trouve les services sans enseignant, sans champ calculé supplémentaire.

#### Les tuiles (socle frontend)

```
App.vue
 └─ panel.component === 'GenericDashboard'     (chargé à la demande, comme GenericPivot)
     └─ components/GenericDashboard.vue       disposition, chargement des données, filtre par étape
         └─ TileHost → <component :is="tileComponent(tile.type)">   pour chaque tuile de panel.tiles
              components/tiles/StepTile.vue · CounterTile.vue · DonutTile.vue · StatsTile.vue
```

- `components/GenericDashboard.vue` — **le panneau**. App.vue le reconnaît comme `GenericPivot`
  (`panel.component === 'GenericDashboard'`, `defineAsyncComponent`) et lui passe `panel.tiles`. Il
  rassemble ce que lisent ses tuiles — les nombres de lignes des étapes et des points à traiter
  (`utils/tiles.ts::tileCountRequests`, demandés au serveur par `services/tileData.ts`, § 15.AT) et
  les enregistrements des tuiles qui en ont besoin (`tileRecordResources` : anneau, statistiques, sur
  des ressources virtuelles, lus entiers une fois par le cache partagé avec les listes) —, attend le
  schéma (`useSchemaReady`), puis passe à chaque tuile son nombre ou ses enregistrements. Un `TileHost` interne isole chaque tuile :
  type inconnu ou ressource illisible (403, erreur du moteur) affichent une ligne d'erreur nommée, sans
  faire tomber le panneau.
- `components/tiles/*Tile.vue` — **l'affichage seul**. Contrat commun : props `{ tile, records,
  context? }` (`context` : ce que le panneau a calculé pour elle — état et détail d'une étape, nombre
  d'un point à traiter, lien cliquable, enregistrements de comparaison), émissions `open(domain)` et,
  pour une étape, `select(id)`. Une tuile n'appelle jamais le serveur. `components/tiles/format.ts`
  formate une valeur selon son unité (`minutes`, `hours`, `count`) avec `utils/format.ts`.
- `utils/tiles.ts` — **les calculs**, en fonctions pures sans Vue, dans l'esprit de `utils/domain.ts` :
  `tileCountRequests` (les nombres de lignes d'une tuile), `stepState`/`stepDetail` (sur une fonction
  `countOf(ressource, domaine)`, que le panneau et le menu nourrissent des nombres demandés au
  serveur), `countMatching`, `sortCounters`, `donutData`, `statsRows` (moyenne pondérée dont le
  dénominateur est la somme des poids de TOUTES les lignes du groupe). Testées par Vitest sans monter
  de composant (`utils/tiles.test.ts`).
- `components/tiles/registry.ts` — correspondance `type` → composant, sur le modèle de
  `components/widgets/registry.ts` : les quatre types du socle, puis ceux qu'un module déclare sous la
  clé `tiles` de son dossier miroir (`modules/registry.ts::getModuleTile`).

`GenericDashboard` est un panneau comme un autre : il se place dans **n'importe quelle feuille**. L'écran
« Qualité » en est l'exemple : un `GenericDashboard` (statistiques de trous) à gauche d'une `GenericList`.

Chaque tuile porte un `id` (unique dans le panneau, pour être visée par les opérations `ui.json`), un
`type`, un `title`, un `sequence` (ordre d'affichage, les modules s'ignorant les uns les autres) et un
`resourceKey`. Les tuiles sont rangées par `sequence` à l'assemblage des `ui.json`, avec la règle des
menus (§ 28.B, « Ordre des menus ») : toutes les tuiles d'un tableau de bord en portent une, sinon le
démarrage échoue ; `GenericDashboard.vue` les affiche dans l'ordre reçu. (Jusqu'au 2026-12-24, le panneau
les triait lui-même, une tuile sans `sequence` valant 0.)

| `type` | Paramètres | Rendu |
|---|---|---|
| `step` | `startedDomain` (commencée si ce domaine trouve au moins une ligne ; absent : au moins une ligne) ; `detail` : `{label, domain?, totalDomain?}`, libellé à variables `%{count}`/`%{total}` | une étape de la frise ; toutes les `step` sont rassemblées dans le serpentin, en tête de la colonne de gauche |
| `counter` | `step`, `severity` (`blocking`, `error`, `warning`), `domain`, `screen` | une ligne des points à traiter ; masquée à zéro une fois le chargement terminé |
| `donut` | `segments` : `[{field, label, tone}]` sommés sur les lignes du `domain`, total au centre (`center.label`) ; `outside` : `{field, label}`, valeur montrée hors de l'anneau ; `compare` : `{field, label, resourceKey, allowedField, allowedUnit?, allowedLabel}` (« nécessaire / alloué ») ; `unit`, `screen` | anneau SVG et légende, colonne de droite |
| `stats` | `field` (valeur numérique), `weightField` (poids d'une ligne, défaut 1), `groupBy` et `categories` (`[{value, label}]` ; pas `groups`, balise de droits lue par le filtre du menu), `overDomain` (lignes au-delà de leur seuil), `populationLabel`, `unit`, `screen` | par groupe : moyenne, maximum, effectif, nombre au-delà (cliquable), colonne de droite |

Les tuiles `deferred: true` sont chargées après les autres (calcul serveur coûteux). Un point à
traiter encore en calcul est rangé **à son rang définitif** dès le départ — le tri (`sortCounters`) ne
dépend que de la gravité, de l'étape et de `sequence`, jamais du nombre —, avec « … » à la place du
nombre et un bouton « Ouvrir » présent mais invisible (`visibility: hidden`, désactivé). Tant qu'un
point est en calcul, les points à zéro restent affichés, grisés (`keepZero`) ; ils ne disparaissent
qu'une fois tout arrivé. La liste ne bouge donc pas sous le pointeur pendant le chargement : un clic
visé sur un bouton ne tombe plus à côté parce qu'une ligne s'est insérée au-dessus.

**État d'une étape.** *À faire* si `startedDomain` ne trouve rien ; *terminée* si elle est commencée et
qu'aucun `counter` de `severity` `blocking` ou `error` rattaché à cette étape (`step`) n'est au-dessus de
zéro ; *en cours* sinon. Les compteurs `warning` n'empêchent pas une étape d'être terminée. Un clic sur
une étape filtre la colonne des points à traiter sur son `id`, sans nouvelle requête.

**Rendu.** Deux colonnes. À gauche, les `step` en serpentin (`components/tiles/StepTrail.vue`), puis
les `counter`, triés par gravité puis par ordre des étapes ; à droite, les autres tuiles, par
`sequence`. Le serpentin place au plus trois étapes par ligne (deux sous 380 px de large, mesurés par un
`ResizeObserver`), en lignes aussi égales que possible (quatre étapes : 2 + 2), les lignes impaires de
droite à gauche ; il dessine le trait (tronçons horizontaux et virages en CSS) et laisse le panneau
rendre chaque étape par un slot, avec le composant de son type. Un tronçon est coloré quand toutes les
étapes jusqu'à celle d'où il part sont terminées. Le calcul est pur et testé :
`utils/tiles.ts::trailLayout`. L'anneau est un SVG écrit à la
main (arcs `stroke-dasharray`) : il ne justifie pas une bibliothèque de graphiques. Le panneau se
recharge à son montage (activation de la feuille), sur « Actualiser » (invalidation du cache des
ressources concernées) et sur l'événement `resource:mutated` d'une de ses ressources.

**Liens.** `screen` est l'`id` d'une feuille du menu ; l'URL est construite par
`services/screens.ts::screenUrl` (§ 15.S, `buildUrl`) avec le domaine de la tuile, puis ouverte par
`getAppHost().navigate` — exactement le chemin des liens `skolastix:` de l'assistant. Le recensement
des écrans (`loadScreens`, `screenById`, `screenUrl`, `screenForResource`) a été **remonté dans le
socle** (`frontend/src/services/screens.ts`) ; `llm_base/screens.ts` le réexporte et ne garde que ce qui
est propre à l'assistant (adresses `skolastix:`, icônes). Un écran absent du menu filtré de
l'utilisateur rend la tuile non cliquable, sans la masquer.

**Action sur une ligne unique** (`singleRecordAction`, 2026-12-31) : une tuile `counter` peut
nommer une action de son modèle ; quand elle ne compte qu'**une** ligne, le clic ouvre cette action
sur la ligne (lue par `fetchGenericList` avec le domaine de la tuile, puis
`getAppHost().triggerAction({resourceKey, actionId, recordId})`) au lieu de la liste filtrée — ex.
« Décomposer le cours » sur l'anomalie « Cours composés non entièrement ventilés ». `triggerAction`
accepte pour cela un `recordId` (`App.vue` lit alors l'enregistrement, au lieu du premier d'une
ressource singleton). Testé dans `GenericDashboard.test.ts`.

#### L'instanciation (`ui.json`)

`base_school/ui.json` insère en tête de racine (`"before": "school_root"`) la feuille `dashboard`
(icône `dashboard`, du jeu de `components/icons.ts`), dont le panneau unique `dashboard_panel` (composant
`GenericDashboard`) porte une liste `tiles` — avec ses propres tuiles. Étant la première feuille, elle
est sélectionnée par le comportement historique de `NotebooksTree.vue` (§ 15.S) quand l'URL ne désigne
rien d'autre : aucune logique de page d'accueil à écrire. Chaque autre module y insère ses tuiles par la
collection `tiles` :

```json
{"panel": "base_school.dashboard_panel", "collection": "tiles", "insert": [
  {"id": "placement", "type": "step", "sequence": 40, "title": "Placement", "resourceKey": "courses",
   "startedDomain": [["status", "=", "PLACED"], ["is_composed", "=", false]],
   "detail": {"label": "%{count} / %{total} cours placés",
              "domain": [["status", "=", "PLACED"], ["is_composed", "=", false]],
              "totalDomain": [["is_composed", "=", false]]}},
  {"id": "unplaced_courses", "type": "counter", "sequence": 40, "step": "placement", "severity": "error",
   "title": "Cours non placés", "resourceKey": "courses",
   "domain": [["status", "=", "UNPLACED"], ["is_composed", "=", false]], "screen": "courses_list_tab"}
]}
```

Tuiles livrées, par module (frise : `sequence` 10 à 60) :

| Module | Étapes | Points à traiter | Encarts |
|---|---|---|---|
| `base_school` | `school` | `divisions_without_students` | |
| `timetable_preparation` | `mefs`, `services`, `students` (classes avec élèves, sur `divisions`), `courses` | `divisions_without_mef`, `services_without_teacher`, `teachers_under_service`, `teachers_over_service` (`Teacher.hsa_duration_minutes` < 0 / > 0, champ existant), `disciplines_hsa_over_budget` | `dotation` (anneau) |
| `timetable_base` | `placement`, `rooms` | `unplaced_courses`, `unventilated_composed_courses`, `courses_waiting_for_room` | |
| `timetable_solver` | | `placement_violations` (différé) | `quality` (statistiques, différé) |
| `timetable_french` | `sts` | `sts_blocking`, `sts_warnings` | |

Dans le mécanisme d'écrans (`core/modules/ui.py`) : `tiles` a rejoint `CONTENT_KEYS` (une opération
`attributes` ne peut pas remplacer d'un coup la liste d'un autre module) ; `_collection_of` reconnaît la
collection `tiles`, et `_prepare_tiles` exige un `id` et un `type` et inscrit le module dans la clé
interne `__module__`, comme pour menus et panneaux ; `UiAssembler.validate` refuse deux tuiles de même
`id` dans un panneau, en nommant les deux modules. Les libellés des tuiles utilisent les clés
d'affichage existantes (`title`, `label`) : ils sont relevés par l'extracteur de traductions et traduits
à la sortie (§ 28.L) sans rien ajouter. Un module désactivé dans une base n'applique pas ses opérations
(§ 28.M) : ses tuiles disparaissent avec lui.

**Droits, tuile par tuile.** `filter_menu_for_user` (§ 18.H) filtre **les tuiles d'un panneau** une à
une, selon le droit de lecture sur leur `resourceKey` et leur balise `groups` : un compte qui ne lit pas
les élèves voit le tableau de bord sans les tuiles d'élèves. Le panneau `GenericDashboard`, sans
`resourceKey`, reste affiché même si toutes ses tuiles disparaissent. Une tuile filtrée n'est jamais
envoyée au navigateur.

#### La donnée (modèles)

Un domaine ne lit que des **champs directs** de la ressource (pas de chemin `a.b.c`, pas de calcul). Ce
qu'il ne sait pas exprimer devient un **champ calculé du modèle**, exposé par l'API générique : la règle
métier reste en Python, à côté du modèle, et le champ sert aussi aux filtres des listes et à
l'assistant. Ajouts de la première version :

| Champ | Module | Rôle |
|---|---|---|
| `Course.unassigned_classroom_count` (`@exposed`) | `timetable_base` | salles encore demandées sur un GROUPE de salles (quantités des exigences non résolues par l'attribution) |
| `TrmdLine.covered_duration_minutes`, `allocated_hsa_duration_minutes`, `hsa_over_budget` (`hidden`) | `timetable_preparation` | anneau de dotation et point à traiter « HSA au-delà de la dotation » ; `hidden` : jamais des colonnes de l'écran TRMD, qui ne décrit pas ses colonnes |

Le tableau de bord lit aussi des `TransientModel`, pour ce qui n'est pas une ligne d'une table (liste
complète : [référence générée](reference-genere.md)). Comme `TrmdLine`, ceux-ci sont recalculés à
chaque lecture ; leur `read()` applique les filtres simples et la pagination que l'API
générique transmet (égalité, liste = `IN`, `limit`/`offset`), pour que `fetchAllGenericItems` ne relise
jamais deux fois la même page :

- `StsAuditLine` (`sts_audit_lines`, `timetable_french`) : une ligne par anomalie de
  `sts_audit.audit()`, pour chaque établissement de la base — écran « Contrôle de la remontée STS-web »
  et points à traiter `sts_blocking`/`sts_warnings` ;
- `PlacementIssueLine` (`placement_issues`, `timetable_solver`) : un cours placé par ligne, avec les
  règles strictes qu'il enfreint (`rules`, libellé français pour les plus courantes ; `constraint_names`,
  noms de contraintes séparés par `|`, caché) ;
- `TimetableQualityLine` (`timetable_quality_lines`, `timetable_solver`) : une ligne par enseignant qui
  a au moins un cours et par **profil d'élèves**, avec `resource_type`, `name`, `student_count` (1 pour
  un enseignant), `gap_minutes`, `tolerance_minutes` (`max_gap_hours_per_week` de la classe ou de
  l'enseignant) et `over_tolerance`. **Toutes les lignes sont produites, y compris celles à zéro trou** :
  les profils couvrent tous les élèves, et la somme des `student_count` égale leur nombre. La tuile
  `stats` en tire, par `resource_type`, `Σ(gap_minutes × student_count) / Σ student_count` — le
  dénominateur est toute la population — ; son `domain` ne doit jamais exclure les lignes à zéro.

`timetable_solver/models/__init__.py` importe désormais `timetable_quality` (et le paquet du module
importe `models`) : un `TransientModel` doit être connu au chargement pour entrer dans `MODEL_MAP` ; le
fichier n'importe le moteur (`klepsydrix_solver_py`) qu'à la lecture.

**Droits des nouvelles ressources.** Admin et Consultation reçoivent leurs droits par défaut
(`core/modules/security.py`), mais `sync_rights` ne tourne qu'à la mise à niveau d'un module : les
versions de `timetable_french` (1.0.1) et `timetable_solver` (1.1.1) ont été montées, sans script de
migration (aucun changement de schéma), pour que les bases existantes reçoivent ces lignes.

**Qualité et violations : calculées par le cœur Rust.** `klepsydrix_solver_core::course_placement::
quality` (lecture seule, comme `heatmap.rs`), relayé par deux fonctions PyO3 de `klepsydrix_solver_py`
(`course_placement_quality`, `course_placement_issues`), sur le problème collecté comme pour le score
détaillé (`course_placement_adapter._build_course_placement_problem`) :

- `timetable_quality(schedule, profiles)` : pour chaque enseignant et chaque profil, les cours placés
  qu'il suit, puis `constraints::weekly_gap_minutes_of` — le corps de `weekly_gap_minutes`, extrait tel
  quel et partagé avec les contraintes `Teacher/Division gap minimization` : jour par jour, entre le
  premier et le dernier cours, pire des semaines A et B (et plus tard la déduction du repas de BR-006).
  Un trou n'a donc **qu'une définition** ; un test vérifie que le trou d'un enseignant mesuré par le
  tableau de bord égale la pénalité `Teacher gap minimization` du score.
- `placement_issues(schedule)` : un seul `ScoreDirector` (machinerie incrémentale de `heatmap.rs`) ; pour
  chaque cours placé, on le retire (`do_change`) et on regarde si le score hard **s'améliore** — retirer
  un cours coûte 1 point (`penalize_unassigned_course`), toute autre règle stricte en coûte 1000 (§ 14.C) :
  un gain signifie que le cours participait à une violation. Le détail par contrainte (recalcul complet,
  `constraint_match_totals`) n'est fait que pour ces cours-là. Rien n'est cherché si le score hard est
  déjà nul. L'analyse de SolverForge (`analyze`) ne donne que des totaux par contrainte, pas les cours en
  cause : d'où cette méthode.

Toujours exécutés par SolverForge, côté serveur, quel que soit `timetable_solver.engine` : ce sont des
mesures, pas des résolutions, et Timefold n'en aurait qu'une seconde copie à maintenir.

**Profils d'élèves** (`timetable_quality.py::student_profiles`). Le problème de placement ne connaît
pas les élèves. Un profil réunit les élèves d'une même classe qui ont les mêmes parties de classe en
cours (`Student.class_parts`, liens sans date de fin) ; il porte son effectif. Côté Rust,
`quality::profile_attends` : un profil suit un cours qui vise sa classe entière (`division_ids`) ou l'une
de ses parties (`class_part_ids`, qui comprend celles des groupes du cours, voir
`course_placement_common.py`). Quelques centaines de profils au plus, là où un lycée compte des
milliers d'élèves. Les profils restent hors du modèle résolu : ils pourront y entrer le jour où l'on
voudra une contrainte de trous par élève, avec le même code.

#### Le menu guidé : pastilles d'état et compteurs dans le menu

*Statut : implémenté (décembre 2026) ; pastilles et compteurs sur la seule rubrique « Pré-rentrée », icône des assistants dans tout le menu.* Fonctionnel : `spec.md`,
« Menu de la pré-rentrée ».

Le menu réutilise les tuiles du tableau de bord, sans nouvelle déclaration de chiffres : un sous-groupe
désigne une tuile `step` par son `id`, et un compteur s'affiche à côté de l'écran que désigne le
`screen` d'une tuile `counter` — sauf si la tuile porte `badge: false` (2026-12-31) : elle reste au
tableau de bord, avec son lien vers l'écran, sans compter dans le compteur du menu (le point par
discipline du TRMD, pour que « TRMD et dotation » ne compte que ses établissements). L'infobulle du
compteur dit ce qu'il compte : « Points à traiter, repris du tableau de bord : », puis un point par
ligne, son nombre et sa gravité (« Établissements dont les HSA nécessaires dépassent la DHG : 2 (à
vérifier) », `tiles.ts::screenBadge`, `severityLabel`, la même gravité qu'au tableau de bord), et
« Ouvrez l'écran pour les traiter. ». Deux clés de menu, lues par `NotebooksTree.vue` :

| Clé | Sur | Effet |
|---|---|---|
| `guided: true` | une rubrique (niveau 1) | active le guidage de cette rubrique ; sans elle, rien ne change |
| `step: "<id>"` | un sous-groupe (niveau 2) d'une rubrique guidée | pastille d'état de l'étape `<id>` (`todo`, `running`, `done`) |

```json
{"path": "$", "after": "timetable_root", "insert": [{"id": "prerentree_root", "title": "Pré-rentrée",
  "guided": true, "children": [
    {"id": "prerentree_needs", "title": "1. Besoins", "step": "mefs", "children": []},
    {"id": "prerentree_teams", "title": "3. Équipes", "step": "services", "children": []}, …]}]}
```

- `utils/tiles.ts::menuTiles(menu)` rassemble les tuiles de tous les panneaux `GenericDashboard` du
  menu filtré (le tableau de bord, l'écran « Qualité »…), dédoublonnées par `id` ; `guidedPlan(root,
  tiles)` en tire, pour une rubrique guidée, les étapes de ses sous-groupes, les compteurs utiles
  (ceux qui pèsent sur l'état d'une de ces étapes — `blocking` et `error` — et ceux dont l'écran est une
  feuille de la rubrique) et les nombres de lignes à demander (`counts`). Fonctions pures, testées par
  Vitest.
  Les tuiles `deferred` (calcul coûteux du moteur) sont ignorées : le menu ne lance jamais ce calcul.
- `composables/useMenuGuidance.ts` demande ces nombres de lignes avec `useQueries`
  (`services/tileData.ts::countQueryOptions`, clés `['genericList', r, {count: domaine}]`), seulement
  tant qu'une rubrique guidée est dépliée ou affichée en fenêtre (menu replié), et une fois le schéma
  chargé. Comme les listes, il suit donc toute invalidation du cache (`resource:mutated`, assistants
  qui déclarent `mutated_resources`) sans écouteur propre. Les états viennent de `stepState`, avec les
  mêmes comptages : **mêmes fonctions, mêmes chiffres que le tableau de bord**. Un nombre illisible ou
  pas encore connu ne donne ni pastille ni compteur. *(Avant le 2026-12-30, le menu téléchargeait les
  ressources entières : cours, élèves, services… ≈ 6 Mo sur la démo, § 15.AT.)*
- **Une entrée du menu = un composant, `components/MenuEntry.vue`**, employé par `NotebooksTree.vue`
  (racines) et `MenuBranch.vue` (tout le reste, § 15.S « Menu latéral récursif ») pour chaque entrée, à tous les niveaux (rubrique, sous-groupe, écran) et dans les deux affichages
  (menu déplié, fenêtre du menu replié). Il rend le libellé, la pastille d'état et le compteur qu'on
  lui passe, et **l'icône `play` de toute feuille `action`** — les assistants, qui écrivent en base —,
  quels que soient son niveau et sa rubrique, sans rien déclarer : la clé `action` suffit. Une règle
  d'affichage d'une entrée ne s'écrit donc qu'à un endroit. `MenuBranch.vue` ne garde que la place
  de l'icône dans chaque sorte d'entrée (elle remplace la puce ou le tiret, repérés par
  `:has(.menu-wizard-icon)`).

Les identifiants des écrans ne changent pas quand on les range dans des sous-groupes (opérations `move`
et `insert` dans un sous-groupe, § 28.B) : `services/screens.ts` recalcule leur chemin, et les liens des
tuiles et de l'assistant suivent. Seul le chemin de l'URL change.

#### Coût et limites assumées

- Le menu guidé charge, rubrique dépliée, les ressources de ses tuiles (`mefs`, `divisions`, `services`,
  `courses`, `trmd_syntheses` pour la pré-rentrée) — par le même cache que le tableau de bord et les
  listes, donc sans requête de plus quand ils les ont déjà chargées (fraîcheur d'une minute, § 15.B).
- Le tableau de bord charge en entier les ressources qu'il compte (cours, classes, services,
  enseignants…). C'est déjà ce que font les listes, avec le même cache : ouvrir ensuite une liste depuis
  le tableau de bord ne recharge rien. Les deux calculs du moteur (violations, qualité) sont différés.
- Pas de calcul arbitraire dans `ui.json` : toute règle métier devient un champ de modèle. C'est une
  contrainte voulue, qui garde `ui.json` déclaratif et rend chaque règle filtrable ailleurs.
- Le point « ressources dont les heures dépassent leurs créneaux disponibles » n'est pas livré : il
  demande un champ calculé fiable (alternances, périodes, indisponibilités) qui reste à écrire.

**Tests.** Backend : `test_modules_mechanism.py::test_tiles_are_inserted_by_other_modules_and_checked`
(insertion par un autre module, `id` en double, `id`/`type` manquants, `attributes` refusé),
`test_ui_menu_access.py::TestDashboardTiles` (filtrage tuile par tuile, panneau conservé),
`test_trmd_synthesis.py::TestTrmdLineDashboardFields`, `test_sts_export.py::TestLignesAuditTableauDeBord`,
`test_classroom_closure.py::test_unassigned_classroom_count_counts_group_requirements_only`,
`timetable_solver/tests/test_timetable_quality.py` (profils, classe dédoublée — la classe sans trou,
chaque élève avec un trou —, alternance A/B, dénominateur, égalité avec la contrainte, violations).
Frontend : `utils/tiles.test.ts` (calculs, dont la moyenne sur toute la population),
`components/GenericDashboard.test.ts` (chargement unique par ressource, disposition, état des étapes,
filtre par étape, lien vers la liste filtrée, tuile en échec isolée).

### R. Schéma des `ui.json` et clés canoniques (`core/modules/ui_schema.py`, 2026-12-30)

Audit d'architecture GEN-4. Avant, `UiAssembler.validate()` ne vérifiait que l'unicité des
identifiants : une faute de frappe dans un `ui.json` était ignorée en silence, les types `ListConfig`
et `FormConfig` étaient déclarés dans les `.vue`, `FormField` deux fois avec des écarts (`FormField`
de la fiche, `ListField` de la liste, `ScreenFieldType` en prenant l'intersection), et des clés lues
par le code manquaient aux types (`listConfig.filterByField`, `listConfig.filters`,
`formConfig.fixedFields`).

**Une seule définition : des modèles Pydantic** (`ui_schema.py`, `extra="forbid"`) pour chaque
élément d'un écran — `MenuNode`, `MenuAction`, `PanelConfig`, `ListConfig`, `ColumnConfig`,
`PredefinedFilter`, `RowAction`, `FormConfig`, `FieldRef`, `LayoutNode`, `PanelElement` (les
éléments de `formConfig.fields` forment une union étiquetée : nom de champ seul, référence de
champ, nœud de mise en page, panneau de module), `WidgetParams`, `RelationColumn`,
`DynamicOptionsFilter`, `GridConfig`, `PivotConfig`, `TileConfig`, et `Domain` / `Condition` (un
domaine est vérifié jusqu'à ses opérateurs : `["state", "==", "past"]` est refusé). Ils servent trois
fois :

1. **au démarrage** : `UiAssembler.validate()` → `validate_schema()` vérifie l'arbre **assemblé**
   de tous les modules (chaque fragment inséré y a trouvé sa place, donc son type), et `assemble()`
   l'enveloppe de chaque opération (`UiOperation` : `menu`, `panel`, `path`, `insert`,
   `before_field`…) avant de l'appliquer. Le message dit où (`« ressources_root » › children ›
   « divisions_setting » › panels › « divisions_form » › formConfig › fields › …`), quelle clé,
   propose la plus proche (« Vouliez-vous dire « editableInline » ? ») et liste les clés permises ;
   les branches d'une union (booléen ou domaine) sont réunies en un message. Le chemin nomme le
   module qui a créé le menu ou le panneau ; quand la faute vient d'un autre module (une colonne
   ajoutée à l'écran d'un autre), l'arbre est réassemblé module par module pour nommer **le module
   qui l'a écrite** (seulement en cas d'échec : `ui.py::_culprit`). Coût : une validation par
   ensemble de modules actifs, l'arbre étant mis en cache (`assembled_ui`).
2. **pour les éditeurs** : `ui.schema.json`, à côté, est le JSON Schema 2020-12 produit par ces
   modèles (`python -m backend.app.core.modules.ui_schema`, ou `npm run api:types`) : un fichier est
   une liste d'`UiOperation`, `$defs` décrit chaque élément. Générateur dédié (`_UiJsonSchema`) :
   une clé facultative s'omet, `null` n'est proposé que là où il a un sens (`FieldRef.label`), ni
   titre ni défaut générés.
3. **pour l'interface** : `frontend/src/types/ui.generated.ts` est généré depuis ce JSON Schema par
   `openapi-typescript` (présenté comme les schémas d'un document OpenAPI 3.1, qui SONT du JSON
   Schema) — même outil, même script et même vérification que le contrat de l'API (§ 5.J) ; aucune
   troisième définition. `types/ui.ts` reprend ces types sous leurs noms et y ajoute ce que
   l'interface en fait à l'exécution : **`FieldDef`** (le champ reçu par la fiche, la liste et les
   widgets : schéma du modèle + surcharges de l'écran — `FormField` et `ListField` fusionnés),
   **`FieldType`** (types du registre des widgets ; `ScreenFieldType` retiré), `ListConfig` (+ la
   fiche parente des décorations, posée par le code), `FormElement`. Sur ces types reposent
   désormais `Panel` (types/index.ts, + les droits ajoutés par `/api/ui/menus`), `NotebookNode`
   (menuTree.ts), `TileConfig` et `GuidedMenuNode` (utils/tiles.ts), la configuration de
   `GenericPivot`, `RelationColumn` (utils/relationColumns.ts), `RowAction`, `ProjectedListConfig`
   (utils/listFields.ts) ; `form/formTypes.ts` ne garde que le nœud de mise en page **analysé**
   (`LayoutElement`) et `list/listTypes.ts` les props et évènements de la liste.

**Libellés : une seule clé, `label`** (décision du 2026-12-30). Trois synonymes coexistaient :
`string` (131 occurrences : titre d'un groupe, d'un onglet, d'un séparateur — le nom d'Odoo dans ses
vues), `overrideLabel` (118 : surcharge du libellé d'un champ, d'une colonne, d'une dimension de
tableau croisé) et `label` (56 : colonnes des widgets relationnels, tuiles, champs d'assistant, et
déjà accepté en second recours sur un champ). Odoo écrit `string` partout dans ses vues, mais ici le
modèle déclare ses libellés par `info={"label": …}`, le schéma de l'API les publie sous `label` et
l'interface les lit sous `label` (`FieldDef.label`) : **`label` domine et devient le seul nom**, pour
le titre d'un nœud de mise en page comme pour la surcharge d'un libellé (`null` : aucun libellé, le
widget prend la place, § 15). `title` reste le titre d'un menu, d'un panneau ou d'une tuile. Migrés :
les 249 occurrences des `ui.json` (cinq modules), les mises en page des assistants Python
(`eleves_import`, `sts_import`, `course_placement`, `optimize_timetable`), le front
(`formLayout.ts`, `FormLayoutGrid.vue`, `FormNotebook.vue`, `GenericForm.vue`, `SingleRecordForm.vue`,
`GenericPivot.vue`, `useListColumns.ts`, `relationColumns.ts`) et les tests. `string` et
`overrideLabel` sont retirés des clés traduites (`DISPLAY_KEYS`) ; une ancienne clé est refusée au
démarrage avec la nouvelle (« la clé « overrideLabel » n'existe plus, écrire « label » »). Les
catalogues n'ont pas bougé (mêmes textes : seule la clé change ; références de lignes seulement).

**Clés réellement lues.** Le schéma a été construit en validant les `ui.json` réels et en relisant le
code qui lit chaque objet ; il en a révélé quatre que les types ignoraient : `filterByField`,
`filters` (filtres d'égalité de la liste maître), `fixedFields` (valeurs imposées à une création) et
`resource` / `type` / `emptyText` sur une colonne de widget relationnel (lues par
`Many2ManyOrderedList.vue` et `OwnedRelationField.vue`). Les clés `*Expr` (`readOnlyExpr`,
`invisibleExpr`…) restent acceptées à côté de `readOnly` / `invisible` (compatibilité du § 5.F) ; les
`widgetParams` des champs déclarés par les modèles Python ne passent pas par ce schéma (seuls ceux
des `ui.json`).

**Ajouter une clé** : la déclarer dans le modèle de `ui_schema.py` (avec une `description` si son
sens n'est pas évident : elle devient la documentation du type TypeScript) ; le crochet avant
commit régénère et ajoute au commit les fichiers qui en dépendent (§ 5.J ; `npm run api:types` à la
main sans lui). Exemple (2026-12-30, décision n° 16 du suivi de
l'audit) : `listConfig.autoExpandMaxGroups` (entier ≥ 0, défaut 50), garde-fou de `autoExpandLevel`
— au-delà de ce nombre de groupes affichés ensemble, aucun n'est déplié d'office (§ 15.Z, § 15.AT,
`read_group` avec `expand` au § 5.I).

**Tests** : `backend/tests/test_ui_schema.py` (tous les `ui.json` des modules, chargés ou non, pour
l'enveloppe ; l'arbre assemblé ; schéma commité à jour ; faute de frappe, synonyme retiré, libellé
nul, domaine mal formé, clé d'opération inconnue, module fautif nommé ; aucun synonyme restant),
`frontend/src/types/codegen.test.ts`.

### S. Frontières entre modules : imports, API publiques, routes, règle France, tests (2026-12-30)

Audit d'architecture MOD-4 (points 1 à 5). Le test d'architecture
(`backend/tests/test_architecture.py`) vérifie que les dépendances vont vers le bas : le socle
n'importe aucun module, un module n'importe que lui-même et ses dépendances (`depends` du
manifeste, transitivement), **tests du module compris**. Ce paragraphe rassemble les règles qui lui
permettent de tout voir.

**1. Un modèle métier s'importe depuis son module.** `backend.app.core.models` ne donne que les
modèles du socle (ceux que son `__init__.py` importe : `User`, `ResGroup`, `IrModelAccess`,
`SystemSetting`…). `from backend.app.modules.base_school.models.teacher import Teacher`, jamais
`from backend.app.core.models import Teacher` : l'ancien `__getattr__` de compatibilité (PEP 562)
cherchait le nom dans le registre des modèles, si bien que 328 noms importés par 59 instructions
(tous dans des tests) échappaient au test. Ils ont été réécrits par un script (analyse `ast` des
`from backend.app.core.models import …`, imports dans des fonctions compris, chaque nom envoyé vers
le fichier qui définit sa classe). Le `__getattr__` lève maintenant une `ImportError` (et non
`AttributeError`, que `from … import …` remplacerait par un message sans le chemin) :
« Teacher est un modèle métier : l'importer depuis son module, « from
backend.app.modules.base_school.models.teacher import Teacher »… ». Le test
`test_no_business_model_imported_from_core_models` attrape aussi, sans les exécuter, les imports
écrits dans une fonction, un outil ou un test ignoré (`backend/`, `desktop/`, `tools/`).

**Ordre de chargement.** Importer d'abord un fichier de module (premier import d'un test, `python -m
backend.app.modules.timetable_solver.executor`) commençait l'import du module avant celui du socle,
et l'import circulaire échouait (« partially initialized module »). Le paquet
`backend/app/modules/__init__.py` importe donc `backend.app.core.models` en premier : les modèles du
socle, puis les modules de l'instance dans l'ordre de leurs dépendances (`load_modules`, idempotent ;
pendant `load_modules`, le paquet est déjà dans `sys.modules` et la ligne ne fait rien).

**2. Les noms en `_x` restent privés à leur module.** Un nom dont un autre module a besoin devient
une **API publique** : sans tiret bas, documentée comme telle dans sa docstring. Ainsi
`base_school.models.group` publie `partition_code` (code déterministe d'une partition générée, lu par
les imports SIECLE et STS de `base_school_french`), `find_or_create_specialty_partition` et
`ensure_specialty_class_parts` (assistant des groupes de spécialité de `timetable_preparation`) ; le
socle publie `exclusive_mode.utcnow` et `reports.base.report_stylesheet`. Le test
`test_no_private_name_imported_from_another_module` refuse tout `from <autre module ou socle> import
_x` (le `_` de la traduction n'est pas un nom privé), tests des modules compris.

**Contrôle de droit sur tout un modèle.** `core/access_control.py::require_model_access(db, Model,
operation)` est le contrôle public du socle pour une opération qui porte sur tous les
enregistrements d'un modèle à la fois (score, aide au placement, calcul, remise à zéro, emploi du
temps d'un élève : `require_model_access(db, Course, "read"|"write")`). Il remplace
`timetable_base/models/course_access.py::require_course_access`, que `timetable_solver` importait
sous un nom privé. Règles inchangées (§ 18.F) : lecture permise même avec un domaine, écriture
refusée si le droit porte un domaine, refus si le drapeau d'utilisateur manque.

**Routes en double.** Deux modules peuvent monter leurs routeurs sous le même préfixe. FastAPI ne
refuse pas deux routes de même méthode et même chemin : il sert la première, en silence.
`core/route_guard.py::assert_unique_routes(app)`, appelé par le `lifespan` après
`assert_all_routes_scoped`, refuse le démarrage en nommant les deux fonctions (les noms des
paramètres ne comptent pas : `/x/{id}` et `/x/{name}` sont la même adresse).

**Un espace de noms par module, sans préfixe par module** (décision du 2026-12-30). L'audit
proposait un préfixe tiré du nom du module (`/api/timetable_solver/…`) ; il n'est pas retenu. Les
quatre routes de `timetable_solver` qui partageaient `/api/timetable` avec `timetable_base` sont
passées sous `/api/solver`, où vivaient déjà ses routes du calcul dans le navigateur :
`GET /api/solver/status`, `GET /api/solver/score`, `GET /api/solver/courses/{course_id}/heatmap`,
`POST /api/solver/stop`. `/api/timetable` est resté au seul `timetable_base`, puis s'est vidé : sa
dernière route, l'emploi du temps d'un élève, est devenue une méthode de lecture de l'élève appelée
par `/call/` (décision n° 13, même jour, § 18.F), et `timetable_base` n'a plus de `routes.py`. Pas d'alias des anciennes
adresses : un onglet resté sur l'ancienne interface reçoit un 404 jusqu'à son rechargement, que le
bandeau de nouvelle version propose (§ 15). Aucune ne recouvre une route à paramètre du même
préfixe : celles de `solver_routes.py` ont deux segments (`/{kind}/problem`, `/{kind}/claim`,
`/{kind}/result`, `/lease/…`) ou un nom fixe (`/mode`), et `{kind}` ne capte donc jamais `status`,
`score` ni `stop`. `assert_unique_routes` ne voit que les doublons exacts : `test_route_guard.py`
vérifie, pour ces adresses, la fonction qui les sert vraiment (première route reconnue en entier,
comme Starlette), et qu'aucune route ne reste sous `/api/timetable`.

**3. Ce qui est français et pourtant « socle scolaire ».** Plusieurs notions viennent de
l'Éducation nationale mais vivent hors des modules `*_french`, par choix
([plan_modularite.md](../archive/plan_modularite.md) § 6.5) :

| Notion | Module | Pourquoi |
|---|---|---|
| MEF (module élémentaire de formation), `MefService`, `MefDivision` | `base_school` | C'est la **formation suivie** par un élève et la grille d'enseignements qui en découle : tout établissement a cette notion, sous un autre nom ailleurs. Élèves, classes et services la lisent partout |
| Nomenclatures au format SIECLE (niveaux, régimes, motifs de sortie, liens de parenté, communes, pays…) | `base_school` | Ce sont les **listes de valeurs** des fiches élève et personnel ; leur forme suit SIECLE pour que l'import n'ait rien à traduire, mais leur contenu sert sans lui |
| TRMD (tableau de répartition des moyens par discipline), HSA, ARE, ARA, Pacte, missions particulières | `timetable_preparation` | La synthèse du TRMD lit ces heures **ligne par ligne** avec les heures de service : les isoler obligerait à réécrire la synthèse. C'est le budget d'heures de la préparation de rentrée |

**Règle pour la suite.** Va dans un module `*_french` (`base_school_french` pour les données de
l'établissement, `timetable_french` pour l'emploi du temps) :
- tout ce qui sert à **importer ou exporter avec un outil national** (SIECLE, STS-web,
  ONDE…), y compris les identifiants nationaux propres à ces échanges (UAI, INE, codes STS) ;
- toute **règle réglementaire nouvelle** propre à la France (contrôle de conformité, plafond
  réglementaire, nomenclature imposée). Une notion française déjà au cœur des calculs (ci-dessus)
  reste où elle est ; une nouvelle notion se demande d'abord si un établissement étranger en aurait
  l'équivalent : oui → socle scolaire, non → `*_french`.

**4. Où vit un test.** Un test vit avec **le code qu'il vérifie** :
- les tests du code métier d'un module dans `backend/app/modules/<module>/tests/` (ignorés quand
  l'instance ne charge pas le module, `backend/app/modules/conftest.py`). Le 2026-12-30, 17 fichiers
  ont quitté `backend/tests/` : 13 vers `timetable_base/tests/` (alternances, fermeture des salles,
  modes de composition, contraintes, nom des cours, suppression avec impact, grille horaire,
  demi-pension, rapport « Emploi du temps », sites, aménagements des élèves), 3 vers
  `base_school/tests/` (calendrier des périodes, pays, rattachements datés aux parties de classe),
  `test_teacher.py` vers `timetable_preparation/tests/` (il lit les heures ARE/ARA du module) ;
- `backend/tests/` garde **le socle** (moteur de droits, API générique, import et export, rapports,
  modules, i18n, sécurité, console d'instance…), même quand ses tests prennent des modèles métier
  comme cobayes, et **les tests transverses** : architecture, combinaisons de modules
  (`test_modules_activation.py`), budgets de requêtes, `test_api.py` (API générique, gestes de la
  grille et routes du calcul, sur tout le jeu de modules) et `test_student_without_division.py`
  (il importe `timetable_solver` et `base_school_french`, qu'aucun module ne réunit).

Le test d'architecture s'applique aux tests des modules comme à leur code : un test de
`timetable_base` n'importe ni `timetable_solver` ni `base_school_french`. Ses **données de départ**
peuvent en revanche supposer un module hors de ses dépendances (`School.uai`, ajouté par
`base_school_french`, obligatoire quand il est chargé) : il le déclare par `requires_modules` et il
est ignoré sans lui. Des fichiers de tests partagés restent dans `backend/tests/` et s'importent
depuis les modules (`backend.tests.db_test_utils`). La passe « sans module » de la CI (§ 28.D,
§ 27.K) lance tout cela avec `base_school` et `timetable_base` seulement.

**5. Outils de développement hors de `backend/app`.** Un script de mesure ou de comparaison vit dans
`backend/tools/` (ou `tools/` à la racine pour les outils du dépôt) : `backend/app` est copié tel
quel dans le paquet `.deb` et la distribution Windows, `backend/tools/` jamais. L'outil de comparaison
des moteurs (`backend/tools/compare_solver_engines.py`, importe Timefold dès son chargement) n'a plus
d'exclusion à la main dans `deploy/deb/build_deb.sh` et `desktop/windows/build_windows_package.sh`.
Le dossier `timefold_engine/java_heatmap_hook/` reste en place : il sert en production quand Timefold
est le moteur choisi (décision du 2026-12-29).
