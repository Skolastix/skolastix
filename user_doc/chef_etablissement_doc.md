# Guide utilisateur — Chef d'établissement

Ce document s'adresse au chef d'établissement (ou à toute personne disposant du profil
**admin** sur une base Skolastix), utilisateur principal de l'application au quotidien : c'est
lui qui construit, ajuste et publie l'emploi du temps de son établissement.

Pour la gestion du serveur lui-même (installation, création de bases, super-administration),
voir [superadmin_doc.md](superadmin_doc.md) — un profil distinct, généralement tenu par une
autre personne.

> Les captures d'écran de ce document sont générées automatiquement depuis la base de
> démonstration par `frontend/scripts/doc-screenshots/capture-chef-etablissement.mjs`. Ne pas
> les remplacer à la main : relancer le script après une évolution de l'interface.

## Sommaire

1. [Introduction](#1-introduction)
2. [Connexion et compte](#2-connexion-et-compte)
3. [Prise en main de l'interface](#3-prise-en-main-de-linterface)
4. [Paramétrer l'établissement (Étape 1)](#4-paramétrer-létablissement-étape-1)
5. [Constituer les données de base (Étape 2)](#5-constituer-les-données-de-base-étape-2)
6. [Préparer la rentrée (Étape 3)](#6-préparer-la-rentrée-étape-3)
7. [Définir les vœux et contraintes (Étape 4)](#7-définir-les-vœux-et-contraintes-étape-4)
8. [Construire l'emploi du temps (Étape 5)](#8-construire-lemploi-du-temps-étape-5)
9. [Consulter et exploiter l'emploi du temps (Étape 6)](#9-consulter-et-exploiter-lemploi-du-temps-étape-6)
10. [Administrer les comptes et les référentiels](#10-administrer-les-comptes-et-les-référentiels)
11. [Scénarios pas à pas](#11-scénarios-pas-à-pas)
12. [FAQ / Dépannage](#12-faq--dépannage)
13. [L'assistant](#13-lassistant)
14. [Exporter et importer des données](#14-exporter-et-importer-des-données)

## 1. Introduction

### Qu'est-ce que Skolastix

Skolastix est une suite de gestion d'établissement scolaire. Sa première application,
**Klepsydrix**, construit les emplois du temps. Elle couvre l'ensemble du cycle : modélisation
des ressources de l'établissement (classes, groupes, enseignants, salles, matières, matériels),
préparation de la rentrée (TRMD, services, génération automatique des cours et des groupes), construction de l'emploi du temps annuel à
l'aide d'un moteur de contraintes (placement automatique des cours, attribution des salles,
optimisation), puis son exploitation au quotidien.

### À qui s'adresse ce manuel

Ce manuel s'adresse au **chef d'établissement**, ou plus largement à toute personne disposant du
profil **admin** sur une base Skolastix (une base = un établissement). C'est l'utilisateur
principal de l'application : il paramètre l'établissement, saisit ou importe ses ressources, et
construit l'emploi du temps. Un même établissement peut avoir plusieurs comptes admin (ex. un
adjoint en charge des emplois du temps) — voir [§10.1](#101-comptes--droits) pour en créer.

### Le parcours en un coup d'œil

Ce manuel suit l'ordre dans lequel un établissement construit concrètement son emploi du temps,
d'une base toute neuve jusqu'à l'emploi du temps publié :

1. **[Paramétrer l'établissement](#4-paramétrer-létablissement-étape-1)** — calendrier de
   l'année, grille horaire, disciplines.
2. **[Constituer les données de base](#5-constituer-les-données-de-base-étape-2)** — importer
   depuis STS-web ou saisir classes, enseignants, salles, matières.
3. **[Préparer la rentrée](#6-préparer-la-rentrée-étape-3)** — MEF, TRMD, élèves, génération
   automatique des cours et des groupes.
4. **[Définir les vœux et contraintes](#7-définir-les-vœux-et-contraintes-étape-4)** — souhaits
   et contraintes de chaque ressource, avant placement.
5. **[Construire l'emploi du temps](#8-construire-lemploi-du-temps-étape-5)** — placement
   automatique, salles, optimisation.
6. **[Consulter et exploiter l'emploi du temps](#9-consulter-et-exploiter-lemploi-du-temps-étape-6)**
   — le visualiseur, au quotidien.

Les comptes utilisateurs et les référentiels RH
([§10](#10-administrer-les-comptes-et-les-référentiels)) se gèrent à part, au besoin — pas comme
une étape obligatoire de ce parcours.

À la connexion, c'est le [tableau de bord](#le-tableau-de-bord) qui s'affiche : l'avancement de la
campagne et les points à traiter. La grille de l'emploi du temps s'ouvre depuis **Emploi du temps →
Visualiseur** ([§9.1](#91-visualiseur-grille-edt)).

## 2. Connexion et compte

L'écran de connexion (`/login`) récupère la liste des fournisseurs d'identité actifs sur
l'instance (`GET /api/auth/providers`) et adapte son affichage :

- **Un seul fournisseur fédéré actif** (ex. EduConnect uniquement) : redirection automatique
  vers ce fournisseur, aucun formulaire n'est affiché.
- **Le fournisseur local est actif** (seul ou aux côtés d'un fournisseur fédéré) : un formulaire
  apparaît avec trois champs — **Base** (le nom technique de la base, ex. `timetable` —
  pré-rempli si l'URL contient `?db=...`), **Identifiant** et **Mot de passe**.
- **Plusieurs fournisseurs fédérés** : un bouton par fournisseur, avec son logo/libellé.

Un bandeau s'affiche si vous êtes redirigé ici parce que votre compte a été désactivé
(`?reason=inactive`).

<!-- SCREENSHOT: login -->
![Écran de connexion](screenshots/chef_etablissement/login.png)

**Changer son mot de passe** : « Changer mon mot de passe » dans le menu de votre compte, en haut
à droite (§3) — accessible à tout moment une fois connecté, ou imposé automatiquement à la connexion si
un administrateur a coché « Doit changer son mot de passe à la prochaine connexion » sur votre
compte (voir [§10.1](#101-comptes--droits)).

**Mot de passe oublié** (compte local uniquement) : lien de réinitialisation en self-service
depuis l'écran de connexion — un email contenant un lien à usage unique est envoyé, à condition
que le super-administrateur ait configuré un serveur SMTP sur l'instance (voir
[superadmin_doc.md §8](superadmin_doc.md#8-emails-sortants-smtp)). Sans SMTP configuré, seul un
autre administrateur de la base peut vous aider — mais il ne peut pas non plus fixer votre mot
de passe à votre place (voir [§10.1](#101-comptes--droits), le champ mot de passe n'est jamais
éditable depuis l'écran Comptes).

**Langue** : le menu de votre compte (en haut à droite) propose le sous-menu **Langue**, avec
« Français » et « English » (chaque langue écrite dans sa propre langue).
Le choix vaut pour vous seul, dans cette base : écrans, messages et documents imprimés passent dans
cette langue, la page se recharge aussitôt. Les autres utilisateurs gardent la leur. Les valeurs
saisies par l'établissement (noms des classes, des matières…) ne sont jamais traduites. En anglais, les
heures, dates et nombres suivent les conventions anglaises (« 08:30 », « 17/12/2026 », durées « 1h30 »).

## 3. Prise en main de l'interface

L'application s'organise en une arborescence à gauche et un ou plusieurs panneaux à droite selon
l'écran sélectionné. Sur tablette et téléphone, la disposition s'adapte (menu en tiroir, une liste ou
une fiche à la fois, un jour par écran) : voir le guide
[Skolastix sur tablette et téléphone](tablette_et_telephone.md).

**Où vous travaillez** : en tête de l'arborescence, un bloc rappelle la base ouverte —
l'établissement, l'année scolaire (« 2026-2027 ») et le nom de la base (« Emploi du temps »). Un clic
ouvre la liste des bases auxquelles votre compte a accès, regroupées par établissement, la base
ouverte cochée (avec une recherche au-delà de 7 bases) : choisir une autre base recharge
l'application sur le même écran. Avec un compte local (identifiant et mot de passe propres à une
base), seule la base ouverte apparaît : pour en ouvrir une autre, déconnectez-vous et connectez-vous
avec le compte de cette base. Menu replié, le bloc se réduit à une pastille aux initiales de
l'établissement. Si un autre onglet de votre navigateur ouvre une autre base, un bandeau orange
l'indique et bloque les enregistrements dans cet onglet : cliquez sur **Revenir à cette base**.

**Arborescence** (barre latérale, repliable via le bouton rond en haut, au bord du menu) : sous la
base, l'entrée **Tableau de bord** (voir ci-dessous), puis trois groupes de
premier niveau — **Emploi du temps**, **Pré-rentrée**, **Paramètres** — chacun dépliable/repliable
en cliquant sur son en-tête. À l'intérieur, certaines entrées sont elles-mêmes des sous-groupes à
onglets (ex. « Classes » → « Liste » / « Vœux et contraintes »), d'autres sont des écrans directs
(ex. « Matériels ») ou des actions qui ouvrent un assistant plutôt qu'un écran de consultation
(ex. « Placement automatique ») : celles-ci sont repérées par l'icône **▶**. L'entrée active est
surlignée.

**Panneaux et le mode maître/détail** : la plupart des écrans de type « Liste » affichent un
panneau **maître** (la liste des enregistrements, à gauche ou en haut) et un panneau **détail**
(la fiche complète de l'élément sélectionné, à droite) — sélectionner une ligne dans la liste
remplit le formulaire de détail en face. Certains écrans combinent trois panneaux (ex. « Vœux et
contraintes » : liste des ressources, grille de préférences, et formulaire de contraintes
numériques), parfois imbriqués (« TRMD et dotation » : la liste des établissements et la fiche de
dotation côte à côte en haut, le TRMD en bas). Quand la liste du haut ou de gauche n'a qu'une ligne
(un seul établissement, une liste filtrée), cette ligne est sélectionnée d'office et la fiche se
remplit. D'autres écrans (visualiseur, tableaux croisés de la pré-rentrée) sont autonomes et ne
suivent pas ce schéma.

**Barre d'actions d'une liste** : au-dessus de chaque liste, la barre regroupe à gauche la
sélection en cours, « Regrouper par », « Filtrer » et la bascule vue arbre / vue liste, et à droite
un menu **Actions** (engrenage). Ce menu propose, dans l'ordre :
- les **actions groupées** propres à l'écran, qui s'appliquent aux lignes sélectionnées (elles
  n'apparaissent que s'il y a une sélection) ;
- sous « Imprimer », les documents imprimables ;
- sous « Importer / Exporter », les exports et l'import (voir « Importer et exporter des données ») ;
- en dernier, en rouge, **Supprimer les N lignes sélectionnées**.

L'impression et l'export portent sur les lignes sélectionnées, ou sur toute la liste s'il n'y en a
aucune : le nombre entre parenthèses (« Imprimer (2) ») rappelle la sélection. Quand le panneau
est trop étroit pour tout afficher, les boutons n'affichent plus que leur icône — survolez-les
pour lire leur nom — et le compteur de sélection devient « ✓ 3 ». Rien ne disparaît : élargissez
le panneau (en faisant glisser la séparation) pour retrouver les libellés. Le bouton de réglage au
bout de l'en-tête de la liste choisit les colonnes affichées ; la liste des colonnes s'affiche en
entier, avec un ascenseur seulement si la fenêtre est trop basse.

**Filtrer sur une colonne** : survolez l'en-tête d'une colonne, puis cliquez sur le petit entonnoir
qui apparaît à droite de son nom. La fenêtre « Filtre personnalisé » s'ouvre avec une condition
sur cette colonne, ajoutée en « ET » à la fin des conditions déjà en place, et le curseur est
dans la case de la valeur : tapez la valeur puis **Entrée** — la fenêtre se ferme et la liste est
filtrée.

Une colonne qui contient plusieurs éléments (les enseignants ou les classes d'un cours, par
exemple) se filtre avec : « contient le texte » (un bout de nom, proposé par l'entonnoir),
« contient l'un de » et « ne contient aucun de » (choix dans la liste des noms), « est vide »,
« n'est pas vide », et « correspond à », qui ouvre un sous-filtre sur les éléments liés (par
exemple : les cours dont un enseignant a pour prénom « Jean »).

**En-tête d'une fiche** : la fiche affiche à gauche le nom de l'élément ouvert, et à droite :
- **Actions** : les actions propres à l'élément (assistants), sous « Imprimer » ses documents
  imprimables, et en dernier, en rouge, **Supprimer** l'élément (après confirmation) ;
- la **croix** : annuler les modifications en cours (retour aux valeurs enregistrées) ;
- la **coche** : enregistrer — ou **Ctrl+S** au clavier.

La croix et la coche n'apparaissent que lorsque vous avez modifié quelque chose (ou lorsque vous
créez un élément) : leur apparition signale une saisie pas encore enregistrée.

**Commentaires et notes mis en forme** : le commentaire d'un aménagement, le mémo d'un cours et les
notes d'un projet d'accompagnement ont une barre au-dessus de leur zone de saisie : **gras**,
*italique*, souligné, liste à puces, liste numérotée, lien, et « effacer la mise en forme ». Les
raccourcis habituels marchent (Ctrl+B, Ctrl+I, Ctrl+U, Ctrl+K pour un lien), et taper « - » ou
« 1. » puis une espace en début de ligne commence une liste. Un texte collé depuis un traitement de
texte garde ces formats, mais perd sa police, sa taille et ses couleurs. Dans une liste et dans un
export, ces champs apparaissent en texte simple ; ils se modifient dans la fiche.

**Supprimer plusieurs éléments d'un coup** : sélectionnez les lignes (cases à cocher, ou
Ctrl+clic, Maj+clic pour une plage), puis choisissez **Actions › Supprimer les N lignes
sélectionnées**, en rouge en bas du menu de la barre de la liste — ou, dans la fiche d'édition groupée qui s'affiche à droite, sur
**Actions › Supprimer les N éléments**. Skolastix demande confirmation, en indiquant s'il y a lieu
le nombre de séances qui seront retirées de la grille. La suppression est « tout ou rien » : si un
seul des éléments ne peut pas être supprimé, aucun ne l'est, et le motif est affiché.

**Ne pas perdre une saisie** : si vous quittez une fiche modifiée sans l'enregistrer — autre page
du menu, autre ligne de la liste, nouvel élément, bouton Retour du navigateur —, Skolastix vous
demande quoi faire, même si la modification se trouve sur un autre onglet de la fiche :
**Enregistrer** (si un champ obligatoire est vide, vous restez sur la fiche, l'onglet concerné
affiché avec le message d'erreur), **Abandonner les modifications** ou **Rester sur la page**. Si
vous rafraîchissez la page, fermez l'onglet ou tapez une autre adresse, c'est le navigateur qui
vous avertit, avec son propre message : il ne propose que de partir ou de rester. Rien n'est
jamais enregistré à votre place.

### Le tableau de bord

<!-- SCREENSHOT: dashboard -->
![Tableau de bord](screenshots/chef_etablissement/dashboard.png)

C'est la page qui s'ouvre à la connexion. Elle répond à trois questions : **où en est ma
campagne ?**, **qu'est-ce qui reste à traiter ?** et **l'emploi du temps est-il bon ?** Tout y est
recalculé à l'affichage ; le bouton **Actualiser** relance le calcul.

- **Les étapes d'avancement**, en haut à gauche, en serpentin (trois ou deux par ligne, une ligne
  sur deux de droite à gauche) : Établissement, MEF, Services, Élèves, Cours, Placement, Salles,
  Remontée STS-web. Les étapes de la pré-rentrée (MEF, Services, Élèves, Cours) donnent aussi
  leurs pastilles au menu « Pré-rentrée » (§6). Le trait
  qui les relie est vert jusqu'à la première étape qui n'est pas terminée. Chaque étape est *à faire*, *en cours* ou *terminée*, d'après vos données (jamais cochée à
  la main) : une étape est terminée quand elle a commencé et qu'il ne lui reste aucun point
  *bloquant* ou *à corriger*. Cliquer sur une étape ne montre que ses points à traiter ; un second
  clic les montre tous.
- **Les points à traiter**, à gauche, du plus grave au moins grave : *bloquant* (le calcul ou
  l'export ne peut pas aboutir), *à corriger* (le résultat sera incomplet), *à vérifier* (souvent
  voulu, mais à confirmer, comme un enseignant en sous-service). **Ouvrir** affiche la liste filtrée
  sur exactement les éléments comptés : le nombre du tableau de bord est toujours celui de la liste.
  Un point à zéro n'est pas affiché ; « Rien à traiter » signifie qu'il ne reste rien. À l'ouverture,
  certains points demandent un calcul de quelques secondes : ils affichent « … » à leur place
  définitive, sans bouton, et les points à zéro restent visibles en grisé jusqu'à la fin ; la liste
  ne bouge donc pas pendant que vous visez un bouton.
- **La dotation horaire globale**, à droite (avec la pré-rentrée) : un anneau qui répartit les
  besoins totaux entre heures postes employées et heures supplémentaires nécessaires, les heures
  postes non employées à part, et la comparaison des HSA nécessaires aux HSA de la dotation (DHG)
  saisie pour chaque établissement (en rouge si elles les dépassent). **Détail** ouvre l'écran
  « TRMD et dotation » (§6.3).
- **La qualité de l'emploi du temps** : les heures de trou hebdomadaires moyennes **par élève** et
  **par enseignant**, calculées par le moteur de résolution avec sa propre définition du trou. La
  moyenne compte tout le monde, y compris ceux qui n'ont aucun trou (« sur 812 »). Le lien « N
  au-delà de la tolérance » ouvre l'écran **Emploi du temps › Qualité**, qui liste chaque enseignant
  et chaque groupe d'élèves de même emploi du temps, du plus grand trou au plus petit.

Quatre écrans en lecture seule servent de destination aux points à traiter : **Pré-rentrée › 1. Besoins
› Tous les services (alignements)**, **Import / exports › Flux STS-Web › Contrôle de la remontée STS-web** (les anomalies de l'export, sans
lancer l'assistant), **Emploi du temps › Qualité** et **Emploi du temps › Règles strictes
enfreintes** (chaque cours placé qui enfreint une règle stricte, avec les règles en cause).

**Barre du haut**, à droite : le bouton de l'**Assistant IA** (§ 13), le menu **Aide** et le menu de
votre **compte** (pastille à vos initiales).

- **Aide** : « Aide sur *l'écran affiché* » ouvre directement la section de ce guide qui en parle ;
  puis le guide complet, le **forum d'entraide** (poser une question, proposer une idée) et les
  **nouveautés** du site, dans un nouvel onglet. En bas du menu, **Copier** place dans le
  presse-papiers la version de Skolastix, la base ouverte et votre navigateur : collez-les dans
  votre message sur le forum, cela aide à vous répondre.
- **Compte** : votre nom et votre adresse ; **Apparence** (Clair, Sombre, Contrasté — mémorisée sur
  cet appareil) ; **Langue** (§ 2) ; Notifications, Installer l'application, « Changer mon mot de
  passe » ; **Console d'administration** (visible seulement si votre compte est administrateur —
  voir [superadmin_doc.md §7](superadmin_doc.md#7-console-dadministration)) ; « Se déconnecter » ;
  « Me déconnecter de tous mes appareils ».

**Se déconnecter, ou se déconnecter partout.** « Se déconnecter » ferme votre session sur cet
appareil, pour de bon : même si quelqu'un avait recopié votre connexion (sur un poste partagé, par
exemple), elle ne sert plus. Vos autres appareils restent connectés. « Me déconnecter de tous mes
appareils », juste en dessous, ferme après confirmation **toutes** vos sessions : cet ordinateur,
votre téléphone, la tablette, le poste de la salle des professeurs où vous auriez oublié de vous
déconnecter. Il faudra vous reconnecter partout. Utilisez-le si vous avez un doute (appareil perdu,
poste partagé) ; si vous pensez que quelqu'un connaît votre mot de passe, changez-le : cela ferme
aussi vos autres sessions. Dans tous les cas, une session se ferme d'elle-même au bout de 12 heures,
même si vous travaillez sans interruption : reconnectez-vous simplement.

## 4. Paramétrer l'établissement (Étape 1)

Avant de saisir la moindre classe ou le moindre enseignant, quelques réglages structurent tout
le reste : le calendrier de l'année, les horaires de la grille, la liste des disciplines
enseignées. C'est la première chose à faire à l'ouverture d'une nouvelle base — vous pouvez aussi
dès maintenant créer des comptes pour vos collègues (voir [§10.1](#101-comptes--droits)).

Ces réglages sont dans le menu **Paramètres** : Grille horaire, **Demi-pension** (§4.5), Établissements, **Calendrier**
(Vacances scolaires, Calendrier des semaines, Périodes, Alternances), **Réglages**, **Référentiels** (dont
les Disciplines, dans Enseignement) et Comptes & droits.

**Paramètres › Réglages** rassemble les paramètres de toute la base sur une seule page, rangés par
rubrique : Année scolaire, Grille horaire, Nommage des parties de classe, Nommage des groupes,
Demi-pension et sites, Pré-rentrée, Import et export, Assistant IA, Administration. Le sommaire, à
gauche, mène à chaque rubrique et compte les réglages modifiés ; chaque réglage modifié porte le
badge « Modifié » jusqu'à l'enregistrement (✓ en haut de la page, ou Ctrl+S), qui écrit tout d'un
coup — si un réglage est refusé, aucun n'est enregistré. Le « ? » à côté d'un libellé explique le
réglage. Quelques réglages ne se modifient pas ici : les horaires affichés par séquence (calculés
par l'assistant « Grille horaire »), le numéro du dernier envoi SIECLE et le nom de la base.

### 4.1 Grille horaire

L'écran « Grille horaire » (Paramètres) est un **assistant guidé en 6 étapes**, pas un simple
formulaire — chaque étape ne fait que calculer un aperçu, rien n'est écrit tant que l'étape de
confirmation n'est pas validée :

1. **Premier jour et pas horaire** — le premier jour de la semaine, et le pas horaire (durée
   minimale d'un créneau, en minutes) sur lequel se cale toute la grille.
2. **Heures d'ouverture de l'établissement** — un tableau éditable, une ligne par jour de la
   semaine (7 jours fixes, non ajoutables/supprimables), avec l'heure d'ouverture et de fermeture.
   Renseigner une heure de fermeture est obligatoire dès qu'une heure d'ouverture est saisie pour
   ce jour, et réciproquement ; les deux doivent être des multiples du pas horaire choisi
   à l'étape 1.
3. **Heure des récréations** — récréation du matin et récréation de l'après-midi (la première
   doit précéder la seconde).
4. **Aperçu des horaires affichés** — tableau en lecture seule montrant, séquence par séquence,
   les horaires publics qui seront affichés dans la grille.
5. **Confirmation** — l'assistant annonce explicitement le nombre de cours qui seraient
   **dépositionnés** (créneau supprimé) si vous validez ces changements. **Opération
   irréversible** : à traiter avec précaution une fois des cours déjà placés.
6. **Résultat**.

Modifier ces réglages régénère les créneaux horaires (`Timeslot`) de la base en conséquence.
Le pas horaire, le premier jour de la semaine et les récréations restent aussi visibles dans
**Paramètres › Réglages**, rubrique « Grille horaire », mais c'est bien cet assistant qui est le
point d'entrée pour les modifier en toute sécurité.

### 4.2 Établissements

Fiche établissement (« Établissements », Paramètres) — champs principaux :

- **Identité** : Code UAI (RNE), Nom de l'établissement, Dénomination complète, Sigle, Académie.
- **Identification STS-web** : Code nature, Code catégorie, Statut, Établissement sensible. Ces
  quatre champs sont en lecture seule : l'import STS-web les remplit, et ils n'ont aucun effet sur
  l'emploi du temps. Le point d'interrogation à côté de chaque champ explique ce qu'il signifie.
- **Coordonnées** : Adresse, Commune, Code postal, Boîte postale, Cedex, Téléphone.
- **Rentrée** : Date de rentrée des élèves / Date de sortie des élèves — ces deux dates
  conditionnent directement l'écran « Périodes » (§4.4 ci-dessous), qui verrouille sa première et
  sa dernière période sur elles.
- **Pédagogie** : poids pédagogique maximum par jour / par matinée / par après-midi (bornes
  utilisées ailleurs, ex. par les contraintes de vœux des classes/enseignants).

Si vous importez depuis STS-web (§5.1), la plupart de ces champs sont renseignés automatiquement
et n'ont pas besoin d'être ressaisis à la main.

### 4.3 Disciplines

Ne pas confondre avec « Matières » (§5.7) : ce sont deux écrans et deux modèles distincts.

- **Discipline** (cet écran, sous Paramètres) : une classification pédagogique large (ex.
  « Mathématiques »), identifiée par un code — c'est le niveau utilisé pour les synthèses
  d'ensemble comme le TRMD (§6.3).
- **Matière** (sous Emploi du temps, §5.7) : l'entité réellement utilisée dans les cours et
  l'emploi du temps (ex. « Maths 6ème »). **Chaque matière appartient obligatoirement à une
  discipline** (relation N:1) ; une discipline peut regrouper plusieurs matières (ex. la
  discipline « Lettres » peut regrouper les matières « Français » et « Latin »). Une discipline
  ne peut pas être supprimée tant qu'une matière y est encore rattachée.

Créez donc vos disciplines avant vos matières.

### 4.4 Périodes

Écran à deux panneaux : à gauche la liste des **types de période** (ex. « Trimestre »,
« Semestre » — un simple libellé) ; à droite, pour le type sélectionné, le découpage réel de
l'année en **périodes** contiguës pour l'établissement choisi.

Fonctionnement du panneau de droite :
- La première période commence obligatoirement à la date de rentrée de l'établissement (§4.2) et
  la dernière se termine à sa date de sortie — ces deux bornes sont verrouillées, non éditables.
  Si les dates de rentrée/sortie ne sont pas encore renseignées sur la fiche établissement, un
  message bloque l'édition.
- **« Ajouter une période »** coupe en deux la dernière période existante (refusé si l'intervalle
  restant est trop court, ≤ 2 jours).
- Modifier la date de fin d'une période **recale automatiquement** la date de début de la période
  suivante — c'est ce mécanisme de « transition » qui donne son nom à l'écran.
- Supprimer une période fusionne son intervalle avec la période voisine.
- Un bouton « Enregistrer » valide l'ensemble des changements en une fois.

À ne pas confondre avec les **Alternances** (semaines A/B, juste en dessous dans « Calendrier ») : les
Périodes découpent le calendrier (trimestres/semestres), les Alternances gèrent la parité des
semaines — les deux se combinent mais sont deux notions indépendantes.

### 4.5 Demi-pension

Facultatif : à paramétrer si les classes ou les enseignants ne déjeunent pas tous à heure fixe. Si
tout l'établissement déjeune selon un planning établi, un créneau rouge dans les vœux suffit (§7).
Sinon, le menu **Paramètres › Demi-pension** liste les **services**, et deux paramètres de
**Paramètres › Réglages** (rubrique « Demi-pension et sites ») règlent le calcul :

- **Services** : la liste des services de repas — libellé, début, durée, jours d'ouverture, publics
  accueillis (classes, enseignants ou les deux) et capacité en élèves (facultative). Début et durée
  sont des multiples du pas horaire, et un service doit tenir dans les heures d'ouverture de chacun
  de ses jours. Deux services peuvent se chevaucher (11h30-12h30, 12h00-13h00, 12h30-13h30 : une
  heure de repas « glissante »). Les services apparaissent sur la grille par un liseré orangé.
- **Mode d'évaluation des classes** (Réglages) : comment le calcul juge les classes, pour la
  demi-pension comme pour les sites distants (§4.6) — « Automatique » (par défaut), « Par classe » ou « Par élèves ». Voir
  [comment_le_logiciel_calcule.md §1.6](comment_le_logiciel_calcule.md) pour la différence ; en
  bref, « par classe » est prudent tant que les élèves ne sont pas répartis, « par élèves » est
  précis une fois les classes et les groupes peuplés, et « Automatique » passe de l'un à l'autre,
  établissement par établissement, dès qu'aucun élève n'est sans classe. Un seul réglage pour toute
  la base : dans une cité scolaire, « Par classe » ou « Par élèves » vaut pour tous les
  établissements.
- **Équilibrer automatiquement les services** (Réglages, coché par défaut) :
  le calcul cherche en plus une fréquentation aussi égale que possible entre les services de chaque
  jour (ci-dessous).

Dès qu'un service existe, le calcul exige pour chaque classe et chaque enseignant un service
entièrement libre chaque jour où un service les concerne (règle stricte), et le temps du repas
n'est plus compté comme un trou. Un enseignant ou une classe peut en être dispensé (§7.1, §7.2).

**Capacité du réfectoire.** Si un service a une capacité, le calcul vérifie aussi, chaque jour, que
les élèves qui déjeunent peuvent se répartir entre les services où ils sont libres sans dépasser les
places (règle stricte, 1000 points par élève sans place). Qui compte : en mode « par classe »,
l'effectif prévisionnel de chaque classe ; en mode « par élèves », les demi-pensionnaires et
internes, seulement les jours où ils déjeunent — à renseigner sur la fiche de l'élève, champ
**Jours de demi-pension** (vide : tous les jours de service ; SIECLE ne transmet pas cette
information, la modification groupée de la liste des élèves permet de la saisir pour plusieurs
élèves à la fois). Les élèves sans régime ne sont pas comptés : les assistants de calcul les
signalent. Saisissez la capacité réelle : les places du réfectoire, ou ce que la cuisine sert en
un service.

**Équilibrage des services.** Avec le paramètre « équilibrer automatiquement les services », le
calcul préfère, chaque jour, des services aussi également fréquentés que possible, en comptant les
mêmes élèves que la capacité. C'est une préférence, pas une règle stricte : on répartit des classes
ou des groupes entiers, et un partage exact est souvent impossible (trois classes de 25, 26 et 27
élèves ne font pas 39 et 39). Chaque élève au-delà de l'équilibre coûte 2 points, au niveau des
trous : une classe de 30 entièrement mal placée pèse à peu près une heure de trou. Capacité et
équilibrage se combinent : la capacité est la limite, l'équilibrage une préférence en deçà.

**Répartition au réfectoire.** Le menu **Paramètres › Demi-pension › Répartition au réfectoire**
montre, chaque jour et pour chaque service, les classes ou groupes qui peuvent y déjeuner et combien
d'élèves (une ligne « Sans place » quand la capacité est dépassée ou qu'un groupe n'a aucun service
libre ; avec l'équilibrage, la répartition la plus égale possible) — de quoi renseigner la vie
scolaire et le service de restauration. Les périodes ne sont pas distinguées : c'est la journée la
plus chargée de l'année. Le tableau de bord signale les élèves sans place.

Ce tableau n'est pas une décision du logiciel, ni une répartition fixée à l'avance : c'est une
**lecture de l'emploi du temps actuel**, recalculée à chaque ouverture à partir des cours placés à
cet instant (calcul automatique, placement à la main ou données d'exemple). Le calcul place des
cours ; il ne choisit pas de service, il vérifie seulement que les élèves pourront se répartir. Deux
cas, donc :

- un groupe qui a cours pendant un service ne peut déjeuner qu'aux autres : s'il ne lui en reste
  qu'un, son service est **imposé** par les horaires ;
- un groupe libre à plusieurs services pourrait aller à l'un ou à l'autre : la ligne n'est alors
  qu'une **proposition**, que la vie scolaire reste libre d'organiser autrement.

Si l'assistant **Grille horaire** (§4.1) change le pas horaire ou réduit les heures d'ouverture,
son étape de confirmation liste les services qui ne seront plus conformes. La grille peut être
appliquée, mais le calcul automatique refusera de démarrer tant que ces services n'auront pas été
corrigés ; le tableau de bord les signale.

### 4.6 Sites

Un établissement réparti sur plusieurs bâtiments ou sites (annexe, gymnase municipal, lycée
professionnel associé) les déclare dans **Paramètres › Sites**, un écran à deux listes superposées
(la sélection d'un site ne filtre pas la seconde, qui montre tous les trajets) :

- **Sites** : code, nom et couleur facultative de chaque site ;
- **Temps de trajet** : une ligne par couple de sites, valable dans les deux sens — Site A, Site B,
  durée en minutes (0 à 180) et, pour les enseignants et pour les classes, le moment où le
  changement de site est permis : « À tout moment » ou « Aux pauses » (seulement si une récréation
  ou la césure de midi sépare les deux cours). Les deux sites se saisissent dans n'importe quel
  ordre. Si le trajet est plus long dans un sens (une montée), saisissez la durée la plus longue.

Le site d'une salle se renseigne dans sa fiche (§5.6). Sur la grille, les cours peuvent prendre la
couleur de leur site et afficher son nom (réglages de la grille, §9.1) ; la Fiche T montre le site du
cours sélectionné. Toutes les salles d'un groupe de salles sont
sur le même site : un cours qui demande un groupe a ainsi un site connu dès le placement. Le nombre
maximal de changements de site par jour et par semaine se saisit dans les contraintes de chaque
enseignant et de chaque classe (§7.1, §7.2).

Le calcul automatique laisse le temps du trajet entre deux cours sur deux sites, respecte les
changements « aux pauses » et le nombre maximal de changements de site de chacun ; un placement à la
main qui enfreint ces règles affiche une alerte sans être bloqué (voir
[comment_le_logiciel_calcule.md §1.7](comment_le_logiciel_calcule.md)). Les assistants de calcul
indiquent combien de cours n'ont pas de site connu (pas de salle, salle sans site) et échappent donc
à ces règles.

## 5. Constituer les données de base (Étape 2)

Deux façons de peupler la base avec les classes, enseignants, salles et matières de
l'établissement : importer un flux STS-web existant (le plus rapide si l'académie le fournit),
ou saisir manuellement chaque ressource. Toutes ces ressources se trouvent dans le menu
**Ressources** : Classes, Groupes, Enseignants, Personnel non enseignant, Salles, Matières et
Matériels.

### 5.1 Importer depuis STS-web (recommandé)

Menu **Import / exports › Flux STS-Web › Importer un flux STS-web**. Les échanges avec SIECLE
(import des élèves et responsables, export du rattachement élèves/groupes) sont dans **Import /
exports › Flux SIECLE BEE**, et la configuration OMOGEN directement dans **Import / exports**.

**Fonctionnalité expérimentale** : le format d'échange STS-web n'est pas publié officiellement
par le Ministère : l'import est reconstitué à partir de l'analyse d'autres logiciels d'emploi du
temps. Un bandeau d'avertissement le rappelle dans l'assistant.

**Fichier attendu** : un export STS-web *descendant*, nommé `sts_emp_<RNE>_<ANNEE>.xml`
(obtenu depuis STS-web via *Exports > Emploi du temps*). Un fichier de type *montant* (produit
par un logiciel d'emploi du temps, racine `EDT_STS`) est rejeté avec un message dédié.

**Deux vérifications bloquantes avant tout import** :
- l'année scolaire du fichier doit correspondre au millésime configuré dans la base
  (Paramètres › Réglages, rubrique « Année scolaire ») ;
- le RNE du fichier doit correspondre à un établissement **déjà créé** dans la base (§4.2)
  — l'import ne crée jamais d'établissement. Une cité scolaire (plusieurs UAI) s'importe en
  plusieurs passes, une par établissement.

**Déroulé de l'assistant (4 étapes)** :
1. **Fichier et périmètre** — dépôt du fichier XML, puis choix de ce qu'on souhaite importer
   (données de l'établissement, disciplines, matières, MEF, enseignants, classes, groupes,
   services) — tout est coché par défaut, sauf « Services » (voir piège ci-dessous).
2. **Correspondances** — à compléter manuellement ce que STS-web ne fournit pas : le **niveau**
   de chaque nouveau MEF, et la **discipline** de chaque nouvelle matière (l'assistant propose
   une valeur déduite quand c'est possible, à vérifier).
3. **Aperçu** — récapitulatif par type d'objet (à créer / à mettre à jour / laissés de côté /
   présents en base mais absents du fichier — ceux-ci ne sont **jamais** supprimés).
4. **Résultat**.

**Politique d'import** : crée ce qui manque, met à jour ce qui existe, ne supprime jamais.
L'appariement se fait par les codes du flux (code matière, code MEF, identifiant enseignant,
code classe, nom de groupe) — un code déjà utilisé par un autre enregistrement est signalé comme
conflit et l'objet correspondant est laissé de côté plutôt que renommé automatiquement.

⚠️ **Piège à connaître sur l'import des Services (case décochée par défaut)** : le flux STS-web
ne porte aucun volume horaire. Le cocher crée des gabarits d'heures **à zéro**, ce qui engendre
automatiquement un service sur **toutes** les classes du MEF concerné (pas seulement celles
citées dans le fichier) — les volumes horaires réels restent de toute façon à saisir ensuite en
pré-rentrée (§6.2). Dans le doute, laissez cette case décochée et saisissez les services
manuellement en pré-rentrée.

### 5.2 Classes

<!-- SCREENSHOT: divisions-list -->
![Classes](screenshots/chef_etablissement/divisions-list.png)

Une **classe** (Division) regroupe un ensemble d'élèves suivant le même parcours. La liste
affiche le nom de la classe (les autres colonnes s'ajoutent par le sélecteur de colonnes). La
fiche compte huit onglets : **Général** (identification, professeur principal, salle préférée),
**Effectifs** (nombre d'élèves, effectifs par MEF, MEF et services liés), **Élèves** (partitions
et élèves de la classe), **Contraintes mobiles** et **Contraintes fixes** (voir §7.1), **Cours**
(la liste, en consultation, des cours de la classe), **Emploi du temps** et **Liens entre
parties** (ci-dessous).

Une classe peut être découpée en **parties de classe** — un découpage (Partition) de la classe
en parts (ex. dédoublement en deux, LV2, spécialités), chaque part étant elle-même une
« ClassPart ». Ce découpage sert ensuite de brique pour constituer des **Groupes** (§5.3) qui
peuvent mélanger des parties de classes différentes (ex. un groupe de LV2 allemand rassemblant
des élèves de plusieurs classes).

**Liens entre parties.** Deux parties de partitions différentes d'une même classe (un hispaniste
peut aussi être latiniste) sont **liées** : leurs cours ne peuvent pas avoir lieu en même temps.
L'application pose ces liens d'office, par précaution, à la création des parties. L'onglet
**Liens entre parties** de la fiche les montre, avec pour chacun le nombre d'**élèves en commun**
et s'il a été **créé automatiquement**. La corbeille ôte un lien (refusé s'il a des élèves en
commun) ; **Ajouter un lien** en pose un entre deux parties de la classe (refusé si des cours de
ces parties sont déjà placés en même temps) ; enregistrez la fiche pour appliquer. Un lien ôté
revient tout seul dès qu'un élève est inscrit dans les deux parties.

Une fois les élèves dans leurs groupes, **Actions › Supprimer les liens facultatifs**, sur les
classes sélectionnées, ôte d'un coup les liens créés automatiquement qu'aucun élève commun ne
justifie, après un aperçu par classe ; un lien saisi à la main est gardé. « Répartir les élèves
dans les groupes » (§6.5) le propose aussi en option. Ôter ces liens laisse plus de liberté au
placement : les cours de ces parties peuvent alors avoir lieu en même temps.

### 5.3 Groupes

Un **Groupe** est un regroupement d'élèves transversal aux classes, composé d'une ou plusieurs
parties de classe (voir §5.2) — c'est ce qui permet de représenter un enseignement en commun
entre plusieurs classes (LV2, spécialités, options). Champs principaux : Nom du groupe (c'est
aussi le code utilisé pour la remontée STS-web, 8 caractères maximum), Libellé long, Nombre
d'élèves, Couleur, Taille variable.

Un groupe peut être créé manuellement ou par un assistant (par exemple « Créer les groupes » des
groupes de spécialité, §6.5) — un groupe généré par l'application qui ne contient plus aucune
partie de classe est automatiquement supprimé.

La fiche d'un groupe compte deux onglets : **Général** (les champs ci-dessus et les parties de
classe qui le composent) et **Cours** (la liste, en consultation, des cours auxquels il
participe). Les groupes ne portent ni vœux horaires ni contraintes :
ceux-ci se saisissent sur les classes, les enseignants, les salles ou les cours (§7).

### 5.4 Enseignants

<!-- SCREENSHOT: teachers-list -->
![Enseignants — Liste](screenshots/chef_etablissement/teachers-list.png)

La fiche enseignant, particulièrement riche, est organisée en plusieurs onglets : état civil et
coordonnées, enseignements (dont le rattachement à une ou plusieurs disciplines, utilisé
notamment par la synthèse TRMD, §6.3), dossier administratif (corps, grade, fonction, quotité de
service...), **horaires** (en deux blocs : les volumes horaires annexes
— ARA, ARE, missions, service dans un autre établissement — et les préférences d'affectation —
plafond d'HSA, incompatibilités, préférences par niveau), puis **contraintes mobiles** (les
contraintes numériques de l'enseignant) et **contraintes fixes** (sa grille de vœux horaires) —
voir §7.2. Un enseignant dispose d'une action d'impression de son propre emploi du temps (PDF).

### 5.5 Personnel non enseignant

Ressource dédiée aux personnels de la vie scolaire (surveillance, AESH...). La liste affiche le
prénom, le nom et le rôle (les autres colonnes s'ajoutent par le sélecteur de colonnes) ; la fiche
compte trois onglets : **Général** (identité, rôle/fonction — ex. « AESH » —, établissement,
compte utilisateur associé, langue des documents), **Contraintes fixes** (sa grille de vœux
horaires, voir §7.3) et **Cours** (la liste, en consultation, des cours auxquels il est rattaché —
ex. accompagnement d'un cours par un AESH). Il bénéficie lui aussi d'une action d'impression de
son emploi du temps.

### 5.6 Salles

Champs principaux : Code de la salle, Nom de la salle, Capacité (laisser vide = capacité
illimitée), Type de salle (référentiel dédié), Groupe de salle (rattachement à une salle
« parente », pour représenter par exemple un gymnase divisible), Établissement, Site/Bâtiment.

Points d'attention : une salle qui regroupe des salles filles (« groupe de salles ») ne peut pas
avoir de type propre ; toutes les salles d'un même groupe doivent partager la même capacité (ou
être toutes à capacité illimitée) et le même site (ou n'en avoir aucun). Une salle sans site
rattachée à un groupe prend le site du groupe ; changer le site d'un groupe le change pour toutes
ses salles ; une salle d'un autre site est refusée (§4.6). La liste s'affiche sous forme d'arbre pour refléter cette
hiérarchie ; elle montre le nom, la capacité et le type (les autres colonnes s'ajoutent par le sélecteur
de colonnes).

La fiche d'une salle compte trois onglets : **Général** (identification et emplacement),
**Contraintes fixes** (sa grille de vœux horaires, voir §7.4) et **Cours** (en consultation, les
cours qui demandent cette salle et le nombre de salles demandées).

### 5.7 Matières

La liste affiche le libellé court et la discipline (les autres colonnes s'ajoutent par le
sélecteur de colonnes). La fiche compte quatre onglets :

- **Général** — Identification (code de la matière, code nomenclature — code officiel
  SIECLE/STS —, libellés court et long, couleur), Classement (**discipline** de rattachement,
  obligatoire — voir §4.3 pour la distinction Discipline/Matière —, famille) et Caractéristiques
  (**matière de spécialité**, utilisée pour les vœux et groupes de spécialité, §6.4/§6.6 ;
  matière ETP ; poids pédagogique ; exclusion de la remontée STS) ;
- **Services MEF** — les MEF qui enseignent la matière, avec niveau, effectif attendu et durée
  hebdomadaire ; cliquer une ligne ouvre l'édition ;
- **Cours** — en consultation, les cours de la matière (classes, groupes, professeurs) ;
- **Contraintes** — en consultation, les contraintes 2 à 2 où la matière figure (en A ou en B),
  chacune résumée en clair (ex. « Pas Maths juste après EPS », « Vœu — Phys-Chimie et SVT pas la
  même demi-journée ») avec les classes concernées ; cliquer une ligne ouvre cette contrainte dans
  l'écran « Contraintes 2 à 2 » pour la modifier, le lien « Ouvrir dans son écran » ouvre cet
  écran.

Un second onglet « Contraintes 2 à 2 » gère les incompatibilités entre paires de matières — voir
[§7.5](#75-matières--contraintes-deux-à-deux).

### 5.8 Matériels

Ressource simple (Code du matériel, Nom, Quantité disponible) rattachée aux cours/séances qui en
ont besoin (vidéoprojecteur, matériel de sport...), indépendamment des salles. La fiche compte
deux onglets : **Général** (code, nom, quantité disponible) et **Cours** (la liste, en
consultation, des cours qui utilisent ce matériel). Une action d'impression de l'emploi du temps
par matériel est disponible.

## 6. Préparer la rentrée (Étape 3)

Une fois les ressources de base en place, la pré-rentrée détermine les besoins en heures
d'enseignement et génère automatiquement l'essentiel des cours et des groupes à placer.

**Le menu « Pré-rentrée » suit le calendrier de la campagne**, en quatre phases numérotées ; chaque
tableau de contrôle est rangé dans la phase qu'il vérifie :

| Phase | Contenu, dans l'ordre |
|---|---|
| 1. Besoins (novembre – mars) | MEF (§6.1), Services par classe, Tous les services (alignements), Heures par discipline / MEF, Répartitions par discipline / division (§6.2), Groupes de spécialité (§6.5), TRMD et dotation (§6.3) |
| 2. Élèves (juin) | Élèves à regrouper / séparer, ▶ Affecter les élèves aux classes, ▶ Répartir les élèves dans les groupes (§6.5) |
| 3. Équipes (juillet) | ▶ Affecter les professeurs (§6.6), Heures par professeur / division, Professeurs par discipline / division (§6.2) |
| 4. Cours (juillet) | ▶ Générer les cours (§6.6) |

La **liste des élèves** (§6.4) n'est pas dans la pré-rentrée : elle est dans **Ressources ›
Élèves › Liste**, à côté des **Projets d'accompagnement** et des **Aménagements**.

Le menu vous dit aussi où vous en êtes :
- une **pastille** devant chaque sous-groupe donne l'état de l'étape correspondante du tableau de
  bord : cercle vide *à faire*, point orange *en cours*, coche verte *terminée* ;
- un **compteur** à droite d'un écran signale des points à traiter qu'il permet de régler (ex. le
  nombre de services sans enseignant à côté de « Tous les services (alignements) ») ; rouge s'il faut corriger,
  orange s'il faut vérifier ; survolez-le pour lire le détail ;
- l'icône **▶** repère les **assistants**, qui modifient vos données (génération, affectation),
  par opposition aux écrans de saisie et de consultation.

Deux règles d'ordre à retenir : **affectez les professeurs avant de générer les cours** (la
génération recopie dans chaque cours les enseignants de son service ; une affectation faite après
coup n'atteint pas les cours déjà générés) ; et **les groupes de spécialité se créent avant les
classes** (« 1. Besoins »), les élèves n'y entrent qu'ensuite (« 2. Élèves »).

**Un enseignement qui n'ouvre pas cette année dans une classe** : mettez ses heures à 0 dans le
service de la classe (Services par classe). Sa ligne apparaît grisée ; il ne compte plus ni dans
les besoins, ni dans l'affectation des professeurs, ni dans la génération des cours, ni dans le
point à traiter « Services sans enseignant ». Votre retouche est gardée si le MEF change ensuite.

### 6.1 MEF

Un **MEF** (Modalité d'Enseignement/Formation, référentiel officiel de l'Éducation nationale)
représente une structure pédagogique officielle (ex. « 6EME », une section SEGPA, une section
sportive). C'est le **gabarit réglementaire de dotation horaire** : chaque MEF porte, via ses
lignes « MefService », le volume horaire par matière que doit recevoir chaque classe qui lui est
rattachée. Champs du MEF : Établissement, Code National (MEF10), Libellé, **Niveau** (obligatoire
— frontière de mutualisation des groupes à effectif réduit), Effectif prévisionnel d'élèves,
Capacité maximale par classe.

⚠️ **Effet en cascade à connaître** : ajouter une ligne d'heures (MefService) au gabarit MEF crée
automatiquement un Service pour chaque classe déjà rattachée à ce MEF ; rattacher une nouvelle
classe au MEF crée automatiquement un Service pour chaque ligne déjà définie.

**Modifier ensuite une ligne du gabarit ne défait pas vos retouches** : seul le champ que vous
changez est recopié, et seulement dans les classes où il n'a pas été retouché. Si la 3e D a pris
« Lettres modernes » comme discipline de français et que vous passez le français du MEF de 4h à
4h30, la 3e D passe à 4h30 et garde « Lettres modernes ». Modifier l'effectif attendu ne touche
aucun service. Deux aides :
- la colonne **Services retouchés** de la ligne de MEF dit combien de classes s'en écartent, et la
  colonne **Conforme au MEF** de Services par classe dit lesquelles ;
- l'action **Réinitialiser depuis le MEF** (menu Actions de **Services par classe** ou de **Tous les services (alignements)**,
  après avoir coché les services) redonne
  aux services sélectionnés toutes les valeurs du MEF.

Pour les services alignés (§6.2), une durée n'est recopiée que sur tout l'alignement à la fois ; si
l'alignement réunit des services de plusieurs lignes de MEF, elle ne l'est sur aucun : ajustez-la
alors directement dans les services.

### 6.2 Services

Un **Service** est l'affectation opérationnelle réelle (matière + classe ou groupe +
professeur(s)), toujours dérivée d'un MefService (§6.1) — jamais créé ou supprimé directement.
Les écrans de saisie et les deux premiers tableaux croisés sont dans « 1. Besoins », les deux
tableaux croisés des enseignants dans « 3. Équipes » :

1. **Services par classe** (écran principal de saisie ; **Tous les services (alignements)**, juste
   en dessous dans le menu, les montre tous à plat et propose « Aligner » et « Désaligner » dans son
   menu Actions) — panneau maître/détail : la liste des
   classes à gauche (avec Nom, MEF, Effectif prévisionnel, Effectif calculé), et à droite tous
   les Services de la classe sélectionnée, éditables en ligne (matière, discipline, effectif, les
   3 durées hebdomadaires — classe entière / effectif réduit / dédoublé —, pondération,
   professeurs affectés, verrouillage). C'est ici que l'on ajuste les volumes horaires réels et
   qu'on affecte les professeurs, service par service.
2. **Heures par discipline / MEF** — tableau croisé en lecture seule, pour contrôler le total
   d'heures programmées par discipline et par MEF.
3. **Heures par professeur / division** — tableau croisé de la charge de chaque professeur par
   classe, une fois les affectations faites.
4. **Professeurs par discipline / division** — tableau croisé de contrôle des affectations.
5. **Répartitions par discipline / division** — tableau croisé de contrôle du découpage horaire
   fin (classe entière / dédoublé / effectif réduit).

Une action groupée « Aligner »/« Désaligner » (depuis une sélection multiple de Services) permet
de regrouper plusieurs Services qui doivent partager le même modèle de répartition horaire (ex.
une « barrette » LV2 commune à plusieurs classes).

### 6.3 TRMD et dotation

L'écran compte trois panneaux. **En haut à gauche**, les établissements de la base ; choisissez-en
un (avec un seul établissement, il est choisi d'office). **En haut à droite**, sa **dotation horaire
globale** (DHG), comme la « Gestion de la dotation » d'EDT : trois lignes, Dotation, Besoins et
Écart (la première valeur de chaque ligne est le global), et quatre colonnes, Global, Heures postes,
HSA et IMP, en heures. Vous ne saisissez que les
trois valeurs notifiées à l'établissement — la dotation globale, dont HSA, et les IMP — puis
enregistrez ; les heures postes (global − HSA), les besoins (tirés du TRMD) et les écarts se
calculent. Les HSA ne peuvent pas dépasser la dotation globale.

**En bas**, le TRMD (Tableau de Répartition des Moyens par Discipline) de cet établissement, en
**consultation** : une ligne par discipline qui a, dans l'établissement, un besoin, un enseignant ou
une ventilation, comparant les **besoins** (agrégés depuis les Services de ses MEF, §6.2) aux
**moyens définitifs et provisoires** (agrégés depuis les enseignants qui y sont rattachés, §5.4),
avec un bilan d'écart (excédent de ressource, ou HSA si les moyens sont inférieurs aux besoins). On
ne modifie rien dans le TRMD : on va là où l'on saisit.
- **Les loupes « N 🔍 »** (besoins, moyens définitifs, moyens provisoires) listent les
  services ou les enseignants de la ligne ; **Ouvrir la fiche** sur une ligne ouvre l'écran
  Enseignants (ou Services) sur elle, et **Ouvrir dans l'écran « … »**, en pied de la fenêtre, sur
  tous ceux de la fenêtre.
- Un **moyen provisoire** se crée dans Ressources › Enseignants : un enseignant marqué
  « provisoire », avec ses heures par discipline.

Le retour sur l'écran le recalcule. Le tableau de bord signale les établissements dont les HSA
nécessaires dépassent la DHG, et les disciplines dont les HSA nécessaires dépassent leur
ventilation (fiche Discipline, « Budgets TRMD »).

<!-- SCREENSHOT: trmd -->
![TRMD et dotation](screenshots/chef_etablissement/trmd.png)

À consulter après avoir saisi les Services (§6.2) et avant de lancer les actions de génération
automatique (§6.6) — c'est le meilleur indicateur pour repérer un déséquilibre entre le nombre
d'heures programmées et le nombre d'enseignants réellement disponibles par discipline.

### 6.4 Élèves

Fiche élève : Prénom, Nom, Division (classe), MEF, Tuteur, Responsables légaux 1 et 2, compte
utilisateur associé (pour un accès éventuel à un futur portail). Le MEF est obligatoire ; quand
l'élève a une classe, ce MEF doit faire partie des MEF liés à sa classe.

**Élève sans classe.** La classe est facultative : à la pré-rentrée, les nouveaux inscrits sont
connus avant d'être affectés. L'import SIECLE (Import / exports › Flux SIECLE BEE) crée sans classe
un élève que le fichier ne rattache à aucune classe, et son bilan indique combien. L'assistant
**▶ Affecter les élèves aux classes** leur donne ensuite une classe ; il ne place que les élèves
sans classe, les autres restent dans la leur (pour redistribuer un niveau, retirez d'abord la classe
de ses élèves par une modification groupée de la liste des élèves, puis relancez l'assistant ; son aperçu liste par leur nom les élèves non placés, ou placés malgré une
règle — effectif prévu dépassé, élève à séparer, regroupement impossible —, avec la raison) ; on peut aussi la choisir à la main sur la fiche. Le filtre « Sans
classe » de la liste des élèves les retrouve, et le tableau de bord les compte (« Élèves sans
classe »). Tant qu'il n'a pas de classe, un élève n'a pas d'emploi du temps (sauf les cours où il
est détaché, §8.4), n'est réparti dans aucun groupe de spécialité, et n'entre pas dans les
moyennes de trous du tableau de bord.

Quand la classe d'un élève change, ou qu'elle est vidée, ses appartenances aux parties de son
ancienne classe (groupes, langues…) prennent fin. Supprimer une classe ne supprime plus ses
élèves : ils redeviennent sans classe. Un élève ne peut pas appartenir à deux
parties de classe (§5.2) qui proviennent du même découpage (Partition) — par exemple, pas dans
deux groupes de dédoublement simultanément.

Pour les niveaux concernés (lycée), un élève peut saisir des **vœux de spécialité classés par
rang** — chaque vœu doit porter sur une matière marquée « Matière de Spécialité » (§5.7), et le
rang ne peut pas dépasser le plafond de vœux configuré pour son niveau (référentiel « Niveaux »,
[§10.2](#102-référentiels)).

### 6.5 Groupes de spécialité

Les groupes de spécialité du lycée se font **en deux temps**, comme dans EDT.

**1. En février – mars, avant les classes : « 1. Besoins › Groupes de spécialité ».** Une ligne
par couple **(matière de spécialité, niveau)**, avec son seuil : effectif maximum par groupe, et
éventuellement un nombre maximum de groupes. C'est volontairement par niveau (et non par MEF) : un
établissement propose en général une seule offre de spécialités par niveau, tous MEF confondus.
L'action « Ajouter les spécialités demandées » crée les lignes qui manquent, d'après les vœux des
élèves (§6.4). Les lignes sont triées par niveau. Chaque ligne affiche les vœux, le nombre de
groupes nécessaires, les vœux non servis (ligne en rouge) et le besoin en heures, puis, une fois
les groupes créés, leur nombre et leurs effectifs prévus (« 30 · 30 · 30 »). Un clic sur le nombre
de groupes (loupe) ouvre leur liste, d'où l'on ouvre la fiche d'un groupe. Une ligne en orange a
des groupes, mais pas autant que de groupes nécessaires : le seuil a changé depuis leur création,
relancez « Créer les groupes ». La spécialité et le niveau d'une ligne ne se modifient plus une
fois la ligne enregistrée. Sélectionnez des
lignes puis lancez **Actions › Créer les groupes** : l'assistant crée les groupes, **vides**,
chacun avec son effectif prévu et un service (le besoin en heures entre ainsi dans le TRMD). La
ligne du MEF de la spécialité passe à « Service par classe » décoché, et ses services par classe à
0 h. Relancer remplace les groupes de la spécialité ; l'aperçu annonce ce qui disparaît (élèves
répartis, cours générés, dont placés).

**2. En juin, une fois les élèves affectés à leurs classes : « 2. Élèves › ▶ Répartir les élèves
dans les groupes ».** Choisissez le niveau : l'aperçu signale les élèves sans classe, les
spécialités sans groupe et les élèves sans place, puis l'assistant met chaque élève dans un groupe
de chacune de ses spécialités, **sans dépasser l'effectif prévu**, en gardant autant que possible
ensemble les élèves d'une même classe. Il crée à ce moment les parties de classe (une par classe et
par groupe) qui composent les groupes ; l'option « Supprimer les parties de classe restées vides »
(cochée) fait le ménage, et l'option « Supprimer ensuite les liens facultatifs des classes du
niveau » (décochée) ôte les liens sans élève commun (§5.2). Relancer remplace la répartition
précédente. Nécessite qu'un plafond de
vœux soit défini pour le niveau (référentiel « Niveaux »).

### 6.6 Génération automatique des cours et des groupes

Deux assistants (icône ▶ dans le menu), dans l'ordre où les lancer — au lycée, après les groupes
de spécialité (§6.5) :

- **Affecter les professeurs** (phase « 3. Équipes ») — 3 étapes : simulation (aucune
  écriture), résultat de la simulation sous forme de propositions que vous pouvez cocher/décocher
  individuellement, puis application. Ne porte que sur les Services non verrouillés. À lancer
  *avant* « Générer les cours ».
- **Générer les cours** — **supprime tous les cours existants** puis régénère l'intégralité des
  cours à partir des Services (§6.2) saisis. L'assistant affiche explicitement le nombre de cours
  qui seraient supprimés avant de confirmer ; s'il y a des **cours déjà placés** dans la grille, il
  les compte et les nomme, et il faut cocher « Je confirme : les cours placés quitteront la grille »
  pour lancer la génération (leur placement est perdu). À ne lancer qu'une fois les Services
  stabilisés.

### 6.7 Cours — consulter et ajuster la liste générée

<!-- SCREENSHOT: courses-list -->
![Cours — Liste](screenshots/chef_etablissement/courses-list.png)

Après génération, chaque cours peut être ajusté individuellement : ressources rattachées
(professeur(s), classe(s)/groupe(s), salle souhaitée, matériel), durée, type de semaine
(y compris « Quinzaine à déterminer », laissée au solveur pour trancher A ou B).

La liste, à gauche, sert à trouver et sélectionner les cours ; elle ne se modifie pas
directement. Toute modification se fait dans la fiche du cours, à droite, dont les onglets
regroupent les ressources, le placement, les **contraintes fixes** (sa grille de vœux horaires,
voir §7.6), les **contraintes** (en consultation : les contraintes entre cours où il figure, voir
§7.6 — cliquer sur une ligne l'ouvre dans l'écran Cours › Contraintes), la décomposition, les
données administratives et les élèves.

**Décomposer un cours** (menu **Actions** de la fiche, que le cours soit placé ou non) : un cours
peut être « composé », c'est-à-dire découpé en plusieurs séances qui ont lieu ensemble (une barrette
de langues, un pôle de plusieurs matières) — seul le cours composé est placé par le calcul, ses
séances suivent. L'assistant se déroule en 2 étapes :

1. **Séances et organisation** : une ligne par séance — professeurs, matière, public (groupes,
   parties de classe ou classes ; un seul type par ligne) et salles. Les listes ne proposent que les
   professeurs, groupes, parties et classes **du cours** : pour en ajouter un, complétez d'abord la
   fiche du cours. Si le cours a déjà des séances (par exemple après « Regrouper »), l'assistant les
   reprend ; pour une barrette de groupes, chaque professeur reçoit le groupe de sa matière. Dessous,
   **« Comment ces séances se placent-elles ? »** : cochez « Côte à côte » (toutes en même temps),
   ajoutez « Les unes en dessous des autres » pour que les professeurs échangent leurs groupes à la
   moitié du cours, et « Une semaine sur deux » pour une quinzaine. « Les unes en dessous des autres »
   seule fait se suivre les séances (par exemple 1 h de physique puis 1 h de SVT dans un bloc de
   2 h) : chaque professeur et chaque groupe reste réservé sur tout le bloc, et l'heure où il n'a pas
   cours compte comme un trou s'il a cours avant et après — inverser les séances plus tard reste
   toujours possible. La mini-grille montre aussitôt le
   résultat, et un bilan dit ce qui sera créé : s'il faut partager une classe, l'assistant propose
   une partie de classe par matière (ou deux moitiés de classe pour deux professeurs de la même
   matière), et un groupe par séance sur plusieurs classes, en réutilisant ce qui existe déjà. Rien
   n'est créé avant **Valider**. Pour les cas rares (trois groupes pour deux classes, organisations
   par période), dépliez **Mode complet** : les organisations y sont en cartes illustrées.
2. **Aperçu des séances** : la mini-grille se modifie à la souris — glissez une séance pour la
   décaler, tirez son bord bas pour sa durée, posez-la sur la moitié gauche ou droite de sa colonne
   pour la semaine A ou B, ou sur une autre séance pour les échanger (au clavier : flèches, Maj pour
   la durée, A, B ou H pour la semaine). Un clic sur une séance ouvre sa Fiche T ; la Fiche T du
   cours, à côté, surligne ce qu'aucune séance ne porte : glissez-le sur une séance. Sous la
   grille, la **barre des périodes** de la séance choisie : un clic allume ou éteint une période
   (aucune allumée : toute l'année). Puis **Valider**.

Sur un cours **déjà placé**, les séances prennent son créneau, décalées de « Commence après » ; la
colonne **Créneau** de l'aperçu dit où chacune se posera. Si une séance sortait du cours, ou si le
cours passait d'une semaine sur deux à toutes les semaines alors que l'autre semaine est occupée,
l'assistant refuse et rien n'est enregistré.

La colonne **Décomposition** de la liste des cours signale, en pastille, si toutes les ressources
du cours composé sont réparties sur au moins une séance : « Décomposé » (vert), « Partiel » (orange,
la ligne est alors en rouge). Un cours à finir de décomposer se repère aussi :

- dans sa **fiche**, par un bandeau qui en dit les conséquences et un bouton **Décomposer le cours**
  en tête de la fiche ;
- sur la **grille**, par une pastille « à décomposer » sur sa carte (survolez-la pour voir les
  ressources portées par aucune séance) ; un clic sur la carte ouvre la Fiche T, dont le bouton
  **Décomposer…** lance l'assistant. En vue détaillée, un cours partiel reste affiché d'un bloc ;
- au **tableau de bord**, par le point à traiter « Cours composés non entièrement ventilés » ; s'il
  ne concerne qu'un cours, un clic ouvre directement l'assistant.

Un **cours simple à plusieurs professeurs**, non déclaré en co-enseignement, est lui aussi « Non
décomposé » (pastille rouge) : il s'affiche avec tous ses professeurs sur une même case et bloque la
remontée STS. Décomposez-le, ou cochez **Co-enseignement** si les professeurs enseignent ensemble.
Le tableau de bord le signale (« Cours à plusieurs professeurs à décomposer »).

Un cours composé ne peut avoir qu'un seul niveau de séances (pas de sous-décomposition d'une
séance).

**Regrouper ou dissocier des cours depuis la liste** : cochez des cours puis ouvrez le menu
**Actions** de la liste.

- **Regrouper en un cours composé** (au moins 2 cours cochés) : les cours deviennent les enfants
  d'un nouveau cours composé, placé ensuite d'un bloc. Ils doivent être non placés, du même
  établissement, avoir chacun une matière, et n'être ni déjà composés ni déjà enfants d'un autre
  cours. Le cours composé reprend toutes leurs ressources, la durée du plus long, et leur matière
  s'ils ont la même (sinon il reste sans matière, comme un pôle).
- **Dissocier les cours composés** : chaque cours composé coché disparaît et ses enfants
  redeviennent des cours simples, avec leurs ressources ; sur un cours placé, chacun garde son
  créneau.

En vue arbre, les enfants s'affichent sous leur cours composé.

**Nom d'un cours** (champ « Nom / Libellé », en tête de l'onglet Ressources de la fiche) : il est
calculé d'après la matière, les classes, les groupes et les professeurs, et suit leurs
modifications. Un cours composé sans matière propre (un pôle) est nommé d'après les matières de ses
cours enfants, par exemple « Composé : Français / Histoire-géographie - 2D1 ». Vous pouvez saisir
votre propre nom (« Pôle Sciences ») : il n'est alors plus recalculé. Effacez-le pour revenir au nom
calculé.

## 7. Définir les vœux et contraintes (Étape 4)

Avant de lancer le placement automatique, indiquez les souhaits (créneaux préférés) et
contraintes (indisponibilités, interdictions) de chaque ressource — c'est ce qui guide le
solveur vers un emploi du temps réellement exploitable.

**Le principe commun à toutes les grilles de vœux** : un seul outil, le pinceau, avec 4 niveaux
que l'on applique aux cases de la grille horaire :

| Couleur | Niveau | Sens |
|---|---|---|
| 🔴 Rouge | Indisponible | **Contrainte dure** — le solveur ne peut pas placer de cours sur ce créneau pour cette ressource |
| 🟠 Orange | Indésirable | Vœu négatif (pénalité) |
| 🟢 Vert | Préféré | Vœu positif (bonus) |
| ⚪ Gomme | Neutre | Efface la case (aucun effet) |

Sélectionnez un pinceau puis cliquez sur une case (ou cliquez-glissez pour peindre plusieurs
cases d'affilée). Si plusieurs ressources sont sélectionnées dans la liste de gauche, peindre une
case s'applique à toutes en même temps. Une case **hachurée** signale un état non homogène pour
la sélection courante (ex. vœu différent selon la semaine A/B) — la survoler affiche le détail ;
peindre alors une valeur homogène fusionne à nouveau l'affichage. Peindre un vœu sur une semaine
précise (A ou B) alors qu'un vœu « Toutes les semaines » existait déjà le scinde automatiquement
en A/B, sans perdre l'autre semaine.

Pour les classes, les enseignants, le personnel non enseignant et les salles, la grille se trouve
dans la fiche de la ressource, onglet **Contraintes fixes**. Les classes et les enseignants ont en
plus des **contraintes numériques globales** (heures maximum par jour, demi-journée, jours de
présence...), dans l'onglet **Contraintes mobiles** de leur fiche — voir le détail par ressource
ci-dessous, ces deux mécanismes sont indépendants.

### 7.1 Classes — vœux et contraintes

<!-- SCREENSHOT: divisions-preferences -->
![Classes — Contraintes fixes](screenshots/chef_etablissement/divisions-preferences.png)

Tout se saisit dans la fiche de la classe (§5.2), sans écran séparé :

- onglet **Contraintes fixes** : la grille de vœux horaires. Elle apparaît une fois la classe
  enregistrée ; en modification groupée, peindre une case s'applique à toutes les classes
  sélectionnées ;
- onglet **Contraintes mobiles** : les contraintes numériques — maximum horaire par jour,
  horaires aménagés, maximum de demi-journées de présence, heures de trous tolérées par semaine,
  la case **Pause déjeuner non exigée** : la classe peut alors avoir cours pendant tous les
  services de demi-pension d'une journée (§4.5), et les **changements de site maximum** par jour et
  par semaine (§4.6 ; vide : pas de limite).

### 7.2 Enseignants — vœux et contraintes

Tout se saisit dans la fiche de l'enseignant (§5.4), sans écran séparé :

- onglet **Contraintes fixes** : la grille de vœux horaires, la même que pour les classes. Elle
  apparaît une fois l'enseignant enregistré ; si plusieurs enseignants sont sélectionnés dans la
  liste (modification groupée), peindre une case s'applique à tous ;
- onglet **Contraintes mobiles** : les contraintes numériques, plus riches que celles des
  classes — elles ajoutent au maximum horaire par jour/demi-journée le **maximum présentiel**
  (nombre de jours de présence dans l'établissement) et les **plages libres garanties**
  (demi-journées à préserver systématiquement libres). La case **Pause déjeuner non exigée**
  lève pour lui la règle de demi-pension (§4.5) : le calcul ne lui garantit plus de pause
  déjeuner, par exemple s'il ne travaille que le matin. Les **changements de site maximum** par
  jour et par semaine se règlent comme pour les classes (§4.6). Pour donner la même valeur à
  plusieurs enseignants, sélectionnez-les dans la liste (modification groupée).

### 7.3 Personnel non enseignant — vœux

Grille de vœux horaires uniquement (pas de contraintes numériques, à la différence des
Classes/Enseignants), dans la fiche du membre du personnel (§5.5), onglet **Contraintes fixes**.
Elle apparaît une fois la fiche enregistrée ; en modification groupée, peindre une case s'applique
à tous les membres sélectionnés.

### 7.4 Salles — vœux

Grille de vœux horaires uniquement (occupations à éviter/préférer par créneau, ex. salle
réservée en priorité à certains cours), dans la fiche de la salle (§5.6), onglet **Contraintes
fixes**. Elle apparaît une fois la salle enregistrée ; en modification groupée, peindre une case
s'applique à toutes les salles sélectionnées.

### 7.5 Matières — contraintes deux à deux

Écran différent des précédents : pas de grille horaire (une matière n'a pas d'emploi du temps
propre), mais un formulaire de contraintes **entre deux matières précises**, éventuellement
restreint à certaines classes. La liste et le haut de la fiche résument chaque contrainte en clair
(**Nature**, ex. « Pas Maths juste après EPS ») ; en dessous, un onglet par type de règle
(Incompatibilités, Succession, Horaires max., Ordre). Chaque onglet indique le nombre de réglages
actifs qu'il porte, la fiche s'ouvre sur le premier onglet utile, et les réglages actifs ressortent
(les autres sont estompés, mais restent modifiables). Réglages :

- **Cible et périmètre** : les deux matières, les **classes concernées** (laisser vide pour que
  la contrainte s'applique à toutes les classes) et le caractère optionnel de la contrainte.
- **Incompatibilités** (un seul choix actif à la fois) : même demi-journée interdite, même jour
  interdit (coché par défaut), deux jours consécutifs interdits, ou un nombre minimum de
  demi-journées d'écart à respecter.
- **Empêchement de consécutivité** : interdire que la matière A soit immédiatement suivie de la
  matière B (et/ou réciproquement).
- **Horaires maximum** : nombre d'heures maximum par jour / par demi-journée pour ce couple de
  matières.
- **Ordre** : imposer que A soit toujours placée avant B dans la semaine (ou l'inverse) ; si les
  deux matières sont identiques (contrainte sur une même matière), régler plutôt l'ordre et
  l'écart maximum entre ses propres occurrences.
- Une contrainte peut être marquée « souple » (pénalité) plutôt que « dure » (interdiction stricte
  pour le solveur).

### 7.6 Cours — vœux et contraintes

Deux mécanismes différents, à deux endroits :

- **Vœux** : onglet **Contraintes fixes** de la fiche du cours (menu Cours › Liste). C'est la
  même grille de vœux horaires que les autres ressources, mais **toujours à l'échelle de l'année
  entière et de toutes les semaines** — les sélecteurs Semaine/Période sont masqués, un vœu sur
  un cours ne peut pas être différent d'une semaine A à une semaine B.
- **Contraintes** (menu Cours › Contraintes) : un formulaire de contraintes **entre deux cours précis** (même principe que
  les contraintes deux à deux entre matières, §7.5, mais appliqué à des cours individuels plutôt
  qu'à des matières entières) — ex. imposer ou interdire qu'ils partagent le même créneau,
  contraindre leur ordre dans la semaine, ou empêcher qu'ils se suivent immédiatement.
  Une contrainte relie plusieurs cours et n'appartient à aucun : elle se crée et se modifie dans
  cet écran ; la fiche de chaque cours concerné la rappelle dans son onglet **Contraintes**.

## 8. Construire l'emploi du temps (Étape 5)

Les ressources, cours, vœux et contraintes en place, place à la construction proprement dite de
l'emploi du temps — dans cet ordre : **Placement automatique** → **Attribuer les salles** →
(au besoin) **Optimiser l'emploi du temps**.

**Le calcul tourne dans votre navigateur.** Par défaut, ces trois actions s'exécutent sur votre
ordinateur, dans l'onglet de Skolastix, et non sur le serveur (votre administrateur peut choisir
l'inverse). Une fenêtre de suivi s'affiche au centre de l'écran, sur un voile gris foncé :
- **l'avancement** : nombre de cours à placer (et de cours figés, qui restent à leur place), puis
  une barre — cours **placés**, **en conflit** (placés en infraction à une règle stricte),
  **non placés** ; pour les salles : attribuées, en conflit, sans salle ;
- **la qualité** : trous moyens par élève et par enseignant, chaque semaine (les mêmes chiffres
  que l'écran **Qualité** du tableau de bord) ; pendant une optimisation, avec la valeur **au
  départ** et la valeur **maintenant**, une amélioration en vert, ainsi que le nombre de cours
  posés sur un créneau à éviter ;
- **le temps** : temps écoulé, durée maximale, dernière amélioration et ce qui arrêtera le calcul ;
  l'affichage est actualisé toutes les 5 secondes (toutes les 3 secondes pour un calcul sur le
  serveur) ;
- **gardez l'onglet ouvert** jusqu'à la fin : le fermer interrompt le calcul (le navigateur
  demande d'abord confirmation). Si cela arrive quand même, rouvrez Skolastix **dans le même
  navigateur** : un bandeau « Votre calcul a été interrompu à … (onglet fermé) » propose
  **Reprendre le calcul**, qui repart de là où il en était (au plus 30 secondes perdues), ou
  **Abandonner**. La reprise n'est possible que si personne n'a modifié la grille entre-temps ;
  sinon le bandeau le dit, avec un bouton **Relancer** ;
- le bouton **« Arrêter et garder le résultat »** interrompt la recherche et **enregistre la
  meilleure solution trouvée jusque-là** ;
- la durée dépend de la puissance de votre ordinateur.

Pendant le calcul, **la base est en lecture seule pour tout le monde** : personne ne peut modifier
les données sur lesquelles il travaille. Vos collègues — et vos autres onglets — ne voient pas la
fenêtre de suivi, mais un bandeau en haut de l'écran (« Calcul en cours, lancé par … à 14 h 02 : la
grille est en lecture seule jusqu'à la fin ») ; ils peuvent consulter, imprimer et exporter. Seul
l'auteur d'un calcul peut l'arrêter ; un administrateur de la base peut aussi arrêter un calcul fait
sur le serveur (bouton « Arrêter le calcul de … » du bandeau), son auteur en est prévenu. Si l'onglet
qui calcule ne donne plus de nouvelles depuis plus de 3 minutes (réseau coupé, onglet fermé, poste
en veille), le bandeau le signale, et la première modification demande une confirmation : elle
annule ce calcul, dont rien n'est enregistré (son auteur voit « Calcul interrompu »). Après une mise
à jour de Skolastix, un bandeau « Une nouvelle version est disponible » invite à recharger la page
avant de lancer un calcul.

À la fin, la même fenêtre fait le **bilan** : durée, cours placés sur le total, trous, et un lien
**« Voir les cours non placés »** s'il en reste. Le résultat est déjà enregistré : il n'y a rien à
valider, seulement à **fermer** la fenêtre.

### 8.1 Placement automatique

Un simple assistant de confirmation (« Voulez-vous placer automatiquement l'ensemble des cours
non placés ? »), sans paramètre à régler. Il détermine le créneau (jour/heure, semaine A ou B) de
chaque cours non encore placé, mais **ne touche jamais aux salles** (voir §8.2). Le calcul
s'arrête dès qu'une première solution réalisable est trouvée (généralement en quelques secondes),
avec un plafond de sécurité de 5 minutes si aucune solution réalisable n'est trouvée. Quand la
demi-pension ou des sites distants sont paramétrés (§4.5), un encart **« Pris en compte par le
calcul »** indique comment les classes seront évaluées (« par classe » ou « par élèves ») et
pourquoi, établissement par établissement, l'état de l'équilibrage des services avec un lien vers le
réglage, et, en orange, ce qui mérite votre attention (élèves sans régime, cours sans site connu).
L'assistant ne modifie jamais ces réglages.

**Placer seulement quelques cours.** Dans **Emploi du temps > Cours > Liste**, cochez les cours
voulus, puis ouvrez le menu **Actions** (roue dentée de la liste) et choisissez **Placer
automatiquement la sélection**. Le même assistant s'ouvre, avec le rappel « Porte sur les N lignes
sélectionnées ». Seuls les cours cochés peuvent bouger, y compris ceux déjà placés ; tous les
autres restent exactement où ils sont, et les cours non placés qui ne sont pas cochés restent non
placés. Un cours épinglé reste à sa place même s'il est coché, et cocher le cours enfant d'un cours
composé revient à cocher le cours composé.

L'assistant propose deux réglages pour une sélection :
- **Les autres cours**, en deux boutons radio :
  - **restent à leur place** (par défaut) : un cours coché qui ne trouve pas de place parmi les cours
    déjà posés reste non placé, même si un placement complet l'aurait placé en décalant d'autres
    cours ;
  - **peuvent être déplacés si c'est nécessaire** : le calcul peut décaler des cours non cochés,
    mais seulement quand c'est indispensable pour placer un cours de plus — jamais pour améliorer
    un emploi du temps. Aucun cours non coché n'est retiré de la grille.

  Dans les deux cas, les cours épinglés ne bougent jamais.
- **Arrêt si aucune amélioration pendant**, 30 secondes par défaut, rangé sous **Paramètres
  avancés** (la ligne repliée rappelle sa valeur ; cliquez dessus pour la modifier) : si la sélection
  ne peut pas être entièrement placée, le calcul s'arrête au bout de ce délai sans progrès, au lieu
  d'aller jusqu'au plafond de 5 minutes.

À la fin du calcul, un message indique les cours cochés qui n'ont pas pu être placés et, si vous
avez autorisé à déplacer les autres cours, le nombre de cours non cochés qui ont été déplacés.

Quelques usages :
- placer des cours ajoutés en cours d'année sans déranger le reste de l'emploi du temps ;
- poser d'abord une ossature (alignements, options), la vérifier, l'épingler, puis placer le reste ;
- replacer les cours d'une classe après les avoir retirés de la grille.

Inutile en revanche de placer « les cours les plus difficiles d'abord », par vagues successives :
le moteur arbitre lui-même entre tous les cours lors d'un placement complet, et une vague déjà
figée ne peut plus être remise en cause par les suivantes.

**Comprendre le score affiché (`Score : ?H / ?M / ?S`)**, visible dans les réglages de la grille
du Visualiseur, rubrique « Provisoire » (§9.1). Ses trois niveaux se lisent **dans l'ordre** : M ne compte qu'à H égal, et S
qu'à H et M égaux.
- **H (Hard)** = violations de contraintes **dures**. `0` = aucune violation dure — c'est
  l'objectif minimal. Un cours non placé ou une salle non résolue comptent chacun pour un point
  « bon marché » ; toute autre violation dure (ex. un vœu « Indisponible » non respecté) pèse
  1000 fois plus lourd dans le score — un Hard très négatif signale donc presque toujours un vrai
  conflit de ressources plutôt que de simples cours non placés.
- **M (objectifs)** = qualité de l'emploi du temps : vœux respectés ou non (créneaux
  « Indésirable » pénalisés, « Préféré » récompensés), trous dans les journées, cours regroupés
  dans la journée, deux cours de suite de la même matière, contraintes facultatives entre cours
  ou entre matières... Plus il est élevé, meilleur est l'emploi du temps (il peut être positif,
  grâce aux récompenses).
- **S (stabilité)** = nombre de cours éloignés de la place qu'ils occupaient avant le calcul. Il
  ne sert qu'à départager deux solutions égales sur H et M : le moteur ne sacrifie jamais un
  objectif pour éviter de déplacer un cours.
- La liste des cours **encore non placés** reste visible dans le volet « Cours à placer » du
  Visualiseur — c'est elle qu'il faut positionner à la main si le placement automatique n'a pas
  tout résolu. Le sélecteur de chaque ressource indique combien de ses cours restent à placer.

### 8.2 Attribuer les salles

Un seul réglage, en deux boutons radio : **priorité de continuité des salles**, soit « Minimiser
les déplacements des professeurs » (par défaut), soit « Minimiser les déplacements des divisions ». Cette action
recherche une salle concrète et libre pour chaque cours déjà placé dont l'exigence de salle
pointe encore vers un simple *groupe* de salles (ex. « une salle informatique », sans préciser
laquelle) — elle ne modifie jamais le créneau horaire d'un cours, seulement sa salle. À lancer
après le Placement automatique (§8.1).

### 8.3 Optimiser l'emploi du temps

À la différence du Placement automatique (qui s'arrête dès la première solution réalisable),
cette action relance une recherche **avec un budget de temps complet**, pour continuer à améliorer
le score M (mieux respecter les vœux, réduire les trous) sur un emploi du temps déjà
globalement placé. Réglages :

- **Réattribuer aussi les salles déjà attribuées** (décoché par défaut) : les salles déjà
  attribuées redeviennent des groupes de salles, puis une seconde passe d'attribution des salles
  s'enchaîne automatiquement. Utile si des changements de créneau pendant l'optimisation ont rendu
  une salle déjà attribuée mal placée.
- Sous **Paramètres avancés**, replié à l'ouverture : la ligne repliée résume les deux durées
  (« jusqu'à 60 min, arrêt après 15 min sans amélioration ») ; cliquez dessus pour les modifier,
  en minutes.
  - **Durée de calcul maximale** (défaut 60 min, plafond 12 h, soit 720 min).
  - **Arrêt si aucune amélioration pendant** (défaut 15 min).

  Une valeur refusée (au-delà du plafond, par exemple) rouvre la ligne et montre le champ en
  cause. Le bouton « Arrêter et garder le résultat » enregistre à tout moment la meilleure solution trouvée :
  la durée maximale n'est qu'un plafond.

Le même encart « Pris en compte par le calcul » que pour le placement (§8.1) rappelle ce que le
calcul appliquera.

Usage typique : relancer périodiquement cette action pour affiner un emploi du temps déjà
fonctionnel, plutôt que comme étape de mise en place initiale (rôle du Placement automatique).

### 8.4 Élèves détachés et emplois du temps aménagés (ULIS, UPE2A…)

Certains élèves ont un emploi du temps différent de celui de leur classe : un élève d'ULIS va en
regroupement avec le coordonnateur, un élève allophone (UPE2A) suit des cours de français langue
seconde, un élève de SEGPA suit les mathématiques dans une classe générale, un élève avec un PPS
a une séance d'ergothérapie sur le temps scolaire. L'élève reste inscrit dans sa classe ; on
**aménage** son emploi du temps.

**La méthode : les classes d'abord, les aménagements ensuite.** Construisez l'emploi du temps des
classes (8.1 à 8.3), puis saisissez les aménagements et placez les cours propres aux élèves
détachés (le regroupement ULIS, par exemple).

**Deux notions :**

- **Élève détaché dans un cours** : l'élève suit un cours qui n'est pas celui de sa classe (cours
  d'une autre classe, regroupement ULIS, ergothérapie). Ce cours **remplace** ceux de sa classe
  pendant le temps où ils se recouvrent, et seulement pendant ce temps : un regroupement ULIS de
  10 h à 11 h pendant des maths de 10 h à 12 h rend l'élève aux maths à 11 h. Il n'y a rien à
  retirer.
- **Cours non suivi** : l'élève ne suit pas un cours de sa classe, et rien ne le remplace. Sert aussi
  à lui faire rater un cours entier quand un détachement n'en couvre qu'une partie.

**Où les saisir :**

- dans la **Fiche T** d'un cours, ou dans sa fiche : la ressource **« Élèves détachés »**, comme
  les enseignants ou les salles. Un élève ajouté y est détaché à partir d'aujourd'hui (ou du
  premier jour de l'année scolaire) ; un élève retiré voit son détachement s'arrêter la veille ;
- dans la fiche de l'élève, rubrique **« Emploi du temps aménagé »** : toutes ses lignes, avec leurs
  dates et leur dispositif ; c'est là qu'on saisit un cours *non suivi* ;
- dans **Ressources › Élèves › Aménagements**, juste sous les projets d'accompagnement : toutes les lignes de tous les élèves, avec leur état
  (en cours, à venir, passé).

**Le dispositif et les dates.** Une ligne peut être rattachée à un projet d'accompagnement de
l'élève (ULIS, UPE2A, PPS : **Ressources › Élèves › Projets d'accompagnement**). Laissez alors ses dates vides :
elle suit celles du projet. Si vous changez les dates du projet alors que certaines lignes ont
leurs propres dates, une fenêtre vous propose, ligne par ligne, de les raccourcir, de les décaler,
de les détacher du projet ou de les supprimer.

**Contrôles.** Un élève détaché ne peut pas être dans deux cours en même temps : le placement
automatique, le glisser-déposer et l'enregistrement le vérifient, comme pour un enseignant. En
revanche, un cours où l'élève est détaché peut tomber pendant un cours de sa classe : c'est
justement le principe. Attention : relancer le placement automatique après coup peut changer le
cours de la classe que remplace un détachement (le français au lieu des maths) ; vérifiez alors
l'emploi du temps de l'élève.

**Imprimer l'emploi du temps d'un élève** : bouton d'impression de la fiche ou de la liste des
élèves, ou **« Imprimer les emplois du temps des élèves »** depuis une classe (une page par élève).
C'est l'emploi du temps réellement suivi : un cours en partie remplacé porte la mention
« partiel », un cours non suivi n'apparaît pas.

**Accompagnants (AESH).** Dans le projet d'accompagnement, la rubrique **« Accompagnants »** liste
les AESH avec leurs dates (vides : celles du projet ; quand l'AESH change, fermez une ligne et
ouvrez-en une autre). Le bouton **« Affecter les accompagnants aux cours »** calcule les
affectations : vous cochez celles à faire et les retraits à proposer, puis vous appliquez. Les cours
que l'élève ne suit qu'en partie, ou pendant lesquels l'AESH est déjà pris ou indisponible, sont
laissés de côté et listés. Le projet indique aussi les **heures d'accompagnement notifiées**, les
heures de cours de l'élève et les heures accompagnées ; la fiche de l'élève liste ses **cours sans
accompagnant**, avec les AESH disponibles et un bouton **« Affecter »** sur chaque ligne. Le tableau
de bord signale les projets dont des cours n'ont aucun accompagnant.

## 9. Consulter et exploiter l'emploi du temps (Étape 6)

Une fois l'emploi du temps construit, le visualiseur est l'écran que vous et vos équipes
consulterez le plus souvent au quotidien.

### 9.1 Visualiseur (grille EDT)

<!-- SCREENSHOT: timetable-grid -->
![Grille de l'emploi du temps d'une classe](screenshots/chef_etablissement/timetable-grid.png)

Le visualiseur occupe tout l'écran, sans marge autour de la grille. Au-dessus, la **barre de
filtres** ne garde que ce qui change à chaque instant : *quelles ressources regarder*. Tout le reste (semaines, période, présentation, aides au placement) se règle dans un
panneau ouvert par l'**engrenage**, en bout de barre.

#### Choisir les ressources affichées

Un sélecteur par type de ressource : **Établissement** (s'il y en a plusieurs), **Enseignants**,
**Personnels**, **Classes**, **Salles**. Chacun résume sa sélection (« Tous », le nom de la
ressource, « 3 sélectionnés »). Les sélecteurs se cumulent ; si rien n'est coché nulle part, tous
les cours s'affichent. À l'ouverture, le visualiseur montre l'emploi du temps de l'enseignant
rattaché au compte connecté (« mon emploi du temps »), ou à défaut la première classe.

<!-- SCREENSHOT: timetable-resource-picker -->
![Visualiseur — sélecteur de classes avec recherche](screenshots/chef_etablissement/timetable-resource-picker.png)

Dans le menu d'un sélecteur :
- **Rechercher…** filtre la liste au fil de la frappe, sans tenir compte des majuscules ni des
  accents ; le nombre de résultats s'affiche à côté (« 5 sur 8 »), et « Cocher les 5 résultats »
  ne coche que ceux-là ;
- les ressources déjà cochées restent **en tête de liste** ;
- **Seulement**, au survol d'une ligne (ou la touche Entrée), affiche cette ressource et elle seule,
  en un clic ;
- chaque ligne indique en orange **combien de cours de cette ressource restent à placer** ;
- au clavier : ↑ ↓ pour parcourir, Espace pour cocher, Échap pour fermer.

Quand une seule ressource est choisie, des **flèches ◀ ▶** de part et d'autre du sélecteur passent à
la précédente ou à la suivante (Alt + ← / Alt + →) : pratique pour relire l'emploi du temps classe
par classe ou enseignant par enseignant.

#### Les réglages de la grille

<!-- SCREENSHOT: timetable-settings -->
![Visualiseur — réglages de la grille](screenshots/chef_etablissement/timetable-settings.png)

L'engrenage ouvre les **réglages de la grille**. Ils sont **mémorisés dans votre navigateur**, pour
chaque base : vous les retrouvez tels quels en revenant sur le visualiseur, même le lendemain (pas
les ressources choisies, qui repartent de « Tous »). Une pastille sur l'engrenage signale qu'au
moins un réglage n'est plus à sa valeur par défaut ; **« Rétablir les réglages par défaut »**, en
bas du panneau, remet tout à zéro.

*Ce qui est affiché*
- **Semaines** : deux interrupteurs, « Semaine A » (bleu ciel) et « Semaine B » (ambre), aux
  couleurs des pastilles A et B des cours. Un clic éteint ou rallume une semaine ; une semaine
  éteinte apparaît grisée et barrée. Les cours hebdomadaires restent toujours affichés, et une
  semaine au moins reste allumée.
- **Période** : choisissez un découpage (trimestres, semestres…), puis cochez les périodes voulues.
- **Jours** : une case par jour où l'établissement a des créneaux, toutes cochées au départ.
  Décochez un jour pour retirer sa colonne de la grille (le mercredi après-midi vide, le samedi…) :
  ses cours ne s'affichent plus mais restent placés. Un jour au moins reste coché. Les onglets
  « Emploi du temps » des fiches montrent toujours tous les jours.

Quand la semaine, la période ou les jours ne sont plus à leur valeur par défaut, une **puce** le
rappelle dans la barre de filtres (« Semaine B seule × », « T1, T2 × », « Lun., mar., jeu., ven. × ») :
sa croix rétablit l'affichage complet.

*Présentation*
- **Mise en page**, en trois vignettes (le survol en donne l'explication) : *Assemblé sur la
  grille* (tous les cours des ressources choisies sur une même grille), *Une colonne par ressource*
  (chaque jour partagé en colonnes, une par ressource), *Une grille par ressource* (jusqu'à quatre
  grilles côte à côte) — utile avec plusieurs ressources choisies à la fois.
- **Cours composés** : *Compact* montre un cours composé (dédoublement…) comme une seule carte ;
  *Détaillé* montre chacun de ses composants côte à côte (§6.7).
- **Couleur des cours** et **Afficher le site sur les cours**, proposés seulement s'il existe au
  moins deux sites (§4.6) : les cartes prennent la couleur de la *matière* (par défaut) ou celle du
  *site* — un cours sans site connu, ou d'un site sans couleur, reste gris — et peuvent afficher le
  nom du site (🏢). Le site d'un cours est celui de ses salles.
- **Afficher le volet « Cours à placer »** : *seulement s'il reste des cours à placer* (par
  défaut), *toujours* ou *jamais*. Avec *jamais*, une languette « N à placer » au bord gauche de la
  grille rouvre le volet le temps du placement.

*Aide au placement*
- **Placement assisté** (activé par défaut) : colore les créneaux selon le cours sélectionné ou
  glissé — voir ci-dessous.
- **Ciblage auto** : en cliquant sur un cours, filtre la vue sur toutes ses ressources (classe,
  enseignant, salle…) ; désélectionner le cours vide ces filtres.

*Provisoire* : le **score** `?H / ?M / ?S` (voir [§8.1](#81-placement-automatique) pour son
interprétation ; son survol détaille les contraintes en cause) et le bouton **« Réinitialiser »**,
qui dépose tous les cours de la grille — à utiliser avec précaution. Ces deux éléments sont appelés
à évoluer.

#### Sélectionner un cours : fiche T et carte de chaleur

<!-- SCREENSHOT: timetable-course-sheet -->
![Visualiseur — fiche T, carte de chaleur et infobulle](screenshots/chef_etablissement/timetable-course-sheet.png)

**Cliquer sur un cours** (sur la grille ou dans le volet des cours à placer) le sélectionne ;
Ctrl + clic (Cmd + clic sur Mac) ajoute un cours à la sélection ou l'en retire.

La **fiche T** s'ouvre alors **à côté du cours**, accrochée à lui par une petite flèche (à droite,
ou à gauche ou dessous s'il manque de place) ; elle le suit quand vous faites défiler la grille et
s'efface pendant un glisser-déposer. Son en-tête porte la matière, la durée, l'alternance et trois
actions : **verrouiller le cours** sur son créneau, **le retirer de la grille**, **fermer**. Dessous,
une ligne par ressource : matière, enseignants, classes et salles toujours ; groupes, parties de
classe, personnels et matériels seulement s'ils sont renseignés — sinon, un lien « Ajouter : … » les
fait apparaître. Avec **un seul cours sélectionné**, chaque ressource se modifie directement dans la
fiche, sans ouvrir d'autre écran ; avec plusieurs, la fiche résume la sélection en lecture seule et
signale les valeurs qui diffèrent d'un cours à l'autre. Pour la poser ailleurs, **glissez son
en-tête** : elle se détache du cours, et se raccrochera au prochain cours sélectionné.

Le **pied de la fiche** regroupe les actions sur le cours (selon vos droits) :
- **Ouvrir la fiche** : la fiche complète du cours (périodes, pondération, contraintes…) s'ouvre dans
  une fenêtre, par-dessus la grille ; vos filtres sont conservés. **Ctrl + clic** (ou clic du
  milieu) l'ouvre plutôt dans la liste des cours, dans un nouvel onglet.
- **Dupliquer** : la copie reprend tout le cours sauf son créneau et son verrou. Elle arrive dans le
  volet des cours à placer, déjà sélectionnée : la grille montre où la poser.
- la **corbeille** supprime le cours, après la même confirmation que dans les listes.
- avec **plusieurs cours** sélectionnés, **Placer les N** ouvre le placement automatique sur ces seuls
  cours (§8.1).

Avec un seul cours (simple, non verrouillé), la fiche porte aussi une ligne **Durée** (« − 1h00 + »,
au pas de la grille) et une ligne **Semaine** (*Hebdo.*, *Sem. A*, *Sem. B*). Passer d'hebdomadaire à
une semaine sur deux, ou l'inverse, change le volume d'enseignement : une confirmation vous le dit.
Avec deux cours (ou plus) en semaine A et B sur le même créneau, **Inverser A et B** échange leurs
semaines en une fois — ce qu'on ne peut pas faire cours par cours.

Avec la mise en page **« Une grille par ressource »**, chaque grille a son propre en-tête : choisissez
la ressource à afficher dans la liste, passez à la précédente ou à la suivante avec ◀ ▶, fermez la
grille avec ×, ou ajoutez-en une avec la tuile **Ajouter une grille** (quatre au plus). Vous pouvez
aussi glisser un enseignant, une classe, une salle ou un personnel depuis la fiche T et le lâcher sur
une grille : il la remplace. En **ciblage auto**, une puce le rappelle dans la barre ; dès que vous choisissez une
ressource à la main, le ciblage se coupe (une notification permet de le réactiver).

Pour voir **l'emploi du temps d'un élève**, choisissez-le dans le sélecteur **Élèves** (rangé par
classe ; tapez un nom ou « 6A »). La grille montre ce qu'il suit vraiment, comme sur son emploi du
temps imprimé : un cours dont il est en partie détaché n'apparaît que sur les heures suivies, avec
la mention « partiel ». Attention : déplacer un cours depuis cette vue le déplace pour toute la
classe, ce que rappelle le bandeau en haut de la grille.

Pour **créer un cours directement sur la grille**, appuyez dans une case vide et étirez vers le bas
dans la même journée, puis relâchez : une petite fenêtre demande la matière, les classes, les
enseignants et la semaine (la durée est celle de la plage, la classe filtrée est déjà proposée).
**Créer et placer** le pose aussitôt ; **Plus d'options…** ouvre la fiche complète du cours.

Un geste malheureux sur la grille (déplacement, retrait, durée, échange…) ? Cliquez sur **Annuler**
dans la notification qui s'affiche, ou faites <kbd>Ctrl</kbd>+<kbd>Z</kbd> : les cours reprennent
leur place d'avant.

Sur ordinateur, vous pouvez aussi **tirer le bord bas ou haut d'un cours** pour l'allonger ou le
raccourcir (au pas de la grille) ; une étiquette donne la nouvelle plage. Ce geste se coupe dans les
réglages de la grille (« Gestes sur la grille »).

Dans l'en-tête du **volet des cours à placer**, **Placer les N** ouvre le placement automatique sur
les cours du volet que vous avez sélectionnés, ou sur tous s'il n'y en a aucun. La case « Déplacer
d'autres cours si c'est nécessaire pour placer la sélection » y est cochée d'office : les cours déjà
placés ne bougent que si cela permet de placer un cours de plus.

Pour **retirer un cours de la grille**, vous pouvez aussi le glisser jusqu'au volet des cours à
placer, quand il est affiché : il y arrive sélectionné, prêt à être reposé ailleurs. Un cours
verrouillé ne peut pas être retiré ainsi (déverrouillez-le d'abord). Quand le volet est masqué,
utilisez le bouton « retirer de la grille » de la carte ou de la fiche T.

Avec le **placement assisté**, la grille se colore pendant qu'un seul cours est sélectionné, **et
aussi pendant que vous glissez un cours**, même non sélectionné : chaque créneau montre ce que
donnerait le cours s'il y démarrait — **vert** = libre, **orange** = possible mais pénalisé (un
objectif se dégrade), **rouge** = impossible (conflit). Le calcul tient compte de la durée du cours :
un créneau libre devient rouge si le cours, en se prolongeant, heurte une ressource occupée juste
après. Sans cours sélectionné ni glissé, la grille reste blanche.

Au **survol d'un créneau coloré** — et pendant un glisser, sur la case visée — une **infobulle**
donne le verdict en clair, une ligne par règle enfreinte et, pour un conflit de ressource, le cours
qui occupe déjà la place, même s'il n'est pas affiché (« Christophe BOYER a déjà Mathématiques avec 6E2 ») ;
le score brut est rappelé en bas. Pratique pour trouver à la main une bonne place à un cours non
placé ou à déplacer.

**Tout désélectionner** : cliquez dans une case vide de la grille, sur le fond du volet des cours à
placer ou sur le fond de la barre de filtres, ou appuyez sur **Échap** : la fiche T se ferme et la
grille redevient blanche. La sélection est aussi vidée quand vous quittez le visualiseur.

**Déposer un cours sur un créneau occupé** (un enseignant, une classe, une salle déjà pris) ouvre la
fenêtre **« Ce créneau est occupé »** : elle liste les cours qui gênent et ce qu'ils partagent avec
le vôtre. **Retirer N cours et placer** les renvoie dans les cours à placer et pose le vôtre ; avec
la case **Replacer automatiquement les cours retirés** (cochée par défaut), le placement automatique
cherche aussitôt une place à ces seuls cours, sans toucher au reste. Quand un seul cours gêne et qu'il
a la même durée, **Échanger les deux cours** le met à l'ancienne place du vôtre. Un cours verrouillé
n'est jamais retiré : déverrouillez-le d'abord.

**Après un déplacement manuel** (glisser-déposer, retrait d'un cours, verrouillage), le score est
recalculé et un message vous indique l'effet de votre geste :
- « 🚨 Attention : … » si vous avez créé un conflit (score H dégradé), avec la règle enfreinte ;
- « ⚠️ Info : … » si seul un objectif s'est dégradé (score M ou S), avec l'objectif concerné ;
- « ✨ Amélioration du planning ! » avec le nouveau score si votre déplacement l'améliore.

Retirer un cours de la grille compte comme une dégradation (le cours redevient non placé), sans
règle particulière nommée.

**Imprimer un emploi du temps** : il n'y a pas de bouton d'impression sur le Visualiseur
lui-même. L'impression se fait ressource par ressource, depuis le menu **Actions › Imprimer** des
écrans de liste (Classes, Enseignants, Salles, Groupes, Personnel non enseignant, Matériels,
Parties de classe) — chaque impression produit un PDF de la grille hebdomadaire de la ressource
choisie. La liste des cours (§6.7) dispose elle aussi de sa propre impression, sous forme de
tableau plutôt que de grille.

**Langue de chaque page** : la fiche d'un enseignant ou d'un personnel porte une **Langue pour les
documents**. Si elle est renseignée, son emploi du temps imprimé est rédigé dans cette langue (jours,
heures, titres, et l'en-tête « Édité le… — Page… »), quelle que soit la vôtre ; sinon, il l'est dans
votre langue. Imprimer plusieurs enseignants d'un coup produit ainsi un seul PDF où chaque page est
dans la langue de son destinataire. Les emplois du temps des salles, classes et groupes restent dans
votre langue.

### 9.2 Remonter vers STS-web

Menu **Import / exports › Flux STS-Web › Remonter vers STS-web** (le contrôle préalable des
anomalies est juste au-dessus, « Contrôle de la remontée STS-web »). Symétrique de l'import (§5.1) : une fois l'emploi du temps construit, Skolastix peut renvoyer
vers STS-web les données qu'il gère (groupes, affectations des élèves, emploi du temps) sous
forme d'un flux montant (`emp_sts_<RNE>_<ANNEE>.xml`). Fonctionnalité récente de l'application —
ce manuel sera complété avec le détail pas à pas de cet assistant dans une prochaine mise à jour.

## 10. Administrer les comptes et les référentiels

Tâches d'administration ponctuelles, pas des étapes du parcours de construction : gérer qui a
accès à la base, et tenir à jour les tables de référence RH utilisées ailleurs dans
l'application.

### 10.1 Comptes & droits

<!-- SCREENSHOT: accounts-users -->
![Comptes & droits — Utilisateurs](screenshots/chef_etablissement/accounts-users.png)

Trois onglets :

**Utilisateurs** : Nom, Prénom, Email, Actif, Groupes (droits). Pour créer un compte :
1. Créer la fiche utilisateur (nom, prénom, email), cocher « Actif », et lui affecter au moins un
   groupe de droits.
2. Dans l'onglet « Traces de connexions » (ci-dessous), créer sa ligne de connexion (fournisseur + son
   identifiant de connexion).

⚠️ **Le mot de passe n'est jamais éditable depuis cet écran** — ni à la création, ni ensuite : un
administrateur ne peut pas fixer lui-même le mot de passe d'un compte local. La personne doit
utiliser le flux de réinitialisation en self-service (§2) avec l'identifiant que vous avez saisi.
Deux garde-fous protègent aussi la base contre un blocage accidentel : impossible de retirer le
dernier compte du groupe « Admin », et impossible de vider l'email d'un utilisateur une fois
renseigné (c'est le seul canal de réinitialisation de mot de passe).

**Groupes de droits** : un ensemble nommé d'utilisateurs, auquel sont associés des droits
Lecture/Écriture/Création/Suppression par type de donnée — un droit peut être restreint aux
enregistrements correspondant à une condition (ex. un enseignant ne voit que ses propres cours).
Un groupe peut « impliquer » un autre groupe (héritage de ses droits). Par défaut, **une donnée
sans aucun droit déclaré n'est visible par personne** — c'est un système restrictif par défaut.
Deux groupes systèmes existent (« Admin » et « Consultation », lecture seule) : leurs droits ne
sont pas modifiables, seule leur liste de membres l'est.

**Traces de connexions** : la table qui relie un utilisateur à un moyen de se connecter (fournisseur +
identifiant externe). Un compte nouvellement créé par un administrateur (ex. lors de la création
d'une base, voir [superadmin_doc.md §7](superadmin_doc.md#7-console-dadministration)) démarre
« en attente » : à sa toute première connexion via un fournisseur fédéré dont l'email correspond,
cette ligne « en attente » est automatiquement remplacée par la vraie identité de connexion,
plutôt que de créer un second compte en double.

### 10.2 Référentiels

Ensemble de listes de référence (données RH ou nomenclatures officielles STS-web), utilisées
comme listes de choix ailleurs dans l'application plutôt que comme objets métier autonomes. Elles
sont rangées en quatre sous-rubriques :

| Sous-rubrique | Écrans | Sert pour |
|---|---|---|
| **Enseignement** | Disciplines, Niveaux, Modalités de cours, Modalités d'élection, Diplômes | Ce qui décrit l'enseignement : regroupement des matières (§4.3), niveaux scolaires (avec le plafond de vœux de spécialité, §6.4), type d'enseignement, statut d'une matière dans un MEF ou d'un choix de spécialité (obligatoire, optionnelle…) |
| **Personnels** | Civilités, Corps, Grades, Fonctions, Inspecteurs, Modalités de service, Modalités d'affectation | Dossier administratif des enseignants et des personnels |
| **Postes et moyens** | Supports, Types de support, Pondérations, ARA, ARE, Missions Pacte, Missions particulières | Postes, pondérations et heures de la préparation de rentrée |
| **Territoire** | Pays, Académies, Départements, Villes, Autres établissements | Coordonnées (établissement, personnes) |

Une sous-rubrique n'apparaît que si un module installé y range au moins un écran : sans les modules
propres à l'Éducation nationale, il ne reste par exemple que Disciplines, Niveaux et Modalités de
cours, Civilités, puis Pays, Villes et Autres établissements. « Modalités de cours » (type
d'enseignement) ne se confond pas avec « Modalités de service », qui qualifie le service de
l'enseignant.

Points d'attention :
- Créer un nouveau **Niveau** déclenche automatiquement la création d'une préférence par
  enseignant existant, sans action manuelle nécessaire.
- Plusieurs référentiels (Modalités d'élection, Modalités de cours, Pondérations) portent un indicateur
  « Conforme STS-web » en lecture seule sur les valeurs préexistantes — seules des lignes ajoutées
  localement peuvent être non conformes (et ne remonteront alors pas vers l'académie).
- Les **Académies** et les **Départements** sont livrés tout remplis (les 34 académies, les 101
  départements et les collectivités d'outre-mer, chacun avec son académie) et mis à jour avec
  l'application. L'**académie de l'établissement** ne se saisit pas : elle se déduit de sa
  **commune** (fiche Établissement, rubrique Adresse). Le département d'une ville de France se
  calcule d'après son code INSEE, à défaut son code postal ; une nouvelle ville est en France par
  défaut.
- Le calendrier de l'année n'est plus dans les Référentiels mais dans **Paramètres ›
  Calendrier** : Vacances scolaires, Calendrier des semaines, Périodes et Alternances. Le
  **Calendrier des semaines** n'est normalement pas à saisir ligne par ligne : il se génère
  automatiquement (alternance A/B sur toute l'année, en sautant les vacances). Les
  **Alternances** sont en consultation seule : chacune est créée automatiquement à partir du type
  de semaine et des périodes des cours (« Semaine A - Année », « Semaine B - T1 »…). Ni le
  calendrier des semaines ni les alternances ne sont utilisés par le solveur — ils ne servent qu'à
  l'affichage et à l'export STS-web.

## 11. Scénarios pas à pas

### Créer une classe de A à Z

1. Vérifiez que l'établissement (§4.2) et au moins une discipline/matière (§4.3, §5.7) existent.
2. **Classes > Liste** (§5.2) : ajoutez une ligne (code, nom, nombre d'élèves, couleur,
   établissement).
3. Si la classe doit être partagée en parties (dédoublement, LV2, spécialités) : configurez son
   découpage, puis créez les **Groupes** (§5.3) qui rassemblent les parties concernées.
4. **Pré-rentrée > 1. Besoins > MEF** (§6.1) : rattachez la classe à son MEF — un Service à volume nul est créé
   automatiquement pour chaque ligne d'heures déjà définie sur ce MEF.
5. **Services par classe** (§6.2) : ajustez les volumes horaires réels de la classe et affectez
   les professeurs.
6. **Vœux et contraintes** de la classe (§7.1) si nécessaire, puis lancez ou relancez la
   génération des cours (§6.6) pour que la nouvelle classe soit prise en compte.

### De la pré-rentrée à l'emploi du temps placé

1. **Paramétrer l'établissement** (§4) — grille horaire, périodes.
2. **Constituer les données de base** (§5) — import STS-web ou saisie manuelle des classes,
   enseignants, salles, matières.
3. **Pré-rentrée** (§6), en suivant ses sous-groupes numérotés : MEF → Services et
   **Affecter les professeurs** → contrôle (TRMD, tableaux croisés) → élèves (import SIECLE, qui
   peut créer des élèves sans classe, puis **Affecter les élèves aux classes**) ; au lycée, groupes
   de spécialité créés en « 1. Besoins » et **Répartir les élèves dans les groupes** → **Générer
   les cours**.
4. **Vœux et contraintes** (§7) sur les classes, enseignants, salles, matières et cours.
5. **Placement automatique** (§8.1), puis **Attribuer les salles** (§8.2).
6. Consultez le score et la liste des cours non placés dans le **Visualiseur** (§9.1) ; ajustez à
   la main si besoin (le mode « Placement assisté » aide à trouver un bon créneau).
7. Au besoin, lancez **Optimiser l'emploi du temps** (§8.3) pour affiner le respect des vœux.

## 12. FAQ / Dépannage

**J'ai modifié un Service à la main, et mes changements ont disparu.** Vous avez probablement
retouché ensuite le gabarit MEF (§6.1) correspondant : toute modification d'une ligne MEF se
répercute sur tous les Services déjà générés à partir d'elle, même ajustés manuellement.
Finalisez le gabarit MEF avant d'affiner les Services classe par classe.

**Un élève ne peut pas saisir de vœu pour une spécialité.** Vérifiez que la matière est bien
marquée « Matière de Spécialité » (§5.7), et qu'un plafond de vœux est configuré pour le niveau de
l'élève (référentiel « Niveaux », §10.2) — sans ce plafond, aucun vœu n'est accepté pour ce
niveau.

**Des élèves importés de SIECLE n'apparaissent dans aucune classe.** Ce sont des nouveaux inscrits
que le fichier ne rattache à aucune classe : ils sont créés sans classe (§6.4). Lancez **Affecter
les élèves aux classes** (Pré-rentrée › 2. Élèves), ou choisissez leur classe sur leur fiche ; le
filtre « Sans classe » de la liste des élèves les retrouve.

**Le calcul refuse de démarrer : « services de demi-pension non conformes ».** La grille horaire a
changé (pas horaire, heures d'ouverture) et un service ne s'y cale plus. Corrigez-le dans
Paramètres › Demi-pension › Services (§4.5), puis relancez.

**Une classe dédoublée au midi est pénalisée alors que chaque élève peut déjeuner.** La
demi-pension évalue encore la classe entière (mode « par classe »), parce que des élèves n'ont pas
encore de classe ou que le mode est forcé. Une fois les élèves répartis, passez l'établissement en
« Automatique » ou « Par élèves » (Paramètres › Réglages, rubrique « Demi-pension et sites », « Mode
d'évaluation des classes », §4.5).

**Le placement automatique ne place pas tous les cours.** Regardez le score `?H` (§8.1) : s'il
est proche de 0, il ne reste que quelques cours non placés à positionner à la main (liste dans le
volet « Cours à placer » du Visualiseur, §9.1 — le « Placement assisté » et son infobulle aident
à trouver un créneau compatible). S'il est très négatif, cherchez plutôt un vrai conflit de contraintes dures (vœu
« Indisponible » trop restrictif, salle manquante...).

**J'ai importé un flux STS-web et je me retrouve avec des services à zéro heure sur des classes
que je n'avais pas prévues.** Piège connu (§5.1) : importer les « Services » depuis STS-web crée
un gabarit d'heures à zéro qui engendre un Service sur toutes les classes du MEF concerné. Les
Services superflus peuvent être supprimés (ou leurs volumes ajustés) depuis « Services par
classe » (§6.2) ; à l'avenir, préférez laisser cette case décochée à l'import.

**Je ne trouve pas comment fixer le mot de passe d'un utilisateur que je viens de créer.** C'est
normal, ce champ n'est jamais éditable depuis l'écran Comptes (§10.1) — la personne doit utiliser
le lien de réinitialisation en self-service (§2), qui suppose qu'un serveur SMTP soit configuré
sur l'instance (à demander à votre super-administrateur, voir
[superadmin_doc.md §8](superadmin_doc.md#8-emails-sortants-smtp)).

**Impossible de retirer un utilisateur du groupe « Admin ».** Garde-fou volontaire (§10.1) : il
doit toujours rester au moins un compte Admin sur la base. Ajoutez d'abord un autre administrateur
avant d'en retirer un.

**Je suis redirigé vers l'écran de connexion en boucle, ou vers le sélecteur de base.** Ce sont
des soucis de session/sélection de base au niveau de l'instance plutôt que de vos données — voir
la table des erreurs courantes de
[superadmin_doc.md §10](superadmin_doc.md#10-dépannage--logs).

## 13. L'assistant

L'assistant répond, en langage courant, à des questions sur les données de votre établissement et sur
le fonctionnement du logiciel : « combien de cours de 6eB ne sont pas placés ? », « quelles salles
sont libres lundi à 10h ? », « pourquoi ce cours ne peut-il pas aller le jeudi ? », « comment
importer le flux STS ? ». Il fait partie du module **Assistant** ; s'il n'est pas chargé, le bouton
n'apparaît pas.

**Ouvrir l'assistant.** Bouton **✦** de la barre du haut, ou **Ctrl + .** (⌘ + . sur Mac). Le panneau
s'ouvre à droite ; l'écran se resserre à côté et reste utilisable. Sa largeur se règle en tirant sa
bordure gauche, comme les autres panneaux. Le panneau reste ouvert quand vous changez d'écran, et sa
première ligne rappelle ce que vous regardez : l'assistant en tient compte (« combien d'heures
fait-il ? » vise l'enseignant ouvert).

**Ce qu'il fait.**

- Il lit vos données **avec vos droits**, ni plus ni moins : ce que vous ne voyez pas, il ne le voit
  pas. La ligne grise sous votre question indique ce qu'il a lu (« Lu : cours (28) »).
- Il donne des **liens** vers les écrans : un clic ouvre la liste filtrée ou la fiche concernée.
- Il cherche dans la documentation, et s'appuie sur le moteur de calcul pour expliquer un placement.

**Sous les bulles**, au passage de la souris :

- **Copier** une réponse, pour la coller dans un courriel ou un compte rendu. Les tableaux arrivent
  en vrai tableau dans un traitement de texte, et en colonnes dans un tableur ; les liens deviennent
  du texte.
- **Modifier** une question, pour la reformuler : elle revient dans la zone de saisie, et la suite de
  la conversation est effacée à l'envoi.
- **Réessayer**, sous un message d'erreur (fournisseur saturé, délai dépassé…) : la même question est
  renvoyée, sans la retaper.

**Ce qu'il ne fait pas (pour l'instant).** Il ne modifie rien : pour une modification, il explique la
démarche et donne le lien vers l'écran où la faire. Il ne répond qu'aux questions sur le logiciel et
l'organisation de l'établissement : une demande sans rapport (rédiger un courrier quelconque,
traduire, faire un devoir…) est refusée poliment. Il peut se tromper : vérifiez ce qui compte, en
suivant ses liens.

**Confidentialité.** La conversation reste dans votre navigateur : elle disparaît à la déconnexion,
ou avec le bouton 🗑 du panneau. Le serveur ne garde que des informations techniques (date, nombre
de mots échangés), jamais le contenu. Les questions et les données nécessaires aux réponses sont en
revanche envoyées au fournisseur du modèle de langage : c'est pourquoi celui-ci doit être hébergé
sur une infrastructure qualifiée SecNumCloud et convenir au traitement de données personnelles
d'élèves (voir ci-dessous, et [Choisir un fournisseur conforme](choisir_un_fournisseur_llm.md)).
Le panneau le rappelle avant la première question, et dans sa dernière ligne.

Pour limiter ce qui part chez le fournisseur, l'assistant ne lit **par défaut aucune donnée
personnelle** : ni date ou lieu de naissance, ni coordonnées, ni photo, ni responsables légaux, ni
projets d'accompagnement (PAP, PPS, PAI), ni scolarité antérieure. Il ne les consulte que si la
question l'exige vraiment (« quelle est la date de naissance de… »), et seulement celles-là. Évitez
d'écrire vous-même dans une question des informations personnelles inutiles à la réponse. Ce
traitement est à inscrire au **registre des traitements** de l'établissement : l'administrateur de
l'instance en trouve les éléments dans le [guide du super-administrateur](superadmin_doc.md)
(« Registre RGPD »).

**Mettre en service l'assistant (administrateur de la base).**

1. Obtenir une clé d'accès à **Albert**, la plateforme de modèles de langage de l'État (DINUM) : sur
   le site d'Albert, se connecter avec son compte **ProConnect** d'agent public, puis créer une clé
   dans la rubrique des clés d'API. Notez-la : elle n'est affichée qu'une fois.
2. Dans **Paramètres › Réglages**, rubrique **Assistant IA**, renseigner l'adresse
   (préremplie pour Albert), la clé, et le modèle (prérempli : `openweight-large`). La clé n'est
   jamais réaffichée : le champ montre seulement ses derniers caractères. Le quota (jetons par compte
   et par jour, prérempli à 2 millions, soit de l'ordre de vingt à quarante questions) peut être
   relevé, ou mis à 0 pour le supprimer.
3. Tous les comptes de la base ont accès à l'assistant (groupe **Assistant**). Pour le retirer à un
   compte, retirez-le de ce groupe dans **Comptes & droits**.

Si le panneau indique « L'assistant n'est pas configuré », l'adresse, la clé ou le modèle manque. Si
un compte a atteint le quota quotidien de la base, ses questions sont refusées jusqu'au lendemain. Si une
question échoue avec un message sur la clé ou le quota, vérifiez la clé, ou réessayez plus tard : le
quota d'Albert est compté par compte et par jour.

Pour comprendre les règles de calcul qu'il explique, voir aussi
[Comment le logiciel calcule](comment_le_logiciel_calcule.md).

## 14. Exporter et importer des données

Toute liste de l'application (enseignants, classes, salles, cours…) peut être exportée vers un
tableur, et alimentée depuis un tableur. C'est la même fonction partout : rien à apprendre écran par
écran.

**Qui peut s'en servir.** Il faut appartenir au groupe **Export de données** pour exporter, au groupe
**Import de données** pour importer, et avoir en plus les droits sur la liste concernée. Un
administrateur a les deux d'office. Pour les donner à un autre compte : **Comptes & droits**, fiche
du compte, ajouter le groupe. Un export ne montre jamais plus que ce que le compte voit à l'écran.

### Exporter une liste

1. Ouvrez la liste, et réglez-la comme vous voulez la retrouver dans le tableur : filtres, tri,
   colonnes affichées (sélecteur de colonnes).
2. Sélectionnez des lignes si vous ne voulez qu'elles. Sans sélection, c'est **toute la liste
   affichée** qui part, toutes pages confondues.
3. Menu **Actions** › **Exporter**, puis le format : **Excel (.xlsx)**, **LibreOffice (.ods)** ou
   **CSV**. Le fichier se télécharge.

Le fichier reprend les colonnes affichées, sous leur nom à l'écran, et les valeurs telles que vous
les lisez (le nom d'une classe plutôt que son numéro interne, « Oui » ou « Non »…). Les dates et les
nombres restent des dates et des nombres dans Excel et LibreOffice.

### Choisir les colonnes, et les retrouver la fois suivante

**Actions** › **Exporter en choisissant les colonnes…** ouvre une fenêtre en deux parties : à gauche
les champs disponibles, à droite les colonnes exportées (au départ, celles de la liste). Cliquez un
champ pour l'ajouter ; la flèche ▸ d'un champ qui désigne un autre objet (l'établissement d'un
enseignant, par exemple) le déplie pour exporter un champ de cet objet (son code UAI). Ordonnez avec
↑ et ↓, retirez avec ×, choisissez le format, puis **Exporter**.

Pour retrouver ce choix plus tard, donnez-lui un nom dans **Enregistrer comme modèle** (cochez
**Partagé** pour le proposer aux autres comptes), puis choisissez-le dans **Modèle d'export** la fois
suivante. Seul son auteur peut le supprimer.

### Copier des lignes vers un tableur

Sélectionnez des lignes, puis **Ctrl+C** (**Cmd+C** sur Mac), et collez dans LibreOffice ou Excel :
chaque valeur arrive dans sa cellule, avec une ligne d'en-têtes. Le raccourci copie les colonnes
affichées. Il ne fait rien si vous avez sélectionné du texte à la souris (c'est alors la copie
habituelle du navigateur), ni si le curseur est dans un champ de saisie.

### Exporter pour réimporter

Pour modifier des données existantes dans un tableur, partez de **Actions** › **Exporter pour
réimporter (Excel, .xlsx)**. Ce fichier a une colonne **id** en tête (l'identifiant de chaque ligne)
et désigne les relations par leur identifiant (colonnes en `…/id`). Modifiez les valeurs, ajoutez des
lignes (laissez leur **id** vide), puis réimportez le fichier : les lignes existantes sont mises à
jour, les nouvelles créées. Ne modifiez pas la colonne **id**.

### Importer un fichier

1. Ouvrez la liste à alimenter, puis **Actions** › **Importer…**.
2. **Fichier** : choisissez un fichier CSV, Excel (.xlsx) ou LibreOffice (.ods). La première ligne
   doit donner les noms des colonnes. Pour un classeur à plusieurs feuilles, indiquez la feuille.
3. **Correspondance des colonnes** : pour chaque colonne du fichier, l'application propose le champ
   correspondant (d'après le nom de la colonne). Corrigez si besoin ; une colonne sans champ est
   ignorée.
4. **Tester** : l'import est simulé en entier, contrôles compris, sans rien enregistrer. Le rapport
   donne chaque erreur avec son numéro de ligne dans le fichier.
5. **Importer** : l'import n'enregistre rien tant qu'il reste une seule erreur — corrigez le fichier
   et recommencez. Sans erreur, tout est enregistré et la liste se met à jour.

**Ce qu'il faut savoir.**

- **Doublons** : sans colonne **id**, chaque ligne crée un nouvel enregistrement ; importer deux fois
  le même fichier crée donc des doublons. Avec une colonne **id**, une ligne dont l'identifiant existe
  déjà le met à jour. Un fichier venu d'un autre logiciel peut porter ses propres identifiants (par
  exemple `logiciel.prof_1234`) : réimporté plus tard, il met à jour les mêmes enregistrements.
- **Relations** : pour une colonne qui désigne un autre objet (établissement, classe…), écrivez son
  nom tel qu'il apparaît dans l'application. Si deux objets portent le même nom, utilisez plutôt son
  identifiant, dans une colonne `…/id`. Pour plusieurs objets, séparez-les par des virgules.
- **Valeurs** : dates en `JJ/MM/AAAA` ou `AAAA-MM-JJ` ; oui/non, vrai/faux ou 1/0 pour une case à
  cocher ; pour une liste de choix, la valeur ou son libellé. Une cellule vide efface le champ.
- **Lignes enfants** : certaines fiches ont des lignes (par exemple les parties d'une partition).
  Écrivez la première ligne avec le parent, et les lignes suivantes avec les seules colonnes de
  l'enfant (colonnes du parent vides). Par défaut, l'import ajoute et modifie les lignes enfants sans
  supprimer celles qui manquent au fichier ; cochez **Remplacer les lignes enfants** pour les
  supprimer (le test annonce combien).
- **Taille** : 10 000 lignes au plus par fichier (réglable par le paramètre système
  `DATA_IMPORT_MAX_ROWS`).

### Coller des lignes depuis un tableur

Dans LibreOffice ou Excel, sélectionnez des lignes, **Ctrl+C**, puis, dans l'application, cliquez dans
la liste à alimenter et **Ctrl+V** (**Cmd+V** sur Mac). L'assistant d'import s'ouvre avec ces lignes :
les colonnes collées vont, dans l'ordre, dans les colonnes affichées de la liste. Vérifiez la
correspondance, **Tester**, puis **Importer**. Si une colonne obligatoire n'est pas affichée dans la
liste, le test le signale : passez alors par un fichier.

**Correspondance retenue.** Après un import réussi, l'application retient quelle colonne va dans quel
champ ; un prochain fichier aux mêmes colonnes (un export mensuel d'un autre logiciel, par exemple)
retrouve cette correspondance d'office.

