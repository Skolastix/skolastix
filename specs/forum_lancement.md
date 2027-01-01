# Lancement du forum — réglages et textes de départ

Forum : <https://skolastix.discourse.group/> (hébergement Discourse gratuit pour le libre, ouvert
le 2026-12-21). Ce document rassemble, pour la publication de la première version, **où régler
quoi** et **les textes à copier-coller**. Une fois le forum lancé, il pourra rejoindre
`specs/archive/`.

État constaté le 2026-12-31 : deux catégories par défaut (« Général », « Commentaires sur le
site »), un seul sujet visible (le « Bienvenue » automatique), description longue et contact vides,
chat activé avec trois canaux, un seul membre (l'administrateur).

> **Numéro de version.** Les textes supposent une première version **0.1.0** (celle de
> `frontend/package.json`). Remplacez-la partout si vous publiez sous un autre numéro.
>
> **Adresses d'administration.** Discourse réorganise régulièrement ses pages d'administration ;
> les adresses ci-dessous de la forme `…/admin/site_settings/category/all_results?filter=…`
> fonctionnent quelle que soit la version : elles ouvrent la liste de **tous** les réglages,
> filtrée sur le nom donné.

---

## 1. Réglages, dans l'ordre

Préfixe de toutes les adresses : `https://skolastix.discourse.group`.

| # | Quoi | Adresse | Valeur |
|---|---|---|---|
| 1 | Logos | `/admin/site_settings/category/all_results?filter=logo` | `logo` : `branding/discourse/` large clair ; `logo_dark` : large sombre ; `logo_small`, `large_icon`, `favicon` : carré |
| 2 | Couleurs | `/admin/customize/colors` | Nouvelle palette à partir de « Light », `tertiary` (liens, boutons) = `#0F766E` ; la définir par défaut |
| 3 | Page « À propos » | `/admin/config/about` (à défaut : `/admin/site_settings/category/all_results?filter=site_description`) | Résumé et description longue : § 2.1 |
| 4 | Contact | `/admin/site_settings/category/all_results?filter=contact` | `contact_email` : une adresse que vous relevez ; `site_contact_username` : votre compte |
| 5 | Pages légales | `/admin/site_settings/category/all_results?filter=company_name` puis `?filter=governing_law` et `?filter=city_for_disputes` | `company_name` : « le projet Skolastix » (comme sur skolastix.app) ; droit français ; ville de votre choix |
| 6 | Langue de l'interface au choix du membre | `/admin/site_settings/category/all_results?filter=allow_user_locale` | coché |
| 7 | Chat désactivé | `/admin/site_settings/category/all_results?filter=chat_enabled` | décoché |
| 8 | Étiquettes | `/admin/site_settings/category/all_results?filter=tagging_enabled` | coché |
| 9 | Solutions acceptées (si l'extension est proposée) | `/admin/site_settings/category/all_results?filter=solved_enabled` | coché, puis activé dans la catégorie Entraide (§ 1 bis) |

### 1 bis. Catégories

- Liste : `/categories` ; créer : `/new-category`.
- Modifier une catégorie : `/c/<slug>/edit/general` ; son **modèle de sujet** :
  `/c/<slug>/edit/topic-template` ; ses droits (lecture seule pour Annonces) :
  `/c/<slug>/edit/security`.
- Fixez le *slug* vous-même (onglet Général) : sans accent, il donne des adresses stables.

| Catégorie | Slug | Couleur | Description (première ligne affichée dans la liste) | Réglages |
|---|---|---|---|---|
| Annonces | `annonces` | `0F766E` | Nouvelles versions, démonstration en ligne, événements. Abonnez-vous pour être prévenu. | Sécurité : `everyone` = **Voir** seulement ; vous seul publiez |
| Entraide | `entraide` | `B45309` | Une question sur l'installation ou l'utilisation de Skolastix ? C'est ici. Jamais de nom d'élève ni d'enseignant dans vos messages. | Modèle de sujet : § 2.4 ; solution acceptée |
| Idées et suggestions | `idees` | `7C3AED` | Ce qui manque, ce qui pourrait être mieux : vos besoins orientent la feuille de route. | — |
| Retours d'établissements | `retours` | `15803D` | Présentez votre établissement, racontez votre mise en place, partagez vos astuces. | — |
| Contribuer | `contribuer` | `475569` | Code, traductions, documentation, tests : comment participer au projet. | — |
| À propos du forum | (garder) | (garder) | Le forum lui-même : organisation, fonctionnement, suggestions. | Renommer « Commentaires sur le site » |
| Général | (garder) | (garder) | Ce qui ne rentre dans aucune autre catégorie. | Garder ou supprimer |

Étiquettes à créer (`/tags`, ou au fil des sujets) : `installation-windows`, `installation-serveur`,
`emploi-du-temps`, `pre-rentree`, `demi-pension`, `import-sts`, `impression`, `assistant-ia`,
`v0-1-0`, `english`.

### 1 ter. Sujets à publier

| Texte | Où | Adresse |
|---|---|---|
| § 2.2 Bienvenue | **remplace** le message automatique | `/t/5` (crayon sous le premier message) |
| § 2.3 Annonce 0.1.0 | Annonces, étiquette `v0-1-0` | `/new-topic` ; puis clé à molette › **Épingler** › « globalement » |
| § 2.4 À lire avant de poster | Entraide | `/new-topic` ; épingler dans la catégorie |
| § 2.5 Règles | page FAQ du forum | `/faq` (crayon : c'est un sujet modifiable) |
| § 2.6 Installer Skolastix | Entraide, étiquettes d'installation | `/new-topic` |
| § 2.7 Présentez-vous | Retours d'établissements | `/new-topic` ; épingler dans la catégorie |
| § 2.8 Vos attentes | Idées et suggestions | `/new-topic` |
| § 2.9 Comment contribuer | Contribuer | `/new-topic` ; épingler dans la catégorie |

---

## 2. Textes

### 2.1 Page « À propos »

**Résumé** (une ligne) :

> Le forum de Skolastix, suite libre de gestion d'établissement scolaire, et de Klepsydrix, son
> application d'emplois du temps.

**Description longue** :

```markdown
Skolastix est une suite **libre** (licence GNU AGPL v3) de gestion d'établissement scolaire :
collèges, lycées, cités scolaires. Sa première application, **Klepsydrix**, construit les emplois
du temps, de l'import STS-web à la grille publiée.

Ce forum est l'endroit pour poser vos questions, partager vos retours d'expérience et discuter de
la suite du projet. On y écrit en français ; *English is welcome too.*

- Site : https://skolastix.app
- Guides : https://skolastix.app/documentation
- Code source : https://github.com/Skolastix/skolastix

**Une règle d'or : jamais de données personnelles d'élèves ou de personnels sur le forum.**
Anonymisez vos captures et vos bases avant de les partager.
```

### 2.2 Bienvenue (remplace le sujet `/t/5`)

**Titre** : `Bienvenue sur le forum de Skolastix !`

```markdown
Bonjour et bienvenue !

**Skolastix** est une suite libre de gestion d'établissement scolaire, pensée pour les collèges,
les lycées et les cités scolaires. Sa première application, **Klepsydrix**, construit les emplois
du temps :

- modéliser l'établissement (classes, groupes, enseignants, salles, grille horaire), en partant
  d'un export STS-web ;
- préparer la rentrée : MEF, TRMD, services, génération des cours et des groupes ;
- placer les cours automatiquement avec un moteur de contraintes, puis ajuster à la main par
  glisser-déposer ;
- consulter, imprimer, partager.

Le logiciel s'installe sur un serveur ou sur un simple poste Windows, sans droits
d'administrateur. Il est publié sous licence GNU AGPL v3 : chacun peut l'utiliser, l'étudier, le
modifier et le redistribuer.

### Par où commencer sur ce forum ?

- :loudspeaker: **[Annonces](/c/annonces)** : les nouvelles versions. Cliquez sur la cloche de la
  catégorie pour être prévenu.
- :sos: **[Entraide](/c/entraide)** : une question, un blocage ? Lisez d'abord le message épinglé
  en tête de la catégorie.
- :bulb: **[Idées et suggestions](/c/idees)** : ce qui vous manque.
- :school: **[Retours d'établissements](/c/retours)** : présentez-vous !
- :wrench: **[Contribuer](/c/contribuer)** : code, traductions, documentation.

### Une seule règle d'or

**Jamais de données personnelles d'élèves ou de personnels sur le forum** : pas de noms dans les
captures d'écran, pas de base réelle en pièce jointe. Le jeu de démonstration (une cité scolaire
fictive) suffit presque toujours à montrer un problème.

Le projet en est à sa toute première version : vos questions et vos retours, même modestes, nous
aident énormément. À bientôt !

---

*English speakers: welcome! The forum is mostly in French, but questions in English are just as
welcome. You can switch the forum interface to English in your preferences.*
```

### 2.3 Annonce de la version 0.1.0

**Titre** : `Skolastix 0.1.0 : la première version est disponible`

```markdown
La première version de Skolastix est publiée ! :tada:

Elle contient **Klepsydrix**, l'application d'emplois du temps de la suite, et couvre le cycle
complet de construction de l'emploi du temps annuel.

### Ce qu'elle sait faire

- **Modéliser l'établissement** : classes, parties de classe et groupes, enseignants et
  personnels, salles, matières, matériels, calendrier (vacances, semaines A/B), grille horaire ;
  import depuis **STS-web** et export montant de l'emploi du temps.
- **Préparer la rentrée** : MEF, TRMD, services des enseignants, génération automatique des cours
  et des groupes (options, spécialités, dédoublements).
- **Placer les cours automatiquement** : vœux et contraintes de chaque ressource, attribution des
  salles, optimisation, semaines A/B. Le moteur de calcul tourne directement dans le navigateur.
- **Ajuster à la main** : glisser-déposer instantané, carte de chaleur des créneaux, explication
  en clair de chaque conflit. Un emploi du temps n'est **jamais** enregistré avec un chevauchement.
- **Exploiter** : visualiseur par classe, enseignant ou salle, impression PDF, comptes et droits
  par établissement, connexion par fournisseur d'identité (OpenID Connect).

### L'installer

- **Poste Windows**, sans droits d'administrateur : installateur ou archive portable sur la
  [page de la version](https://github.com/Skolastix/skolastix/releases).
- **Serveur Ubuntu 26.04** : paquet `.deb` et dépôt APT ; **autre système** : script
  `install.sh`. Tout est dans le
  [guide du super-administrateur](https://skolastix.app/guide/latest/super-administrator-guide).
- **Pour essayer** : un jeu de démonstration (une cité scolaire fictive, collège et lycée) se crée
  au premier lancement. Voir la page [Essayer](https://skolastix.app/demo).

Pour construire votre premier emploi du temps pas à pas : le
[guide du chef d'établissement](https://skolastix.app/guide/latest/school-head-guide).

### Ce qui n'est pas encore là

- La **démonstration en ligne** est en préparation : elle sera annoncée ici.
- L'emploi du temps **au quotidien** (remplacements, absences, changements de salle), les conseils
  de classe et les rencontres parents-professeurs sont sur la
  [feuille de route](https://github.com/Skolastix/skolastix/blob/main/specs/roadmap.md).
- La version Windows fonctionne avec SQLite uniquement ; PostgreSQL demande une installation
  serveur.
- Les guides sont pour l'instant en français seulement.

### Vos retours

C'est une première version : il y aura des aspérités. Une question ou un problème ?
**[Entraide](/c/entraide)**. Une idée ? **[Idées et suggestions](/c/idees)**. Et si vous l'essayez
dans votre établissement, racontez-le dans **[Retours d'établissements](/c/retours)** !

---

*Skolastix 0.1.0 is out: the first release of an open-source school management suite, with
Klepsydrix, its timetabling application. Download it from the
[release page](https://github.com/Skolastix/skolastix/releases); questions in English are welcome
in [Entraide](/c/entraide).*
```

### 2.4 Entraide — message épinglé et modèle de sujet

**Titre du message épinglé** : `À lire avant de poser une question`

```markdown
Pour qu'on puisse vous aider vite, une bonne question contient :

1. **La version, la base et le navigateur** : dans Skolastix, ouvrez le menu **Aide** (le point
   d'interrogation en haut à droite), cliquez sur **Copier** en bas du menu, puis collez dans
   votre message.
2. **Comment il est installé** : poste Windows, serveur (paquet `.deb` ou `install.sh`),
   installation de développement.
3. **Ce que vous faisiez**, étape par étape, **ce que vous attendiez** et **ce qui s'est passé**.
4. Le **message d'erreur exact**, et une capture d'écran si elle aide.

Avant de poster, un coup d'œil à la [documentation](https://skolastix.app/documentation) et une
recherche sur le forum (la loupe en haut à droite) répondent souvent à la question.

### :warning: Données personnelles

Les bases d'un établissement contiennent des données personnelles d'élèves — souvent mineurs — et
de personnels. **Ne publiez jamais** :

- de noms, prénoms, dates de naissance, adresses ;
- de capture d'écran où ils apparaissent sans être masqués ;
- de base de données ou d'export réel en pièce jointe.

Si un problème ne se reproduit pas sur le jeu de démonstration, dites-le : nous verrons ensemble
comment l'étudier sans exposer de données.

### Après la réponse

Si une réponse a résolu votre problème, marquez-la comme **solution** (la case sous le message) :
elle aidera les suivants.
```

**Modèle de sujet** de la catégorie (`/c/entraide/edit/topic-template`) :

```markdown
**Informations (menu Aide › Copier, puis coller ici) :**

**Installation :** poste Windows / serveur (.deb) / serveur (install.sh) / développement

**Ce que je faisais :**

**Ce que j'attendais :**

**Ce qui s'est passé (message d'erreur exact) :**

<!-- Rappel : aucun nom d'élève ni de personnel, ni dans le texte ni dans les captures. -->
```

### 2.5 Règles du forum (page `/faq`)

Garder le texte de Discourse et **ajouter en tête** :

```markdown
## Les règles propres à ce forum

- **Aucune donnée personnelle d'élève ou de personnel**, ni dans les messages, ni dans les
  captures, ni en pièce jointe. Un message qui en contient sera masqué le temps d'être corrigé.
- **Un sujet par question**, dans la bonne catégorie : il sera plus facile à retrouver.
- **Bienveillance** : les personnes qui répondent le font sur leur temps, les personnes qui
  demandent découvrent peut-être le logiciel.
- **Pas de démarchage** commercial ; parler d'un service autour de Skolastix (hébergement,
  formation) est bienvenu dans le sujet qui s'y prête, sans insister.
- Les problèmes confirmés deviennent un ticket sur
  [GitHub](https://github.com/Skolastix/skolastix/issues), avec un lien vers la discussion.
```

### 2.6 Installer Skolastix

**Titre** : `Installer Skolastix : quelle méthode choisir ?`

```markdown
Trois façons d'installer Skolastix, selon votre situation.

### Un poste Windows, sans serveur

La solution la plus simple pour un établissement sans infrastructure, ou pour essayer.

- Téléchargez `Skolastix-<version>-setup.exe` sur la
  [page des versions](https://github.com/Skolastix/skolastix/releases) : il s'installe **sans
  droits d'administrateur**. Variante : l'archive `.zip`, à extraire, puis double-clic sur
  `Skolastix.cmd`.
- Au premier lancement, choisissez une **base vide** (vous créez le compte administrateur) ou la
  **base de démonstration**.
- Le navigateur s'ouvre sur l'application ; une icône près de l'horloge permet de l'ouvrir de
  nouveau, de chercher une mise à jour, de revenir à la version précédente ou de quitter.
- Limites : base SQLite uniquement, un seul poste.

### Un serveur Ubuntu 26.04 LTS

Paquet `.deb` et dépôt APT, rien à compiler : `sudo apt install skolastix`. Une même instance
héberge plusieurs établissements, chacun dans sa base (SQLite ou PostgreSQL). Voir le
[guide du super-administrateur](https://skolastix.app/guide/latest/super-administrator-guide),
§ 2.9.

### Un autre système Linux (ou macOS)

Le script `install.sh` du dépôt installe les dépendances et compile le tout ; un service systemd
et une configuration de reverse proxy HTTPS sont fournis. Voir le même guide, § 2.

---

Un souci d'installation ? Répondez ici ou ouvrez un sujet dans Entraide avec l'étiquette
`installation-windows` ou `installation-serveur`.
```

### 2.7 Présentez-vous

**Titre** : `Présentez-vous !`

```markdown
Vous découvrez Skolastix, vous l'essayez ou vous l'utilisez ? Dites-nous en quelques lignes :

- votre **rôle** (personnel de direction, CPE, enseignant, informaticien, développeur…) ;
- le **type d'établissement** (collège, lycée général, professionnel, cité scolaire…) et sa
  taille approximative — sans le nommer si vous préférez ;
- l'**outil** que vous utilisez aujourd'hui pour vos emplois du temps ;
- ce que vous **attendez** de Skolastix, ou ce qui vous a fait venir.

Ces réponses nous aident à savoir pour qui nous travaillons. Je commence : …
```

(Terminez par votre propre présentation.)

### 2.8 Vos attentes

**Titre** : `Qu'attendez-vous de Skolastix ?`

```markdown
La [feuille de route](https://github.com/Skolastix/skolastix/blob/main/specs/roadmap.md) prévoit
notamment :

- l'emploi du temps **au quotidien** : remplacements, absences, changements de salle ;
- les **conseils de classe** ;
- les **rencontres parents-professeurs**.

Qu'est-ce qui compterait le plus pour vous ? Qu'est-ce qui vous empêche aujourd'hui d'adopter
Skolastix dans votre établissement ? Une idée précise mérite son propre sujet dans cette
catégorie : décrivez le **besoin** (ce que vous voulez obtenir) plutôt que la solution, et donnez
un exemple concret.
```

### 2.9 Comment contribuer

**Titre** : `Comment contribuer à Skolastix`

```markdown
Skolastix est un logiciel libre : toutes les contributions sont bienvenues, et toutes ne
demandent pas de savoir programmer.

- **Essayer et signaler** : un problème décrit précisément dans [Entraide](/c/entraide) est déjà
  une contribution.
- **Documentation** : les guides sont écrits en Markdown dans le dossier `user_doc/` du dépôt et
  republiés sur le site ; une correction se propose par une *pull request*.
- **Traductions** : l'interface est traduite par catalogues `gettext` (`.po`) ; les guides sont
  pour l'instant en français seulement.
- **Code** : le dépôt est sur [GitHub](https://github.com/Skolastix/skolastix). Backend Python
  (FastAPI, SQLAlchemy), interface Vue 3 et TypeScript, moteur de calcul en Rust (SolverForge).
  Avant de commencer, lisez `AGENTS.md` (principes de développement) et `specs/architecture.md` ;
  pour un changement important, ouvrez d'abord une discussion ici.

Licence : GNU AGPL v3.
```
