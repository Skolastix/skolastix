[Architecture technique](../architecture.md) › § 18

## 18. Droits et Habilitations Façon Odoo

Modèle réduit par rapport à Odoo (voir plan) : `IrModelAccess` fusionne `ir.model.access` (perms
par modèle) et le domaine par enregistrement (`ir.rule` chez Odoo) en une seule ligne — pas de
modèle séparé, pas de `res.groups.privilege` (organisation d'IHM chez Odoo, pas un niveau de
contrôle en plus). **Aucune ligne pour un modèle = aucun accès, pour quiconque** — le garde-fou par
défaut.

### A. `ResGroup`/`IrModelAccess` (`backend/app/core/models/access.py`)

```
ResGroup(id, name, implied_groups m2m→res_groups [héritage], users m2m→users)
IrModelAccess(id, model [nom de table], group_id, perm_read/write/create/unlink, domain [JSON])
```
Plusieurs lignes pour un même (modèle, groupe) se combinent en **OR** ; une seule ligne **sans**
domaine dans n'importe quel groupe de l'utilisateur suffit à lever toute restriction (elle rend le
OR toujours vrai), même si une autre ligne, elle, porte un domaine restrictif.

### B. Point d'application : `db.skolastix_user_id`

Le drapeau ambiant déjà en place (§15.G/§15.V), posé UNE SEULE FOIS à la frontière HTTP
(`current_db_user`, voir §17.D), lu par `CRUDMixin` :
```python
user_id = getattr(db, "skolastix_user_id", None)
if user_id is None:
    return query   # mode système — absent = aucun filtrage, tout le code interne (cascades,
                    # @constrains, seed, solveur) continue de voir l'intégralité des données
```
**Depuis le lot 0 du chantier import/export (décembre 2026), la lecture est filtrée partout**, et
plus seulement par `read()`/`count()` : un écouteur de session applique les règles à **toute**
lecture de l'ORM, relations et requêtes directes comprises (voir § M). Les contrôles d'écriture
restent ceux de `CRUDMixin`, détaillés ci-dessous.

Filtré/vérifié à **6 points** de `CRUDMixin` (`base.py`) :
- `read()`/`count()` : `_apply_access_read_filter()` — filtre la requête, ou `where(false())` si
  aucun accès (jamais une exception : une liste vide/un total à zéro, pas une erreur HTTP).
- `create()` : `_check_class_access()` — droit `perm_create` sur le modèle, **aucune** évaluation de
  domaine (contrairement à Odoo, un domaine restrictif n'a pas de sens sur un enregistrement qui
  n'existe pas encore).
- `update()`/`delete()` : `_check_instance_access()` — droit `perm_write`/`perm_unlink` sur le
  modèle, ET si un domaine restrictif s'applique, l'enregistrement précis (`self`) doit le
  satisfaire (requête dédiée `filter(cls.id == self.id).filter(clause)`).

`HasUserAccount.update()`/`create()` (§17.A) délèguent à `CRUDMixin` via `super()` — le contrôle
s'applique donc automatiquement, sans code dédié pour Teacher/NonTeachingStaff/Student/Parent.

### C. Langage du domaine — compilateur récursif (`core/access_control.py`)

Notation façon Odoo, préfixée : `['|', (champ, op, valeur), (champ, op, valeur)]`.
```python
['|', ('class_parts.students.user_id', '=', 'user.id'),
      ('divisions.students.user_id', '=', 'user.id')]
```
(cas d'usage validé par un test dédié — "un élève ne voit que ses cours", via `Course.class_parts`/
`Course.divisions`, `Student.class_parts`/`Student.division` (**`Division.students` ajouté à cette
occasion** — cette relation retour n'existait pas). Compilateur récursif classique (dict/tuple →
clause SQLAlchemy) : un chemin pointé (`a.b.c`) devient un `.any(...)` (collection) ou `.has(...)`
(many-to-one) imbriqué par segment, la dernière étape étant une vraie colonne comparée via
l'opérateur (`= != in "not in" > < >= <= like ilike`). Connecteurs logiques `& | !` en notation
préfixée (comme Odoo), parsés par un descente récursive classique sur la liste à plat.

**Valeurs magiques** (`value` d'un tuple) résolues contre l'utilisateur courant au moment de la
compilation — PAS un `eval()` de code arbitraire (contrairement à Odoo) : `user.id`,
`user.group_ids` (groupes effectifs, héritage compris), `user.teacher.id`/`user.student.id`/
`user.non_teaching_staff.id`/`user.parent.id` (relations réciproques ajoutées sur `User`, voir §17.A,
`viewonly=True` — simples raccourcis de lecture, la FK réelle reste portée par l'objet-personne).

Une valeur magique **vide** (`user.teacher.id` pour un utilisateur qui n'est pas enseignant) ne
désigne aucun enregistrement : le terme devient un `NULL` SQL, jamais `champ IS NULL` — ce qui
ouvrirait l'accès à tous les enregistrements où le champ est vide (ex : les élèves sans tuteur).
`NULL` plutôt que faux, pour que ni `!` ni `!=` ne rouvrent l'accès ; l'autre branche d'un `|` garde
son effet. Un `null` écrit explicitement dans la règle garde son sens (« champ vide »).

### D. Nom des enregistrements liés : renvoyé avec chaque ligne (`relation_names`)

**Principe (Odoo).** Le nom d'un enregistrement lié reste visible, jamais ses autres champs — mais
**seulement parce qu'il figure dans une ligne que l'utilisateur a le droit de lire**. Un professeur
que l'utilisateur ne peut pas lire garde donc son nom dans la ligne d'un cours qu'il peut lire ;
un compte sans aucun droit n'obtient aucun nom. Odoo renvoie `[id, display_name]` pour un
many2one et lit ce nom en `sudo`. Mis en place le 2026-12-29 (audit d'architecture, SEC-4,
FRONT-6 point 1, SEP-5 temps 1).

**Historique : la route supprimée.** Jusqu'au 2026-12-29, `GET /api/generic/{ressource}/{id}/display_name`
(`make_display_name_endpoint`, `access_control.get_display_name_unchecked`) lisait en mode système
le nom de **n'importe quel** enregistrement, sur simple identifiant : un compte sans aucun groupe
voyait `total: 0` sur `/students`, mais obtenait « Arthur MOREAU » par
`/students/{id}/display_name`. Contrairement à ce que disait cette section, le front l'utilisait
depuis le 2026-12-23 (`services/displayNames.ts`) pour une valeur absente des options d'un widget,
une requête par valeur (200 requêtes pour regrouper une liste par une relation dont 200 valeurs
manquaient). La route, `get_display_name_unchecked` et `services/displayNames.ts` sont supprimés.

**Le contrat.** Chaque ligne renvoyée par l'API générique (liste, lecture, création, modification,
duplication, résultat d'une méthode qui renvoie des enregistrements, cours renvoyés par la grille)
porte une clé `relation_names` ; **la valeur des champs ne change pas** (`teacher_id: 5`,
`teacher_ids: [1, 2]`), pour ne rien casser du front qui les lit comme des identifiants :

```json
{"subject_id": 3, "teacher_ids": [1, 2],
 "relation_names": {"subject_id": [3, "Mathématiques"], "teacher_ids": [[1, "DUPONT Jean"], [2, "MARTIN Léa"]]}}
```

Une paire `[id, nom]` pour une valeur simple, la liste des paires pour une valeur multiple, comme
Odoo. La paire porte l'identifiant : si l'utilisateur change la valeur dans un formulaire, l'ancien
nom ne s'affiche jamais pour la nouvelle valeur. Écart voulu avec Odoo, qui remplace la valeur
du champ par la paire : nos écrans, la grille, les domaines et les charges utiles lisent tous
`subject_id` comme un nombre, et le changer partout aurait été un chantier à lui seul.
`relation_names` est déclarée dans le schéma de **lecture** (sans quoi la réponse, validée par ce
schéma, la perdrait), avec `hidden` (jamais une colonne ni un champ de fiche) ; elle n'existe pas
dans les schémas de création et de mise à jour.

**Les champs nommés** (`core/api/relation_names.py::relation_fields`, calculé une fois par
modèle) : exactement ceux que le schéma publie avec une `resource` — clé étrangère, champ lié ou
calculé qui déclare `info["resource"]`, vrai many2many (table d'association), champs d'audit
compris. Pas une relation possédée (one2many) : ses lignes sont lues depuis la ressource enfant
(`OwnedRelationField`), avec leur propre nom.

**Les règles de lecture.**
- Les noms des cibles se lisent en **mode système, en lot** : une requête par modèle cible pour
  toute la page (par lots de 500 identifiants), jamais une par ligne, et **pour le seul nom**
  (traduit s'il reprend une valeur livrée par un module, § 28.L).
- Seuls les identifiants présents dans les lignes renvoyées sont nommés ; ces lignes ont déjà
  passé le filtre de lecture de l'utilisateur (§ M). Rien d'autre n'est lisible par ce chemin.
- Un many2many est relu, lui aussi, en mode système **pour ses identifiants**, quand l'utilisateur
  est restreint : le lien (« ce cours a ce professeur ») appartient à la ligne lisible. Sans cela,
  le chargement de la collection, filtré par les règles de la cible, ferait disparaître le
  professeur de la relation. Une relation possédée reste filtrée (§ M). Limite connue, inchangée :
  à l'écriture, `update()` ne rattache que des cibles lisibles ; un lien vers une cible illisible
  n'est ni ajouté ni retiré par le formulaire (SQLAlchemy ne compare qu'avec la collection
  chargée, filtrée).

**Coût.** `generic.py::serialize_records` sérialise les lignes, puis ajoute les noms
(`attach_relation_names`) : une requête par modèle cible et, pour un utilisateur restreint, une
pour relire les lignes et une par many2many — un coût fixe par page, indépendant du nombre de
lignes. Le nom d'une cible peut lire des relations (« 6e A - Allemand » lit la partition et sa
classe) : elles sont chargées en lot avec les cibles, d'après les relations que déclare le modèle
(`_display_name_depends`, § 15.AN). Mesuré sur la base de démonstration (500 lignes) : cours,
12 requêtes et 15 à 25 ms ; élèves, 8 requêtes, 10 ms (55 et 77 requêtes avant les déclarations
`_display_name_depends`). `sqla_to_dict` (un seul enregistrement) passe par le même chemin. Une
boucle qui sérialise plusieurs enregistrements doit appeler `serialize_records`, jamais
`sqla_to_dict` ligne par ligne.

**Projection** (`?fields=`, § 5.H) : seuls les liens demandés sont nommés ; une lecture projetée
sans lien porte `relation_names: {}`.

**Recherche par nom** (`GET /{ressource}/name_search`, § 5.H, 2026-12-30) : le pendant, pour une
liste de choix, de ce qui précède. Elle ne nomme que des enregistrements **que l'utilisateur a le
droit de lire** (filtre de lecture ordinaire, domaine du champ en plus) ; le nom lui-même se lit par
le même chemin (`_read_names` : mode système pour le seul nom, en lot, traduit). Aucun nom d'un
enregistrement illisible ne sort par ce chemin : sans droit de lecture, la réponse est vide.

**Côté front** (`utils/relationNames.ts`) : `relationNamesOf(ligne, champ)` donne les noms par
identifiant. Ils servent :
- aux widgets de relation (`widgets/registry.ts` les passe dans `relation.labels`, lus par
  `useRelationAutocomplete.labelOf`) pour une valeur absente des options (§ 31.E) ;
- au regroupement de `GenericList` (libellé d'un groupe sur une relation, § 15.Z) et au texte
  d'une cellule (`getDisplayValue` : copie, tri, recherche) ;
- au formulaire de modification groupée (noms de la première fiche).
À défaut (valeur choisie dans la session sans nom connu), le libellé est « Élément n° 12 ». Une
valeur choisie par « Rechercher plus… » prend le nom de la ligne choisie (`GenericListModal` émet
les lignes avec les identifiants).

**Tests** : `backend/tests/test_relation_names.py` (contrat, compte sans groupe, professeur
illisible nommé dans un cours lisible, seuls les identifiants des lignes lisibles nommés, coût
indépendant du nombre de lignes et des cibles, déclarations `_display_name_depends` valides) ;
front : `utils/relationNames.test.ts`, `GenericList.groupLabels.test.ts`,
`SearchableSelect.relation.test.ts`, `SearchableMultiSelect.relation.test.ts`,
`widgets/registry.test.ts`.

### E. Garde-fou RPC (`base.py::requires_access`, `generic.py::_check_rpc_access`)

`/api/generic/{resource}/call/{method}` (classe et instance) exécute n'importe quelle méthode
Python du modèle — contourne totalement le CRUD. `@requires_access("read"|"write"|"create"|
"unlink")` marque une méthode comme RPC-appelable ; **refus par défaut (403)** pour toute méthode
non décorée. Nécessaire en plus des contrôles déjà dans `create()`/`update()`/`delete()` :
certaines méthodes RPC (calcul, export, déclenchement du solveur) n'appellent AUCUNE d'elles et y
échapperaient sinon totalement.

💬 **Comparaison avec Odoo** : Odoo n'a **pas** de garde automatique universelle sur ses méthodes
métier personnalisées — il compte sur les appels internes à `write()`/`create()`/`unlink()` (protégés)
et sur des appels manuels explicites à `check_access_rights()` qu'un développeur doit penser à
ajouter. Une méthode métier sans écriture interne et sans vérification explicite n'est donc pas
protégée non plus dans Odoo — le refus par défaut retenu ici est délibérément **plus strict** que le
comportement réel d'Odoo, pas un simple alignement dessus.

### F. Audit des contournements du CRUD (routes du calcul, méthodes appelées par `/call/`)

Les routes du calcul (score, heatmap, solve/stop — sous `/api/timetable/*` jusqu'au 2026-12-30,
aujourd'hui `/api/solver/*`, § 28.S) et celles de `/api/timetable/*` (`reset` et les routes de placement jusqu'à leur
remplacement par des méthodes de `Course`, audit GEN-5, § 15.O bis ; `structures/simulate-change`/`apply-change`
jusqu'à leur suppression, audit SEP-4, § 15.AJ) ne passent jamais par le CRUD générique — deux traitements distincts, selon que la route mute des
données ou non :
- **Gestes qui mutent via `Course.update()`** (placement de la grille) : devenus des méthodes de
  `Course` appelées par `/call/` (GEN-5) ; le cours visé est lu par `Course.read()` (filtre de lecture
  du moteur de droits : un cours hors du domaine de l'utilisateur reste invisible, 404), les autres
  cours d'un geste aussi (`CoursePlacementActions._readable`), et `update()` vérifie le domaine
  d'écriture de chaque cours modifié.
- **Routes sans équivalent CRUD** (`score`, `heatmap`, `solve`, `stop`) et `Course.reset_placements` :
  vérification explicite par le contrôle public du socle
  (`core/access_control.py::require_model_access(db, Course, "read"|"write")`, audit MOD-4 ; avant,
  `timetable_base/models/course_access.py::require_course_access`), qui lève `AccessDeniedError`,
  403 `ACCESS_DENIED`, portant sur le MODÈLE Course et non par enregistrement — ces routes agissent sur **tous** les cours à la fois, jamais
  sur un cours précis. D'où un traitement **dissymétrique entre lecture et écriture** :
  - *lecture* (`score`, `heatmap`) : `perm_read` suffit, un domaine restrictif
    n'est pas appliqué. Ces routes renvoient des agrégats calculés sur l'ensemble des cours — un
    lecteur restreint par domaine voit donc un score global. **Limite assumée**, verrouillée par un
    test pour qu'elle ne change pas par inadvertance ;
  - *écriture* (`stop`, `reset_placements`, calcul) :
    `perm_write` **ne suffit pas** s'il est assorti d'un domaine. Un domaine signifie « vous pouvez
    écrire sur CE sous-ensemble », or ces routes ne savent pas se restreindre à un sous-ensemble :
    les laisser passer ferait déborder l'écriture hors du domaine, exactement ce que le domaine
    interdit. Refus (403) plutôt qu'une écriture qui déborde. Détection via
    `access_domain_clause()` — `clause is None` ⟺ droit total, donc une seule ligne
    `ir_model_access` sans domaine (même venue d'un autre groupe) suffit à autoriser l'action,
    cohérent avec la combinaison en OR appliquée partout ailleurs.

`require_model_access` est par ailleurs **fail-closed sur le drapeau `db.skolastix_user_id`
absent** (`RuntimeError`), contrairement au reste du moteur de droits (`base.py`,
`generic.py::_check_rpc_access`) qui traite cette absence comme un mode système légitime. La
différence tient au point d'appel : ces fonctions-là sont aussi traversées par du code interne
(seed, cascades, `@constrains`, solveur), qui doit voir toutes les données ; celle-ci n'est appelée
que depuis des routes HTTP ou des méthodes appelées à distance (`/call/`), où `current_db_user` a
nécessairement déjà posé le drapeau (dépendance de routeur, garantie au démarrage par §18.K). Un drapeau absent ne peut donc y signaler qu'un
câblage cassé — cas où laisser passer une remise à zéro de tous les cours serait le pire des
comportements.

⚠️ Ce fail-closed n'a été rendu possible qu'en corrigeant d'abord les **suites de tests HTTP**
(`test_api.py`, `test_generic.py`), qui substituaient `current_db_user` par `lambda: None` : elles
s'exécutaient donc intégralement en mode système, moteur de droits désactivé, et ne validaient rien
du comportement réel des routes vis-à-vis des droits. Elles posent désormais un vrai utilisateur
admin via `db_test_utils.make_admin_user_override()` (même amorçage qu'en production,
`init_db.seed_admin_access`). Un seul test a changé de résultat, et il était révélateur :
`test_generic_dynamic_method_execution` attendait `200` sur un appel RPC à une méthode **non
décorée** `@requires_access` — il ne passait que parce que le garde-fou RPC (§18.E) était inopérant
en mode système. Attendu corrigé à `403`, qui est le comportement réel pour tout utilisateur
authentifié, admin compris.

**Limite connue, documentée plutôt que dissimulée** : les `db.query()`/`db.execute()` internes aux
modèles (cascades, `@constrains`, propriétés `@exposed` type synthèse TRMD) tournent "en système"
par construction — pas de risque nouveau pour ce cas. Une méthode `@exposed`/RPC qui retournerait
elle-même des données agrégées d'un AUTRE modèle échapperait, elle, au filtrage ligne par ligne —
hors du périmètre "droits par modèle" retenu ici (pas de droit au niveau champ).

**Emploi du temps effectif d'un élève** : dernière route de `timetable_base`
(`GET /api/timetable/students/{id}/timetable`, fichier `timetable_routes.py`), devenue le
2026-12-30 (décision n° 13 du suivi de l'audit) une **méthode de lecture** de l'élève,
`Student.timetable`, ajoutée par l'extension `StudentTimetable` (`timetable_base/models/student.py`)
et appelée par le mécanisme générique (`POST /api/generic/students/{id}/call/timetable`). Contenu
inchangé (date, élève, morceaux). Droits inchangés, désormais pris en charge par l'appel
générique : l'élève est lu par `Student.read()` (filtre de lecture, 404 `NOT_FOUND` hors de portée
ou sans droit de lecture des élèves), `@requires_access("read")` exige le droit de lecture de
`students`, et la méthode vérifie `require_model_access(db, Course, "read")` (agrégat sur les cours,
comme le score : un domaine de lecture des cours n'est pas appliqué). Le module n'a plus de route
propre (plus de `routes.py`) et `/api/timetable` n'a plus aucune route — vérifié par
`test_route_guard.py::test_plus_aucune_route_sous_api_timetable`. Effet du `POST` d'une méthode sur
une lecture : comme toute méthode appelée à distance (`ensure_related_record`, par exemple), l'appel
est traité en écriture par les garde-fous de la requête — refusé quand le jeton d'écriture envoyé
est périmé (409 `WRITE_TOKEN_STALE`, `database.py::check_write_token`, § 15.AU) ou que la base a
changé dans un autre onglet (`apiFetch`, § 16) ; l'interface recharge alors ses données, et
l'emploi du temps de l'élève est relu au rechargement des cours.

**Routes de changement de structure** (`simulate-change`, `apply-change`) : **supprimées** (audit
d'architecture du 2026-12-29, SEP-4). La règle qu'elles orchestraient depuis l'interface — retirer de
la grille les cours placés qui utilisent une ressource supprimée — est dans le `delete()` des
modèles, en une transaction, et son impact passe par la confirmation générique (409) : voir § 15.AJ,
« Suppression avec impact ». Leurs écarts (personnel non enseignant oublié par `apply-change`,
`diagnostic_history_id` à 42 en dur) disparaissent avec elles.

### G. Amorçage structurel (`init_db.py::seed_admin_access`)

Groupe "Admin", droits complets sur **tous** les modèles — tables ORM réelles
(`Base.registry.mappers`, comme `MODEL_MAP` dans `generic.py`) **et** ressources virtuelles
(`TransientModel`, ex: `WizardCourseGeneration`, `TrmdLine` — jamais dans `Base.registry.mappers`,
qui ne connaît que les classes mappées sur une vraie table). Découverte par parcours, pas une liste
écrite à la main : tout futur modèle est couvert automatiquement. Un test dédié
(`test_access_control.py::TestAdminSeedCoverage`) échoue si un modèle (réel ou virtuel) n'a pas sa
ligne — le vrai garde-fou est ce test, pas la mémoire du développeur. `ir_model_access`/`res_groups`
sont eux-mêmes mappés, donc inclus par la même boucle.

⚠️ **Deux pièges rencontrés en vérifiant en conditions réelles** (aucun des deux détecté par
`pytest` seul — la raison précise pour laquelle la vérification `curl`/navigateur reste obligatoire
en plus des tests) :
1. Le compte de démonstration (`demo@skolastix.app`, voir §17) n'était initialement rattaché à
   AUCUN `ResGroup` — dès que le moteur de droits est devenu actif sur `app_router`, ce compte se
   serait retrouvé sans aucun accès. Corrigé dans `init_demo.py` : ajouté explicitement au groupe
   "Admin" au moment du seed.
2. **Découverte incomplète des `TransientModel` en dehors du process applicatif normal** :
   `backend/app/core/models/__init__.py` n'importe pas TOUS les fichiers du paquet (`wizard_course_
   generation.py`/`trmd_synthesis.py` n'y sont jamais réexportés — seul `generic.py`, via son
   parcours `pkgutil.iter_modules` au chargement du process API, les importe réellement). Résultat :
   lancé comme script autonome (`python -m backend.app.demo.init_demo`, le flux normal de reseed —
   voir §17), `TransientModel.__subclasses__()` ne voyait PAS ces deux classes (jamais exécutées),
   donc aucune ligne `ir_model_access` générée pour elles — deux entrées de menu (génération des
   cours, TRMD) invisibles même pour Admin dès que le lot 4bis (filtrage du menu, voir H) est devenu
   actif. Ce test `pytest` passait pourtant : la suite de tests importe `generic.py` ailleurs dans
   la même session process, ce qui déclenche accidentellement la découverte complète pour TOUS les
   tests suivants — masquant exactement le chemin qui casse en usage réel (le script `init_demo.py`
   seul, sans jamais importer `generic.py`). Corrigé : `seed_admin_access()` reproduit désormais le
   même parcours `pkgutil.iter_modules` que `generic.py`, au lieu d'un simple `import backend.app.
   models`.

### H. Filtrage du menu par droits, lecture seule automatique (`ui_endpoints.py::filter_menu_for_user`)

`GET /api/ui/menus` exige désormais `Depends(current_db_user)` (route dédiée, pas au niveau routeur
— voir `main.py`) : le menu dépend de l'identité, il ne peut plus être une simple lecture de fichier
statique. Filtrage **bottom-up** de l'arbre `ui.json`, appliqué après `validate_menu_ids` :
- **Nœud intermédiaire** (`children`) : affiché seulement si au moins un enfant filtré subsiste.
- **Feuille `panels`** : affichée seulement si l'utilisateur a un droit de **lecture** sur **chaque**
  `resourceKey` référencé par ses panels — un panel sans `resourceKey` (`TimetableGrid`,
  `PreferenceGrid`, `PeriodTransitionManager`) n'est jamais gatable, toujours affiché par défaut.
  Chaque panel avec `resourceKey` reçoit en plus `panel.access.readOnly` (pas de droit
  d'**écriture** sur cette ressource).
- **Feuille `action`** (ex: "Générer les cours") : affichée seulement si l'utilisateur a un droit
  d'**écriture** (pas juste lecture) sur son `resourceKey` — une action est par nature une opération
  de mutation, pas une simple consultation.
- **Balise `"groups": ["Nom de ResGroup", ...]`**, sur N'IMPORTE QUEL nœud (intermédiaire ou
  feuille) : condition **supplémentaire**, pas un remplacement des règles ci-dessus — l'utilisateur
  doit appartenir à au moins un des groupes nommés (héritage `implied_groups` compris,
  `resolve_effective_group_objects()`) pour que la branche entière soit affichée. Comparaison par
  **nom** de groupe (`ResGroup.name`), pas par id — un fichier `ui.json` statique référence un nom
  stable, jamais un id qui varierait d'une base à l'autre.

**Frontend** (`App.vue::accessAwareListConfig`/`accessAwareFormConfig`) : aucun nouveau composant —
`panel.access.readOnly` est fusionné dans les flags `listConfig`/`formConfig` déjà existants
(`editableInline`/`disableAdd`/`disableDelete` — architecture.md §15.E ; `editableForm`/`deletable`
— déjà supportés par `GenericForm.vue`, découverts en cherchant un mécanisme réutilisable plutôt que
d'en écrire un nouveau, conformément à la règle projet). Le filtrage lui-même se fait **côté
serveur** : une branche non autorisée n'est jamais envoyée au navigateur, pas juste masquée en CSS.

⚠️ Limite assumée : `filter_menu_for_user` réévalue les droits de chaque `resourceKey` à chaque
appel de `/api/ui/menus` (rechargement de page) — négligeable pour le nombre de menus actuel, à
surveiller si l'arbre grossit beaucoup.

### I. `read()` vs `browse()` — recherche et désignation (`base.py::browse`)

Il y a **deux façons de demander des enregistrements**, et elles doivent échouer différemment :

| | Question posée | Comportement |
|---|---|---|
| `read(db, domain=…)` | « les classes que j'ai le droit de voir » | filtrage **silencieux** — le filtrage EST le résultat attendu |
| `browse(db, ids)` | « les enregistrements 12, 45 et 78 » | **`AccessDeniedError`** dès qu'un seul manque |

Sur une recherche, en recevoir 3 sur 8 est la bonne réponse. Sur une désignation, l'appelant a
nommé ce qu'il voulait : en recevoir moins **sans le savoir** produirait un résultat incomplet
d'apparence complète — un PDF amputé de deux classes qui s'imprime et se distribue, un export
tronqué, un traitement par lot qui en oublie la moitié. C'est un pire mode de défaillance qu'un
refus, parce qu'il est indétectable côté appelant.

C'est la distinction `search()`/`browse()` d'Odoo, où elle vit également dans l'ORM et non dans un
contrôleur : la placer dans un endpoint en ferait une habitude locale que le prochain endpoint
oublierait. `browse()` ne contourne rien et n'ajoute aucun contrôle — elle passe par `read()`, donc
par le moteur de droits — elle compare seulement **ce qui a été demandé à ce qui a été obtenu**.

Trois choix de conception :
- **Ne dit jamais QUEL identifiant a échoué**, ni s'il est inexistant ou hors domaine — même
  politique que le 404 de l'API générique sur un identifiant unique, qui refuse déjà de confirmer
  l'existence d'un enregistrement non lisible. Ne divulgue donc rien de plus que l'existant :
  interroger les identifiants un par un donne déjà la même information via les 404.
- **Lève `AccessDeniedError`, jamais une exception HTTP** : c'est la couche modèle, le statut
  appartient à l'appelant (voir §18.J).
- **Rend l'ordre DEMANDÉ**, pas `__default_order__` : sur un lot désigné (imprimer des classes dans
  l'ordre coché), c'est l'ordre de l'appelant qui fait foi. Même comportement qu'Odoo.

⚠️ L'endpoint liste garde son `?ids=` **silencieux** : il y sert à filtrer sur un champ dérivé
calculé côté client (voir `generic.py::make_list_endpoint`), c'est une recherche déguisée, pas une
désignation. `browse()` s'adresse aux nouvelles lectures par désignation — l'endpoint d'impression
PDF en premier.

### J. Traduction HTTP des exceptions métier (`core/error_handlers.py`) et enveloppe d'erreur unique (`core/errors.py`)

La couche modèle ne connaît pas FastAPI : `base.py` lève `ValueError`, `AccessDeniedError`,
`UnsupportedOperationError`… jamais `HTTPException`. `register_exception_handlers(app)` (appelé
depuis `main.py`) fait la traduction **une fois pour toutes les routes**.

**Une seule enveloppe** (audit d'architecture SEP-6 point 4, 2026-12-30). Toute réponse en échec de
l'API, quelle que soit la route ou le module, a la même forme :

```json
{"code": "PLACEMENT_CONFLICT", "message": "Conflit : …", "details": {"conflicts": […], "course": {…}},
 "detail": "Conflit : …"}
```

- `code` : identifiant stable, en majuscules, que l'interface reconnaît sans lire le texte ;
- `message` : phrase lisible, **traduite** dans la langue de l'utilisateur (`gettext` au moment de la
  réponse, comme avant) ;
- `details` : données structurées propres au code (`{}` sinon) ;
- `detail` : **clé de transition**, égale au message, pour un client pas encore migré (scripts,
  tests de bout en bout). L'interface du dépôt ne la lit plus ; elle pourra disparaître.

Avant, `detail` prenait cinq formes (texte, `{code}`, `{code, message}`, `{confirmation_required}`,
liste de Pydantic), et un même chevauchement donnait 400 sans liste par le PATCH générique, 409 avec
`conflicts` par la route de la grille.

**Classe de base `AppError(message, code=…, details=…)`** (`core/errors.py`). Une exception métier en
hérite et nomme son code une fois pour toutes ; le statut HTTP vient de la **déclaration** du code.
Sans message, la description du code sert de message. Une route peut aussi lever
`AppError(message, code=…, details=…)` directement (ex. `SOLVE_LEASE_LOST`, avec
`details.taken_by_name` et `details.taken_at`). `RecordNotFoundError` (404 `NOT_FOUND`) et
`ConfirmationRequiredError` (409 `CONFIRMATION_REQUIRED`, `details.confirmation_required` : la
confirmation à l'enregistrement et la suppression avec impact, § 33.F et § 15.AJ) sont fournies par
le socle. Une `AppError` peut rester une `ValueError` (`PlacementConflictError(AppError, ValueError)`) :
Starlette choisit le gestionnaire le plus spécifique dans l'ordre du MRO, donc celui d'`AppError`.

**Codes déclarés** (`declare_error_code(code, statut, description)`, comme `declare_setting`) : chaque
module déclare les siens, à côté de l'exception ou de la route qui les lève ; `declared_error_codes()`
en donne la liste, qui documente le contrat d'API (SEP-3). `tests/test_error_codes.py` vérifie que
toute sous-classe d'`AppError` a un code déclaré et que tout code écrit en toutes lettres dans le
source (`detail={"code": …}`, `code="…"`, `error_response(…, "…")`) l'est ; le gestionnaire journalise
en plus un code non déclaré. Codes livrés :

| Code | Statut | Déclaré par | Quand |
|---|---|---|---|
| `VALIDATION_ERROR` | 400 / 422 | socle | `ValueError` (validation métier, convention du projet) ; erreurs de Pydantic (422) avec `details.fields` ; bornes `min`/`max` déclarées (`FieldValidationError`, 400, avec `details.fields`, § 5.L) |
| `INTEGRITY_ERROR` | 400 | socle | contrainte SQL (clé étrangère, `NOT NULL`…) — message générique, le SQL est journalisé, jamais renvoyé |
| `UNIQUE_VIOLATION` | 400 | socle | règle d'unicité violée (`UniqueViolationError`, § 5.K) : message de la règle `_unique`, ou tiré des libellés des champs ; `details.constraint`, `details.columns` |
| `ACCESS_DENIED` | 403 | socle | `AccessDeniedError` (moteur de droits, `browse()`, `require_model_access`) |
| `UNSUPPORTED_OPERATION` | 405 | socle | `UnsupportedOperationError` (opération interdite sur ce modèle) |
| `CONFIRMATION_REQUIRED` | 409 | socle | effets à confirmer avant d'écrire (`details.confirmation_required`) |
| `WRITE_TOKEN_STALE` | 409 | socle | jeton d'écriture périmé (`database.py::check_write_token`) |
| `MODULE_INACTIVE` | 403 | socle | route ou méthode d'un module désactivé dans cette base |
| `INTERNAL_ERROR` | 500 | socle | toute autre exception : un bug (rien de l'exception dans la réponse) |
| `NOT_AUTHENTICATED`, `MASTER_IDENTITY_FORBIDDEN`, `WRONG_DATABASE_FOR_LOCAL_IDENTITY`, `NOT_PROVISIONED`, `USER_INACTIVE`, `PASSWORD_CHANGE_REQUIRED` | 401 / 403 | socle (`errors.py`, `database.py`) | identité et compte (l'interface redirige selon le code) |
| `DATABASE_REQUIRED`, `DATABASE_UNKNOWN` | 428 / 404 | socle (`db_registry.py`) | base de l'onglet absente ou inconnue (retour au sélecteur) |
| `DATABASE_UPGRADE_REQUIRED`, `DATABASE_UPGRADE_FAILED` | 503 | socle (`modules/upgrade.py`) | base indisponible |
| `CROSS_ORIGIN_REFUSED` | 403 | socle (`csrf.py`) | requête d'une autre origine |
| `SOLVE_IN_PROGRESS`, `SOLVE_LEASE_STALE` | 423 / 409 | socle (`exclusive_mode.py`) | écriture pendant un calcul ; calcul sans nouvelles (confirmation, § 9.K) |
| `PRINT_QUEUE_FULL`, `PRINT_TIMEOUT`, `PRINT_ENGINE_ERROR` | 503 / 504 / 500 | socle (`pdf/pool.py`) | impression |
| `PLACEMENT_CONFLICT` | 409 | `timetable_base` (`course.py`) | chevauchement strict (`details.conflicts`, `details.course`), § 15.O bis |
| `COMPOSITION_ERROR` | 400 | `timetable_base` | composition de cours invalide |
| `SOLVE_LEASE_LOST`, `SOLVE_LEASE_REQUIRED`, `SOLVER_ENGINE_OUTDATED`, `SOLVE_RESUME_FORBIDDEN`, `SOLVE_STOP_FORBIDDEN` | 409 / 422 / 409 / 403 / 403 | `timetable_solver` | calcul dans le navigateur (SEP-1, § 9.K) |
| `HEATMAP_UNAVAILABLE` | 500 | `timetable_solver` | aide au placement impossible — message générique, cause au journal |
| codes dérivés du statut : `BAD_REQUEST`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `CONFLICT`, `PAYLOAD_TOO_LARGE`, `UNPROCESSABLE`, `LOCKED`, `PRECONDITION_REQUIRED`, `TOO_MANY_REQUESTS`, `NOT_IMPLEMENTED`, `BAD_GATEWAY`, `SERVICE_UNAVAILABLE`, `GATEWAY_TIMEOUT` | — | socle | `HTTPException` levée sans code |

**Les autres erreurs y sont ramenées** : une `HTTPException` garde son code (`detail={"code": …,
"message": …}`, les autres clés allant dans `details`) ou en reçoit un dérivé de son statut, avec ses
en-têtes (`X-Write-Token` du 409 `WRITE_TOKEN_STALE`) ; levée sans texte, la description du code
remplace la formule anglaise de Starlette. `UNAUTHORIZED` (401 sans code, ex. mot de passe incorrect)
est distinct de `NOT_AUTHENTICATED` (session absente), qui seul renvoie l'interface à la connexion.
Les deux middlewares qui répondent eux-mêmes (`csrf.py`, `upload_limits.py`) passent par
`error_response(statut, code, message)`. `UnknownDatabaseError`, dernier rempart de `db_registry`, est
un 404 `NOT_FOUND` et non `DATABASE_UNKNOWN` : ce code-là renvoie l'interface au sélecteur de base,
ce qui n'a de sens que pour la base de l'onglet. Le mécanisme `HTTP_EXCEPTIONS` des modules (liste
`(exception, statut)`) a disparu : les exceptions des modules héritent d'`AppError`.

**Erreurs de validation de Pydantic, en clair** (2026-12-26). Une requête dont le corps ne respecte
pas le schéma (champ obligatoire absent, texte à la place d'un nombre…) produisait la réponse brute
de FastAPI, une liste `{loc, msg, type}`, que l'interface affichait telle quelle : « body.name :
Field required ». `request_validation_error_handler` la remplace par une phrase par champ, dans la
langue de l'utilisateur, avec le **libellé** du champ (« Le champ « Nom du site » est obligatoire. ») :
le modèle est retrouvé d'après le chemin (premier segment qui est une ressource, `MODEL_MAP`), le
libellé est le `title` de son schéma (`info["label"]`, traduit), le message dépend du `type` de
l'erreur Pydantic 2 (`missing`, `int_parsing`, `string_too_long`, `greater_than_equal`…, repli
générique). Code `VALIDATION_ERROR` : `message` porte ces phrases (une par ligne), que l'interface
affiche sans transformation ; `details.fields` les donne champ par champ (`[{field, label,
message}]`), que la fiche place sous leurs champs (§ 15.AX, « Refus du serveur ») ; le détail
technique de Pydantic reste sous `details.errors`. Les bornes `min`/`max` déclarées dans l'`info` des
champs, vérifiées par `CRUDMixin.create()`/`update()` (§ 5.L), refusent avec la même forme
(`FieldValidationError`, 400, `details.fields`, mêmes phrases « doit valoir au moins / au plus »).
Tests : `backend/tests/test_validation_errors.py`, `test_error_handlers.py`, `test_field_bounds.py`.

**Tout le reste remonte en 500, avec sa traceback** (au journal ; la réponse est l'enveloppe
`INTERNAL_ERROR`, sans rien de l'exception). C'est le point de la centralisation. Chaque
endpoint générique répétait auparavant la même cascade de branches, terminée par un `except
Exception` fourre-tout qui transformait n'importe quelle exception en **400** : un `AttributeError`,
un `KeyError`, une erreur SQLAlchemy — c'est-à-dire un **bug serveur** — était annoncé au client
comme « votre requête est invalide », sans trace dans les logs, sans 500 pour la supervision, avec
le texte de l'exception interne renvoyé tel quel. Les vrais défauts se déguisaient en erreurs de
saisie. C'était particulièrement critique sur les endpoints RPC (`/call/{method}`), qui exécutent du
code métier arbitraire — donc la source la plus probable de vrais bugs.

Conséquence directe : `create`/`update`/`delete`/`defaults`/`call` n'ont plus **aucune** traduction
d'exception. `instance_call` conserve un `except Exception: db.rollback(); raise` — il re-lève au
lieu de traduire, le rollback explicite documentant qu'aucune transaction à moitié écrite ne doit
survivre à cet endpoint (`get_db` en ferait un de toute façon).

**Jamais de pile d'appels dans une réponse** (audit d'architecture du 2026-12-29, MOD-4). La pile
d'appels va au journal (`logger.exception`), le navigateur reçoit un message générique. Le dernier
écart était l'adaptateur Timefold de l'aide au placement
(`timefold_engine/course_placement_adapter.py::calculate_course_heatmap`) : en cas d'échec du code
Java, il répondait 200 avec `{"error": …, "traceback": …}`, que le front prenait de surcroît pour une
aide au placement. Il journalise maintenant l'erreur et lève `HeatmapUnavailableError`
(`engine_protocol.py`, code `HEATMAP_UNAVAILABLE` déclaré par le module `timetable_solver`), traduite
en 500 dans l'enveloppe ; le front affiche alors « aide indisponible » (`fetchCourseHeatmap` rend
`null`). Le code Java (`java_heatmap_hook/`) n'est pas modifié (décision du 2026-12-29). Tests :
`timetable_solver/tests/test_solver.py::test_calculate_heatmap_java_propagates_errors_instead_of_swallowing_them`,
`test_heatmap_failure_reaches_the_browser_as_a_generic_error`.

Tests de contrat de l'enveloppe : `backend/tests/test_error_handlers.py` (chaque type d'erreur produit
l'enveloppe attendue), `test_error_codes.py` (codes déclarés) ; côté front, `services/apiError.test.ts`
(§ 15.AU).

⚠️ Exception délibérée : `make_onchange_endpoint` garde son `except Exception` et répond **200**
avec `{"status": "error", "message": …, "diff": {}}`. Un onchange qui échoue ne doit pas bloquer la
saisie en cours — contrat distinct, assumé, pas un oubli du nettoyage.

`ValueError` comme erreur de validation métier n'est pas une interception opportuniste : c'est la
convention explicite du projet, déjà énoncée dans la docstring d'`AccessDeniedError` (« plutôt que
le 400 générique réservé aux erreurs de validation métier »).

### K. Garde-fou de portée des routes, vérifié au démarrage (`core/route_guard.py`)

Le moteur de droits ne s'active que si `db.skolastix_user_id` est posé, ce que seul
`current_db_user` fait, à la frontière HTTP (§18.B). Conséquence directe : **un routeur monté sans
cette dépendance ne plante pas — il répond normalement, en mode système, avec l'intégralité des
données.** `read()` croit alors être appelé par du code interne (seed, cascades, solveur) et ne
filtre rien. Aucune erreur, aucun log : le seul type de défaillance qui ne se découvre jamais à
l'usage.

`assert_all_routes_scoped(app)`, appelé dans le `lifespan` de `main.py`, refuse le démarrage si une
route n'est ni authentifiée ni explicitement dispensée. Trois issues possibles pour une route :

| Portée | Marqueur | Ce que ça couvre |
|---|---|---|
| Données d'une base | `Depends(current_db_user)` | moteur de droits complet — toutes les routes applicatives |
| Administration d'instance | `Depends(require_instance_session)` | agit sur des bases, pas sur des lignes : identité vérifiée, moteur de droits sans objet |
| Aucune | `@system_scoped("raison")` | l'authentification elle-même + healthcheck + sélecteur de base |

**Conception : liste blanche d'exceptions, pas liste de zones à protéger.** Une première version
énumérait les préfixes applicatifs à contrôler (`/api/generic`, `/api/timetable`…) — rejetée, elle
reproduisait exactement le problème qu'elle prétendait résoudre (on oublie d'y ajouter le préfixe
suivant, et l'oubli est de nouveau silencieux). Ici, **toute** route est concernée par défaut et la
dérogation se déclare sur la route elle-même : il n'existe aucune liste centrale à tenir à jour, et
ajouter un routeur sans dépendance de portée fait échouer le démarrage en le nommant.

L'argument `reason` de `@system_scoped` n'est pas décoratif : c'est ce qu'on relit en audit, et
`test_route_guard.py` vérifie à la fois **la liste** des dérogations (en ajouter une casse le test
— acte délibéré, pas une ligne qui passe en revue) et le fait que chacune soit motivée.

Le parcours de l'arbre de dépendances est **récursif** : une dépendance posée par
`include_router(dependencies=[...])` et une dépendance d'endpoint se retrouvent au même endroit,
mais `current_db_user` peut aussi être atteint indirectement (il dépend lui-même de
`require_instance_session` et `get_db`). Un parcours du premier niveau seul donnerait des faux
positifs sur les 800+ routes de `generic.py`, qui ne déclarent que `Depends(get_db)` et tiennent
leur protection du niveau routeur.

État à la mise en place : 826 routes protégées par `current_db_user`, 7 par
`require_instance_session`, 10 dispensées (authentification, `/`, `/api/instance/databases`).
**Depuis le lot sécurité (§24) : 9 dispensées** — `/api/instance/databases` a été supprimée au
profit de `my-databases`, qui exige une session.
`GET /test-openapi` — vestige de debug qui exposait le schéma OpenAPI complet et les tracebacks —
a été supprimé à cette occasion plutôt que marqué.

💬 **Comparaison avec Odoo** : Odoo n'a pas d'équivalent, parce qu'il n'en a pas besoin — le
contrôle y est porté par l'ORM (`_read` applique les `ir.rules` quel que soit l'appelant), pas par
le routage. La contrepartie du choix retenu ici (point d'application au niveau `read()`, §18.B) est
précisément qu'il dépend d'un câblage de routage correct — ce garde-fou est ce qui rend ce câblage
non-oubliable.

**Routes `async def` et session SQL** (audit d'architecture du 2026-12-29, BACK-8 point 2). Une route
`async def` s'exécute **sur la boucle d'événements** du worker : tant qu'elle fait un travail
synchrone, aucune autre requête de ce worker n'avance, pour aucun établissement. Une route `def` est
exécutée par FastAPI dans un fil à part. La session SQLAlchemy étant synchrone, `create_database`
figeait tout le worker environ 3 s (création de la base, modules, données de départ) et
`password_reset_request` faisait son SQL sur la boucle : les deux sont passées en `def`.
`generate_report` lisait aussi les modules inactifs sur la boucle avant ses `run_in_threadpool` :
corrigé. Règle vérifiée par `tests/test_async_routes.py`, sans liste d'exceptions : dans une route
`async def`, la session reçue par `Depends(get_db)` ne sert **que** d'argument à
`run_in_threadpool(...)` (seul `db.get_bind()`, qui ne parle pas à la base, est toléré), et aucune
session n'est ouverte à la main (`sessionmaker_for`, `Session(...)`) hors de `run_in_threadpool`.
Le test vérifie aussi qu'il voit bien les routes concernées (rapports, assistant IA) et qu'il
attrape une route fautive fabriquée pour l'occasion. Une route `async` ne se justifie que par une
attente réelle (fournisseur d'identité, assistant IA, pool d'impression) ; sinon, `def`.

### L. Groupes système protégés, groupe "Consultation", dernier administrateur

`ResGroup.is_system_generated`/`IrModelAccess.is_system_generated` (bool, défaut `False`) — même
patron que `Partition.is_system_generated`/`ClassPart.is_system_generated` (§15, `models/group.py`) :
un objet créé par le seed (`init_db.py::seed_admin_access`/`seed_readonly_access`) n'est ni
renommable ni supprimable. `create()`/`update()` protègent le champ lui-même par un sentinel
`_system_write` (poppé du dict, jamais atteignable depuis un payload API filtré par `clean_payload`)
— même convention que `Partition.special_type` ; les `INSERT` bruts du seed contournent de toute
façon `CRUDMixin`, donc n'ont pas besoin de ce sentinel, seule la colonne compte pour eux.

**Carve-out volontaire sur `ResGroup`, absent sur `IrModelAccess`** : un groupe système protège sa
propre structure (`name`, `implied_group_ids`…) mais laisse `user_ids` (l'appartenance) librement
modifiable — `instance_endpoints.py::create_database` en dépend déjà pour rattacher l'admin désigné
d'une nouvelle base au groupe "Admin" via un simple `admin_group.update(db, {"user_ids": [...]})`.
Une ligne `ir_model_access`, elle, n'a pas d'équivalent "appartenance" à faire évoluer : protégée
dans son intégralité.

**Groupe "Consultation"** (`seed_readonly_access`, miroir de `seed_admin_access` — factorisé via
`_all_tablenames()`) : lecture seule sur tous les modèles, à L'EXCEPTION de
`SECURITY_SENSITIVE_TABLENAMES` (`users`, `user_identity_providers`, `res_groups`,
`ir_model_access`, `password_reset_tokens`) — **aucune** ligne `ir_model_access` n'est créée pour ces
tables, donc aucun accès du tout (même principe "aucune ligne = aucun accès" que partout ailleurs,
§18), pas seulement une restriction en écriture. Un simple consultant en lecture seule sur le reste
de la base ne doit pas pouvoir lister les comptes, leurs emails, ni la configuration des droits.
Conséquence gratuite : `filter_menu_for_user` (§18.H) masque déjà, sans code dédié, toute la section
de menu "Comptes & droits" (voir plus bas) à un membre de Consultation.

**Groupes fonctionnels du socle « Export de données » et « Import de données »** (chantier
import/export, § 29) : déclarés par `core/security.json` (clé `groups`, comme un module déclare les
siens), donc groupes système. `compute_rights` les fait impliquer par Admin (constantes
`EXPORT_GROUP`, `IMPORT_GROUP` de `core/modules/security.py`). Le contrôle se fait par
`access_control.user_has_group(db, nom)`, héritage compris, toujours **en plus** des droits sur le
modèle. `sync_rights` ignore désormais une implication vers un groupe hors d'une synchronisation
partielle (`only_groups`) au lieu d'échouer.

**Dernier administrateur — trois chemins indépendants, trois points d'application** (`_admin_group`,
`access.py`, cherche le `ResGroup` nommé "Admin") :
- `ResGroup.update()` : après délégation à `super()` (donc la nouvelle collection déjà appliquée),
  `if instance.name == "Admin" and not instance.users: raise ValueError(...)` — vide le groupe via
  `user_ids`.
- `User.update()` : si `group_ids` fait partie de la requête, revérifie `_admin_group(db).users`
  après délégation — retire le groupe depuis le côté utilisateur.
- `User.delete()` : avant délégation, si `self` est l'UNIQUE membre du groupe "Admin", refuse — couvre
  aussi la suppression indirecte via `HasUserAccount.delete()` (§17.A, un `Teacher`/`Student` lié).

⚠️ **Piège du dict `vals` muté en place, trouvé en écrivant le test correspondant** : `CRUDMixin.
update()` retire ("pop") les clés de relation collection (dont `group_ids`) du dict `vals` PENDANT
son propre traitement — `vals` étant passé par référence, un test `'group_ids' in vals` fait APRÈS
l'appel à `super().update(db, vals)` verrait toujours cette clé absente, qu'elle ait ou non fait
partie de la requête initiale. Le booléen `group_ids_changed = 'group_ids' in vals` doit être capturé
AVANT l'appel à `super()`, pas après.

Trois lignes de droit protégées (`is_system_generated`) ne se substituent PAS au garde-fou "dernier
administrateur" ci-dessus : même un groupe "Admin" verrouillé contre le renommage/la suppression
resterait vidable de tous ses membres sans ce contrôle dédié — deux mécanismes orthogonaux,
répondant à deux risques distincts (structure du groupe vs. composition de ses membres).

**Frontend** : nouvelle section de menu "Comptes & droits" (`ui.json`, nœud `accounts_setting` sous
"Paramètres") exposant `users`/`res_groups`/`user_identity_providers` via trois panneaux `GenericList`
/`GenericForm` — aucun nouveau composant, pure config déclarative (même patron que `groups_setting`/
`schools_setting`). Visibilité entièrement gouvernée par le moteur de droits existant (§18.H) : un
membre de "Consultation" ne la voit pas du tout (aucun accès sur les 3 `resourceKey`, voir plus
haut), un membre de "Admin" y accède en écriture complète.

**Groupe « Gestionnaire »** (22 décembre 2026, `core/modules/security.py::GESTIONNAIRE`) : tous les
droits métier, sans l'administration. C'est le profil de la personne qui construit l'emploi du temps
sans gérer les comptes, et celui du compte public d'une instance de démonstration
(§27.I). Même patron que Consultation : des droits par défaut sur chaque
objet de chaque module (ici, tous les droits, comme Admin), puis des surcharges dans
`core/security.json` : aucun droit sur `users`, `user_identity_providers`, `res_groups`,
`ir_model_access` et `password_reset_tokens`, lecture seule sur `system_settings`. La lecture seule
des paramètres protège aussi l'assistant : un Gestionnaire ne peut ni supprimer le quota, ni changer
l'adresse du fournisseur (ce qui effacerait la clé, §28.P). Comme Admin, il implique « Export de
données » et « Import de données ». Les filtres personnalisés ne sont pas restreints : une surcharge
remplace toutes les règles déjà posées pour le couple groupe/modèle, y compris une règle `access` du
même fichier, ce qui empêche de séparer lecture (les siens et les partagés) et écriture (les siens).
Un profil de confiance n'en a pas besoin. Le groupe apparaît dans une base à sa création, ou à sa
prochaine mise à niveau (synchronisation des droits, §28.C) pour une base existante.

Deux conséquences pour un profil sans droit sur `users` :
- **la recopie du nom vers le compte passe en mode système** (`HasUserAccount._sync_user_account`,
  §17.A) : corriger le nom, le prénom ou l'email d'un enseignant rattaché à un compte est une
  écriture sur l'enseignant, déjà autorisée ; la recopie vers SON compte en est la conséquence, pas
  de la gestion de comptes. Seuls ces champs, et seulement ce compte ;
- **supprimer une personne rattachée à un compte reste refusé** : la suppression emporte le compte
  (`HasUserAccount.delete`), c'est de la gestion de comptes.

### M. Droits appliqués à toute lecture (`with_loader_criteria`) et `sudo` par seconde session (`core/system_mode.py`)

Lot 0 du chantier import/export ([plan_import_export.md](../archive/plan_import_export.md) § 3).

**Le manque comblé.** Jusqu'ici, seul `CRUDMixin.read()`/`count()` appliquait les règles. Suivre une
relation (`course.teacher.email`), un `related_field`, un champ `@exposed`, les listes `_ids` de
`sqla_to_dict`, le corps d'un RPC ou une requête écrite à la main lisaient sans filtre. Le trou ne
faisait pas encore de dégâts (seul le groupe Consultation était restreint), mais il en aurait fait
dès les premiers profils restreints (enseignant, élève, parent).

**Le mécanisme.** Un écouteur `do_orm_execute`, posé une fois dans `core/system_mode.py`, ajoute
`with_loader_criteria(modèle, clause, include_aliases=True, propagate_to_loaders=False)` à chaque
`SELECT` de l'ORM quand la session porte un utilisateur. Les clauses sont celles du compilateur de
domaines (§ C), calculées une fois par session et par utilisateur (`read_rules`), en une requête sur
`ir_model_access` : `false()` pour un modèle sans aucun droit de lecture, l'union (OR) des domaines
sinon, rien du tout quand une ligne sans domaine existe. Ce calcul est oublié dès qu'une écriture
touche `users`, `res_groups` ou `ir_model_access` (`forget_read_rules`, à appeler aussi après une
écriture des droits en SQL brut). Pour le chargement d'une relation, seule la cible reçoit son
critère. **Un utilisateur sans aucune restriction de lecture ne reçoit aucun critère** : rien ne
change pour l'administrateur, et rien ne lui coûte.

`propagate_to_loaders=False` est voulu : l'écouteur décide à chaque requête, y compris pour les
relations chargées à la demande. Avec la valeur par défaut, le critère accompagne l'objet chargé et
s'applique à ses relations même dans un bloc système (premier constat du prototype, ci-dessous).

**Le moteur de droits lit sans filtre.** L'utilisateur, ses groupes et les lignes de droits se lisent
par la seconde session (`access_control.current_user`, `system_user`) : un consultant n'a pas le droit
de lire `res_groups`, ce qui ne doit pas l'empêcher d'avoir des droits. `current_user(db)` remplace
les `db.get(User, user_id)` des contrôles (`base.py`, `generic.py::_check_rpc_access`,
`custom_filter.py`, `timetable_routes.py`), et garde l'utilisateur en référence pour la transaction
(le cache d'identité de SQLAlchemy est faible).

**Many2one non lisible : une erreur, comme Odoo (D10).** Quand la clé étrangère est renseignée mais
que la cible est filtrée, SQLAlchemy renverrait `None`, qu'on prendrait pour « pas de valeur ». Le
même écouteur reconnaît le chargement d'un many2one (`state.is_relationship_load`,
`loader_strategy_path.prop.direction is MANYTOONE`), exécute la requête (`invoke_statement`) et lève
`AccessDeniedError` (403) si elle ne renvoie rien. Une clé vide reste `None`, sans requête ni erreur.
Les modèles ne chargent aucune relation en avance (aucun `joinedload`, `selectinload` ni
`lazy="joined"`) : ce point unique couvre tous les cas. Seule la liste générique charge en groupe les
**collections** de sa page (plus bas, « Coût d'une liste ») : une collection ne lève jamais d'erreur,
elle ne contient que les lignes lisibles, en groupe comme à la demande. `Session.get()` d'un
enregistrement caché renvoie `None` (même sémantique que `read()` : une recherche filtre).

**`sudo(db)` : le mode système, porté par une seconde session.** Dans Odoo, le mode sudo est porté
par chaque enregistrement (son environnement) : la même ligne peut exister comme enregistrement
normal et comme enregistrement sudo. Dans SQLAlchemy, une ligne correspond à **un seul objet par
session**, et un drapeau sur la session échoue dans les deux sens (constaté sur un prototype) : le
critère accompagne un objet chargé en mode utilisateur (un `@constrains` qui part de `self` resterait
filtré), et une collection chargée en mode système reste ensuite visible de l'utilisateur. D'où :

```python
with sudo(db) as sdb:   # mode système délibéré : <pourquoi> (exigé par test_system_mode_sessions.py)
    conflicts = sdb.scalars(select(Course).where(...)).all()
```

- **Session sans utilisateur** (seed, solveur, tâche de fond) : `sudo(db)` renvoie `db`.
- **Utilisateur sans restriction de lecture** : le filtre ne faisait rien ; `sudo` suspend
  l'utilisateur sur `db` le temps du bloc (seuls les contrôles d'écriture tombent), sans seconde
  session ni surcoût.
- **Utilisateur restreint** : seconde session sans utilisateur, ouverte sur la **même connexion**
  (`Session(bind=db.connection())`), donc dans la même transaction. Elle voit les écritures pas
  encore validées de l'utilisateur (`sudo` commence par un `flush`), et un rollback de la requête
  annule aussi les siennes. Son cache est séparé : rien de ce qu'elle charge n'arrive dans la session
  de l'utilisateur. Elle est créée au premier besoin, gardée jusqu'à la fin de la transaction
  (`after_transaction_end`), et oublie son cache à chaque entrée si l'utilisateur a écrit entre-temps.
  À la sortie, ses écritures sont envoyées en base et, s'il y en a eu, la session de l'utilisateur
  est rafraîchie (`expire_all`).
- Les drapeaux ambiants de `db` (§ 15.G : `_syncing_…`…) sont recopiés
  sur la seconde session à chaque entrée, pour qu'une garde de réentrance posée par l'appelant soit
  vue du code système. **Piège rencontré** : `Session.info` est une propriété mémoïsée, absente de
  `vars()` tant qu'on n'y a pas accédé ; la recopier faisait partager le même `info` aux deux
  sessions. Tout nom défini par la classe `Session` est donc exclu de la recopie.
- **Deux règles** : on n'échange pas d'objets entre les deux sessions, seulement des identifiants
  (`system_copy(sdb, objet)` donne la copie système d'un objet) ; et le code s'écrit de la même façon
  dans les trois cas, `sdb` pouvant être `db` lui-même.
- **Auteur** : la seconde session porte `skolastix_audit_user_id`, que `stamp_audit_fields` utilise à
  défaut d'utilisateur — une écriture système faite pour le compte de quelqu'un garde son auteur,
  comme `sudo()` chez Odoo conserve `env.uid`.
- **Justification écrite** : comme une session ouverte hors requête, chaque `with sudo(` est
  précédé (ou suivi sur la même ligne) d'un commentaire qui dit « mode système » et pourquoi
  (`test_system_mode_sessions.py::test_every_sudo_block_is_justified_in_writing`).
- **Garde-fou de sortie** : `serialize_execution_result` refuse un objet de la seconde session. Une
  donnée lue sans filtre ne repart vers l'utilisateur que sous forme d'un dictionnaire construit
  exprès.

**Ce qui tourne en mode système, et pourquoi.**
- **Les `@constrains`** (`CRUDMixin._run_constraints`) : un contrôle d'intégrité doit voir les lignes
  cachées — sans quoi un doublon ou un chevauchement avec une ligne invisible passerait sans un mot —
  et une cascade écrit ce que la règle métier exige, pas ce que l'utilisateur aurait le droit
  d'écrire. Pour un utilisateur restreint, les contrôles tournent sur la copie système de
  l'enregistrement (`sdb.get(type(self), self.id)` après un `flush`) avec `sdb` comme `db`.
  Conséquence voulue : une création ou modification en cascade faite par un contrôle n'exige plus
  les droits de l'utilisateur sur la table visée. Les deux usages de `get_history` des modules sont
  dans des `@validates`, exécutés au moment de l'affectation sur l'objet de l'utilisateur : la
  copie ne les touche pas.
- **Les cascades de suppression** (`_cascade_delete_dependents`, § 15.H) : elles suivent le schéma
  (`ondelete`), pas les droits ni ce que l'utilisateur voit des tables dépendantes.
- **La relecture après écriture** (`_reload_after_write`) : celui qui vient d'écrire un enregistrement
  en connaît le contenu, même hors de son domaine de lecture (option d'exécution
  `skolastix_system_read`, réservée au socle). Sinon, `refresh()` échouait sur un enregistrement créé
  hors de ce domaine.
- **Les paramètres système** (`SystemSetting.get_system_setting_value`), comme
  `ir.config_parameter.get_param` chez Odoo : un paramètre sert le calcul de l'application, quel que
  soit le droit de l'utilisateur sur l'écran des paramètres.
- **Le score et la carte de chaleur** (`GET /api/solver/score` et `…/courses/{id}/heatmap`,
  `timetable_solver/timetable_routes.py`) : agrégats sur tous les cours, limite assumée (§ F).
- **Le problème du calcul** (`GET /api/solver/{kind}/problem`, `solver_routes.py`, depuis le
  2026-12-30) : filtré par les droits, il était partiel (élèves, enseignants ou contraintes illisibles
  pour l'utilisateur), et le calcul, le score et l'aide au placement faits dans le navigateur
  différaient de ceux du serveur. Lu en mode système **sous bail** (le verrou n'est accordé qu'à un
  droit d'écriture sans domaine sur les cours, et le résultat s'écrit sur tous les cours : c'est un
  calcul serveur, qui lit tout), et **en aperçu** (`preview=true`) quand le droit de lecture des
  cours n'a pas de domaine. Un lecteur restreint à une partie des cours garde, en aperçu, un problème
  filtré : ce sont des données brutes des cours, pas un agrégat comme le score ; son score et son aide
  au placement locaux portent sur les cours qu'il voit (`test_access_control.py`).
- **Le nom affiché** (`display_name` dans `sqla_to_dict` pour un utilisateur restreint, et le nom
  des enregistrements liés, `relation_names`) : le nom d'un enregistrement d'une ligne lisible reste
  toujours visible (§ D), même composé de champs d'une cible illisible ; les identifiants des
  many2many d'une ligne lisible y sont relus en mode système.
- **Les trois contournements étroits** qui existaient déjà sous forme de drapeau
  (`change_password`, `set_preferences`, et la lecture de sa propre connexion locale dans `whoami`)
  passent par `sudo` : la lecture de la connexion locale de l'utilisateur est elle aussi filtrée
  désormais.

**Champs liés (`related_field`) : lus en mode système, comme Odoo (D11).** Déclarer un champ lié sur
un modèle vaut décision d'exposer cette valeur à qui peut lire le modèle, même s'il ne peut pas lire
la cible. Le getter suit la relation sur la copie système de l'enregistrement. Pour une liste,
`prefetch_for_serialization` (appelé par la liste générique) précharge en une requête par relation
les copies système et les cibles : le champ lié et le nom affiché ne coûtent pas une requête par
ligne (`test_orm_read_rules.py::TestListSerializationCost`). **L'écriture reste directe** sur la
cible (`_write_related_values`) : la faire passer par `update()` rejouait les contrôles et cascades
de la cible, qui se répercutaient en retour sur l'enregistrement d'origine (récursion constatée : un
MEF propage ses champs à ses services, qui le réécrivent). Ce qui manquait est ajouté : seules les
valeurs qui changent sont écrites, et le droit d'écriture sur la cible est contrôlé.

**Type d'un champ lié : celui de la colonne qu'il recopie, comme un `related` d'Odoo.**
`related_field.target_model(owner)` résout à froid, sans requête, le modèle désigné par la relation :
une vraie relation SQLAlchemy est lue dans le mapper ; une propriété Python est lue dans
l'annotation de son type de retour — `-> Optional["Cible"]`, une chaîne résolue parmi les modèles
mappés (`Teacher.constraint_record`, lien sans clé étrangère vers `ResourceConstraint`, était une
telle propriété ; c'est devenu une relation filtrée, § 5.H). Sans annotation, la cible reste inconnue : on n'exécute
jamais la propriété pour la deviner. `target_column(owner)` en déduit la colonne recopiée, en
remontant une chaîne de champs liés (`School.academie_id` → `RefCity.academie_id` →
`RefDepartement.academie_id`) ;
`make_pydantic_model` publie son type (booléen, nombre…) au lieu d'un type inconnu, que l'interface
traitait en texte libre (un booléen s'affichait « false » dans une zone de texte, constaté sur
l'onglet « Contraintes mobiles » de la fiche Enseignant) et que l'API acceptait sans contrôle. Le
module d'import et d'export s'appuie sur la même résolution (`data_exchange/fields.py`).
`_extra_field_types` reste prioritaire pour imposer un autre type.

**Effacer un champ lié** : `clean_payload` (mise à jour, `allow_null=True`) transmet un `None` pour
un champ lié modifiable (pas `readOnly`) qui recopie une colonne nullable — la règle d'une colonne
ordinaire (`_related_accepts_null`). Il était auparavant ignoré pour tout champ lié : vider une
contrainte dans la fiche Enseignant ne l'effaçait pas. Un champ lié en lecture seule
(`Service.division_id`) et une relation `_ids` ignorent toujours `None`.

**L'auteur, en mode système** : un `@constrains` qui dépend de la personne (et pas de ses droits) lit
`access_control.acting_user(db)`, l'utilisateur pour le compte duquel `sudo` travaille ; voir § 29.K.

**Champs calculés (`@exposed`)** : calculés en mode utilisateur. Dans `sqla_to_dict`, un champ calculé
qui suit une relation non lisible vaut `None`, plutôt qu'une erreur qui ferait échouer toute une
liste pour une seule ligne. Un champ calculé qui doit voir les données cachées le fait explicitement
par `sudo`, avec sa justification.

**Coût d'une liste (2026-12-29).** `sqla_to_dict` lit sur chaque ligne toutes les collections du
modèle (listes `_ids`). La liste générique les demande donc dans sa propre requête
(`selectinload`, passé par `read(options=...)`) : une requête par collection pour toute la page au
lieu d'une par ligne. Les règles de lecture s'y appliquent par la branche « chargement d'une
relation » de `_apply_read_rules`. Mesure sur la page de 500 élèves de la base de démonstration :
3 671 → 677 requêtes, 1,2 s → 0,3 s, réponse identique à l'octet. Les champs calculés qui suivent
des relations coûtaient encore une requête par ligne ; depuis le 2026-12-30 (audit BACK-2, § 5.H),
un champ calculé déclare les relations qu'il lit (`@exposed(depends=…)`, chargées en lot avec la
page) ou se calcule pour toute la page (`@exposed(batch=…)`), et la liste ne charge que ce que
demande sa projection (`?fields=`). Page de 500 élèves : 682 → 183 requêtes (restent les élèves
accompagnés, `unaccompanied_courses`). Garde-fous : `test_list_prefetch.py` (coût indépendant du
nombre de lignes), `test_query_budgets.py` (§ 9.L).

**Taille de page plafonnée** (audit d'architecture du 2026-12-29, BACK-4) : `limit` vaut au plus
1 000 (`generic.py::MAX_LIST_LIMIT`, `Query(le=…)` : 422 au-delà). Sans borne, un seul
`?limit=100000` occupait le worker unique, pour toutes les bases de l'instance, avec le seul droit de
lecture. Le navigateur est compatible : `fetchAllGenericItems` pagine par 500, `fetchGenericList`
demande 1 000 par défaut et les autres appels moins.

**Préchargement pour un utilisateur restreint** (`system_mode.prefetch_for_serialization`, audit
BACK-5) : avant de sérialiser une page, les cibles des champs liés sont chargées en mode système,
une requête par relation. Seules les vraies relations de l'ORM se préchargent
(`sa_inspect(cls).relationships`) : un champ lié peut passer par une propriété Python, que
`selectinload` refusait (`ArgumentError`) — d'où une erreur 500 des listes Professeurs et Classes
pour les groupes « Consultation » et « Gestionnaire », les seuls dont une lecture est filtrée (c'était
`constraint_record` de `Teacher` et `Division`, devenu une relation, § 5.H : elle se précharge
désormais). Une telle propriété est lue ligne par ligne à la sérialisation. Garde-fou : `test_restricted_lists.py` ouvre **chaque** route de liste
de `MODEL_MAP` pour un membre de chacun des deux groupes (contre-épreuve faite : sans le correctif,
`teachers` et `divisions` répondent 500).

**Changements de comportement.**
- Une requête écrite à la main dans un endpoint ou un RPC est filtrée comme le reste. Deux tests qui
  vérifiaient l'état de la base avec la session d'un utilisateur simulé repassent en mode système
  avant leurs assertions (`test_instance_admin.py`).
- Un many2one non lisible lève `AccessDeniedError` ; les listes `_ids` ne contiennent plus que des
  enregistrements lisibles — sauf, depuis le 2026-12-29, celles d'un vrai many2many dans une ligne
  renvoyée par l'API, relues en mode système avec le nom de chaque cible (§ D).
- La règle § 22.B (« jamais par traversée ») n'est plus une contrainte de sécurité.

**Coût mesuré** (`test_orm_read_rules.py::TestCost`) : aucune requête de plus pour un utilisateur
sans restriction. Pour un utilisateur restreint, cinq requêtes de plus par écriture (copie système,
relecture système, et la seconde session qui oublie son cache après chaque écriture de
l'utilisateur — un oubli plus fin laisserait une collection en cache ignorer une ligne qu'il vient de
créer). Le nombre de critères ajoutés à une requête générale croît avec le nombre de modèles
restreints : à surveiller le jour où un profil réel restreint beaucoup de modèles.

**Tests** : `backend/tests/test_orm_read_rules.py` (chemins de lecture, many2one, champs liés,
règles, `sudo`, intégrité, coût) et `test_system_mode_sessions.py` (justification des `sudo`).
