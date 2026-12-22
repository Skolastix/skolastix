# Plan : rendre Skolastix modulaire

> **Statut : chantier terminé, archivé le 22 décembre 2026** (plan validé le 17 décembre 2026,
> réalisé sur la branche `004-improve-modularity`) — avancement lot par lot au § 7.3. Les conclusions
> durables sont dans [architecture.md § 28](../architecture.md) et [spec.md](../spec.md) ; le point
> restant du lot 9 (textes français enregistrés en base) est suivi dans [roadmap.md](../roadmap.md).
> La règle d'isofonctionnalité stricte (ci-dessous et § 7.1) a été levée à partir de la branche 005,
> et l'outil de comparaison (`backend/tools/iso_reference.py`) retiré le 22 décembre 2026.

## 1. L'essentiel

**Objectif.** Séparer un socle technique (`core`) et des modules capables d'ajouter ou de modifier
des modèles, des écrans, des rapports, des droits, des traductions et des tests, sans toucher au
code du socle ni des autres modules.

> ### 🔒 Principe absolu : isofonctionnalité stricte
>
> **À la fin du chantier, avec tous les modules installés, l'application est STRICTEMENT identique à celle
> d'avant, sur tous les plans :** droits, menus, adresses des pages, rendu graphique des écrans (champs, ordre,
> libellés, champs obligatoires), assistants, calculs, messages, rapports, imports et exports.
>
> Ce principe prime sur tout autre choix de ce plan. Il s'applique à la fin de **chaque lot**, pas seulement
> du dernier. En cas de conflit, c'est le découpage qui s'adapte, jamais le comportement. Tout écart, même
> minime ou jugé meilleur, doit être accepté explicitement et inscrit au § 7.1.

**Recommandation.** Reprendre d'Odoo sa *façon d'écrire un module* (un dossier, un manifeste, des
extensions qui utilisent `super()`), mais pas sa *machinerie* (un registre de classes par base,
l'installation à chaud, des vues stockées en base).

| Sujet | Choix proposé |
|---|---|
| Portée d'un module | Toute l'instance : la liste des modules à charger est écrite dans `instance.yaml` (§ 5.2) |
| Extension d'un modèle | Classe `ModelExtension` fusionnée dans le modèle existant, avec `super()` |
| Schéma des bases existantes | Ajouts automatiques (tables, colonnes, index), plus des scripts d'installation et de mise à jour par module (§ 5.4) |
| Écrans | Un `ui.json` par module : des ajouts, et des modifications ciblées par JSONPath (§ 5.5) |
| Droits | Un `security.json` par module, synchronisé dans les tables existantes |
| Frontend | Dossier miroir `frontend/src/modules/<nom>/`, exigé par le manifeste du backend |
| Découpage | Sept blocs, du socle `core` à `timetable_french` (§ 6) |
| Premier module extrait | `timetable_french`, par l'export STS-web, déjà presque isolé |

**Deux points à connaître dès maintenant :**

- **Le solveur sera un module dédié** (décidé). Les règles étant compilées en Rust, un nouveau type
  de contrainte se développe dans ce module, pas dans les autres (§ 5.9).
- **Le métier central sera découpé** en `base_school`, `timetable_base` et leurs compléments (§ 6). C'est
  possible sans déplacer de données, mais c'est la partie la plus longue du chantier.

Les décisions prises sont regroupées au [§ 8](#8-décisions-prises).

## 2. Où en est le code aujourd'hui

### 2.1 Ce qui aide déjà

Skolastix s'inspire d'Odoo depuis le début, et une bonne partie du chemin est faite :

- l'API, les schémas et les routes sont **générés depuis les modèles**
  ([generic.py](../../backend/app/api/generic.py)) : un modèle ajouté est exposé sans écrire de route ;
- `create()`, `update()`, `delete()`, `@constrains`, `@onchange`, `__actions__` et les assistants
  existent déjà ([base.py](../../backend/app/models/base.py)) ;
- les écrans sont des **données** ([ui.json](../../backend/app/modules/timetable_base/ui.json)), filtrées selon les droits ;
- les rapports passent par un registre ([reports/](../../backend/app/reports/__init__.py)), et leurs
  gabarits Jinja savent déjà hériter les uns des autres ;
- le frontend a un registre de widgets
  ([registry.ts](../../frontend/src/components/widgets/registry.ts)).

### 2.2 Ce qui bloque

**Le métier central forme un bloc.** J'ai mesuré les dépendances entre les fichiers de `models/`
(clés étrangères, imports, relations) :

- avec les clés étrangères seules, aucun cycle ;
- avec les imports et les relations, **30 fichiers dépendent tous les uns des autres** : `course`,
  `group`, `division`, `teacher`, `student`, `service`, `mef`, `timeslot`, `user`, etc.

Ce bloc ne peut donc pas être découpé en déplaçant seulement des fichiers. Il le devient si certains
**attributs** changent de module : une fois 75 colonnes ajoutées par extension, plus aucune clé étrangère
ni relation ne va à contresens (inventaire au § 6.2). Les futurs lots de
la [feuille de route](../roadmap.md) ont, eux, vocation à être écrits directement en modules.

**Le socle connaît le métier.** Ces dépendances sont à l'envers et devront être retournées :

| Fichier | Ce qu'il connaît à tort |
|---|---|
| [access_control.py](../../backend/app/core/access_control.py) | `user.teacher.id`, `user.student.id`… écrits en dur |
| [user.py](../../backend/app/models/user.py) (`HasUserAccount`) | La liste des quatre modèles de personnes |
| [error_handlers.py](../../backend/app/core/error_handlers.py) | `CompositionError` |
| [init_db.py](../../backend/app/core/init_db.py) | Toutes les données initiales, les exceptions de droits |
| [system_setting.py](../../backend/app/models/system_setting.py) | L'objet est générique et **reste dans le socle**, mais son fichier contient la liste des clés métier et leurs contrôles (cours, grille, SIECLE) |
| [reports/\_\_init\_\_.py](../../backend/app/reports/__init__.py) | La liste des rapports |
| [config.py](../../backend/app/core/config.py), [time_utils.py](../../backend/app/core/time_utils.py) | Les réglages `SOLVER_*` ; le pas horaire de la grille |
| `core/sts_*.py`, `core/eleves_*.py` | Du métier rangé dans le socle |

**Aucun mécanisme ne fait évoluer une base existante.** Le schéma et les droits ne sont complets que
dans une base *neuve*. Si l'on ajoute un module à une instance qui contient déjà `college-x` :

| Ce que le module apporte | Base créée après | `college-x`, créée avant |
|---|---|---|
| Une nouvelle table | Créée | Créée seulement si l'on relance `create_all()` |
| Une colonne sur `materials` | Créée | **Absente** : `create_all()` ignore les tables déjà présentes. Toute lecture des matériels échoue |
| Les droits sur la nouvelle table | Posés pour Admin et Consultation | **Absents** : sans ligne dans `ir_model_access`, personne n'a accès, pas même Admin |

Ce n'était pas gênant tant qu'on recréait les bases à chaque changement de modèle. C'est pourquoi le
sujet a été laissé de côté ([architecture.md § 23.A](../architecture.md)), avec quelques `ALTER TABLE`
joués à la main. Avec des modules, ajouter des tables et des colonnes à une base en service devient
l'opération normale : il faut l'outiller (§ 5.4).

**Côté frontend**, [App.vue](../../frontend/src/App.vue) (2 610 lignes) choisit le composant d'un
panneau par une suite de `v-if`. Un module ne peut donc pas ajouter de type de panneau.

## 3. Comment fait Odoo, et ce qu'on en garde

Constats vérifiés dans le code et la documentation d'Odoo 18.0 (sources en [annexe B](#annexe-b--sources)).

| Mécanisme d'Odoo | Ce que ça apporte | Coût | Pour Skolastix |
|---|---|---|---|
| Dossier + `__manifest__.py` avec `depends` | Ordre de chargement clair | Faible | **Repris** |
| `_inherit` : classes empilées, `super()` | Modifier un modèle sans toucher à son code | Moyen | **Repris**, simplifié |
| Un registre de classes **par base** | Des modules différents d'une base à l'autre | Très élevé | **Écarté** (§ 4) |
| Vues XML en base, héritage par XPath | Modifier un écran, même depuis l'interface | Élevé | **Adapté** : fichier JSON par module, éléments visés par JSONPath, avec un raccourci pour les cas courants (§ 5.5) |
| Cible introuvable dans une vue = erreur | Les incompatibilités se voient tout de suite | Faible | **Repris** |
| `ir.model.data` (identifiants externes) | Savoir quel module possède quelle ligne | Moyen | **Réduit** : seules les lignes de droits et de groupes portent le nom de leur module (§ 5.6) |
| `ir.model.access` et `ir.rule` | Droits par modèle et par ligne | Moyen | **Déjà là**, fusionnés dans `IrModelAccess` |
| `i18n/*.po` par module | Outils de traduction standard | Moyen | **Repris**, pour le socle comme pour les modules |
| Dossier `migrations/<version>/` | Faire évoluer les données | Faible | **Repris** |
| Installation et désinstallation à chaud | Confort d'administration | Élevé | **Écarté** |
| Désinstaller = supprimer tables et colonnes | Base propre | Risque de perte de données | **Écarté** par défaut |
| `assets` et registres JavaScript | Composants graphiques par module | Moyen | **Adapté** : Vite repère seul les dossiers de modules à la compilation, sans liste à tenir (§ 5.10) |

**Ordre de grandeur.** Les 13 fichiers d'Odoo qui portent ces mécanismes totalisent environ
28 000 lignes. Ce volume sert surtout la souplesse « chaque base a ses modules, modifiables à
chaud ». C'est précisément ce dont Skolastix peut se passer.

## 4. Le choix structurant : un module vaut-il pour une base ou pour l'instance ?

Skolastix sert plusieurs bases avec un seul processus, et les classes SQLAlchemy sont communes à
toutes. Si un module ajoute `serial_number` à `Material`, chaque lecture de matériel demande cette
colonne, **dans toutes les bases**. Vérifié sur prototype : une base non mise à niveau répond
`no such column: materials.serial_number`.

| | A. Simple rangement | **B. Modules d'instance** | C. Registre par base (Odoo) |
|---|---|---|---|
| Principe | Déplacer les fichiers | Modules chargés au démarrage, même schéma partout | Une famille de classes par base |
| Étendre un modèle existant | Non | **Oui** | Oui |
| Modules différents selon la base | Non | Masquage seulement (voir ci-dessous) | Oui |
| Impact sur le code actuel | Déplacements | **Modéré** | Tous les `from …models import Teacher` à remplacer par un accès au registre |
| Mécanisme à écrire (estimation) | ~0 | **600 à 900 lignes**, hors tests, pour les lots 1 et 2 | Plusieurs milliers |

**Décidé : B.** Deux établissements d'une même instance auront les mêmes tables, mais pas forcément les
mêmes écrans. L'activation par base viendra **ensuite** (lot 10) :

- une colonne `active` dans `ir_modules` (§ 5.4), vraie par défaut, réglée base par base depuis la console
  d'administration, sans redémarrage ;
- un module inactif n'a plus ni menus, ni champs ajoutés aux écrans, ni droits, ni rapports, et son API
  est refusée. Ses tables et ses données restent, et il se réactive sans perte ;
- un module dont dépend un autre module actif ne peut pas être désactivé.

Deux éléments aujourd'hui uniques pour tout le serveur devront alors varier selon les modules actifs de la
base : l'arbre des écrans (§ 5.5), et le schéma des champs. Sans cela, les écrans construits à partir du
modèle montreraient encore les champs d'un module inactif.

⚠️ Limite de ce masquage : une règle ajoutée par un module à un modèle *partagé* (par exemple un
contrôle sur `Course`) resterait active dans toutes les bases. Si deux clients ont besoin de règles
incompatibles, il faudra deux instances.

## 5. La solution proposée

### 5.1 Organisation des dossiers

```text
backend/app/
  core/                     socle technique, sans aucun mot de métier
    modules/                manifeste, chargement, extension, synchronisation du schéma
    i18n/en.po              traductions du socle
    …                       API générique, droits, sessions, moteur de rapports, bases
  modules/
    base_school/            l'établissement, les personnes, les classes et les groupes
    timetable_base/         les cours, la grille, les vœux et les contraintes
    timetable_solver/       les moteurs de calcul, leurs assistants et leurs routes
    timetable_french/       export STS-web, détaillé ici en exemple
      __manifest__.py
      __init__.py           from . import models, wizards, reports
      models/               modèles et leurs extensions, et tout le code ordinaire : sts_audit.py,
        __init__.py         sts_export.py
      wizards/              assistants et leurs extensions
        __init__.py         from . import sts_import, sts_export   (sts_import étend celui de base_school_french)
      reports/              rapports : .py (données), .html et .css (mise en page)
      ui.json
      security.json
      data/                 données initiales, en .json (facultatif)
      demo/                 jeu de démonstration, en .json (facultatif)
      hooks.py              pre_install, post_install, on_startup, on_shutdown (facultatif)
      migrations/v1_1_0/    __init__.py, pre_….py, post_….py
      i18n/en.po
      tests/
    base_school_french/  timetable_preparation/  …
frontend/src/modules/
  councils/index.ts         seulement pour un module qui a ses propres composants graphiques
```

Seuls `__manifest__.py` et `__init__.py` sont obligatoires. Un module ne crée que les dossiers dont il a
besoin, et son `__init__.py` n'importe que ceux-là.

**Les noms du schéma sont réservés** : `models/`, `wizards/`, `reports/`, `ui.json`, `security.json`,
`data/`, `demo/`, `hooks.py`, `routes.py`, `migrations/`, `i18n/` et `tests/` ont un rôle et une place fixes.

**Par convention, tout le reste du code Python va dans `models/`** (décidé), même s'il ne définit aucun
modèle : calculs, lecture de fichiers, fonctions communes. Il n'y a ainsi qu'un endroit où chercher.
Le code utile à plusieurs modules va dans `core` s'il est purement technique (`xml_text.py`, lecture de
XML), ou dans le module dont ils dépendent s'il est métier (`sts_naming.py` dans `base_school_french`,
utilisé aussi par `timetable_french`). Un fichier de ressource, comme un schéma XSD, se place à côté du code
qui le lit.

**Chaque dossier qui contient du Python a son `__init__.py`** (décidé), comme dans tout paquet Python et
comme chez Odoo :

- Le chargeur importe le module, et ce sont ses `__init__.py` qui indiquent, ligne par ligne, quels modèles,
  assistants et rapports charger : rien n'est découvert automatiquement.
- Deux fichiers ne sont pas importés par l'`__init__.py`, car ils doivent l'être plus tard : le chargeur
  appelle `routes.py` une fois tous les modèles prêts, et `hooks.py` au moment voulu.
- Un sous-ensemble facultatif n'est simplement pas importé par l'`__init__.py` de son dossier parent. Ainsi,
  `models/timefold_engine/`, dans `timetable_solver`, n'est chargé que si le moteur Timefold est choisi.
- `migrations/` suit la même règle. Un nom de paquet ne peut ni commencer par un chiffre ni contenir de
  point : la version 1.1.0 s'écrit donc `v1_1_0`. Ces `__init__.py` restent vides, car un script de
  migration ne doit pas être importé au démarrage : le chargeur n'importe que ceux à jouer, puis appelle
  leur fonction `migrate(db, installed_version)`.

Un fichier oublié dans un `__init__.py` serait ignoré sans erreur. Un test vérifiera donc que tout fichier
qui définit un modèle, une extension, un assistant ou un rapport est bien importé.

Pour un dépôt tiers, `instance.yaml` pourra indiquer des dossiers supplémentaires.

⚠️ **Un module est du code exécuté avec tous les droits du serveur.** L'installation reste donc un
geste d'administrateur système, sur le disque : jamais d'envoi de module depuis la console web.

### 5.2 Le manifeste et la liste des modules

```python
{
    "name": "timetable_french",
    "label": "Export STS-web",
    "version": "1.0.0",
    "depends": ["timetable_preparation", "base_school_french"],   # modules backend
    "frontend_depends": [],              # dossiers attendus dans frontend/src/modules/ (ici, aucun)
    "python_depends": ["xmlschema"],     # vérifiés au démarrage, jamais installés automatiquement
    "extracted_from": { "module": "timetable_base", "version": "1.1.0" },   # voir § 5.4
}
```

C'est un dictionnaire littéral lu par `ast.literal_eval`, comme chez Odoo : il est lisible sans
exécuter le module.

**Quels modules sont chargés ?** Le manifeste dit ce qu'un module *est* ; `instance.yaml`, le fichier
de configuration du serveur, dit lesquels cette installation *utilise* :

```yaml
modules:
  - base_school
  - base_school_french
  - timetable_base
  - timetable_solver
  - timetable_preparation
  - timetable_french
```

- Cette liste vaut pour toutes les bases servies par l'instance.
- Elle est lue **une seule fois, au démarrage**. Après une modification, il suffit de redémarrer le
  serveur : les bases sont mises à niveau automatiquement (§ 5.4).
- **Seuls les modules listés sont chargés**, avec ceux dont ils dépendent. Un module présent sur le
  disque mais absent de la liste est ignoré.
- **Par défaut, la liste contient tous les modules existants** (décidé), dans `instance.example.yaml`
  comme dans l'`instance.yaml` créé à l'installation, sous Linux et sous Windows. On retire ensuite ceux
  dont on ne veut pas. Un test vérifie que le fichier d'exemple n'en oublie aucun.
- Si la ligne manque, le serveur refuse de démarrer et affiche la ligne à ajouter.

**Installations existantes.** Leur `instance.yaml` n'est jamais réécrit aujourd'hui. La première mise à
jour y ajoutera la ligne avec tous les modules, pour que personne ne perde une fonction. Ensuite, la
liste appartient à l'administrateur : si une version apporte un module réellement nouveau, la mise à jour le
signale sans l'ajouter.

Un module **extrait** d'un module déjà listé (`extracted_from`) fait exception : la mise à jour qui apporte
l'extraction l'ajoute à la liste, une seule fois. Sans cela, l'import SIECLE disparaîtrait le jour où il
passerait dans `base_school_french`.

Odoo fait l'inverse : la liste est enregistrée dans chaque base et modifiable depuis l'interface.
C'est plus souple, mais c'est ce qui l'oblige à gérer un registre de classes par base (§ 4).

Le chargement suit toujours le même ordre : lire les manifestes, trier selon `depends`, importer les
modèles, appliquer les extensions, contrôler, puis assembler écrans, droits et rapports, et enfin
générer les routes. Une dépendance absente, un cycle ou une cible introuvable **empêche le
démarrage**, avec un message qui nomme le module. C'est déjà l'esprit de `route_guard.py`.

Cette fonction unique remplacera la découverte automatique actuelle (`pkgutil`), dans `generic.py` et
`init_db.py`.

### 5.3 Étendre un modèle

```python
from backend.app.modules.timetable_base.models.material import Material

class MaterialSerial(ModelExtension):
    __extends__ = Material

    serial_number = mapped_column(String(50), nullable=True, index=True, info={"label": "N° de série"})

    @constrains("serial_number")
    def _check_serial(self, db): ...

    def update(self, db, vals, **kwargs):
        # avant…
        return super().update(db, vals, **kwargs)
```

La classe `Material` **reste le même objet Python** : tous les imports existants continuent de
fonctionner et voient l'extension. C'est ce qui évite de réécrire le code actuel.

**Trois façons de faire ont été comparées :**

| Variante | Avantage | Inconvénient |
|---|---|---|
| **Couches et `super()`** (recommandée) | Même écriture que dans tout le projet et chez Odoo ; plusieurs modules s'empilent naturellement | Manipule `__bases__` et la cellule `__class__`, donc des détails de CPython |
| Enveloppe explicite `original(...)` | Mécanisme très simple | Écriture inhabituelle ; cas séparés pour les méthodes de classe |
| Table annexe 1-1 et `related_field` | Aucune modification des tables existantes | Champs non filtrables en SQL, pas de surcharge de méthode |

**Ce que les prototypes ont montré** (jetables, SQLite en mémoire, hors du dépôt) :

- 35 lignes suffisent pour les champs, relations, contraintes, champs calculés, boutons d'action et
  `super()`, avec deux modules empilés sur le même modèle ;
- l'API générique expose le tout sans modification : schéma, création, modification, erreurs 400,
  lignes filles, suppression en cascade ;
- **test de robustesse :** les 87 modèles découpés en couches, avec deux extensions chacun. Toute la
  suite backend passe (**1 133 tests**), avec 31 342 appels passés par une extension.

**Règles imposées aux modules**, contrôlées au chargement :

1. Une colonne ajoutée à une table existante est **nullable ou dotée d'un `server_default`**. Sinon,
   désactiver le module empêcherait toute création dans cette table.
2. Une méthode surchargée relaie `**kwargs`. Un premier essai sans cette règle a fait échouer
   7 tests, car `Course.delete()` ou `SystemSetting.create()` acceptent des options internes.
3. Deux modules ne peuvent pas ajouter le même champ au même modèle.
4. Un champ ajouté indique **sa place** parmi les champs existants : `info={"after": "code"}`. Sans cela, il
   irait en fin d'écran (§ 7.1).
5. Un module ne retire ni ne redéfinit une colonne d'un autre module. Pour changer un libellé ou rendre un
   champ obligatoire, il agit sur l'écran (§ 5.5) ou ajoute une règle `@constrains`.

**Deux cas particuliers :**

*Les assistants* (`TransientModel`), par exemple « Importer STS-web ». Ce sont des fenêtres guidées en
plusieurs étapes : elles recueillent des choix et lancent un traitement, sans table ni colonne en base.

- Ils ont leur propre dossier, `wizards/`, comme chez Odoo. Le préfixe des fichiers devient inutile :
  `models/wizard_sts_import.py` devient `wizards/sts_import.py`. Le nom de la ressource
  (`wizard_sts_imports`), cité dans les écrans et les droits, ne change pas.
- Deux `TransientModel` ne sont pas des assistants, mais des listes calculées : `TrmdLine` et
  `CompositionModeOption`. Ils restent dans `models/`.
- Un module étend un assistant comme un modèle, avec `ModelExtension` et `super()`. **Vérifié** : les
  13 assistants et ces 2 listes, avec deux extensions chacun, passent les 925 tests hors solveur.
- Pour ajouter un champ *dans une étape*, on cible l'étape par son `id`, comme pour un écran (§ 5.5) :
  reste à écrire.

*Les listes de valeurs fermées* (`Enum`). `Course.status` n'accepte que `UNPLACED` et `PLACED`. Un futur
module de remplacements voudrait ajouter `CANCELLED`, mais Python interdit d'ajouter une valeur à une
énumération existante, et PostgreSQL la fige aussi dans un type SQL.

- Solution : transformer le champ en texte, avec une liste de valeurs que les modules complètent. C'est
  l'équivalent du `selection_add` d'Odoo.
- On ne le fait que pour les champs qu'un module a réellement besoin d'étendre. Les convertir tous
  serait du travail inutile, et retirerait un contrôle utile aux listes qui ne bougeront jamais
  (semaines A/B, genre).
- Le premier sera la clé des paramètres système (`SystemSetting.key`), voir § 5.12.
- Ajouter une valeur ne suffit pas toujours : le code qui lit le champ, solveur compris, doit savoir
  quoi en faire.

### 5.4 Faire évoluer les bases existantes

**Au démarrage, le serveur met à niveau les bases en retard.** Pour les reconnaître, chaque base contient
une table `ir_modules` (nom, version).

**Pourquoi cette table, si la liste vaut pour toute l'instance ?** `instance.yaml` dit ce que chaque base
*devrait* contenir ; `ir_modules` dit ce qu'elle contient *réellement*. Les deux diffèrent quand :

- un module vient d'être ajouté à la liste ;
- un module passe de la version 1.0 à 1.2 : il faut savoir d'où part la base pour jouer les bons scripts ;
- on restaure une sauvegarde de l'an dernier ;
- une mise à niveau a échoué sur une base et réussi sur les autres.

Sans elle, on pourrait repérer une colonne manquante, mais pas savoir si `post_install` ou un script de
migration a déjà été joué : on risquerait de le jouer deux fois. Elle portera aussi, plus tard, la
colonne `active` de l'activation par base (§ 4).

Chaque module peut fournir deux sortes de scripts Python, tous facultatifs :

| Script | Joué quand | Exemple |
|---|---|---|
| `hooks.py` : `pre_install(db)`, `post_install(db)` | **Une fois**, à l'arrivée du module dans une base | Remplir la nouvelle colonne à partir des données existantes |
| `migrations/v1_1_0/pre_….py`, `post_….py` | Au passage **d'une version à une autre** | Renommer une colonne, convertir un type |

Un script de migration contient une fonction, qui reçoit comme chez Odoo la version d'où part la base :

```python
# migrations/v1_2_0/post_convert_durations.py
def migrate(db, installed_version):
    if installed_version < Version("1.1.0"):
        ...   # cas particulier des bases restées en 1.0
```

- Sont joués les scripts des versions **postérieures à la version installée, jusqu'à la nouvelle incluse**.
  Un module qui vient d'être installé n'en joue aucun : son schéma est déjà à jour.
- Les versions sont comparées comme des nombres, et non comme du texte : `v1_10_0` vient bien après
  `v1_9_0`. La bibliothèque `packaging` s'en charge : à ajouter à
  `requirements.txt`, car elle n'est installée aujourd'hui que par des outils facultatifs.
- Dans un dossier, les scripts d'une même phase suivent l'ordre alphabétique.
- Un dossier mal nommé, ou plus récent que la version du manifeste, empêche le démarrage. Odoo se contente
  d'ignorer les dossiers mal nommés, avec un avertissement.

La mise à niveau se fait en quatre temps. À chacun, les modules sont pris dans l'ordre des dépendances :

1. pour **tous** les modules : `pre_install` (module nouveau) ou scripts `pre_` (module déjà présent) ;
2. **ajouts automatiques**, en une fois : tables, colonnes, clés étrangères et index manquants ;
3. données initiales, puis `post_install` ou scripts `post_` ;
4. droits (§ 5.6), puis enregistrement des versions.

Tous les `pre_` passent avant les ajouts, car ceux-ci portent sur l'ensemble des modèles. Dans l'ordre
inverse, l'ajout créerait une colonne `rank_id` vide avant que le script ait pu renommer `level_id`, et le
renommage échouerait (vérifié).

**Deux limites de SQLite** (vérifiées) sont à gérer par le mécanisme :

- une colonne ne peut pas être ajoutée avec une contrainte `UNIQUE` : l'unicité passe par un index unique,
  créé ensuite. Six des sept colonnes uniques ajoutées par `base_school_french` le font déjà ; `rne_code` est
  à adapter ;
- une colonne obligatoire ne peut pas devenir facultative : il faut recréer la table et recopier son contenu.
  Une fonction commune s'en chargera.

**Bases qui existaient avant les modules.** Leurs objets sont déjà là : il ne faut ni rejouer
l'installation, ni recréer des données que l'établissement a supprimées.

- Au lot 2, une base sans table `ir_modules` est inscrite avec le bloc existant en version 1.0.0, sans rien
  jouer d'autre.
- Quand un module est **extrait** d'un autre, son manifeste l'indique par `extracted_from`. Si la base
  contenait le module d'origine dans une version antérieure, le module extrait est inscrit en 1.0.0, sans
  installation. Ses scripts de migration suivants s'appliquent ensuite normalement.

**Pourquoi des ajouts automatiques en plus des scripts ?** La colonne est déjà décrite dans le modèle :
la redécrire dans un script serait une seconde version à tenir à jour. Odoo procède ainsi : il crée
seul les colonnes manquantes, et réserve les scripts à ce qu'il ne peut pas deviner. Renommer,
supprimer ou changer un type reste donc toujours écrit à la main. Sur le prototype, l'ajout est
correct et un second passage ne fait rien.

**Alembic est écarté** (décidé). Il aurait demandé un script pour chaque colonne ajoutée, et un filtrage
par module de ce qu'il génère.

**Comment se passe la mise à niveau automatique ?**

- Une base déjà à jour (mêmes modules, mêmes versions) ne coûte qu'une lecture de `ir_modules`.
- Une base en retard est **sauvegardée avant** toute modification, puis mise à niveau.
- Si une base échoue, elle est restaurée et reste indisponible, avec un message clair et l'erreur dans
  les journaux. **Les autres bases fonctionnent normalement.**
- Une ancienne sauvegarde restaurée depuis la console est mise à niveau dans la foulée, sans
  redémarrage.

Sur un serveur qui héberge beaucoup de bases, l'administrateur peut préférer choisir le moment. Le
réglage `auto_upgrade: false` désactive l'automatisme : une base en retard répond alors « base à mettre
à niveau », et la commande suivante fait le travail :

```bash
python -m backend.app.core.modules sync --db college-x
```

**Retirer un module** ne supprime rien : ses écrans disparaissent, ses données restent. Une commande
`purge` distincte, explicite et précédée d'une sauvegarde, pourra nettoyer la base.

### 5.5 Modifier les menus et les écrans

Le `ui.json` d'un module est une **liste d'opérations**. Chacune dit **où** agir et **quoi** faire.

| Où | Désigne |
|---|---|
| `"menu": "module.id"` | Un menu, à n'importe quel niveau |
| `"panel": "module.id"` | Un panneau ; on précise ensuite `field`, `before_field`, `after_field`, ou `into` pour un onglet ou un groupe |
| `"path": "$…"` | N'importe quoi, en JSONPath. Seul, il part de la **racine** ; avec `panel` ou `menu`, il est cherché à l'intérieur |

| Quoi | Effet | Chez Odoo (`position=`) |
|---|---|---|
| `insert` | Ajoute des éléments à la fin, ou avant ou après celui indiqué par `before` ou `after` | `inside`, `before`, `after` |
| `attributes` | Change les propriétés citées ; les autres ne bougent pas | `attributes` |
| `replace` | Remplace l'élément **entier**, contenu compris | `replace` |
| `move` | Déplace l'élément, avec tout son contenu | `move` |
| `remove` | Retire l'élément et tout ce qu'il contient | `replace` avec un contenu vide |

**Menus** (exemples essayés sur le fichier actuel) :

```json
[
  { "menu": "timetable_preparation.prerentree_root", "after": "trmd_setting",
    "insert": [{ "id": "councils_setting", "title": "Conseils de classe", "panels": [] }] },

  { "path": "$", "insert": [{ "id": "councils_root", "title": "Conseils", "children": [] }] },

  { "menu": "timetable_preparation.prerentree_root", "attributes": { "title": "Préparation de la rentrée" } },

  { "menu": "timetable_preparation.prerentree_root", "before": "mefs_setting",
    "insert": [{ "id": "welcome_setting", "title": "Par où commencer", "panels": [] }] },

  { "menu": "base_school.teachers_setting",
    "move": { "into": "timetable_preparation.prerentree_root", "before": "mefs_setting" } },

  { "menu": "base_school.disciplines_setting", "remove": true }
]
```

Dans l'ordre : ajouter un point de menu, ajouter une rubrique au premier niveau, renommer, ajouter en
première position, déplacer vers une autre rubrique, supprimer.

**Écrans :**

```json
[
  { "panel": "base_school.teachers_form", "after_field": "email", "insert": [{ "key": "epp_id" }] },
  { "panel": "base_school.teachers_form", "field": "email", "attributes": { "required": true } },
  { "panel": "base_school.teachers_form", "field": "email", "move": { "before_field": "phone" } },
  { "panel": "base_school.teachers_list", "collection": "columns", "after": "last_name", "insert": { "epp_id": {} } }
]
```

- **`attributes` est l'opération courante** pour renommer ou régler un élément. Une propriété citée prend
  exactement la valeur donnée, sans fusion ; avec `null`, elle est retirée. Les contenus (`children`,
  `panels`, `fields`, `columns`) y sont refusés : on les modifie avec `insert`, `remove` ou `replace`.
- **`replace` est à réserver aux cas où l'on réécrit tout**, car il efface aussi ce que d'autres modules ont
  ajouté dans l'élément. Le nouvel élément garde le même `id`, pour que les autres modules le retrouvent.
- **`move` est préférable à `remove` suivi d'`insert`** : l'élément garde son `id` et ce que d'autres modules
  y ont ajouté. Sans `into`, il reste au même endroit et change seulement de rang. Un champ ne se déplace
  qu'à l'intérieur de son formulaire.
- ⚠️ L'adresse d'une page reprend le chemin des menus. Déplacer un menu change donc cette adresse, et les
  favoris des utilisateurs vers l'ancienne ne fonctionnent plus.
- `insert` ajoute dans la collection naturelle de l'élément : les sous-menus d'un menu, les champs d'un
  formulaire, d'un onglet ou d'un groupe. Pour une autre, on la nomme avec `collection` :
  `"panels"` pour ajouter un panneau à un menu, `"columns"` pour une colonne de liste.
- ⚠️ Supprimer un menu le **cache**, sans retirer les droits : l'API reste accessible. Pour interdire
  l'accès, il faut aussi modifier les droits (§ 5.6).
- Supprimer un menu supprime ses sous-menus, y compris ceux ajoutés par d'autres modules. Si un module
  chargé ensuite en vise un, le démarrage échoue avec le nom des deux modules.

**Faut-il un identifiant unique pour chaque élément ?** Non : l'adresse a deux niveaux, et un nom n'a
besoin d'être unique qu'à son niveau.

| Niveau | Désigné par | Unique dans |
|---|---|---|
| Menu ou panneau | `module.id`, comme les identifiants externes d'Odoo | Son module, et parmi ses voisins immédiats |
| Champ, colonne | Le nom du champ | Son panneau |
| Onglet, groupe de champs, étape d'assistant | `id` | Son panneau ou son assistant |

Deux modules peuvent donc utiliser le même `id`, et « email » peut exister dans dix formulaires. Seule
limite : deux menus voisins ne peuvent pas porter le même `id`, même venus de modules différents, car
l'adresse des pages est faite de ces `id`. C'est aussi ce qui permet d'écrire `before` et `after` sans
préfixe. Un doublon empêche le démarrage. Dans le fichier actuel, les 84 menus et
87 panneaux sont déjà uniques, et aucun des 134 champs ni des 98 colonnes n'est en double dans son panneau.
Seuls les 47 onglets et groupes n'ont pas d'`id` : ils en recevront un.

**Un seul moteur : JSONPath.** Les formes courtes `menu` et `panel` sont des raccourcis, traduits en
JSONPath par le chargeur. Pour tout ce qu'elles n'expriment pas, un module écrit directement le chemin :

```json
{ "path": "$..panels[?(@.component=='GenericList' && @.resourceKey=='teachers')]", "multiple": true,
  "collection": "columns", "insert": { "epp_id": {} } }
```

- **Un chemin peut viser plusieurs éléments**, ce que les formes courtes ne savent pas faire. Ici, la colonne est
  ajoutée à toutes les listes d'enseignants, y compris celles qu'un autre module aurait ajoutées avant.
- `"multiple": true` l'annonce. Sans lui, le chemin doit trouver exactement un élément : un filtre trop
  large par erreur est ainsi signalé. Aucun résultat est toujours une erreur.
- Le chargeur inscrit sur chaque menu et panneau le module qui l'a créé. `base_school.teachers_form` se
  traduit donc par un filtre sur `module` et sur `id`.
- On filtre par `id`, `key`, `component` ou `resourceKey`, jamais par position (`children[3]`), qui viserait
  un autre élément dès qu'on ajoute un onglet. Le chargeur refuse les positions.

**À préparer au lot 1 :** choisir et tester une bibliothèque JSONPath pour Python, ajouter les `id` aux
47 onglets et groupes, et écrire tous les champs de la même façon. Aujourd'hui, 37 champs de deux formulaires
(`courses_form`, `courses_constraint_form`) sont de simples textes (`"name"`) au lieu de
`{ "key": "name" }`, et un filtre sur `key` les manquerait.

**La plupart des écrans n'ont rien à modifier.** 16 formulaires sur 22 et 38 listes sur 54 ne décrivent pas
leurs champs : ils sont construits à partir du modèle. Un champ ajouté par un module y apparaît donc de
lui-même. Pour le placer à un endroit précis, il faut d'abord décrire les champs de cet écran.

⚠️ Ajouter un champ ou une colonne à un écran **non décrit** aurait l'effet inverse : l'interface n'afficherait
plus que cet élément, en masquant tous les autres. Le chargeur refusera donc cette modification.

L'arbre est assemblé une fois au démarrage, puis filtré par utilisateur comme aujourd'hui. Les
modules s'appliquent dans l'ordre des dépendances, et une cible absente est une erreur.

### 5.6 Droits

```json
{
  "groups": [{ "name": "Gestionnaire STS", "implies": ["Consultation"] }],
  "access": [{ "group": "Gestionnaire STS", "model": "wizard_sts_imports", "perms": "rwcu", "domain": null }],
  "override": [{ "group": "Consultation", "model": "students", "perms": "", "reason": "…" }]
}
```

La synchronisation écrit dans `ir_model_access` et `res_groups`, auxquelles on ajoute une colonne
`module`, technique et jamais affichée (`info={"private": True}`) :

| `group` | `model` | droits | `module` | Lors d'une mise à niveau |
|---|---|---|---|---|
| Gestionnaire STS | `wizard_sts_imports` | lecture, écriture | `base_school_french` | Suit le fichier `security.json` du module |
| Vie scolaire | `students` | lecture | *(vide)* | Saisie par un administrateur : **jamais touchée** |

Sans cette colonne, on ne saurait pas si une ligne vient d'un module ou d'une personne. Odoo généralise
l'idée : sa table `ir.model.data` enregistre le propriétaire de *toute* donnée livrée (menus, vues,
rapports, droits…). Ici, menus, écrans et rapports restent dans des fichiers : seuls les droits et les
groupes ont besoin de ce marquage.

**Droits par défaut.** Comme aujourd'hui, le socle donne d'office tous les droits à Admin et la lecture à
Consultation, sur chaque objet de chaque module. Un module n'écrit donc dans `security.json` que ses
exceptions et ses propres groupes. Les objets sensibles (comptes, droits, connexions), fermés à Consultation,
sont déclarés par `core`. La nouveauté est que ces droits sont aussi posés dans les bases *existantes*.

**Reprise des bases existantes.** Les lignes créées par l'application y sont déjà marquées
`is_system_generated`. Au lot 2, la première synchronisation remplace ces lignes par les nouvelles, qui
portent un `module`. Sans cette étape, elles passeraient pour des saisies d'administrateur : elles ne
seraient plus jamais mises à jour, et `override` n'aurait aucun effet sur elles.

**Groupe d'un module retiré.** Ses droits disparaissent, mais le groupe et ses membres restent, pour être
retrouvés si le module revient.

**Restreindre un droit avec `override`.** Les lignes de droits s'additionnent : en ajouter une ne peut
qu'élargir un accès. Pour le réduire, il faut remplacer la ligne d'origine. Exemple : Consultation lit par
défaut tous les élèves, et un module `tutoring` veut limiter cette lecture aux élèves dont l'utilisateur
connecté est le tuteur.

```json
// modules/tutoring/security.json
{
  "override": [{
    "group": "Consultation",
    "model": "students",
    "perms": "r",
    "domain": [["tutor_id", "=", "user.teacher.id"]],
    "reason": "Un tuteur ne consulte que ses élèves"
  }]
}
```

Vérifié sur prototype, avec le moteur de droits actuel, un élève suivi et un élève sans tuteur :

| | Le tuteur voit | Un non-enseignant voit |
|---|---|---|
| Sans le module | les deux élèves | les deux élèves |
| Avec le module | l'élève suivi | personne |
| Module retiré | les deux élèves | les deux élèves |

Ce prototype a révélé un défaut du moteur de droits, **corrigé depuis** : pour un utilisateur qui n'est pas
enseignant, `user.teacher.id` est vide, et la règle lui montrait tous les élèves sans tuteur. Une valeur
vide ne désigne plus aucun enregistrement ([architecture.md § 18.C](../architecture.md)).

Le calcul se fait **en mémoire, avant d'écrire en base** :

1. on rassemble les droits par défaut, puis les règles de tous les modules, dans l'ordre des dépendances ;
2. `override` remplace toutes les règles déjà rassemblées pour ce couple groupe et modèle. Avec
   `"perms": ""`, il les supprime ;
3. le résultat remplace en base les lignes qui ont un `module`. Celles d'un administrateur restent.

Si le module est retiré, le calcul est refait sans lui : **la règle d'origine revient d'elle-même**.

Garde-fous : une cible inexistante, ou deux modules sans lien de dépendance qui remplacent la même
règle, empêchent le démarrage. Le groupe Admin ne peut pas être restreint. Le motif est obligatoire.

⚠️ `override` ne retire que ce que les *modules* ont accordé. Un utilisateur garde l'accès s'il le tient
d'un autre groupe, ou d'une ligne saisie par un administrateur.

### 5.7 Rapports

- **Ajouter** : le module déclare ses `ReportDef`, et le registre les rassemble.
- **Retirer** : le module déclare le nom du rapport à masquer.
- **Modifier une partie** : le module fournit un gabarit **de même nom**, qui hérite du précédent et ne
  redéfinit que les blocs voulus.

```jinja
{# modules/mon_module/reports/timetable.html #}
{% extends "timetable.html" %}

{% block page_title %}{{ super() }} ({{ page.serial }}){% endblock %}   {# compléter #}
{% block hour_column %}<div>…</div>{% endblock %}                        {# remplacer #}
{% block school_marker %}{% endblock %}                                  {# supprimer #}
```

Vérifié sur prototype : compléter, remplacer et supprimer fonctionnent, y compris dans une boucle, et
deux modules peuvent modifier le même rapport l'un après l'autre. `"timetable.html"` désigne alors la
version du module précédent, comme `super()` pour un modèle.

**Limite : seules les parties nommées (`block`) sont modifiables.** Le rapport d'emploi du temps n'a
aujourd'hui qu'un bloc, `content`, qui contient toute la page. Il faudra y poser des blocs plus fins :
titre de page, en-tête des jours, colonne des heures, case de cours. Le document imprimé n'en est pas
changé. Dans une boucle, un bloc s'écrit `{% block nom scoped %}` pour accéder aux variables de la
boucle. Les noms de blocs deviennent un contrat avec les modules.

Odoo peut viser n'importe quel élément grâce à XPath. C'est plus souple, mais plus fragile quand le
gabarit évolue.

⚠️ Jinja ignore en silence un bloc mal orthographié. Le chargeur comparera donc les noms au démarrage et
refusera un bloc inconnu (contrôle vérifié sur prototype).

**Les données** se complètent à part, par une fonction du module qui reçoit le résultat de `get_values`
et y ajoute ses valeurs (ici `page.serial`).

### 5.8 Traductions

Rien n'existe aujourd'hui : environ 1 060 libellés dans les modèles, 270 messages d'erreur,
95 libellés dans `ui.json` et plusieurs centaines de lignes de texte dans le frontend.

**Les traductions font partie de ce chantier** (décidé, lot 9).

- **Un fichier `.po` par langue**, dans `core/i18n/` pour le socle et dans `i18n/` pour chaque module.
  Le **texte français sert de clé** : rien ne change tant qu'une langue n'est pas ajoutée, et les outils
  courants (Poedit, Weblate) fonctionnent.
- ~~Chaque `.po` couvre aussi les textes Vue de son module, et celui du socle les composants communs et
  la page de connexion. Le serveur les envoie à l'interface, qui les affiche avec une fonction `_t()`.~~
  **Décision modifiée (18 décembre 2026, [archive/plan_traductions.md](plan_traductions.md))** :
  chaque module a son `.po`, **là où il se trouve** — un module serveur pour ses textes serveur, un
  module d'interface (`frontend/src/modules/<module>/`) pour ses textes d'interface. Le serveur ne
  contient ni ne sert plus aucun texte de l'interface, qui les affiche avec vue3-gettext (`$gettext`).
- Une commande parcourt le code, les JSON et les gabarits, et met à jour les `.po`. Elle s'appuie sur
  Babel, l'outil Python de référence (lot 9 : lecteur écrit dans le projet ; Babel depuis le chantier
  des traductions). L'interface a sa propre commande (`npm run i18n:extract`, vue3-gettext).

**La langue dépend de l'utilisateur** (décidé). Deux personnes connectées en même temps à la même base
peuvent voir les écrans et imprimer les rapports dans deux langues différentes. D'où la règle :

> Les menus, schémas et libellés sont assemblés **une fois, en français**. Ils sont traduits **à la
> sortie, pour chaque requête**, dans la langue de l'utilisateur. Le texte assemblé n'est jamais modifié.

**D'où vient la langue ?** D'un champ à créer, car `User` n'en a aucun aujourd'hui :

```python
# core — modèle User
language: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, info={"label": "Langue"})   # "fr", "en"…
```

- Vide : langue de l'instance. Avant la connexion : langue du navigateur.
- L'utilisateur la choisit depuis le menu de son compte. L'enregistrement passe par une route dédiée,
  limitée à ce champ, car un utilisateur ordinaire n'a pas le droit de modifier `users`.
- Un compte existe par base : la langue se règle donc dans chaque base.
- Elle accompagne la session de base de données, comme l'identité de l'utilisateur aujourd'hui
  (`db.skolastix_user_id`) : le code métier n'a pas à la transmettre.
- Pour la rapidité, on garde au plus une copie traduite par langue, jamais par utilisateur.

**Ce qui est aujourd'hui commun à tous, et qu'il faudra changer :**

| Où | Problème | Solution |
|---|---|---|
| Schéma `/api/openapi.json`, d'où viennent les libellés des champs | Calculé une seule fois pour tout le serveur, et servi sans connaître l'utilisateur | Une route à nous, authentifiée, qui renvoie le schéma traduit |
| Messages d'erreur à trous (au moins 55) | `f"Droit {x} refusé"` est déjà complété quand on veut le traduire | `_("Droit {x} refusé", x=…)` |
| Textes français **enregistrés en base** | Le nom d'un cours contient « Composé : … » : la langue de celui qui l'enregistre s'imposerait à tous | Enregistrer la donnée, ajouter le mot à l'affichage |
| Nomenclatures livrées (« Demi-pensionnaire », « Interne »…) | Une seule valeur par ligne | Traduire à l'affichage une valeur identique au texte livré dans `data/`. Une valeur saisie ou modifiée par l'établissement n'a pas de traduction, et reste telle quelle |
| Jours, dates, nombres | Formats français en dur | Format selon la langue |
| Caches du navigateur | Contiennent des libellés traduits | Recharger la page au changement de langue |

**Rapports.** Ils sortent dans la langue de celui qui imprime (lot 9).

**En dernier : la langue du destinataire** (lot 11, non urgent). Un même PDF pourra contenir une page
en français pour M. X et une page en anglais pour Mme Y, sans aucun choix à faire au moment d'imprimer :

1. les personnes (`Student`, `Teacher`, `NonTeachingStaff`, `Parent`) reçoivent un champ facultatif
   `document_language`, « Langue pour les documents », dans `base_school` ;
2. chaque rapport déclare **où trouver la langue**, à partir de l'objet imprimé sur la page :

```python
ReportDef(name="timetable_teacher", model=Teacher, language_field="document_language", …)
ReportDef(name="school_report", model=Student, language_field="parent_links.parent.document_language", …)
```

- La langue est calculée **pour chaque page**. Si le champ est vide, ou si le rapport n'en déclare pas
  (liste des cours, emploi du temps d'une salle), c'est celle de l'utilisateur qui imprime.
- Le chemin doit désigner **un seul** destinataire par page. S'il y en a plusieurs, comme deux
  responsables, le rapport produit une page pour chacun.
- Le chemin est contrôlé au démarrage et respecte les droits de lecture, comme les autres données du
  rapport.
- L'en-tête répété (« Édité le… Page… ») est aujourd'hui commun à tout le document. Il devra suivre la
  langue de la page, comme le fait déjà le nom de l'établissement.

Odoo procède de façon proche : un gabarit indique la langue du partenaire à qui le document est destiné.

**Dès le lot 1**, pour ne pas alourdir le lot 9 : les messages des nouveaux modules s'écrivent avec `_()`,
et les textes assemblés au démarrage restent en français et non modifiables.

### 5.9 Solveur : un module dédié

Le module `timetable_solver` dépend de `timetable_base` et regroupe les deux moteurs (SolverForge et Timefold), le code
Rust, les assistants de calcul et leurs routes.

**Les dépendances vont déjà dans le bon sens** : le solveur lit les modèles, et seuls des assistants de
calcul l'importent parmi eux. Les contraintes et les vœux restent dans `timetable_base`, car on les saisit
aussi pour un placement manuel.

Il reste à détacher :

| Où | Quoi | Solution |
|---|---|---|
| [main.py](../../backend/app/main.py) | Contrôle de configuration au démarrage, arrêt propre des calculs | Points d'entrée `on_startup` et `on_shutdown` du module |
| [endpoints.py](../../backend/app/api/endpoints.py), [solver_endpoints.py](../../backend/app/api/solver_endpoints.py) | Score, aide au placement, état et arrêt du calcul | `routes.py` du module |
| [config.py](../../backend/app/core/config.py) | Réglages `SOLVER_*` et délai d'arrêt | Section `timetable_solver` d'`instance.yaml`, en continuant de lire les anciens noms |
| Frontend : `App.vue`, `TimetableGrid.vue`, workers | Progression, score, aide au placement, WebAssembly | Module frontend `timetable_solver` ; la grille doit fonctionner sans lui |
| `install.sh`, script Windows, `build_solverforge.sh` | Chemin du code Rust écrit en dur | À adapter lors du déplacement |

Le frontend est la partie la plus délicate, car la grille appelle directement ces fonctions.

**Ce que les autres modules peuvent faire :** créer des contraintes de types existants, compléter les
données transmises au calcul (point d'extension à ajouter dans `gather_course_placement_data`), ou
ajouter une étape avant ou après. Un nouveau *type* de contrainte s'ajoute dans `timetable_solver`, en
Rust, puis se recompile pour le serveur et le navigateur.

### 5.10 Frontend : dossier miroir

Deux organisations ont été comparées. Le dossier miroir est retenu :

| | **Miroir** `frontend/src/modules/<nom>/` | Dossier unique dans le module backend |
|---|---|---|
| Outillage | Rien à changer | Bibliothèques à déclarer dans `resolve.dedupe`, TypeScript à reconfigurer |
| Séparation backend / frontend | Conservée (principe 1 du projet) | Rompue |
| Module en un seul dossier | Non, deux | Oui |

Les deux fonctionnent avec Vite (vérifié ; le dossier unique échoue sans `resolve.dedupe` dès qu'il
importe autre chose que Vue).

```ts
// frontend/src/modules/councils/index.ts
export default {
  panels:  { CouncilPlanner: () => import('./CouncilPlanner.vue') },
  widgets: { council_slot: { component: () => import('./CouncilSlot.vue'), contexts: ['form'] } },
};
```

- **Découverte par Vite.** Vite est l'outil qui compile l'interface. Une seule ligne du frontend,
  `import.meta.glob('./modules/*/index.ts')`, lui demande de prendre tous les dossiers qui
  correspondent. Ajouter un module revient donc à ajouter son dossier : aucun fichier central à
  modifier. Chez Odoo, chaque manifeste énumère ses fichiers JavaScript et le serveur les assemble.
- Le code d'un module forme un fichier séparé, que le navigateur ne télécharge qu'à l'usage.
- Dans `App.vue`, un panneau inconnu est cherché dans le registre. Les panneaux actuels ne bougent pas.
- Au démarrage, l'interface compare les `frontend_depends` annoncés par le serveur aux modules
  qu'elle contient, et signale clairement tout manque.

**Activer un module ne demande jamais de recompiler.** L'interface est compilée une fois par version de
Skolastix, avec les composants de **tous** les modules livrés. Au chargement de la page, le serveur
indique les modules actifs, et l'interface n'utilise que ceux-là. Le code des autres reste sur le
serveur, sans être téléchargé.

| Situation | Recompiler ? |
|---|---|
| Activer ou désactiver un module livré avec Skolastix | **Non**, redémarrer suffit |
| Ajouter un module tiers sans composant graphique | **Non** : listes, formulaires, tableaux croisés et assistants sont génériques |
| Ajouter un module tiers **avec** ses propres composants graphiques | Oui, car son code est absent de l'interface compilée |

Le dernier cas est **hors périmètre pour l'instant** (décidé). Il pourrait aussi être évité : le module tiers serait livré déjà compilé, et le navigateur le
chargerait à la demande. Il faudrait alors partager Vue entre l'interface et ces modules, et garantir la
compatibilité des versions. À étudier seulement si des tiers développent réellement de tels modules ;
le format de `index.ts` n'aurait pas à changer. Cette piste n'a pas été testée.

### 5.11 Tests

- Chaque module a son dossier `tests/` ; les fixtures communes remontent dans `backend/conftest.py`.
- La liste des modules est figée pour un processus. La suite se lance donc trois fois : avec **`base_school`
  seul**, avec **`base_school` et `timetable_base`**, puis avec **tous les modules**. Les deux premiers
  passages prouvent que la base ne dépend pas de ce qui la complète. Tant que les modules ne sont pas séparés
  (lots 3 à 7), deux passages suffisent : sans les modules extraits, et avec tous.
- Un test d'architecture interdit à `core/` d'importer un module, et à un module d'importer un module
  absent de ses `depends`.

### 5.12 Autres éléments d'un module

| Élément | Proposition |
|---|---|
| Installation et migrations de données | § 5.4, indispensable dès le premier module |
| Démarrage et arrêt du serveur | `on_startup` et `on_shutdown` dans `hooks.py`, nécessaires au solveur |
| Paramètres système | `SystemSetting` reste dans le socle ; chaque module y ajoute ses clés (voir ci-dessous) |
| Données initiales et de démonstration | Dossiers `data/` et `demo/` par module, en JSON (voir ci-dessous) |
| Routes particulières | `routes.py` facultatif ; le contrôle de `route_guard` s'applique aussi à elles |
| Dépendances Python | `python_depends`, vérifiées au démarrage |
| Réglages d'instance | Section par module dans `instance.yaml` |
| Distribution Windows | Le script copie déjà `backend/app` ; les modules tiers devront vivre hors du dossier remplacé à chaque mise à jour |
| Documentation | Une page par module, pour que le guide reflète ce qui est installé |

**Données initiales.** Ce sont surtout des nomenclatures : régimes, grades, modalités de cours… Elles
sont aujourd'hui écrites en SQL dans `init_db.py`. Chaque module les décrira dans `data/` :

```json
{
  "model": "ref_regimes",
  "key": "code",
  "update": false,
  "records": [
    { "code": "DP", "name": "Demi-pensionnaire" },
    { "code": "DI", "name": "Interne" }
  ]
}
```

- `key` désigne le champ qui identifie une ligne : il évite les doublons et permet à un autre fichier d'y
  faire référence, par exemple `"regime_id": { "ref": "ref_regimes", "key": "DP" }`.
- `"update": false` (par défaut) : les lignes sont créées à l'installation du module, puis appartiennent à
  l'établissement, qui peut les modifier ou les supprimer. `"update": true` : elles suivent le fichier à
  chaque nouvelle version du module. C'est utile pour une nomenclature nationale.
- Les fichiers sont chargés par ordre alphabétique, et leurs lignes dans l'ordre du fichier.
- ⚠️ Un cours prend aujourd'hui par défaut la modalité et la pondération **numéro 1**. Cela suppose un ordre
  de chargement qui ne sera plus garanti. La valeur par défaut sera cherchée par son code ou sa valeur
  (`CG`, `1.0`), et non par son numéro.
- `demo/` suit le même format, mais n'est chargé que pour une base de démonstration. Le jeu actuel
  (`init_demo.py`) peut rester en Python et n'être converti qu'au besoin.

Le JSON se relit facilement, ne contient aucun code, et fournit directement les textes à traduire
(§ 5.8). Il ne sait pas calculer : l'année scolaire en cours, par exemple, sera remplie par
`post_install` dans `hooks.py`.

**Paramètres système : ce qui reste, ce qui sort.** `SystemSetting`, sa table et son écran restent dans
le socle, et tous les modules s'en servent. Aucun nouvel objet n'est créé. Seul le métier sort du
fichier :

| Reste dans `core` | Va dans le module concerné |
|---|---|
| La table, l'écran « Paramètres système », la lecture et l'écriture d'une valeur | La déclaration de ses clés : libellé, type de saisie, caractère obligatoire ou non modifiable |
| Le refus d'une clé que personne n'a déclarée | Ses contrôles : par exemple, `timetable_base` vérifie que le pas horaire convient aux cours placés |

```python
# modules/base_school_french/models/settings.py
declare_setting("SIECLE_GROUP_EXPORT_SEQ", label="[Export SIECLE] : numéro du dernier envoi", type="number", read_only=True)
```

- Les 16 clés actuelles se répartissent ainsi : 9 dans `base_school` (année scolaire, nommage des groupes et
  parties de classe), 5 dans `timetable_base` (grille horaire), une dans `timetable_preparation`
  (mutualisation) et une dans `base_school_french` (compteur SIECLE).
- Les contrôles et méthodes métier (`get_school_year`, compteur SIECLE…) deviennent des extensions de
  `SystemSetting` avec `super()`, comme pour tout autre modèle (§ 5.3).
- Le type de saisie, aujourd'hui recopié dans `SystemSettingValueField.vue`, viendra de la déclaration :
  un module pourra ajouter un paramètre sans toucher au frontend.
- La colonne `key` devient un simple texte. Si un module est retiré, ses valeurs restent en base, mais ne
  sont plus affichées.

## 6. Quels modules ?

### 6.1 Les modules

| Module | Contenu | Depends |
|---|---|---|
| `core` | Socle technique : comptes, droits, paramètres, API, rapports. Toujours chargé, hors de la liste | — |
| **`base_school`** | Ce dont une application de **notes** aurait aussi besoin : établissement, matières, enseignants, élèves, responsables, classes, groupes, niveaux, périodes, et **services** (qui enseigne quoi à qui, sans les horaires) | *(aucun)* |
| **`base_school_french`** | Identifiants nationaux (UAI, INE, EPP, BCN…), carrière des enseignants, import et export **SIECLE**, import **STS-web** | `base_school` |
| **`timetable_base`** | Cours, créneaux, salles, matériels, alternances, vœux, contraintes, placement manuel, impression | `base_school` |
| **`timetable_solver`** | SolverForge et Timefold, placement, salles, optimisation | `timetable_base` |
| **`timetable_preparation`** | Horaires des services, TRMD, génération des cours, affectation des enseignants, répartition des élèves | `timetable_base` |
| **`timetable_french`** | Audit et **export** de l'emploi du temps vers STS-web | `timetable_preparation`, `base_school_french` |
| *Futurs lots* | Conseils de classe, rencontres parents-professeurs, remplacements, demi-pension | Selon le cas |

**Pourquoi deux modules français ?** Une application de notes doit pouvoir importer ses élèves, ses
enseignants, ses classes, et savoir qui enseigne quoi, sans installer l'emploi du temps. Tous les
**imports** sont donc dans `base_school_french`. L'**export** vers STS-web décrit des cours placés : il
reste dans `timetable_french`.

**Pourquoi `Service` dans `base_school` ?** Il relie une classe ou un groupe, une matière et des
enseignants : c'est une information de base, utile aussi pour noter. Ce sont ses **horaires** qui relèvent
de l'emploi du temps. Le modèle est donc coupé en deux :

| `base_school` | Ajouté par `timetable_preparation` |
|---|---|
| Classe ou groupe, matière, discipline, enseignants, effectif | Durées hebdomadaires, pondération, répartitions, alignements, verrouillage des enseignants |

`MefService` (les matières d'une formation) est coupé de la même façon. Sans cela, `Service`, qui en
descend toujours, n'existerait pas.

**Le découpage a été testé contre le code.** Les 87 modèles sont affectés, et aucune clé étrangère ni
relation ne sort des dépendances du tableau. 75 colonnes sur 481 sont ajoutées par un autre module que
celui de leur modèle : par exemple, `base_school` définit l'enseignant, `base_school_french` lui ajoute son
échelon, et `timetable_preparation` ses heures supplémentaires. Les tables ne changent pas, donc **aucune
donnée n'est à déplacer**.

### 6.2 Inventaire des objets et de leurs attributs

Établi depuis le code : **87 objets et 481 colonnes**, sans compter `id` ni les champs d'audit. Chaque colonne
figure une seule fois, dans le module qui la portera.

- **Attributs du module** : définis avec l'objet. Les *listes* sont les liens vers plusieurs objets.
- **Ajoutés par un autre module** : extensions (§ 5.3). Ils restent dans la même table : 75 colonnes, plus
  des listes et des champs calculés.

#### `core` — 7 objets

| Objet | Attributs du module | Ajoutés par un autre module |
|---|---|---|
| `User` | `last_name`, `first_name`, `email`, `active`, `session_epoch`<br>*Listes :* `identity_providers`, `groups` | **`base_school`** : `teacher`, `non_teaching_staff`, `student`, `parent` |
| `UserIdentityProvider` | `user_id`, `provider_key`, `external_subject`, `first_login_at`, `last_login_at`, `params`, `password_hash`, `must_change_password` | — |
| `PasswordResetToken` | `user_identity_provider_id`, `token_hash`, `expires_at`, `used_at` | — |
| `ResGroup` | `name`, `is_system_generated`<br>*Listes :* `implied_groups`, `users`, `accesses` | — |
| `IrModelAccess` | `model`, `group_id`, `perm_read`, `perm_write`, `perm_create`, `perm_unlink`, `domain`, `is_system_generated` | — |
| `CustomFilter` | `name`, `resource`, `domain`, `is_shared`, `is_auto_apply`, `user_id` | — |
| `SystemSetting` | `key`, `value` | — |

#### `base_school` — 35 objets

Les groupes y sont, car on note aussi par groupe ; les périodes aussi, car ce sont les trimestres.

| Objet | Attributs du module | Ajoutés par un autre module |
|---|---|---|
| `School` | `name`, `student_start_date`, `student_end_date`, `long_name`, `sigle`, `address`, `city_id`, `zip_code`, `po_box`, `phone` | **`base_school_french`** : `uai`, `academie_id`, `code_nature`, `code_categorie`, `statut`, `etablissement_sensible`, `cedex`<br>**`timetable_base`** : `max_pedagogic_weight_per_day`, `max_pedagogic_weight_per_morning`, `max_pedagogic_weight_per_afternoon` |
| `Discipline` | `code`, `name`<br>*Listes :* `subjects` | **`timetable_preparation`** : `trmd_budgets` |
| `Subject` | `code`, `short_name`, `name`, `color`, `is_specialty`, `discipline_id`, `family_id`<br>*Listes :* `mef_services` | **`base_school_french`** : `code_nomenclature`<br>**`timetable_base`** : `pedagogic_weight`, `courses`<br>**`timetable_preparation`** : `is_etp`<br>**`timetable_french`** : `is_excluded_from_sts` |
| `Family` | `code`, `name`, `resource_type`<br>*Listes :* `subjects` | **`timetable_base`** : `courses` |
| `Teacher` | `user_id`, `code`, `first_name`, `last_name`, `school_id`, `title_id`, `gender`, `birth_last_name`, `birth_date`, `birth_city_id`, `photo`, `photo_diffusion_authorized`, `phone`, `phone_diffusion_authorized`, `email`, `email_diffusion_authorized`, `address_line1`, `address_line2`, `address_line3`, `address_line4`, `address_zipcode`, `address_city_id`, `address_country_id`, `is_board_member`<br>*Listes :* `subjects`, `discipline_lines` | **`base_school_french`** : `epp_id`, `is_epp`, `function_id`, `support_id`, `support_type_id`, `support_comment`, `degree_id`, `administrative_group_id`, `administrative_group_entry_date`, `level_id`, `level_entry_date`, `step`, `step_entry_date`, `recruit_discipline_id`, `affectation_mode_id`, `affectation_date`, `last_inspection_date`, `last_inspection_note`, `last_inspection_inspector_id`, `service_mode_id`<br>**`timetable_base`** : `preferred_subject_id`, `preferred_classroom_id`, `courses`, et les 15 limites horaires tirées de `ResourceConstraint`<br>**`timetable_preparation`** : `is_temporary_support`, `max_hsa_duration_minutes`, `ara_lines`, `are_lines`, `particular_mission_lines`, `pacte_mission_lines`, `other_school_lines`, `grade_preference_lines`, `incompatible_teachers`, et les 9 totaux d'heures calculés |
| `TeacherDiscipline` | `teacher_id`, `discipline_id` | **`timetable_preparation`** : `duration_minutes` |
| `NonTeachingStaff` | `first_name`, `last_name`, `gender`, `role`, `school_id`, `user_id` | **`timetable_base`** : `courses` |
| `Student` | `first_name`, `last_name`, `gender`, `division_id`, `mef_id`, `tutor_id`, `user_id`, `birth_last_name`, `birth_date`, `birth_city_id`, `doublement`, `regime_id`, `entry_date`, `exit_date`, `exit_reason_id`, `last_year_level`, `last_year_school_id`<br>*Listes :* `class_parts`, `class_part_links`, `specialty_choices`, `accompaniment_projects`, `parent_links` | **`base_school_french`** : `national_id`, `ine_bea`, `elenoet`, `siecle_id`<br>**`timetable_preparation`** : `attendance_score`, `academic_score`, `behavior_score`, `criterion_city_id` |
| `StudentParentLink` | `student_id`, `parent_id`, `relative_link_id`, `legal_guardian_id`, `responsibility_level`, `pays_school_fees`, `is_financially_responsible`, `receives_financial_aid`, `is_contact` | — |
| `StudentClassPartLink` | `class_part_id`, `student_id`, `begin_date`, `end_date` | — |
| `StudentSpecialtyChoice` | `student_id`, `subject_id`, `rank` | **`base_school_french`** : `election_method_id` |
| `StudentAccompanimentProject` | `student_id`, `project_type_id`, `start_date`, `end_date`, `notes` | — |
| `Parent` | `last_name`, `first_name`, `gender`, `email`, `user_id`, `birth_last_name`, `title_id`, `job_id`, `mobile_phone`, `personal_phone`, `professional_phone`, `accepts_sms`, `communication_by_address`, `address_line1`, `address_line2`, `address_line3`, `address_line4`, `address_zipcode`, `address_city_id`, `address_country_id`<br>*Listes :* `student_links` | **`base_school_french`** : `siecle_id`, `address_department_code` |
| `Division` | `code`, `name`, `student_count`, `color`, `school_id`, `main_teacher_id`<br>*Listes :* `mef_links`, `partitions`, `students`, `mefs`, `services` | **`timetable_base`** : `preferred_classroom_id`, `courses`, et les 11 limites horaires tirées de `ResourceConstraint`<br>**`timetable_french`** : `is_excluded_from_sts` |
| `Partition` | `code`, `name`, `division_id`, `is_system_generated`, `special_type`<br>*Listes :* `class_parts` | — |
| `ClassPart` | `partition_id`, `name`, `subject_id`, `student_count`, `color`, `is_system_generated`<br>*Listes :* `groups`, `students`, `student_links` | — |
| `Group` | `name`, `long_name`, `student_count`, `color`, `is_variable_size`, `is_system_generated`<br>*Listes :* `class_parts` | **`timetable_base`** : `courses` |
| `Mef` | `school_id`, `name`, `ref_grade_id`, `forecast_student_count`, `max_students_per_class`<br>*Listes :* `mef_services`, `division_links` | **`base_school_french`** : `code_national` |
| `MefDivision` | `mef_id`, `division_id`, `forecast_student_count` | — |
| `MefService` | `mef_id`, `subject_id`, `discipline_id`, `student_count`<br>*Listes :* `services` | **`base_school_french`** : `election_method_id`<br>**`timetable_preparation`** : `weekly_duration_full_class_minutes`, `weekly_duration_reduced_minutes`, `weekly_duration_split_minutes`, `reduced_group_student_count`, `total_weekly_duration_minutes`, `weighting_coefficient_id`<br>**`timetable_french`** : `is_excluded_from_sts` |
| `Service` | `mef_service_id`, `mef_division_id`, `group_id`, `subject_id`, `discipline_id`, `student_count`<br>*Listes :* `teachers` | **`base_school_french`** : `election_method_id`<br>**`timetable_preparation`** : `weekly_duration_full_class_minutes`, `weekly_duration_reduced_minutes`, `weekly_duration_split_minutes`, `reduced_group_student_count`, `total_weekly_duration_minutes`, `weighting_coefficient_id`, `alignment_id`, `alignment_color`, `teachers_locked`, `repartitions`<br>**`timetable_french`** : `is_excluded_from_sts` |
| `Period` | `period_type_id`, `school_id`, `code`, `name`, `start_date`, `end_date` | — |
| `PeriodType` | `name`<br>*Listes :* `periods` | — |
| `Holidays` | `name`, `begin_date`, `end_date` | — |
| `RefGrade` | `name`, `specialty_choice_limit` | — |
| `RefCity` | `name`, `country_id`, `zip_code` | **`base_school_french`** : `insee_code` |
| `RefCountry` | `name` | — |
| `RefTitle` | `name`, `code` | — |
| `RefJob` | `code`, `name` | — |
| `RefRelativeLink` | `code`, `name` | — |
| `RefLegalGuardian` | `code`, `name` | — |
| `RefExitReason` | `code`, `name` | — |
| `RefRegime` | `code`, `name` | — |
| `RefExternalSchool` | `name`, `long_name`, `sigle`, `address_line1`, `address_line2`, `address_line3`, `address_line4`, `po_box`, `email`, `phone`, `city_id` | **`base_school_french`** : `rne_code` |
| `RefAccompanimentProjectType` | `code`, `name` | — |

#### `base_school_french` — 11 objets

Contient aussi les assistants SIECLE (import, export), STS-web (import) et OMOGEN, ainsi que
`sts_naming.py` : la limite de 8 caractères d'un nom de groupe est une règle française.

| Objet | Attributs du module | Ajoutés par un autre module |
|---|---|---|
| `RefAcademie` | `code`, `name`<br>*Listes :* `schools` | — |
| `RefElectionMethod` | `code`, `name`, `export_code`, `is_sts_compliant` | — |
| `RefFunction` | `code`, `name` | — |
| `RefSupport` | `name` | — |
| `RefSupportType` | `name` | — |
| `RefDegree` | `name` | — |
| `RefAdministrativeGroup` | `name` | — |
| `RefLevel` | `code`, `name` | — |
| `RefAffectationMode` | `name` | — |
| `RefInspector` | `name` | — |
| `RefServiceMode` | `name` | — |

#### `timetable_base` — 17 objets

Contient aussi l'assistant de grille horaire, la liste calculée `CompositionModeOption` et les rapports
« emploi du temps » et « liste des cours ».

| Objet | Attributs du module | Ajoutés par un autre module |
|---|---|---|
| `Course` | `parent_id`, `subject_id`, `timeslot_id`, `is_pinned`, `parent_timeslot_offset`, `week_type`, `period_type_id`, `is_co_teaching`, `duration_minutes`, `name`, `memo`, `is_composed`, `lock_structure`, `forbid_break_overlap`, `status`, `decomposition_status`, `underventilated_resource_ids`, `composition_config`, `modality_id`, `alternation_id`, `family_id`, `school_id`<br>*Listes :* `children`, `teachers`, `non_teaching_staffs`, `classroom_requirements`, `materials`, `divisions`, `periods`, `class_parts`, `groups` | **`timetable_preparation`** : `mission_id`, `weighting_coefficient_id`, `teacher_weightings`, `weighted_duration_minutes`, `has_heterogeneous_weighting`<br>**`timetable_french`** : `election_method_id`, `is_excluded_from_sts`, `is_exported_to_sts` |
| `CourseClassroomRequirement` | `course_id`, `classroom_id`, `quantity` | — |
| `Timeslot` | `day_of_week`, `minutes_from_midnight` | — |
| `GridDaySettings` | `day_of_week`, `hour_day_start_minutes_after_midnight`, `hour_day_end_minutes_after_midnight` | — |
| `Alternation` | `code`, `name`, `long_name`, `color`, `week_type`<br>*Listes :* `periods`, `courses` | — |
| `WeekCalendar` | `begin_date`, `week_type` | — |
| `ResourcePreference` | `resource_type`, `resource_id`, `timeslot_id`, `preference_level`, `week_type`<br>*Listes :* `periods` | — |
| `ResourceConstraint` | `resource_type`, `resource_id`, `max_hours_per_day`, `max_hours_per_am`, `max_hours_per_pm`, `max_presence_days_per_week`, `max_presence_hours_per_day`, `late_start_days_per_week`, `late_start_time`, `early_end_days_per_week`, `early_end_time`, `min_free_days_per_week`, `min_free_half_days_per_week`, `max_worked_am_per_week`, `max_worked_pm_per_week`, `only_one_half_day_per_day`, `max_gap_hours_per_week`, `max_travel_trips_per_day` | — |
| `CourseToCourseConstraint` | `type`, `scope`, `custom_half_days`, `label`, `is_optional`<br>*Listes :* `courses` | — |
| `SubjectToSubjectConstraint` | `target_subject_a_id`, `target_subject_b_id`, `is_optional`, `incompatible_same_half_day`, `incompatible_same_day`, `incompatible_two_consecutive_days`, `min_free_half_days_between`, `prevent_consecutive_a_then_b`, `prevent_consecutive_b_then_a`, `max_hours_per_day`, `max_hours_per_half_day`, `weekly_order`, `group_course_order`, `max_separation`<br>*Listes :* `divisions` | — |
| `ClassPartLink` | `class_part_a_id`, `class_part_b_id`, `is_system_generated` | — |
| `Classroom` | `code`, `name`, `capacity`, `ref_classroom_type_id`, `parent_classroom_id`, `school_id`, `site_id`<br>*Listes :* `children_classrooms`, `classroom_requirements` | — |
| `Site` | `code`, `name`<br>*Listes :* `classrooms` | — |
| `SiteTravelTime` | `from_site_id`, `to_site_id`, `duration_minutes` | — |
| `Material` | `code`, `name`, `quantity` | — |
| `Modality` | `code`, `name`, `long_name`<br>*Listes :* `courses` | **`timetable_french`** : `is_sts_compliant` |
| `RefClassroomType` | `code`, `name`, `long_name` | — |

#### `timetable_solver` — aucun objet

Moteurs, code Rust, et assistants de placement des cours, d'attribution des salles et d'optimisation.

#### `timetable_preparation` — 17 objets

Contient aussi la liste calculée `TrmdLine`, les assistants de génération des cours, d'affectation des
enseignants, de création des groupes de spécialité et de répartition des élèves, ainsi que
`teacher_assignment_solver.py` : malgré son dossier actuel, il affecte les enseignants aux besoins, avant
tout placement, et n'utilise aucun des deux moteurs.

| Objet | Attributs du module | Ajoutés par un autre module |
|---|---|---|
| `ServiceRepartition` | `service_id`, `occurrence_count`, `duration_minutes`, `periodicity`, `group_type`, `name`, `group_count`, `raw_need_weekly_duration_minutes`, `weighted_need_weekly_duration_minutes`<br>*Listes :* `shared_divisions` | — |
| `Alignment` | `code`, `name`, `color`<br>*Listes :* `services` | — |
| `TrmdBudget` | `school_id`, `discipline_id`, `allocated_hp`, `allocated_hsa`, `allocated_posts` | — |
| `TeacherAra` | `teacher_id`, `ref_ara_id`, `duration_minutes` | — |
| `TeacherAre` | `teacher_id`, `ref_are_id`, `duration_minutes` | — |
| `TeacherOtherSchool` | `teacher_id`, `ref_external_school_id`, `duration_minutes` | — |
| `TeacherPacteMission` | `teacher_id`, `ref_pacte_mission_id`, `duration_minutes` | — |
| `TeacherParticularMission` | `teacher_id`, `ref_particular_mission_id`, `duration_minutes` | — |
| `TeacherGradePreference` | `teacher_id`, `ref_grade_id`, `priority`, `max_class_count` | — |
| `CourseTeacherWeighting` | `course_id`, `teacher_id`, `weighting_coefficient_id` | — |
| `SpecialtyGroupConfig` | `subject_id`, `ref_grade_id`, `max_students_per_group`, `max_groups_count` | — |
| `StudentGroupingConstraint` | `name`, `constraint_type`, `notes`<br>*Listes :* `students` | — |
| `RefAra` | `code`, `name`, `long_name` | — |
| `RefAre` | `code`, `name`, `long_name` | — |
| `RefPacteMission` | `code`, `name`, `long_name`<br>*Listes :* `courses` | — |
| `RefParticularMission` | `name` | — |
| `RefWeightingCoefficient` | `weighting_coefficient` | **`timetable_french`** : `is_sts_compliant` |

#### `timetable_french` — aucun objet

Audit et export STS-web. Il étend aussi l'import STS pour reporter l'horaire hebdomadaire d'une matière
quand le fichier le contient, ce qui n'a jamais été observé dans un fichier réel.

**Seize des 75 colonnes ajoutées sont obligatoires aujourd'hui**, et empêcheraient toute création si le module qui les
porte était absent :

- les trois codes nationaux (`School.uai`, `Subject.code_nomenclature`, `Mef.code_national`) deviennent
  facultatifs en base, et leur module continue de les exiger par une règle `@constrains` ;
- les treize autres (surtout des durées et des cases à cocher) reçoivent une valeur par défaut en base.

Ce changement reste invisible. L'interface déduit du schéma l'astérisque « obligatoire » et le bouton
d'effacement : le module déclare donc `info={"required": True}`, et le schéma envoyé reste le même.

Les bases existantes auront besoin d'un script de migration pour ces seize colonnes. Sous SQLite, il recrée
les tables concernées (§ 5.4).

### 6.3 Ce qui est vraiment français

Tous les champs des trois premiers tableaux sont dans `base_school_french` ou `timetable_french`, et tout ce
que l'inventaire (§ 6.2) place dans ces deux modules figure ici (vérifié par script).

**1. Identifiants et codes nationaux**, sans équivalent générique → `base_school_french`

| Objet | Attributs |
|---|---|
| `School` | `uai`, `academie_id`, `code_nature`, `code_categorie`, `statut`, `etablissement_sensible`, `cedex` |
| `Student` | `national_id` (INE), `ine_bea`, `elenoet`, `siecle_id` |
| `Parent` | `siecle_id`, `address_department_code` |
| `Teacher` | `epp_id`, `is_epp` |
| `Subject`, `Mef` | `code_nomenclature` (BCN), `code_national` |
| `RefExternalSchool`, `RefCity` | `rne_code`, `insee_code` |
| `MefService`, `Service`, `StudentSpecialtyChoice` | `election_method_id` (modalité d'élection) |

**2. Carrière des enseignants**, généralisable en théorie, mais qu'aucun calcul ne lit →
`base_school_french`. La regrouper ici allège la fiche enseignant ailleurs.

| Sujet | Attributs de `Teacher` |
|---|---|
| Corps et grade | `administrative_group_id`, `administrative_group_entry_date`, `level_id`, `level_entry_date`, `step`, `step_entry_date`, `degree_id`, `recruit_discipline_id` |
| Poste | `function_id`, `support_id`, `support_type_id`, `support_comment`, `affectation_mode_id`, `affectation_date`, `service_mode_id` |
| Inspection | `last_inspection_date`, `last_inspection_note`, `last_inspection_inspector_id` |

**3. Remontée vers STS-web** → `timetable_french`

| Objet | Attributs |
|---|---|
| `Subject`, `Division`, `MefService`, `Service` | `is_excluded_from_sts` |
| `Course` | `is_excluded_from_sts`, `is_exported_to_sts`, `election_method_id` |
| `Modality`, `RefWeightingCoefficient` | `is_sts_compliant` |

**4. Objets entiers** → `base_school_french` : les 11 nomenclatures listées au § 6.2 (académies, modalités
d'élection, corps, supports, fonctions…).

**Renommage prévu au lot 4 :** `RefLevel` devient `RefTeacherRank`. Il contient les grades de carrière (Classe
normale, Hors classe…), et non les niveaux scolaires, qui sont dans `RefGrade`.

| Aujourd'hui | Après |
|---|---|
| Objet `RefLevel`, table `ref_levels` | `RefTeacherRank`, `ref_teacher_ranks` |
| `Teacher.level_id`, `level_entry_date` | `rank_id`, `rank_entry_date` |

`base_school_french` est extrait en version 1.0.0 à l'identique, puis renomme en version 1.1.0. Un script `pre_`
change la table et les colonnes des bases existantes, ainsi que les droits et les filtres enregistrés qui
citent `ref_levels`. Les libellés à l'écran (« Grade ») ne changent pas.

**Français, mais volontairement laissé ailleurs :**

| Quoi | Où | Pourquoi |
|---|---|---|
| HSA, ARE, ARA, pacte, missions particulières, budget TRMD | `timetable_preparation` | Le calcul du TRMD les lit (§ 6.5, point 2) |
| Spécialités du lycée : `Subject.is_specialty`, `RefGrade.specialty_choice_limit`, `StudentSpecialtyChoice` | `base_school` | La notion d'option choisie par l'élève est générale, et sert aussi pour les notes |
| Régime, dispositifs d'accompagnement (PAP, PPS…), liens de parenté, modalités de cours, niveaux | `base_school`, `timetable_base` | Notions générales ; seules leurs *valeurs* sont françaises. Elles vont dans `data/` de `base_school_french`, sauf les modalités de cours, dans `timetable_french`. `timetable_base` fournit seulement la modalité par défaut (`CG`, cours général), sans laquelle on ne peut pas créer de cours |

### 6.4 Code à reprendre

**Imports à retourner (33).** Le module de base ne doit plus connaître celui qui le complète.

| Fichier | Connaît à tort | Solution |
|---|---|---|
| `system_setting.py` (10) | Créneaux, grille, cours | Contrôles ajoutés par `timetable_base` |
| `group.py` (6), `division.py` (3) | `Course`, `ResourceConstraint`, règles de nommage STS | Extensions de `timetable_base` et `base_school_french` |
| `user.py` (4) | Les quatre modèles de personnes | Extension par `base_school` |
| `teacher.py` (4) | `ResourceConstraint`, `TeacherGradePreference`, pas horaire | Extensions de `timetable_base` et `timetable_preparation` |
| `modality.py`, `ref_weighting_coefficient.py` (2) | Protection des valeurs STS | Extension par `timetable_french` |
| `mef.py`, `service.py`, `ref_grade.py` (3) | Pas horaire, `TeacherGradePreference` | Extensions de `timetable_preparation` |
| `wizard_sts_import.py` (1) | Pas horaire | Extension par `timetable_french` |

**Fonctions à déplacer (une cinquantaine) :**

| Où | Contenu | Destination |
|---|---|---|
| `Teacher` (17) | Totaux d'heures, incompatibilités, discipline majeure | `timetable_preparation` |
| | Limites horaires, matière préférée | `timetable_base` |
| `Service` (16) et `MefService` (3) | Durées, répartitions, alignements, effectif réduit : presque tout se déplace d'un bloc | `timetable_preparation` |
| `Course` (4) | Pondération | `timetable_preparation` |
| | Périmètre et conformité STS | `timetable_french` |
| Génération des cours (3) | Copie de « exclu de STS » | `timetable_french` |
| Groupes (4), `Division` (2), `SystemSetting` (2) | Contrôles liés à la grille et aux cours | `timetable_base` |
| `Student` (1), import STS (1) | Notes d'évaluation ; horaire des programmes | `timetable_preparation` ; `timetable_french` |

Les champs recopiés de `MefService` vers `Service` sont aujourd'hui une liste fixe
(`_MEF_SERVICE_MIRROR_FIELDS`). Chaque module devra pouvoir y ajouter les siens.

**Menus.** Les 84 menus se répartissent selon les objets qu'ils affichent :

| Module | Menus |
|---|---|
| `core` | Comptes, groupes et droits, paramètres système |
| `base_school` | Classes, groupes, enseignants, personnels, matières, MEF, élèves, établissements, disciplines, périodes, 6 nomenclatures |
| `base_school_french` | Imports STS et SIECLE, export SIECLE, OMOGEN, 11 nomenclatures |
| `timetable_base` | Grille, salles, matériels, cours, onglets « Vœux » et « Contraintes », grille horaire, 3 nomenclatures |
| `timetable_solver` | Placement, attribution des salles, optimisation |
| `timetable_preparation` | Tableaux des services, TRMD, groupes de spécialité, regroupements d'élèves, 4 assistants, 5 nomenclatures |
| `timetable_french` | Export STS |

Aujourd'hui, les rubriques « Emploi du temps » et « Pré-rentrée » mélangent ces modules : les enseignants et
les classes sont sous « Emploi du temps ». Avec `base_school` seul, ces rubriques n'auraient pas de sens.
**Décidé :** `base_school` crée une rubrique « Établissement » avec ses menus ; `timetable_base` et
`timetable_preparation` créent les rubriques actuelles et y **déplacent** ces menus avec `move`. Quand tout
est installé, l'utilisateur voit exactement le menu d'aujourd'hui, aux mêmes adresses (vérifié par
simulation). Le filtre des menus devra masquer une rubrique devenue vide, ce qu'il ne fait pas aujourd'hui.

**Frontend.** Pour que `base_school` démarre seul, l'interface ne doit plus supposer qu'il existe un emploi du
temps. Aujourd'hui, `App.vue` charge les cours et les créneaux, la page d'accueil est la grille, et l'assistant
de grille horaire se lance tout seul quand il n'y a aucun créneau. La grille et la saisie des vœux rejoindront
un module frontend `timetable_base`, au lot 8.

À répartir également : les champs des écrans (la fiche enseignant en recevra de quatre modules), les données
de `init_db.py` et les tests.

### 6.5 Choix de répartition

Tous validés ; le point 8 reste à faire, et le point 6 est reporté.

| # | Question | Réponse |
|---|---|---|
| 1 | Un ou deux modules français ? | **Deux** : tous les imports dans `base_school_french`, l'export de l'emploi du temps dans `timetable_french` |
| 2 | Le TRMD est lui-même très français (HSA, ARE, ARA, pacte) | **Le laisser dans `timetable_preparation`** : ses calculs lisent ces heures ligne par ligne. Les isoler obligerait à réécrire la synthèse |
| 3 | Salles et sites : `base_school` ou `timetable_base` ? | **`timetable_base`**, car des notes n'en ont pas besoin. Les remonter plus tard serait facile |
| 4 | `Modality` (cours, TP, TD) | **`timetable_base`**, car la notion est générale, même si seul STS l'utilise aujourd'hui |
| 5 | Pondération des heures | **`timetable_preparation`**, car elle ne sert qu'au calcul des services, et à STS |
| 6 | `Subject.is_etp` (« Matière ETP ») est saisissable dans l'écran Matières, mais aucun calcul ne le lit | **Le garder** dans `timetable_preparation`, tel quel. Son effet sur le TRMD est un point ouvert de [spec.md](../spec.md), à régler plus tard, hors de ce chantier |
| 7 | Savoir **qui enseigne quoi à quelle classe** sans emploi du temps | **`Service` et `MefService` dans `base_school`** |
| 8 | L'import STS ignore aujourd'hui les services rattachés à un **groupe** (langues, options) | À compléter avant un module de notes : sans cela, ces enseignements n'auraient pas d'enseignant |

## 7. Étapes

Chaque lot laisse l'application fonctionnelle, la suite de tests au vert, et la comparaison à la référence
(§ 7.1) **sans aucun écart non accepté**. Cette condition s'ajoute à celles de la dernière colonne.

| Lot | Contenu | Terminé quand |
|---|---|---|
| **0. Référence** | Ordre des champs stabilisé, outil de comparaison, enregistrement de l'état actuel (§ 7.1) | Deux enregistrements successifs, après redémarrage, sont identiques |
| **1. Mécanisme** | Manifeste, chargement ordonné, `ModelExtension`, contrôles, `hooks.py` et `routes.py`, fonction `_()` ; assemblage de `ui.json` (bibliothèque JSONPath, `id` manquants, champs uniformisés) et des rapports (blocs plus fins) | Un module de test étend un modèle, un écran et un rapport. Sans module, rien ne change |
| **2. Bases existantes** | `ir_modules`, `sync`, scripts d'installation et de mise à jour, `data/`, droits avec origine et reprise des droits existants, modules extraits, liste dans `instance.yaml` | Une base créée avant le module est mise à niveau, en SQLite **et** PostgreSQL, sans rejouer son installation |
| **3. Pilote `timetable_french`** | Export et audit STS, avec leurs attributs, écrans et tests | L'application démarre et passe ses tests avec et sans le module |
| **4. `base_school_french`** | SIECLE, import STS, identifiants nationaux, carrière, renommage de `RefLevel` (§ 6.3) ; clés de paramètres déclarées par les modules | Idem ; la fiche élève s'affiche sans ses champs français |
| **5. `timetable_preparation`** | Horaires des services, TRMD, assistants de rentrée | Idem ; on saisit des cours et des services sans horaires |
| **6. Frontend** | Registre de panneaux et de widgets, `frontend_depends`, vérification au démarrage | Un panneau de module s'affiche sans modifier `App.vue` |
| **7. `timetable_solver`** | Moteurs, assistants, routes et partie frontend | Sans le module, on place les cours à la main ; avec lui, rien ne change |
| **8. `base_school` et `timetable_base`** | Séparer les deux derniers blocs, backend et frontend ; retourner les dépendances restantes du § 2.2 ; répartir les menus (§ 6.4) ; déplacer les fichiers | `base_school` démarre seul, interface comprise ; avec tous les modules, le menu est identique à aujourd'hui ; le test d'architecture passe |
| **9. Traductions** | Champ `User.language`, schéma traduit, `_()` et `_t()` sur l'existant, corrections du § 5.8, `.po` du socle et des modules | Deux utilisateurs d'une même base voient l'un le français, l'autre l'anglais, écrans et rapports compris |
| **10. Activation par base** *(non urgent)* | Colonne `active` dans `ir_modules`, réglage dans la console d'administration ; écrans, schéma, API et rapports selon la base (§ 4) | Deux bases d'une même instance affichent des modules différents ; l'API d'un module inactif répond par un refus |
| **11. Langue du destinataire** *(non urgent)* | Champ `document_language` sur les personnes, `language_field` sur les rapports | Un seul PDF contient une page en français et une page en anglais, selon le destinataire |
| Plus tard | `purge`, autres langues | Selon les besoins |

**Pourquoi cet ordre ?** On détache d'abord les modules dont personne ne dépend, puis on remonte vers la
base. À chaque lot, ce qui n'est pas encore détaché reste un bloc unique, nommé provisoirement
`timetable_base` : l'application fonctionne donc toujours. Un module extrait tôt dépend de ce bloc, et ses
`depends` s'affinent au fil des lots. Chaque lot retourne les dépendances (§ 2.2 et 6.4) qui concernent le
module extrait, et emporte ses données initiales, ses droits, ses menus et ses tests.

**Pourquoi traduire en dernier ?** Chaque texte doit aller dans le `.po` de son module : mieux vaut
que les modules soient stabilisés. L'anglais valide le mécanisme ; l'espagnol, le portugais, l'italien et
l'allemand, prévus par la feuille de route, ne demanderont ensuite que des fichiers `.po`.

**Point d'arrêt possible après le lot 3.** On aura alors un mécanisme complet côté backend et un
module réel. C'est le bon moment pour décider de la suite.

### 7.1 Garantir l'isofonctionnalité

Le principe du § 1 n'a de valeur que s'il est **mesuré**. Avant toute modification (lot 0), un outil enregistre
l'état de l'application sur une base de démonstration. À la fin de chaque lot, il recommence avec tous les
modules et compare. La moindre différence fait échouer le contrôle.

| Ce qu'on enregistre | Ce que cela garantit |
|---|---|
| Schéma complet de l'API : champs, **ordre**, libellés, types, obligatoire ou non, options | Le contenu de tous les écrans, y compris ceux construits automatiquement |
| Menus et panneaux reçus par un administrateur, un consultant et un utilisateur sans droit | Menus, adresses, filtrage, lecture seule |
| Table des droits : groupe, objet, permissions, domaine | Les droits, ligne par ligne |
| Assistants et actions : étapes, champs, boutons, ordre | Les parcours guidés |
| Contenu d'une base neuve et d'une base de démonstration, table par table | Les données initiales |
| Base ancienne mise à niveau, comparée à elle-même avant | Aucune donnée perdue ni modifiée |
| **Captures d'écran** de chaque page et de chaque assistant, comparées pixel à pixel | Le rendu graphique |
| Rapports en HTML, fichiers STS et SIECLE exportés | Les documents et échanges |
| Problème envoyé au solveur et score obtenu, à données fixes | Les calculs |

Les tests existants sont un second filet : ils peuvent être **déplacés**, mais leurs vérifications ne sont
pas modifiées. Les captures s'appuient sur Playwright, déjà utilisé pour les tests et la documentation.

**Ce que le découpage aurait changé sans cette règle** (vérifié dans le code) :

- **L'ordre des champs.** Les écrans non décrits suivent l'ordre du modèle. Les champs passés dans un autre
  module seraient partis à la fin de 10 écrans : établissements, matières, classes, MEF, élèves,
  établissements extérieurs. D'où `info={"after": …}` (§ 5.3). Même règle pour les listes liées, les actions,
  les rapports et les paramètres système.
- **Les champs obligatoires**, qui seraient apparus facultatifs (§ 6.2).
- **La colonne `module`**, qui se serait affichée dans l'écran des groupes (§ 5.6).

**À corriger d'abord, au lot 0 :** pour 10 objets (dont cours, classes, enseignants, élèves et services),
l'ordre des champs *calculés* change au hasard à chaque démarrage du serveur, car il provient d'un ensemble
non ordonné (`_extra_fields`, dans [base.py](../../backend/app/models/base.py)). Il faut le fixer, dans l'ordre
de définition, pour disposer d'une référence stable.

**Écarts acceptés :**

| Écart | Visible par l'utilisateur ? |
|---|---|
| `RefLevel` devient `RefTeacherRank` (lot 4) : noms techniques et adresse d'API ; dans une base neuve, la ligne de droits de cet objet change de rang (ordre des noms techniques) | Non : même écran, même adresse de page, mêmes droits |
| Codes nationaux (`uai`, `code_nomenclature`, `code_national`) facultatifs en base (lot 4, § 6.2) | Non : toujours exigés par le module et publiés comme obligatoires |
| Valeur par défaut en base sur douze colonnes obligatoires passées dans `timetable_preparation` (lot 5, § 6.2) et sur `Subject.pedagogic_weight`, passé dans `timetable_base` (lot 8), identique au défaut applicatif | Non |
| Table `ir_modules`, colonne `module`, colonnes devenues facultatives en base | Non |
| Ligne `modules` ajoutée dans `instance.yaml` | Non : ajoutée par la mise à jour |
| Réglages du calcul dans la section `timetable_solver:` d'`instance.yaml` (lot 7) ; anciens noms `SOLVER_*` et `server.shutdown_solver_timeout_seconds` toujours lus ; le message de refus au démarrage (moteur Timefold en mode client) cite les nouveaux noms, suivis des anciens | Administrateur seulement : texte d'une erreur de configuration |
| Au chargement de la page, les modules frontend sont activés avant le premier chargement des données (une requête `GET /api/ui/modules` les précède) (lot 7) | Non : mêmes écrans, une fraction de seconde de délai au premier affichage |
| Correction demandée (après le lot 7) : en mode serveur (`execution_mode: server`), l'aide au placement interroge `GET /api/timetable/courses/{id}/heatmap` ; elle n'affichait rien depuis l'arrivée du mode client, bien avant le lot 0 | Oui, en mode serveur seulement : la grille se colore de nouveau |
| Correction demandée (après le lot 8) : la saisie d'un vœu sur la grille des vœux s'enregistre de nouveau ; la requête partait sans l'en-tête de la base (`fetch` brut au lieu d'`apiFetch`) et le serveur la refusait (428), depuis le passage à plusieurs bases, bien avant le lot 0 | Oui : le vœu posé est enregistré |
| Colonne `users.language` (lot 9), langue choisie par l'utilisateur, privée | Non : absente de l'API et des écrans |
| Colonne `ir_modules.active` et deux routes de la console d'administration (lot 10) : modules activés dans une base | Administrateurs seulement : bouton « Modules » dans la console ; avec tous les modules actifs, l'application est identique |
| Champ « Langue pour les documents » (`document_language`) sur les enseignants, personnels, élèves et responsables (lot 11) — accepté par l'utilisateur le 18 décembre 2026 | Oui : un champ de plus dans ces formulaires (en fin du groupe « Données administratives » pour les enseignants, en dernier ailleurs). Vide, rien ne change dans les documents |

**Lots 9 à 11.** Ils apportent de vraies nouveautés. Celles-ci ne changent rien tant qu'on ne s'en sert pas :
une installation en français, où tous les modules sont actifs, reste identique à la référence.

### 7.2 Risques

| Risque | Parade |
|---|---|
| `ModelExtension` dépend de détails de CPython et SQLAlchemy | Code isolé dans un fichier, testé ; repli possible sur l'enveloppe explicite sans changer la structure des modules |
| Comportement plus difficile à suivre, réparti sur plusieurs fichiers | Commande qui liste, pour un modèle, les extensions appliquées et leur ordre |
| Mise à niveau ratée d'une base | Sauvegarde préalable ; scripts destructifs toujours manuels |
| Écart involontaire avec l'application actuelle | Comparaison automatique à la référence, à chaque lot (§ 7.1) |
| Interface qui suppose partout un emploi du temps | Travail regroupé au lot 8, le plus lourd ; s'arrêter au lot 7 laisse une application complète |
| Modularité pour elle-même | Un module n'est créé que s'il peut être **absent** d'une installation réelle, ou s'il isole un nouveau lot |

### 7.3 Avancement

| Lot | État | Notes |
|---|---|---|
| 0. Référence | Terminé | Outil `backend/tools/iso_reference.py` ([architecture.md § 28.A](../architecture.md)) ; deux ordres aléatoires fixés ; référence dans `logs/iso_reference/lot0/` |
| 1. Mécanisme | Terminé | [architecture.md § 28.B](../architecture.md). Bloc provisoire `timetable_base` (porte le `ui.json` complet et les rapports). Écart au plan, pour l'isofonctionnalité : les 37 champs écrits `"name"` ne sont pas réécrits dans le fichier ; ils sont normalisés en `{ "key": … }` en interne et repris tels quels en sortie. De même, les `id` donnés aux 47 onglets et groupes ne sortent pas de l'API |
| 2. Bases existantes | Terminé | [architecture.md § 28.C](../architecture.md). `ir_modules` est une table technique (pas un modèle) : invisible de l'API et des droits. Testé en SQLite et PostgreSQL. `instance.yaml` local complété par `ensure-config` (copie de l'original dans `logs/instance.yaml.avant-lot2`) |
| 3. Pilote `timetable_french` | Terminé | [architecture.md § 28.D](../architecture.md). L'import STS (et son extension par `timetable_french` pour l'horaire hebdomadaire) attend le lot 4, avec `base_school_french`. `pytest.ini` ajouté pour les tests de modules |
| 4. `base_school_french` | Terminé | [architecture.md § 28.E](../architecture.md). Fait : nomenclatures, attributs, règles de nommage STS, imports et exports, données, codes nationaux facultatifs en base (migration testée en SQLite et PostgreSQL). Renommage de `RefLevel` en `RefTeacherRank` fait (v1.1.0, migration testée). Clés de paramètres déclarées par les modules ([§ 28.I](../architecture.md)) ; le type de saisie reste recopié dans le frontend. Vingt fichiers de tests ignorés sans le module (données de départ à scinder) |
| 5. `timetable_preparation` | Terminé | [architecture.md § 28.F](../architecture.md). Douze colonnes reçoivent une valeur par défaut en base (migration testée en SQLite et PostgreSQL) ; ancres de repli pour l'ordre des champs et des menus |
| 6. Frontend | Terminé | [architecture.md § 28.G](../architecture.md). Modules annoncés par `GET /api/ui/modules` (hors schéma publié, `whoami` inchangé) ; aucun module n'a encore de dossier frontend |
| 7. `timetable_solver` | Terminé | [architecture.md § 28.H](../architecture.md). Moteurs déplacés dans le module (`models/`, code Rust compris ; scripts de compilation, d'installation et du paquet Windows adaptés ; binaire WebAssembly identique). Réglages dans la section `timetable_solver:` d'`instance.yaml`, anciens noms toujours lus (`core/modules/instance_config.py`). Module frontend `timetable_solver` : couche de progression, suivi des calculs, calcul dans le navigateur, aide au placement, score, par deux nouveaux points d'extension du registre (`overlays`, `setup`). Vérifié dans le navigateur avec et sans le module |
| 8. `base_school` et `timetable_base` | Terminé | [architecture.md § 28.J](../architecture.md). Bloc scindé en `base_school` et `timetable_base`, fichiers déplacés (modèles, assistant de grille, rapports et gabarits, routes `/api/timetable/*`) ; attributs de l'emploi du temps ajoutés par extensions (place « avant » ajoutée au mécanisme) ; rubrique « Établissement » et menus déplacés par `move` (menu identique à la référence) ; `base_school_french` ne dépend plus que de `base_school` ; suite de tests avec `base_school` seul ; interface vérifiée dans le navigateur avec `base_school` seul. Écart : `ClassPartLink` reste dans `base_school`. Grille, saisie des vœux et Fiche T sorties d'`App.vue` vers le module frontend `timetable_base` (nouveaux branchements de l'hôte, panneaux « page ») |
| 9. Traductions | Terminé, sauf un point | [architecture.md § 28.L](../architecture.md). `User.language` (privé, choisi depuis le menu du compte), langue de la requête (navigateur, compte, instance) ; catalogues `.po` séparés, serveur et interface, pour le socle et pour chaque module ; Babel côté serveur (commande `extract`), vue3-gettext côté interface (`$gettext`, `npm run i18n:extract`) ; pluriels, contextes, formats des heures, durées, dates et nombres ; traduction à la sortie des menus, du schéma, des actions, des messages d'erreur et des valeurs livrées ; rapports dans la langue de celui qui imprime ; anglais traduit automatiquement, **à relire**. **Reste** : les textes français enregistrés en base (nom d'un cours composé). Babel, vue3-gettext et catalogues séparés : mise en place du 18 décembre 2026, [archive/plan_traductions.md](plan_traductions.md) |
| 10. Activation par base | Terminé | [architecture.md § 28.M](../architecture.md). Colonne `ir_modules.active` (montée de `base_school` en 1.2.0) ; menus, schéma, droits, API, écritures, actions et rapports selon les modules actifs de la base ; réglage dans la console d'administration (bouton « Modules »), sans redémarrage. Limite du § 4 : une méthode qu'un module ajoute à un modèle partagé reste active partout ; les valeurs de paramètres système d'un module inactif restent listées |
| 11. Langue du destinataire | Terminé | [architecture.md § 28.O](../architecture.md). `document_language` sur `Teacher`, `NonTeachingStaff`, `Student`, `Parent` (montée de `base_school` en 1.3.0) ; `ReportDef.language_field`, contrôlé au démarrage ; emplois du temps d'un enseignant et d'un personnel rédigés page par page dans la langue du destinataire, en-tête « Édité le… Page » compris. Non fait : un chemin vers plusieurs destinataires (une page pour chacun), refusé au démarrage — aucun rapport n'en a besoin |
| Plus tard : `purge` | Terminé | [architecture.md § 28.N](../architecture.md). `python -m backend.app.core.modules purge <module> --db <base> [--yes]` : module retiré de l'instance et constaté par la base, sauvegarde gardée, restauration en cas d'échec ; tables, colonnes ajoutées, droits, groupes, paramètres système et ligne d'`ir_modules`. Les lignes livrées dans les tables des autres modules restent. Testé en SQLite et PostgreSQL |

## 8. Décisions prises

- modules communs à toute l'instance, avec masquage par base plus tard (option B, § 4) ;
- seuls les modules listés dans `instance.yaml` sont chargés ; par défaut, ils y figurent tous (§ 5.2) ;
- ajouts automatiques et scripts par module, sans Alembic (§ 5.4) ;
- le solveur est un module dédié (§ 5.9) ;
- découpage en `base_school`, `timetable_base`, `timetable_solver`, `timetable_preparation` et modules
  français (§ 6) ;
- pas de modules tiers avec leurs propres composants graphiques pour l'instant (§ 5.10) ;
- traductions incluses dans le chantier, socle compris, avec une langue par utilisateur ; plus tard, la langue
  du destinataire pour les documents (§ 5.8) ;
- tout le code Python d'un module va dans `models/`, sauf les noms réservés, avec un `__init__.py` par
  dossier (§ 5.1) ;
- `SystemSetting` reste dans le socle (§ 5.12) ;
- écrans modifiés par JSONPath, avec une forme courte en raccourci (§ 5.5) ;
- modèles étendus par couches et `super()`, plutôt que par une enveloppe explicite (§ 5.3) ;
- premier module extrait : `timetable_french`, par l'export STS (§ 7) ;
- **isofonctionnalité stricte** avec tous les modules, contrôlée à chaque lot (§ 1 et 7.1) ;
- répartition des objets et attributs (§ 6.2 à 6.5), et renommage de `RefLevel` en `RefTeacherRank` ;
- menus : rubrique « Établissement » dans `base_school`, menus actuels reconstitués par `move`
  (§ 6.4) ;
- première langue ajoutée : l'anglais, traduit automatiquement puis relu par une personne (lot 9).

## Annexe A — Ce qui n'a pas été vérifié

- Les prototypes ont tourné sur **SQLite** seulement. `ALTER TABLE` sur PostgreSQL reste à tester au
  lot 2, de même que la règle `ON DELETE` des clés étrangères ajoutées après coup : elle n'est pas
  réapparue à la relecture du schéma SQLite. La suppression en cascade est de toute façon faite par
  l'application.
- La bibliothèque JSONPath : aucune n'a été essayée. Les opérations sur les menus ont été simulées à la main sur
  une copie de `ui.json`.
- Le découpage en modules a été contrôlé **sur le code** (clés étrangères, relations, imports), jamais exécuté :
  `base_school` n'a pas encore démarré seul.
- Le code du frontend n'a pas été analysé champ par champ comme celui du backend.
- L'ajout d'un champ dans une étape d'assistant, et le comportement en usage réel dans le navigateur.
- La vérification des types (`vue-tsc`) sur un module frontend.
- Les volumes de code annoncés pour les options B et C sont des estimations, pas des mesures.

## Annexe B — Sources

Odoo 18.0, code source : [`modules/loading.py`](https://github.com/odoo/odoo/blob/18.0/odoo/modules/loading.py),
[`module.py`](https://github.com/odoo/odoo/blob/18.0/odoo/modules/module.py),
[`registry.py`](https://github.com/odoo/odoo/blob/18.0/odoo/modules/registry.py),
[`migration.py`](https://github.com/odoo/odoo/blob/18.0/odoo/modules/migration.py),
[`models.py`](https://github.com/odoo/odoo/blob/18.0/odoo/models.py),
[`ir_module.py`](https://github.com/odoo/odoo/blob/18.0/odoo/addons/base/models/ir_module.py),
[`ir_model.py`](https://github.com/odoo/odoo/blob/18.0/odoo/addons/base/models/ir_model.py),
[`template_inheritance.py`](https://github.com/odoo/odoo/blob/18.0/odoo/tools/template_inheritance.py).

Odoo 18.0, documentation :
[manifeste](https://www.odoo.com/documentation/18.0/developer/reference/backend/module.html),
[ORM](https://www.odoo.com/documentation/18.0/developer/reference/backend/orm.html),
[vues](https://www.odoo.com/documentation/18.0/developer/reference/user_interface/view_records.html),
[sécurité](https://www.odoo.com/documentation/18.0/developer/reference/backend/security.html),
[rapports](https://www.odoo.com/documentation/18.0/developer/reference/backend/reports.html),
[traductions](https://www.odoo.com/documentation/18.0/developer/howtos/translations.html),
[assets](https://www.odoo.com/documentation/18.0/developer/reference/frontend/assets.html).
