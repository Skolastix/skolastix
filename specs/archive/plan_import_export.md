# Plan : import et export génériques dans le socle (façon Odoo)

**Statut** : chantier **terminé et archivé**. Lots 0 à 3 implémentés et commités le 22 décembre
2026 (voir § 14, État d'avancement). Les conclusions durables vivent dans
[architecture.md](../architecture.md) § 18.M (lot 0) et § 29 (lots 1 à 3), et dans
[spec.md](../spec.md), « Import et export de données » et FR-017 : c'est là qu'il faut les tenir à
jour, plus ici.

**Origine** : feuille de route, lot 5 « Imports et export des données » ([roadmap.md](../roadmap.md)) :
import/export génériques, copier vers un tableur (Ctrl/Cmd+C), coller depuis un tableur
(Ctrl/Cmd+V).

---

## 1. Objectif et périmètre

Offrir, **sur toute liste générique et pour tout modèle**, sans code propre à chaque modèle :

- l'**export** des lignes (la sélection, sinon toute la liste filtrée) vers CSV, XLSX ou ODS, avec
  des colonnes qui peuvent suivre les relations (`teacher_id/email`) ;
- l'**import** d'un fichier CSV, XLSX ou ODS : correspondance des colonnes, **test** à blanc,
  création ou mise à jour, rapport d'erreurs ligne par ligne ;
- le **copier-coller** avec un tableur, qui réutilise les deux mécanismes ci-dessus.

**Hors périmètre** :
- XML générique ;
- les formats propres à un système tiers (STS-web, SIECLE, Omogen), qui gardent leurs parseurs et
  assistants dédiés ([architecture.md](../architecture.md) §15.AB et §15.AC) ;
- les écritures directes hors de `update()` (sujet séparé, §18.F).

## 2. Décisions prises

| # | Sujet | Décision |
|---|---|---|
| D1 | Identification des lignes | **Identifiants externes à la Odoo** (§4). Ni l'identifiant technique seul (un export de la base A réimporté dans B mettrait à jour les mauvais enregistrements, sans erreur), ni des clés primaires en UUID (migration de toutes les clés étrangères, de l'API et du solveur, sans régler le cas des fichiers d'un autre logiciel). Les clés naturelles déduites des contraintes d'unicité sont abandonnées : trop de contraintes composées de clés étrangères, trop de modèles sans clé. |
| D2 | Table séparée ou colonne par table | **Une colonne `external_id` sur chaque table**, déclarée une fois sur `Base` comme les champs d'audit, et ajoutée d'office aux bases existantes par `core/modules/schema.py`. La suppression est automatique et la recherche se fait sur la table du modèle. On renonce à avoir plusieurs identifiants par enregistrement (§4), un cas rare dans ce produit : les échanges nationaux ont leurs assistants et leurs colonnes d'identifiants. |
| D3 | Suivi des relations à l'export | **Oui**, comme Odoo (`teacher_id/email`). Les valeurs sont lues avec les droits appliqués (§3, ou à défaut une lecture par niveau via `read()`). |
| D4 | Sous-lignes one2many | **Comme Odoo**, sur plusieurs lignes du fichier, pour les relations **possédées** seulement. Par défaut on **ajoute et modifie** ; **remplacer la collection** est une option explicite, et le mode Test affiche le nombre de suppressions (§8.4). Placé au **lot 2**, sauf avis contraire. |
| D5 | Transaction | **Tout ou rien** : la moindre erreur annule tout l'import. |
| D6 | Modèles importables | **Tous, par défaut**. Les droits par modèle protègent déjà les modèles sensibles. `__importable__ = False` ne sert que de porte de sortie pour un cas technique. |
| D7 | Droits d'export et d'import | **Deux groupes du socle**, « Export de données » et « Import de données », **en plus** des droits sur le modèle (§9). Des droits par modèle (`perm_export`, `perm_import`) restent possibles plus tard. |
| D8 | Formats | **CSV, XLSX, ODS** uniquement. Dépendances : `openpyxl` (XLSX), `odfpy` (ODS), toutes deux en pur Python, donc compatibles avec la distribution Windows. |
| D9 | Ctrl+C | Soumis au droit d'export, par cohérence. Ce n'est pas une barrière de sécurité : l'utilisateur peut toujours sélectionner le texte à l'écran. |
| D10 | Many2one non lisible (lot 0) | **Erreur `AccessDeniedError`, comme Odoo**, plutôt qu'un `None` qu'on pourrait prendre pour « pas de valeur » (§3). |
| D11 | `related_field` dont la cible n'est pas lisible (lot 0) | **Lu en `sudo`, comme Odoo** : déclarer un `related_field` sur un modèle vaut décision d'exposer cette valeur à qui peut lire le modèle. La lecture des lignes d'une liste est regroupée pour éviter une requête par ligne (§3). L'écriture, elle, reste soumise aux droits sur la cible. |

## 3. Lot 0 (à valider) : appliquer les droits à toute lecture de l'ORM

**Le manque.** Le moteur de droits n'est appliqué que dans `CRUDMixin.read()` et `count()`
(§18.B). Quand le code suit une relation (`course.teacher.email`), il lit sans filtre. Odoo, lui,
applique ses règles à toute lecture. Les fuites possibles chez nous :
- les 34 `related_field` et les 33 champs `@exposed` ;
- les listes `_ids` de `sqla_to_dict`, qui donnent les identifiants d'enregistrements non lisibles ;
- les résultats des RPC et des assistants ;
- les routes des modules ;
- l'assistant conversationnel.

Aujourd'hui le trou ne fait pas encore de dégâts, parce que les seules restrictions livrées sont
celles du groupe « Consultation ». Mais il deviendra un problème dès les premiers profils
restreints (enseignant, élève, parent).

**Le mécanisme.** Un écouteur SQLAlchemy `do_orm_execute`, placé une seule fois dans le socle,
ajoute `with_loader_criteria(modèle, clause, include_aliases=True)` à chaque `SELECT` de l'ORM dès
que la session porte un utilisateur (`db.skolastix_user_id`). La clause est celle que calcule déjà
`access_domain_clause`, mise en cache pour la durée de la requête. Un utilisateur sans domaine
restrictif ne reçoit aucun critère : ça ne lui coûte rien et ne change rien pour lui.

Prototype du 22 décembre 2026 (SQLAlchemy 2.0.49) : sont filtrés `select()`, les relations
chargées à la demande dans les deux sens, `selectinload`, les jointures et `Session.get()` quand
l'objet n'est pas en cache.

**Le mode système : un `sudo()` à la Odoo, porté par une seconde session.** Le terme existe déjà
dans le projet : une session sans `skolastix_user_id` travaille en mode système, et
`test_system_mode_sessions.py` exige qu'on justifie par écrit chaque session ouverte hors requête.
Le lot 0 y ajoute un mode système **à l'intérieur d'une requête**, indispensable : les
`@constrains` et les cascades s'exécutent dans la session de l'utilisateur, et, filtrés, ils ne
verraient plus les lignes cachées. Un contrôle de chevauchement laisserait alors passer un conflit
sans le moindre message, ce qui violerait la contrainte d'intégrité.

*Pourquoi pas un simple drapeau sur la session.* Dans Odoo, le « mode sudo » est porté par chaque
enregistrement (son environnement) : la même ligne peut exister à la fois comme enregistrement
normal et comme enregistrement sudo. Dans SQLAlchemy, une ligne correspond à **un seul objet par
session**, ce qui rend un drapeau inopérant. Le prototype l'a montré dans les deux sens :
- **un contrôle passé en mode système reste filtré** quand il part d'un objet chargé en mode
  utilisateur (`self` dans un `@constrains`) : le critère de filtrage accompagne l'objet et
  s'applique à ses relations, quel que soit le drapeau ;
- **une collection chargée en mode système reste visible** ensuite par l'utilisateur, puisqu'elle
  reste attachée à l'objet.

Une parade (vider le cache à la sortie du mode système) serait coûteuse, difficile à lire, et ne
réglerait que le second cas.

*L'équivalent SQLAlchemy d'un environnement Odoo, c'est une session.* `sudo(db)` donne donc une
**seconde session, sans utilisateur, ouverte sur la même connexion** que celle de la requête :

```python
with sudo(db) as sdb:          # comme self.sudo() chez Odoo
    conflicts = sdb.scalars(select(Course).where(...)).all()
```

- **Même transaction** : la seconde session voit les écritures pas encore validées de
  l'utilisateur (`sudo()` commence par un `flush`), et un `rollback` de la requête annule aussi ce
  qu'elle a écrit. Les deux points sont vérifiés sur le prototype.
- **Cache séparé** : un objet chargé par `sudo` n'apparaît jamais dans la session de
  l'utilisateur. L'isolation tient par construction, sans repérage d'objets ni nettoyage du cache.
- **Coût** : aucune connexion de plus. La seconde session est créée au premier besoin, une seule
  fois par requête, et recharge seulement les objets dont elle a besoin.
- **Deux règles à respecter** :
  - on n'échange pas d'objets entre les deux sessions, seulement des identifiants ;
  - si `sudo` a écrit, la session de l'utilisateur est rafraîchie à la sortie du bloc
    (`expire_all`), pour ne pas garder d'objets périmés.

**Exécution des contrôles.** `CRUDMixin` exécute **lui-même** les `@constrains` et les cascades
dans `sudo`, sur la copie système de l'enregistrement (`sdb.get(type(self), self.id)`, après un
`flush`). C'est géré à un seul endroit, pour tous les modèles, et un développeur ne peut pas
l'oublier. Ailleurs, on écrit explicitement `with sudo(db) as sdb:`, ce qui officialise l'astuce
déjà employée pour le changement de mot de passe (`skolastix_user_id = None` provisoirement, §17).
À vérifier : les deux endroits des modules qui lisent l'historique d'un attribut (`get_history`,
`inspect(self)`) ont besoin de l'objet de l'utilisateur, pas d'une copie rechargée.

**Garde-fou de sortie.** `serialize_execution_result` refuse un objet qui appartient à la session
`sudo` : renvoyer à l'utilisateur un objet lu sans filtre doit être une décision écrite (on renvoie
alors un dictionnaire construit exprès), jamais un accident.

**Many2one non lisible : une erreur, comme Odoo.** Quand la clé étrangère est renseignée mais que
la cible est filtrée, SQLAlchemy renverrait `None`, qu'on pourrait prendre à tort pour « pas
d'école ». On lève donc `AccessDeniedError`, traduite en 403 par `core/error_handlers.py`. C'est
faisable au même endroit que le filtrage : l'écouteur `do_orm_execute` reconnaît le chargement d'une
relation (`is_relationship_load`), exécute la requête, et lève l'erreur si elle ne renvoie rien
alors que la clé est renseignée. Le projet ne charge aucune relation en avance (aucun
`joinedload`, `selectinload` ni `lazy="joined"`) : ce point unique couvre donc tous les cas.
**`related_field` : lus en `sudo`, comme Odoo (D11).** Un champ lié est une décision d'exposition
prise par l'auteur du modèle : qui peut lire un service peut lire le nom de sa classe, même s'il
n'a pas le droit de lire la classe elle-même. Une erreur, comme pour un many2one, ferait d'ailleurs
échouer toute une liste pour une seule ligne.
- **Lecture** : le getter de `related_field` (`core/models/base.py`) suit la relation sur la copie
  `sudo` de l'enregistrement, et non sur l'objet de l'utilisateur.
- **Regroupement** : sans précaution, ce serait une lecture `sudo` par ligne affichée. La liste
  générique et `sqla_to_dict` préchargent donc, en une requête par relation, les copies `sudo` des
  lignes et les cibles de leurs `related_field` (`selectinload` dans la session `sudo`). Le getter
  les trouve ensuite dans le cache de cette session.
- **Écriture** : le setter actuel modifie la cible directement (`setattr`), sans passer par ses
  droits. Il passe désormais par `update()` sur la cible, dans la session de l'utilisateur : on
  n'écrit pas, par un champ lié, ce qu'on n'aurait pas le droit d'écrire directement. Une cible non
  lisible lève l'erreur du many2one.
- Les champs `@exposed` restent calculés en mode utilisateur. Un champ calculé qui doit voir les
  données cachées le fait explicitement par `sudo`, en le justifiant.

**Changements de comportement.**
- Un many2one non lisible lève `AccessDeniedError` au lieu de renvoyer la cible.
- La colonne de clé étrangère reste renseignée, et le nom affichable (§18.D).
- Les listes `_ids` ne contiennent plus que des enregistrements lisibles.
- Un `related_field` affiche sa valeur même si la cible n'est pas lisible (D11) ; l'écrire exige
  les droits sur la cible.
- La règle §22.B (« jamais par traversée ») peut tomber.

**Tests.**
- Un test par chemin de lecture : relation chargée à la demande dans les deux sens, jointure,
  `get`, `related_field`, `@exposed`, `sqla_to_dict`, RPC.
- L'isolation entre la session de l'utilisateur et `sudo`.
- **Un test qui vérifie qu'un `@constrains` voit toujours les lignes cachées**, y compris quand il
  part de `self`.

Si le lot 0 n'est pas retenu, l'export suit quand même les relations, mais en lisant chaque niveau
par `read()` (§7), et les autres fuites restent ouvertes.

## 4. Identifiants externes : une colonne `external_id` sur chaque table

```
<toute table d'un modèle>.external_id   texte, unique dans la table, jamais vide
```

- **Déclaration unique** sur `Base` (`core/models/base.py`), au même endroit et de la même façon
  que les champs d'audit (architecture §25.A). Toutes les tables des modèles la reçoivent, y
  compris celles des modules. `core/modules/schema.py` l'ajoute aux bases existantes, avec un index
  unique (SQLite n'accepte pas une colonne ajoutée avec `UNIQUE` : l'unicité passe par l'index,
  comme `schema.py` le fait déjà). Les tables d'association des many2many n'ont pas de modèle, et
  n'en ont pas besoin.
- **Toujours renseignée, dès la création.** Une valeur par défaut, calculée côté Python, attribue
  `__auto__.<table>_<12 caractères aléatoires>` (par exemple `__auto__.courses_3f9a1c2b7d4e`). La
  partie aléatoire évite qu'un même identifiant désigne deux enregistrements différents dans deux
  bases. Conséquence voulue : **l'export ne fait que lire**. C'est là qu'on s'écarte d'Odoo, qui
  crée ses identifiants au moment de l'export : ce serait une écriture pendant une lecture, avec
  trois complications (date de modification des lignes changée, mode exclusif, utilisateur en
  lecture seule qui écrit).
- **Lignes créées sans passer par l'ORM** (insertions SQL du jeu de démonstration, données livrées
  par `core/modules/data.py` si une écriture la contourne) : au démarrage, après la synchronisation
  du schéma, un balayage renseigne les `external_id` vides, par lots. Il sert aussi une seule fois
  pour les lignes déjà présentes dans les bases existantes. Une table déjà à jour ne coûte qu'une
  requête sur l'index.
- **Forme** : `préfixe.nom`. `__auto__` est réservé aux identifiants attribués par l'application.
  Un fichier venu d'un autre logiciel apporte les siens, sous son propre préfixe
  (`logiciel_x.prof_1234`) : à l'import, une ligne créée prend cet identifiant au lieu d'un
  `__auto__`.
- **Un seul identifiant par enregistrement.** Si une ligne déjà identifiée par un logiciel X doit
  aussi être reconnue par un logiciel Y, il faut choisir. On l'accepte (D2). Si le besoin
  apparaît un jour, une table de correspondances pourra compléter la colonne sans la remettre en
  cause.
- **Ni modifiable par l'API générique, ni affichée par défaut** : comme les champs d'audit, la
  colonne figure dans le schéma de lecture mais pas dans les schémas de création et de
  modification, et les écrans ne la montrent que s'ils la nomment. Seuls l'import et
  `core/modules/data.py` la fixent.
- **Suppression** : rien à faire, l'identifiant disparaît avec la ligne.
- **Plus tard, hors de ce chantier** : donner aux lignes livrées par `core/modules/data.py` un
  identifiant `module.clé`, identique dans toutes les bases, à la place de leur `__auto__`. Les
  fichiers qui désignent une nomenclature deviendraient portables d'une base à l'autre, et la purge
  d'un module saurait quelles lignes il a livrées.

## 5. Catalogue des champs (`core/data_exchange/fields.py`)

Il se déduit du schéma déjà publié par `make_pydantic_model`, sans aucune déclaration par modèle.
Les champs ajoutés par un module y apparaissent d'office.

| Nature | Export | Import |
|---|---|---|
| Colonne simple | oui | oui |
| Colonne `private` | non | non |
| Champs d'audit | oui | non |
| `related_field` | oui | oui, s'il a un setter |
| `@exposed` (calculé) | oui | non |
| Binaire | non | non |
| many2one | `champ` (nom affiché), `champ/id` (identifiant externe), `champ/autre_champ` (suivi de relation) | `champ` (par nom exact), `champ/id` |
| many2many (`_ids`) | valeurs séparées par des virgules | idem |
| one2many possédé | une ligne par enfant (§8.4) | idem |

Le libellé de chaque colonne est le `label` traduit du champ. Le nom technique sert de repli, et de
nom de colonne dans un export « compatible import ».

## 6. Formats (`core/data_exchange/formats/`)

Des lecteurs et écrivains **purs**, sans base et sans modèle, sur le patron du §15.AB. Ils prennent
un contenu et renvoient un en-tête et des lignes, ou l'inverse. Ils lèvent une exception dédiée,
dont le message est directement affichable à l'utilisateur.

- **CSV** : séparateur détecté (`;`, `,`, tabulation), encodage `utf-8-sig`, avec un repli
  `cp1252` pour les fichiers d'un Excel français. À l'export, `utf-8-sig` et `;`, pour qu'Excel
  ouvre le fichier correctement.
- **XLSX** : `openpyxl`, lecture en mode `read_only` et `data_only`. Seule la première feuille est
  lue, sauf si on en désigne une autre.
- **ODS** : `odfpy`. Les performances en lecture sur un gros fichier ne sont pas encore mesurées ;
  ce sera fait au lot 1, avec un plafond de lignes si besoin.
- **Texte séparé par des tabulations** : c'est ce que produit et lit le presse-papiers
  (Ctrl+C / Ctrl+V).

## 7. Export (`core/data_exchange/export.py`)

`export_rows(db, model, ids | domain, field_paths, *, import_compatible)` renvoie un en-tête et des
lignes.

- **Quelles lignes** : avec des `ids` (une sélection), on utilise `browse()`, qui refuse un lot
  incomplet ; avec un domaine (toute la liste filtrée), `read()`. C'est la même sémantique que
  l'impression (`resolveListPrintIds`, §22).
- **Suivi des relations** : direct si le lot 0 est fait. Sinon, une lecture `read()` par niveau de
  relation et par lot d'identifiants, jamais en suivant les relations en Python ; une cible non
  lisible donne une cellule vide, sauf son nom affiché (§18.D).
- **Colonnes par défaut** : les colonnes visibles de la liste, avec les valeurs affichées.
- **Export « compatible import »** : une colonne `id` avec l'`external_id` de chaque ligne, et
  `champ/id` avec celui de la cible pour les relations. Rien n'est écrit : les identifiants
  existent déjà (§4).
- **Injection de formules** : une cellule qui commence par `=`, `+`, `-` ou `@` est préfixée par
  une apostrophe, pour qu'un tableur ne l'exécute pas.
- **Modèles d'export enregistrés** (lot 3) : un modèle du socle `ExportTemplate` (nom, ressource,
  liste de chemins, auteur, partagé ou non), sur le patron de `CustomFilter`.

## 8. Import (`core/data_exchange/importer.py`)

### 8.1 Déroulé

1. **Lecture** du fichier (§6) et **regroupement** des lignes : une ligne dont les colonnes du
   parent sont vides continue l'enregistrement précédent (§8.4).
2. **Correspondance** des colonnes avec les champs. Elle est proposée d'office : par nom technique,
   puis par libellé traduit, puis, au lot 3, par la dernière correspondance utilisée pour ce
   modèle. L'utilisateur la corrige.
3. **`build_plan()`** : pour chaque enregistrement, l'action (créer ou mettre à jour), les valeurs
   converties (types, sélections, dates, booléens « oui/non/vrai/faux/1/0 »), les relations
   résolues et les erreurs, avec le numéro de ligne dans le fichier.
4. **`apply()`** : chaque enregistrement passe par `Model.create()` ou `instance.update()`, donc par
   les droits, les `@constrains`, les cascades et le mode exclusif. Aucune règle métier n'est
   réécrite.

### 8.2 Mode Test et transaction

- **Tout ou rien** (D5) : l'import s'exécute dans la transaction de la requête. La moindre erreur
  annule tout, et le rapport liste **toutes** les erreurs trouvées : on poursuit l'analyse des
  lignes suivantes pour ne pas les découvrir une à une.
- **Test** : la même exécution, terminée par un `db.rollback()` au lieu de la validation. C'est la
  seule façon de faire remonter les erreurs des `@constrains` et des cascades avant d'écrire pour de
  bon. Le test et l'import partagent le même code, ce qui évite que l'aperçu diverge de ce qui sera
  écrit (§15.AB).
- Une erreur à une ligne donnée ne doit pas empêcher d'analyser les suivantes. On isole donc chaque
  enregistrement dans un `SAVEPOINT` (`db.begin_nested()`, déjà employé dans
  `llm_base/models/usage.py`). Le comportement du savepoint sous SQLite (pysqlite) est à vérifier
  par un test avant de s'y fier.
- Effets de bord hors de la base (courriels, fichiers) : aucun aujourd'hui lors d'un `create()`.
  Règle à tenir : un tel effet ne doit se produire qu'après validation de la transaction, sinon le
  mode Test le déclencherait.

### 8.3 Identifier et relier

- **Colonne `id`** : sa valeur est cherchée dans la colonne `external_id` de la table du modèle.
  - Identifiant connu : on met l'enregistrement à jour.
  - Identifiant inconnu : on crée l'enregistrement, avec cet identifiant. C'est ce qui permet de
    réimporter sans doublon un fichier venu d'un autre logiciel (`logiciel_x.prof_1234`).
  - Identifiant en double dans le fichier : erreur sur les deux lignes.
- **Sans colonne `id`**, on crée toujours, et chaque enregistrement reçoit un `__auto__`. Réimporter
  deux fois un tel fichier crée donc des doublons ; l'assistant le dit avant l'import. Pour
  modifier des données existantes, on part d'un export « compatible import », qui porte les `id`.
- **many2one** :
  - `champ/id` cherche la cible par son `external_id`, dans la table du modèle visé ;
  - `champ` cherche la cible par nom affiché exact, parmi les enregistrements lisibles ;
  - aucun résultat ou plusieurs résultats : erreur sur la ligne, jamais un choix au hasard.
- **many2many** : une liste séparée par des virgules, résolue élément par élément de la même façon.

### 8.4 One2many (relations possédées)

Le socle sait déjà traiter une collection possédée sous forme de commandes à la Odoo
(`CRUDMixin._apply_owned_collection_commands`) :
- un dict avec un `id` met l'enfant à jour ;
- un dict sans `id` crée l'enfant ;
- un enfant absent de la liste est supprimé.

L'import construit `{"…": …, "children_ids": [{…}, {…}]}` à partir d'un groupe de lignes du fichier.

- **Par défaut, ajouter et modifier** : le moteur place en tête de la liste les `id` des enfants
  existants sous forme d'entiers nus, ce qui veut dire « garder tels quels ». Un fichier partiel ne
  supprime donc rien.
- **Option « remplacer la collection »** : on envoie la liste telle quelle, et les enfants absents
  sont supprimés. Le rapport du mode Test affiche le nombre de suppressions.
- Ne concerne que les relations possédées (`rel.secondary is None`). Une relation indépendante
  (widget `relation_browser`) se traite comme un many2many.
- L'export fait l'inverse : une ligne par enfant, avec les colonnes du parent remplies seulement
  sur la première ligne.

### 8.5 Limites

- La taille du fichier est déjà plafonnée par `ContentLengthLimitMiddleware` (`max_upload_mb`). Le
  fichier transite en base64 dans le JSON, comme les autres champs binaires.
- Un plafond sur le nombre de lignes reste à fixer au lot 2.
- XLSX et ODS sont des archives ZIP : on contrôle la taille décompressée pour se protéger d'une
  bombe ZIP.

## 9. Droits

- **Deux groupes du socle**, déclarés dans `core/security.json` (clé `groups`), comme le groupe
  « Assistant » de `llm_base` : « **Export de données** » et « **Import de données** ». Le groupe
  Admin implique les deux. Les autres comptes n'ont ni l'un ni l'autre, et l'administrateur les
  attribue dans « Comptes & droits ».
- **Contrôle côté serveur, deux conditions** :
  - **exporter** = être membre du groupe d'export **et** avoir le droit de lecture sur le modèle ;
    les lignes restent filtrées par les domaines ;
  - **importer** = être membre du groupe d'import **et** avoir le droit de création ou de
    modification sur le modèle. Ce second contrôle est déjà fait par `create()`/`update()`.
- **Fonction du socle** `user_has_group(db, nom)` dans `core/access_control.py`, qui s'appuie sur
  `resolve_effective_group_objects` (héritage compris).
- **Interface** : `whoami` renvoie les capacités `export` et `import` ; les boutons et Ctrl+C sont
  masqués ou désactivés en conséquence.

## 10. Interface

Aucun nouveau composant n'est prévu, sauf nécessité constatée en codant.

- **Barre d'actions de `GenericList`**, à côté de « Imprimer » : un menu « Importer / Exporter » avec
  « Exporter… » et « Importer… ». L'export porte sur la sélection, sinon sur toute la liste
  filtrée, avec le même badge et la même infobulle que l'impression.
- **Exporter** : une fenêtre avec le format, l'option « compatible import », puis au lot 3 le choix
  des champs (arbre avec suivi des relations) et les modèles d'export enregistrés.
- **Importer** : un assistant `GenericWizard` (§15.M) en quatre étapes :
  1. fichier et options ;
  2. correspondance des colonnes (widget `list_preview` éditable en ligne, à confirmer) ;
  3. rapport du test ;
  4. import.

  Le fichier passe d'une étape à l'autre par un champ `binary`, comme pour l'import STS.
- **Ctrl+C** sur la liste : les lignes sélectionnées, colonnes visibles et valeurs affichées, en
  texte séparé par des tabulations. Le calcul se fait côté client, puisque les données sont déjà
  chargées.
- **Ctrl+V** sur la liste (lot 3) : ouvre l'assistant d'import, déjà rempli avec le contenu collé,
  les colonnes étant associées par position aux colonnes visibles.


---

## 11. Plan d'implémentation

### 11.0 Règles communes à tous les lots

- **Documenter avec le code** (AGENTS.md, cycle d'une évolution). Chaque lot met à jour `spec.md`
  et `architecture.md` **dans le même commit** que le code, pas après coup. Les mises à jour
  attendues sont listées lot par lot ci-dessous.
- **Tests** :
  - backend : `pytest`, base SQLite en mémoire (architecture §9.A), fichiers dans
    `backend/tests/` ;
  - frontend : Vitest à côté des composants (`*.test.ts`) et Playwright dans `frontend/e2e/` ;
  - la suite backend complète passe à la fin de chaque lot, pas seulement les nouveaux tests.
- **Vérification de bout en bout** : une fois les tests verts, on rejoue le parcours réel par l'API
  (`curl`) et dans le navigateur, avec un compte **restreint**, pas seulement un administrateur.
- **Jeu de démonstration** (`backend/app/demo/init_demo.py`) : mis à jour dès qu'un lot ajoute un
  modèle, un groupe ou un droit, puis rejoué pour régénérer la base de développement.
- **Nouvelle colonne et nouvelle table du socle** (`external_id` sur toutes les tables au lot 2,
  `export_templates` au lot 3) : la synchronisation du schéma
  (`core/modules/schema.py`) les crée d'elle-même sur les bases existantes. Un test le vérifie sur
  une base créée sans elles.
- **Traductions** : tout nouveau texte passe par `_()` côté serveur et par `$gettext` côté
  interface, et les catalogues sont mis à jour (architecture §28.L).

### 11.1 Lot 0 : droits appliqués à toute lecture de l'ORM

**Préalable** : ce lot attend encore ta validation (§13).

**Étapes backend**

1. `core/access_control.py` :
   - un cache, pour la durée de la requête, des clauses `access_domain_clause` par modèle ;
   - l'écouteur `do_orm_execute`, qui ajoute `with_loader_criteria` pour chaque modèle restreint.
     Il ne fait rien pour une session sans utilisateur, ni pour un modèle sans domaine ;
   - dans le même écouteur, le chargement d'un many2one dont la cible est filtrée lève
     `AccessDeniedError` (§3). Le cas « aucun droit de lecture sur le modèle » utilise le critère
     `false()`.
2. `core/database.py` : `sudo(db)`, gestionnaire de contexte qui :
   - fait un `flush` de la session de l'utilisateur ;
   - crée au premier appel la seconde session sur `db.connection()`, la garde pour la durée de la
     requête, et la ferme dans le `finally` de `get_db` ;
   - à chaque entrée, oublie le contenu de son cache (`expire_all`), pour lire l'état à jour ;
   - à la sortie, fait un `flush`, et si elle a écrit, rafraîchit la session de l'utilisateur
     (`expire_all`).

   Un appel imbriqué renvoie la même seconde session. Hors requête (pas d'utilisateur), `sudo(db)`
   renvoie `db` lui-même.
3. `CRUDMixin` (`core/models/base.py`) :
   - les `@constrains` s'exécutent sur la copie système de l'enregistrement, avec `sdb` comme
     `db` ;
   - `_cascade_delete_dependents` et les cascades de génération passent dans `sudo` ;
   - `_apply_access_read_filter` reste en place : il double l'écouteur, mais ne coûte rien et garde
     `count()` cohérent.
4. Audit des deux usages de `get_history` / `inspect(self)` dans les modules : ils ont besoin de
   l'objet de l'utilisateur. Selon le cas, on les passe en `@validates` (comme
   `CourseClassroomRequirement`, §5.D) ou on les exécute avant la bascule dans `sudo`.
5. `serialize_execution_result` (`core/api/generic.py`) refuse un objet de la session `sudo`.
6. On repère, dans le code exécuté en mode utilisateur (RPC, `@exposed`, routes des modules,
   outils de `llm_base`), les endroits où un many2one non lisible lèverait désormais une erreur. On
   décide au cas par cas : laisser l'erreur, passer par `sudo` en le justifiant, ou ne lire que la
   colonne de clé étrangère.
7. `related_field` (D11) :
   - getter sur la copie `sudo` de l'enregistrement ;
   - préchargement regroupé dans la liste générique et `sqla_to_dict` (une requête par relation
     dans la session `sudo`) ;
   - setter qui passe par `update()` sur la cible, dans la session de l'utilisateur.
8. `test_system_mode_sessions.py` exige désormais aussi une justification écrite avant chaque
   `with sudo(db)`, comme pour les sessions ouvertes hors requête.

**Tests backend** : nouveau fichier `backend/tests/test_orm_read_rules.py`. On prend un
utilisateur restreint par domaine, et un modèle dont certaines lignes lui sont cachées.
- Lectures filtrées :
  - `select()` direct ;
  - `Session.get()` ;
  - one2many chargé à la demande ;
  - jointure ;
  - `@exposed` ;
  - les listes `_ids` de `sqla_to_dict` ;
  - le résultat d'un RPC.
- **Many2one non lisible** : `AccessDeniedError`, traduite en 403 par l'API ; many2one dont la clé
  est vide : `None`, sans erreur.
- `related_field` :
  - valeur affichée même quand la cible n'est pas lisible ;
  - nombre de requêtes d'une liste de 100 lignes borné (une par relation, pas une par ligne) ;
  - écriture refusée sans droit d'écriture sur la cible, et refusée aussi sur une cible non
    lisible ;
  - écriture acceptée avec les droits, et contrôles de la cible bien déclenchés.
- Modèle sans aucun droit de lecture : collection vide, many2one en erreur.
- Administrateur sans domaine : aucun critère n'est ajouté. On le vérifie en espionnant
  l'écouteur.
- `sudo` :
  - voit les lignes cachées, y compris celles que l'utilisateur vient d'écrire sans les valider ;
  - un `rollback` de la requête annule aussi ce que `sudo` a écrit ;
  - un objet chargé par `sudo` n'apparaît jamais dans la session de l'utilisateur, ni par une
    relation, ni par `get()` ;
  - après une écriture par `sudo`, les objets de l'utilisateur sont rafraîchis ;
  - les appels imbriqués renvoient la même seconde session ;
  - un RPC qui renverrait un objet `sudo` est refusé.
- **Intégrité** : un `@constrains` voit toujours les lignes cachées, y compris quand il part de
  `self` (`self.teacher.courses`). Concrètement, un chevauchement avec un cours invisible pour
  l'utilisateur est quand même refusé.
- **Cascade** : supprimer un enregistrement supprime aussi ses dépendants cachés.
- **Performance** : nombre de requêtes d'une création simple avant et après le lot, pour mesurer le
  surcoût de la copie système. Il sera mesuré à nouveau sur un import de plusieurs centaines de
  lignes au lot 2.
- Non-régression : `test_access_control.py`, `test_reports.py`, `test_generic.py` et la suite
  complète passent sans modification de leurs attentes. Si une attente change, c'est un changement
  de comportement à documenter.

**Tests frontend** : aucun nouveau. Le parcours e2e existant avec le groupe Consultation
(`account-management.spec.ts`) doit continuer à passer.

**Documentation**
- `architecture.md` §18 : nouvelle sous-section « Droits appliqués à toute lecture
  (`with_loader_criteria`) et `sudo` par seconde session ». Elle décrit le mécanisme, pourquoi un
  drapeau sur la session ne suffit pas (les deux constats du prototype), les deux règles de
  `sudo`, le garde-fou de sortie, l'erreur sur un many2one non lisible, les `related_field` lus
  en `sudo` avec leur préchargement, et les changements de comportement.
- `architecture.md` §18.B : remplacer « filtré à 6 points de `CRUDMixin` » par la nouvelle règle.
- `architecture.md` §22.B : la règle « jamais par traversée » tombe ; garder l'historique de la
  décision.
- `architecture.md` §15.G et §15.V : renvoyer vers `sudo`.
- `spec.md` : dans les exigences fonctionnelles, une règle générale. « Un utilisateur ne voit jamais,
  par quelque écran, rapport, export ou assistant que ce soit, un enregistrement que ses droits ne
  lui permettent pas de lire. Seules exceptions : le nom d'un objet lié, et les champs liés
  (`related_field`) que l'auteur d'un modèle a choisi d'y exposer. »

**Fin du lot** : suite complète verte, parcours vérifié avec un compte restreint (liste, fiche,
rapport, assistant), documentation à jour.

### 11.2 Lot 1 : formats, export simple, Ctrl+C, les deux groupes

**Étapes backend**

1. `requirements.txt` : `openpyxl` et `odfpy`, avec un commentaire. Vérifier que `install.sh` et la
   distribution Windows (`desktop/`) les embarquent.
2. `core/data_exchange/formats/` : `csv.py`, `xlsx.py`, `ods.py`, `tsv.py`, avec une interface
   commune `read(contenu, options) -> (en-tête, lignes)` et `write(en-tête, lignes) -> bytes`, et
   l'exception `DataExchangeFormatError`. Lecture des `.xlsx` et `.ods` avec contrôle de la taille
   décompressée.
3. `core/data_exchange/fields.py` : le catalogue des champs exportables (§5), déduit du schéma.
4. `core/data_exchange/export.py` : `export_rows()` (§7) ; neutralisation des formules.
5. `core/security.json` : les groupes « Export de données » et « Import de données ».
   `compute_rights` (`core/modules/security.py`) fait impliquer les deux par le groupe Admin.
6. `core/access_control.py` : `user_has_group(db, nom)`.
7. Route d'export dans `core/api/generic.py` (`POST /api/generic/{resource}/export`, avec `ids` ou
   `domain`, champs et format). Elle contrôle le groupe et renvoie le fichier. `route_guard` doit
   l'accepter (route dans la portée d'une base).
8. `whoami` (`core/api/ui_endpoints.py`) : ajouter les capacités `export` et `import`.

**Étapes frontend**

1. `GenericList.vue`, barre d'actions : un menu « Importer / Exporter » avec « Exporter… », visible selon la
   capacité. L'export porte sur la sélection, sinon sur la liste filtrée, avec la même logique que
   `resolveListPrintIds`.
2. Une petite fenêtre d'export : format, et colonnes visibles par défaut.
3. Ctrl+C dans `handleGlobalKeyDown` : les lignes sélectionnées, colonnes visibles, valeurs
   affichées, en texte séparé par des tabulations vers le presse-papiers. Soumis à la capacité
   `export`, et sans effet quand le focus est dans un champ de saisie.

**Tests backend**
- `test_data_exchange_formats.py`, purs et sans base :
  - aller-retour écriture puis lecture pour chaque format ;
  - CSV : détection du séparateur, `utf-8-sig`, repli `cp1252`, guillemets et retours à la ligne
    dans une cellule ;
  - XLSX et ODS : dates, nombres, cellules vides, feuille désignée ;
  - fichier corrompu : erreur lisible ;
  - bombe ZIP : refus.
- `test_data_exchange_export.py` :
  - colonnes et libellés traduits ;
  - sélection par `ids` (refus d'un lot incomplet) et par domaine (filtrage silencieux) ;
  - many2one exporté par son nom ;
  - many2many ;
  - champ calculé ;
  - champs privés et binaires absents ;
  - neutralisation de `=`, `+`, `-`, `@` ;
  - champ ajouté par un module qui apparaît d'office (module `demo_extension` de
    `backend/tests/module_fixtures`).
- `test_data_exchange_rights.py` :
  - sans le groupe d'export, réponse 403 ;
  - avec le groupe mais sans droit de lecture, refus ;
  - avec un domaine restrictif, seules les lignes lisibles sortent ;
  - Admin a les deux capacités par héritage ;
  - `whoami` renvoie les capacités.
- `test_modules_mechanism.py` ou `test_access_control.py` : les deux groupes sont créés par
  `sync_rights` sur une base existante.

**Tests frontend**
- Vitest : la fonction qui construit le texte du presse-papiers (ordre des colonnes, valeurs
  affichées, échappement des tabulations et retours à la ligne).
- Vitest : la visibilité du menu « Importer / Exporter » selon les capacités.
- Playwright, nouveau `frontend/e2e/data-export.spec.ts` : sélectionner deux lignes, exporter en
  CSV, puis vérifier le fichier téléchargé.

**Documentation**
- `spec.md` : nouvelle section « Import et export de données », sous « Requirements ». Elle
  contient :
  - qui peut exporter (les deux conditions) ;
  - ce qui est exporté (sélection ou liste filtrée, colonnes visibles, valeurs affichées) ;
  - les formats ;
  - Ctrl+C.
- `spec.md`, « Key Entities » : les deux groupes.
- `architecture.md` : nouveau chapitre « Import et export génériques » :
  - formats purs (patron §15.AB) ;
  - catalogue des champs déduit du schéma ;
  - route d'export ;
  - neutralisation des formules ;
  - contrôle par groupe et `user_has_group`.
- `architecture.md` §18.L : les deux groupes du socle, à côté d'Admin et Consultation.
- `user_doc/` : une courte page utilisateur « Exporter une liste ».

**Fin du lot** : export CSV, XLSX et ODS d'une vraie liste ouvert dans LibreOffice ; Ctrl+C collé
dans un tableur ; vérification avec un compte sans le groupe (pas de bouton, 403 sur la route).

### 11.3 Lot 2 : colonne `external_id` et moteur d'import

**Étapes backend**

1. `core/models/base.py` : la colonne `external_id` sur `Base` (§4), avec sa valeur par défaut
   `__auto__.<table>_<aléatoire>` et son index unique. Elle est retirée des schémas de création et
   de modification par `make_pydantic_model`, comme les champs d'audit, et masquée par défaut dans
   les écrans.
2. Balayage au démarrage, après la synchronisation du schéma, qui renseigne par lots les
   `external_id` vides. Une méthode de classe `CRUDMixin.by_external_id(db, valeur)` sert à l'import
   et à la résolution des relations.
3. `core/data_exchange/importer.py` :
   - regroupement des lignes (one2many) ;
   - proposition de correspondance des colonnes (nom technique, puis libellé) ;
   - conversion des valeurs ;
   - résolution des relations (§8.3) ;
   - `build_plan()` et `apply()` ;
   - mode Test par `db.rollback()`.
4. Isolation de chaque enregistrement dans un `SAVEPOINT`. **Commencer par le test du savepoint
   sous SQLite** (§13) ; s'il échoue, on s'arrête à la première erreur, avec un rapport partiel.
5. One2many : commandes en mode « ajouter et modifier », et option « remplacer la collection »
   (§8.4).
6. `__importable__ = False` lu par le catalogue des champs. Sont exclus d'office les
   `TransientModel` et les assistants.
7. Export « compatible import » : colonne `id` (l'`external_id`), colonnes `champ/id`, une ligne
   par enfant pour les one2many. L'export reste une lecture pure.
8. L'assistant d'import : un `TransientModel` du socle, `wizard_data_import`, avec les étapes
   fichier, correspondance, test et import, et `rpc_analyze` / `rpc_import` qui partagent le même
   calcul.
9. Plafond du nombre de lignes, réglé par un paramètre système déclaré par le socle.

**Étapes frontend**

1. « Importer… » dans le menu « Importer / Exporter », visible selon la capacité `import`. Il ouvre
   l'assistant générique sur la ressource de la liste.
2. Étape de correspondance : `list_preview` éditable (colonne du fichier, exemple de valeur, champ
   visé). Si le widget ne permet pas une liste déroulante par ligne, on l'étend par configuration,
   sans nouveau composant (règle de réutilisation des widgets).
3. Rapport du test : erreurs avec numéro de ligne, et compte des créations, mises à jour et
   suppressions.
4. Après l'import, rafraîchissement de la liste (événement `resource:mutated`).

**Tests backend**
- `test_external_ids.py` :
  - la colonne existe sur toutes les tables des modèles, socle et modules, avec un index unique ;
  - renseignée dès la création, par l'ORM comme par une insertion de `core/modules/data.py` ;
  - deux bases n'attribuent jamais le même identifiant (partie aléatoire) ;
  - balayage : une ligne insérée en SQL brut sans identifiant en reçoit un au démarrage suivant, et
    un second balayage ne change rien ;
  - ajout de la colonne et de l'index sur une base créée sans eux (`schema.py`) ;
  - ni modifiable par l'API générique (absente des schémas de création et de modification), ni
    perdue lors d'une mise à jour ;
  - un export ne change ni `external_id`, ni `write_date`.
- `test_data_exchange_import.py` :
  - création sans colonne `id` : chaque ligne reçoit un `__auto__` ;
  - réimport du même fichier : mises à jour, aucun doublon ;
  - identifiant inconnu (`logiciel_x.prof_1234`) : création avec cet identifiant, puis réimport
    du même fichier sans doublon ;
  - identifiant en double dans le fichier : erreur sur les deux lignes ;
  - many2one par nom exact, par `champ/id`, introuvable, ambigu ;
  - many2many ;
  - conversions (dates, booléens, sélections, nombres avec virgule décimale) ;
  - colonne non reconnue : signalée et ignorée ;
  - **tout ou rien** : une erreur en ligne 50 et rien n'est écrit, et le rapport liste aussi les
    erreurs des lignes suivantes ;
  - **mode Test** : aucune ligne en base après le test, et des erreurs de `@constrains` bien
    remontées ;
  - one2many en « ajouter et modifier » : les enfants existants absents du fichier sont conservés ;
  - one2many en « remplacer la collection » : ils sont supprimés et comptés dans le rapport ;
  - aller-retour : export « compatible import », modification, réimport, résultat attendu ;
  - plafond de lignes ;
  - `__importable__ = False` refusé ;
  - savepoint sous SQLite **et** sous PostgreSQL, si PostgreSQL est disponible dans
    l'environnement de test.
- `test_data_exchange_rights.py`, compléments :
  - sans le groupe d'import, refus ;
  - avec le groupe mais sans droit de création, refus des créations seulement ;
  - domaine restrictif : mise à jour d'une ligne hors domaine refusée ;
  - un identifiant qui désigne une ligne que l'utilisateur ne peut pas lire : la ligne du fichier
    est refusée, sans créer de doublon et sans dire si l'enregistrement existe (même politique que
    le 404 de l'API générique). La recherche de l'identifiant se fait donc par `sudo`.
- `test_generic.py::TestChampsDesWizards` couvre d'office le nouvel assistant. Vérifier qu'il le
  trouve.

**Tests frontend**
- Vitest : la correspondance proposée d'office (nom technique, libellé, sans tenir compte des
  accents ni de la casse).
- Playwright, nouveau `frontend/e2e/data-import.spec.ts` :
  - importer un CSV valide, test puis import, et voir les lignes dans la liste ;
  - importer un fichier fautif : erreurs affichées, rien d'écrit ;
  - réimporter : mises à jour.

**Documentation**
- `spec.md`, section « Import et export de données » :
  - qui peut importer ;
  - identification des lignes ;
  - résolution des relations ;
  - tout ou rien ;
  - mode Test ;
  - one2many (ajouter et modifier par défaut, option de remplacement) ;
  - modèles exclus ;
  - plafond.
- `spec.md` : la colonne `external_id` commune à tous les objets (forme, préfixe `__auto__`
  réservé, unicité par table, un seul identifiant par enregistrement), à côté des champs d'audit.
- `architecture.md`, chapitre « Import et export génériques » :
  - identifiants externes : colonne déclarée sur `Base`, attribuée dès la création, balayage au
    démarrage, pourquoi pas de table séparée ni de clés primaires en UUID ;
  - moteur d'import (plan partagé, rollback du test, savepoints) ;
  - commandes one2many réutilisées depuis `_apply_owned_collection_commands`.
- `architecture.md` §15.AB : renvoyer vers l'import générique, et dire quand garder un assistant
  dédié (format tiers, contrôles métier propres).
- `user_doc/` : page « Importer des données », avec un exemple de fichier.

**Fin du lot** : import d'un fichier d'enseignants préparé dans LibreOffice, réimport après
modification, et vérification avec un compte restreint.

### 11.4 Lot 3 : confort

**Étapes**
1. **Choix des champs** à l'export : arbre des champs, avec le suivi des relations (direct si le
   lot 0 est fait, sinon une lecture par niveau, §7).
2. **Modèles d'export** : modèle du socle `ExportTemplate`, sur le patron de `CustomFilter` (le
   sien, ou partagé), avec une liste déroulante dans la fenêtre d'export.
3. **Mémorisation des correspondances** : la dernière correspondance utilisée pour un modèle et
   un même en-tête de fichier est reproposée.
4. **Ctrl+V** sur une liste : ouvre l'assistant d'import, déjà rempli (format texte séparé par des
   tabulations, correspondance par position avec les colonnes visibles).

**Tests backend**
- `test_data_exchange_export.py`, compléments :
  - chemins `a/b/c` sur plusieurs niveaux ;
  - cible non lisible : cellule vide sauf le nom affiché ;
  - nombre de requêtes borné (une lecture par niveau, pas une par ligne).
- `test_export_templates.py` : un modèle d'export privé n'est vu que par son auteur, un modèle
  partagé par tous ; chemin devenu invalide (module retiré) signalé et non bloquant.
- `test_data_exchange_import.py`, compléments : correspondance mémorisée, puis reproposée.

**Tests frontend**
- Vitest : construction de l'arbre des champs à partir du schéma.
- Vitest : lecture du contenu collé (tabulations, cellules entre guillemets avec retours à la
  ligne, comme les produit Excel).
- Playwright : coller trois lignes depuis le presse-papiers, puis test et import.

**Documentation**
- `spec.md` : modèles d'export, correspondances mémorisées, Ctrl+V ; `ExportTemplate` dans la
  spécification des objets.
- `architecture.md` : suivi des relations à l'export, `ExportTemplate`, lecture du collage.
- `roadmap.md` : cocher les éléments couverts du lot 5.

### 11.5 Clôture du chantier

1. Reporter les conclusions durables dans `spec.md` et `architecture.md` (c'est déjà fait au fil
   des lots, on relit pour combler les manques).
2. Déplacer ce document dans `specs/archive/` et mettre à jour les liens d'AGENTS.md.
3. Noter dans « Idées pour plus tard » (§23 d'`architecture.md`) ce qui a été reporté (identifiants
   externes pour les données des modules, droits par modèle `perm_export` / `perm_import`, XML).

## 12. Récapitulatif des tests

| Fichier | Lot | Nature |
|---|---|---|
| `backend/tests/test_orm_read_rules.py` | 0 | droits sur toute lecture, `sudo`, many2one non lisible, intégrité |
| `backend/tests/test_system_mode_sessions.py` (étendu) | 0 | justification écrite des `sudo` |
| `backend/tests/test_data_exchange_formats.py` | 1 | lecteurs et écrivains purs |
| `backend/tests/test_data_exchange_export.py` | 1, 3 | export, suivi des relations |
| `backend/tests/test_data_exchange_rights.py` | 1, 2 | groupes, droits par modèle, domaines |
| `backend/tests/test_external_ids.py` | 2 | colonne `external_id` |
| `backend/tests/test_data_exchange_import.py` | 2, 3 | moteur d'import |
| `backend/tests/test_export_templates.py` | 3 | modèles d'export |
| Vitest (à côté des composants) | 1, 2, 3 | presse-papiers, menu, correspondance, arbre des champs, collage |
| `frontend/e2e/data-export.spec.ts` | 1 | parcours d'export |
| `frontend/e2e/data-import.spec.ts` | 2, 3 | parcours d'import et de collage |

## 13. Points ouverts

1. **Lot 0** : à valider. La conception de `sudo` par seconde session est vérifiée sur un
   prototype isolé ; il reste à la confirmer dans le vrai code (copie système des `@constrains`,
   surcoût mesuré).
2. **Plafond de lignes à l'import** : à fixer au lot 2, après mesure.
3. **Savepoint sous SQLite** : à vérifier en tout début de lot 2 (§8.2).
4. **Performances d'`odfpy`** en lecture sur un gros fichier : à mesurer au lot 1.

## 14. État d'avancement (22 décembre 2026)

Les quatre lots sont implémentés, testés et documentés. Écarts avec le plan, tous voulus et
documentés dans architecture.md :

**Lot 0 (§ 18.M)**
- `sudo` et l'écouteur vivent dans `core/system_mode.py`, pas dans `core/database.py`.
- Pour un utilisateur **sans restriction de lecture** (l'administrateur), `sudo` suspend l'utilisateur
  sur la même session au lieu d'ouvrir une seconde session : le filtre ne faisait rien pour lui ;
  aucun surcoût ni changement de comportement pour lui.
- `propagate_to_loaders=False` : sans lui, un contrôle parti d'un objet chargé en mode utilisateur
  restait filtré même dans un bloc système.
- Le moteur de droits lit l'utilisateur, ses groupes et les lignes de droits par la seconde session
  (`current_user`, `system_user`) : sinon un consultant, qui ne lit pas `res_groups`, perdait ses
  droits.
- L'erreur sur un many2one illisible ne concerne que le chargement à la demande ; un chargement groupé
  laisse la cible vide.
- **Écriture d'un champ lié** : restée directe (passer par `update()` provoquait une récursion entre un
  MEF et ses services), avec en plus le contrôle du droit d'écriture sur la cible et l'écriture des
  seules valeurs qui changent.
- Lus en mode système en plus de ce que prévoyait le plan : paramètres système (comme Odoo), score et
  carte de chaleur (agrégats assumés), nom affiché, et les trois contournements étroits existants
  (changement de mot de passe, langue, connexion locale dans `whoami`).
- `acting_user(db)` ajouté pour les contrôles qui dépendent de la personne (un seul cas :
  `CustomFilter._validate_domain`).
- Coût mesuré : nul pour l'administrateur ; cinq requêtes de plus par écriture pour un utilisateur
  restreint.

**Lot 1 (§ 29.A à F)**
- `DropdownMenuButton.vue` extrait de `ReportPrintMenu.vue` (qui l'utilise désormais) au lieu d'une
  fenêtre d'export : l'export simple se fait directement depuis le menu, par format.
- **Ajouts du socle sur les bases existantes** : `detect_core_changes` (tables, colonnes, groupes,
  droits) déclenche la mise à niveau habituelle ; sans lui, ces ajouts n'arrivaient qu'avec la
  montée de version d'un module.
- Correctif en passant : l'URL `blob:` d'un téléchargement était révoquée trop tôt (fichier vide sous
  Chromium) ; vaut aussi pour l'impression.

**Lot 2 (§ 29.H à J)**
- Identifiants attribués **dès la création** (et non à l'export, comme Odoo) : l'export ne fait que
  lire. Complétion des lignes insérées en SQL brut en une requête par table.
- Deux pièges corrigés à la racine : `CRUDMixin` annulait toute la transaction sur erreur même dans
  un savepoint (`_rollback_unless_nested`) ; le pilote SQLite validait un savepoint ouvert en première
  instruction (`ensure_transaction_begun`).
- Champ obligatoire absent d'une création : nommé par son libellé.
- Démarrage : la lecture d'un paramètre système ne lit plus que la colonne `value` (sinon une colonne
  ajoutée au socle empêchait le serveur de démarrer avant la mise à niveau de la base par défaut).

**Lot 3 (§ 29.K)**
- `DataExportDialog.vue` est le seul composant propre au chantier (téléchargement et arbre chargé à la
  demande hors de portée de `GenericWizard.vue`).
- Correspondances mémorisées **partagées par la base** (pas par utilisateur).
- Ctrl+V : en-tête du fichier construit avec les noms techniques des colonnes visibles.

**Limites connues** : architecture.md § 29.G.

**Tests** : backend `test_orm_read_rules.py`, `test_data_exchange_formats.py`,
`test_data_exchange_export.py`, `test_data_exchange_rights.py`, `test_external_ids.py`,
`test_data_exchange_import.py`, `test_export_templates.py`, compléments dans
`test_system_mode_sessions.py`, `test_modules_upgrade.py`, `test_modules_mechanism.py`,
`test_instance_admin.py` ; frontend Vitest `clipboardTable.test.ts`, `dataExchange.test.ts`,
`GenericList.dataExchange.test.ts` ; Playwright `data-export.spec.ts`, `data-import.spec.ts`,
`data-paste-and-templates.spec.ts`.

**Points ouverts restants** : le plafond par défaut de 10 000 lignes n'a pas été mesuré sur un gros
fichier (ni les performances d'`odfpy` au-delà de quelques milliers de lignes) ; les savepoints sous
PostgreSQL ont un test, non exécuté faute de serveur PostgreSQL configuré pour la suite.

