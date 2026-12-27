# Barre du haut : aide, forum, compte et choix de la base — proposition

*Statut : **terminé**. Proposition du 26 décembre 2026, proposition B retenue le jour même (décisions
au § 6), implémentée le 27 décembre 2026. Le fonctionnel est dans `spec.md` (« Barre du haut, aide et
choix de la base »), les mécanismes dans `architecture.md` (§ 15.AP et § 16.H) ; les restes sont dans
`roadmap.md` (lot 10). Maquettes dans [barre_du_haut/](barre_du_haut/) (`maquettes.html`, images `m0`
à `m6` et `m5b`, recapture : `node specs/archive/barre_du_haut/capture.mjs`).*

Livraison (ordinateur, téléphone) :

![Livraison](barre_du_haut/livraison.png)

**Écarts entre la proposition et la livraison** :

- le menu « Aide » ne propose plus « Comment le logiciel calcule » (décision du 27 décembre) ;
- la clé des menus s'appelle `guide`, pas `help` : `help` est déjà une clé de texte traduite (bulles
  d'aide des champs) ;
- le thème choisi est mémorisé sur l'appareil ;
- en plus du bandeau, chaque onglet envoie toujours sa propre base au serveur (base de l'onglet,
  `architecture.md` § 16.H) : un onglet resté ouvert continue de lire sa base, et le bandeau bloque
  ses enregistrements tant que l'utilisateur n'y est pas revenu ;
- les pastilles d'état des bases (en service, en préparation, archivée) attendent le catalogue
  d'instance : sans lui, la pastille garde la couleur d'accent.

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

| | A. Ajout minimal | **B. La base en tête du menu** (retenue) | C. La base en haut à droite |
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

**B est retenue**, livrable en deux temps — d'abord ce qu'elle partage avec A (menu Aide, menu du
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
  message du forum. La version de l'application n'est aujourd'hui exposée nulle part à l'interface :
  il faudra l'exposer.
- Adresses (`https://skolastix.app/guide/<version>/`, `https://skolastix.discourse.group/`, page des
  nouveautés) dans **une seule constante du frontend**, sans réglage d'instance. Elles ne figurent
  aujourd'hui nulle part ailleurs dans l'application ; seul le site public déclare sa propre
  `FORUM_URL` (`site/.vitepress/config.mts`), qui doit importer la constante du frontend plutôt que de
  la recopier.
- Liens ouverts dans un nouvel onglet, signalés par l'icône et dans le nom accessible (RGAA 13.2).
- Libellé « Aide » visible sur ordinateur, icône seule sous 1024 px. Raccourci facultatif : `?`.

### 4.2. Le menu du compte ([m5](barre_du_haut/m5-menu-compte.png))

En-tête nom et adresse ; **Apparence** (Clair, Sombre, Contrasté — le thème `strict`) en boutons
radio ; **Langue** en sous-menu ; Notifications, Installer l'application, Changer mon mot de passe
(mêmes conditions d'affichage qu'aujourd'hui) ; **Console d'administration** à part, icône bouclier ;
Se déconnecter. Le bouton du compte devient une pastille aux initiales.

**Langue : un sous-menu** ([m5b](barre_du_haut/m5b-langue.png)), qui tient avec 2 comme avec 20
langues. La ligne « Langue » montre la langue courante et ouvre la liste à côté du menu sur
ordinateur, **à la place** du menu sur téléphone (ligne « ‹ Langue » pour revenir). Ouverture au
clic, à Entrée ou à →, jamais au seul survol ; ← ou Échap ramène à la ligne « Langue ».
`role="menu"` et `menuitemradio`, `aria-checked` sur la langue courante, attribut `lang` sur chaque
nom. Chaque langue est écrite dans sa propre langue (« Deutsch »), puis en français. Champ de
recherche en tête au-delà d'une quinzaine de langues. Écartées : la liste déroulante avec recherche
et la fenêtre « Préférences ».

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
| Nom de la base | **n'existe pas** : nouveau paramètre système (ex. `DATABASE_LABEL`, socle), saisi par celui qui crée la base (console d'administration, aujourd'hui le super-administrateur ; plus tard « Préparer l'année suivante ») et modifiable par ceux qui ont ce même droit ; à défaut, le nom technique | petite |
| État de la base | seulement avec le catalogue (lot 3) ; sans lui, pas de pastille d'état | — |
| Composant sélecteur | liste déroulante (Floating UI, comme les autres menus), clavier et lecteur d'écran (`listbox`) | moyenne |
| Changement de base | garde des modifications non enregistrées (`UnsavedChangesDialog`) ; rechargement sur la même rubrique sans la fiche ouverte ; conversation de l'assistant vidée | petite |
| Bandeau « autre onglet » | voir 5.4 | petite |
| Comptes locaux | une seule base, et le menu le dit (§ 5.3) | petite |
| Page `/select-database` | mêmes libellés | petite |

### 5.3. Comptes locaux

Un compte local (adresse et mot de passe) vit dans **une** base : la session ne vaut que pour elle
(`InstanceSession.db_slug`, `databases_for_identity`). On ne peut pas en déduire que la même adresse
désigne la même personne dans une autre base : c'est précisément la faille corrigée par `db_slug`
(commentaire dans `instance_session.py`). L'administrateur d'une base A peut y créer un compte local
à l'adresse d'un utilisateur de la base B, lui donner un mot de passe qu'il connaît et, si l'adresse
suffisait, ouvrir la base B sous cette identité. L'adresse n'est pas prouvée : c'est l'administrateur
de A qui l'écrit.

Le sélecteur pose aussi une question de montée en charge, distincte et commune à tous les comptes :
trouver ses bases sans ouvrir les milliers de bases d'une grande instance. Elle concerne déjà les
identités fédérées (`databases_for_identity` ouvre une session par base) et relève du catalogue
d'instance (lot 3 du plan de montée en charge), quelle que soit l'option retenue ici.

**Option 3, retenue : un compte local ne voit que sa base.** Le sélecteur sert aux identités
fédérées (ENT, OpenID). Pour un compte local, il n'affiche que la base ouverte, avec ce message :
« Votre mot de passe ne vaut que pour cette base. Pour en ouvrir une autre, déconnectez-vous et
connectez-vous avec le compte de cette base. » Aucun travail côté serveur, rien ne change pour la
sécurité.

**Option 2 maison, pour plus tard : un fournisseur d'identité local au niveau de l'instance.** Si des
utilisateurs en comptes locaux doivent passer souvent d'une base à l'autre, leurs comptes sortent
des bases et vivent au niveau de l'instance ; ils se comportent alors comme des comptes ENT (une
identité, un mot de passe, des comptes dans plusieurs bases). Les briques du compte local existent et
se réutilisent : réinitialisation par e-mail (`password_reset_token.py`), plancher anti-force brute
(`core/rate_limit.py`), robustesse du mot de passe, changement forcé. La double authentification
manque dans les deux cas. Ce qui coûte vraiment :

1. **Qui gère le compte** : l'administrateur d'une base ne doit plus pouvoir poser de mot de passe
   (sinon la faille revient). Il ouvre l'accès à sa base par **invitation par e-mail**, et la personne
   choisit son mot de passe grâce au lien reçu. Le pré-appariement « en attente » existe, mais il est
   aujourd'hui volontairement refusé au compte local (`database.py::current_db_user`).
2. **RGPD** : un compte local est aujourd'hui une donnée de la base de l'établissement, qui en est
   responsable. Un registre commun à l'instance est tenu par l'hébergeur et traverse les
   établissements : nouveau traitement à déclarer, et suppression d'une identité qu'aucune base
   n'utilise plus.
3. **Reprise de l'existant** : une même adresse peut avoir des comptes dans plusieurs bases avec des
   mots de passe différents (réinitialisation imposée, ou choix d'un mot de passe) ; formulaire de
   connexion sans champ « base » ; compte partagé de l'instance de démonstration.

Chantier moyen. Avantage sur un serveur OpenID externe (Keycloak, Authentik, déjà branchable sans
code par `protocol: oidc` dans `instance.yaml`) : rien de plus à exploiter, et il convient aussi à une
petite instance ou à la version Windows. Le choix entre les deux se fera le moment venu.

**Écartée** : essayer le mot de passe saisi dans les autres bases où l'adresse existe. Sûre (il faut
connaître le mot de passe de chaque base), mais elle impose un mot de passe par base, ajoute une
règle de plus à maintenir et, à des milliers de bases, oblige à limiter la recherche aux bases d'un
même établissement, donc à attendre le catalogue.

### 5.4. Plusieurs onglets : le bandeau

La base choisie est un cookie (`skolastix_db`) commun à tous les onglets et relu à chaque requête.
Avec un changement en un clic, un onglet resté ouvert sur l'ancienne base écrirait dans la nouvelle
sans que rien ne change à l'écran (le risque existe déjà avec la page de choix ; le sélecteur le rend
fréquent).

**Retenu** : chaque onglet garde en mémoire la base qu'il affiche. Au retour au premier plan et avant
tout enregistrement, il la compare au cookie ; s'ils diffèrent, il bloque l'enregistrement et affiche
le bandeau « Cet onglet affiche … ; un autre onglet a ouvert une autre base — Revenir à cette base »,
qui remet le cookie sur sa base. Une base mémorisée par onglet (`sessionStorage`) reste possible plus
tard si le bandeau s'avère trop fréquent.

## 6. Décisions (26 décembre 2026)

1. **Proposition B** retenue.
2. Adresses d'aide, de forum et de nouveautés : **une constante du frontend**, sans réglage d'instance,
   jamais recopiée ailleurs.
3. Le « nom du projet » est un **libellé de la base** ; les versions d'emploi du temps à l'intérieur
   d'une base restent un autre sujet.
4. Ce libellé est saisi par **celui qui crée la base**, selon les droits.
5. Plusieurs onglets : **le bandeau**.
6. Langue : **un sous-menu**.
7. Lien « Nouveautés » et pied du menu Aide (version, base, « Copier ») : **gardés**.
8. Comptes locaux : **option 3**, le sélecteur n'affiche que la base ouverte, avec un message ;
   l'option 2 maison (fournisseur d'identité local au niveau de l'instance) reste possible plus tard
   (§ 5.3).
