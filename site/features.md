---
title: Fonctionnalités
description: Ce que fait Skolastix aujourd'hui, et ce que prévoit sa feuille de route.
---

# Fonctionnalités

Skolastix est une suite de gestion d'établissement scolaire (collèges, lycées, cités scolaires),
organisée en **modules** autour d'un **socle** commun : établissement, classes, enseignants,
élèves, comptes et droits. Sa première application, **Klepsydrix**, construit les emplois du
temps. Cette page décrit ce qui existe aujourd'hui ; le détail de chaque écran est dans le
[guide du chef d'établissement](./guide/latest/school-head-guide).

## Modéliser l'établissement {#model}

Tout ce dont l'emploi du temps a besoin se décrit dans l'application : classes, parties de classe
et groupes d'élèves, enseignants et personnels, salles et groupes de salles, matières, matériels,
calendrier de l'année (vacances, alternances A/B) et grille horaire.

Plutôt que de tout saisir, on part en général d'un **export STS-web** : classes, groupes,
enseignants et MEF arrivent en un import. En fin de parcours, l'emploi du temps et les groupes
repartent vers STS-web par un export montant.

![La liste des classes](./guide/latest/screenshots/chef_etablissement/divisions-list.png){.screenshot}

## Préparer la rentrée {#school-year}

À partir des MEF et du **TRMD** (tableau de répartition des moyens par discipline), Klepsydrix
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
avec un chevauchement sur une ressource (une classe, un enseignant ou une salle à deux endroits à
la fois).

## Exploiter au quotidien {#daily-use}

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

## Libre et auto-hébergeable {#free-software}

Skolastix est un logiciel libre, publié sous licence **GNU AGPL v3** : chacun peut l'utiliser,
l'étudier, le modifier et le redistribuer, et toute version modifiée mise à disposition en ligne
doit rester libre.

- **Sur un serveur** : une même instance héberge plusieurs établissements, chacun dans sa propre
  base (SQLite ou PostgreSQL), avec ses données et ses comptes.
- **Sur un poste Windows**, sans droits d'administrateur : une distribution autonome embarque tout
  Skolastix.

Le [guide du super-administrateur](./guide/latest/super-administrator-guide) détaille l'installation, la
configuration et la sécurisation d'une instance.

## Et ensuite ?

La [feuille de route](https://github.com/Skolastix/skolastix/blob/main/specs/roadmap.md) prévoit
notamment l'emploi du temps hebdomadaire (remplacements, absences, changements de salle), les
imports et exports génériques (CSV, tableurs), les conseils de classe, les rencontres
parents-professeurs et la traduction de l'interface. Vos besoins orientent les priorités :
parlez-en sur [le forum](https://skolastix.discourse.group/).
