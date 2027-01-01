---
layout: home

hero:
  name: Skolastix
  text: La suite open-source qui s'adapte à votre établissement
  tagline: Ses deux premiers modules, la pré-rentrée et l'emploi du temps annuel, construisent l'emploi du temps des collèges et lycées, de la préparation de la rentrée jusqu'à la grille imprimée. Un navigateur web suffit.
  image:
    src: /logo.svg
    alt: Logo de Skolastix
  actions:
    - theme: brand
      text: Essayer
      link: /demo
    - theme: alt
      text: Découvrir les fonctionnalités
      link: /features
    - theme: alt
      text: Rejoindre le forum
      link: https://skolastix.discourse.group/

features:
  - icon: 🪶
    title: Simple quand vos besoins sont simples
    details: Vous commencez avec l'essentiel — classes, enseignants, salles, grille horaire. Les fonctions avancées ne s'imposent pas ; elles restent repliées tant que vous n'en avez pas l'usage.
    link: /features#adapts
    linkText: En savoir plus
  - icon: 🧩
    title: Complet quand ils ne le sont pas
    details: Options, spécialités, dédoublements, semaines A et B, plusieurs sites et temps de trajet, demi-pension, élèves détachés — tout est là le jour où votre établissement en a besoin.
    link: /features#model
    linkText: En savoir plus
  - icon: 📋
    title: Préparer la rentrée
    details: MEF, services, TRMD et dotation ; les cours et les groupes sont générés à partir de la structure pédagogique. Le tableau de bord suit chaque étape.
    link: /features#school-year
    linkText: En savoir plus
  - icon: ⚙️
    title: Le calcul, puis la main
    details: Le calcul place les cours et attribue les salles sans jamais créer de conflit ; vous ajustez ensuite par glisser-déposer, guidé par une carte de chaleur.
    link: /features#scheduling
    linkText: En savoir plus
  - icon: 🌐
    title: Un navigateur suffit
    details: Rien à installer sur le poste de l'utilisateur — Skolastix tourne sur le serveur de l'établissement. Au bureau, à la maison ou sur une tablette.
    link: /features#daily-use
    linkText: En savoir plus
  - icon: 🔓
    title: Open-source, installation gratuite
    details: Licence GNU AGPL v3. Chacun peut installer le serveur gratuitement et contribuer à son amélioration. Un serveur pour plusieurs établissements, ou un poste Windows autonome.
    link: /features#free-software
    linkText: En savoir plus
---

<div class="vp-doc" style="max-width: 1152px; margin: 4rem auto 0; padding: 0 24px;">

<DemoVideo />

## L'emploi du temps, comme une application de bureau

![La grille de l'emploi du temps d'une classe dans Skolastix](./guide/latest/screenshots/chef_etablissement/timetable-grid.png){.screenshot}

Skolastix réunit dans une même interface les données de l'établissement, le calcul et les
retouches manuelles. Le calcul tourne dans un *Web Worker* : l'interface ne gèle jamais, même
pendant une optimisation longue.

## Où en est le projet ?

Skolastix est en développement actif. Ses deux premiers modules, la pré-rentrée et l'emploi du
temps annuel, couvrent déjà tout le cycle de l'année ; les échanges avec STS-web et SIECLE sont
encore expérimentaux. La feuille de route prévoit ensuite l'emploi du temps au quotidien
(remplacements, absences, changements de salle), les conseils de classe et les rencontres
parents-professeurs : la page [Fonctionnalités](./features#coverage) en donne la carte. Les
nouvelles versions sont annoncées dans les [actualités](./news/).

Vous êtes chef d'établissement, adjoint chargé des emplois du temps, développeur ou simplement
curieux ? Venez en parler sur [le forum](https://skolastix.discourse.group/), ou suivez le code
sur [GitHub](https://github.com/Skolastix/skolastix).

</div>
