# Décomposer un cours composé : rendre l'assistant compréhensible — proposition

*Proposition du 31 décembre 2026, non décidée. Maquettes dans
[proposition_decomposition_cours/](proposition_decomposition_cours/) (`maquettes.html`, figures en PNG,
captures réelles `reel-*.jpg` ; rejouer avec `node specs/proposition_decomposition_cours/capture.mjs`).*

Point de départ : l'assistant « Décomposer le cours » lancé sur « Barrette LV2 2nde » (cours 848 de la
démonstration, un cours composé du lycée créé par les barrettes de la démo). Trois remarques :

1. la liste « Mode de répartition temporelle » reste vide, sans qu'on comprenne quoi faire ;
2. les listes Classes, Groupes et Parties de classe proposent toute la base, alors que la fiche du cours
   a déjà limité ses ressources ;
3. l'écran reproduit celui d'EDT (« Préciser les cours complexes ») mais reste difficile à comprendre ;
   Skolengo ne propose que deux gestes, « aligner verticalement » et « aligner horizontalement »,
   combinables.

Et trois questions : une mini-grille du résultat avec une barre des périodes (comme EDT), la mise en
évidence des cours à décomposer, l'impact d'un cours composé pas encore décomposé.

Les captures de l'écran actuel accompagnent les constats C1 et C2 ; les maquettes (figures 1 à 6)
accompagnent les propositions qu'elles illustrent.

Règle de conception reprise des chantiers précédents : **tout est générique** (champs, widgets et
options de `GenericWizard`, `GenericForm`, `GenericList`), sauf deux composants graphiques propres à
l'emploi du temps : la **mini-grille** du cours et la **barre des périodes**.

---

## 1. Ce que fait l'assistant aujourd'hui

`Course.__actions__::compose_course` (`timetable_base/models/course.py`), action `wizard` de la fiche
du cours (menu **Actions › Décomposer le cours**, cours non placé seulement), deux étapes
`GenericWizard` :

| Étape | Contenu | Appel |
|---|---|---|
| 1. Mapping et mode de répartition | une liste intégrée (`list_preview`) : une ligne par futur enfant — professeurs, matière, groupes, parties de classe, classes (avec un sous-mode par classe : partie de classe, classe entière, dédoublement F-G, dédoublement alphabétique), salles ; puis le **mode de répartition temporelle** (liste de 1 à 9) | `rpc_preview_composition` |
| 2. Aperçu des cours enfants (brouillon) | une liste des enfants générés : matière, semaine, durée, décalage, périodes, professeurs, public, « Ressources à créer » | `rpc_save_composition` |

Les neuf modes sont ceux d'EDT (`CompositionModeOption.MODE_LABELS`, `composition_mode.py`) :

| N° | Libellé | Ce que l'assistant génère |
|---|---|---|
| 1 | 1 séance par professeur | un enfant par ligne, en parallèle |
| 2 | Alternance par quinzaine | deux enfants par ligne, semaine A et semaine B |
| 3 | Barrette (rotation mi-cours) | deux demi-séances par ligne, les professeurs changent de groupe à mi-cours |
| 4 | Barrette + alternance quinzaine | le mode 3, en semaine A et en semaine B |
| 5 | Rotation quinzaine croisée | les professeurs changent de classe chaque quinzaine |
| 6 | Alternance tri-hebdomadaire | trois groupes pour deux classes |
| 7 | Périodes fixes | un groupe au premier semestre, l'autre au second |
| 8 | Barrette sur périodes multiples | les professeurs changent de groupe à chaque période |
| 9 | Alternance profs / périodes | un groupe unique change de professeur à chaque période |

Disponibilité (`CompositionModes.get_available_modes`) : modes 1 et 2 dès une ligne « valide », 3 et 4
avec deux lignes et une durée divisible en deux créneaux, 5 avec deux lignes, 6 avec trois, 7 à 9
avec deux lignes et un cours rattaché à au moins deux périodes.

---

## 2. Constats

### C1. La liste des modes est vide tant qu'une ligne n'a pas de « cible » — et rien ne le dit

Une ligne n'est **valide** que si elle a **un professeur ET une cible** : un groupe, une partie de
classe ou une classe (`get_available_modes`, `valid_mapping`). Sans ligne valide, aucun mode.

À l'ouverture, les lignes viennent de `Course.composition_mapping` : la dernière répartition validée
dans l'assistant (`composition_config`), sinon `CompositionModes.default_mapping`, qui fait **une
ligne par professeur** avec, comme cible, **les classes du cours**. Le cours 848 n'a pas de classe :
c'est une barrette de **groupes** (`2LVBALL1`, `2LVBESP1`, `2LVBESP2`, `2LVBITA1`, et leurs parties
de classe). Ses quatre lignes ont donc un professeur et une matière, **aucune cible** : la liste des
modes reste vide (capture `reel-1-assistant-modes-vides.jpg`). Il faut, sur chaque ligne, choisir un
groupe (ou une partie, ou une classe) pour voir apparaître les modes — rien à l'écran ne l'indique.

Deux défauts aggravent le cas :

- **l'assistant ignore les enfants existants**. Le cours 848 a déjà ses quatre enfants (la démo les a
  créés en regroupant les cours de chaque langue). Faute de `composition_config`, l'assistant repart
  de zéro ; et « Valider » **supprimerait ces enfants** pour les recréer (`rpc_save_composition`
  supprime d'abord tous les enfants). Même chose pour tout cours composé créé par « Regrouper en un
  cours composé » ;
- **les cours composés issus des alignements** (pré-rentrée, « Générer les cours »,
  `_courses_from_alignment`) n'ont **ni groupes ni parties** — seulement classes et professeurs : le
  mapping par défaut y a des cibles (les classes), ce cas-là fonctionne. C'est le cas « groupes
  seulement » (barrettes de langues, spécialités) qui bloque.

![Capture — l'assistant aujourd'hui sur le cours 848 : des lignes sans public, la liste des modes vide](proposition_decomposition_cours/reel-1-assistant-modes-vides.jpg)
*Capture — l'assistant aujourd'hui sur le cours 848 : des lignes sans public, la liste des modes vide*

### C2. Les listes de l'étape 1 proposent toute la base

Les colonnes Groupes, Parties de classe, Classes (et Professeurs, Salles) de l'étape 1 déclarent leur
ressource (`resource: "groups"`…) **sans domaine** : `name_search` renvoie toute la base. Sur la
capture `reel-2-groupes-non-filtres.jpg`, une barrette de **2nde du lycée** se voit proposer
`6LV1ALL1`, `5LV2ESP2`… — les groupes du **collège**.

Le mécanisme générique existe déjà : un domaine de colonne peut lire la fiche qui contient la liste
(`{"field": "parent.group_ids"}`, `utils/fieldExpressions.ts`, comme `parent` dans Odoo), et
`OwnedRelationField` (liste intégrée one2many) pose cette fiche sur ses colonnes (`relationParent`).
Seul **`ListPreviewField`** (la liste de l'assistant) ne le fait pas. Le correctif est donc :

- `ListPreviewField.vue` pose `relationParent: parentRecord` sur ses colonnes, comme
  `OwnedRelationField.vue` (générique, toutes les listes d'assistant en profitent) ;
- les colonnes de `compose_course` reçoivent un domaine : `[["id", "in", {"field": "parent.group_ids"}]]`
  pour Groupes, de même pour Parties de classe (`class_part_ids`), Classes (`division_ids`),
  Professeurs (`teacher_ids`).

Question ouverte (D1) : faut-il **interdire** les ressources hors du cours, ou seulement les
**proposer en premier** ? EDT ventile les ressources du cours ; un professeur oublié s'ajoute à la
fiche du cours. Proposition : interdire (le cours reste la source de vérité), et le dire dans l'aide
de la colonne.

![Capture — la liste Groupes d'une barrette de 2nde propose les groupes du collège](proposition_decomposition_cours/reel-2-groupes-non-filtres.jpg)
*Capture — la liste Groupes d'une barrette de 2nde propose les groupes du collège*

### C3. Un écran fidèle à EDT, mais opaque

- le vocabulaire est celui du code : « Mapping », « Mode de répartition temporelle », « Décalage »,
  « Partie de classe / Classe entière / Dédoublement F-G / Dédoublement Alpha » ;
- les modes sont une liste numérotée de libellés courts, sans schéma : il faut connaître EDT ;
- on ne **voit** le résultat qu'à l'étape 2, et sous forme de tableau (semaine, durée, décalage) : pas
  de vue du cours dans le temps ;
- la barre « Regrouper par / Filtrer » de la liste intégrée n'a pas de sens pour quatre lignes ;
- le mode « Partie de classe » crée **une partie par matière** : deux lignes de la même matière
  reçoivent la même partie (constaté le 29 décembre, voir le correctif du dédoublement) — piège pour
  qui veut un dédoublement.

### C4. Comparaison avec EDT, Skolengo et Charlemagne

**EDT** (fenêtre « Préciser les cours complexes », guide pratique 2023 p. 96-104 ; base de
connaissance, fiches [27](https://docs.index-education.com/docs_fr/fr-edt-support-fiche-4130-27-creer-un-cours-complexe.php),
[4965](https://docs.index-education.com/docs_fr/fr-edt-support-fiche-4130-4965-faire-des-precisions-par-periode-dans-un-cours-complexe.php),
[37](https://docs.index-education.com/docs_fr/fr-edt-support-fiche-4130-37-search.php)) :

- une ligne par **professeur** (pas par ligne libre) : matière (crayon = matière préférée), classe
  (double-clic : parties, demi-classes, classe entière), groupe (repris s'il existe, créé sinon) ;
- le choix du mode ne propose que les modes possibles, **chacun avec un pictogramme** ;
- en bas, une **prévisualisation** : une mini-grille du cours (une colonne par séance, Q1/Q2 pour les
  quinzaines), modifiable (durée, quinzaine, ressources de la séance) ;
- option **« Afficher la barre des périodes »** : une barre « Semestre 1 | Semestre 2 » sous la
  mini-grille ; on « allume » une période avant de modifier les séances, les changements ne valent
  que pour elle ;
- dans la liste des cours, une colonne **« R. » (Répartition)** : icône bleue (précisé) ou rouge
  (insuffisamment précisé), triable ; deux extractions prédéfinies (« cours dont les précisions ne
  permettent pas le placement », « insuffisamment définis pour PRONOTE ») ;
- « Éditer › Aligner la sélection » (regrouper) et « Transformer les cours complexes en cours simples »
  (dissocier) — désormais présents chez nous (actions groupées du 30 décembre).

**Skolengo** (d'après votre description ; je n'ai pas pu vérifier l'écran) : deux commandes,
« aligner verticalement » et « aligner horizontalement », combinables pour une matrice 2 × 2. Pas de
création de groupes : on aligne des cours qui ont déjà leur public. C'est la limite : Skolastix, comme
EDT, **crée** les groupes et parties manquants au moment de la décomposition (« Ressources à créer »).

**Charlemagne** (Aplim, manuel d'utilisation 2023, `edt_analysis/Aplim Charlemagne EDT/`, § 8.e « Création
manuelle d'un cours composé », § 9.4 « Assistant de création de cours composés », § 9.5, § 9.6, et la
procédure « Assistant Bac général ») :

- **de bas en haut uniquement** : « un cours composé est un assemblage d'au moins deux cours
  simples » (ex. des cours de LV2). On filtre la fenêtre des cours, on sélectionne les cours simples,
  on clique « Créer un cours composé ». Il n'y a pas de « cours complexe à préciser » comme dans EDT :
  le public de chaque cours simple est déjà fixé ;
- **une seule question d'organisation** : les cours simples sont-ils plutôt **« côte à côte »** ou **« les
  uns en dessous des autres »** ; puis des flèches pour les ranger dans l'ordre voulu, et des réglages
  facultatifs (jour, tranche horaire, matière, salle, durée, périodicité, fréquence, ajout d'un cours
  simple). C'est exactement le geste décrit pour Skolengo, et la base du mode simplifié (P2) ;
- **un assistant qui propose des regroupements** : sur quatre critères — langues vivantes (LV1, LV2,
  LV3…), parties de classe (dédoublement, détriplement), trimestres ou semestres, alternances A / B —
  on choisit les classes à lier, l'assistant propose des cours composés, on retire ou déplace des cours
  simples, on fusionne deux propositions, puis on valide : tous les cours composés proposés sont créés.
  Les quinzaines A / B y sont facultatives, « le placement les crée automatiquement » ;
- **les groupes ne sont pas créés par la composition** : ils existent avant (voir « Groupes et parties
  de classe dans Charlemagne » ci-dessous) ;
- **autour** : « Fusionner des cours composés », convertir un cours hebdomadaire en deux cours de
  quinzaine (A et B), une **aire de placement** (« lier deux cours sur une période avec plus de
  flexibilité qu'un cours composé »), un placement automatique **limité aux cours composés** pour les
  placer d'abord (« les plus complexes à placer »), et le **taux d'occupation prévisionnel** par classe,
  enseignant et salle, qui baisse quand on fait les barrettes.

| | EDT | Skolengo | Charlemagne | Skolastix aujourd'hui |
|---|---|---|---|---|
| Point de départ | un cours qui porte toutes les ressources, puis « préciser » | des cours existants | des cours simples existants | les deux : « Décomposer » (haut en bas), « Regrouper » (bas en haut, 30 déc.) |
| Organisation | 9 modes avec pictogrammes, puis retouche sur une mini-grille | aligner verticalement / horizontalement | côte à côte / les uns en dessous des autres, ordre aux flèches | 9 modes en liste, tableau des enfants |
| Groupes et parties | créés ou repris à la précision | jamais créés | jamais créés par la composition ; créés avant (TRM, assistants, à la main) | créés à la décomposition (« Ressources à créer ») ; aussi avant (import STS, spécialités, génération des cours) |
| Partie de classe | brique à part : partition, parties, liens | ? | un type de groupe (« dédoublement / détriplement ») | brique à part : partition, parties, liens |
| Deux groupes compatibles en parallèle | par la structure (parties disjointes d'une partition) | ? | par les élèves (« aucun élève en commun »), groupes peuplés seulement | par la structure, comme EDT |
| Périodes | modes 7 à 9, barre des périodes | — | cours en trimestre / semestre, assistant | modes 7 à 9 |
| Proposer des regroupements | — (alignements de la pré-rentrée) | — | assistant sur 4 critères | — (la démo le fait pour ses barrettes, 30 déc.) |
| Repérer les cours à finir | colonne « R. » bleue / rouge, deux extractions | ? | — (pas de notion de précision) | cours composé partiel : anomalie bloquante, filtre « Décomposition incomplète » ; cours simple à plusieurs professeurs : l'audit STS seulement (C5) |
| Placement | cours de premier niveau | ? | option « uniquement les cours composés », priorité propre | cours de premier niveau |

#### Groupes et parties de classe dans Charlemagne

Vérifié dans le manuel 2023 (§ 5.5 « Ventilation par classe / groupe », § 5.5.d « Génération des
groupes », § 7.6 « Groupes », § 9.4, procédure « Assistant Bac général »).

**Où naissent les groupes.** Toujours avant la composition :

1. **à la génération du TRM** : on ventile des heures sur un groupe (classes choisies au clic droit) ;
   en générant les services, une fenêtre « Génération des groupes » applique des **règles de nommage**
   (code d'établissement, de matière, de classe, numérotation) aux groupes et, si des heures de
   dédoublement ou de détriplement ont été saisies, aux parties de classe ;
2. **l'assistant de création des parties de classe** (écran Groupes) : cocher des classes, choisir 2 ou
   3 parties, valider — il crée `3A_GR1`, `3A_GR2`… ;
3. **l'assistant « Bac général »** : les groupes de spécialité **avec leurs élèves**, et les cours
   composés des barrettes (répartition des heures, ex. 2 h + 2 h) ;
4. **à la main**, dans l'écran Groupes.

Le manuel insiste : ces groupes servent « dans les emplois du temps, dans STS-Web et dans la gestion
des notes tout au long de l'année scolaire », d'où la vigilance sur le nommage.

**La partie de classe est un type de groupe.** Charlemagne connaît trois types de groupes : les
groupes **simples** (noirs), qui ont au moins une classe — « il n'existe pas de groupe sans classe
associée » ; les groupes **flexibles** (bleus), sans élèves dans Charlemagne, pour l'appel et le cahier
de textes ; les groupes de **dédoublement ou de détriplement** (violets), « qui partagent la classe en 2
ou en 3 ». La « gestion manuelle des parties de classe » sert à déclarer que deux groupes créés à la
main sont les deux moitiés d'une classe. Il n'y a pas de **partition** : un groupe inter-classes
(une langue sur 3A et 3B) n'est pas la réunion de parties de classe.

**Conséquence sur le parallélisme.** Pour savoir si deux groupes peuvent avoir cours en même temps,
Charlemagne regarde **leurs élèves** : le bouton « groupes compatibles en placement » liste « les
groupes liés à des mêmes classes mais qui n'ont aucun élève en commun » — « ce sont les groupes que
l'on peut mettre dans un même cours composé » — et l'outil « ne fonctionne que lorsque les groupes
sont peuplés ». Chez EDT comme chez nous, c'est la **structure** qui le garantit : deux parties d'une
même partition sont disjointes avant même d'avoir des élèves (`ClassPart`, `Partition`, liens entre
parties de classe).

**Ne pas créer les groupes dans l'assistant : avantages.**

- L'assistant ne fait qu'une chose, l'organisation dans le temps : pas d'effet de bord, ni groupe en
  double ni groupe orphelin. Chez nous, la création à la décomposition a demandé un nettoyage des
  parties et groupes orphelins à la recomposition (`cleanup_orphaned_resources`) et des ressources
  « à créer » pour ne rien écrire pendant l'aperçu.
- Les groupes sont des objets durables (appel, notes, STS-web) : ils naissent dans une étape
  délibérée, avec des règles de nommage, pas au détour d'une manipulation d'emploi du temps.
- Un groupe créé une fois sert à plusieurs cours (les 3 h de LV2 d'un même groupe).
- Il découle d'une ligne de moyens (ventilation du TRM), donc d'un service : la remontée STS est plus
  sûre.
- Dissocier un cours composé ne détruit rien.

**Inconvénients.**

- Tout se prépare avant : un groupe manquant oblige à quitter l'assistant, le créer, revenir ; un simple
  dédoublement demande deux écrans.
- Rien ne garantit que des cours mis côte à côte sont compatibles tant que les groupes n'ont pas leurs
  élèves (vérification par les élèves, tardive dans la préparation).
- L'assistant ne dit pas « qui voit qui » : si le public d'un cours simple est faux, il faut corriger
  ce cours avant de composer.
- Les configurations construites sur le moment (trois groupes pour deux classes, parties par matière)
  supposent de créer les groupes à la main d'abord.

**Pour Skolastix.** L'essentiel des groupes naît déjà en amont, comme chez Charlemagne : import
STS-web, assistant des groupes de spécialité, génération des cours depuis les services. La création à
la décomposition sert surtout aux cours composés **générés depuis les alignements**, qui n'ont que des
classes. D'où le partage proposé en P2 : un mode simplifié qui ne crée rien (comme Charlemagne et
Skolengo), un mode complet qui garde la création (comme EDT) — en gardant l'avantage des partitions :
la compatibilité se vérifie avant d'avoir des élèves.

### C5. Impact d'un cours composé non décomposé (dans Skolastix)

**Ce qu'est un cours composé chez nous.** `is_composed` n'est pas un choix : il est **calculé**, vrai
dès que le cours a des enfants, faux sinon (`Course._compute_is_composed`). Il n'existe donc pas de
« cours composé sans enfant ». Un cours à plusieurs professeurs ou plusieurs groupes **qui n'a pas
d'enfant** est un **cours simple à plusieurs ressources** : c'est lui, le cours « pas encore
décomposé », ce qu'EDT appelle un « cours complexe non précisé ».

Le statut de décomposition ne concerne que les cours qui ont des enfants (`recompute_status`) :
« Décomposé » (`FULLY_VENTILATED`) quand chaque ressource du parent est portée par au moins un enfant,
« Partiel » (`PARTIALLY_VENTILATED`) sinon, avec la liste des ressources orphelines
(`underventilated_resource_ids`). « Non décomposé » (`UNVENTILATED`) n'existe qu'un instant, pendant
la suppression du dernier enfant ; un cours sans enfant n'a pas de statut de décomposition.

Il y a donc deux situations « pas finies », à ne pas confondre :

| Domaine | Cours simple à plusieurs ressources (pas encore décomposé) | Cours composé partiellement décomposé | Où |
|---|---|---|---|
| Placement automatique | placé d'un bloc avec toutes ses ressources | placé d'un bloc avec **toutes** les ressources du parent ; les enfants suivent (décalage). **Pareil pour un cours entièrement décomposé** : le calcul ne voit que le parent | `course_placement_common.py` (cours de premier niveau seulement) |
| Tableau de bord | rien ne le signale | anomalie **bloquante** « Cours composés non entièrement ventilés » | `timetable_base/ui.json`, `unventilated_composed_courses` |
| Avancement du placement | compté comme un cours | les enfants sont comptés, le parent jamais (sinon il serait compté deux fois) | tuiles `placement`, `unplaced_courses` (domaine `is_composed = false`) |
| Emploi du temps des élèves | présent pour tous ses élèves, avec tous ses professeurs sur une même case | seuls les enfants y figurent : l'élève d'un groupe porté par aucun enfant ne voit pas le cours | `student_timetable.py` (cours non composés) |
| Impressions (classe, enseignant, salle) | imprimé pour chacune de ses ressources | seuls les enfants sont imprimés : un professeur, un groupe ou une salle porté par aucun enfant ne voit pas le cours | `reports/timetable.py::_leaf_courses_for_resource` |
| Remontée STS-web | anomalie **bloquante** s'il a plus d'un professeur sans être déclaré en co-enseignement | anomalie **bloquante** « cours composé pas entièrement décomposé » | `sts_audit.py` : `_co_enseignement_non_declare`, `_cours_composes_non_precises` |
| Élèves détachés, aménagements, accompagnement | acceptés | refusés sur le parent, acceptés sur les enfants | `student_course_adjustment.py`, `accompaniment.py` |
| Attribution des salles | prise en compte | prise en compte (parent ou enfant) | `classroom_assignment_common.py` |

**En résumé, pour Skolastix.** Le statut de décomposition ne change **ni le placement ni
l'avancement** : un parent réserve toujours toutes ses ressources sur toute sa durée, qu'il soit
décomposé entièrement ou en partie. Une décomposition incomplète change **l'affichage** : une ressource
portée par aucun enfant ne voit pas le cours (emploi du temps des élèves, impressions), et le cours
bloque la remontée STS. Le cours pas encore décomposé, lui, se place, se compte et s'affiche pour tout
le monde ; seul l'audit STS le repère, et seulement s'il a plusieurs professeurs (D7).

Deux conséquences pour les propositions :

- **« l'une après l'autre » (P2)** : comme le calcul ne voit que le parent, un professeur qui n'assure
  que la première heure d'un bloc de deux heures reste **réservé pendant la seconde**. Le mode
  « succession » est juste pour l'affichage, pas pour le placement, tant que le calcul ne lit pas les
  enfants. **Les statistiques de trous** (`timetable_quality.py`, `course_placement_quality`) lisent le
  même problème que le calcul : cette heure-là n'y est pas un trou, ni pour le professeur ni pour les
  élèves du groupe. Les modes 1 à 5 occupent chaque ressource sur toute la durée et toutes les
  semaines du parent (en mode 3, chaque professeur fait les deux moitiés ; en modes 2 et 5, chaque
  professeur a une séance en A et une en B) : pas d'effet. Le **mode 6** (trois groupes pour deux
  classes) en a un : le deuxième groupe n'a cours qu'en semaine A, le troisième qu'en semaine B, et
  chacun reste réservé l'autre semaine (son professeur aussi, s'il n'a pas l'autre groupe). Les 159
  enfants de la démonstration ont tous la durée et la semaine de leur parent, sans décalage : rien n'y
  est faussé. Cela comptera avec le mode 6, « l'une après l'autre », un décalage ou une durée
  retouchés à l'étape 2, ou une séance limitée à certaines périodes (modes 7 à 9).
  EDT, lui, place des **séances** liées « par superposition ou par succession » (fiche 29 de sa base
  de connaissance) : chacune n'occupe que ses propres ressources — c'est ce que suggèrent sa
  documentation et l'outil « Forcer la succession des cours », sans que le guide l'écrive en toutes
  lettres ;
- **décomposer après le placement (P6)** : l'action « Décomposer » est réservée aux cours non placés,
  alors que le modèle sait déjà placer les séances d'un cours placé.

Pour comparaison, EDT fait l'inverse sur l'affichage : « les cours complexes non précisés ne sont pas
lus par PRONOTE […] le cours n'apparaîtra pas sur les emplois du temps des élèves ». Chez nous, le
cours non décomposé apparaît, mais avec tous ses professeurs et tous ses groupes sur une seule case.

---

## 3. Propositions

### P1. Rendre l'assistant utilisable tel quel (C1, C2, C3) — *figures 1 et 2*

Petites corrections, sans nouvel écran :

1. **Repartir des enfants existants.** `Course.composition_mapping` : sans `composition_config`, si le
   cours a des enfants, une ligne **par enfant** (professeurs, matière, groupes, parties de classe,
   classes, salles de l'enfant) — l'assistant montre ce qui existe et le valider sans rien changer
   recrée les mêmes enfants. Sinon, `default_mapping` ; pour un cours **sans classe mais avec des
   groupes**, une ligne par groupe (le professeur dont la matière préférée correspond à celle du
   groupe s'il y en a un, sinon à choisir). Logique de modèle (backend), rien côté écran.
2. **Dire pourquoi la liste des modes est vide.** Aide du champ (`help`, générique) et texte de liste
   vide : « Choisissez, sur chaque ligne, au moins un professeur et un public (groupe, partie de classe
   ou classe) : les modes possibles s'affichent alors. » Option générique `emptyText` d'un champ de
   sélection dont le domaine dynamique ne renvoie rien (`dynamicOptionsFilter`), à défaut du `help`.
3. **Limiter les listes aux ressources du cours** (C2) : `relationParent` dans `ListPreviewField`,
   domaines `parent.*` sur les colonnes.
4. **Des modes lisibles** : le champ « Mode » passe du menu déroulant au widget générique **boutons
   radio** (`RadioGroupField`, `widget: "radio"`, qui affiche déjà une aide par option, `help`), chaque
   option avec un libellé clair et une phrase. Deux extensions génériques à ajouter : un petit
   **pictogramme par option** (`options[].image`, comme les pictogrammes des modes d'EDT) et des
   options lues dans une **ressource** filtrée (`resource` + `dynamicOptionsFilter`, comme la liste
   d'aujourd'hui) — le widget ne lit aujourd'hui que des options fixes. Libellés proposés : « En parallèle », « Une semaine
   sur deux », « Échange à mi-cours », « Échange à mi-cours, une semaine sur deux », « Échange de
   classes chaque quinzaine », « Trois groupes pour deux classes », « Un groupe par période »…
5. **Vocabulaire** : « Mapping » → « Séances » ; « Mode de répartition temporelle » → « Organisation
   dans le temps » ; « Décalage » → « Commence après (créneaux) » ; colonne « Classes » → « Public » ;
   masquer la barre « Regrouper par / Filtrer » des listes d'assistant (option générique de
   `listConfig` à ajouter, par exemple `toolbar: false` ; elle n'existe pas aujourd'hui).

![Figure 1 — l'étape 1 sur « Barrette LV2 2nde » : les séances reprises des enfants, des listes limitées au cours, des modes lisibles](proposition_decomposition_cours/f1-etape-1.png)
*Figure 1 — l'étape 1 sur « Barrette LV2 2nde » : les séances reprises des enfants, des listes limitées au cours, des modes lisibles*

![Figure 2 — les listes limitées aux ressources du cours](proposition_decomposition_cours/f2-listes-limitees.png)
*Figure 2 — les listes limitées aux ressources du cours*

### P2. Un mode simplifié, le mode complet replié (C3, C4) — *figure 3*

Pour un cours de **2 à 4 séances** qui ont **déjà leur public** (les cas fréquents : barrette de
langues ou de spécialités, regroupement par « Regrouper », dédoublement), l'assistant s'ouvre sur une
seule question : **« Comment ces séances se placent-elles ? »**

| Choix (cases cochables, combinables) | Résultat | Mode équivalent |
|---|---|---|
| ☑ **En même temps** (côte à côte) | une séance par ligne, en parallèle, sur toute la durée | 1 |
| ☑ **L'une après l'autre** (à la suite) | la durée est partagée, chaque séance commence après la précédente | — (nouveau, « succession » : décalages et durées) |
| ☑ En même temps + ☑ L'une après l'autre (2 × 2) | deux séances en parallèle, qui échangent leurs groupes à mi-cours | 3 |
| + ☑ **Une semaine sur deux** | chaque séance en semaine A ou B (en parallèle : 2 ; en 2 × 2 : 4) | 2, 4 |

C'est la lecture « aligner verticalement / horizontalement » de Skolengo et le « côte à côte / les uns
en dessous des autres » de Charlemagne, en mots de l'emploi du temps. Les cas rares (5, 6, 7 à 9, dédoublements, création de parties) restent dans **« Mode complet
(les 9 modes d'EDT) »**, un groupe repliable du formulaire — le mécanisme générique des assistants de
calcul (`collapsible`, `proposition_assistants_calcul.md`, archivée).

**La question des groupes** : le mode simplifié **ne crée rien**. Chaque ligne prend son public parmi
les ressources du cours (P1-3) ; c'est ce qui le rend simple. Si le cours n'a que des classes entières
et qu'il faut les partager (dédoublement, parties par matière), le mode simplifié le signale et renvoie
au mode complet, qui garde la création des parties et groupes « à créer ». C'est la différence avec
Skolengo, qui ne crée jamais de groupe : nous gardons la création, mais seulement dans le mode complet.

Tout est générique : cases à cocher (`boolean`), liste des séances (`list_preview`), groupe repliable,
calcul côté serveur (`rpc_preview_composition` traduit les cases en mode). Le seul composant propre est
la mini-grille (P3), qui montre le résultat à chaque clic.

![Figure 3 — le mode simplifié : une question, deux cases combinables, la mini-grille du résultat](proposition_decomposition_cours/f3-mode-simplifie.png)
*Figure 3 — le mode simplifié : une question, deux cases combinables, la mini-grille du résultat*

### P3. La mini-grille du cours — *figures 3 (sous P2) et 4 (sous P4)*

Un widget graphique **`course_composition_grid`** (lecture seule à l'étape 1 et en mode simplifié,
modifiable à l'étape 2 en lot 4) qui dessine le cours comme EDT : la hauteur = la durée du parent, une
colonne par séance, la séance à sa place (décalage, durée), coupée en deux colonnes Q1 / Q2 quand elle
n'a lieu qu'une semaine sur deux, avec professeur, matière et public.

Réutilisation : les couches de dessin du visualiseur (`BaseGrid.vue`, `CourseCard.vue`, couleurs des
matières, `useTimeslotGrid`) en **mode réduit** — une seule colonne de jour, pas de glisser-déposer au
premier lot. Il reçoit la liste des enfants du brouillon (`children_vals`) : aucune requête de plus.

### P4. La barre des périodes — *figure 4*

Un widget graphique **`period_bar`** pour un champ many2many vers les périodes (`period_ids`) : une
barre horizontale, un segment par période du type de période du cours (largeur proportionnelle aux
dates), cliquable pour « allumer » ou « éteindre » une période. Comme dans EDT, sous la mini-grille :
la séance sélectionnée n'a lieu que pendant les périodes allumées.

Générique au sens où c'est un **widget de champ** : il sert aussi dans la fiche du cours (onglet
Placement, champ « Périodes ») et partout où l'on choisit des périodes, à la place d'une liste
d'étiquettes. Il remplace la colonne « Périodes » du tableau de l'étape 2.

![Figure 4 — l'aperçu (étape 2) : la mini-grille à la place du tableau, la barre des périodes](proposition_decomposition_cours/f4-apercu-periodes.png)
*Figure 4 — l'aperçu (étape 2) : la mini-grille à la place du tableau, la barre des périodes*

### P5. Mettre en évidence les cours à décomposer — *figure 5*

1. **Liste des cours** : une colonne **« Décomposition »** (le champ `decomposition_status`, déjà là,
   masqué par défaut) visible par défaut, en **pastille colorée** (orange « Partiel », vert
   « Décomposé », rien pour un cours simple ; rouge « Non décomposé » pour un cours simple à plusieurs
   professeurs non déclaré en co-enseignement si D7 est retenue, ce qui demande un champ calculé) — un widget générique **`badge`** à
   ajouter (le `widget="badge"` d'Odoo : une couleur par valeur, déclarée dans `widgetParams`) ; et une **décoration de ligne** (`listConfig.decorations`, générique, `decoration-danger`)
   sur les parents non entièrement ventilés. Le filtre « Décomposition incomplète » existe depuis le
   30 décembre.
2. **Fiche du cours** : quand le cours est partiellement décomposé (et, si D7, quand c'est un cours
   simple à plusieurs professeurs non déclaré en co-enseignement), **un bouton
   « Décomposer » visible** dans l'en-tête de la fiche, en plus du menu Actions, et un bandeau
   « Ce cours composé n'est pas entièrement décomposé : les ressources portées par aucune séance ne le
   verront pas dans leur emploi du temps, et il bloque la remontée STS. » Générique : option d'action **`highlight`** (une condition ; vraie, l'action
   sort du menu en bouton principal — les `oe_highlight` d'Odoo), et bandeau par un élément de
   formulaire conditionnel (`formConfig`, type `alert` : condition + message, le
   `<div class="alert" invisible="…">` d'Odoo) — aucun des deux n'existe aujourd'hui, les deux sont
   génériques.
3. **Grille (visualiseur)** : un petit signal « à décomposer » sur la carte d'un parent non ventilé
   (`CourseCard.vue`, composant propre à la grille) ; la Fiche T surligne déjà les ressources non
   ventilées.
4. **Tableau de bord** : l'anomalie bloquante existe ; son lien ouvre la liste filtrée. Proposition :
   ajouter l'action « Décomposer » sur la ligne de l'anomalie quand il n'y a qu'un cours (le mécanisme
   d'action des anomalies existe).

![Figure 5 — mettre en évidence les cours à décomposer : liste, fiche, grille](proposition_decomposition_cours/f5-mise-en-evidence.png)
*Figure 5 — mettre en évidence les cours à décomposer : liste, fiche, grille*

### P6. Décomposer un cours déjà placé (C5) — *figure 6*

EDT permet de préciser un cours complexe après le placement. Chez nous, l'action « Décomposer » est
réservée aux cours non placés (condition `status != PLACED`) : pour décomposer un cours placé, il faut
d'abord le retirer de la grille, puis le replacer.

**D'où vient cette condition.** Elle date de la première version de l'action (juin 2026, « refonte
propre de la composition de cours ») : `record.is_composed === true && record.status !==
'COMPLETELY_PLACED'`, à une époque où le statut d'un parent résumait le placement de ses enfants.
Aucun message de commit ni document n'en donne la raison. En août 2026, `is_composed` est devenu « a
des enfants » et le statut « a un créneau » ; la condition est alors devenue `status !== 'PLACED'`
(sans `is_composed`, sinon un cours sans enfant n'aurait jamais pu être décomposé).

**Le modèle sait déjà le faire.** Un essai du 31 décembre (test jetable, non gardé) sur un cours
placé, décomposé par `rpc_save_composition`, montre que tout existe côté serveur :

1. **le créneau de chaque séance** est calculé à l'enregistrement. `rpc_save_composition` crée les
   séances, puis les rattache au cours ; au rattachement, `Course._sync_vals_from_parent` donne à
   chacune le créneau du cours avancé de son décalage (`Timeslot.get_offset_timeslot` : le n-ième
   créneau suivant du même jour). C'est la même règle que l'écriture du résultat du calcul
   (`course_placement_common.py`, qui replace les enfants derrière leur parent). Dans la figure 6, un
   cours du mardi 10 h – 12 h en « Échange à mi-cours » donne deux séances à 10 h et deux à 11 h ;
2. **la semaine** est celle de chaque séance (A, B ou hebdomadaire) ; le cours prend la synthèse de
   ses séances (`_sync_parent_week_type` : A et B ensemble donnent « hebdomadaire ») ;
3. **l'épinglage** suit : une séance d'un cours épinglé est épinglée (`is_pinned` recopié) ;
4. **les contrôles** refusent ce qui n'est pas possible, et rien n'est enregistré :
   - une séance qui finirait après la fin du cours (« La fin d'un cours enfant ne peut pas être
     ultérieure à la fin du cours parent. ») ;
   - un conflit, avec la vérification du placement manuel (`validate_placement_conflicts`, qui ignore
     le cours et ses propres séances). Cela n'arrive que si le cours **s'élargit** : placé en semaine A
     et décomposé en « une semaine sur deux », il devient hebdomadaire, et la semaine B du même créneau
     peut être occupée (essai : « Conflit : L'enseignant est déjà occupé sur ce créneau ») ;
5. **rien ne bouge ailleurs** : les séances ne portent que des ressources du cours, que le cours
   réservait déjà sur toute sa durée (C5). Tant que les séances restent dans son créneau et dans ses
   semaines, aucun autre cours n'est touché.

**Proposition** : lever la condition `status != PLACED` de l'action « Décomposer », et ajouter deux
choses à l'assistant :

- à l'étape 2, une colonne **« Créneau »** calculée, en lecture seule (« mar. 10 h – 11 h »), quand le
  cours est placé ; dans la mini-grille (P3), le cadre du cours porte son créneau ;
- en cas de refus, le message du modèle, et la liste des cours en conflit
  (`PlacementConflictError.conflicts`), présentée comme dans la fenêtre de conflit du visualiseur.

Plus quelques tests : cours placé décomposé en mode 1 et en mode 3 (créneaux des séances), séance qui
déborde, conflit en semaine B, cours épinglé. Même raisonnement possible pour « Dissocier » (chaque
séance garde son créneau et devient un cours simple placé), aujourd'hui refusé sur un cours placé
(`transform_to_simple_courses`) ; à décider avec D5.

![Figure 6 — décomposer un cours déjà placé : chaque séance prend le créneau du cours, plus son décalage](proposition_decomposition_cours/f6-decomposer-place.png)
*Figure 6 — décomposer un cours déjà placé : chaque séance prend le créneau du cours, plus son décalage*

### P7. Idées reprises de Charlemagne (C4)

1. **Proposer des regroupements** : une action groupée « Proposer des barrettes » sur la liste des
   cours (ou un assistant), qui fait ce que la démonstration fait déjà pour ses barrettes
   (`emp_sts_courses.py::_group_barrettes`, 30 décembre) : réunir les cours simples d'une même famille
   de groupes (langues, spécialités, dédoublements) qui doivent avoir lieu ensemble, montrer les
   propositions, les faire valider. Charlemagne le fait sur quatre critères (langues, parties de classe,
   périodes, alternances).
2. **Placer d'abord les cours composés** : une option de l'assistant de placement automatique,
   « uniquement les cours composés », comme Charlemagne (« les plus complexes à placer »).
3. **Taux d'occupation prévisionnel** par classe, enseignant et salle (heures à placer rapportées aux
   créneaux disponibles) : signale avant le calcul où le placement sera difficile, et montre ce que les
   barrettes font gagner. À rapprocher du « bilan avant calcul » de l'assistant IA.

---

## 4. Décisions à prendre

| # | Question | Proposition |
|---|---|---|
| D1 | Les listes de l'étape 1 : seulement les ressources du cours, ou toutes avec celles du cours en premier ? | seulement celles du cours |
| D2 | Mode simplifié par défaut (2 à 4 séances qui ont leur public), mode complet replié ? | oui |
| D3 | Ajouter l'organisation « l'une après l'autre » (succession), absente des 9 modes d'EDT ? | oui |
| D4 | Barre des périodes : seulement dans l'assistant, ou aussi dans la fiche du cours ? | les deux (widget de champ) |
| D5 | Décomposer un cours déjà placé ? Et le dissocier ? | oui pour décomposer : le modèle le fait déjà, il suffit de lever la condition de l'action ; dissocier aussi, au même lot |
| D6 | Mise en évidence : colonne + décoration de ligne, bouton dans la fiche, signal sur la grille — tout ou partie ? | les trois |
| D7 | Signaler comme « à décomposer » un cours simple à plusieurs professeurs non déclaré en co-enseignement (pastille, filtre « Décomposition incomplète », bouton mis en avant, tableau de bord) ? | oui : c'est le « cours complexe non précisé » d'EDT, que seul l'audit STS repère aujourd'hui |
| D8 | Idées de Charlemagne (P7) : proposer des barrettes, placer d'abord les cours composés, taux d'occupation — lesquelles ? | proposer des barrettes et placer d'abord les cours composés |

## 5. Lots proposés

| Lot | Contenu | Taille |
|---|---|---|
| 1 | P1 : mapping depuis les enfants existants, listes limitées au cours, aide et texte de liste vide, vocabulaire, modes en cartes radio | petit |
| 2 | P5 : colonne Décomposition en pastille, décoration de ligne, bouton mis en avant (option `highlight` des actions), bandeau, signal sur la carte | petit à moyen |
| 3 | P2 + P3 : mode simplifié (cases à cocher, succession), mini-grille en lecture seule | moyen |
| 4 | P4 + mini-grille modifiable : barre des périodes (widget de champ), modification des séances dans la mini-grille | moyen à gros |
| 5 | P6 : décomposer un cours placé ; D7 : signaler les cours simples à plusieurs professeurs | petit |
| 6 | P7 : proposer des barrettes (action groupée), « uniquement les cours composés » au placement ; taux d'occupation ensuite | moyen |
