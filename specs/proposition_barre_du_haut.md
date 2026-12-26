# Barre du haut : aide, forum, compte et choix de la base — proposition

*Statut : proposition du 26 décembre 2026, **rien n'est décidé ni implémenté**. Maquettes dans
[barre_du_haut/](barre_du_haut/) (`maquettes.html`, images `m0` à `m6`, recapture :
`node specs/barre_du_haut/capture.mjs`). Une fois les choix arrêtés, le fonctionnel rejoindra
`spec.md`, les mécanismes `architecture.md`, et ce document `archive/`.*

## 1. Le besoin

1. Un accès à **l'aide en ligne** et au **forum** depuis l'application, en haut à droite.
2. Revoir l'**emplacement des boutons** de la barre du haut, y compris sur téléphone.
3. Si possible, **choisir l'une de ses bases** dans une liste déroulante qui affiche l'établissement,
   l'année scolaire et le nom de la base (le « projet »).

## 2. Ce qui ne va pas aujourd'hui

![État actuel](barre_du_haut/m0-etat-actuel.png)

La barre (`NotebooksTree.vue`) aligne : éléments des modules (Assistant IA), thème, base, console
d'administration (si admin), compte.

- Le **thème** fait défiler trois états avec une seule icône, et occupe une place permanente pour un
  réglage qu'on change une fois.
- La **base** affiche son nom technique (`timetable`), ni l'établissement ni l'année ; un clic quitte
  l'écran pour la page `/select-database`.
- La **roue crantée** de la console d'administration a le même pictogramme que la rubrique
  « Paramètres » du menu.
- La **langue** prend une ligne par langue dans le menu du compte.
- Sur **téléphone**, six cibles de 44 px laissent ~80 px au titre de l'écran : impossible d'ajouter
  deux boutons de plus sans regrouper.

## 3. Trois propositions

| | A. Ajout minimal | **B. La base en tête du menu** (recommandée) | C. La base en haut à droite |
|---|---|---|---|
| Barre du haut (ordinateur) | Assistant · Aide · Base · Compte | Assistant · Aide · Compte | Assistant · Aide · Base · Compte |
| Barre du haut (téléphone) | 3 boutons, base dans le compte | 3 boutons, base dans le tiroir | 3 boutons, base dans le compte |
| Changer de base | page `/select-database` (inchangé) | liste déroulante | liste déroulante |
| Libellé de la base | établissement · année | établissement, année, nom | établissement · année |
| Travaux | frontend seul | frontend + route enrichie + paramètre | idem B |

**A** ([m1](barre_du_haut/m1-proposition-a.png)) ajoute un bouton **Aide** et range thème, langue et
console dans le menu du compte. Le bouton de base garde son comportement mais affiche l'établissement
et l'année de la base courante.

**B** ([m2](barre_du_haut/m2-proposition-b.png)) place le **sélecteur de base en tête du menu
latéral**, comme l'espace de travail de Slack ou Notion : il dit où l'on travaille, au-dessus de ce
qu'on y fait. Il reste visible menu replié (pastille aux initiales) et apparaît en premier dans le
tiroir sur téléphone. La barre du haut ne garde que trois boutons et ne dépend plus de la longueur du
nom de l'établissement.

**C** ([m3](barre_du_haut/m3-proposition-c.png)) garde la base en haut à droite, à la manière du choix
de société d'Odoo. Elle ne déplace rien, mais un nom d'établissement long doit être tronqué (sous
1024 px, il ne reste que la pastille) et, sur téléphone, la base part dans le menu du compte, où l'on
ne pense pas à la chercher.

**Recommandation : B**, livrable en deux temps — d'abord ce qu'elle partage avec A (menu Aide, menu du
compte réorganisé, libellé lisible de la base courante), ensuite le sélecteur déroulant.

## 4. Éléments communs

### 4.1. Le menu « Aide » ([m4](barre_du_haut/m4-menu-aide.png))

- **Aide sur cet écran** : lien vers la section du guide qui traite l'écran courant. Une clé `help`
  facultative sur les entrées de `ui.json` (ex. `"help": "school-head-guide#8-construire-lemploi-du-temps-étape-5"`),
  héritée de la rubrique parente ; ligne absente si aucune. Les ancres sont celles du site (titres de
  `user_doc/`, calculées comme GitHub, voir `site/.vitepress/config.mts`). Un test vérifie que chaque
  ancre citée existe.
- **Guide de l'utilisateur**, **Comment le logiciel calcule** (sur téléphone : **Sur tablette et
  téléphone**), **Forum d'entraide**, **Nouveautés**.
- Pied du menu : version et base courante, bouton « Copier » pour coller ces informations dans un
  message du forum (la version de l'application n'est aujourd'hui exposée nulle part à l'interface).
- Adresses dans la **configuration de l'instance** (`help.guide_url`, `help.forum_url`,
  `help.news_url`), par défaut `https://skolastix.app/guide/<version>/` et
  `https://skolastix.discourse.group/` ; une adresse vide masque sa ligne, tout vide masque le bouton
  (instance sans accès à Internet).
- Liens ouverts dans un nouvel onglet, signalés par l'icône et dans le nom accessible (RGAA 13.2).
- Libellé « Aide » visible sur ordinateur, icône seule sous 1024 px. Raccourci facultatif : `?`.

### 4.2. Le menu du compte ([m5](barre_du_haut/m5-menu-compte.png))

En-tête nom et adresse ; **Apparence** (Clair, Sombre, Contrasté — le thème `strict`) et **Langue** en
boutons radio ; Notifications, Installer l'application, Changer mon mot de passe (mêmes conditions
d'affichage qu'aujourd'hui) ; **Console d'administration** à part, icône bouclier ; Se déconnecter.
Le bouton du compte devient une pastille aux initiales.

### 4.3. Ordre et points de rupture

De droite à gauche, du plus personnel au plus général : compte · (base, en C) · aide · éléments des
modules. Libellés sous forme d'icône seule sous 1024 px (règle actuelle) ; sur téléphone (< 640 px),
trois cibles de 44 px, le titre retrouve ~190 px. Les règles restent dans le CSS du composant partagé
(voir la règle « pas de `isPhone` dans les écrans »).

## 5. Le sélecteur de base ([m6](barre_du_haut/m6-selecteur-bases.png))

### 5.1. Contenu

Bases regroupées par **établissement** (nom, UAI ; plusieurs noms pour une cité scolaire), puis une
ligne par base : **année scolaire** (`SCHOOL_YEAR`, affichée « 2026-2027 ») et **nom de la base**.
Pastille aux initiales de l'établissement, colorée selon l'état de la base quand il est connu
(en service, en préparation, archivée) : on ne modifie pas l'année suivante par mégarde. Recherche
au-delà de 7 bases ; « Toutes mes bases… » ouvre la page actuelle, enrichie des mêmes libellés.

### 5.2. Ce qu'il faut construire

| Morceau | Travail | Ampleur |
|---|---|---|
| `GET /api/instance/my-databases` | renvoyer des objets `{slug, schools, school_year, label}` au lieu de noms. Sans catalogue, lecture dans chaque base, comme `databases_for_identity` le fait déjà (même coût O(n) assumé) ; plus tard, lecture dans le catalogue d'instance (lot 3 du plan de montée en charge), qui connaît aussi l'état | moyenne |
| Nom de la base | **n'existe pas** : nouveau paramètre système (ex. `DATABASE_LABEL`, socle), modifiable par l'administrateur de la base ; à défaut, le nom technique | petite |
| État de la base | seulement avec le catalogue (lot 3) ; sans lui, pas de pastille d'état | — |
| Composant sélecteur | liste déroulante (Floating UI, comme les autres menus), clavier et lecteur d'écran (`listbox`) | moyenne |
| Changement de base | garde des modifications non enregistrées (`UnsavedChangesDialog`) ; rechargement sur la même rubrique sans la fiche ouverte ; conversation de l'assistant vidée | petite |
| **Base par onglet** | voir 5.3 | moyenne |
| Page `/select-database` | mêmes libellés | petite |

### 5.3. Deux limites à connaître

- **Comptes locaux** : le mot de passe vit dans une base ; une identité locale n'a accès qu'à elle
  (`databases_for_identity`). Le sélecteur ne lui sert à rien et doit le dire. Il est utile aux
  identités fédérées (ENT, OpenID), qui ont un compte dans plusieurs bases.
- **Plusieurs onglets** : la base choisie est un cookie (`skolastix_db`) commun à tous les onglets et
  relu à chaque requête. Avec un changement en un clic, un onglet resté ouvert sur l'ancienne base
  écrirait dans la nouvelle sans que rien ne change à l'écran. Avant le sélecteur, il faut mémoriser
  la base **par onglet** (`sessionStorage`, en-tête `X-Skolastix-Database` posé depuis l'onglet, le
  cookie ne servant qu'à ouvrir un nouvel onglet), ou au minimum détecter le changement au retour sur
  l'onglet et bloquer l'enregistrement derrière un bandeau « Revenir à cette base ». Ce risque existe
  déjà aujourd'hui avec la page de choix ; le sélecteur le rend fréquent.

## 6. Questions ouvertes

1. Proposition retenue : A, B ou C ?
2. Le « nom du projet » est-il bien un **libellé de la base** (« Emploi du temps », « Essai
   demi-groupes ») ? Ou désigne-t-il les futures versions d'emploi du temps *à l'intérieur* d'une
   base (`reflexion_annees_versions_edt_quotidien.md`, § 5) — auquel cas il n'a pas sa place dans ce
   sélecteur ?
3. Qui renseigne ce nom : l'administrateur de la base (Paramètres) ou le super-administrateur
   (console, à la création) ?
4. Lien « Nouveautés » et pied de menu « version · base » : à garder ?
