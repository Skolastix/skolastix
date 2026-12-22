---
layout: home

hero:
  name: Skolastix
  text: La gestion d'établissement scolaire, en logiciel libre
  tagline: Sa première application, Klepsydrix, construit l'emploi du temps annuel des collèges et lycées, de la préparation de la rentrée jusqu'à la grille imprimée.
  image:
    src: /logo.svg
    alt: Logo de Skolastix
  actions:
    - theme: brand
      text: Essayer
      link: /demo
    - theme: alt
      text: Découvrir les fonctionnalités
      link: /fonctionnalites
    - theme: alt
      text: Rejoindre le forum
      link: https://skolastix.discourse.group/

features:
  - icon: 🏫
    title: Modéliser l'établissement
    details: Classes, parties de classe et groupes, enseignants, salles, matières, matériels, calendrier et grille horaire — saisis à la main ou importés depuis STS-web.
    link: /fonctionnalites#modeliser
    linkText: En savoir plus
  - icon: 📋
    title: Préparer la rentrée
    details: MEF, TRMD et services des enseignants ; les cours et les groupes sont générés automatiquement à partir de la structure pédagogique.
    link: /fonctionnalites#rentree
    linkText: En savoir plus
  - icon: ⚙️
    title: Placer les cours automatiquement
    details: Un moteur de contraintes écrit en Rust place les cours, attribue les salles et optimise l'emploi du temps, semaines A/B comprises — directement dans le navigateur.
    link: /fonctionnalites#calculer
    linkText: En savoir plus
  - icon: 🖱️
    title: Ajuster à la main
    details: Glisser-déposer instantané sur la grille, guidé par une carte de chaleur des créneaux ; le moteur ne laisse jamais passer un chevauchement.
    link: /fonctionnalites#ajuster
    linkText: En savoir plus
  - icon: 🖨️
    title: Exploiter au quotidien
    details: Visualiseur par classe, enseignant ou salle, impression PDF, comptes et droits par établissement, connexion fédérée.
    link: /fonctionnalites#exploiter
    linkText: En savoir plus
  - icon: 🔓
    title: Libre et auto-hébergeable
    details: Licence GNU AGPL v3. Un serveur pour plusieurs établissements, ou un poste Windows autonome, sans droits d'administrateur.
    link: /fonctionnalites#libre
    linkText: En savoir plus
---

<div class="vp-doc" style="max-width: 1152px; margin: 4rem auto 0; padding: 0 24px;">

## L'emploi du temps, comme une application de bureau

![La grille de l'emploi du temps d'une classe dans Klepsydrix](./guide/latest/screenshots/chef_etablissement/timetable-grid.png){.screenshot}

Klepsydrix réunit dans une même interface les données de l'établissement, le calcul et les
retouches manuelles. Le calcul tourne dans un *Web Worker* : l'interface ne gèle jamais, même
pendant une optimisation longue.

## Où en est le projet ?

Skolastix est en développement actif. Klepsydrix, l'application emplois du temps, couvre déjà
tout le cycle annuel ; la feuille de route prévoit ensuite l'emploi du temps hebdomadaire
(remplacements, absences), les imports et exports génériques, les conseils de classe et les
rencontres parents-professeurs. Les nouvelles versions sont annoncées dans les
[actualités](./actualites/).

Vous êtes chef d'établissement, adjoint chargé des emplois du temps, développeur ou simplement
curieux ? Venez en parler sur [le forum](https://skolastix.discourse.group/), ou suivez le code
sur [GitHub](https://github.com/Skolastix/skolastix).

</div>
