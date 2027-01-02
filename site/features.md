---
title: Fonctionnalités
description: Ce que fait Skolastix aujourd'hui, et ce que prévoit sa feuille de route.
---

# Fonctionnalités

Skolastix est une suite de gestion d'établissement scolaire (collèges, lycées, cités scolaires),
organisée en **modules** autour d'un **socle** commun : établissement, classes, enseignants,
élèves, comptes et droits. Son application de conception des emplois du temps réunit déjà deux
modules : la **pré-rentrée** et l'**emploi du temps annuel**. Cette page décrit ce qui existe
aujourd'hui ; le détail de chaque écran est dans le
[guide du chef d'établissement](./guide/latest/school-head-guide).

## Une application qui s'adapte {#adapts}

Un collège de douze classes et une cité scolaire sur deux sites n'ont pas le même emploi du temps
à construire. Skolastix ne fait pas choisir entre un outil simple et un outil complet : chaque
établissement n'utilise que les fonctions dont il a besoin. Les réglages avancés des assistants
restent repliés, un module dont l'établissement n'a pas l'usage peut être désactivé (ses menus
disparaissent), et une règle comme les temps de trajet entre sites ne s'applique que si
l'établissement a saisi ses sites.

De vos données à la grille, les grandes étapes sont toujours les mêmes ; le **tableau de bord**
suit l'avancement de chacune :

1. **Vos données** : import STS-web *(expérimental)*, ou saisie ;
2. **Besoins et services** : MEF, services, TRMD et dotation ;
3. **Élèves et groupes** : classes, options, spécialités ;
4. **Les cours**, générés automatiquement ;
5. **Placement et salles** : le calcul, puis vos retouches ;
6. **Remontée vers STS-web** : emploi du temps et groupes *(expérimental)*.

## Modéliser l'établissement {#model}

Tout ce dont l'emploi du temps a besoin se décrit dans l'application : classes, parties de classe
et groupes d'élèves, enseignants et personnels, salles et groupes de salles, matières, matériels,
calendrier de l'année (vacances, alternances A/B) et grille horaire.

Plutôt que de tout saisir, on part en général d'un **export STS-web** : classes, groupes,
enseignants et MEF arrivent en un import. En fin de parcours, l'emploi du temps et les groupes
repartent vers STS-web par un export montant, et le rattachement des élèves aux groupes vers
SIECLE.

::: warning Expérimental
Les échanges avec STS-web et SIECLE sont **expérimentaux** : le format de ces fichiers n'est pas
publié, et leur structure a été déduite d'autres logiciels libres. Si vous disposez des
spécifications officielles ou de fichiers d'exemple pseudonymisés, vos retours sont attendus sur
[le forum](https://skolastix.discourse.group/) pour finaliser ces fonctions.
:::

![La liste des classes](./guide/latest/screenshots/chef_etablissement/divisions-list.png){.screenshot}

## Préparer la rentrée {#school-year}

À partir des MEF et du **TRMD** (tableau de répartition des moyens par discipline), Skolastix
calcule les besoins en heures, répartit les **services** des enseignants et **génère
automatiquement les cours et les groupes** — options, spécialités et dédoublements compris.

![Le TRMD](./guide/latest/screenshots/chef_etablissement/trmd.png){.screenshot}

## Placer les cours automatiquement {#scheduling}

Les vœux et contraintes de chaque ressource (une enseignante indisponible le mercredi après-midi,
un nombre maximal d'heures par jour pour une classe, le temps de trajet entre deux sites, un cours
qui ne doit pas chevaucher la récréation…) sont saisis avant le calcul. Le moteur de contraintes **SolverForge**, écrit en Rust, place alors les cours, attribue
les salles et optimise l'ensemble, semaines A/B comprises.

Par défaut, il tourne **dans le navigateur** (WebAssembly) : pas besoin d'un serveur de calcul
puissant, et les données restent sur le poste pendant le calcul. Il peut aussi tourner sur le
serveur. La page [Comment le logiciel calcule](./guide/latest/how-the-software-computes) explique,
sans jargon, les règles strictes, les objectifs et le score.

![Les vœux et contraintes d'une classe](./guide/latest/screenshots/chef_etablissement/divisions-preferences.png){.screenshot}

## Ajuster à la main {#adjusting}

Après le calcul, l'emploi du temps se retouche par **glisser-déposer**, instantanément, comme dans
une application de bureau. Une **carte de chaleur** montre, pour le cours sélectionné ou en cours
de déplacement, les créneaux libres, ceux où il dégraderait l'emploi du temps et ceux où il est
impossible. Au survol d'un créneau, une infobulle dit pourquoi, en clair : « Christophe BOYER a
déjà Mathématiques avec 6E2 ».

Cliquer sur un cours ouvre sa **fiche**, accrochée à côté de lui : on y change l'enseignant, la
classe ou la salle sans quitter la grille, on y verrouille le cours pour que les calculs suivants
le laissent en place.

![La fiche d'un cours, la carte de chaleur et l'infobulle d'un créneau en conflit](./guide/latest/screenshots/chef_etablissement/timetable-course-sheet.png){.screenshot}

Une règle ne souffre aucune exception : un emploi du temps ne peut **jamais** être enregistré
avec un conflit sur une ressource (une classe, un enseignant ou une salle à deux endroits à la
fois).

## Exploiter au quotidien {#daily-use}

Skolastix s'utilise depuis un **navigateur web** : rien à installer sur le poste de l'utilisateur,
seulement sur le serveur de l'établissement. On y travaille au bureau, à la maison ou sur une
tablette.

- Le **visualiseur** affiche l'emploi du temps d'une classe, d'un enseignant ou d'une salle, ou
  de plusieurs côte à côte. Ses sélecteurs cherchent au fil de la frappe et indiquent les cours
  qui restent à placer ; des flèches passent d'une classe à la suivante. Les réglages d'affichage
  (semaines, période, mise en page) sont retrouvés à chaque visite.
- L'**impression PDF** produit la grille hebdomadaire d'une ou plusieurs ressources en un seul
  document, dans la langue de son destinataire.
- Les **comptes et droits** se gèrent par établissement ; la connexion peut passer par un
  fournisseur d'identité fédéré (OpenID Connect, par exemple EduConnect).
- Un **assistant** optionnel répond aux questions en langage naturel (« quelles salles sont libres
  lundi à 10 h ? »), branché sur un modèle de langage choisi par l'établissement — voir
  [Choisir un fournisseur de LLM](./guide/latest/choosing-an-llm-provider).
- Les listes s'**exportent et s'importent** en CSV ou en tableur (XLSX, ODS) ; l'interface existe
  en français et en anglais.

## Open-source et auto-hébergeable {#free-software}

Skolastix est un logiciel open-source, publié sous licence **GNU AGPL v3** : chacun peut
l'utiliser, l'étudier, le modifier et le redistribuer, et toute version modifiée mise à
disposition en ligne doit publier son code source. L'installation du serveur est gratuite, et
chacun peut contribuer à son amélioration.

- **Sur un serveur** : une même instance héberge plusieurs établissements, chacun dans sa propre
  base (SQLite ou PostgreSQL), avec ses données et ses comptes.
- **Sur un poste Windows**, sans droits d'administrateur : une distribution autonome embarque tout
  Skolastix.

Le [guide du super-administrateur](./guide/latest/super-administrator-guide) détaille l'installation, la
configuration et la sécurisation d'une instance.

## Ce que couvre Skolastix {#coverage}

La carte du système d'information d'un établissement, avec ce que Skolastix fait déjà :

<FunctionalMap overlay />

## Et ensuite ?

La [feuille de route](https://github.com/Skolastix/skolastix/blob/main/specs/roadmap.md) prévoit
notamment l'emploi du temps au quotidien (remplacements, absences, changements de salle), les
conseils de classe, les rencontres parents-professeurs et d'autres langues que le français et
l'anglais. Vos besoins orientent les priorités :
parlez-en sur [le forum](https://skolastix.discourse.group/).
