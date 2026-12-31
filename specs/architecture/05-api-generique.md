[Architecture technique](../architecture.md) › § 5

## 5. Moteur d'API Générique Dynamique et RPC

Pour accélérer le développement et supprimer le code chaudière (boilerplate), Skolastix utilise un moteur d'API 100% dynamique et réfléchi dans [generic.py](../../backend/app/core/api/generic.py).

### A. Découverte et Cartographie Automatique (MODEL_MAP)
Au démarrage du serveur, tous les modèles Python du dossier `backend/app/core/models` sont importés dynamiquement via `pkgutil` et `importlib`. Le moteur introspecte ensuite :
1. **Les modèles physiques SQL** : En lisant le registre des mappers de `Base.registry.mappers` et leurs propriétés `__tablename__`.
2. **Les modèles virtuels transitoires (`TransientModel`)** : En découvrant récursivement toutes les sous-classes de `TransientModel` pour les ajouter à la cartographie `MODEL_MAP`.

### B. Schémas Pydantic et Endpoints CRUD Déclarés à la Volée
Pour chaque ressource détectée dans `MODEL_MAP` :
- Le moteur génère dynamiquement deux schémas Pydantic V2 distincts (`CreatePayload` et `UpdatePayload`) via `pydantic.create_model` en introspectant le type de chaque colonne SQL.
- Le moteur enregistre automatiquement auprès de FastAPI les routes CRUD standards : `GET /api/generic/{resource_name}` (liste), `GET /{id}` (lecture), `POST` (création), `PATCH /{id}` (modification partielle : seuls les champs envoyés changent) et `DELETE /{id}`, plus les routes annexes (`/actions`, `/copy`, `/name_search`, `/read_group`, import et export) déclarées dans `generic.py`. Il n'y a pas de `PUT` : le code réel fait foi, la liste complète se lit dans `/api/openapi.json`.
- Les `TransientModel` sont intégrés de manière transparente pour les opérations de lecture (`GET`), mais lèvent automatiquement une exception `405 Method Not Allowed` pour les requêtes d'écriture.

**Polymorphisme plutôt que branchement par type (`if issubclass(model, TransientModel)`)** : les endpoints génériques (`generic.py`) ne testent jamais le type concret du modèle pour décider quoi faire — ils appellent uniformément `model.read()`, `model.count()`, `model.clean_payload()`, `model.create()`/`instance.update()`/`instance.delete()`, et laissent chaque classe fournir sa propre implémentation :
- `CRUDMixin` (modèles réels) implémente ces méthodes avec de vraies requêtes SQL.
- `TransientModel` fournit ses propres versions : `count()` retombe sur `len(read(...))`, `clean_payload()` renvoie le payload tel quel (pas de colonne SQL à typer), et `create()`/`update()`/`delete()` lèvent `UnsupportedOperationError` — que `generic.py` traduit en `405` (à distinguer du `400` générique réservé aux erreurs de validation métier `ValueError`).
- **Limite connue, acceptée** : `update`/`delete` sur un `TransientModel` dont `read()` exige un domaine précis (ex: `TrmdSynthesis`, qui exige `school_id`) renvoient `404` ("introuvable") plutôt que `405` ("non supporté") si l'enregistrement n'est pas trouvable sans ce domaine — l'endpoint cherche l'enregistrement par `id` seul avant d'appeler `update()`/`delete()`, qui ne sont donc jamais atteints pour lever `UnsupportedOperationError`. Non corrigé délibérément : quand cette limite a été relevée, `trmd_syntheses` n'était appelé nulle part dans le frontend pour une écriture, et les autres `TransientModel` (assistants, ressources virtuelles comme `CompositionModeOption`, leur nombre augmente avec les modules : la liste est générée dans [`reference-genere.md`](reference-genere.md)) ne reçoivent pas d'écriture générique — corriger un code HTTP sur un chemin inatteignable en pratique ne justifiait pas le code supplémentaire (une méthode `supports_write()` sur les deux classes + deux gardes dans `generic.py`, testée puis retirée après discussion).
- Le filtre `?ids=1,2,3` (section 15.L) est lui aussi devenu générique à ce niveau : une valeur liste sur la clé `"id"` d'un `domain` est reconnue comme un `IN(...)` par `CRUDMixin._apply_domain`, au lieu d'une branche dédiée dans l'endpoint liste.

Seul le point d'entrée `make_pydantic_model` (génération du schéma OpenAPI, section B) garde un test de type explicite : il n'a pas de colonnes SQL à introspecter pour un `TransientModel`, ce qui est une différence structurelle (schéma vs CRUD à l'exécution), pas la même préoccupation.

**Nullabilité réelle vs. "Optional" du schéma (piège du bouton "effacer")** : `make_pydantic_model` enveloppe en `Optional[type]` tout champ possédant un default Python (pour permettre son omission d'un payload de mise à jour partiel), y compris des colonnes SQL déclarées `nullable=False` avec `default=0` (ex: `Service.weekly_duration_split_minutes`). Le JSON Schema résultant (`anyOf: [type, null]`) ne dit donc **pas** si `null` est une valeur de domaine valide — seulement si le champ peut être omis. Pour cette information réelle, chaque propriété de colonne porte désormais un champ `nullable` distinct, copié directement depuis `column.nullable` (pas déduit du wrapping `Optional`). Le frontend (`App.vue::getFormFieldsConfig`) le propage sur chaque définition de champ et les widgets `SearchableSelect.vue`/le `<select>` natif de `GenericForm.vue` n'affichent leur option/bouton "effacer" (→ `null`) que si `field.nullable !== false` — un champ non-nullable n'expose que ses vraies options (ex: l'entrée "Aucune" à `0` injectée par `get_duration_options(include_zero=True)`), qui est sa véritable représentation d'"absence" au niveau métier.

Côté écriture, `CRUDMixin.clean_payload(payload_dict, allow_null=False)` ignore par défaut toute valeur `None` du payload (utile en création : laisser les defaults SQL s'appliquer). `make_update_endpoint` appelle `clean_payload(..., allow_null=True)` : les éditeurs génériques (édition en ligne de `GenericList.vue`, formulaire de `GenericForm.vue`) renvoient l'enregistrement complet, donc un champ que l'utilisateur vient d'effacer arrive à `None` dans ce payload précis — le filtrer silencieusement rendait le bouton "×" inopérant sans aucun retour visible. Avec `allow_null=True`, ce `None` atteint réellement `instance.update()` ; s'il cible une colonne `NOT NULL`, l'`IntegrityError` SQL remonte normalement en `400` — un vrai message d'erreur plutôt qu'un silence trompeur, filet de sécurité pour tout champ dont le frontend aurait, par erreur, quand même proposé l'effacement.

### C. Moteur RPC Générique (Appels de Méthodes)
N'importe quelle méthode métier (de classe ou d'instance) déclarée sur un modèle peut être invoquée directement par le frontend via :
- **Méthodes de classe** : `POST /api/generic/{resource_name}/call/{method_name}`
- **Méthodes d'instance** : `POST /api/generic/{resource_name}/{item_id}/call/{method_name}`

```mermaid
sequenceDiagram
    participant Client as Frontend (Vue 3)
    participant API as generic.py (FastAPI)
    participant Model as Modèle Python (ex: School)
    participant DB as Session SQLAlchemy

    Client->>API: POST /api/generic/schools/1/call/test_instance_method <br> Payload: {"args": [], "kwargs": {"prefix": "Bienvenue"}}
    API->>DB: Récupération de l'instance par ID (1)
    API->>API: Introspection de la signature (inspect.signature)
    Note over API: Détection & Injection de la session 'db' active
    API->>Model: exécution: school.test_instance_method(db=db, prefix="Bienvenue")
    Model-->>API: Retourne le résultat ("Bienvenue à Ecole Test")
    API->>API: Sérialisation récursive (sqla_to_dict)
    API-->>Client: Réponse JSON ("Bienvenue à Ecole Test")
```

- **Injection Automatique de Session** : Le moteur utilise `inspect.signature` pour détecter si la méthode attend l'argument nommé `db` (Session). Si c'est le cas, la session active du pool de connexions est injectée automatiquement.
- **Sérialisation Récursive** : Le résultat de l'exécution est sérialisé dynamiquement (objets SQLAlchemy ou `TransientModel` individuels ou en listes, types primitifs), éliminant le besoin de schémas de sortie codés en dur.

### D. Abstraction ORM et Validation Métier (`CRUDMixin` & `@constrains`)
Le routeur d'API générique délègue l'intégralité de sa logique de persistance à une classe utilitaire fondamentale : le `CRUDMixin`. Hérité par l'ensemble des modèles SQLAlchemy du projet, ce mixin joue le rôle d'un composant intelligent agissant comme pont entre le JSON brut et l'ORM.

**1. Traitement Intelligent des Payloads (Relations N-à-N)**
- Plutôt que d'assigner manuellement chaque champ, l'API invoque simplement `Model.create(db, payload)` ou `instance.update(db, payload)`.
- Le `CRUDMixin` inspecte dynamiquement la requête. S'il détecte un attribut se terminant par `_ids` (ex: `teacher_ids`), il comprend automatiquement qu'il s'agit d'une relation *Many-to-Many*. Il exécute de lui-même les requêtes pour récupérer les objets cibles et met à jour les liaisons (rattachement ou détachement) sans aucune ligne de code supplémentaire dans les contrôleurs.
  - **Ordre des Collections (Nouveau)** : Si la relation `Many-to-Many` porte la métadonnée `"ordered_by": "sequence_order"` dans son dictionnaire `info`, le `CRUDMixin` respecte scrupuleusement l'ordre des `ids` envoyés par le frontend. Il mettra à jour automatiquement la colonne `sequence_order` de la table d'association `secondary` pour persister cet ordre.

**2. Validation Métier Déclarative (`@constrains`)**
Pour garantir l'intégrité métier des données avant leur enregistrement en base, le `CRUDMixin` intègre nativement un moteur de validation déclaratif (inspiré d'Odoo) qui s'exécute juste avant la fin de l'opération :
- **Déclaration sur le modèle** : Les règles d'intégrité strictes (ex: "impossible de lier deux parties de classe d'une même partition") sont codées sous forme de méthodes directement dans la classe du modèle SQLAlchemy (ex: `ClassPartLink`), annotées avec le décorateur `@constrains("champ_a", "champ_b")`.
- **Exécution automatique** : Lors d'un `.create()` ou d'un `.update()`, le `CRUDMixin` filtre les méthodes annotées par `@constrains`. Si les champs modifiés par le payload font partie de ceux surveillés par le décorateur, la méthode est automatiquement invoquée.
- **Sécurité et Feedback UI** : Si la règle métier est violée, la méthode lève explicitement une `ValueError`. Cette exception remonte jusqu'au gestionnaire de transaction (`get_db`) qui exécute un `db.rollback()` pour annuler l'intégralité des modifications. L'erreur est finalement transmise au frontend sous forme de code `HTTP 400 Bad Request`, affichant le texte de l'erreur directement dans le composant `GenericForm.vue` de l'utilisateur.
- **Génération automatique de relations/données dérivées** : Les méthodes de contraintes ou événements de cycle de vie sont également utilisés pour propager automatiquement des modifications de structure. Par exemple, la création d'une `ClassPart` au sein d'une partition engendre automatiquement la création de liens `ClassPartLink` d'exclusion avec toutes les autres parties de classe des autres partitions de la même division.
- **Piège découvert : un `create()` surchargé qui ne passe jamais par `CRUDMixin.create()` ne déclenche JAMAIS `@constrains`** (`ResourcePreference.create()`, `backend/app/modules/timetable_base/models/preference.py`, voir `attribution_week_type_auto.md` Échange 9). Certains modèles ont une logique de création trop spécifique pour la boucle générique (ici : upsert, scission et fusion de plages A/B/W en une grille de préférences) — leur `create()` construit alors les instances `cls(...)` directement et fait `db.add()`/`db.flush()` sans jamais appeler `super().create()`. Comme le dispatch `@constrains` vit *dans* `CRUDMixin.create()`/`update()`, un tel `create()` personnalisé ne le traverse jamais : une règle purement déclarée en `@constrains` y reste silencieusement lettre morte, sans erreur ni avertissement à l'écriture de la méthode. Le correctif générique n'est pas d'éviter ce pattern (l'upsert/scission reste le plus clair pour ce cas), mais de **valider explicitement en tête d'un tel `create()` personnalisé**, en plus (pas à la place) du `@constrains` classique qui continue de couvrir `update()` — une méthode statique partagée entre les deux évite la duplication de la règle elle-même. Avant de faire confiance à un `@constrains` sur un modèle donné, vérifier que son `create()` (s'il est surchargé) appelle bien `super().create()` quelque part.

**3. Alternative native : `@validates` (SQLAlchemy), quand `@constrains` arrive trop tard**

`@constrains` est un mécanisme entièrement maison ; `sqlalchemy.orm.validates` est natif, et répond à un besoin différent : comparer fiablement l'ANCIENNE et la NOUVELLE valeur d'un attribut précis au moment exact où il change, plutôt que de valider l'état final une fois tous les champs déjà posés.

```python
from sqlalchemy.orm import validates

@validates('classroom_id')
def _validate_classroom_id_immutable(self, key, value):
    if sa_inspect(self).transient:
        return value  # première affectation, à la création : toujours autorisée
    if self.classroom_id == value:
        return value  # valeur resoumise identique : rien à rejeter
    raise ValueError("...")
```

- **Timing radicalement différent** : `@constrains` s'exécute TARD — `CRUDMixin.create()`/`update()` applique d'abord TOUS les `setattr()` des `vals` soumis, puis boucle sur `dir(instance)` (ordre alphabétique) pour invoquer chaque méthode `@constrains` concernée. `@validates`, lui, s'exécute de façon SYNCHRONE, à l'instant précis du `setattr` — avant même que le reste de la boucle de `create()`/`update()` ne continue.
- **Piège concret qui a motivé ce choix** (`CourseClassroomRequirement._validate_classroom_id_immutable`, plan salles) : `_cascade_decrement_parent_group_line` (`@constrains`, nom commençant par 'c') s'exécutait AVANT le contrôle d'immuabilité (nom commençant par 'v') dans l'ordre alphabétique de la boucle — et cette première méthode fait sa propre requête, ce qui déclenche un autoflush SQLAlchemy qui écrit la nouvelle valeur en base avant même que le contrôle d'immuabilité ne tourne. Conséquence vérifiée empiriquement : `get_history(passive=PASSIVE_OFF)` retombait à `has_changes()=False` juste après cet autoflush intermédiaire, rendant impossible de distinguer "valeur inchangée" de "valeur changée puis déjà flushée" — un changement réel aurait été laissé passer. En passant à `@validates`, `self.classroom_id` vaut encore l'ANCIENNE valeur au moment de la comparaison avec `value` (la nouvelle), quel que soit l'ordre des autres méthodes ou un flush intermédiaire ailleurs.
- **Signature et portée différentes** : `@validates` reçoit `(self, key, value)` — pas de `db` en paramètre direct (accessible via `object_session(self)` si vraiment nécessaire, mais rarement utile pour ce genre de contrôle). Il se déclenche sur **n'importe quel** `setattr` Python de l'attribut concerné, y compris une écriture directe qui bypass `Course.update()`/`CRUDMixin` entièrement (ex: un write-back solveur qui fait `db_course.timeslot_id = ...` en direct, voir section 15.G) — contrairement à `@constrains`, qui ne se déclenche QUE via la boucle interne de `CRUDMixin.create()`/`update()`.
- **Pas un remplaçant général de `@constrains`** : `@constrains` reste le choix par défaut de ce projet pour toute logique métier multi-étapes (requêtes, cascades, création/modification d'autres enregistrements) — un `@validates` n'a que `(key, value)`, mal adapté à ce genre de logique. `@validates` n'est le bon outil que pour ce cas précis et étroit : détecter fiablement un changement réel de valeur, immunisé contre l'ordre d'exécution d'autres méthodes ou un autoflush intermédiaire.

### E. Formulaires Réactifs et Pattern `@onchange` (Draft in-memory)
Pour offrir une expérience utilisateur ultra-réactive sans pour autant dupliquer la logique métier entre le frontend et le backend, Skolastix implémente un pattern inspiré de l'ORM Odoo : l'évaluation en mémoire des brouillons (Drafts) via le décorateur `@onchange`.

**1. Logique Backend Centralisée**
Les règles de synchronisation des champs (ex: décocher automatiquement "même journée" si l'utilisateur coche "demi-journées d'écart") sont écrites directement sur le modèle SQLAlchemy sous forme de méthodes de classe annotées avec `@onchange('champ_declencheur')`.
- Lorsqu'une modification intervient côté frontend, l'API générique (endpoint `POST /api/generic/{resource}/onchange`) est appelée avec les valeurs brutes du formulaire (le Draft) et le nom du champ modifié.
- Le `CRUDMixin` instancie alors un objet en mémoire (sans aucune transaction en base de données), peuple ses attributs, exécute dynamiquement les méthodes `@onchange` rattachées au champ déclencheur, puis calcule un "diff" des champs qui ont été altérés par la logique métier.
- Ce delta est renvoyé instantanément au frontend.

### F. Mécanisme des Actions Personnalisées (`__actions__`)
Skolastix permet d'enrichir les interfaces génériques (`GenericForm.vue`, `GenericList.vue`) en injectant des boutons d'actions contextuels directement pilotés par le modèle backend.

**Déclaration sur le modèle**
L'attribut de classe `__actions__` définit la liste des actions disponibles pour la ressource. L'API générique lit cet attribut et l'envoie au frontend en même temps que le schéma.
```python
    __actions__ = [
        {
            "id": "compose_course",
            "label": "Décomposer le cours",
            "type": "wizard",
            "component": "CourseCompositionWizard",
            "icon": "fa-sitemap",
            "condition": "record.is_composed === true && record.status !== 'COMPLETELY_PLACED'"
        }
    ]
```

**Types d'actions supportées**
- **Type `api`** : Déclenche un appel RPC asynchrone vers une méthode backend d'instance via l'endpoint générique `POST /api/generic/.../call/{id}`. C'est idéal pour un bouton d'action simple ("Valider", "Générer", etc.).
- **Type `wizard`** : Ouvre une modale contenant soit un composant Vue.js bespoke (déclaré via `component`, échappatoire pour un besoin qui ne rentrerait pas dans le moule générique), soit — cas par défaut quand `component` est absent — `GenericWizard.vue`, piloté par une liste `steps` déclarée sur l'action elle-même. Voir section 15.M pour le détail du mécanisme `steps`.
- **Type `bulk_api`** : appelle une méthode de classe sur la sélection d'une liste ou d'un pivot, avec le paramètre `ids` (section 15.L, § 15.AK).
- **Type `bulk_wizard`** : ouvre, depuis le menu « Actions » d'une liste, l'assistant d'une **autre** ressource en lui transmettant la sélection — l'équivalent des `active_ids` d'Odoo. Voir § 15.AK.
- **Type `report`** : imprime la sélection ou l'enregistrement affiché (section 22.D).

**Affichage dynamique (Condition)**
La clé `condition` déclare quand l'action est proposée, sous forme **déclarative** (audit
d'architecture du 2026-12-29, SEP-2 ; voir le point 3 ci-dessous), évaluée sur la **sélection** —
l'enregistrement affiché pour une fiche, les lignes cochées pour une liste ou un tableau croisé
(`utils/fieldExpressions.ts::selectionConditionMet`) :
- un **domaine** : l'action est proposée si au moins un enregistrement sélectionné le vérifie
  (`[["status", "!=", "PLACED"]]` sur un cours, `[["is_pinned", "=", false]]` pour « Placer
  automatiquement la sélection ») ;
- un **objet** `{"domain": …, "min_records": 2, "max_records": …}` quand le nombre
  d'enregistrements compte (`{"min_records": 2}` pour « Aligner ») ;
- absente : toujours proposée.
C'est un filtre d'affichage : la méthode appelée refait ses contrôles.

**2. Synchronisation Frontend Debouncée**
Côté Vue 3 (`GenericForm.vue`), un `watcher` intelligent observe les modifications locales du formulaire (`localModel`). Pour éviter de surcharger le réseau lors d'une saisie rapide, l'appel à l'API `/onchange` est "debouncé" (ex: 250ms). Dès réception de la réponse, le frontend fusionne le diff, ce qui déclenche la mise à jour réactive de l'interface (cases qui se cochent/décochent, valeurs forcées) sans aucun enregistrement manuel de la part de l'utilisateur.

**3. Conditions d'interface déclaratives (`readOnlyExpr`, `requiredExpr`, `invisibleExpr`)**
Griser un champ, le rendre obligatoire ou le masquer selon les valeurs de la fiche ne demande pas
d'aller-retour avec le serveur : la condition est déclarée dans l'`info` du champ (modèle Python) ou
dans `ui.json`, et évaluée par le navigateur à chaque rendu.

**Une condition est un booléen ou un DOMAINE** (même langage que les filtres et les droits, § 15.AO),
évalué sur l'enregistrement par `utils/fieldExpressions.ts::evaluateCondition` — comme les attributs
`invisible`, `required` et `readonly` des vues d'Odoo :
- `"invisibleExpr": [["scope", "!=", "CUSTOM_HALF_DAYS"]]` ;
- `"readOnlyExpr": ["|", ["class_part_ids", "!=", false], ["division_targets", "!=", false]]` ;
- comparaison entre deux champs de la même fiche : la valeur `{"field": "model.<champ>"}`
  (`[["target_subject_a_id", "=", {"field": "model.target_subject_b_id"}]]`).

Ce que voit un domaine de condition (`conditionRecord`) — trois ajouts propres à l'interface, jamais
envoyés au serveur : `parent.<champ>` (un champ de la fiche qui contient une liste intégrée, le
`parent` d'Odoo) ; `<champ>.count` (nombre d'éléments d'une liste : `[["subject_ids.count", "=", 1]]`) ;
une ligne pas encore enregistrée (identifiant provisoire « new_… ») a `id` faux, et un texte vide vaut
une valeur vide — `[["id", "!=", false]]` se lit « déjà enregistré ».

**Pourquoi plus de JavaScript.** Ces conditions étaient des expressions JavaScript évaluées par
`new Function`, interdit par la politique de sécurité du contenu de production
(`script-src 'self' 'wasm-unsafe-eval'`, § 23.C, sans `'unsafe-eval'`, qu'on n'ajoute pas) : en
production, elles échouaient en silence (champ jamais masqué, action jamais proposée), alors que le
serveur de développement, qui ne pose aucune politique, les évaluait. Une expression JavaScript
(chaîne) n'est plus jamais évaluée : signalée une fois dans la console, elle vaut « faux » — ce
qu'elle valait déjà en production. Un module tiers la remplace par un domaine.
`backend/tests/test_ui_conditions.py` vérifie qu'aucun `ui.json`, aucune `info` de champ, aucune
action ni aucun assistant des modules chargés n'en déclare encore, et que chaque domaine est bien
formé. `backend/tests/test_spa_bundle_e2e.py` vérifie, sur le bundle construit et servi par
`core/spa.py` avec sa politique, dans Chromium, qu'une condition s'applique et suit la saisie (§ 23.C).

**Noms des clés.**
- **Dans les modèles Python (`info`)** : les clés suffixées `readOnlyExpr`, `requiredExpr`,
  `invisibleExpr` sont **obligatoires** : `readOnly` et `required` sont des mots-clés du schéma
  OpenAPI, typés booléens ; un domaine y casserait la génération du schéma.
- **Dans `ui.json`** : `readOnly`, `required` et `invisible` acceptent directement un booléen ou un
  domaine (`"readOnly": [["id", "!=", false]]`) ; les clés `*Expr` restent lues.

**Un seul langage, deux évaluateurs.** Le domaine d'une condition porte sur un enregistrement en
mémoire, pas encore enregistré : il ne peut pas être envoyé au serveur. L'évaluateur du navigateur
(`utils/domain.ts`) reste donc, pour cet usage (voir SEP-5 dans l'audit : les listes passeront, elles,
par le serveur). Un jeu de cas commun, `backend/tests/domain_parity_cases.json`, est rejoué contre
le compilateur SQL du serveur (`test_domain_parity.py`) et contre le navigateur
(`utils/domain.parity.test.ts`) : une divergence fait échouer l'un des deux. Il a conduit à aligner
le serveur sur la sémantique d'Odoo des valeurs vides (`access_control._scalar_clause`, § 15.AO).

**4. Composants Widgets Spécifiques (ex: `many2many`)**
L'interface `GenericForm.vue` prend en charge l'attribut optionnel `widget` (et `widgetParams`) dans `ui.json` ou dans les informations du modèle.
- **Widget `many2many`** (`Many2ManyOrderedList.vue` ; nommé `many2many_ordered_list` jusqu'au 2026-12-28) : Conçu spécifiquement pour les champs "Many-to-Many". Ce widget remplace le champ multi-sélection classique par une mini-vue liste. 
  - Il permet de visualiser plusieurs colonnes d'informations en interrogeant la propriété `rawData` injectée côté frontend.
  - Les colonnes FK (ex. `subject_id`, `teacher_ids`) affichent un libellé seulement si leur ressource est connue : déclarer `"resource": "subjects"` sur la colonne fait charger ses options par le widget lui-même. Sans cela, il ne trouve le libellé que si cette ressource est déjà dans le cache du formulaire actif, sinon il affiche l'identifiant brut.
  - **Liste en consultation dont l'édition se fait ailleurs** (`widgetParams.openScreen`, id d'une feuille de menu) : chaque ligne ouvre cet écran sur son enregistrement (son id en paramètre), et un lien « Ouvrir dans son écran » ouvre l'écran tel quel, sans liste d'ids (`services/screens.ts` : `screenById`, `screenUrl`, puis `getAppHost().navigate`, comme les tuiles du tableau de bord ; sans effet si l'écran n'est pas accessible). Ex. l'onglet « Contraintes » de la fiche Matière, qui liste `Subject.subject_constraint_ids` — champ **calculé** (`@exposed` avec `"resource"` et `"type": "multiselect"`, voir `Alternation.week_calendar_ids`) des contraintes 2 à 2 où la matière figure en A ou en B — et renvoie à l'écran « Contraintes 2 à 2 ».
  - Une colonne peut déclarer `emptyText`, affiché quand sa valeur est vide parce que le vide a un sens (ex. « Toutes » pour une contrainte sans classe désignée) ; un booléen s'affiche « Oui »/« Non » ; un champ à liste de choix (`options` dans le schéma publié du modèle cible, ex. le `type` d'une contrainte entre cours) affiche le libellé du choix, pas sa valeur technique.
  - En lecture seule (`"readOnly": true`), le widget n'affiche aucun contrôle (ni ajout, ni retrait ✕, ni flèches) : c'est une simple table de consultation. Pour lui donner toute la largeur sans étiquette à gauche, déclarer `"label": null` (un libellé nul masque l'étiquette et le widget récupère sa colonne).
  - Il peut inclure une **poignée** pour ordonner les éléments de l'association : elle ne s'affiche que si une colonne déclare `"widget": "handle"` en nommant (`key`) la colonne de la table d'association qui porte l'ordre (et jamais en lecture seule) ; son `invisibleExpr` (domaine sur la fiche, `[["type", "!=", "ORDER"]]`) la masque quand l'ordre ne compte pas (cours d'une contrainte : seulement pour « Imposer un ordre »). Sans elle, réordonner ne changerait que l'affichage local et serait perdu à l'enregistrement — d'où leur absence par défaut. Les modifications d'ordre modifient l'ordre du tableau envoyé au backend.
  - Côté backend, grâce à la généricité du `CRUDMixin`, il suffit d'ajouter `"ordered_by": "sequence_order"` dans le dictionnaire `info` du modèle Python pour que ce nouvel ordre soit sauvegardé silencieusement dans la table d'association `secondary`. Les deux réglages vont ensemble : `ordered_by` (modèle) enregistre l'ordre, la colonne `handle` (vue) l'expose (ex. `CourseToCourseConstraint.courses`).

- **Mode association (`widgetParams.pickResource`) — retiré le 2026-12-28.** Il servait aux
  relations one2many vers un objet de liaison possédé (ex. `MefDivision`, qui porte
  `forecast_student_count`) et écrivait chaque ligne au serveur aussitôt (POST, DELETE, PATCH par
  cellule). Ces neuf tables de liaison (responsables, vœux de spécialité, MEF d'une classe…)
  s'affichent désormais par le widget `one2many`, défaut d'une relation possédée dans une fiche
  (§ 31.E) : l'objet de liaison est une ligne de la liste intégrée, l'élément choisi un many2one en
  cellule, et tout s'enregistre avec la fiche. Les doublons qu'écartait la liste de choix sont
  refusés par le serveur (`@constrains` d'unicité de chaque modèle de liaison, dont
  `MefDivision._check_unique_mef_division`). Voir archive/proposition_widgets_relationnels.md.

### G. Garde-fou de Réentrance sur Cascades ORM (drapeau ambiant sur `db`, pendant du contexte Odoo)

> Ces drapeaux ambiants sont recopiés sur la seconde session de `sudo(db)` à chaque entrée dans
> un bloc système (§ 18.M) : une garde de réentrance posée par l'appelant reste vue du code
> système (contrôles et cascades, qui tournent en mode système depuis le lot 0 du chantier
> import/export).
Certains `@constrains` (section D) déclenchent, en cascade, des écritures sur d'AUTRES enregistrements du même modèle (ex: propager une modification vers des enregistrements liés). Or ces écritures repassent elles-mêmes par `create()`/`update()`/`delete()`, donc redéclenchent potentiellement le même `@constrains` — boucle infinie, ou pire, un calcul dérivé exécuté sur un état intermédiaire (incomplet) d'une cascade encore en cours plutôt que sur son état final.

**1. Le mécanisme : un attribut dynamique posé sur l'objet `Session`**
Python autorise à poser n'importe quel attribut sur n'importe quel objet — `db._nom_du_drapeau = True` fonctionne sans déclaration préalable, purement en mémoire. Puisque `db` (la `Session` SQLAlchemy) est déjà systématiquement passée en paramètre à chaque `create()`/`update()`/`delete()`/méthode `@constrains` de ce code, l'accrocher directement dessus évite d'introduire un second paramètre de contexte partout :
```python
def _fonction_sensible_a_la_reentrance(db: Session, ...):
    if getattr(db, "_drapeau", False):
        return  # une cascade équivalente est déjà en cours plus haut dans la pile
    db._drapeau = True
    try:
        ...  # écritures qui peuvent redéclencher cette même fonction, en toute sécurité
    finally:
        db._drapeau = False
```
Le `try`/`finally` garantit que le drapeau retombe même si une exception interrompt la cascade.

**2. Portée : la durée de vie de `db`, jamais partagée entre utilisateurs**
`get_db()` (`backend/app/core/database.py`) crée une instance de `Session` **par requête HTTP** et la détruit à la fin (`finally: db.close()`). Le drapeau ne vit donc que le temps d'une requête, sur l'objet `db` de cette requête précise — deux utilisateurs (ou deux onglets) travaillant en parallèle ont chacun leur propre `db`, donc leur propre drapeau, sans aucune interférence possible. C'est l'équivalent fonctionnel du dictionnaire de contexte d'Odoo (`self.env.context`), lui-même scopé à l'`Environment`/transaction courante — la différence est le support : Odoo transporte un `context` explicite en paramètre de chaque appel ORM, alors qu'ici on réutilise `db`, déjà omniprésent, plutôt que d'ajouter un paramètre dédié partout.

**3. Variante : identifiant plutôt que booléen, pour de la réentrance imbriquée mais distincte**
Un simple booléen bloque *toute* réentrance, y compris légitime (ex: une cascade sur le service A qui doit normalement continuer à déclencher un traitement sur un service B différent). Quand il faut distinguer "je suis en train de traiter CET enregistrement précis" de "un traitement quelconque est en cours ailleurs", on stocke un identifiant plutôt qu'un booléen, avec sauvegarde/restauration de la valeur précédente (pile implicite via une variable locale) :
```python
if getattr(db, "_traitement_en_cours_pour_id", None) == self.id:
    return
precedent = getattr(db, "_traitement_en_cours_pour_id", None)
db._traitement_en_cours_pour_id = self.id
try:
    ...
finally:
    db._traitement_en_cours_pour_id = precedent
```
Ceci autorise un traitement imbriqué sur un AUTRE enregistrement (id différent) à s'exécuter normalement, tout en bloquant la boucle immédiate sur le même enregistrement.

**4. Piège associé : ne pas laisser un recalcul dérivé s'exécuter sur un état intermédiaire**
Quand une cascade fait plusieurs écritures successives (ex: supprimer puis recréer plusieurs lignes liées) et qu'une fonction dérivée dépend de l'ENSEMBLE de ces lignes, la garder « auto-déclenchée » à chaque écriture individuelle expose des états transitoires incomplets (ex: 0 ligne juste après la suppression, 1 ligne sur 2 après la première recréation). La garde de réentrance suffit à éviter la boucle infinie, mais pas ce problème-là : il faut en plus **suspendre totalement** le recalcul dérivé pendant toute la durée de la cascade, puis l'appeler explicitement **une seule fois**, une fois la cascade stabilisée — plutôt que de compter sur ses déclenchements automatiques.

**Implémentation de référence** : `_sync_aligned_repartitions` / `_recompute_service_weekly_durations` (`backend/app/modules/base_school/models/service.py`) combinent les trois techniques ci-dessus — garde par identifiant (`db._weekly_duration_sync_service_id`) pour la réentrance directe, garde booléenne (`db._syncing_alignment_repartitions`) pour suspendre un recalcul dérivé pendant toute une cascade multi-écritures, puis appel explicite unique de ce recalcul une fois la cascade terminée.

### H. Projection `fields=`, champs calculés par lot, recherche par nom (2026-12-30)

Audit d'architecture du 2026-12-29, [SEP-5](../archive/audit_architecture.md#sep-5) temps 1,
[BACK-2](../archive/audit_architecture.md#back-2), [FRONT-1](../archive/audit_architecture.md#front-1) (côté serveur) et
[GEN-6](../archive/audit_architecture.md#gen-6) point 3. Le but : rendre chaque lecture bon marché, quelle que
soit la taille de la page — c'est le préalable du mode serveur unique des listes (SEP-5 temps 2).

**1. Projection, comme le `read(fields)` d'Odoo.** `GET /api/generic/{ressource}?fields=a,b,c` et
`GET /api/generic/{ressource}/{id}?fields=a,b,c` :
- ne sérialisent **que** les champs demandés, et un champ calculé non demandé **n'est pas évalué** ;
  les collections (`*_ids`) non demandées ne sont même pas chargées ;
- renvoient toujours `id`, et `relation_names` limité aux liens demandés (`{}` sans lien demandé,
  § 18.D) ;
- refusent un nom inconnu (400, jamais ignoré en silence) : les noms valides sont ceux du schéma de
  la réponse (la ligne de liste n'a pas de colonne binaire, la fiche oui) ;
- sans `fields`, la réponse est **inchangée**, à l'octet (vérifié sur la base de démo pour les
  listes des cours, professeurs, classes, élèves, liens MEF–classe et salles demandées).

Une lecture projetée n'est pas validée par le schéma complet de la ressource, qui exigerait ses
champs obligatoires et remettrait à `null` tous les autres : elle est encodée telle quelle
(`_projected_response`), après validation des noms. `requested_fields`, `serialization_loader_options`
et `serialize_records(…, fields=…)` (`core/api/generic.py`) portent le mécanisme ; `fields` et les
filtres (`?ids=`, égalités, `order`) se combinent.

**2. Projections nommées.** Un modèle déclare `_projections = {"nom": (champs…)}`, demandé par
`?projection=nom` (400 si inconnu, ou combiné à `fields`). `Course._projections["grid"]` est la
projection légère de la grille : placement, durée, semaines et périodes, ressources, statut, nom —
ni les élèves, ni les contraintes entre cours, ni les durées pondérées ni les champs STS. Sur la
base de démo, les 827 cours passent de 3,6 Mo à 680 ko et de 74 à 48 requêtes. **Un champ dont la
grille a besoin s'ajoute à cette liste.** La grille la lit depuis le 2026-12-30 (§ 15.AS, point 6),
et les listes du front demandent leurs champs (`?fields=`, § 15.AS, point 5).

**3. La règle : une propriété exposée ne fait pas de requête.** Elle lit des relations, que
SQLAlchemy garde en mémoire et que la liste charge en lot, ou elle passe par une méthode « par lot ».
Pas de cache maison (décision du 2026-12-29, BACK-2 : la mémoïsation par requête est écartée) :
SQLAlchemy garde déjà chaque enregistrement une fois par clé et chaque relation chargée. Deux
déclarations de `@exposed` (`core/models/base.py`) :

- **`depends=("courses.children", "courses.periods")`** — les chemins des relations que lit la
  propriété, comme le `@api.depends` d'Odoo. La liste les ajoute à sa requête (`selectinload`, une
  requête par relation pour toute la page) ; un champ lié (`related_field`) dépend de sa relation
  sans rien déclarer, `display_name` de `display_name_depends`. Un chemin qui ne désigne pas une
  relation est ignoré. Exemples : heures enseignées d'un professeur (`courses.children`,
  `courses.periods`, `courses.period_type.periods`, `courses.weighting_coefficient_ref`), salles à
  attribuer d'un cours, ville du responsable d'un élève (`parent_links.parent`).
- **`batch="_compute_x"`** — un champ calculé **par lot** : une méthode de **classe**
  `(cls, db, records, fields)` qui reçoit **toutes** les lignes de la page et renvoie
  `{champ: {id: valeur}}`. Une même méthode peut servir plusieurs champs, calculés à partir du même
  résultat (`fields` dit lesquels sont demandés). `serialize_records` l'appelle **une fois par
  page**, avant les lignes (`compute_batch`) ; la propriété, pour un enregistrement isolé (fiche,
  appel interne), appelle la même méthode pour ce seul enregistrement (`batch_value(self, champ,
  défaut)`) : **une seule implémentation** du calcul. Une `AccessDeniedError` levée pendant le calcul
  d'une page fait retomber chaque ligne sur sa propriété, qui rend une valeur vide pour la seule
  ligne concernée (§ 18.M). Champs par lot : `Course.student_ids` et `Course.student_previews`
  (`_compute_rosters`, sur `student_timetable.effective_rosters` : élèves de la structure de tous
  les cours en une requête, lignes d'aménagement de ces élèves en une, élèves détachés en une),
  `Course.course_constraint_ids`, et les quatre champs du suivi des heures d'un projet d'accompagnement
  (`course_minutes`, `accompanied_minutes`, `unaccompanied_course_count`, `below_notification` :
  `_compute_accompaniment_hours`, sur `accompaniment.py::accompaniment_hours_batch` et
  `student_timetable.py::effective_timetables` — accompagnants, aménagements et cours de la structure
  de tous les élèves en quelques requêtes ; la liste des 3 projets de la base de démo passe de 322 à 40
  requêtes, 2026-12-30, point 6 du § 5.I). Un champ **stocké** peut aussi déclarer `batch=` : la méthode sert
  alors à son recalcul (§ 5.I, point 5), pas à la lecture — `Division.total_computed_student_count`
  et `MefDivision.computed_student_count` (une requête groupée par classe et MEF).

**4. Recherche par nom.** `GET /api/generic/{ressource}/name_search?q=&limit=&domain=` renvoie les
`[id, display_name]` des enregistrements **lisibles** dont le nom correspond — le `name_search`
d'Odoo, pour les listes de choix d'une relation, sans télécharger toute la ressource liée (FRONT-1 ;
utilisée par les widgets de relation depuis le 2026-12-30, § 15.AS). Chaque mot de `q` doit figurer (casse ignorée) dans au
moins une des colonnes de nom (`_rec_names_search`, à défaut `name` ; « dupont jean » trouve
« DUPONT Jean »). `domain` : un domaine JSON en plus (le `domain` d'un champ many2one), compilé par
`access_control` comme les droits. `limit` : 20 par défaut, 1 000 au plus. Ordre : celui du modèle.
Les droits sont ceux d'une lecture ordinaire (filtre de lecture de l'utilisateur ; sans droit de
lecture, une liste vide, comme la route de liste) ; le nom se lit comme les noms des liens d'une
ligne (§ 18.D : en lot, traduit). Un modèle sans colonne de nom filtre sur son `display_name`,
calculé en Python, parmi ses enregistrements lisibles — réservé de fait aux petites tables de
liaison. Route déclarée avant `/{id}` ; absente d'une ressource virtuelle (`TransientModel`).

**5. Ligne de contraintes d'une ressource : `HasResourceConstraint`**
(`timetable_base/models/constraint.py`, GEN-6 point 3). L'enseignant et la classe recopiaient 18 et
14 champs liés vers `ResourceConstraint`, et une propriété `constraint_record` qui refaisait sa
requête à chaque lecture (18 requêtes par professeur d'une liste). Le mixin porte une seule fois :
- la **relation** `constraint_record` (`viewonly`, `uselist=False`, jointure sur `resource_type` et
  `resource_id`, sans clé étrangère), chargée en lot par les listes ;
- les **champs liés**, générés à partir des colonnes de `ResourceConstraint` marquées
  `info={"resources": ("Teacher", "Division")}`, dans l'ordre de la table, avec leur libellé propre
  (`info["related_info"]`, à défaut celui de la colonne) — ajouter une contrainte horaire, c'est
  ajouter une colonne marquée ; ces deux clés ne sont pas publiées dans le schéma ;
- la **création** de la ligne (`_ensure_constraint_record`, appelée avant d'écrire un champ lié) ;
- sa **suppression** avec la ressource (écouteur `after_delete` de l'ORM, même transaction, quel que
  soit le chemin). Risque vérifié : la ligne restait orpheline, et SQLite réattribue l'identifiant
  le plus haut une fois libéré — l'enseignant créé ensuite en héritait. La migration
  `timetable_base` 1.12.0 (`pre_delete_orphan_resource_constraints`) retire les orphelines déjà
  présentes et les doublons (la plus ancienne ligne est gardée) ; une orpheline dont l'identifiant a
  déjà été réattribué n'est plus reconnaissable.

S'utilise sur l'extension d'un modèle : `class TeacherTimetable(HasResourceConstraint,
ModelExtension)` avec `_resource_type = "Teacher"`. Une extension n'apporte au modèle que ce
qu'elle définit elle-même (`core/modules/extension.py`) : le mixin pose donc ses membres sur la
classe de l'extension à sa déclaration (`__init_subclass__`). Schéma publié inchangé (vérifié :
schémas de lecture, création et modification des professeurs, classes et contraintes identiques).
`CRUDMixin._required_relation_keys` ne retient plus que les vrais many2one (une relation un-à-un
« inverse » a la clé primaire pour colonne locale).

**Mesures** (copie de la base de démo, administrateur de test, à chaud ; réponses identiques à
l'octet avant et après) :

| Liste | Avant | Après |
|---|---|---|
| `courses`, page 1 (500 lignes) | 3 854 requêtes, 1,27 s | 58, 0,19 s |
| `courses`, page 2 (327 lignes ; audit : 2 368, 15 s) | 2 374, 1,01 s | 57, 0,15 s |
| `teachers` (89 ; audit : 3 292) | 3 291, 0,55 s | 40, 0,07 s |
| `divisions` (33) | 544, 0,15 s | 43, 0,09 s |
| `students`, page 1 (500) | 682, 0,22 s | 183, 0,14 s |
| `students`, page 2 (457) | 489, 0,19 s | 35, 0,12 s |
| `mef_divisions` (41) | 109 | 23 |

Reste sur la page 1 des élèves le calcul des cours sans accompagnant (`unaccompanied_courses`,
heures accompagnées), une quarantaine de requêtes par élève accompagné (deux dans la base de
démo) : la projection l'évite dans une liste qui ne l'affiche pas. Budgets : § 9.L.

### I. Recherche au serveur : `domain=`, `order=`, `read_group`, champs calculés (2026-12-30)

Audit d'architecture du 2026-12-29, [SEP-5](../archive/audit_architecture.md#sep-5) temps 2, **côté serveur**.
Le serveur sait désormais filtrer, trier, paginer et regrouper toute ressource lui-même, avec le
langage de domaines des droits ; depuis le temps 2 côté front (§ 15.AT), toute liste d'une ressource
passe par lui (le navigateur ne filtre, ne trie ni ne regroupe plus en TypeScript). Le code : `core/api/search.py`
(capacités publiées, garde des domaines), `core/api/read_group.py`, `access_control.py`
(`compile_search_domain`), `models/base.py` (`field_sql_expression`, ordre).

**1. Domaine de recherche sur la route de liste.** `GET /api/generic/{ressource}?domain=<json>` : un
domaine à la façon d'Odoo (`[["name", "ilike", "dup"], ["step", ">", 3]]`), compilé en SQL par le
même compilateur que les droits (`access_control.compile_search_domain`), avec une **garde**
(`search.ListDomainGuard`) qu'un domaine d'administrateur n'a pas :
- seuls les champs que le modèle **publie filtrables** entrent dans un domaine (capacités relevées sur
  le schéma de la ligne de liste, `register_capabilities`) : un champ privé (`password_hash`), un
  champ non publié ou un champ calculé sans expression SQL est refusé (400) — sauf s'il déclare une
  méthode de recherche (point 6), que la garde appelle (`ListDomainGuard.computed_clause`) ;
- une relation traversée (`subject_ids.code`, `any`, recherche par nom d'un lien) ne teste que les
  lignes de la cible que l'utilisateur **lit** : la condition de lecture de la cible est ajoutée dans
  la sous-requête. C'est nécessaire, et vérifié par un test : les règles de lecture de l'ORM
  (§ 18.M) filtrent les entités d'une requête, pas celles d'une sous-requête `EXISTS`.

Le domaine se combine aux autres paramètres : `ids`, `school_id`, filtres d'égalité, `fields` ou
`projection`, `order`, `limit` (1 000 au plus) et `skip` ; `total` compte exactement les lignes
lisibles qui le vérifient (même condition que la page). La sémantique est celle du navigateur : le
jeu de cas commun (`domain_parity_cases.json`) est rejoué **à travers la route de liste**
(`test_generic_search.py`), en plus du compilateur seul (`test_domain_parity.py`) et de
l'évaluateur du navigateur (`domain.parity.test.ts`). Ajouts au langage, côté serveur :
- un **many2one se désigne par sa clé étrangère**, comme chez Odoo : `["subject_id.name", "=", …]`,
  `["subject_id", "any", [...]]`, et `["subject_id", "ilike", "math"]` cherche dans le nom de la
  matière (comme une liste multiple, § 15.AO) ;
- un **champ calculé qui a une expression SQL** se filtre comme une colonne (point 4) ;
- `["display_name", "ilike", …]` cherche dans les colonnes de nom (`_rec_names_search`, à défaut
  `name`) quand le nom d'usage est calculé en Python (seuls `like` et `ilike` y ont un sens) ;
- les valeurs sont **converties** au type de la colonne : une date, une date-heure, une heure ou une
  valeur d'énumération arrivent en texte dans le JSON (`"1980-01-16"`, `"PLACED"`) ;
- un domaine mal formé (JSON invalide, terme incomplet, opérateur inconnu, `any` sans liste, date
  illisible) est refusé en 400, jamais en erreur interne.

Une **date-heure** (`create_date`…) se compare sur sa valeur stockée, en UTC : le navigateur envoie
les bornes du **jour local** (`>=` et `<`, `listData.ts::serverDomainOf`, § 15.AT) plutôt qu'une
égalité, comme l'évaluateur en mémoire compare le jour local (§ 15.AO). Une **ressource virtuelle** (`TransientModel`, ex. la TRMD)
calcule ses lignes en Python : `domain` et `order` y sont refusés (400).

**2. Ordre.** `order=` accepte les champs **publiés triables** : une colonne, ou un champ calculé qui a
une expression SQL (`parse_order`, `search.check_order`). Un **lien** (clé étrangère, ou champ lié
qui recopie une clé étrangère) se trie sur le **nom** de l'enregistrement lié, comme la liste du
navigateur (§ 15.X) et comme Odoo trie un many2one sur l'ordre de sa cible : `name_order_keys` prend
l'ordre **déclaré** de la cible (`__default_order__`, ex. « sequence, name » d'un niveau : 6EME avant
TERMINALE, depuis le 2026-12-31), sinon la colonne `name` d'un modèle au nom générique, sinon les
colonnes directes de `_rec_names_search` (« nom, prénom ») ; le même ordre range les groupes d'un
`read_group` sur ce lien ; la cible est lue sur un alias de sa **table**, hors
règles de lecture, puisque son nom reste visible dans une ligne (§ 18.D). Les règles de
`order_clauses` s'appliquent toujours : texte sans accents ni casse, valeurs vides en dernier, `id`
pour départager — une pagination par `skip`/`limit` ne saute ni ne répète aucune ligne. Une
énumération n'a plus de collation (`_collated`) : sous PostgreSQL, un type énuméré natif la refuse,
et `order=gender` y échouait (erreur trouvée par le test des capacités, passé sous PostgreSQL).

**3. `read_group`.** `GET /api/generic/{ressource}/read_group?domain=&groupby=&fields=&orderby=&lazy=&limit=&offset=`
(route déclarée avant `/{id}`, absente d'une ressource virtuelle), le `read_group` d'Odoo : les
groupes, leur effectif et leurs agrégats sont calculés par la base, en **une requête groupée**, plus
une requête pour le nombre de groupes et une par modèle cible pour les noms (15 requêtes en tout sur
l'établissement des budgets, quelle que soit sa taille).

```json
{"length": 31, "groups": [
  {"subject_id": [5, "ALLEMAND LV1"], "__count": 13, "duration_minutes": 780,
   "__domain": [["subject_id", "=", 5]]}
]}
```

- `groupby` : champs publiés **regroupables**. Un lien donne `[id, nom]` (nom lu comme dans une
  ligne) ; une liste multiple (many2many) met chaque ligne dans le groupe de chacune de ses valeurs
  (jointure de la table d'association puis de la cible, quelle que soit la forme de l'association) ;
  une date se regroupe par jour, semaine (du lundi), mois (par défaut) ou année : `birth_date:week`,
  clé `"1980-01-14"` (début de la période ; `date_trunc` sous PostgreSQL, modificateurs de `date()`
  sous SQLite) ; un booléen vide compte comme faux ; une valeur vide forme son propre groupe (`null`).
- `fields` : `champ` (son agrégat déclaré) ou `champ:sum|avg|min|max|count`, sur un champ **déclaré
  agrégeable** — capacité `aggregator` publiée dans le schéma, comme l'`aggregator` d'un champ
  d'Odoo : `sum` par défaut pour une colonne numérique qui n'est ni l'identifiant, ni une clé
  étrangère, ni un booléen (`generic.py::_default_aggregator`) ; `info={"aggregator": None}` le
  retire, `info={"aggregator": "avg"}` en choisit un autre ; un champ calculé le déclare dans son
  `info`. La clé de la réponse est la demande telle quelle (`step:avg`). `__count` est toujours là.
- `orderby` : un regroupement demandé, `__count` ou un agrégat demandé, `asc` ou `desc` ; par défaut
  les regroupements dans l'ordre, un lien trié sur le nom de la cible. Départage par les clés.
- `lazy` (vrai par défaut) : seul le premier regroupement est fait, les suivants se demandent en
  dépliant un groupe ; `lazy=false` : tous à la fois (une ligne par combinaison).
- `__domain` : le domaine des lignes du groupe (le domaine demandé, puis la condition du groupe :
  `= valeur`, `= false` pour le groupe vide, `>=`/`<` pour une période). La liste le reprend tel quel
  pour charger les lignes d'un groupe déplié ; le test vérifie qu'il rend exactement les lignes
  comptées.
- `limit` (1 000 au plus, et par défaut) et `offset` : une page de groupes ; `length` les compte tous.
- Droits : ceux d'une lecture ordinaire (filtre de lecture de l'utilisateur, garde du domaine) ; un
  utilisateur sans droit de lecture reçoit `{"length": 0, "groups": []}`.
- **`expand`** (décision n° 16 du suivi de l'audit, 2026-12-30), le `web_read_group(expand=…)`
  d'Odoo : `expand=true&expand_limit=30&expand_orderby=name desc&expand_fields=id,name,…` — chaque
  groupe de la page porte aussi ses **premières lignes** (`__records`), les `expand_limit` premières
  (1 000 au plus, 80 par défaut) dans l'ordre `expand_orderby` (celui de la liste, à défaut l'ordre
  du modèle ; validé comme `order=`). Elles sont lues pour **tous les groupes de la page en une seule
  requête SQL** (`read_group.py::ranked_rows_query`) : les lignes lisibles qui vérifient le domaine
  sont numérotées dans leur groupe, `ROW_NUMBER() OVER (PARTITION BY <clé du groupe> ORDER BY
  <ordre de la liste, id>)`, restreintes aux clés des groupes de la page, puis seules celles de rang
  `<= expand_limit` sont chargées (SQLite ≥ 3.25 et PostgreSQL). La clé est l'expression de
  regroupement elle-même : many2one et champ lié (sous-requête corrélée), sélection, booléen (vide =
  faux), date par période, et many2many par ses jointures (une ligne de deux groupes est numérotée
  dans chacun). Les lignes sont celles de la route de liste : mêmes droits (filtre de lecture dans la
  requête numérotée), même projection (`expand_fields`, validé comme `?fields=` contre la ligne de
  liste ; sans projection, lignes passées par le schéma de la ligne), mêmes `relation_names`, mêmes
  champs calculés par lot et collections chargées en lot (`serialize_records`,
  `serialization_loader_options`). Un seul regroupement à la fois (`lazy`, ou un seul champ ; sinon
  400) : les sous-groupes se lisent au dépliage. **Garde-fou** : au-delà de `expand_max_groups`
  groupes dans la page (50 par défaut, `listConfig.autoExpandMaxGroups` côté interface), aucune ligne
  n'est lue et les groupes n'ont pas de `__records`. Budgets (§ 9.L) : 50 + 0 requêtes pour les cours
  regroupés par matière ou par enseignant, toutes leurs lignes complètes — le `read_group` (15) et une
  page de liste (48), sans pente quel que soit le nombre de groupes.

**4. Champs calculés : une expression SQL, ou aucune capacité.** Le serveur ne trie, ne filtre et ne
regroupe que ce qu'il peut écrire en SQL. Comme pour un champ calculé non stocké d'Odoo, un champ
calculé **sans expression SQL** est publié **ni triable, ni filtrable, ni regroupable**
(`_publish_capabilities(…, sql=False)` ; un `info` du modèle ne peut pas le rendre capable) : une
colonne qui ne se trie pas au serveur ne se présente pas comme triable. Seule exception, un champ qui
déclare une **méthode de recherche** (point 6) : filtrable, et seulement filtrable. **Jamais de calcul écrit deux
fois** (décision du 2026-12-30) : pas d'expression SQL écrite à côté d'une propriété Python qui
calcule la même chose ; un champ calculé obtient ses capacités par une `hybrid_property` (un seul
calcul, valable sur les deux) ou en étant **stocké** (point 5). `field_sql_expression(modèle, champ)`
dit si un champ a une expression :
- une **colonne** : elle-même ;
- un **champ lié** (`related_field`) : la valeur de la cible en **sous-requête scalaire corrélée**
  sur la relation, critères de la jointure compris (la ligne de contraintes d'un enseignant se
  rejoint sur son type et son identifiant), sa valeur par défaut sans cible ; une chaîne de champs
  liés (`School.academie_id` → ville → département) s'emboîte. La cible est lue sur un alias de sa
  table, hors règles de lecture, comme le champ lié lui-même (D11, § 18.M) ; une relation sur le
  modèle lui-même ou vers une propriété Python n'a pas d'expression ;
- un champ calculé **stocké** (`@exposed(store=True)`, point 5) : c'est une colonne ;
- une **`hybrid_property`** : son expression (`@x.expression`), ou à défaut **son corps lu sur la
  classe** — le même calcul en Python et en SQL. C'est la forme de l'arithmétique sur les colonnes de
  la ligne : `total_weekly_duration_minutes` des services et des gabarits MEF (somme des trois durées,
  `timetable_preparation/models/mef.py::total_weekly_duration`), `end_minutes_after_midnight` des
  services de demi-pension (début + durée). `zero_if_null(x)` (`models/base.py`) y rend une valeur
  vide nulle : `coalesce(x, 0)` sur une expression, `x or 0` sur une valeur. Un corps qui ne produit
  pas d'expression SQL sur la classe (il lit une session, une relation) n'en a pas : le champ reste
  sans capacité, sans erreur. L'ancien `@exposed(sql=lambda cls: …)`, qui obligeait à écrire le
  calcul une seconde fois en SQL, est **retiré** (ses deux usages sont devenus des `hybrid_property`) ;
- `display_name` d'un modèle qui garde le nom générique (`CRUDMixin.display_name`) et a une colonne
  `name` : cette colonne. Un nom redéfini en Python n'est ni triable ni regroupable ; il reste
  **filtrable** (par `ilike`, recherche par nom) si le modèle a des colonnes de nom.

Un test parcourt **tous les modèles** de l'instance et exécute, pour chaque champ, le tri s'il est
publié triable, un filtre `!= false` s'il est publié filtrable, un `read_group` s'il est publié
regroupable et l'agrégat s'il est déclaré (`test_every_published_capability_works_on_the_server`) :
une capacité publiée est une capacité réelle du serveur. Le fichier passe sous SQLite et sous
PostgreSQL (`SKOLASTIX_TEST_DB_BACKEND=postgres`).

**Inventaire des champs calculés** (relevé le 2026-12-30 sur tous les modèles de l'instance, mis à
jour le même jour avec les champs stockés ; « en liste » : colonne déclarée par un écran, affichée par
défaut ou masquée ; toute autre colonne reste proposée par le sélecteur de colonnes) :

| Modèle | Champ(s) | En liste | Décision |
|---|---|---|---|
| `teachers` (18), `divisions` (14) | contraintes horaires recopiées (`max_hours_per_day`…, `HasResourceConstraint`) | — | champ lié : expression SQL automatique |
| `services` | `division_id`, `reduced_group_student_count` | par défaut | champ lié : expression SQL automatique |
| `services`, `class_parts`, `mef_services`, `ref_cities`, `schools`, `service_repartitions` | `mef_id`, `ref_grade_id`, `alignment_color`, `division_id`, `academie_id`, `mef_service_id` | — | champ lié : expression SQL automatique |
| `services`, `mef_services` | `total_weekly_duration_minutes` | par défaut (services) | `hybrid_property` : somme des trois durées de la ligne ; agrégat `sum` (tableau croisé des services) |
| `half_board_services` | `end_minutes_after_midnight` | — | `hybrid_property` : début + durée |
| 44 modèles au nom générique | `display_name` | — | la colonne `name` |
| 49 modèles au nom redéfini (`teachers`, `students`, `courses`…) | `display_name` | — | ni triable ni regroupable ; filtrable par nom (`ilike`) pour 14 d'entre eux |
| `divisions` | `total_forecast_student_count`, `total_computed_student_count` | masquées | **stockés** : liens MEF–classe (prévision), élèves (effectif) ; « Classes sans élève » = effectif nul |
| `mef_divisions` | `computed_student_count` | — | **stocké** : élèves de la classe dans ce MEF |
| `teachers` | 9 durées (`discipline_duration_minutes`, `hsa_duration_minutes`…) | — | **stockées** : lignes de volumes horaires, cours (durée, alternance, périodes et leurs dates, enfants, pondération) ; totaux de toutes les disciplines (la part d'une discipline : `Teacher.durations_for_discipline`) |
| `courses` | `unassigned_classroom_count` | — | **stocké** : salles demandées et groupes de salles |
| `half_board_services` | `is_conform` | — | **stocké** : colonnes du service, et toute écriture des réglages de la grille (`GridDaySettings`) ou d'un paramètre système (`depends_models`) |
| `subject_to_subject_constraints` | `summary` | par défaut | aucune capacité : texte traduit, composé en Python |
| `student_course_adjustments` | `effective_begin_date`, `effective_end_date`, `state` | masquées | aucune capacité : lisent le projet d'accompagnement ; `state` dépend du jour |
| `student_accompaniment_projects` | `unaccompanied_course_count` | — | **méthode de recherche** (point 6) : filtrable seulement ; non stockable (dépend du **jour** : accompagnants actifs, aménagements en cours, et de tout l'emploi du temps de l'élève) ; calculé par lot |
| `student_accompaniment_projects` | heures de cours et accompagnées, `below_notification` | — | aucune capacité, non stockables (mêmes raisons) ; calculés par lot avec le précédent |
| `alternations`, `courses`, `subjects` | `week_calendar_ids`, `course_constraint_ids`, `student_ids`, `student_previews`, `subject_constraint_ids` | masquée (alternances) | aucune capacité : listes calculées |
| `courses` | `weighted_duration_minutes`, `weekly_average_duration_minutes`, `composition_mode`, `composition_mapping`, `has_heterogeneous_weighting`, `is_exported_to_sts` | — | aucune capacité : calcul Python sur les relations et les réglages |
| autres | `classroom_is_group`, `is_synced_with_mef_service`, `unaccompanied_courses`, `criterion_city_id`, 4 champs des créneaux, `week_calendars.end_date` | — | aucune capacité : calcul Python (réglages, calendrier, relations) |

Les ressources virtuelles (`TransientModel`) gardent leurs capacités : leurs lignes sont calculées en
Python, elles restent une autre source de données pour la liste (SEP-5 : comme les lignes d'un
assistant).

**Ce que voit l'utilisateur.** Le navigateur lit ces capacités telles quelles (§ 15.X) : une
colonne calculée sans expression SQL (résumé d'une règle entre matières, heures accompagnées d'un
projet…) ne se trie pas au clic et ne se propose ni dans le filtre personnalisé ni dans le
regroupement. Les effectifs des classes et les heures des enseignants, qui ne se triaient plus depuis
l'entrée 18 du suivi de l'audit, se trient, se filtrent et se regroupent de nouveau depuis qu'ils sont
stockés ; les cours sans accompagnant d'un projet se proposent au filtre (méthode de recherche,
point 6), pas au tri ni au regroupement.

**5. Champs calculés stockés : `@exposed(store=True)`, le `store=True` d'Odoo** (`core/models/stored.py`,
décision du 2026-12-30, n° 5 du suivi de l'audit). Un champ qui lit d'autres lignes (effectifs d'une
classe, heures d'un enseignant) n'a pas d'expression SQL simple, et l'écrire une seconde fois en SQL est
exclu. Sa valeur est donc **stockée** dans une colonne et tenue à jour par l'ORM ; le calcul reste
celui de la propriété Python :

```python
@exposed(store=True, depends=("mef_links.forecast_student_count",))
@property
def total_forecast_student_count(self) -> int:
    return sum(link.forecast_student_count or 0 for link in self.mef_links)
```

- **Déclaration.** À la création de la classe (`Base.__init_subclass__`) ou à l'application d'une
  extension (`apply_extension`, pour un champ ajouté par un module), la propriété devient une
  **colonne du même nom**, du type de son annotation de retour (`int`, `float`, `bool` — autre chose
  est refusé), non nulle avec une valeur par défaut en base (0, faux) — la règle 1 des extensions est
  donc tenue —, en lecture seule (`readOnly`), jamais recopiée (`copy: False`). Comme une colonne,
  elle se trie, se filtre, se regroupe et s'agrège (`sum` par défaut pour un nombre), et le schéma la
  publie avec son type et non nulle (le contrat typé du § 5.J aussi). Elle n'est **jamais une
  entrée** : absente des schémas de création et de modification (comme les champs d'audit), ignorée
  par `create`/`update`/`clean_payload` et par les commandes d'une liste intégrée
  (`_is_read_only_computed`), non importable (`data_exchange/fields.py`), seulement exportée.
- **Dépendances.** `depends` : des chemins pointés de **relations**, terminés au besoin par une
  **colonne** (`courses.duration_minutes`, `classroom_requirements.classroom.children_classrooms`, ou
  une colonne de la ligne : `start_minutes_after_midnight`) — un chemin qui désigne autre chose
  (propriété, champ stocké d'un autre modèle) est refusé à la résolution, que vérifie un test.
  `depends_models` : des modèles dont **toute** écriture recalcule **tous** les enregistrements, pour
  une dépendance qui n'est pas un chemin (`HalfBoardService.is_conform` : `GridDaySettings`,
  `SystemSetting` ; quelques lignes). Un champ calculé par une méthode `batch=` (§ 5.H) l'emploie pour
  son recalcul, en une requête pour tous les enregistrements ; ses chemins servent alors aux seuls
  déclencheurs, ils ne sont pas préchargés.
- **Déclencheurs.** Les chemins sont résolus une fois en « déclencheurs » : pour chaque modèle et
  chaque maillon, les attributs dont le changement compte — la clé étrangère ou la relation inverse
  qui fait entrer une ligne dans le maillon ou l'en sortir, la relation ou la colonne suivante.
  Trois écouteurs de la session : `before_flush` relève, **dans l'état d'avant l'écriture**, les
  enregistrements concernés par une ligne supprimée ou qui change de liens (l'ancienne classe d'un
  élève) ; `after_flush`, **dans l'état d'après**, ceux d'une ligne créée ou modifiée (sa nouvelle
  classe ; un enregistrement créé est toujours calculé) ; `after_flush_postexec` recalcule. Le premier
  maillon d'un one2many se lit sur la clé étrangère de la ligne (ancienne et nouvelle valeur), sans
  requête ; les suivants, en une requête par maillon (`relation.any(…)`), sur la connexion. Une ligne
  qui ne change que la colonne au bout du chemin n'est relevée qu'après l'écriture (ses liens n'ont
  pas changé).
- **Recalcul, en lot, dans la même transaction.** Les enregistrements relevés sont relus en une
  requête (`populate_existing`), leurs relations chargées en lot (`selectinload` des chemins), les
  champs calculés dans l'ordre de leur déclaration — un champ peut lire un champ stocké du même modèle
  déclaré avant lui (`hsa_duration_minutes` additionne les huit autres) —, et les valeurs qui
  changent sont écrites par **une seule** requête `UPDATE` à plusieurs jeux de paramètres. Elles sont
  posées aussi sur les objets déjà chargés (`set_committed_value`) : la réponse d'une écriture montre
  la valeur recalculée. Tout est dans la transaction de l'écriture : un retour arrière annule aussi
  les valeurs.
- **Droits : calculé sans les règles de lecture**, comme Odoo calcule un champ stocké — sinon la
  valeur dépendrait de qui a écrit en dernier. Les relevés passent par la connexion ; le calcul, par la
  session elle-même pour un utilisateur sans restriction (suspendu le temps du calcul, comme `sudo`) ou
  sans utilisateur, par la seconde session du mode système pour un utilisateur restreint (§ 18.M).
  **Conséquence à surveiller** : un champ stocké est lisible par quiconque lit le modèle ; il ne doit
  donc rien contenir qu'un lecteur du modèle n'ait le droit de voir. Les champs stockés d'aujourd'hui
  sont des nombres d'élèves, des sommes de durées, un nombre de salles et un booléen : aucun nom ni
  aucune donnée d'une ligne illisible n'en sort. (Avant, les effectifs étaient comptés avec les règles
  du lecteur : un compte restreint aux élèves d'une classe voyait des effectifs partiels.)
- **Ce qui échappe à l'ORM** : SQL brut (données de démonstration, `hooks.py`, migrations), cascade
  faite par la base seule, restauration d'un fichier. Rien ne le voit ; `recompute_stored_fields(db,
  modèles)` recalcule tout (en mode système, sans valider) — appelé à la fin de `init_demo.py`, par les
  migrations qui créent un champ stocké, et par la commande
  `python -m backend.app.core.modules recompute --db <base>` (ou `--all`). Les écritures de
  l'application passent toutes par `create`/`update`/`delete` (une écriture directe d'un objet est
  refusée), et les suppressions en cascade de `CRUDMixin.delete` aussi.
- **Bases existantes.** Les ajouts automatiques du schéma (§ 28.C) créent la colonne à sa valeur par
  défaut ; une migration `post_` du module, écrite avant la montée de version, la remplit
  (`recompute_stored_fields`) : `base_school` 1.14.0, `timetable_base` 1.13.0, `timetable_preparation`
  1.2.0.
- **Lien stocké** (2026-12-31), le `Many2one(compute=…, store=True)` d'Odoo : annoté `-> Optional[int]`
  avec `info={"resource": "<table cible>"}`, il devient une clé étrangère facultative vers
  `<table cible>.id` (`ON DELETE SET NULL`, indexée), vide par défaut — une valeur vide reste vide au
  recalcul, au lieu de 0. Sans ressource, la déclaration est refusée. Exemple : `Division.ref_grade_id`,
  le niveau commun des MEF d'une classe. Une mise à niveau crée la colonne vide ; le script `post_` du
  module la remplit (`recompute_stored_fields`).
- **Limites assumées.** Un champ stocké ne dépend pas d'un champ stocké d'un **autre** modèle (refusé :
  le recalcul ne chaîne pas les modèles). Une dépendance au **jour** ne se déclare pas : un tel champ
  ne peut pas être stocké. Les valeurs suivent les écritures de l'ORM de la même transaction ; une
  lecture dans une autre transaction voit la dernière valeur validée.
- **Pourquoi pas une bibliothèque** (comparaison du 2026-12-30). SQLAlchemy n'a pas d'équivalent du
  `store=True` + `depends` d'Odoo : il fournit `hybrid_property` (même ligne, utilisé ci-dessus),
  `Computed` (colonne générée par la base, même ligne), `column_property` (calcul écrit en SQL) et les
  évènements de session sur lesquels `stored.py` repose. **sqlalchemy-utils** (0.43, maintenu) propose
  deux outils voisins, écartés d'après leur documentation et leur source :
  - `@observes('chemin')` : calcul Python appelé en `before_flush` **une fois par enregistrement
    racine**, relations chargées à la demande objet par objet (aucun lot : N+1 sur une liste), sur la
    collection liée **entière** ; ne suit que des relations (pas d'écriture d'un réglage, pas de
    `depends_models`) ; recalcul de l'**ancien** parent d'une ligne déplacée non garanti ; aucun
    mode système ;
  - `@aggregated` : agrégat écrit **en SQL** (`func.count`, `func.sum`), une requête `UPDATE` par champ
    et par écriture, mais l'ancien parent d'une ligne déplacée n'est pas recalculé (la condition ne lit
    que la clé étrangère actuelle), et il ne couvre que des agrégats.
  Les besoins du projet (calcul Python en lot, états avant et après l'écriture, dépendance aux
  réglages, calcul hors règles de lecture, recalcul complet après du SQL brut) ne sont couverts par
  aucun des deux : d'où `stored.py`.

**Champs stockés aujourd'hui** : les effectifs des classes (`divisions.total_forecast_student_count`,
`total_computed_student_count`) et des liens MEF–classe (`mef_divisions.computed_student_count`), les
neuf durées des enseignants (totaux de toutes leurs disciplines : la synthèse TRMD et l'affectation
automatique lisent la part d'une discipline par `Teacher.durations_for_discipline(discipline_id)` — le
contexte ambiant `db.filter_discipline_id` du § 15.V, qui changeait la valeur d'une propriété selon
l'appelant, est retiré : une valeur stockée ne dépend pas de qui la lit), les salles à attribuer d'un
cours (`courses.unassigned_classroom_count`) et la conformité d'un service de demi-pension à la grille
(`half_board_services.is_conform`). Les points à traiter du tableau de bord qui portent sur eux se
comptent au serveur (§ 28.Q) et leurs listes s'ouvrent ; « Classes sans élève » et l'étape « Élèves »
portent sur `total_computed_student_count` (`= 0`, `> 0`) : un élève rattaché à une classe a toujours
un des MEF de la classe (`Student._check_student_mef_matches_division`), l'effectif calculé compte donc
tous les élèves de la classe — un one2many (`student_ids`) n'est pas filtrable (§ 15.X).

**Non stockable : les cours sans accompagnant d'un projet d'accompagnement**
(`student_accompaniment_projects.unaccompanied_course_count`, point à traiter « Projets
d'accompagnement dont des cours n'ont aucun accompagnant »). Le calcul dépend du **jour** (accompagnants
actifs aujourd'hui, aménagements en cours) et de tout l'emploi du temps de l'élève (structure de la
classe, groupes, aménagements, personnels des cours) : aucune écriture ne signale le passage d'un jour,
et la liste des dépendances serait aussi longue que l'emploi du temps. Il déclare donc une **méthode
de recherche** (point 6, décision n° 20 du suivi de l'audit, faite le 2026-12-30) : il se filtre au
serveur, le point à traiter se compte au serveur et son lien « Ouvrir » ouvre la liste filtrée.

**Coût en écriture** (budgets du § 9.L) : un élève qui change de classe, 43 requêtes dont 8 de
recalcul (deux classes et leurs liens MEF–classe) ; la durée d'un cours, 65 dont 12 (ses enseignants :
leurs cours et leurs lignes de volumes horaires, chargés en lot) ; aucune pente. Un geste de la grille
(changer de créneau) ne touche aucune dépendance : rien n'est recalculé. Les listes ne chargent plus
ce que lisaient ces champs : `teachers` 31 → 28 requêtes, `divisions` 26 → 25, `courses` 50 → 48.

**Mesures** (copie de la base de démo, administrateur de test, à chaud) : cours filtrés par
`subject_id ilike "fran"` et triés sur le nom de la matière, 118 lignes : 12 requêtes, 10 ms ;
`read_group` des cours par matière avec somme des durées (31 groupes) : 12 requêtes, 11 ms ; par
enseignant (many2many, 85 groupes) : 12 requêtes ; des services par classe (champ lié) avec la somme
des durées : 12 requêtes. Budgets (§ 9.L) : liste filtrée et triée 22 + 0, `read_group` 15 + 0.

**Mesures de `expand`** (2026-12-30, copie de la base de démo, administrateur de test, requêtes
rejouées dans le processus après amorçage) — Cours › Liste regroupée par matière, première page de
30 groupes, lignes projetées comme l'interface (31 champs) : **avant**, `read_group`, nombre de lignes,
puis une lecture par groupe déplié d'office, **32 requêtes HTTP et 1 010 requêtes SQL** (80 lignes
par groupe, 710 lignes, 657 Ko ; 1 002 SQL à 30 lignes par groupe) ; **après**, `read_group` avec
`expand` et le nombre de lignes, **2 requêtes HTTP et 52 requêtes SQL** (30 lignes par groupe,
449 lignes, 422 Ko ; 61 SQL à 80 lignes par groupe), 91 ms de traitement contre 527 ms.

**6. Méthode de recherche : `@exposed(search=…)`, le `search=` d'Odoo** (`core/models/computed_search.py`,
décision n° 20 du suivi de l'audit, 2026-12-30). Un champ calculé qui ne peut être ni une expression
SQL (point 4) ni stocké (point 5) — il dépend du jour, ou de trop de données pour qu'une liste de
dépendances le suive — peut encore être **filtré** au serveur. Il déclare une méthode de recherche,
qui calcule **en Python** les enregistrements qui vérifient la condition ; le compilateur de domaine
remplace le terme par `id in (…)`. Le calcul reste écrit une seule fois, jamais recopié en SQL.

```python
@exposed(batch="_compute_accompaniment_hours", search="_search_unaccompanied_course_count",
         info={"label": N_("Cours sans accompagnant"), "type": "number", "readOnly": True})
@property
def unaccompanied_course_count(self) -> int:
    return batch_value(self, "unaccompanied_course_count", 0)

@classmethod
def _search_unaccompanied_course_count(cls, db, operator, value) -> list:
    return search_by_values(cls, db, "unaccompanied_course_count", operator, value)
```

- **La méthode** : méthode de **classe** `(cls, db, operator, value)`, qui rend les **identifiants**
  des enregistrements qui vérifient `[champ, operator, value]` (un itérable d'entiers ; vide : aucun),
  ou un **domaine** (une liste de termes non vide, compilée à son tour : les champs qu'il cite n'ont
  pas à être publiés, il est écrit par le développeur, mais une relation traversée reste limitée aux
  lignes que l'utilisateur lit). Elle calcule **en lot**. `search_by_values(cls, db, champ, operator,
  value)` est le corps courant : la valeur du champ pour **tous** les enregistrements lisibles (une
  requête, filtre de lecture), par sa méthode `batch=` (§ 5.H) — à défaut, sa propriété
  enregistrement par enregistrement —, puis comparée en Python par `values_matching`. Méthode
  introuvable, opérateur déclaré inconnu : refusés au démarrage (le schéma les lit).
- **Sémantique** : `values_matching` compare comme le compilateur SQL (`_scalar_clause`) et
  l'évaluateur du navigateur (`utils/domain.ts`) : `= false` désigne une valeur vide (et `False`
  d'un booléen), `!= false` une valeur renseignée (0 est renseigné) ; `!=` et `not in` **retiennent les
  valeurs vides** (décision n° 4 du tableau, comme Odoo) ; toute autre comparaison les écarte. La
  négation `!` d'un terme remplacé garde tout ce que la méthode n'a pas rendu, valeurs vides comprises
  (`NOT (id IN …)`), comme `!` d'Odoo ; `&` et `|` combinent le terme aux autres comme une colonne.
- **Opérateurs** : ceux que le champ déclare (`search_operators=(…)`, parmi les comparaisons, `in`,
  `not in`, `like`, `ilike`), à défaut les comparaisons `=`, `!=`, `>`, `<`, `>=`, `<=`, `in`,
  `not in`. Un autre opérateur (`ilike`, `any` sur un nombre) est refusé (400 : « L'opérateur « ilike »
  ne s'applique pas au champ … (opérateurs acceptés : …) ») **avant** tout calcul ; `in` et `not in`
  exigent une liste ; une valeur incomparable (`> "abc"` sur un nombre) est refusée (400).
- **Capacités publiées** : `filterable` vrai, `sortable` et `groupable` faux, aucun `aggregator`
  (`_publish_capabilities(…, search_method=True)`). L'interface le propose donc au filtre
  personnalisé, pas au tri ni au regroupement, et le tableau de bord compte au serveur
  (`tileData.ts::serverCanCount` lit `filterable`, § 28.Q) ; `order=` et `groupby=` le refusent (400).
  Il reste filtrable dans le `domain` d'un `read_group`. Le test des capacités
  (`test_every_published_capability_works_on_the_server`) filtre `!= false` par la garde de la liste,
  comme le serveur, et vérifie que ce cas est couvert.
- **Droits : la méthode lit avec les droits de l'utilisateur.** Elle est appelée dans sa session
  (règles de lecture de l'ORM, § 18.M) : elle ne voit que ce qu'il lit, et la valeur comparée est
  **celle que la colonne lui affiche** — la propriété est calculée dans la même session. Le terme est
  de plus combiné, comme tout le domaine, au filtre de lecture de la requête de la liste : un
  identifiant illisible ne sort jamais, ni par la négation. Le mode système (calculer pour tous puis
  filtrer les identifiants) est écarté : un compte restreint verrait un projet retenu par `> 0`
  afficher 0 (vérifié par un test, qui échoue si la méthode passe en mode système). Une règle de
  lecture qui refuse pendant le calcul en lot fait retomber chaque enregistrement sur sa propriété,
  valeur vide pour celui qui refuse (comme une page de liste, § 5.H).
- **Où** : dans un domaine de **recherche** écrit par l'utilisateur — liste (`?domain=`), `read_group`,
  comptage d'une tuile —, par la garde `search.ListDomainGuard`, qui porte la session. Les domaines
  compilés sans session (droits `ir.model.access`, `domain` d'un many2one dans `name_search`)
  le refusent comme avant (« calculé : il ne se filtre pas côté serveur »).
- **Coût** : un calcul complet du champ à chaque filtre qui le cite, sans cache (la valeur dépend du
  jour et de tout ce qu'elle lit) ; d'où l'exigence du lot.

**Champs à méthode de recherche aujourd'hui** : `student_accompaniment_projects.unaccompanied_course_count`
(point à traiter « Projets d'accompagnement dont des cours n'ont aucun accompagnant », domaine
`[["unaccompanied_course_count", ">", 0]]`, `timetable_base/ui.json`). Ses heures de cours et
accompagnées et `below_notification` n'en déclarent pas (aucun écran ne les filtre).

**Mesures** (copie de la base de démo, 3 projets dont un avec un accompagnant actif et 23 cours sans
accompagnant, administrateur de test, à chaud) : lien « Ouvrir » (`> 0`, page de 80) **200**, 1 projet,
54 requêtes, 28 ms ; comptage de la tuile (`fields=id&limit=1`) **200**, `total` 1, 35 requêtes,
19 ms — avant, **400** « ne se filtre pas côté serveur » pour les deux ; `= 0` → les 2 autres, `!` de
`> 0` → les mêmes, `!= false` → les 3. La recherche seule : 58 requêtes avant le calcul en lot de
l'emploi du temps (cours de la structure lus un à un : périodes et créneau de chacun), 16 après, quel
que soit le nombre de projets. La liste des 3 projets avec toutes ses colonnes : 322 → 40 requêtes.
Budget (§ 9.L) : 29 + 0.

### J. Contrat typé de l'API : types TypeScript générés (`core/api/contract.py`, 2026-12-30)

Audit d'architecture SEP-3 (points 1 et 2 ; le point 3, bandeau de nouvelle version, est au § 32.D).
Les types de l'interface qui décrivent une réponse ou un corps de requête ne s'écrivent plus à la
main : ils sont **générés depuis le schéma OpenAPI** de l'application par `openapi-typescript`
(dépendance de développement, version épinglée). La dérive mesurée par l'audit (`Teacher.name`,
déclaré au front, absent du serveur ; `Group.school_id` de même) ne peut plus se reproduire.

**Le contrat, pas tout le schéma.** `/api/openapi.json` pèse 3 Mo (1 516 routes, dont 1 470 routes
génériques par ressource). `contract.py::build_contract` en tire un document OpenAPI réduit,
`frontend/src/types/api.contract.json` (92 ko) :

- **les routes spécifiques** (tout ce qui n'est pas `/api/generic/…`) : paramètres, corps et
  réponses en succès ;
- **les modèles « cœur »** (`TYPED_RESOURCES`) : le schéma de lecture `<ressource>_ReadPayload` des
  ressources que l'interface manipule dans son propre code (enseignants, salles, classes, créneaux,
  cours…, ceux de `modules/timetable_base/types.ts`). En ajouter une quand le front a besoin de son
  type ;
- **les corps communs des routes génériques** (`SHARED_SCHEMAS`) : `CallPayload`,
  `BulkDeletePayload`, `CopyPayload`, `ExportPayload`, `OnchangePayload`, `DefaultsPayload`.

En sont retirés les textes des routes, les titres (libellés d'interface, qui changent sans changer le
contrat), les valeurs par défaut (avec `defaultNonNullable`, une clé à défaut deviendrait
obligatoire dans un corps), les réponses d'erreur (toujours l'enveloppe du § 18.J, lue par
`ApiError`) et les clés propres à l'interface (`filterable`, `resource`, `ui_type`…). Trois
précisions, sur les seuls schémas de lecture des ressources typées :

- une colonne qui refuse `null` (`nullable: false`, publié par `generic.py`) est **obligatoire et
  non nulle** : le schéma la dit facultative parce qu'une création peut l'omettre (valeur par
  défaut), une lecture complète la fournit toujours ;
- une relation possédée se lit en **identifiants** (les commandes `{id?, …}` du § 15.J ne servent
  qu'à l'écriture).

**Type des champs calculés** (décision du 2026-12-30). Le schéma *vivant* lui-même publie chaque
champ calculé avec le type de l'annotation de retour de sa méthode (`def display_name(self) -> str`,
`-> int`, `-> bool`, `-> list[dict]`), comme un champ d'Odoo déclare le sien :
`generic.computed_return_type`. Le contrat le reprend tel quel. Sans annotation, avec une annotation
illisible ou un type sans forme JSON, le champ reste sans type (`Any`). Un champ calculé **stocké**
(§ 5.I, point 5) est une colonne du type de son annotation : il est publié comme une colonne, non nul,
donc obligatoire et non nul dans le contrat (`number` et non `number | null` côté TypeScript). Deux
conséquences :

- **le rendu** : l'interface en tire le type du champ (`interfaceTypeOf`) — un nombre s'aligne à
  droite et se filtre par comparaison, un booléen devient une case à cocher. Un widget déclaré
  (`info={"widget": …}` ou `ui.json`) garde la priorité sur l'éditeur (§ 15.AW) ;
- **la validation** : ce schéma est aussi le `response_model` des lectures. L'annotation doit donc
  dire vrai : une méthode `-> int` qui renverrait `3.5` ferait échouer la lecture. Annoter large
  (`-> float`, `-> Optional[…]`) plutôt que faux.

**Génération et vérification.** `npm run api:types` (`frontend/scripts/api-types.mjs`) fait écrire
au serveur le contrat et le schéma des écrans (§ 28.R), puis en génère `src/types/api.generated.ts`
et `src/types/ui.generated.ts` (`src/types/codegen.ts`, options : un type exporté par schéma sous
son nom, `defaultNonNullable: false`). Les quatre fichiers sont commités. Leur fraîcheur est vérifiée
en deux moitiés, sans outil de plus en CI : `backend/tests/test_api_contract.py` compare le contrat
commité à celui que tire le code (ignoré si l'instance ne charge pas tous les modules du contrat :
passe « sans module » du § 28.D, `x-skolastix-modules`), `src/types/codegen.test.ts` (Vitest)
régénère les types depuis les deux JSON commités et les compare aux fichiers.

**Régénération au commit** (décision du 2026-12-31). Les quatre fichiers ne se régénèrent plus à la
main : le crochet avant commit du dépôt (`tools/git-hooks/pre-commit`, qui appelle
`regenerate_api_types.py`) le fait dès que l'index touche ce dont ils dépendent (`backend/app/` hors
tests, `backend/requirements*`, `frontend/src/types/`, `api-types.mjs`, `package-lock.json`,
`instance.example.yaml`) et ajoute au commit ceux qui ont changé. Il travaille sur **l'index**, pas
sur les fichiers du disque : plusieurs sessions partagent le dépôt avec des modifications non
commitées, et le contrat doit décrire le code commité. Les fichiers indexés de `backend/` et
`frontend/` sont extraits dans un dossier temporaire (`git checkout-index`), avec des liens vers
l'environnement Python du backend et les modules npm du frontend, une base SQLite neuve
(`init_db`) et la configuration
locale réduite aux modules d'`instance.example.yaml` (ceux de la passe « complet » de la CI) ; `npm
run api:types` y tourne tel quel, en une dizaine de secondes. Sur le disque, un fichier régénéré
n'est remplacé que s'il n'avait pas de modification non indexée (sinon un avertissement, rien
d'écrasé). Une génération qui échoue (code indexé qui ne s'importe pas) arrête le commit ; passer
outre une fois : `SKOLASTIX_SKIP_API_TYPES=1 git commit …`. Le crochet est branché par `install.sh
--dev` (`git config core.hooksPath tools/git-hooks`), et ignoré, avec un message, sans `.venv` ni
`node_modules`. Les deux tests restent le filet de la CI. Le même crochet lance d'abord le cliquet
de qualité sur les fichiers indexés (§ 9.M).

**Côté interface.** `types/api.ts` nomme les types générés : `ApiSchema<'SolverResultBody'>`,
`ReadRecord<'teachers'>`, et deux précisions pour une lecture qui garantit plus que le schéma :
`Present<T, K>` (toujours là, jamais nul : les relations lues par la projection `grid`) et
`Provided<T, K>` (toujours là, `null` possible : le créneau d'un cours non placé).
`modules/timetable_base/types.ts` n'est plus que ces alias. `timetable_solver/api.ts` type ses corps
et réponses (`ClaimBody`, `LeaseBody`, `ResumeBody`, `ReleaseBody`, `SolverResultBody`,
`SolverClaimResponse`…), `services/api.ts` l'appel de méthode (`CallPayload`).

**Plus de corps en `dict` libre** (point 2). `POST /api/solver/{kind}/result` reçoit un
`SolverResultBody` (`schedule`, `id_by_index` obligatoires ; `lease_id`, `engine_version`, `step`,
`course_ids`, `soft_freeze`, `replace_rooms_with_groups`, `keep_lease`, `cancelled`) ; un champ
manquant ou mal typé est un 422 `VALIDATION_ERROR` avant toute écriture (`lease_id` reste
facultatif dans le corps : son absence garde son code, `SOLVE_LEASE_REQUIRED`). Les routes du calcul
dans le navigateur déclarent leurs réponses (`response_model` : `SolverClaimResponse`,
`SolverRenewResponse`, `SolverResumedResponse | SolverAlreadySavedResponse`,
`SolverReleaseResponse`, `SolverModeResponse`, `SolverProblemResponse`, `SolverResultResponse`) ;
le type de calcul est une énumération (`ClientSolveKind`), dont l'interface tire `SolverProblemKind`.
`simulate-change` et `apply-change` n'existent plus (SEP-4). L'appel de méthode (`CallPayload`)
prend des **valeurs JSON** (`args: List[JsonValue]`, `kwargs: Dict[str, JsonValue]`) au lieu
d'`Any` ; la signature de la méthode reste son propre contrat (un type par méthode demanderait de
publier chaque signature : non fait). `test_api_contract.py::test_no_free_dict_request_body_left`
vérifie qu'aucune route n'a plus de corps sans modèle nommé.

**Reste** : les réponses des autres routes spécifiques (`whoami`, console d'instance, assistant IA…)
n'ont pas de `response_model` — leurs types générés sont `unknown` ; les en déclarer un est le moyen
de les typer au front. Les corps de ces routes (`LocalLoginPayload`, `ChatPayload`…) sont générés mais
pas encore employés par leurs appelants.

### K. Unicité déclarative : `_unique`, l'équivalent des `_sql_constraints` d'Odoo (`core/models/unique.py`, 2026-12-30)

Audit d'architecture GEN-6 point 2. Avant, une règle d'unicité s'écrivait à la main dans un
`@constrains` : une requête qui cherche un doublon, puis une `ValueError`. Une requête de plus à chaque
écriture, et aucune protection contre deux écritures simultanées (chacune vérifie, ne voit rien,
écrit). À l'inverse, les contraintes en base existantes (`UniqueConstraint`) protégeaient, mais leur
violation donnait le message générique « Cette opération viole une contrainte d'unicité… ».

**La déclaration.** Un modèle déclare ses règles une fois, avec leur message :

```python
class MefService(Base):
    _unique = [
        ("uq_mef_services_mef_subject", ("mef_id", "subject_id"),
         N_("Un MefService existe déjà pour ce couple MEF/matière.")),
    ]
```

- **Une contrainte en base nommée.** `Base.__init_subclass__` ajoute `UniqueConstraint(*colonnes,
  name=nom)` au `__table_args__` de la classe **avant** que SQLAlchemy ne construise la table : la
  règle est connue de l'indexation automatique des clés étrangères (§ 9, BACK-3), qui ne pose pas
  d'index sur une clé étrangère placée en tête d'une règle (l'index de la règle sert aux mêmes
  lectures). C'est la base qui tient la règle, pour toute écriture (API, import, assistant, script,
  assistant IA) et contre deux écritures simultanées. **Plus aucune requête de vérification.**
- **Le message.** `CRUDMixin.create()`/`update()` lèvent, à la place de l'`IntegrityError` du moteur,
  une `UniqueViolationError` (code `UNIQUE_VIOLATION`, 400 comme les autres refus de validation ;
  `details.constraint` et `details.columns`) qui porte le message traduit de la règle. Elle hérite
  aussi de `ValueError` : un assistant ou un import qui relève les `ValueError` la relève avec son
  message. Le gestionnaire d'`IntegrityError` de l'API (§ 18.J) et l'import générique (§ 29)
  traduisent de même une violation survenue à une autre écriture (vidage de session ailleurs).
- **Reconnaître la règle violée, sous les deux moteurs.** PostgreSQL donne le nom de la contrainte
  (diagnostic de psycopg, état `23505`), sa table et sa clé (`Key (a, b)=(…)`) ; SQLite ne donne que la
  table et les colonnes (`UNIQUE constraint failed: t.a, t.b`), ou le nom pour un index sur une
  expression. Chaque règle est donc inscrite par son nom **et** par sa table et l'ensemble de ses
  colonnes ; deux règles d'une même table sur les mêmes colonnes sont refusées à la déclaration.
  Une violation d'une unicité non déclarée (colonne `unique=True`, comme un code ou l'identifiant
  externe) reçoit un message tiré du libellé de ses champs (« La valeur du champ « Code de la classe »
  est déjà utilisée par un autre enregistrement. ») ; à défaut de modèle, la description du code. Une
  autre violation (clé étrangère, `NOT NULL`, `CHECK`) garde `INTEGRITY_ERROR`.
- **NULL.** SQLite et PostgreSQL tiennent deux `NULL` pour distincts : une règle ne vaut que pour les
  lignes dont toutes les colonnes sont renseignées. L'enseignant sans date de naissance n'était déjà
  pas contrôlé ; un enseignant sans prénom, une ville sans code postal ne le sont plus (voir spec.md).
- **Limites.** Une règle porte sur des colonnes de sa propre table : une unicité calculée ou
  conditionnelle reste un `@constrains`. Une unicité « dans les deux sens » se ramène à une règle
  quand la paire est rangée avant toute écriture et que la base refuse une paire non rangée : la paire
  de sites (`SiteTravelTime`) est rangée dans l'ordre des identifiants par `_order_sites` (appelé par
  `create()` et `update()`, donc par la route générique, l'import et les listes intégrées ; une paire
  d'un seul site y est refusée avec son propre message), le CHECK `check_travel_site_order`
  (`from_site_id < to_site_id`, présent depuis la création de la table) refuse toute paire non rangée,
  et la règle `uq_site_travel_pair` refuse le doublon, saisi dans un sens ou dans l'autre. Son contrôle
  écrit à la main, longtemps gardé comme exception de l'audit, a été retiré le 2026-12-30 (décision
  n° 18 du suivi de l'audit, même message). Un module ne déclare pas de règle sur le modèle d'un autre
  (`ModelExtension` refuse `_unique`) : une contrainte en base vaut pour toute la base, alors qu'un
  module s'active base par base (§ 28.M).

**Les bases existantes** (§ 28.C, `core/modules/schema.py`). L'ajout automatique du schéma crée la
contrainte manquante sous la forme d'un **index unique du même nom** (SQLite n'ajoute pas de
contrainte à une table existante sans la recréer) : une base neuve a une contrainte de table, une base
mise à niveau un index unique, même nom, même effet. Une contrainte est présente si la base a une
contrainte ou un index unique de ce nom, ou sur les mêmes colonnes (`missing_schema` la signale sinon,
la mise à niveau se déclenche). **Avant d'en créer une seule**, toutes les tables concernées sont
examinées : si l'une a déjà des doublons, la mise à niveau est refusée (`DuplicateRowsError`) avec la
liste des lignes en double — table, colonnes, nombre et identifiants, jamais les valeurs (elles
peuvent être personnelles, et finissent dans le message d'indisponibilité de la base). La base est
restaurée ; l'administrateur corrige les doublons, puis relance `python -m backend.app.core.modules
sync`. Rien n'est supprimé d'office, sauf les doublons de lignes de contraintes horaires, retirés
depuis `timetable_base` 1.12.0 (script passé de `post_` à `pre_` pour s'exécuter avant). Les
migrations `base_school` 1.13.0 et `timetable_preparation` 1.1.0 retirent ensuite les index de clé
étrangère que les nouvelles règles rendent redondants (`drop_index_covered_by_unique`).

**Règles livrées** (25) : les 14 contraintes déjà en base, qui gardent leur nom et reçoivent un message
(filtres personnels, modèles d'export, correspondances d'import, identités de connexion, liens de
parties de classe, contraintes entre matières, salles demandées, réglages d'un jour, paire de sites,
créneaux, pondérations d'un intervenant, préférences de niveau, budgets TRMD) et l'index unique du code
de période par calendrier (§ 10.E) ; les 8 contrôles écrits à la main de l'audit (MEF et matière,
service MEF et lien MEF/classe, identité d'un enseignant, répartition d'un service, seuil d'une
spécialité, ville — les deux contrôles, celui de `base_school_french` compris) et 4 autres du même
patron (MEF et classe, vœu de spécialité, responsable d'un élève, rattachement à une partie de
classe) ; la ligne de contraintes horaires d'une ressource (GEN-6 point 3). Tests :
`backend/tests/test_unique_constraints.py` (déclaration, chaque règle reconnue sous les deux moteurs
et traduite, ORM, API, import, écritures simultanées, mise à niveau SQLite et PostgreSQL), et les
migrations dans les dossiers de tests des modules.

### L. Bornes déclarées : `min`/`max` vérifiés par le serveur à chaque écriture (`core/models/bounds.py`, 2026-12-31)

Suite de l'entrée 41 du suivi de l'audit (entrée 42). Les bornes d'un champ numérique se déclarent
**une seule fois**, dans son `info`, à côté de son libellé (`info={"label": N_("Capacité (élèves)"),
"min": 1}`). Le schéma de l'API les publiait déjà (§ 5.B, clés de l'`info` recopiées) et le champ
nombre du navigateur les appliquait (attribut `min`/`max`, `checkValidity` de la fiche) — mais le
serveur ne les vérifiait pas : une capacité de demi-pension à 0 passait par l'API, un import, une
liste intégrée ou une méthode.

- **Un seul point de contrôle, le plus bas.** `CRUDMixin.create()` et `update()` appellent
  `check_field_bounds(modèle, valeurs, enregistrement)` juste après le contrôle des droits, **avant
  toute écriture**. Tous les chemins d'écriture y passent : route générique (POST, PATCH, édition
  groupée, `place_displacing` et ses `values`, § 15.O bis), import générique (§ 29), méthodes et
  assistants qui appellent l'ORM, lignes d'une liste intégrée (one2many possédé : le `create()`/
  `update()` de l'enfant, § 5.D). Aucune liste de champs à tenir à part, aucune contrainte dans les
  schémas Pydantic.
- **Quels champs.** Une colonne (son `info`) ; un champ lié (`related_field`) : ses propres bornes,
  celles qu'affiche la fiche du modèle qui le porte (ex. `Teacher.max_hours_per_day`, au plus 12 par
  son `related_info`), **et** celles de la colonne cible, qu'il écrit ; un champ calculé `@exposed`
  écrivable (propriété avec setter) : les bornes de son `info`. Une borne peut être un nombre, un texte
  numérique (`"0.0"`) ou une fonction sans argument. Aucune borne dépendant d'une autre valeur
  (`minExpr`…) n'existe : le mécanisme n'en a pas.
- **Quelles valeurs.** Valeur vide (`None`) : pas de contrôle (le caractère obligatoire est une autre
  règle). Valeur qui n'est pas un nombre : laissée au contrôle du type (Pydantic, conversion de
  l'import). À la mise à jour, **seuls les champs écrits dont la valeur change** : une donnée
  existante hors bornes reste lisible, et n'empêche ni de modifier un autre champ de la ligne, ni de
  renvoyer la ligne entière telle quelle ; seule une nouvelle valeur du champ est contrôlée.
- **Le refus.** `FieldValidationError` (`core/errors.py`, `AppError` et `ValueError`) : code
  `VALIDATION_ERROR` (400), `details.fields: [{field, label, message}]` avec les phrases du refus de
  Pydantic (« Le champ « Capacité (élèves) » doit valoir au moins 1. », « … au plus 200. »), libellé
  traduit, une durée (`type: "duration"`, en minutes) affichée en heures (« au plus 10h »). La fiche
  place le message sous le champ et la cellule d'une liste éditable dans la cellule (§ 15.AX), comme un
  refus de Pydantic. Une ligne de liste intégrée refusée est rapportée au champ de la liste dans le
  parent (`_owned_row_errors`, comme le premier segment du `loc` de Pydantic) ; l'import générique
  donne un message par champ sur la ligne du fichier (colonne = nom du champ). Plusieurs champs hors
  bornes : tous dans le même refus.
- **Pas dans le schéma de lecture.** Les bornes ne sont jamais des contraintes `ge`/`le` des schémas
  Pydantic : le schéma de lecture valide les réponses (`response_model`), et une donnée ancienne hors
  bornes ferait échouer la lecture en 500.
- **Hors de ce mécanisme.** Les paramètres système (`declare_setting(min=, max=)`, contrôlés par
  `SystemSetting._validate_value_for_key`) ; les modèles transitoires (assistants, fiches calculées
  comme `TrmdDotation`), qui ont leur propre `update()` ou leurs méthodes `rpc_*` et écrivent, le cas
  échéant, par le `update()` d'un modèle de la base (`TrmdDotation` → `School`) ; une écriture directe
  par `setattr` hors de `create()`/`update()` (code métier, retour du calcul).
- **Pas de contrôle écrit à la main qui double une borne** (2026-12-31, entrée 43 du suivi) : les
  `@constrains` des scores d'un élève, du seuil d'une spécialité, de la priorité et du plafond d'une
  préférence de niveau et l'heure négative d'un créneau, mêmes limites que la borne sur les mêmes
  chemins, sont retirés. Reste à la main ce que la borne ne couvre pas : une règle plus stricte ou qui
  dépend d'une autre valeur (débordement et multiple de la durée standard d'un créneau), un modèle
  transitoire (dotation négative de `TrmdDotation`, paramètres des assistants), un paramètre système.

Tests : `backend/tests/test_field_bounds.py` (POST, PATCH sans rien écrire, bornes et vide acceptés,
plusieurs champs, anglais, durée en heures, lecture d'une donnée hors bornes, autre champ modifiable,
ORM, champ lié, liste intégrée, valeur non numérique, import ligne par ligne, contrôles écrits à la
main retirés et gardés).
