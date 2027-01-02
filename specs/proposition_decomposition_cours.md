# Décomposer un cours composé : rendre l'assistant compréhensible — proposition

*Proposition du 31 décembre 2026, **décidée le même jour** (D1 à D10, § 4 ; P7 laissée pour plus tard), non commencée. Maquettes dans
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

Les captures de l'écran actuel accompagnent les constats C1 et C2 ; les maquettes (figures 1 à 7, 3 bis et 5 bis)
accompagnent les propositions qu'elles illustrent ; la figure 8 explique le découpage du lot 3 bis en trois
étapes ; la figure 9 illustre P8, le compteur d'heures.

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
| Visualiseur (réglage « Cours composés » : Compact / Détaillé) | une carte, dans les deux vues | compacte : le cours en une carte ; détaillée : ses séances seulement, le cours est masqué. Une ressource portée par aucune séance n'a **rien** sur sa grille à ce créneau, alors que le calcul la tient pour occupée | `TimetableGrid.vue::displayedCourses`, `GridSettingsPanel.vue` |

**En résumé, pour Skolastix.** Le statut de décomposition ne change **ni le placement ni
l'avancement** : un parent réserve toujours toutes ses ressources sur toute sa durée, qu'il soit
décomposé entièrement ou en partie. Une décomposition incomplète change **l'affichage** : une ressource
portée par aucun enfant ne voit pas le cours (emploi du temps des élèves, impressions), et le cours
bloque la remontée STS. Le cours pas encore décomposé, lui, se place, se compte et s'affiche pour tout
le monde ; seul l'audit STS le repère, et seulement s'il a plusieurs professeurs (D7).

Deux conséquences pour les propositions :

- **« les unes en dessous des autres » (P2)** : comme le calcul ne voit que le parent, un professeur qui n'assure
  que la première heure d'un bloc de deux heures reste **réservé pendant la seconde**. Le mode
  « succession » est juste pour l'affichage, pas pour le placement, tant que le calcul ne lit pas les
  enfants — **décidé (D3, revue le 1er janvier) : la succession seule s'ouvre dès l'étape 1 du lot 3 bis** : le calcul compte alors les trous séance par séance, mais réserve encore chaque ressource sur tout le bloc. **Les statistiques de trous** (`timetable_quality.py`, `course_placement_quality`) lisent le
  même problème que le calcul : cette heure-là n'y est pas un trou, ni pour le professeur ni pour les
  élèves du groupe. Les modes 1 à 5 occupent chaque ressource sur toute la durée et toutes les
  semaines du parent (en mode 3, chaque professeur fait les deux moitiés ; en modes 2 et 5, chaque
  professeur a une séance en A et une en B) : pas d'effet. Le **mode 6** (trois groupes pour deux
  classes) en a un : le deuxième groupe n'a cours qu'en semaine A, le troisième qu'en semaine B, et
  chacun reste réservé l'autre semaine (son professeur aussi, s'il n'a pas l'autre groupe). Les 159
  enfants de la démonstration ont tous la durée et la semaine de leur parent, sans décalage : rien n'y
  est faussé. Cela comptera avec le mode 6, « les unes en dessous des autres », un décalage ou une durée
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
   d'aujourd'hui) — le widget ne lit aujourd'hui que des options fixes. Libellés proposés : « Côte à côte », « Une semaine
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

### P2. Un mode simplifié, le mode complet replié (C3, C4) — *figures 3 et 3 bis*

Pour un cours de **2 à 4 séances** (les cas fréquents : barrette de langues ou de spécialités,
regroupement par « Regrouper », dédoublement, cours issu d'un alignement), que leur public existe déjà
ou soit à créer (voir plus bas), l'assistant s'ouvre sur une seule question : **« Comment ces séances
se placent-elles ? »**

| Choix (cases cochables, combinables) | Résultat | Mode équivalent |
|---|---|---|
| ☑ **Côte à côte** (en même temps) | une séance par ligne, en parallèle, sur toute la durée | 1 |
| ☑ **Les unes en dessous des autres** (à la suite) | la durée est partagée, chaque séance commence après la précédente | — (nouveau, « succession » : décalages et durées ; seule : dès l'étape 1 du lot 3 bis, D3, avec un avertissement sur les ressources réservées sur tout le bloc) |
| ☑ Côte à côte + ☑ Les unes en dessous des autres (2 × 2) | deux séances en parallèle, qui échangent leurs groupes à mi-cours | 3 |
| + ☑ **Une semaine sur deux** | chaque séance en semaine A ou B (en parallèle : 2 ; en 2 × 2 : 4) | 2, 4 |

C'est le vocabulaire de Charlemagne (« côte à côte / les uns en dessous des autres »), le plus clair,
accordé aux séances ; c'est aussi la lecture « aligner verticalement / horizontalement » de Skolengo.
Il décrit ce qu'on voit sur la grille : des séances l'une à côté de l'autre dans la même colonne de
temps, ou empilées dans le créneau. Les cas rares (5, 6, 7 à 9, dédoublements, création de parties) restent dans **« Mode complet
(les 9 modes d'EDT) »**, un groupe repliable du formulaire — le mécanisme générique des assistants de
calcul (`collapsible`, `proposition_assistants_calcul.md`, archivée).

**La question des groupes : le mode simplifié les crée aussi** — *figure 3 bis*. Renvoyer au mode
complet dès qu'il faut partager une classe, ce serait renvoyer l'utilisateur vers la partie difficile
au moment où il en a besoin. Le mode simplifié choisit donc seul quoi créer (**implicite pour le
choix**), mais le montre avant « Valider » et le laisse corriger (**explicite pour l'affichage**) :

- tout implicite (créer sans rien dire, comme EDT : « EDT génère ou récupère le groupe ») risque un
  doublon d'une partition qui existe déjà, ou un découpage que l'établissement ne voulait pas (moitiés
  F-G plutôt que par matière), découvert plus tard dans la liste des groupes ;
- tout explicite (demander d'abord « comment partager la classe ? »), c'est retomber dans le mode
  complet.

**La règle de pré-remplissage**, pour le public de chaque séance, dans l'ordre :

1. le cours a déjà ses groupes ou ses parties de classe : on les répartit sur les séances (P1-1) ;
2. sinon, pour chaque classe du cours, une **partition qui existe** et qui a une partie par matière
   des séances est **réutilisée** (`find_partition`, déjà utilisé par le mode complet) ;
3. sinon, on **propose d'en créer une** :
   - une **partie de classe par matière** (« 1G1 / PC », « 1G1 / SVT ») : le découpage « Partie de
     classe » du mode complet (`CLASS_PART`) ;
   - deux séances de **même matière** sur une seule classe : deux **moitiés de classe** (dédoublement
     alphabétique, `HALF_ALPHA`) ;
   - **plusieurs classes** : un **groupe par séance**, qui réunit les parties de ces classes pour sa
     matière (« Groupe à créer », `_resolve_dynamic_groups`) — le cas des cours issus des alignements,
     comme une LV2 de 3e sur cinq classes ;
4. « Les unes en dessous des autres » seules sur une classe entière (1 h de physique-chimie puis 1 h
   de SVT) : rien à partager, la classe entière sur chaque séance, rien à créer.

**Ce que voit l'utilisateur** :

- dans la colonne Public, les ressources **à créer** en pastilles en pointillé, distinctes des
  ressources existantes ;
- sur chaque classe, une petite liste pour changer le **découpage** : par matière, moitié
  alphabétique, moitié F-G, classe entière. C'est la liste de la colonne Classes du mode complet
  (`division_targets`, options par élément de `SearchableMultiSelect`, `itemModeOptions`) ;
- au-dessus de « Valider », un **bilan** : « Sera créé à la validation : la partition PC / SVT de
  1G1, 2 parties de classe ; aucun groupe. » Un champ texte en lecture seule, rempli par l'aperçu
  (`rpc_preview_composition` connaît déjà les ressources en attente) : générique.

**Rien n'est créé avant « Valider »**, et « Annuler » ne laisse rien : c'est déjà le mécanisme du mode
complet (jetons « à créer » dans l'aperçu, création réelle à l'enregistrement,
`CompositionModes.materialize_pending_resources`). Le mode simplifié n'apporte que la **règle de
pré-remplissage**, côté serveur.

Les parties et groupes créés **n'ont pas d'élèves** : la répartition se fait ensuite, comme
aujourd'hui (pré-rentrée, fiche du groupe). Restent au mode complet les seuls cas rares : trois
groupes pour deux classes, des groupes de tailles inégales, deux séances de même matière sur
plusieurs classes, plus de séances que de parts possibles. Différence avec Skolengo, qui ne crée
jamais de groupe, et avec Charlemagne, qui les crée avant la composition (C4) : chez nous, le mode
simplifié les crée, mais en le disant.

Tout est générique : cases à cocher (`boolean`), liste des séances (`list_preview`), groupe repliable,
calcul côté serveur (`rpc_preview_composition` traduit les cases en mode). Le seul composant propre est
la mini-grille (P3), qui montre le résultat à chaque clic.

![Figure 3 — le mode simplifié : une question, deux cases combinables, la mini-grille du résultat](proposition_decomposition_cours/f3-mode-simplifie.png)
*Figure 3 — le mode simplifié : une question, deux cases combinables, la mini-grille du résultat*

![Figure 3 bis — le mode simplifié crée les parties et les groupes : pré-remplis, montrés « à créer », découpage modifiable, bilan avant de valider](proposition_decomposition_cours/f3b-groupes-a-creer.png)
*Figure 3 bis — le mode simplifié crée les parties et les groupes : pré-remplis, montrés « à créer », découpage modifiable, bilan avant de valider*

### P3. La mini-grille du cours, au glisser-déposer, avec la Fiche T — *figures 3 (sous P2) et 4 (sous P4)*

Un widget graphique **`course_composition_grid`**, **modifiable à la souris dès le premier lot**, en
mode simplifié comme en mode complet. Il dessine le cours comme EDT : la hauteur = la durée du cours,
un cadre pour le cours, une colonne par séance, chaque séance à sa place (décalage, durée), coupée en
deux colonnes Q1 / Q2 quand elle n'a lieu qu'une semaine sur deux, avec professeur, matière et public.

**Les gestes**, ceux du visualiseur, limités au cadre du cours :

| Geste | Effet sur la séance | Déjà dans le visualiseur |
|---|---|---|
| glisser la séance vers le haut ou le bas | change « Commence après » (au pas de la grille, sans sortir du cadre) | déplacement d'un cours (`BaseGrid`, `cell-drop`) |
| tirer son bord bas ou haut | change sa durée | durée à la souris (`CourseCard`, poignées) |
| la poser sur la moitié gauche ou droite d'une colonne | semaine A ou B ; au milieu, hebdomadaire | semaine A/B à la souris (`weekHalf`) |
| la poser sur une autre séance | les deux séances échangent leur place | — (à ajouter) |
| glisser une ressource de la Fiche T sur une séance | la ressource passe sur cette séance | glisser une ressource depuis la Fiche T (aujourd'hui pour ouvrir sa grille) |

Chaque geste modifie le **brouillon** de l'assistant (`children_vals`), jamais la base ; les cases à
cocher du mode simplifié et le tableau des séances suivent. Un geste impossible (sortir du cadre,
déborder la journée) est refusé à la souris, comme sur le visualiseur ; la vérification finale reste
celle de l'enregistrement (P6).

**La Fiche T**, la même que sur la grille (`CoursePopin.vue`) :

- **clic sur une séance** : sa Fiche T, accrochée à la carte — matière, professeur, public, salle,
  semaine, durée, « Commence après », périodes — modifiable comme sur la grille ;
- **clic sur le cadre du cours** : la Fiche T **du cours**, avec ses ressources ; celles qu'aucune
  séance ne porte sont surlignées (le surlignage des ressources non ventilées existe déjà,
  `underventilated_resource_ids`) et se glissent sur une séance. C'est la fiche de gauche de la
  fenêtre d'EDT (« Les ressources qui ne sont affectées à aucune séance apparaissent avec l'icône […] :
  cliquez-glissez-les sur la séance qui les concerne »).

Les deux fiches peuvent être ouvertes **ensemble** (figure 4) : celle du cours reste à côté de la
mini-grille, comme la fiche de gauche d'EDT, et sert de réserve des ressources à placer ; celle de la
séance suit la sélection. Choix fait le 31 décembre, contre une seule Fiche T plus un bandeau
« À placer ».

Ce que cela demande à la Fiche T : un **mode brouillon**. Elle écrit aujourd'hui chaque changement
par une seule fonction (`updateCourseField`, appel à `api.updateGenericItem`) ; en mode brouillon,
elle émet le changement (`patch`) au lieu d'appeler l'API, et l'assistant l'applique à la séance du
brouillon. Les actions de son pied propres à la grille (placer, retirer, épingler, permuter les
semaines) y sont masquées ; « Supprimer » et « Dupliquer » agissent sur le brouillon.

Réutilisation : les couches du visualiseur (`BaseGrid.vue`, `CourseCard.vue`, `CoursePopin.vue`,
couleurs des matières, `useTimeslotGrid`) en **mode réduit**, une seule colonne de jour. Il reçoit les
séances du brouillon : aucune requête de plus.

### P4. La barre des périodes — *figure 4*

Un widget graphique **`period_bar`** pour un champ many2many vers les périodes (`period_ids`) : une
barre horizontale, un segment par période du type de période du cours (largeur proportionnelle aux
dates), cliquable pour « allumer » ou « éteindre » une période. Comme dans EDT, sous la mini-grille :
la séance sélectionnée n'a lieu que pendant les périodes allumées.

C'est un **widget de champ** : il remplace la colonne « Périodes » du tableau de l'étape 2, dans la
Fiche T de la séance. **Décidé (D4) : dans l'assistant seulement.** Il pourrait servir ailleurs (fiche
du cours, visualiseur), mais ce n'est pas prévu ; pour mémoire, les usages écartés :

- **dans la fiche du cours** (onglet Placement, champ « Périodes ») ;
- **dans la Fiche T du visualiseur**, pour un cours placé : allumer ou éteindre ses périodes, au lieu de l'étiquette
  actuelle de l'en-tête (`headerPeriodCodes`, lecture seule). Même widget que dans l'assistant (P3) ;
- **dans la barre de filtres** au-dessus de la grille : choisir les périodes affichées. Le filtre
  existe déjà (`GridFilterBar.vue` : liste du type de période, puis une case à cocher par période) ;
  la barre en donnerait la lecture chronologique, la largeur de chaque période selon ses dates.

Le composant serait le même ; seul changerait ce qu'il pilote : un champ du cours ou un filtre
d'affichage.

![Figure 4 — l'aperçu (étape 2) : la mini-grille à la place du tableau, la barre des périodes](proposition_decomposition_cours/f4-apercu-periodes.png)
*Figure 4 — l'aperçu (étape 2) : la mini-grille à la place du tableau, la barre des périodes*

### P5. Mettre en évidence les cours à décomposer — *figures 5 et 5 bis*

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
   ventilées. Et une règle d'affichage : **en vue détaillée, un cours composé partiel s'affiche en un
   bloc**, comme en vue compacte, avec ce signal (D9). Aujourd'hui, la vue détaillée remplace tout cours
   qui a des enfants par ses enfants, quel que soit son statut (`TimetableGrid.vue::displayedCourses`) :
   la ressource portée par aucune séance disparaît de la grille à ce créneau, elle paraît libre, et
   un dépôt y est refusé sans qu'on voie pourquoi. Le bloc montre au contraire tout ce que le cours
   réserve, et que ses séances sont à finir. Un cours entièrement décomposé garde l'affichage
   d'aujourd'hui : ses séances en vue détaillée (figure 5 bis).

   **Le signal « à décomposer »** est une **pastille** en haut à droite de la carte, pas un bouton :
   orange pour un cours composé partiel, rouge pour un cours simple à plusieurs professeurs non
   déclaré en co-enseignement (si D7), en vue compacte comme détaillée. Son infobulle nomme les
   ressources qu'aucune séance ne porte (« S. LEROY n'est porté par aucune séance »). Pour agir, un
   clic sur la carte ouvre la Fiche T, qui surligne déjà ces ressources ; on y ajoute un bouton
   **« Décomposer… »** dans le pied, qui ouvre l'assistant (sur un cours placé, voir P6).
4. **Tableau de bord** : l'anomalie bloquante existe ; son lien ouvre la liste filtrée. Proposition :
   ajouter l'action « Décomposer » sur la ligne de l'anomalie quand il n'y a qu'un cours (le mécanisme
   d'action des anomalies existe).

![Figure 5 — mettre en évidence les cours à décomposer : liste, fiche, grille](proposition_decomposition_cours/f5-mise-en-evidence.png)
*Figure 5 — mettre en évidence les cours à décomposer : liste, fiche, grille*

![Figure 5 bis — vue détaillée du visualiseur : un cours composé partiel reste en un bloc, avec le signal « à décomposer »](proposition_decomposition_cours/f5b-vue-detaillee.png)
*Figure 5 bis — vue détaillée du visualiseur : un cours composé partiel reste en un bloc, avec le signal « à décomposer »*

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

**Ce qu'on voit sur la grille** (figure 6). Avant, le cours n'a pas d'enfant : c'est un cours simple à
deux professeurs, une seule carte, en vue compacte comme en vue détaillée. Après, il devient un cours
composé à la même place : en vue **compacte**, la même carte ; en vue **détaillée**, ses quatre séances
à la place de la carte, deux à 10 h, deux à 11 h. Si la décomposition est partielle, la vue détaillée
le montre en un bloc avec le signal « à décomposer » (P5, D9).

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

### P7. Idées reprises de Charlemagne (C4) — *figure 7*

*Non prioritaire, pas décidé (31 décembre) : des pistes, gardées pour plus tard, hors des lots 1 à 5.*

1. **Proposer des regroupements** : une action groupée « Proposer des barrettes » sur la liste des
   cours (ou un assistant), qui fait ce que la démonstration fait déjà pour ses barrettes
   (`emp_sts_courses.py::_group_barrettes`, 30 décembre) : réunir les cours simples d'une même famille
   de groupes (langues, spécialités, dédoublements) qui doivent avoir lieu ensemble, montrer les
   propositions, les faire valider. Charlemagne le fait sur quatre critères (langues, parties de classe,
   périodes, alternances).
2. **Placer d'abord les cours composés** : une option de l'assistant de placement automatique, comme
   Charlemagne (« les plus complexes à placer ») : « Ordre de placement », en boutons radio (« Tous les
   cours ensemble » / « D'abord les cours composés, puis les autres »), deux passes de calcul
   enchaînées. C'est déjà faisable à la main : filtre « Cours composés (parents) », tout sélectionner,
   « Placer automatiquement la sélection », puis le reste.
3. **Taux d'occupation prévisionnel** par classe, enseignant et salle (heures à placer rapportées aux
   créneaux disponibles) : signale avant le calcul où le placement sera difficile, et montre ce que les
   barrettes font gagner. À rapprocher du « bilan avant calcul » de l'assistant IA. Une ressource
   calculée (comme `timetable_quality.py`) affichée en liste générique, avec une colonne en barre :
   widget `progressbar` à ajouter (celui d'Odoo).

Pour « Proposer des barrettes » : une action `bulk_wizard` sur la liste des cours, qui montre les
propositions dans un `list_preview` avec une case par ligne ; chaque proposition cochée passe par
`group_into_complex_course` (l'action « Regrouper »). Critères : publics disjoints d'une même famille
(langues, spécialités, parties d'une partition), même durée, mêmes semaines, mêmes périodes.

![Figure 7 — idées reprises de Charlemagne : proposer des barrettes, placer d'abord les cours composés, taux d'occupation prévisionnel](proposition_decomposition_cours/f7-idees-charlemagne.png)
*Figure 7 — idées reprises de Charlemagne : proposer des barrettes, placer d'abord les cours composés, taux d'occupation prévisionnel*

---

### P8. Le compteur d'heures de l'assistant (proposée le 1er janvier, à décider) — *figure 9*

**Le constat.** Dans Skolastix comme dans EDT, la durée d'un cours est celle d'**une séance** ; la
périodicité (toutes les semaines, une semaine sur deux, certaines périodes seulement) dit combien de
fois elle a lieu dans l'année. Aucun des deux ne change la durée d'office : pour 30 min par semaine en
moyenne, l'utilisateur saisit une séance de 1 h en quinzaine, ou de 1 h sur un semestre. L'assistant
garde la durée du cours pour chaque séance (`composition_mode.py`) : cocher « Une semaine sur deux »
sur un cours de 1 h donne à chaque groupe 1 h une semaine sur deux, soit **30 min par semaine en
moyenne** — et rien ne le dit. Le calcul existe pourtant : la « Durée hebdomadaire moyenne » du cours
(`Course.week_fraction`, module Pré-rentrée : ½ en semaine A, B ou quinzaine, × part de l'année de ses
périodes), qui compte dans les heures enseignées des professeurs.

**Chez EDT** (guide pratique 2023, p. 86-94 et 98-100) : à la création d'un cours, on saisit la durée et
la fréquence (hebdomadaire ou quinzaine) ; les modes de cours complexes 2 (une quinzaine sur deux), 7
(un semestre chacun), 8 et 9 (par période) gardent la durée du cours pour chaque séance. Le contrôle se
fait quand on crée les cours à partir des « Services prévisionnels » : on découpe chaque service en
nombre, durée et fréquence de cours, et un compteur affiche **en vert le nombre d'heures par semaine
tant que la combinaison respecte les heures prévues** (4 h de français = 1 cours de 1 h par semaine +
1 cours de 2 h par semaine + 1 cours de 2 h en quinzaine).

**La proposition.** Reprendre ce compteur dans l'assistant « Décomposer le cours » :

- une liste « Heures par semaine » sous les séances, recalculée à chaque changement (cases, durées,
  périodes), comme l'aperçu ;
- pour chaque **public** (classe, partie, groupe) : la moyenne obtenue (somme, sur ses séances, de la
  durée × part des semaines) et le **besoin prévu**, lu dans le service de la classe et de la matière
  (Pré-rentrée : durée hebdomadaire classe entière, dédoublée ou en effectif réduit, selon le public) ;
  pastille verte « respecté », rouge avec l'écart sinon ; sans service, seule la moyenne s'affiche ;
- pour chaque **professeur** : la moyenne obtenue, sans comparaison (elle compte dans son service) ;
- facultatif : un bandeau quand un groupe n'a pas ses heures, avec un lien qui propose la durée qui les
  rend (« Passer le cours à 2 h ») — jamais appliqué sans le clic de l'utilisateur.

La durée n'est **jamais changée d'office** : un cours de 1 h en quinzaine est parfois voulu (30 min de
besoin). Générique : une liste d'aperçu (`list_preview`) calculée par l'aperçu de l'assistant, avec le
widget `badge` du lot 2 ; le calcul réutilise `Course.week_fraction` sur les séances de l'aperçu.

![Figure 9 — Le compteur d'heures de l'assistant : la moyenne hebdomadaire de chaque groupe et de chaque professeur, comparée au besoin prévu](proposition_decomposition_cours/f9-compteur-heures.png)
*Figure 9 — Le compteur d'heures de l'assistant : la moyenne hebdomadaire de chaque groupe et de chaque professeur, comparée au besoin prévu*

## 4. Décisions (prises le 31 décembre ; D3 revue le 1er janvier)

| # | Question | Proposition | Décision |
|---|---|---|---|
| D1 | Les listes de l'étape 1 : seulement les ressources du cours, ou toutes avec celles du cours en premier ? | seulement celles du cours | **décidé le 31 déc. : seulement celles du cours** |
| D2 | Mode simplifié par défaut (2 à 4 séances), mode complet replié ? | oui | **décidé le 31 déc. : oui** (mode complet ouvert d'office au-delà de 4 séances ou pour un mode 5 à 9) |
| D3 | Ajouter l'organisation « les unes en dessous des autres » seule (succession), absente des 9 modes d'EDT ? | oui | **décidé le 1er janv. : oui, dès l'étape 1 du lot 3 bis** (trous comptés séance par séance, ressources réservées sur tout le bloc, avertissement dans l'assistant) |
| D4 | Barre des périodes : seulement dans l'assistant, ou aussi dans la fiche du cours, et plus tard dans le visualiseur (Fiche T, filtre des périodes) ? | assistant et fiche du cours d'abord (widget de champ) ; visualiseur ensuite | **décidé le 31 déc. : l'assistant seulement** (fiche du cours et visualiseur : pas prévus) |
| D5 | Décomposer un cours déjà placé ? Et le dissocier ? | oui pour décomposer : le modèle le fait déjà, il suffit de lever la condition de l'action ; dissocier aussi, au même lot | **décidé le 31 déc. : oui, les deux** |
| D6 | Mise en évidence : colonne + décoration de ligne, bouton dans la fiche, signal sur la grille — tout ou partie ? | les trois | **décidé le 31 déc. : les quatre** (liste, fiche, grille, et l'action « Décomposer » sur l'anomalie du tableau de bord) |
| D7 | Signaler comme « à décomposer » un cours simple à plusieurs professeurs non déclaré en co-enseignement (pastille, filtre « Décomposition incomplète », bouton mis en avant, tableau de bord) ? | oui : c'est le « cours complexe non précisé » d'EDT, que seul l'audit STS repère aujourd'hui | **décidé le 31 déc. : oui, partout** (champ calculé « à décomposer » : plus d'un professeur et pas de co-enseignement) |
| D8 | Idées de Charlemagne (P7) : proposer des barrettes, placer d'abord les cours composés, taux d'occupation — lesquelles ? | pas maintenant : non prioritaire, à reprendre plus tard | **décidé le 31 déc. : pas maintenant** |
| D9 | Vue détaillée du visualiseur : afficher en un bloc un cours composé partiel, au lieu de ses seules séances ? | oui : rien de ce qu'il réserve ne disparaît de la grille | **décidé le 31 déc. : oui, en un bloc** |
| D10 | Mode simplifié : créer les parties et groupes manquants ? Implicitement, explicitement ? | oui : choisis par le serveur (réutiliser, sinon par matière), montrés « à créer » avec un bilan, découpage modifiable par classe ; rien n'est créé avant « Valider » | **décidé le 31 déc. : comme proposé** |
| D11 | Compteur d'heures dans l'assistant (P8) : moyenne hebdomadaire de chaque public et de chaque professeur, comparée au besoin prévu (service de la Pré-rentrée) ? Avec le lien qui propose la durée qui rend les heures ? | oui pour le compteur ; le lien, facultatif | **à décider** (proposé le 1er janv.) |

Autres choix faits le 31 décembre, hors tableau :

- **vocabulaire** du mode simplifié : « Côte à côte » et « Les unes en dessous des autres » (celui de
  Charlemagne, accordé aux séances), aussi pour le mode 1 ;
- **glisser-déposer** dans la mini-grille dès son premier lot (P3) ;
- **deux Fiches T** ouvertes ensemble dans l'assistant, celle du cours et celle de la séance (P3).

## 5. Lots

| Lot | Contenu | Taille |
|---|---|---|
| 1 | **Fait le 31 déc.** — P1 : mapping depuis les enfants existants, listes limitées au cours, aide et texte de liste vide, vocabulaire, modes en cartes radio | petit |
| 2 | **Fait le 31 déc.** — P5 (D6) : colonne Décomposition en pastille, décoration de ligne, bouton mis en avant (option `highlight` des actions), bandeau, pastille sur la carte et bouton « Décomposer… » dans la Fiche T, action sur l'anomalie du tableau de bord ; D9 : cours composé partiel en un bloc dans la vue détaillée | moyen |
| 3 | **Fait le 31 déc.** — P2 + P3 : mode simplifié (cases à cocher ; « Les unes en dessous des autres » d'abord avec « Côte à côte » seulement ; création des parties et groupes pré-remplie, D10), mini-grille au glisser-déposer, Fiches T en mode brouillon | moyen à gros |
| 3 bis | **Étape 1 faite le 1er janv.** (trous justes, réservation inchangée, succession seule ouverte ; `architecture.md` §26.P) ; étapes 2 et 3 non commencées, à décider. Premier plan (calcul par séance complet d'emblée) arrêté le 31 déc. au soir ; carte de chaleur corrigée (§26.O) — D3 : **calcul par séance**, en trois étapes (trous justes, ordre des séances choisi par le calcul, réservation par séance) ; « Les unes en dessous des autres » seule s'ouvre dans le mode simplifié dès l'étape 1 (D3, revue le 1er janv.). Corrige aussi le mode 6 et les modes par période (C5). **Mesures de performance avant / après obligatoires** (ci-dessous) | gros |
| 4 | **Fait le 31 déc.** — P4 (D4) : barre des périodes (widget de champ), dans l'assistant seulement | petit à moyen |
| 5 | **Fait le 31 déc.** — P6 (D5) : décomposer et dissocier un cours placé ; D7 : champ calculé « à décomposer », signal des cours simples à plusieurs professeurs | petit à moyen |
| 6 | *Plus tard, pas décidé* — P7 : proposer des barrettes (action groupée), les cours composés d'abord au placement, taux d'occupation | moyen |
| 7 | *À décider (D11)* — P8 : compteur d'heures dans l'assistant (liste d'aperçu, besoin lu dans le service de la Pré-rentrée, pastilles) | petit à moyen |

### Lot 3 bis : état au 1er janvier

**Étape 1 faite** (`architecture.md` §26.P) : les règles de trous des deux moteurs et les
statistiques comptent les trous séance par séance ; les réservations, les conflits, les règles de
charge et le contrôle d'intégrité lisent toujours le bloc entier ; « Les unes en dessous des autres »
seule est ouverte dans l'assistant (mode 10), avec un bandeau. Mesures « après » ci-dessous.
**Étapes 2 et 3 : non commencées**, à décider.

Le premier plan — passer d'emblée au calcul par séance complet, conflits compris, dans les deux
moteurs — a été **arrêté le 31 décembre au soir** : il touchait d'un coup les règles de conflit des
deux moteurs et le contrôle d'intégrité, pour un gain mal établi, et il retirait à l'utilisateur la
possibilité de réorganiser les séances d'un cours placé. Il est remplacé par le **découpage en trois
étapes** (section « trois étapes » ci-dessous, figure 8).

Fait avant l'étape 1 : le **banc de mesure** (`backend/tools/bench_per_session_occupancy.py`), les
**mesures de référence**, et la **correction de la carte de chaleur** (§26.O : 8,1 s → 0,73 s par
cours sur la démonstration, cartes identiques).

### Lot 3 bis : mesures de performance avant / après (obligatoires)

Chaque étape touche le cœur des deux moteurs : **avant d'écrire la moindre ligne d'une étape, on
mesure l'état actuel ; après, on refait exactement les mêmes mesures** et on compare. Une étape ne se
termine pas sans ce tableau. Ce qui peut coûter, selon l'étape : plus de lignes dans les règles de trous
(étape 1), un espace de recherche plus grand (étape 2), plus de comparaisons deux à deux dans les
règles de conflit (étape 3).

**Outil** : `backend/tools/bench_per_session_occupancy.py`, sur des copies jetables des bases (il vide
la grille pour le scénario « à partir de rien »). Pour chaque moteur (SolverForge, Timefold) :

| Mesure | Scénario |
|---|---|
| temps jusqu'à la première solution faisable, cours non placés, score des objectifs | « existant » : la base telle qu'elle est, comme le placement automatique de l'application, plafond réel de 300 s ; « à partir de rien » : grille vidée, même arrêt, même plafond (60 s pour les jeux synthétiques) |
| cours non placés et score à budget fixe | « qualité » : à partir de rien, 20 s, sans arrêt à la première solution faisable (jeux synthétiques) |
| temps de la carte de chaleur d'un cours au serveur (`calculate_course_heatmap`) | sur la base telle qu'elle est, 20 cours |
| temps des statistiques de qualité (`TimetableQualityLine.read`) | sur la base telle qu'elle est |
| mémoire maximale du processus | tout le banc |

Médiane de 3 calculs. **Pas encore mesurés** : le calcul et l'aide au placement dans le navigateur
(aucun banc pour le binaire WebAssembly) — à ajouter avant l'étape 2, qui change le format du résultat
renvoyé par le navigateur.

**Protocole**, à reprendre à l'identique pour les mesures « après » :

- **machine au repos** : chaque base attend que la charge retombe avant de commencer ; le banc note le
  processeur pris par les autres programmes pendant chaque mesure et le compare à celui du repos (sur
  la machine de développement, un économiseur d'écran animé et l'affichage prennent déjà 0,8 cœur sur
  4) ; il signale un résultat à refaire au-delà d'un demi-cœur de plus. La charge moyenne du système ne
  convient pas : elle compte les fils du banc lui-même, plusieurs pour Timefold ;
- **mêmes copies de bases**, même machine, rien d'autre de lourd en parallèle.

**Jeux d'essai**, identiques avant et après :

- la **démonstration** (copie de la base de développement) : 710 cours de premier niveau, dont 42
  composés ; 467 placés au collège (l'emploi du temps importé), 243 à placer au lycée ;
- les jeux **synthétiques** petit (126 cours) et moyen (252 cours) de `bench_construction_order.py
  generate`, qui n'ont **aucun** cours composé : ils montrent ce que le changement coûte à un
  établissement qui n'en a pas ;
- un jeu **riche en cours composés** (barrettes en modes 1 et 3, mode 6, séances « les unes en dessous
  des autres », séances par période), à ajouter à `bench_construction_order.py` : c'est là que le
  changement pèse le plus. En attendant, la démonstration et ses 42 cours composés en tiennent lieu.

**Seuils d'acceptation**, à confirmer avant chaque étape :

- **sans cours composé** (jeux synthétiques) : pas de dégradation mesurable (écart dans le bruit des
  répétitions, quelques pour cent) — un cours sans séance doit rester une seule occupation ;
- **avec cours composés** : au plus 20 % de temps en plus jusqu'à la première solution faisable, et pas
  plus de cours non placés ; aux étapes 1 et 2, dont c'est le but, un nombre d'heures de trou égal ou
  plus bas ;
- **carte de chaleur et statistiques** : au plus 20 % au-dessus de la référence (0,73 s et 0,8 s par
  appel sur la démonstration). Le seuil d'origine, « moins de 200 ms par cours », n'est pas atteignable
  tant que le serveur relit la base à chaque appel (≈ 0,45 s sur les 0,73 s).

**Si c'est trop lent** : ne découper en séances que là où c'est utile. Un cours dont chaque ressource
est occupée sur toute sa durée et toutes ses semaines (modes 1 à 5, le cas le plus courant) garde une
seule occupation, comme aujourd'hui.

**Référence « avant »** (1er janvier après-midi, code commité avant l'étape 1, nouvelle démonstration
où la moitié des barrettes est laissée non décomposée — `architecture.md` §34.A bis). Elle remplace
la série de la nuit du 31 décembre, prise sur l'ancienne démonstration (42 cours composés). Machine au
repos : les autres programmes ont pris au plus 0,1 cœur de plus qu'au repos pendant chaque mesure.

| Base | Cours (composés) | Scénario | Moteur | Faisable | Temps jusqu'à faisable | Non placés à la fin | Score des objectifs |
|---|---|---|---|---|---|---|---|
| démonstration | 710 (21) | existant | SolverForge | 3/3 | 27,3 s | 0 | −8 969 |
| démonstration | 710 (21) | existant | Timefold | 0/3 | — (300 s) | 228 | −7 983 |
| démonstration | 710 (21) | à partir de rien | SolverForge | 3/3 | 63,8 s | 0 | −1 410 |
| démonstration | 710 (21) | à partir de rien | Timefold | 0/3 | — (300 s) | 694 | 11 |
| petit (synthétique) | 126 (0) | à partir de rien | SolverForge | 3/3 | 0,98 s | 0 | −797 |
| petit (synthétique) | 126 (0) | à partir de rien | Timefold | 3/3 | 23,5 s | 0 | −797 |
| petit (synthétique) | 126 (0) | qualité, 20 s | SolverForge | 3/3 | 1,0 s | 0 | −185 |
| petit (synthétique) | 126 (0) | qualité, 20 s | Timefold | 0/3 | — | 10 | −632 |
| moyen (synthétique) | 252 (0) | à partir de rien | SolverForge | 3/3 | 2,5 s | 0 | −1 234 |
| moyen (synthétique) | 252 (0) | à partir de rien | Timefold | 3/3 | 50,3 s | 0 | −1 234 |
| moyen (synthétique) | 252 (0) | qualité, 20 s | SolverForge | 3/3 | 2,5 s | 0 | −623 |
| moyen (synthétique) | 252 (0) | qualité, 20 s | Timefold | 0/3 | — | 115 | −390 |

| Base | Carte de chaleur d'un cours, serveur (médiane, max) | Statistiques de qualité | Mémoire max du banc |
|---|---|---|---|
| démonstration | 752 ms, 871 ms | 601 ms | 1 305 Mo |
| petit | 30 ms, 86 ms | 25 ms | 663 Mo |
| moyen | 49 ms, 99 ms | 48 ms | 727 Mo |

Lecture :

- **SolverForge** place tous les cours partout, avec des temps réguliers d'un calcul à l'autre (27,3 à
  27,7 s sur la démonstration, même score). Le score des objectifs du scénario « existant » est bien
  moins bon que « à partir de rien » : le calcul s'arrête dès qu'il est faisable, et garde les
  placements importés du collège tels quels. Laisser la moitié des barrettes non décomposée n'y change
  rien (−8 969 comme avant) : un cours non décomposé réserve les mêmes ressources sur le même bloc.
- **Timefold** n'atteint pas de solution faisable en 300 s sur la démonstration, dans aucun des deux
  scénarios — son score des objectifs y est sans signification (une grille presque vide a peu de
  trous) ; sur les jeux synthétiques, il y arrive 20 à 25 fois plus lentement que SolverForge, et pas
  en 20 s.
- **Le scénario « qualité »** (20 s de recherche locale) varie d'un calcul à l'autre (SolverForge,
  petit : −66 la nuit du 31, −185 ici) : il se compare en médiane, avec prudence.
- **La carte de chaleur** tient ses 0,75 s depuis sa correction (§26.O) ; les statistiques prennent
  0,6 s.

Détail des calculs : fichiers JSON produits par le banc (non versionnés).

**Mesures « après » de l'étape 1** (1er janvier au soir, mêmes copies de bases, même protocole).
Une première version de l'étape rendait, pour chaque cours, une liste de lignes aux règles de trous,
même sans plage : le jeu moyen, qui n'a aucun cours composé, y perdait 13 % (SolverForge : 2,83 s
contre 2,51 s) et 18 % (Timefold : 59 s contre 50 s). Un raccourci rend au collecteur la ligne du bloc
entier sans allocation de plus qu'avant (`GapRows::One`) ; chiffres de cette version finale :

| Base | Scénario | Moteur | Avant | Après | Écart |
|---|---|---|---|---|---|
| démonstration | existant | SolverForge | 27,3 s (27,2 à 27,7) | 28,2 s (28,0 à 28,9) | +3 % |
| démonstration | à partir de rien | SolverForge | 63,8 s (63,1 à 67,0) | 66 s | dans le bruit |
| démonstration | existant, à partir de rien | Timefold | pas faisable en 300 s (228 et 694 non placés) | pas faisable en 300 s (231 et 696) | inchangé |
| petit | à partir de rien | SolverForge | 0,98 s | 1,0 s | dans le bruit |
| petit | à partir de rien | Timefold | 23,5 s (23,0 à 27,3) | 24,7 s | dans le bruit |
| moyen | à partir de rien | SolverForge | 2,51 s | 2,40 s | aucun |
| moyen | à partir de rien | Timefold | 50,3 s (50,2 à 56,7) | 53,6 s | dans le bruit |
| démonstration | carte de chaleur d'un cours | serveur | 752 ms | 729 à 753 ms | aucun |
| démonstration | statistiques de qualité | serveur | 601 ms | 611 ms | +2 % |

Mêmes scores partout (cours placés, score dur, score des objectifs de SolverForge) : la démonstration
n'a aucun cours composé découpé (ses barrettes sont côte à côte sur tout le bloc), les jeux
synthétiques aucun cours composé. **Seuils** : sans cours composé, pas de dégradation mesurable —
tenu sur les jeux synthétiques ; la démonstration garde +3 % sur le scénario « existant » de
SolverForge, au-delà du bruit de la référence (±1 %), sans doute le coût de la vérification « a-t-il
des plages ? » dans les règles de trous. Avec cours composés découpés : pas encore de jeu pour le
mesurer (le jeu « riche en cours composés » reste à écrire). **Machine** : d'autres programmes ont
pris jusqu'à 2 cœurs pendant une partie de la soirée ; seuls les calculs sans perturbation (autres
programmes à moins d'un demi-cœur au-dessus du repos) sont retenus ci-dessus.

### Lot 3 bis : conception, étape par étape

Le modèle commun aux trois étapes est celui des présences par site (`site_segments`, BR-007), déjà
transmis aux deux moteurs. L'impact détaillé sur chaque moteur est dans la section « trois étapes »
ci-dessous (« Impact sur les moteurs, étape par étape ») ; ici, l'essentiel.

**Commun — les plages de chaque ressource.** Côté Python (`course_placement_common.py`), pour chaque
cours composé, une liste de plages — (type de ressource, id, début relatif en minutes, durée, semaine,
masque de périodes) — **seulement pour les ressources qui n'occupent pas tout le bloc, toutes ses
semaines et toutes ses périodes** : un cours simple, et un cours composé en modes 1 à 5, n'en ont
aucune. Calculées à partir des séances (`parent_timeslot_offset` × pas de la grille,
`duration_minutes`, `week_type`, `period_ids`). Une ressource qu'aucune séance ne porte garde le bloc
entier.

**Étape 1 — trous justes, réservation inchangée** (faite le 1er janvier, §26.P).

1. Trous et statistiques : les lignes (jour, début, durée, semaine) d'une ressource viennent de ses
   plages au lieu du bloc entier — quatre règles de trous dans chaque moteur, et `quality.rs`.
2. Conflits, règles de charge, contrôle d'intégrité, écriture du résultat : **inchangés**. Aucun emploi
   du temps illégal ne peut passer, et réorganiser les séances après placement reste toujours
   possible.
3. Ouvrir la succession (D3, revue le 1er janvier) : `SUCCESSION_MODE` reçoit un numéro de mode, et
   `CompositionModes` l'organisation correspondante (durée partagée, chaque séance à la suite de la
   précédente) ; l'assistant avertit que les ressources restent réservées sur tout le bloc.
4. Mesures « après » : le même banc, sur les mêmes copies, comparées aux seuils.

**Étape 2 — le calcul choisit l'ordre des séances.**

1. Une variable de décision par cours composé non verrouillé (`lock_structure` décoché) : l'indice de
   la variante retenue parmi une petite liste (ordre des séances, semaines A et B échangées), comme
   `week_type_choice_idx` ; un cours verrouillé ou figé n'a qu'une variante. Les règles de trous lisent
   les plages de la variante choisie.
2. Écriture du résultat : la variante devient un décalage et une semaine pour chaque séance. En mode
   client, le navigateur renvoie au serveur, en plus du créneau et de la semaine de chaque cours, la
   variante choisie pour chaque cours composé : sans elle, le serveur ne saurait pas dans quel ordre
   réécrire les séances. Format du résultat et version des règles changent donc.
3. À trancher : changer l'ordre compte-t-il comme « déranger » l'emploi du temps (règle de stabilité) ?
4. Mesures « après », dont celles du navigateur (banc à ajouter).

**Étape 3 — calcul par séance complet** (seulement si les mesures montrent que les heures réservées
pour rien empêchent vraiment de placer des cours).

1. Conflits : le filtre « chevauchement horaire puis partage de la ressource » devient « pour chaque
   ressource partagée, ses plages dans l'un et dans l'autre cours se chevauchent (temps, semaine,
   période) » ; une ressource sans plage garde le bloc entier. Mêmes noms de règles, mêmes pénalités :
   un emploi du temps sans cours découpé garde exactement le même score.
2. Contrôle d'intégrité en base (`validate_placement_conflicts`) et contrôles de l'interface (dépôt
   dans la grille, mini-grille de l'assistant) : même logique exactement.
3. Règles de charge (heures par jour, par demi-journée, amplitude, présence) : inchangées au premier
   pas — elles comptent le bloc entier, ce qui ne laisse jamais passer un emploi du temps illégal
   (elles surestiment la charge).
4. Mesures « après ».

### Lot 3 bis : trois étapes plutôt qu'une (proposition du 1er janvier, à décider) — *figure 8*

Le premier plan du lot (arrêté le 31 décembre au soir) allait droit au calcul par séance complet. Une
remarque de l'utilisateur en montre le prix : **tant que le cours réserve toutes ses ressources sur tout son bloc, on peut
réorganiser ses séances à l'intérieur après placement** (inverser deux séances, changer une durée)
sans jamais créer de conflit, puisque personne d'autre ne peut avoir pris la place. Le vrai défaut du
comportement actuel est ailleurs : **les trous des statistiques sont faux**. On sépare donc deux
choses que la conception mélangeait :

- **la réservation** (règles strictes : conflits, contrôle d'intégrité) : gardée sur tout le bloc aux
  étapes 1 et 2, prudente, et qui laisse la réorganisation toujours possible ;
- **le décompte des trous** (objectifs du calcul, statistiques, tableau de bord) : séance par séance
  dès l'étape 1.

**L'exemple de la figure 8.** Mardi matin, un cours composé de deux séances « les unes en dessous des
autres » occupe le bloc 9 h – 11 h : séance A, Mme Martin avec le groupe 1 ; séance B, M. Durand avec le
groupe 2. Hors du bloc, Mme Martin a cours à 8 h, M. Durand à 11 h. Chacun n'enseigne qu'une heure du
bloc, mais le moteur les réserve tous les deux pour les deux heures.

![Figure 8 — Trois étapes vers le calcul par séance : ce qui est réservé, ce qui compte comme trou, ce qui reste possible](proposition_decomposition_cours/f8-etapes-calcul-par-seance.png)
*Figure 8 — Trois étapes vers le calcul par séance : ce qui est réservé, ce qui compte comme trou, ce qui reste possible*

- **Aujourd'hui.** Les deux enseignants sont réservés sur tout le bloc, et tout le bloc compte comme
  occupé. La matinée affiche 0 h de trou, alors que chacun attend une heure sans élèves (2 h au total)
  : le calcul, qui cherche à réduire les trous, ne voit rien à améliorer. Seul avantage : inverser A et
  B après placement ne crée jamais de conflit.
- **Étape 1 : trous justes.** Rien ne change dans la grille ni dans les réservations ; seul le décompte
  change : une heure réservée sans séance compte comme un trou si elle tombe entre deux cours. Les
  statistiques affichent les 2 h réelles, et le calcul essaie de poser le bloc là où ces heures ne
  coupent rien (en fin de matinée, par exemple). L'utilisateur peut toujours inverser A et B lui-même.
- **Étape 2 : le calcul choisit l'ordre des séances.** Si les séances ne sont pas verrouillées
  (`lock_structure`, « Structure verrouillée », déjà sur le cours mais lu par aucun moteur), le calcul
  essaie les deux ordres et garde le meilleur. Ici, A puis B : l'heure réservée de Mme Martin passe en
  fin de matinée, celle de M. Durand en début de bloc, plus aucun trou. C'est l'option « Verrouiller
  les séances » d'EDT, décochée. Les réservations ne changent pas : rien ne peut devenir impossible.
- **Étape 3 : calcul par séance complet** (le premier plan, devenu l'étape 3 de la conception ci-dessus). On ne réserve plus que les heures
  de séance : Mme Martin est libre à 10 h, le calcul peut y placer un autre cours (4E3). C'est le seul
  gain propre à cette étape — des heures d'enseignant rendues utilisables. En contrepartie, inverser A
  et B devient un déplacement comme un autre, qui peut être refusé : Mme Martin aurait deux cours à 10 h.

| | Aujourd'hui | Étape 1 | Étape 2 | Étape 3 |
|---|---|---|---|---|
| Heures réservées | tout le bloc | tout le bloc | tout le bloc | séances seulement |
| Trous dans les statistiques | faux (trop bas) | justes | justes | justes |
| Le calcul réduit ces trous | non | en déplaçant le bloc | en déplaçant le bloc et en changeant l'ordre des séances à l'intérieur du bloc | oui, et il réutilise les heures libres |
| Réorganiser les séances après placement | toujours possible | toujours possible | toujours possible | peut être refusé |
| Travail dans les moteurs | — | règles de trous et statistiques | + un choix d'ordre par cours composé | toutes les règles de conflit, et le contrôle d'intégrité |
| Risque | — | faible | moyen (calcul plus long) | élevé |

**Cours composé pas entièrement décomposé.** Une ressource qu'aucune séance ne porte n'a pas de plage
connue : elle reste occupée sur tout le bloc, à toutes les étapes, pour la réservation comme pour les
trous. Ses trous ne deviennent justes qu'une fois le cours décomposé — ces cours sont signalés « à
décomposer » partout depuis le lot 2.

#### Impact sur les moteurs, étape par étape

Les deux moteurs — SolverForge (Rust, au serveur et dans le navigateur en WebAssembly) et Timefold
(Python) — calculent aujourd'hui sur le **bloc entier** du cours composé.

**Étape 1 — trous justes, réservation inchangée.**

- *Données fournies aux moteurs* (collecte Python, `course_placement_common.py`) : pour chaque cours
  composé, les plages de chaque ressource (enseignant, classe, partie de classe) — décalage dans le
  bloc, durée, semaine — déduites des séances. Même modèle que les présences par site (BR-007,
  `site_segments`), déjà transmises aux deux moteurs. Un cours simple, ou un cours composé dont chaque
  ressource occupe tout le bloc, n'en a pas : rien ne change pour lui.
- *SolverForge* (`constraints.rs`) : les quatre règles de trous (`division_gap_minimization`,
  `division_gap_tolerance`, `teacher_gap_minimization`, `teacher_gap_tolerance`) rassemblent
  aujourd'hui une ligne « jour, début, durée, semaine » par cours ; elles en rassembleront une par
  plage de la ressource. Le calcul du trou (`weekly_gap_minutes_of_with_half_board`) ne change pas : il
  reçoit des lignes plus justes, où l'heure réservée de Mme Martin ne figure plus.
- *Timefold* (`timefold_engine/constraints.py`) : les mêmes quatre règles, dans sa version Python ;
  le test qui vérifie que les deux moteurs appliquent les mêmes règles le garantit.
- *Statistiques et tableau de bord* (`quality.rs`) : les trous des enseignants et des profils d'élèves
  passent aussi par les plages. Les élèves du groupe 1 attendent pendant la séance B : c'est un vrai
  trou pour eux, qui apparaîtra aussi.
- *Inchangés* : règles de conflit, règles de charge (heures par jour, amplitude…), contrôle
  d'intégrité à l'enregistrement, écriture du résultat. Aucun emploi du temps illégal ne peut passer.
- *Automatiques* : la carte de chaleur, et le calcul dans le navigateur (même code Rust, binaire
  WebAssembly recompilé).
- *Limites* : les séances limitées à certaines périodes de l'année — les règles de trous ne tiennent
  pas compte des périodes aujourd'hui ; au premier pas, la plage reste sur toute l'année.
- *Performance* : seuls les cours composés ont plus de lignes (42 sur 710 dans la démonstration). Coût
  attendu faible ; mesures avant et après obligatoires, avec le banc et le protocole ci-dessus.

**Étape 2 — le calcul choisit l'ordre des séances.**

- *Nouvelle variable de décision* : chaque cours composé non verrouillé reçoit une petite liste de
  variantes (A puis B, B puis A ; ou A et B échangés entre semaine A et semaine B) ; le calcul choisit
  l'une d'elles, comme il choisit déjà la semaine d'un cours en quinzaine (`week_type_choice_idx`,
  liste de valeurs propre à chaque cours). Les règles de trous lisent les plages de la variante
  choisie.
- *SolverForge* : une variable de plus dans `domain.rs` et les mouvements qui la font varier ; la
  construction part de la variante saisie ; un cours verrouillé ou figé n'a qu'une variante.
- *Timefold* : la même variable, avec sa liste de valeurs propre à chaque cours et ses mouvements.
- *Question à trancher* : changer l'ordre des séances d'un cours déjà placé compte-t-il comme
  « déranger » l'emploi du temps (règle de stabilité, −1) ? Sinon, le calcul réorganiserait librement
  des cours que l'utilisateur avait ordonnés à la main.
- *Écriture du résultat* (`course_placement_common.py`) : la variante retenue devient un décalage et
  une semaine pour chaque séance enfant, réécrite. Les séances restent dans le bloc : le contrôle
  d'intégrité n'est pas concerné.
- *Calcul dans le navigateur* : le navigateur renvoie aujourd'hui, pour chaque cours, le créneau et
  la semaine trouvés ; il devra aussi renvoyer la variante choisie pour chaque cours composé, sans
  quoi le serveur ne saurait pas dans quel ordre réécrire les séances ; le format
  change, et la version des règles aussi (un navigateur resté sur l'ancien binaire serait refusé, ce
  qui est voulu).
- *Carte de chaleur* : soit la variante actuelle (simple), soit toutes les variantes pour chaque
  créneau (deux fois plus long pour deux variantes).
- *Interface* : une case « Laisser le calcul réorganiser les séances » dans l'assistant (l'inverse de
  `lock_structure`) ; après un calcul, la grille montre les séances réordonnées.
- *Performance* : l'espace de recherche grandit (facteur 2 environ par cours composé concerné) ; le
  calcul peut être plus lent. Mesures avant et après obligatoires, sur les deux moteurs.

**Étape 3 — calcul par séance complet.**

- *SolverForge* : les règles de conflit (`teacher_conflict`, `non_teaching_staff_conflict`,
  `detached_student_conflict`, `division_conflict`, `leaf_classroom_conflict`, `class_part_conflict`,
  probablement `group_link_conflict`) vérifient aujourd'hui « les deux blocs se chevauchent » puis
  « ils partagent une ressource » ; elles deviennent « pour chaque ressource partagée, ses plages dans
  l'un et l'autre cours se chevauchent » (temps, semaine, période). Ce sont les règles les plus
  sollicitées du calcul.
- *Timefold* : les mêmes règles, dans sa version Python, avec le test de parité règle par règle.
- *Contrôle d'intégrité en base* (`validate_placement_conflicts`) : même logique exactement, sinon il
  refuse un emploi du temps que le moteur juge valide ou, pire, laisse passer un chevauchement — ce
  que la règle d'intégrité du projet interdit.
- *Contrôles de l'interface* : la vérification au dépôt dans la grille (fenêtre de conflit) et la
  mini-grille de l'assistant — réorganiser les séances d'un cours placé devient un déplacement à
  vérifier, qui peut être refusé.
- *Règles de charge* (heures par jour, par demi-journée, amplitude, jours de présence…) : laissées sur
  le bloc entier au premier pas — elles surestiment la charge, ce qui est prudent mais peut refuser des
  placements en réalité possibles.
- *Performance* : comparaisons deux à deux, la partie la plus coûteuse du calcul ; d'où le repli prévu
  (ne découper que les ressources qui n'occupent pas tout le bloc).

| | Étape 1 | Étape 2 | Étape 3 |
|---|---|---|---|
| Collecte Python | plages par ressource | + variantes par cours composé | plages aussi pour les conflits |
| SolverForge (serveur et navigateur) | 4 règles de trous, statistiques | + une variable, ses mouvements, l'écriture des séances | ~7 règles de conflit |
| Timefold | 4 règles de trous | + une variable, ses mouvements | ~7 règles de conflit |
| Contrôle d'intégrité en base | inchangé | inchangé | à réécrire, même logique que les moteurs |
| Carte de chaleur | automatique | variante actuelle, ou essai de chaque variante | automatique |
| Format du résultat navigateur → serveur (mode client) | inchangé | + l'ordre des séances choisi pour chaque cours composé | inchangé |
| Peut laisser passer un emploi du temps illégal | non | non | oui, si les trois vérifications divergent |
| Mesures avant / après | oui | oui, coût de la recherche | oui, coût des conflits |

**Recommandation** (le choix des étapes n'est pas encore décidé) : l'étape 1, qui corrige les
statistiques sans rien retirer à l'utilisateur, et ouvre « Les unes en dessous des autres » seule avec
un avertissement dans l'assistant (décidé : D3, revue le 1er janvier) ; l'étape 2 si l'on veut que le calcul optimise aussi l'ordre des séances ; l'étape 3
seulement si les mesures montrent que les heures réservées pour rien empêchent vraiment de placer des
cours.
