# Pré-rentrée : comprendre l'enchaînement et simplifier le menu — proposition

*Statut : **réalisée et archivée le 31 décembre 2026** (ouverte le 29 décembre 2026 ; décisions n° 1 à
15, la 3 ajustée, la 5 revue, la cible de la 6 reportée, la 7 : pas d'état « désactivé » ; les six lots
réalisés les 30 et 31 décembre 2026, section 8). Ses conclusions durables sont dans `spec.md` et
`architecture.md` (voir ci-dessous) ; ce qui reste à faire est versé dans `roadmap.md` § 3.*

*Elle porte sur la rubrique **Pré-rentrée** du menu (module `timetable_preparation`,
`backend/app/modules/timetable_preparation/ui.json`), ses écrans et ses quatre assistants
(`wizards/`), et sur les règles de propagation MEF → services (`base_school/models/mef.py`,
`service.py`). Fonctionnel actuel : `spec.md`, « Menu de la pré-rentrée : un parcours guidé » et
§ 4 à 4octies ; guide : `user_doc/chef_etablissement_doc.md` § 6.*

*Point de départ : la rubrique a été écrite en s'inspirant du module **Prérentrée** d'EDT (Index
Éducation), mais on s'y perd. Ce document explique comment les écrans s'enchaînent, quand utiliser
lequel, le compare à EDT, liste ce qui rend le parcours confus (dont trois bugs : le double comptage des spécialités, corrigé par le lot 4 ; le placement à la main qui ignorait les parties de classe, C13, corrigé ; la vue d'une classe sans les cours de ses groupes, C14, corrigé)
et propose des simplifications. Les décisions sont rassemblées en section 7, le plan de réalisation par lots en
section 8.*

**Sources.**
- Guide pratique EDT 2023 (`/home/ubuntu/edt_analysis/EDT IndexEducation/Guide-Pratique-EDT-FR-2023.pdf`) :
  chapitre « Prérentrée » p. 241-252, « Créer les cours non placés » p. 86-94 (méthode n° 3,
  générer les cours à partir des MEF), « Prévoir les enseignements de spécialité » p. 71-82.
- Base de connaissance Index (Personnel › Client & Monoposte, section « Prérentrée »), lue le
  24 décembre 2026, captures d'écran comprises :
  [389 Élaborer le TRMD](https://docs.index-education.com/docs_fr/fr-sp-99-389.php),
  [6812 Répartir les élèves dans les classes](https://docs.index-education.com/docs_fr/fr-sp-99-6812.php),
  [393 Générer automatiquement les cours](https://docs.index-education.com/docs_fr/fr-sp-99-393.php),
  [6885 Que dois-je savoir avant d'utiliser ce module ?](https://docs.index-education.com/docs_fr/fr-sp-99-6885.php),
  [1253 Effectifs à l'échelle du MEF ou de la classe ?](https://docs.index-education.com/docs_fr/fr-sp-99-1253.php),
  [1628 Groupes de besoins et spécialités dans les besoins](https://docs.index-education.com/docs_fr/fr-sp-99-1628.php),
  [6892 Écart entre besoins et DHG](https://docs.index-education.com/docs_fr/fr-sp-99-6892.php),
  [6895 Nombre maximum d'élèves par structure](https://docs.index-education.com/docs_fr/fr-sp-99-6895.php),
  [6897 Répartition par les enseignants](https://docs.index-education.com/docs_fr/fr-sp-99-6897.php),
  [392 Élèves non affectés](https://docs.index-education.com/docs_fr/fr-sp-99-392.php) ; lues le
  30 décembre 2026 (section « Spécialités et besoins » et « Groupes ») :
  [32-212 Générer les parcours](https://docs.index-education.com/docs_fr/fr-sp-32-212.php),
  [32-213 Générer les groupes et les cours de spécialité](https://docs.index-education.com/docs_fr/fr-sp-32-213.php),
  [32-10040 Groupes de besoins au collège](https://docs.index-education.com/docs_fr/fr-sp-32-10040.php),
  [32-1039](https://docs.index-education.com/docs_fr/fr-sp-32-1039.php),
  [32-1040](https://docs.index-education.com/docs_fr/fr-sp-32-1040.php),
  [32-1034](https://docs.index-education.com/docs_fr/fr-sp-32-1034.php),
  [53-5097 Gérer les liens entre parties](https://docs.index-education.com/docs_fr/fr-sp-53-5097.php).
- Code au 29 décembre 2026 (branche `005-improve-ui`).

## 1. Comment fonctionne la pré-rentrée aujourd'hui

### 1.1 Trois étages et deux branches

```
          MEF (gabarit : matières et heures d'un niveau de formation)
           │  rattacher une classe au MEF crée ses services, un par ligne du gabarit
           ▼
   Services (une ligne par classe ou groupe et par matière : heures, découpage, professeurs)
           │  « Générer les cours » recopie les services en cours
           ▼
         Cours  ──► Emploi du temps (placement)

  Branche « moyens »  : enseignants (heures dues, ARE…) + dotation ──► TRMD (besoins / moyens)
  Branche « élèves »  : élèves ──► classes ──► groupes de spécialité (qui créent des services)
```

- **MEF** (`Mef`, `MefService`) : le gabarit. Chaque ligne du gabarit (`MefService`) porte une
  matière, sa discipline et ses trois durées (classe entière, effectif réduit, dédoublement).
- **Services** (`Service`, `ServiceRepartition`) : le besoin réel, classe par classe (ou groupe par
  groupe). Un service n'est jamais créé ni supprimé à la main : il naît du gabarit. Son découpage
  en séances (« 2×1h hebdomadaire ») est porté par ses lignes de répartition.
- **Alignements** (`Alignment`) : des services qui ont lieu au même moment (barrette de LV2). Ils
  doivent avoir exactement le même découpage.
- **Cours** (`Course`) : produits par la génération ; seul le placement travaille dessus.

### 1.2 Règles de propagation qui conditionnent l'ordre

| Règle | Effet | Où |
|---|---|---|
| Créer une ligne de MEF crée un service pour chaque classe déjà rattachée au MEF | Automatique, sans exception | `MefService.create` |
| Rattacher une classe à un MEF crée un service pour chaque ligne du MEF | Automatique | `MefDivision.create` |
| Modifier une ligne de MEF **écrase** ses champs sur tous les services issus d'elle, **y compris ceux retouchés à la main** | « Propagation forcée » (`spec.md` § 4bis) | `MefService.update` |
| « Générer les cours » **supprime tous les cours** (placés ou non) puis les recrée depuis les services et les alignements | Le nombre de cours supprimés est annoncé avant | `generate_courses_from_services` |
| La génération recopie dans chaque cours les professeurs de son service | Une affectation faite après coup n'atteint pas les cours déjà générés | idem |
| « Générer les groupes de spécialité » crée des groupes, des parties de classe et **des services** | Il faut revenir au contrôle avant de générer les cours | `_apply_specialty_plan` |

### 1.3 Le menu actuel

| Sous-groupe | Écrans (consultation, saisie) et assistants (▶, écrivent en base) | Étape du tableau de bord |
|---|---|---|
| 1. Structure | MEF | MEF |
| 2. Services | Services par classe · Liste des services · ▶ Affecter les professeurs | Services |
| 3. Contrôler | TRMD · Heures par discipline / MEF · Heures par professeur / division · Professeurs par discipline / division · Répartitions par discipline / division | — |
| 4. Élèves | Élèves · Élèves à regrouper / séparer · ▶ Affecter les élèves aux classes · Seuils de spécialité · ▶ Générer les groupes de spécialité | Élèves |
| 5. Générer | ▶ Générer les cours | Cours |

Hors de la rubrique, mais nécessaires à la pré-rentrée :
- la **dotation** (heures postes, HSA, postes alloués, `TrmdBudget`) : fiche Discipline, champ
  « Budgets TRMD » ;
- les **heures dues, ARE, ARA, missions, service dans un autre établissement, statut
  définitif / provisoire** et les **préférences d'affectation** (HSA maximum, incompatibilités,
  préférences par niveau) : fiche Enseignant, onglet « Horaires » ;
- le **plafond de vœux de spécialité** d'un niveau : référentiel des niveaux ;
- les **critères de répartition** d'un élève (assiduité, résultats, comportement) : fiche Élève,
  onglet « Scolarité ».

### 1.4 Les quatre assistants

| Assistant | Lit | Écrit | Particularités |
|---|---|---|---|
| ▶ Affecter les professeurs | Services non verrouillés, disciplines et préférences des enseignants | Les professeurs des services | Simulation, propositions cochables, application ; `teachers_locked` protège un service |
| ▶ Affecter les élèves aux classes | Élèves des MEF d'un niveau (y compris **sans classe**), critères pondérés, élèves à regrouper / séparer | La classe des élèves | Glouton, niveau par niveau ; place aussi les élèves sans classe (`spec.md` § 6ter) ; pas de verrouillage d'élève |
| ▶ Générer les groupes de spécialité | Vœux des élèves **qui ont une classe**, seuils (matière, niveau), plafond de vœux | Groupes, parties de classe, lignes de MEF manquantes, services de groupe | Ignore et signale les élèves sans classe ; volume par défaut 4h en première, 6h en terminale |
| ▶ Générer les cours | Services, répartitions, alignements | Tous les cours (après suppression de tous les cours existants) | Un cours composé par occurrence d'un alignement |

### 1.5 Quand utiliser quel menu

C'est le calendrier qu'Index recommande (guide p. 241, fiche 6885), appliqué aux écrans actuels :

| Période | Travail | Écrans actuels |
|---|---|---|
| Novembre – janvier | Mettre à jour les MEF, rattacher les classes prévues, saisir les effectifs prévus | 1. Structure › MEF |
| Novembre – février | Ajuster les services classe par classe ; aligner les classes qui ont cours ensemble | 2. Services › Services par classe ; « Aligner » dans les tableaux croisés de « 3. Contrôler » |
| Février – mars (DHG reçue) | Comparer besoins et moyens, saisir la dotation et les moyens provisoires | 3. Contrôler › TRMD ; fiche Discipline ; fiche Enseignant |
| Juin – juillet | Répartir les élèves dans les classes | 4. Élèves › Élèves à regrouper / séparer, ▶ Affecter les élèves aux classes |
| Juin – juillet (lycée) | Constituer les groupes de spécialité | 4. Élèves › Seuils de spécialité, ▶ Générer les groupes de spécialité |
| Juillet | Affecter les professeurs aux services | 2. Services › ▶ Affecter les professeurs |
| Juillet, en dernier | Créer les cours | 5. Générer › ▶ Générer les cours |

## 2. Le module Prérentrée d'EDT

### 2.1 Les onglets

`Prérentrée >` **Matières** (discipline, spécialité, groupes de besoins, effectifs maximum par
défaut) · **Professeurs** (disciplines, apport, ARE / ARA, statut définitif ou provisoire, HSMax,
matières enseignables, IMP) · **MEF › Services** · **Classes prévisionnelles › Services** ·
**Spécialités et besoins** (offres, parcours, nombre de groupes) · **Besoins prévisionnels**
(› Prévision par matière, avec l'alignement ; › Tableau de Répartition des Moyens par Discipline)
· **Répartition des élèves** (› Élèves et vœux ; › Élèves à regrouper / répartir ; › Fiche de
renseignements ; › Affectation des élèves aux classes prévisionnelles) · **Répartition des
services** (› Affectation des professeurs aux services ; › Consommations par discipline ;
› Équipe pédagogique ; › Récapitulatif des services) · **Préparation des cours** (› Services
prévisionnels, découpage en cours ; › Alignement des services ; › Affectation des professeurs aux
services).

### 2.2 L'enchaînement recommandé par Index

1. **Travailler dans une nouvelle base**, celle qui deviendra la base de l'année suivante, créée
   idéalement après la bascule STS-web (fiche 6885, guide p. 241). C'est le garde-fou de tout le
   module : ce qui suit écrase des données.
2. **Mettre à jour les données, de gauche à droite** (novembre à février) : matières, professeurs,
   MEF, classes prévisionnelles. Les saisies descendent d'un onglet au suivant ; **« les données
   reportées […] peuvent être modifiées au cas par cas, sans modifier les données saisies à la
   racine »** (fiche 6885, captures à l'appui). Les effectifs maximum par structure descendent de
   la même façon : établissement (30 en classe entière, 15 en effectif réduit), puis matière, puis
   MEF (fiche 6895).
3. **Calculer les besoins par matière** : c'est là qu'on **aligne** les services qui ont cours
   ensemble et qu'on corrige à la main le nombre de groupes, par niveau, par sélection de classes
   ou de MEF (fiche 389, étape 3).
4. **Élaborer le TRMD** : la dotation se saisit **dans l'écran du TRMD**, **une fois pour tout
   l'établissement** (encadré « Gestion de votre dotation » : heures globales, HSA, IMP ; les heures
   postes s'en déduisent), et non discipline par discipline. Le même encadré affiche les besoins et
   l'écart. Les moyens provisoires se saisissent aussi dans le TRMD, et ils créent les professeurs
   provisoires (fiches 389 et 6892).
5. **Répartir les élèves** (fin d'année) dans des **classes prévisionnelles**, niveau par niveau,
   avec critères pondérés, élèves à regrouper / répartir, caractéristiques de chaque classe
   (interdire les redoublants, mixité, élèves exclus), verrouillage des élèves satisfaisants,
   raison affichée pour les élèves non placés, puis **validation** qui transfère la répartition
   (fiches 6812 et 392). Des professeurs habilités peuvent préparer une proposition (fiche 6897).
6. **Générer les cours** : découper les services, vérifier les alignements, affecter les
   professeurs (à la main ou par simulation, contrôlée par « Consommations par discipline » et
   « Équipe pédagogique »), puis « Créer les cours », qui **écrase les cours existants**. Index
   recommande de le faire **en une fois pour tous les niveaux** et de ne plus revenir dans le
   module ensuite (fiche 393).

Deux précisions qui comptent pour nous :
- **La génération des cours est indépendante de la répartition des élèves** : « avant ou après »,
  mais toujours après la création des classes prévisionnelles et de leurs services (fiche 6885).
- **Les spécialités ne servent dans Prérentrée qu'à chiffrer les besoins** (nombre de groupes par
  matière, saisi ou calculé depuis les parcours, fiche 1628). Pour créer les cours, Index conseille
  de **désactiver** les services de spécialité de Prérentrée et de créer les groupes dans
  Emploi du temps › Spécialités (fiche 393), où ils se génèrent **sans affectation préalable des
  élèves aux classes** (guide p. 71).

### 2.3 Ce que montrent les captures de la fiche 389

Les captures d'écran de la fiche « Élaborer le TRMD » (lues le 29 décembre 2026) précisent plusieurs
points que le texte ne dit pas, ou peu :

- **Saisie commune à plusieurs MEF.** Dans MEF › Services, on sélectionne tous les MEF d'un niveau
  (3EME, 3EME SEGPA, 3EME ULIS, 3EME UPE2A) : une bande « Matières communes à au moins deux MEF »
  regroupe les matières qu'ils partagent, modifiées **une seule fois** pour tous ; les services
  propres à chaque MEF se saisissent ensuite, MEF par MEF.
- **Service désactivé.** Une boule verte devant chaque service : un double-clic le **désactive**.
  Il n'est plus compté dans les besoins, sans être supprimé (cours suivis au CNED ou dans un autre
  établissement). C'est ce même geste qu'Index recommande pour les services de spécialité avant de
  créer les cours (fiche 393).
- **Colonnes d'un service** : Classe, Réduit, Ddb. (heures en classe entière, effectif réduit,
  dédoublement), El./Réd. (élèves par groupe réduit), et **H./El.**, la durée par élève, qui
  vérifie le total d'un coup d'œil.
- **Service détaillé.** Dans Classes prévisionnelles › Services, le bouton « Détailler le service »
  découpe un service de classe en **sous-services** de matières ou de disciplines différentes
  (exemple : FRANÇAIS 4h en classe entière et FRANÇAIS UPE2A 12h en effectif réduit, dans la même
  classe).
- **Héritage avec retouches.** Une discipline qu'on ne peut pas fixer au niveau du MEF se précise
  dans la classe prévisionnelle, et la pondération s'y ajuste aussi : les retouches de classe
  restent en place (même règle que la fiche 6885, voir décision 1).
- **Professeurs.** Le statut est une liste de libellés libres, chacun rattaché à « D » (moyen
  définitif) ou « P » (provisoire) pour le TRMD ; un enseignant de plusieurs disciplines a un
  apport par discipline ; HSMax vaut 2h par défaut ; matières enseignables et IMP par enseignant.
- **Prévision par matière.** Une ligne par matière : discipline, MEF, effectif comparé à la
  capacité, heures et nombre de classes ou de groupes, besoins. L'alignement se fait par un clic
  droit (« Aligner les heures en classe entière » ou « en effectif réduit ») et n'accepte que des
  services de **même structure, même durée et même pondération** ; le nombre de groupes se
  corrige à la main.
- **TRMD.** Colonnes Écart (M + D − B), Moyens provisoires (postes, heures), Moyens prévisibles
  (M + D + R), Bilan (écart, HSA), IMP ; et l'encadré de dotation de l'établissement, avec pour
  chaque ligne (Global, Heures postes, HSA, IMP) la dotation, le besoin et l'écart.

![Figure 3 — l'équivalent EDT redessiné (encadré de dotation, ligne de discipline du TRMD)](proposition_pre_rentree/p3-edt.png)

### 2.4 Correspondance

| EDT | Skolastix aujourd'hui |
|---|---|
| Prérentrée › Matières | Ressources › Matières (discipline, spécialité) ; pas d'effectif maximum par matière |
| Prérentrée › Professeurs | Fiche Enseignant (onglet « Horaires »), hors de la rubrique |
| MEF › Services | 1. Structure › MEF |
| Classes prévisionnelles › Services | 2. Services › Services par classe |
| Besoins prévisionnels › Prévision par matière (alignement, nombre de groupes) | « Aligner » dans les tableaux croisés de 3. Contrôler ; nombre de groupes calculé, non modifiable |
| Besoins prévisionnels › TRMD (dotation globale de l'établissement, moyens provisoires) | 3. Contrôler › TRMD (lecture seule) ; dotation **par discipline** dans la fiche Discipline (`TrmdBudget` : heures postes, HSA, postes) ; provisoires dans la fiche Enseignant |
| MEF › Services, sélection de plusieurs MEF (matières communes) | MEF par MEF |
| Boule verte : service désactivé | Aucun équivalent : un service ne se désactive ni ne se supprime ; *décision 7 : on le met à 0 h, ligne grisée* |
| Détailler le service (sous-services) | Aucun équivalent : un seul service par ligne de MEF et par classe |
| Spécialités et besoins | Seuils de spécialité + ▶ Générer les groupes de spécialité (qui crée aussi les services) |
| Répartition des élèves | Élèves à regrouper / séparer + ▶ Affecter les élèves aux classes |
| Répartition des services › Affectation, Consommations, Équipe pédagogique | ▶ Affecter les professeurs ; Heures par professeur / division ; Professeurs par discipline / division |
| Préparation des cours › Services prévisionnels (Nb cours) | Colonne « Répartitions » de Services par classe |
| Créer les cours | ▶ Générer les cours |

## 3. Ce qui rend le parcours confus

### C1. Le menu suit les dépendances, pas le calendrier

« 2. Services » mélange la saisie de novembre (Services par classe) et un assistant de juillet
(Affecter les professeurs). « 3. Contrôler » se consulte en février puis de nouveau en juillet.
« 4. Élèves » précède « 5. Générer » alors que les deux sont indépendants (sauf les spécialités).

### C2. Les retouches locales sont écrasées

Modifier une ligne de MEF écrase les services retouchés à la main (c'est voulu par `spec.md`
§ 4bis). C'est ce qui oblige à « finir le MEF avant tout le reste ». EDT fait l'inverse : les
données héritées se modifient au cas par cas sans être écrasées par une modification à la racine.

**Plus large que la spec ne le dit** (vérifié le 29 décembre 2026 par un test temporaire, retiré) :
`MefService.update` recopie **tous** les champs miroirs à **chaque** modification de la ligne, même
quand on ne change qu'un champ qui n'est pas recopié. Or recopier une durée régénère le découpage
du service (`_sync_full_class_repartitions` et ses pareilles). Conséquence : un découpage retouché
dans une classe (2 × 2h au lieu de 4 × 1h) **revient à 4 × 1h dès qu'on modifie, par exemple,
l'effectif attendu de la ligne de MEF**. Champs recopiés aujourd'hui : matière, discipline,
modalité d'élection (`base_school_french`), exclusion de la remontée STS (`timetable_french`),
pondération et les trois durées (`timetable_preparation`) ; le nombre d'élèves en effectif réduit
n'est pas recopié mais lu en direct sur la ligne de MEF, il ne peut donc pas diverger.

### C3. Des écrans de la préparation sont rangés ailleurs

Dotation (fiche Discipline — *la ventilation par discipline y reste, décision 6*), heures dues, ARE, statut provisoire et préférences d'affectation
(fiche Enseignant), plafond de vœux (référentiel des niveaux), critères de répartition (fiche
Élève). EDT met Matières et Professeurs dans le module, et saisit la dotation et les moyens
provisoires dans le TRMD lui-même.

### C4. « 3. Contrôler » contient de la saisie, et ses tableaux servent deux phases

L'alignement, qui change les besoins, se fait par l'action « Aligner » de trois des quatre
tableaux croisés. Et ces tableaux, tous construits sur les services, servent deux moments
différents :
- **besoins** : Heures par discipline / MEF, Répartitions par discipline / division ;
- **équipes** : Heures par professeur / division, Professeurs par discipline / division.

### C5. Les spécialités dépendent des classes des élèves

L'assistant répartit les élèves de chaque classe dans des parties de classe : il lui faut des
élèves déjà dans leurs classes, et il ignore les élèves sans classe. Chez EDT, les groupes de
spécialité se génèrent sans affectation préalable, et Prérentrée ne s'en sert que pour chiffrer
les besoins.

### C6. « Générer les cours » remplace tout

Comme dans EDT. Mais EDT suppose une base dédiée à l'année suivante ; ici, on travaille dans la
base de l'année en cours, et un lancement tardif efface des cours déjà placés, décomposés ou
ajustés. Le sujet de fond (une base par année) est dans
[reflexion_annees_versions_edt_quotidien.md](../reflexion_annees_versions_edt_quotidien.md).

### C7. Bug : les spécialités sont comptées deux fois — *à corriger plus tard*

Constaté le 23 décembre, revérifié le 29 décembre 2026 sur le code actuel.

**Cause 1 — services de classe en trop.** Quand « Générer les groupes de spécialité » ne trouve
pas de ligne de MEF pour une spécialité, il la crée (`_find_or_create_mef_service`). Or
`MefService.create` crée automatiquement un service « classe entière » pour **chaque classe** du
MEF. Ces services s'ajoutent aux services de groupe que l'assistant crée ensuite : les heures de
spécialité comptent deux fois dans le TRMD, et chaque classe reçoit des cours de spécialité en
classe entière à la génération.

**Cause 2 — doublons au relancement.** Chaque lancement crée de nouveaux services de groupe
(`Service.create`) sans retirer ceux du lancement précédent ; les groupes eux-mêmes sont réutilisés
(`find_or_create_group`).

**Reproduction** (jeu des tests de l'assistant : 2 classes de première, 2 spécialités à 4h,
4 élèves, seuil de 2 élèves par groupe) :

| | Services de classe | Services de groupe | Cours générés |
|---|---|---|---|
| Attendu | 0 | 4 | 16 |
| Après un lancement | **4** | 4 | 32 |
| Après un second lancement | 4 | **8** | **48** |

Les tests actuels ne le voient pas : ils ne comptent que les services de groupe. Le jeu de
démonstration du lycée n'est pas touché : ses spécialités sont semées en barrettes, sans
l'assistant.

### C8. Petites redondances

- « Liste des services » et « Services par classe » montrent les mêmes données (la liste sert
  surtout de cible au point à traiter « Services sans enseignant » du tableau de bord).
- « Seuils de spécialité » est un écran à part, utile seulement à l'assistant qui le suit.

### C9. La dotation se saisit discipline par discipline

> **Corrigé le 30 décembre 2026 — le besoin couvert par `TrmdBudget`.** La première analyse
> ci-dessous (C9 du 29 décembre) jugeait la dotation par discipline sans équivalent et à supprimer.
> C'était une erreur : elle correspond à une donnée officielle. Dans le système d'information de
> l'Éducation nationale, l'établissement **ventile** sa dotation par discipline dans l'application
> **TRM** (« Ventilation de la dotation », « Propositions de modifications de supports »), les
> services académiques la traitent, et la ventilation retenue devient une donnée **EPP** ; **STS-web**
> s'en sert à la rentrée pour le **« Contrôle des HSA – par discipline »** : *besoin en heures pour
> la discipline (ventilation, donnée EPP) − (heures poste + HSA support)*, écart non bloquant ; et
> pour le **« Contrôle avec la dotation globale »** : *écart TRMD = (heures poste + HSA support) −
> dotation*, qui doit être ≤ 0, **bloquant** pour la validation des HSA (support « Formation STS WEB
> 2025 (pour les CE) », `edt_analysis/STS et TSM-TRM/`). `TrmdBudget` (heures postes, HSA, postes
> par discipline et par établissement) est donc la **ventilation validée de la DHG**, telle que
> l'académie la connaît : une donnée d'un autre moment que le TRMD de préparation (février – mars,
> chez EDT comme ici), et la référence contre laquelle STS-web contrôlera les services remontés.
> EDT n'en a pas l'équivalent ; Skolastix, qui fait aussi la remontée STS-web, en a besoin pour
> anticiper ces contrôles. **Le défaut n'est pas l'objet mais son usage** : seules ses HSA sont lues,
> additionnées sur tous les établissements, et le TRMD ne la montre pas. Sa saisie **reste dans la
> fiche Discipline** (décidé le 30 décembre 2026). Voir la décision 6.

*Analyse initiale du 29 décembre (conservée pour mémoire, à lire avec la correction ci-dessus) :*

EDT demande la dotation **une fois pour l'établissement** (heures globales, HSA, IMP), dans
l'écran du TRMD, et compare au besoin total. Ici, `TrmdBudget` demande des heures postes, des HSA
et des postes **pour chaque discipline**, dans la fiche Discipline ; le tableau de bord additionne
ensuite les HSA allouées. C'est plus de saisie, pour une information que le chef d'établissement
reçoit globalement (la DHG), et qu'il ventile justement grâce au TRMD.

**Ce qui se saisit par discipline dans EDT n'est pas une dotation, ce sont des moyens.** Le TRMD
d'EDT a deux niveaux :
- **l'enveloppe** (encadré « Gestion de votre dotation », une fois pour l'établissement) : la DHG
  reçue (heures globales, dont HSA ; heures postes déduites) et les IMP ;
- **la ventilation** (une ligne par discipline) : le besoin B (calculé depuis les services), les
  moyens définitifs D (calculés : apports des enseignants titulaires, moins le service fait
  ailleurs, colonne CSD saisie), les **moyens provisoires R saisis** (heures de blocs de moyens
  provisoires, qui créent des enseignants provisoires), puis le bilan calculé : heures postes en
  trop (écart) ou heures manquantes, à couvrir en HSA (H).

L'encadré additionne la ventilation et la compare à l'enveloppe. Sur la capture de la fiche 389 :
dotation globale 836h dont 120h d'HSA, donc 716h de postes ; besoin 849h, dont 285h manquantes
(HSA) et 564h couvertes par des postes ; écarts : −13h au global, 152h de postes non employées,
−165h d'HSA. Le chef d'établissement ajoute alors des moyens provisoires dans les disciplines
déficitaires (les heures postes libres absorbent des HSA) et réduit le besoin (alignements,
services) jusqu'à équilibrer. Le `TrmdBudget` de Skolastix, une dotation **déjà ventilée** par
discipline, n'a pas d'équivalent dans EDT : c'est en quelque sorte le résultat du TRMD saisi
d'avance.

Vérifié le 29 décembre 2026 dans le guide (p. 245-246), la fiche 389 (texte et captures) et la fiche
6892 : par discipline, EDT ne fait saisir **aucune dotation**. Les seules saisies d'une ligne de
discipline sont les heures faites dans un autre établissement (CSD) et les moyens provisoires
(postes, heures) ; le besoin, les moyens définitifs, l'écart et les HSA sont calculés (la plaquette
parle de « contrôle des HSA par discipline »). La répartition par discipline en heures postes et
HSA que l'établissement transmet à l'autorité académique est le **résultat** de ce calcul, pas une
saisie. Seule réserve : aucune capture ne montre la partie gauche du tableau (besoins, moyens
définitifs) ; le texte en décrit toutes les colonnes, sans dotation.

**Qui décide quoi.** L'autorité académique notifie la DHG et affecte les enseignants (titulaires
par le mouvement, puis remplaçants et contractuels sur les blocs de moyens provisoires) ; le
chef d'établissement ne choisit ni les postes ni les personnes. Sa marge porte sur le **besoin**
(structure, options, dédoublements et groupes financés par la marge d'autonomie) et sur la
**couverture** de chaque discipline (HSA ou demande de moyens provisoires), dans l'enveloppe. La
répartition est votée en conseil d'administration, puis le TRMD remonte à l'autorité académique,
qui s'en sert pour créer ou supprimer des postes et pourvoir les blocs provisoires. Les moyens
définitifs D sont donc une donnée subie à court terme ; R et H sont des propositions.

À ne pas confondre (précisé le 30 décembre 2026) : **`TrmdBudget`** (`trmd_budgets`) est un
modèle **stocké**, saisi dans la fiche Discipline (bloc « Budgets TRMD ») et semé par le jeu de
démonstration (28 lignes) ; **`TrmdLine`** (`trmd_syntheses`) est le modèle **transitoire calculé**,
en lecture seule, qui forme les lignes du TRMD.

Usages exacts de `TrmdBudget` (recensés le 30 décembre 2026) : **affiché** seulement dans la fiche
Discipline (bloc « Budgets TRMD », relation `trmd_budgets` ajoutée par `timetable_preparation`,
colonne masquée dans la liste des disciplines ; aucune entrée de menu) ; **lu** seulement par
`TrmdLine.read`, qui additionne `allocated_hsa` par discipline **sur tous les établissements** pour
en tirer deux champs masqués du TRMD, `allocated_hsa_duration_minutes` et `hsa_over_budget` (HSA
nécessaires > HSA allouées, strictement ; sans budget, toute HSA dépasse) ; ces deux champs
nourrissent le point à traiter « Disciplines dont les HSA nécessaires dépassent la dotation » (le
compteur orange « 18 » sur l'entrée TRMD du menu dans la démonstration) et la ligne « HSA
nécessaires : … / … allouées » de l'anneau du tableau de bord. `allocated_hp`, `allocated_posts` et
`school_id` ne servent à aucun calcul. Semé par `init_demo.py` (2 h d'HSA par ligne).

État exact du modèle (vérifié le 29 décembre 2026) : ni l'établissement (`School`), ni les
réglages (`timetable_preparation/models/settings.py`) ne portent de DHG. La seule dotation est
`TrmdBudget` (établissement × discipline) : heures postes, HSA, postes (ETP) — **pas d'IMP** ;
seules ses HSA sont lues (voir l'inventaire ci-dessus). La colonne « IMP » du TRMD est un **besoin**, la somme des missions particulières des enseignants, sans
dotation en face.

### C10. Pas de service désactivé ni détaillé

Un service ne se supprime pas (il naît du MEF) et ne se désactive pas : un enseignement suivi au
CNED, ou un service de spécialité qu'on veut garder pour le chiffrage mais pas pour les cours, n'a
pas de place. Et un service de classe ne se découpe pas en sous-services de matières différentes
(le français d'une classe avec un groupe UPE2A, par exemple).

### C11. Le TRMD mélange les établissements de la base

Une base peut contenir plusieurs établissements (une cité scolaire : collège et lycée ; le jeu de
démonstration en est une). Or la DHG est notifiée **par établissement** (par UAI) : celle d'un
collège vient de la DSDEN, celle d'un lycée du rectorat, et chacun a son TRMD. Dans Skolastix, le
TRMD (`TrmdLine.read`) calcule **une ligne par discipline pour toute la base** : besoins,
enseignants et HSA allouées de tous les établissements sont additionnés, alors que classes, MEF,
enseignants (« Établissement principal ») et `TrmdBudget` portent tous leur établissement.

Côté EDT, une base gère jusqu'à trois établissements (fiche
[42-92](https://docs.index-education.com/docs_fr/fr-sp-42-92.php)), mais ni le guide ni la base de
connaissance ne disent comment le TRMD les sépare : les captures de la fiche 389 ne montrent
qu'un encadré de dotation et aucun choix d'établissement (seulement « Calcul » et « Choix du
niveau »). Non vérifié, donc.

### C12. Les liens entre parties de classe sont invisibles

Un **lien entre deux parties de classe** (`ClassPartLink`) dit qu'elles ne peuvent pas avoir cours
en même temps, parce qu'elles ont, ou peuvent avoir, des élèves en commun. Par précaution, une
partie créée est liée à chaque partie des **autres partitions** de sa classe
(`ClassPart._auto_generate_links`) ; le calcul de l'emploi du temps s'en sert (règle d'incompatibilité
transitive de `spec.md`). Un lien ne se modifie pas ; sa suppression est refusée si les deux
parties ont un élève en commun.

Mais **aucun écran ne les montre** : la ressource n'est déclarée dans aucun `ui.json` (le bloc
« Parties de classe » de la fiche Élève montre les parties de l'élève, pas ces liens). Dans la
démonstration, **628 liens**, tous créés automatiquement ; **465** sont justifiés par au moins un
élève commun, **163 ne le sont pas** (par exemple, en 6E3, ALL1 de la partition LV1 et EMUGT
d'une autre partition) : ils interdisent sans raison de placer deux cours en même temps, et
personne ne peut les voir ni les ôter.

Et l'inverse n'est pas protégé : si un lien était ôté, rien ne le recréerait quand un élève entre
dans les deux parties ; les deux cours pourraient alors tomber en même temps pour cet élève.

### C13. Bug : le placement à la main ignore les parties de classe (cours de groupe, liens) — *corrigé le 30 décembre 2026*

`Course.validate_placement_conflicts` (`timetable_base/models/course.py`), le contrôle de tout
placement ou déplacement d'un cours, ne refuse un chevauchement que sur l'enseignant, le personnel,
la salle, la classe et les élèves détachés. Il **ne regarde pas les liens entre parties de classe**
(`ClassPartLink`) : deux cours de parties liées — donc qui ont, ou peuvent avoir, des élèves en
commun — se placent à la main au même créneau. Vérifié le 30 décembre 2026 sur une copie de la base
de démonstration (6E2, ALLEMAND LV1 et HANDBALL, voir P10). La grille montre le conflit pendant le
glisser (carte de chaleur, contrainte « Conflit entre groupes d'élèves » du moteur) et le rapport de
qualité le compte, mais rien ne l'empêche : c'est contraire au principe d'intégrité (« un emploi du
temps ne peut jamais être enregistré avec un chevauchement strict sur une ressource »).

**Corrigé le 30 décembre 2026** (`Course._collect_class_part_conflicts`, appelé par
`_resource_conflicts` ; `class_part_ids` et `group_ids` ajoutés aux champs qui relancent le
contrôle ; règle dans `spec.md` BR-001, « Contrôle immédiat au placement à la main » ; tests
`timetable_base/tests/test_placement_class_parts.py` : classe entière et groupe dans les deux sens,
même groupe, même partie, parties liées refusés ; même partition, lien ôté, créneaux disjoints
acceptés ; déplacement et ajout d'un groupe à un cours placé contrôlés ; enfants alignés d'un même
cours composé acceptés ensemble, même sur des parties liées, mais un cours de la classe au même
moment refusé). La fenêtre de conflit
affiche la partie en cause (type `class_part`).

*Décision d'origine* : **à corriger dans le premier lot, ultra prioritaire**, avant le reste
de la proposition et indépendamment de l'écran des liens (P10). Le contrôle refuse le placement,
avec la fenêtre de conflit habituelle (cours gênants listés, proposition de les retirer), quand un
cours placé au même moment porte une partie liée à l'une des parties du cours déplacé — parties
prises directement ou au travers de ses groupes, comme le fait le moteur. À examiner dans le même
lot, puisque c'est la même fonction, **les cours de groupe en général**.

*Précisé le 30 décembre 2026.* Qu'un cours de groupe ne porte pas de classe est **normal** : il
vise un groupe (des parties de classe, d'une ou plusieurs classes), c'est tout l'usage des groupes,
comme dans EDT. Le défaut est dans le contrôle : côté élèves, il ne connaît que la ressource
« classe » (`Course.divisions`), qu'un cours de groupe n'a pas. Il ne voit donc pas qu'un cours de
groupe occupe les élèves de ses parties. Le moteur, lui, raisonne en **parties de classe** : un
cours de classe entière occupe toutes les parties de sa classe, un cours de groupe celles de son
groupe ; deux cours se gênent s'ils ont une partie en commun (« Conflit de partie de classe ») ou
deux parties liées (« Conflit entre groupes d'élèves »). Le contrôle à la main doit faire de même.

Vérifié sur une copie de la base de démonstration : **un cours de classe entière et un cours de
groupe qui contient une partie de cette classe sont acceptés au même créneau** (FRANCAIS 6E1 et
ALLEMAND LV1, groupe 6LV1ALL1, enseignants différents) — les germanistes de 6E1 auraient deux cours
à la fois. Deux cours d'un même groupe n'ont pas pu être testés dans la démonstration (ils y ont
toujours le même enseignant, que le contrôle voit) ; à la lecture du code, ils ne seraient pas
refusés non plus. Tests : un test par cas (classe entière et groupe, même groupe, même partie,
parties liées), et le même jeu que le moteur pour que placement à la main et calcul disent la même
chose.

### C14. Bug : la vue d'une classe ne montrait pas les cours de ses groupes — *corrigé le 30 décembre 2026*

Constaté le 30 décembre 2026 en vérifiant C13 dans le navigateur. Dans **Emploi du temps ›
Visualiseur**, filtré sur la seule **6E1**, le cours ALLEMAND LV1 du groupe 6LV1ALL1 (lundi 8 h)
**n'apparaît pas**, alors que ce groupe contient la partie ALL1 de la 6E1 ; il n'apparaît qu'en
ajoutant son enseignante au filtre. Cause, dans `TimetableGrid.vue::belongsTo` : un cours
appartient à la grille d'une classe seulement s'il porte cette classe **directement**
(`division_ids`) ; un cours de groupe n'en porte jamais (c'est normal, voir C13), il n'est donc
jamais montré dans la vue de ses classes. Le chef d'établissement qui regarde l'emploi du temps
d'une classe ne voit ni ses langues, ni ses options, ni ses spécialités, et peut croire un créneau
libre — d'autant que, depuis C13, le placement le refusera.

**Corrigé le 30 décembre 2026.** Règle dans `spec.md` (visualiseur, « Ce que montre une classe »).
Les classes atteintes par un cours sont ses classes directes et celles des parties de classe de ses
groupes et de ses parties : `timetable.ts::courseDivisionIds`, lu par la grille (`belongsTo`, filtre
des ressources, nombre de cours à placer d'une classe), et `reports/timetable.py::
_course_ids_reaching_divisions` pour l'impression « Emploi du temps (classe) ». Un cours de groupe
s'y montre sous le nom de son groupe ; la carte de chaleur n'est pas concernée (elle porte sur le
cours glissé, pas sur la classe affichée). Tests : `TimetableGrid.classView.test.ts` (vue de la 6E1
avec ses cours de groupe et de partie, sans ceux des groupes d'autres classes) et
`test_reports_timetable.py::TestDivisionShowsItsGroupCourses`. Vérifié dans le navigateur : la vue de
la seule 6E1 montre l'allemand et l'anglais de LV1 du lundi 8 h.

*Constat d'origine* — comme EDT, la vue d'une classe doit montrer **aussi les cours de ses groupes et de ses parties**
(un cours de groupe y est un cours « partiel » : seule une partie de la classe y assiste). À
réaliser dans le premier lot. Pistes à vérifier à la réalisation : un champ calculé du cours listant
les classes atteintes par ses groupes et ses parties (lu par `belongsTo` et par le chargement des
cours filtrés), la présentation d'un cours partiel dans la case (partie concernée), et la même
règle pour l'impression de l'emploi du temps d'une classe (`reports/timetable.py`) et pour la carte
de chaleur (écarté à la réalisation : elle porte sur le cours glissé). Test : vue 6E1 montrant le cours de 6LV1ALL1.

## 4. Propositions

### P1. Corriger le double comptage des spécialités (C7)

- La ligne de MEF créée pour une spécialité ne crée **aucun** service de classe. *(Variante d'origine
  écartée par la décision 4 : qu'elle porte un besoin prévisionnel que l'assistant remplacerait par
  les services de groupe.)*
- Un nouveau lancement **remplace** les services de groupe de la matière et du niveau, au lieu
  d'en ajouter.
- Un test compte **tous** les services et les cours générés.

**Avec la décision 4 (précisé le 30 décembre 2026)**, P1 n'est plus un correctif à part de
l'assistant actuel, qui disparaît : ses trois points deviennent des **exigences** de la nouvelle
action « ▶ Créer les groupes » (lot 4). La décision 4 ne règle pas le bug toute seule :
- *cause 1* : un service exige une ligne de MEF (`Service.mef_service_id`, obligatoire), et
  `MefService.create` crée d'office un service de classe entière pour chaque classe du MEF
  (`Service.generate_from_mef_service`). La nouvelle action devra donc créer la ligne de MEF d'une
  spécialité **sans** ces services de classe (ou réutiliser une ligne existante) — c'est le premier
  point de P1, à écrire et à tester ;
- *cause 2* : « relancer sur une ligne remplace ses groupes » (décision 4) doit remplacer aussi
  leurs **services**, sans en ajouter — le deuxième point de P1 ;
- le test qui compte tous les services et cours générés reste à écrire.

**Réalisé le 30 décembre 2026 (lot 4).** *Cause 1* : champ « Service par classe »
(`MefService.generates_class_services`) sur la ligne de MEF, mis à non par « Créer les groupes »,
qui passe aussi à 0 h les services de classe déjà créés (étapes 1 et 3). *Cause 2* : relancer
« Créer les groupes » supprime les services des groupes remplacés avant d'en créer (étape 3). *Test* :
après les deux temps, chaque heure de spécialité donne un cours de groupe et un seul
(`test_course_generation_counts_each_specialty_hour_once`, étape 4). L'ancien assistant n'a pas
disparu : il est devenu « Répartir les élèves dans les groupes », qui ne crée plus de service.

### P2. Les élèves dans Ressources

**Aujourd'hui.** La liste des élèves (`students_setting`, déclarée par `base_school` dans la
rubrique « Établissement ») est déplacée par `timetable_preparation` dans **Pré-rentrée ›
4. Élèves**. Les deux écrans qui la complètent sont ailleurs, chacun en entrée de premier niveau
de **Ressources** : « Projets d'accompagnement » (`accompaniment_projects_setting`, `base_school`)
et « Aménagements » (`student_course_adjustments_setting`, `timetable_base`, déplacé dans
Ressources après les projets).

**Proposition.** Une entrée **Élèves** dans **Ressources**, avec trois sous-entrées, sur le
modèle de « Matières › Liste / Contraintes 2 à 2 » et de « Cours › Liste / Contraintes » :

| Ressources › Élèves › | Écran | Module qui l'apporte |
|---|---|---|
| Liste | la liste et la fiche des élèves (actuel `students_setting`) | `base_school` |
| Projets d'accompagnement | actuel `accompaniment_projects_setting` | `base_school` |
| Aménagements | actuel `student_course_adjustments_setting` | `timetable_base` |

**Pourquoi.**
- L'élève est une ressource de toute l'année (emploi du temps de l'élève, détachements,
  aménagements, accompagnants, demi-pension), pas seulement un objet de la pré-rentrée. Il a sa
  place à côté des classes, des groupes, des enseignants et des personnels.
- Les trois écrans portent sur les mêmes élèves : une seule entrée au lieu de trois, dispersées
  dans deux rubriques.
- EDT fait de même : la liste des élèves est dans Emploi du temps › Élèves, et le module
  Prérentrée n'a que ses propres écrans de répartition (› Répartition des élèves).

**Effets.**
- **Pré-rentrée › 4. Élèves** ne garde que le travail de la campagne : Élèves à regrouper /
  séparer, ▶ Affecter les élèves aux classes, Seuils de spécialité, ▶ Générer les groupes de
  spécialité. Sa pastille ne change pas (l'étape « Élèves » du tableau de bord compte les classes
  qui ont des élèves). Les critères de répartition restent dans la fiche Élève (onglet
  « Scolarité »).
- **Modules.** `base_school` range directement « Élèves » (Liste, Projets d'accompagnement) dans
  Ressources, qu'il déclare déjà ; `timetable_preparation` ne déplace plus la liste ;
  `timetable_base` insère « Aménagements » comme sous-entrée d'« Élèves » au lieu de le déplacer
  dans Ressources. Avec `base_school` seul : Élèves › Liste et Projets d'accompagnement ; la
  rubrique « Établissement » ne garde que MEF.
- **Identifiants d'écran.** La liste devient une sous-entrée : son écran change d'identifiant (ou
  « Élèves » prend un nouvel identifiant de groupe et la liste garde `students_setting`). À
  reprendre : le point à traiter « Élèves sans classe » (`base_school/ui.json`,
  `"screen": "students_setting"`) et celui qui ouvre les projets d'accompagnement
  (`timetable_base/ui.json`).
- **Adresses.** Le chemin de l'URL suit le menu : les favoris pris sur les anciennes adresses ne
  mènent plus aux écrans. À mettre à jour : `frontend/e2e/mobile.spec.ts`
  (`/prerentree_root/prerentree_students/students_setting`), `frontend/e2e/detached-students.spec.ts`
  (`/ressources_root/accompaniment_projects_setting`), les scripts de captures du guide, le guide
  (`user_doc/chef_etablissement_doc.md` § 6.4) et `spec.md` (« Menu de la pré-rentrée »).

**Décidé le 29 décembre 2026 (décision 2) :** « Élèves » se place **après « Groupes »**, pour suivre
l'ordre classes → groupes → élèves. Ressources se lit alors : Classes · Groupes · **Élèves** ·
Enseignants · Pers. non enseignant · Salles · Matières · Matériels.

### P3. Garder les retouches locales (C2)

Une modification de ligne de MEF n'est recopiée que sur les services encore identiques au MEF
(champ par champ, ou service par service avec `is_synced_with_mef_service`). On supprime ainsi la
contrainte « finir le MEF d'abord ». **Change une règle voulue de `spec.md` § 4bis** : décision 1.

**Les trois options de la décision 1 :**

| | A. Recopie forcée (aujourd'hui) | B. Service par service | C. Champ par champ (comme EDT) |
|---|---|---|---|
| Règle | Toute modification de la ligne de MEF est recopiée sur tous ses services | Recopiée seulement sur les services encore **entièrement** identiques à la ligne de MEF ; un service retouché ne reçoit plus rien | Chaque champ modifié est recopié sur les services dont **ce champ** vaut encore l'ancienne valeur de la ligne de MEF |
| Exemple : la 3e D a pris « Lettres modernes » comme discipline de français ; on passe le français du MEF de 4h à 4h30 | La 3e D repasse en « Lettres classiques » et 4h30 | La 3e D reste en « Lettres modernes » **et à 4h** | La 3e D reste en « Lettres modernes » **et passe à 4h30** |
| Ordre de saisie | MEF d'abord, sinon retouches perdues | Libre, mais un service retouché « décroche » de son MEF | Libre |
| Effort | Aucun | Faible | Modéré |

Quelle que soit l'option, trois compléments :
- **ne recopier que les champs réellement modifiés** : corrige à lui seul la perte du découpage sur
  une modification sans rapport (C2) — même avec l'option A ;
- **une action « Réinitialiser depuis le MEF »** sur une sélection de services (B et C), pour retrouver
  volontairement les valeurs du MEF, et la colonne « Conforme au MEF » (`is_synced_with_mef_service`,
  déjà calculée) dans Services par classe ;
- **les alignements** restent cohérents : les services d'un même alignement doivent garder le même
  découpage, donc un champ de durée n'est recopié que sur **tout** l'alignement ou sur aucun de ses
  services (aucun si l'un d'eux a été retouché), et la fenêtre de la ligne de MEF dit combien de
  services ont été mis à jour et combien ont été laissés tels quels (retouchés).

**Recommandation : C.** C'est la règle d'EDT, la seule qui garde une retouche **et** propage le
reste ; B fige un service entier pour une seule retouche, ce qui reproduit le défaut inverse.

**Décidé le 29 décembre 2026 (décision 1) : option C**, avec ses trois compléments. À reporter dans
`spec.md` § 4bis (« Propagation forcée » remplacée par la recopie champ par champ) et § 4quinquies
(`is_synced_with_mef_service` affiché, action « Réinitialiser depuis le MEF ») à la réalisation.
Les fiches 6885 et 389 (captures comprises) confirment que c'est la règle d'EDT : ce qu'on retouche
dans une classe prévisionnelle reste en place quand on modifie le MEF.

### P4. Un menu par phase (C1, C4)

| Sous-groupe | Contenu | Période |
|---|---|---|
| 1. Besoins | MEF · Services par classe (avec l'alignement) · Contrôle des heures et du découpage · TRMD | Novembre – mars |
| 2. Élèves | À regrouper / séparer · ▶ Affecter aux classes · ▶ Groupes de spécialité (la liste des élèves est dans Ressources, P2) | Juin |
| 3. Équipes | ▶ Affecter les professeurs · Contrôle des équipes | Juillet |
| 4. Cours | ▶ Générer les cours | Juillet, avant ou après « 2. Élèves » sauf pour les spécialités |

L'alignement quitte les tableaux de contrôle pour l'écran de saisie des besoins. Le sous-groupe
« Contrôler » disparaît : chaque contrôle rejoint la phase qu'il vérifie.

**Mis à jour le 29 décembre 2026 avec les décisions prises** (figure
[p5-menu.png](proposition_pre_rentree/p5-menu.png) : aujourd'hui, B, B + P7) :

| Sous-groupe | B. Par phase, retenu (14 entrées, avec la décision 4) | B + P7, moins d'entrées (11) — écarté | Étape portée (pastille) |
|---|---|---|---|
| 1. Besoins (nov. – mars) | MEF · Services par classe · Tous les services (alignements) · Heures par discipline / MEF · Répartitions par discipline / division · Groupes de spécialité · TRMD et dotation | MEF · Services par classe · Tous les services (alignements) · Contrôle des besoins · TRMD et dotation | MEF |
| 2. Élèves (juin) | Élèves à regrouper / séparer · ▶ Affecter les élèves aux classes · ▶ Répartir les élèves dans les groupes | Élèves à regrouper / séparer · ▶ Affecter les élèves aux classes · ▶ Générer les groupes de spécialité (seuils dans l'assistant) | Élèves |
| 3. Équipes (juillet) | ▶ Affecter les professeurs · Heures par professeur / division · Professeurs par discipline / division | ▶ Affecter les professeurs · Contrôle des équipes | Services (services pourvus) |
| 4. Cours (juillet) | ▶ Générer les cours | ▶ Générer les cours | Cours |

**Ajusté le 30 décembre 2026 (forme de la décision 4, déjà reporté dans la colonne B)** : « 1. Besoins » gagne « Groupes de
spécialité » (avant « TRMD et dotation », qu'il alimente) ; « 2. Élèves » remplace « Seuils de
spécialité » et « ▶ Générer les groupes de spécialité » par « ▶ Répartir les élèves dans les
groupes ». Le menu retenu compte 14 entrées (figure 5, colonne B).

Précisions :
- **La liste des élèves** quitte la pré-rentrée pour Ressources › Élèves (décision 2) ; « 2. Élèves »
  ne garde que le travail de la campagne.
- **« Tous les services (alignements) »** est l'actuelle « Liste des services » : elle propose déjà
  « Aligner » et « Désaligner » dans son menu Actions (actions groupées du modèle `Service`), sur une
  sélection de services de plusieurs classes — c'est là que l'alignement se fait le plus
  naturellement. Elle reste aussi la cible du point à traiter « Services sans enseignant ».
- **« TRMD et dotation »** est l'écran des décisions 9 à 14 (panneaux imbriqués).
- **Pastilles** : « 1. Besoins » porte l'étape « MEF », « 3. Équipes » l'étape « Services »
  (services pourvus d'un enseignant). Pour que la frise du tableau de bord suive le même ordre, ses
  étapes passent de MEF → Services → Élèves → Cours à MEF → Élèves → Services → Cours (séquences des
  tuiles), et l'étape « Services » peut se renommer « Équipes ».
- **Ordre Élèves / Équipes** : les deux sont indépendants (comme chez EDT, juillet pour les deux) ;
  l'ordre retenu suit le calendrier le plus courant, élèves d'abord.
- **Effets de bord** : les adresses des écrans changent (le chemin suit le menu ; les liens du
  tableau de bord et de l'assistant suivent, ils désignent l'écran par son identifiant). À reprendre :
  le script de captures du guide (`capture-chef-etablissement.mjs` ouvre « Pré-rentrée › 3. Contrôler
  › TRMD »), le guide (`user_doc/chef_etablissement_doc.md` § 6) et `spec.md` (« Menu de la
  pré-rentrée »).

![Figure 5 — le menu : aujourd'hui, par phase (B, retenu, avec la décision 4), par phase avec P7 complet (écarté)](proposition_pre_rentree/p5-menu.png)

### P5. Ramener la saisie de la campagne dans la rubrique (C3)

*Proposition d'origine (29 décembre 2026) ; ce qui a été décidé depuis : la dotation se saisit dans
le panneau de dotation, le TRMD reste en consultation et les moyens provisoires se saisissent dans
Enseignants (décision 5 revue) ; la dotation par discipline ne change pas (décision 6) ; montage S2
en panneaux imbriqués (décisions 11 et 13).*

- Dotation et moyens provisoires **modifiables depuis le TRMD** (comme EDT), la fiche Discipline
  gardant la dotation en consultation ou en saisie.
- Un écran « Enseignants (pré-rentrée) » en liste modifiable, avec les colonnes de la campagne :
  disciplines, heures dues, ARE, statut, HSA maximum — ou au moins un lien vers les fiches.
- **Dotation globale de l'établissement** (C9), comme EDT : un panneau de dotation à côté du TRMD (heures
  globales, HSA, IMP ; heures postes déduites), comparé au besoin total. **Une DHG par
  établissement** de la base (C11) : le TRMD se lit établissement par établissement (choix de
  l'établissement en tête de l'écran, ou regroupement par établissement), et l'encadré montre la
  DHG de l'établissement choisi. La dotation par
  discipline devient facultative, ou disparaît (décision 6).

#### Le panneau « Gestion de la dotation » de l'écran « TRMD et dotation »

![Figure 1 — aujourd'hui : le TRMD, les budgets par discipline de la fiche Discipline, l'anneau du tableau de bord](proposition_pre_rentree/p1-aujourdhui.png)

Proposé le 29 décembre 2026, sur le modèle de la capture de la fiche 389 (étape 4, point 3).
L'écran TRMD passe en panneaux empilés (`layout: "HORIZONTAL"`, `architecture.md` § « Panneaux
empilés ») : la liste du TRMD en haut, une fiche en bas qui reprend la grille d'EDT, trois lignes
et quatre colonnes, soit **12 champs : 3 saisis, 9 calculés** (disposition revue depuis :
décisions 11 et 13, figure 2 bis — la fiche de dotation est en haut à droite, le TRMD en bas).

| | Global | Heures postes | HSA | IMP |
|---|---|---|---|---|
| **Dotation** | **saisi** | calculé : Global − HSA | **saisi** | **saisi** |
| **Besoins** | calculé : Σ besoins totaux du TRMD (B) | calculé : B − H | calculé : Σ HSA nécessaires du TRMD (H) | calculé : Σ IMP du TRMD |
| **Écart** | calculé : dotation − besoins | idem | idem | idem |

Les valeurs saisies sont **annuelles et propres à un établissement** : elles se rangent sur
l'établissement (`School`), ajoutées par `timetable_preparation` comme `timetable_base` y ajoute
ses limites de poids pédagogique (`SchoolTimetable`, `ModelExtension`). Avec une base par année
(voir `reflexion_annees_versions_edt_quotidien.md`), un champ de l'établissement suffit ; la copie
de la base pour l'année suivante emporte la DHG précédente, à mettre à jour.

**Où calculer les 9 autres.** Deux possibilités :
- **A. Champs calculés de l'établissement** (`@exposed`, comme les extensions de `Student` ou de
  `Teacher`). La fiche du bas est alors une simple fiche de l'établissement. Mais un champ calculé
  est **toujours** sérialisé à la lecture d'un enregistrement (`serialize_records` lit tous les
  `_extra_fields`) : chaque lecture d'un établissement, dans n'importe quel écran, recalculerait
  le TRMD entier.
- **B. Un modèle transitoire de synthèse**, une ligne par établissement (comme `TrmdLine`, une
  ligne par discipline), qui porte les 12 champs ; l'enregistrement de la fiche écrit les 3 champs
  saisis sur l'établissement. C'est le patron de la page **Paramètres › Réglages**
  (`system_settings_form` : une fiche unique dont l'enregistrement écrit ailleurs). Le calcul n'a
  lieu que sur l'écran TRMD et le tableau de bord. **Retenu le 29 décembre 2026 (décision 9).**

**Plusieurs établissements dans la base (C11).** Les besoins de l'encadré doivent être ceux de
l'établissement affiché : le TRMD doit d'abord se calculer établissement par établissement
(`TrmdLine.school_id`). Pour l'écran, **aucun composant nouveau n'est nécessaire** : le « choix de
l'établissement en tête de l'écran » de la première maquette n'existe pas dans les listes
génériques, mais trois montages standard couvrent le besoin (`architecture.md` § 15.E, panneaux
maître/détail et liste annexe ; § Z, regroupement ; sur-en-têtes `columnGroups` ; panneaux
empilés) :

| Montage | Haut de l'écran | Bas de l'écran | Avec un seul établissement | Avec plusieurs |
|---|---|---|---|---|
| **S1. Regroupement + liste annexe** (recommandé d'abord ; S2 retenu, décision 11) | TRMD **regroupé par établissement** (`groupBy: ["school_id"]`, déplié), sous-totaux par établissement | **Liste annexe** des `TrmdDotation` (`role: "detail"` sans filtre) : une ligne par établissement, 12 colonnes sous trois sur-en-têtes (Dotation, Besoins, Écart), les 3 cellules saisies modifiables dans la ligne (`editableInline`) | Un groupe, une ligne : rien à cliquer | Tout est visible d'un coup |
| S2. Maître / détail / fiche | Liste maître des `TrmdDotation` (une ligne par établissement) | TRMD en détail filtré sur l'établissement (`filterFromMasterField`), puis fiche de la dotation choisie (3 groupes de 4 champs, la grille d'EDT) | Il faut cliquer la ligne : une liste maître ne sélectionne pas d'elle-même sa première ligne | Un établissement à la fois, trois panneaux |
| S3. Filtre | TRMD avec un filtre « Établissement » | Fiche unique de la dotation | Le filtre est inutile | La fiche ne suit pas le filtre : ne convient pas |

S1 n'utilise que des mécanismes livrés, ne demande aucun clic, et montre la dotation d'une cité
scolaire entière ; il perd seulement la disposition exacte d'EDT (lignes Dotation / Besoins / Écart),
remplacée par trois sur-en-têtes de colonnes. S2 garde la grille d'EDT au prix d'un clic.

![Figure 2 — première disposition du montage S2, en trois bandes empilées (non retenue)](proposition_pre_rentree/p2-demain.png)

**Décidé le 29 décembre 2026 (décision 11) : le montage S2** — trois panneaux : la liste des
établissements, le TRMD de l'établissement choisi, la fiche de sa dotation ; changer
d'établissement dans la liste recharge les deux autres panneaux. **Leur disposition a été revue
ensuite (décision 13) : panneaux imbriqués** (liste des établissements et fiche de dotation côte à
côte en haut, TRMD en bas, figure 2 bis), et non les trois bandes empilées d'abord dessinées
(figure 2). Montage :

| Panneau | Composant | Ressource | Lien |
|---|---|---|---|
| Établissements (haut gauche) | `GenericList` (liste principale) | `trmd_dotations` | — |
| Dotation (haut droite) | `GenericForm` | `trmd_dotations` | l'enregistrement choisi dans la liste (fonctionnement liste + fiche) |
| TRMD (bas) | `GenericList`, `role: "detail"` | `trmd_syntheses` | `filterFromMasterField: "school_id"`, `filterByField: "school_id"` |

Point à vérifier à la réalisation : aucun écran n'associe encore liste principale, liste de
détail et fiche (chaque paire existe et marche).

**Sélection d'office de l'unique ligne — décidé le 29 décembre 2026 (décision 12), par un
mécanisme entièrement générique**, valable pour tout écran et pas seulement pour le TRMD. Règle :

- **Quand** : une liste principale qui **pilote d'autres panneaux** (une liste de détail filtrée,
  ou une fiche) affiche **exactement une ligne** et **rien n'est sélectionné** → cette ligne est
  sélectionnée d'office, et les panneaux qu'elle pilote se chargent comme après un clic.
- **Moments** : à l'ouverture de l'écran et à chaque rechargement de la liste (après un filtre, une
  recherche, une suppression qui ne laisse qu'une ligne). Jamais quand l'utilisateur vient de
  **désélectionner** lui-même (son geste prime, jusqu'au prochain rechargement), ni pendant un
  ajout en cours dans la ligne.
- **Où** : dans `App.vue`, à côté de la règle voisine déjà en place pour la « feuille formulaire
  singleton » (une fiche sans liste charge d'office son unique enregistrement) — la nouvelle règle
  en est le prolongement pour une liste. Aucune clé à poser dans `ui.json` : le comportement
  découle de la forme de l'écran (liste principale + détail ou fiche). Une clé de refus
  (`listConfig.autoSelectSingle: false`) reste possible pour un écran où ce serait gênant, sans
  usage connu aujourd'hui.
- **Portée** : 22 écrans liste + fiche et 2 écrans liste + détail (Services par classe, Sites)
  en profitent dès qu'ils n'ont qu'une ligne (un seul établissement, une seule classe filtrée…).
  Exemple hors pré-rentrée : Paramètres › Établissements, avec un seul établissement, ouvre
  directement sa fiche.
- **Téléphone** (panneaux affichés un à la fois, `usePanelFocus.ts`) : la sélection d'office **ne
  change pas de panneau** ; l'utilisateur reste sur la liste et touche la ligne pour voir la suite,
  comme aujourd'hui.
- **À documenter** dans `architecture.md` (§ 15.E, panneaux maître/détail) et à couvrir par un test
  du frontend, à la réalisation. Le texte d'attente de la
fiche (« Veuillez choisir un élément dans la liste de gauche ») se règle par `placeholderText`
(« … dans la liste du haut »).

**Variante proposée le 29 décembre 2026 : panneaux imbriqués** (figure
[p2b-demain-imbrique.png](proposition_pre_rentree/p2b-demain-imbrique.png)). En haut, une rangée
de deux panneaux côte à côte : à gauche la liste des établissements (une seule colonne, le nom), à
droite la fiche des 12 champs de la dotation ; en bas, le TRMD de l'établissement choisi. On
retrouve la disposition habituelle liste + fiche, et la fiche comme le TRMD gagnent en hauteur ;
la liste de gauche est en revanche presque vide (un à trois établissements).

**Elle n'est pas possible aujourd'hui.** Un écran a une seule disposition (`layout`, côte à côte ou
empilée) pour une liste plate de panneaux (`SplitPanel.vue`), et `App.vue` cherche ses panneaux
dans cette liste plate (21 endroits : liste principale, détail, fiche). Il faudrait une évolution
**générique** du cadre d'écrans :
- **Déclaration** : un panneau peut être un **conteneur**, qui porte sa propre disposition et ses
  propres panneaux, sans composant :
  `{"id": "trmd_top", "layout": "VERTICAL", "height": "34%", "panels": [ {…liste…}, {…fiche…} ]}`
  dans un écran `layout: "HORIZONTAL"`.
- **Rendu** : `SplitPanel.vue` se rend lui-même pour un conteneur (récursion), avec sa poignée de
  redimensionnement dans le bon sens.
- **Logique** : `App.vue` lit ses panneaux à travers une fonction qui **aplatit** l'arbre ; les
  rôles (liste principale, détail, fiche) ne dépendent pas de la position, donc la mécanique
  liste / détail / fiche et la sélection d'office (décision 12) restent inchangées.
- **Téléphone** : l'arbre aplati donne l'ordre d'affichage un panneau à la fois (liste, fiche,
  TRMD).
- **Coût** : modéré (un composant récursif, une fonction d'aplatissement, des tests du frontend, la
  section « Panneaux empilés » d'`architecture.md`). Réutilisable par tout écran qui voudrait une
  liste + fiche au-dessus d'un tableau.

**Décidé le 29 décembre 2026 (décision 13) : la disposition à panneaux imbriqués** (figure 2 bis)
remplace les trois bandes empilées de la figure 2, gardée pour mémoire. Le montage S2 (décision 11)
reste le même — liste des établissements, fiche de la dotation, TRMD en détail — seule la
disposition change. L'imbrication de panneaux est donc à réaliser d'abord, comme évolution
générique du cadre d'écrans, documentée dans `architecture.md` (§ 15, puce « Panneaux empilés ») et
couverte par des tests du frontend.

![Figure 2 bis — retenue (décision 13) : établissements et dotation côte à côte en haut, TRMD en bas](proposition_pre_rentree/p2b-demain-imbrique.png)

**Saisir les moyens provisoires dans le TRMD : réexamen du 30 décembre 2026.** La décision 5
prévoyait de rendre la colonne « Provisoires (R) » du TRMD modifiable. À l'examen, c'est une
mauvaise idée :
- **R est un total.** C'est la somme des heures des enseignants « provisoires » de la discipline
  (`TrmdLine.temp_*`, calculé depuis `Teacher.is_temporary_support` et les lignes d'heures par
  discipline). Le modifier oblige à décider à quels enregistrements réels l'écriture s'applique :
  aucun enseignant provisoire (en créer un : quel nom, quel code — obligatoire et unique —, quel
  établissement ?), un seul (changer ses heures), plusieurs (lequel ? répartir ?), une valeur à 0
  (supprimer ?). C'est le « réajustement » d'une cellule agrégée qu'`architecture.md` § 15.L a
  déjà écarté pour le tableau croisé (« ne jamais éditer une cellule agrégée directement ») : du
  code propre à ce modèle, l'inverse du moteur générique.
- **Le TRMD est un modèle transitoire** : y écrire demande une surcharge d'écriture propre
  (comme `SystemSettingsForm.update`), qui doit en plus revérifier les droits d'écriture sur les
  enseignants — un chemin de plus à sécuriser.
- **Des enseignants créés sans qu'on les voie.** Un enseignant provisoire n'est pas qu'un chiffre :
  il apparaît dans la liste des enseignants, l'affectation automatique des professeurs, le calcul
  de l'emploi du temps, les compteurs de sous-service, la remontée STS-web. Le créer d'un chiffre
  saisi dans un tableau cache tout cela ; le créer dans l'écran Enseignants le montre.
- **Un enseignant provisoire sur plusieurs disciplines** (fréquent pour un bloc de moyens
  provisoires) n'a pas de sens « ligne par ligne » : modifier R en mathématiques change aussi son
  service total, donc ses heures supplémentaires.

**Recommandation : le TRMD entièrement en consultation, avec des liens génériques vers les écrans
de saisie** (proposé par l'utilisateur) :
- **Créer ou modifier un moyen provisoire** se fait dans Ressources › Enseignants : un enseignant
  marqué « provisoire » (`is_temporary_support`, déjà dans sa fiche), avec ses heures par
  discipline. C'est d'ailleurs ce que fait EDT : la saisie de moyens provisoires y **crée** des
  professeurs « provisoires », qu'on retrouve et complète dans la liste des professeurs.
- **Les liens existent presque** : le cadre sait déjà ouvrir un écran sur une liste filtrée ou sur
  des enregistrements précis (`screenUrl(screen, {domain, ids})` et `navigate`,
  `frontend/src/services/screens.ts`), ce que font les points à traiter du tableau de bord et
  l'ouverture d'une fiche depuis un champ de relation. Deux usages génériques à ajouter :
  1. **Dans la fenêtre « N éléments »** (`GenericListModal`, ouverte par les boutons 🔍 du TRMD) :
     un bouton « Ouvrir dans l'écran » (l'écran qui affiche cette ressource,
     `screenForResource`), sur les enregistrements listés, et l'ouverture d'une ligne dans sa
     fiche. Valable pour toutes ces fenêtres, partout. Depuis « Moyens provisoires » d'une
     discipline : l'écran Enseignants sur ces enseignants.
  2. **Un lien par ligne vers un écran filtré** (`listConfig`, lien dont le filtre reprend des
     champs de la ligne, par exemple `[["discipline_line_ids.discipline_id", "=", "$discipline_id"]]`)
     : « Enseignants de la discipline », « Services de la discipline » (vers « Tous les
     services »). À spécifier ; à défaut, le seul point 1 suffit.
- **Le retour sur le TRMD le recharge** (changement d'écran) : plus besoin que le TRMD signale ses
  modifications à la fiche de dotation. Seul reste le sens fiche de dotation → TRMD, qui marche
  déjà.

**Décidé le 30 décembre 2026 (décision 5, après réexamen) : moyens provisoires saisis dans Ressources › Enseignants, liens génériques depuis le TRMD ; le TRMD est entièrement en consultation.**
Maquette : figure [p8-liens-trmd.png](proposition_pre_rentree/p8-liens-trmd.png).

![Figure 8 — de la loupe du TRMD à l'écran Enseignants (décision 5 revue)](proposition_pre_rentree/p8-liens-trmd.png)

**Défaut existant relevé en la préparant** (30 décembre 2026) : les fenêtres loupe du TRMD
(« Besoins », « Moyens définitifs », « Moyens provisoires ») n'ont pas de colonnes déclarées et
affichent **tous** les champs de la ressource — 87 pour un enseignant. La colonne « Cours », qui
liste tous ses cours, fait monter chaque ligne à plus de 330 pixels : sur 11 enseignants, on n'en
voit qu'un. Correction ciblée : déclarer les colonnes de ces trois champs dans
`timetable_preparation/ui.json` (nom, prénom, statut, heures dans la discipline, service total
pour les enseignants ; service, découpage, heures pour les besoins).

**« Ouvrir la fiche » sur chaque ligne d'une loupe : un mécanisme générique** (conçu le 30 décembre
2026). Deux mécanismes existent déjà ; il suffit de les réunir :
- **Les actions par ligne** (`listConfig.rowActions`, `architecture.md` § « Actions par ligne des
  listes », type `RowAction` validé par `core/modules/ui_schema.py`) : un bouton par ligne, visible
  selon un `domain`, qui appelle une **méthode du serveur** (`method`, obligatoire aujourd'hui).
  Premier usage : « Affecter » sur les cours sans accompagnant.
- **L'ouverture d'un enregistrement** des widgets de relation (`useRelationAutocomplete.ts::openRecord`,
  option `openTarget`) : en fenêtre (`new`, `AppHost.openRecordForm`) ou sur l'écran de la ressource
  (`current`, `screenForResource` + `navigate`), comme le `target` des actions d'Odoo.

Évolution : une action par ligne peut **ouvrir l'enregistrement de la ligne** au lieu d'appeler une
méthode — `{"id": "open", "label": "Ouvrir la fiche", "open": "current"}` (`open` : `new` ou
`current`, exclusif de `method`, l'un des deux obligatoire, contrôlé par le schéma). Le clic
réutilise `openRecord` ; rien n'est propre aux enseignants ni au TRMD : toute liste (écran, liste
intégrée, fenêtre de liste) peut déclarer cette action. Pour les loupes, les `rowActions` se
déclarent avec leurs colonnes dans les `widgetParams` du champ (`listConfigFromColumns` les
transmet à la fenêtre).

Dans les loupes du TRMD, la cible est **`current`** (l'écran Enseignants) : le retour sur le TRMD
le recharge. Une fiche en fenêtre (`new`) laisserait le TRMD périmé après enregistrement (voir
« Rafraîchissement entre les panneaux »).

Le bouton de pied « Ouvrir dans l'écran Enseignants » (tous les enregistrements de la fenêtre,
figure 8) est retenu (décision 5 revue) ; il se conçoit dans le lot 6, avec l'ouverture renvoyée
par une méthode décrite ci-dessous. « Ouvrir la fiche » sur chaque ligne en est le premier pas.

**Comment fait Odoo** (sources d'Odoo 18, `/home/ubuntu/odoo18`, vérifiées le 30 décembre 2026) :
- **Clic sur une ligne** : dans une liste principale, il ouvre la fiche à la place de la liste ; dans
  une liste liée non modifiable (`x2many`), il ouvre la fiche **en fenêtre**.
- **`open_form_view="True"`** sur une liste liée modifiable (`list_arch_parser.js`,
  `x2many_field.js::switchToForm`) : un bouton par ligne qui enregistre la fiche parente puis ouvre
  la fiche complète de la ligne **à la place de l'écran** (`ir.actions.act_window`, `res_id`), avec
  un fil d'Ariane pour revenir. Déclaratif, sans code serveur — c'est l'équivalent de l'option
  `open` proposée ci-dessus, qui y ajoute le choix de la cible (`new` / `current`).
- **Bouton `type="object"`** dans une ligne : il appelle une méthode Python qui **renvoie une
  action** (`ir.actions.act_window` : modèle, `res_id` ou `domain`, vues, `target` `current` ou
  `new`) que le client exécute — par exemple `stock.move.action_open_reference`, qui ouvre le
  bon de transfert de la ligne. Ouvrir *un autre* enregistrement, ou une liste filtrée calculée
  par le serveur, passe par là.
- **Boutons intelligents** (`oe_stat_button`, par exemple « Factures » d'un partenaire,
  `account/views/partner_view.xml`) : un compteur dans la fiche, qui ouvre **directement** la liste
  filtrée à la place de l'écran, sans fenêtre intermédiaire ; le fil d'Ariane ramène à la fiche,
  rechargée.

**Ce qu'on en retient :**
- l'option déclarative `open` (comme `open_form_view`, avec la cible) couvre « ouvrir la fiche de
  cette ligne », sans code serveur ;
- **en plus, à la façon d'Odoo**, une méthode appelée par une action (par ligne ou groupée) peut
  **renvoyer une ouverture** — `{"open": {"resource", "ids" ou "domain", "target"}}`, à côté du
  `{"mutated": [...]}` déjà accepté —, que le client exécute avec le même code. C'est la voie
  générique pour « les enseignants de cette discipline » ou « les services de cette discipline » :
  elle **remplace le lien à filtre écrit dans `ui.json`** envisagé plus haut (point 2), le filtre
  étant calculé par le serveur ;
- **la loupe est gardée** (décidé le 30 décembre 2026). Précision : dans le TRMD, c'est le widget
  `relation_browser` des champs « Besoins », « Moyens définitifs », « Moyens provisoires »
  (`TrmdLine._field_info`), le même que dans la fiche Enseignant (« Incompatibilités ») ; dans les
  tableaux croisés, le crayon d'une cellule « liste » ouvre **la même fenêtre** (`GenericListModal`).
  Son équivalent chez Odoo n'est pas le bouton intelligent mais le **clic sur une cellule du tableau
  croisé** (`pivot_renderer.js::openView`), qui ouvre directement la liste des enregistrements de la
  cellule à la place de l'écran, sans fenêtre de coup d'œil. Une évolution de `GenericListModal`
  (« Ouvrir la fiche » par ligne, « Ouvrir dans l'écran ») profite donc aux loupes **et** aux
  crayons des tableaux croisés ;
- le retour : Odoo recharge la vue précédente par son fil d'Ariane ; Skolastix la recharge au
  changement d'écran et au retour arrière du navigateur — même effet pour le TRMD.

À faire, dans l'ordre du cycle d'une évolution : `architecture.md` (§ « Actions par ligne »),
schéma `RowAction` (`open`, règle d'exclusion), `useListActions.ts::onRowAction`,
`listConfigFromColumns`, colonnes et action des trois loupes dans `timetable_preparation/ui.json`,
tests (schéma, `GenericList.rowActions.test.ts`).

**Rafraîchissement entre les panneaux** (examiné le 29 décembre 2026). Mécanisme actuel
(`App.vue`, `refreshActiveGenericPanelIfMatches`) : toute modification émet l'événement
`resource:mutated` avec le nom de la ressource modifiée ; l'écran recharge la liste principale **et
la fiche** si c'est leur ressource, sinon seulement la liste de détail si c'est la sienne.
- **Fiche de dotation (haut droite) → TRMD (bas)** : oui, d'office. Enregistrer la fiche émet
  `trmd_dotations`, la ressource de la liste principale : liste, fiche et TRMD se rechargent.
- **TRMD (bas) → fiche de dotation (haut droite)** : **non, pas aujourd'hui.** Une modification dans
  le TRMD émet `trmd_syntheses` : seul le TRMD se recharge, la fiche garde des besoins et des écarts
  périmés. Le cas se présente si les moyens provisoires deviennent modifiables dans le TRMD
  (décision 5), ou si l'on peut modifier depuis le TRMD ce qui change les besoins et les moyens
  (décision 14) ; aujourd'hui ce qui les change (services, enseignants) se modifie sur d'autres
  écrans, rechargés au retour sur celui-ci.
- **Vérifié dans l'application le 29 décembre 2026** : les boutons « N éléments 🔍 » du TRMD
  (besoins, moyens définitifs, moyens provisoires) ouvrent des listes **en consultation seule**
  (« Consulter : 66 éléments ») ; leurs champs sont désactivés, un clic sur une ligne ne fait que la
  sélectionner, et leur menu « Actions » ne propose que l'export. Depuis le TRMD, on ne peut donc
  rien modifier qui change le TRMD ou la dotation.
- **Ce que fait EDT dans son TRMD** (guide p. 245-246, fiches 389 et 6892) : presque tout est en
  consultation. Un double-clic sur un apport **affiche** les professeurs concernés, sans les
  modifier. On ne saisit dans le TRMD que deux choses : les heures faites dans un autre
  établissement (colonne CSD › Données) et les **moyens provisoires** (colonne Heures), dont la
  saisie **crée** des professeurs « provisoires », retrouvés ensuite dans Prérentrée › Professeurs ›
  Liste. Pour changer les besoins ou les enseignants, on va dans leurs affichages : MEF › Services,
  Classes prévisionnelles › Services, Prévision par matière (alignements, nombre de groupes),
  Professeurs › Liste ; la pondération se règle par un clic droit sur les services. EDT, logiciel
  de bureau, met à jour tous ses affichages en direct : la question du rechargement ne s'y pose pas.
- **Mieux encore, des dépendances déclarées par le modèle** : le TRMD et la synthèse de dotation
  sont **calculés** à partir de nombreuses ressources (services, répartitions, enseignants et leurs
  lignes d'heures, établissement). Plutôt que chaque panneau liste ce qu'il invalide, le modèle
  calculé déclare ce dont il dépend (par exemple `TrmdLine._depends_on = ["services",
  "service_repartitions", "teachers", …]`, publié avec ses métadonnées) ; à chaque
  `resource:mutated`, l'écran recharge tout panneau dont la ressource dépend de celle qui vient de
  changer. Une modification faite n'importe où sur l'écran — y compris dans une fenêtre ouverte
  depuis le TRMD (décision 14) — met alors à jour le TRMD **et** la dotation, sans rien déclarer
  écran par écran. La clé `invalidates` reste utile pour les cas que le modèle ne peut pas prévoir.
- **Retenu avec la décision 14** : le TRMD restant en consultation sauf les moyens provisoires, la
  correction minimale ci-dessous suffit ; les dépendances déclarées par le modèle restent une piste
  pour plus tard, si d'autres saisies arrivent dans le TRMD. *La décision 5 revue retenant la
  saisie dans Enseignants, le TRMD n'a plus aucune saisie : cette correction devient inutile pour
  lui.*
- **Correction générique minimale** : la clé `invalidates`, qui existe déjà pour la fiche unique
  (`SingleRecordForm` : après enregistrement, les ressources listées reçoivent aussi
  `resource:mutated`), devient valable pour **tout panneau** — liste principale, liste de détail,
  fiche. Le TRMD déclare `"invalidates": ["trmd_dotations"]` : une modification dans le TRMD
  recharge alors la liste des établissements et la fiche de dotation.
- **Sans perdre une saisie en cours** : aujourd'hui, ce rechargement remplace la fiche entière par
  la copie fraîche. Si la fiche porte des modifications non enregistrées (garde
  `useUnsavedChanges`), seuls ses champs **en lecture seule** (les 9 calculés) doivent être
  rafraîchis ; les champs saisis gardent la valeur en cours. Règle générique elle aussi, pour toute
  fiche rechargée sous les yeux de l'utilisateur.

**Variante écartée : un sélecteur d'établissement global**, sous le sélecteur de base, à la façon
du sélecteur de sociétés d'Odoo (examiné le 29 décembre 2026, à la demande de l'utilisateur).
L'idée : choisir une fois l'établissement courant, et que tous les écrans s'y restreignent.
Raisons de l'écarter :
- **Le travail d'une cité scolaire est commun.** Un seul emploi du temps est calculé pour les deux
  établissements (enseignants partagés, salles communes, temps de trajet) : visualiseur, calcul,
  cours, salles, enseignants n'ont pas à être filtrés par établissement, et un enseignant
  rattaché au collège (« Établissement principal ») mais qui enseigne au lycée disparaîtrait de la
  vue du lycée. Seuls quelques écrans sont propres à un établissement : le TRMD et la DHG, la
  remontée STS-web (une par UAI, déjà choisie dans son assistant), éventuellement les MEF.
- **Le coût est celui d'un chantier transverse.** Il faudrait un contexte d'établissement dans la
  session, injecté dans toute lecture (comme les règles multi-société d'Odoo), dans les valeurs
  par défaut des créations, dans les listes de choix, le tableau de bord, les exports, l'assistant
  IA — et les tests qui vont avec. Chez Odoo, le multi-société est réputé pour ses incohérences
  (enregistrements « invisibles », erreurs de cohérence entre sociétés).
- **Deux sélecteurs empilés se confondent.** La carte en tête du menu désigne déjà une base, nommée
  comme un établissement (« Collège Claude B… 2026-2027 ») ; et la réflexion
  `reflexion_annees_versions_edt_quotidien.md` envisage une base par gestionnaire et par année.
  Ajouter « établissement » sous « base » brouille ce que chacun désigne.
- **EDT ne le fait pas non plus** : une base gère jusqu'à trois établissements, distingués par une
  colonne « Établissement » dans les listes, et le choix se fait là où il compte (l'export STS-web).

À reconsidérer seulement si de nombreux écrans deviennent propres à un établissement.

**Points encore à trancher** :
- ~~unité des IMP~~ : **décidé le 29 décembre 2026 (décision 10), en heures.** EDT les compte en
  nombre (« 55,00 », sans « h ») ; Skolastix garde une durée, comme la colonne IMP du TRMD (la
  somme des missions particulières des enseignants), pour la dotation, le besoin et l'écart ;
- ~~la dotation par discipline~~ : **décidé le 30 décembre 2026 (décision 6) : rien ne change pour
  l'instant** ; ce qui suit est l'analyse d'origine, gardée pour mémoire.
  **La dotation par discipline** (`TrmdBudget`) — *réexaminé le 30 décembre (voir C9, correction) :
  c'est la ventilation validée de la DHG (TRM, EPP), contrôlée par STS-web ; analyse d'origine, ses
  options sont remplacées par la décision 6 (rien ne change, ventilation affichée plus tard)* —
  supprimée ou gardée facultative, le tableau de bord (anneau, « HSA nécessaires / allouées », point à traiter des HSA) lirait
  alors la HSA de l'encadré. **Si l'on garde les deux, ils peuvent se contredire** (la somme des
  HSA par discipline différente des HSA de la DHG). Trois façons de l'éviter :
  1. **Supprimer la dotation par discipline** (recommandé). Il n'y a plus qu'une source. Ce qui se
     lit par discipline est la ventilation du TRMD : besoin, moyens définitifs et provisoires, HSA
     nécessaires, tous calculés ou saisis comme moyens, jamais comme dotation. Le seul
     « désaccord » restant est l'écart de l'encadré entre la DHG et la somme des besoins : c'est
     l'information que le chef d'établissement doit résorber, pas une incohérence de données. Le
     point à traiter « Disciplines dont les HSA nécessaires dépassent la dotation » devient
     « HSA nécessaires au-delà de la DHG », par établissement.
  2. **Garder la dotation par discipline comme ventilation facultative, la DHG faisant foi.**
     L'encadré ajoute une ligne « Reste à ventiler » (DHG − somme des dotations par discipline) ;
     une somme qui dépasse la DHG est un point à traiter ; le tableau de bord ne lit que la DHG.
     Deux saisies à tenir à jour, et une ventilation qui fait double emploi avec celle du TRMD.
  3. **Garder la dotation par discipline seule et calculer la DHG comme sa somme** (l'état actuel,
     plus un total). Pas d'incohérence possible, mais la DHG, reçue globalement, n'est plus saisie
     telle quelle, et il faut l'avoir ventilée avant de pouvoir s'en servir — le contraire d'EDT.

  État actuel utile au choix : seules les HSA par discipline sont lues (heures postes et postes
  alloués ne le sont nulle part, C9), et le jeu de démonstration sème une ligne `TrmdBudget` par
  discipline (`init_demo.py`).
- **la disposition** : la grille 3 × 4 d'EDT, avec ses titres de lignes et de colonnes, n'existe
  pas dans `GenericForm` ; trois groupes titrés (Dotation, Besoins, Écart) de quatre champs chacun
  en donnent une version proche sans nouveau mécanisme. Les figures 2 et 2 bis dessinent la grille
  d'EDT ; le choix se fait au lot 6 (section 8), trois groupes titrés par défaut.

**DHG et ventilation : deux données, pas deux sources** (examiné le 30 décembre 2026, avec la
décision 6). L'encadré porte la **DHG** de l'établissement (heures globales, dont HSA, et IMP) ;
`TrmdBudget` porte sa **ventilation** par discipline (heures postes, HSA, postes). Ce ne sont pas deux
saisies d'une même valeur, mais une enveloppe et sa répartition, saisies à deux moments : la DHG est
notifiée en premier (janvier – février) et sert dès la préparation ; la ventilation se construit
ensuite dans TRM et devient la référence validée (EPP). STS-web les tient aussi pour deux données et
les **compare** : « écart TRMD = (heures poste + HSA support) − dotation », qui doit rester ≤ 0. Ce
qu'il faut, c'est rendre leur accord visible :
- **une ligne « Ventilé »** dans l'encadré, sous « Dotation » : Σ `TrmdBudget` de l'établissement
  (heures postes + HSA en « Global », HSA en « HSA » ; pas d'IMP, non ventilées par discipline), et
  **« Reste à ventiler »** = dotation − ventilé, colonne par colonne ;
- **un point à traiter** quand la ventilation dépasse la DHG (« Ventilation au-delà de la DHG »,
  l'écart TRMD bloquant de STS-web), un autre, à vérifier, quand il reste des heures à ventiler ;
- **aucun recalcul de l'une par l'autre** : la DHG n'est pas la somme de la ventilation (elle
  existe avant), et la ventilation n'est pas déduite de la DHG (c'est un choix par discipline).
Cette ligne arrive avec la cible de la décision 6 ; tant que rien ne change, l'écart n'est pas
affiché.

**Maquettes** ([proposition_pre_rentree/](proposition_pre_rentree/) : `maquettes.html` et les
images `p1` à `p10`, numérotées dans l'ordre où elles ont été faites, qu'on recapture avec `node specs/archive/proposition_pre_rentree/capture.mjs` ; les
« aujourd'hui » sont des captures de l'écran réel, base de démonstration, 1280 × 800 ; « demain »
est dessiné à la même échelle avec des valeurs illustratives ; le texte prime sur le dessin) :

| Image | Figure | Contenu |
|---|---|---|
| [p1-aujourdhui.png](proposition_pre_rentree/p1-aujourdhui.png) | 1 | Le TRMD actuel (début et fin du tableau), les « Budgets TRMD » de la fiche Discipline, l'anneau du tableau de bord |
| [p2-demain.png](proposition_pre_rentree/p2-demain.png) | 2 | Montage S2 (décision 11) dans sa première disposition, en trois bandes empilées, **non retenue** (voir figure 2 bis, décision 13) |
| [p2b-demain-imbrique.png](proposition_pre_rentree/p2b-demain-imbrique.png) | 2 bis | Retenue (décision 13), panneaux imbriqués : établissements et dotation côte à côte en haut, TRMD en bas (décision 13) |
| [p3-edt.png](proposition_pre_rentree/p3-edt.png) | 3 | L'équivalent EDT redessiné, avec le renvoi à chaque capture de la base de connaissance |
| [p4-modele.png](proposition_pre_rentree/p4-modele.png) | 4 | Le modèle de données, avant et après, selon les décisions prises (`TrmdBudget` conservé, décision 6 ; cible de la décision 6 en gris) |
| [p5-menu.png](proposition_pre_rentree/p5-menu.png) | 5 | Le menu de la pré-rentrée : aujourd'hui, par phase (B, retenu, avec la décision 4), par phase avec moins d'entrées (B + P7, écarté) |
| [p6-tableaux-croises.png](proposition_pre_rentree/p6-tableaux-croises.png) | 6 | P7 : les quatre tableaux croisés actuels, puis « Contrôle des besoins » avec son choix de vue (écarté, décision 3) |
| [p7-seuils.png](proposition_pre_rentree/p7-seuils.png) | 7 | P7 : « Seuils de spécialité » et l'assistant actuels, puis l'assistant avec les seuils dans sa première étape (écarté le 30 décembre, décision 4) |
| [p8-liens-trmd.png](proposition_pre_rentree/p8-liens-trmd.png) | 8 | Décision 5 revue : la loupe du TRMD avec « Ouvrir dans l'écran Enseignants », puis l'écran Enseignants ouvert sur ces enseignants |
| [p9-groupes-specialite.png](proposition_pre_rentree/p9-groupes-specialite.png) | 9 | Décision 4 : l'écran de génération des groupes d'EDT redessiné, l'écran « 1. Besoins › Groupes de spécialité » et l'assistant « 2. Élèves › ▶ Répartir les élèves dans les groupes » |
| [p10-liens-parties.png](proposition_pre_rentree/p10-liens-parties.png) | 10 | P10 : l'affichage « Liens entre parties » d'EDT redessiné, puis l'onglet « Liens entre parties » de la fiche Classe et l'action « Supprimer les liens facultatifs » |

Les captures d'Index Éducation ne sont pas recopiées dans le dépôt (elles appartiennent à Index,
et le dépôt est public) : la figure 3 en reprend la structure et renvoie à la fiche 389, étape 4,
points 2 à 4.

**Changements du modèle de données** (selon les décisions prises ; la décision 6 garde `TrmdBudget`) :

| Objet | Aujourd'hui | Demain |
|---|---|---|
| `School` | — | **+ 3 colonnes**, ajoutées par `timetable_preparation` (extension `SchoolPreparation`, comme `SchoolTimetable`) : `dhg_total_minutes`, `dhg_hsa_minutes`, `dhg_imp_minutes` — les seules données stockées nouvelles du TRMD |
| `TrmdDotation` | — | **Nouveau modèle transitoire**, une ligne par établissement : `school_id`, `dotation_total/_hp/_hsa/_imp`, `need_total/_hp/_hsa/_imp`, `gap_total/_hp/_hsa/_imp`, `hsa_over_dhg` ; cible de la décision 6 : `ventilated_total/_hsa` (Σ `TrmdBudget`) et `to_ventilate_total/_hsa` (« Reste à ventiler »). Ses 3 champs saisis sont lus et écrits sur `School` (patron de la page Réglages) |
| `TrmdLine` | Une ligne par discipline, toute la base | **+ `school_id`** : une ligne par établissement × discipline ; `allocated_hsa_duration_minutes` lit le `TrmdBudget` du **même** établissement (et non plus la somme de tous) ; `hsa_over_budget` et son point à traiter par discipline sont gardés  (la ventilation s'affiche dans le panneau de dotation, pas dans le TRMD) |
| `TrmdBudget` | Établissement × discipline : `allocated_hp`, `allocated_hsa`, `allocated_posts` | **Inchangé** (décision 6 du 30 décembre : c'est la ventilation validée de la DHG ; saisie gardée dans la fiche Discipline). Ce tableau supposait d'abord sa suppression |
| Tableau de bord | Anneau et « HSA nécessaires / allouées » sur `trmd_syntheses` + `TrmdBudget` ; point à traiter par discipline | L'anneau lit `TrmdDotation` (DHG par établissement) ; le point à traiter par discipline reste, calculé par établissement ; s'ajoute « Établissements dont les HSA nécessaires dépassent la DHG » |
| Mise à niveau | — | Migration du module : ajout des 3 colonnes ; `init_demo.py` sème la DHG en plus des budgets par discipline |

![Figure 4 — le modèle de données, avant et après, selon les décisions prises](proposition_pre_rentree/p4-modele.png)

### P6. Les spécialités en deux temps (C5)

*Proposition d'origine ; la forme retenue (décision 4, plus bas) diffère : pas de services
prévisionnels à remplacer — « ▶ Créer les groupes » crée dès la phase 1 les groupes et leurs
services, et le second temps ne fait que répartir les élèves.*

1. **Besoins** : le nombre de groupes par spécialité et par niveau (saisi, ou calculé depuis les
   vœux et les seuils) alimente les services prévisionnels et donc le TRMD.
2. **Groupes** : l'assistant crée les groupes depuis les vœux et **remplace** ces services
   prévisionnels par les services de groupe.

~~Question ouverte : faut-il, comme EDT, générer les groupes sans élèves dans les classes ?~~
Tranchée par la décision 4 (deux temps), ci-dessous.

**Examen de la décision 4 (30 décembre 2026).**

*Ce que fait EDT* (guide p. 71-80) : il sépare trois gestes.
1. **Générer la structure des groupes** à partir des vœux : nombre de groupes par spécialité,
   effectifs min / max, alignements (trois modes : groupes répartis sur x alignements, créneau
   réservé au tronc commun, liens minimisés), et les parties de classe « potentielles » dans
   chaque classe — **sans** avoir affecté les élèves aux classes (« conformément à l'esprit de la
   réforme »).
2. **Affecter les élèves aux classes** : librement, ou selon les regroupements proposés par le mode
   « créneau réservé au tronc commun » ; une optimisation peut limiter le nombre de classes par
   groupe et par enseignant.
3. **Affecter les élèves aux groupes** selon leurs vœux — « avant d'affecter les élèves aux
   groupes, vous devez avoir affecté les élèves aux classes » ; les parties restées vides se
   suppriment ensuite.

Donc même chez EDT, **les élèves n'entrent dans les groupes qu'une fois dans leurs classes** ; ce qui
se fait sans classes, c'est la **structure** (combien de groupes, quels alignements), qui sert aussi
à chiffrer les besoins.

*Ce que fait Skolastix* : un seul geste, après les classes. L'assistant calcule les groupes, crée
une partition « SPEC_<matière> » et ses parties dans chaque classe, y répartit les élèves, assemble les
groupes à partir de ces parties et crée un service par groupe. Dans le modèle, un élève n'appartient
à un groupe **qu'au travers des parties de sa classe** (`Group.class_parts`,
`StudentClassPartLink`) : un groupe sans classes n'a pas d'élèves. Les élèves sans classe sont
ignorés et signalés. Relancer l'affectation aux classes après les groupes déplace des élèves hors des
parties de leur ancienne classe.

*Options :*
- **A. Garder l'ordre actuel (classes, puis groupes en un geste)**, avec deux améliorations : un
  critère « Parcours de spécialités » dans l'affectation aux classes (« Regrouper » : moins de
  classes par groupe, l'effet de l'optimisation d'EDT) — aujourd'hui exclu volontairement ; et un
  avertissement quand on relance l'affectation aux classes alors que des groupes existent. Coût
  faible.
- **B. Faire comme EDT, en deux temps** : (1) **structure** avant les classes — l'assistant crée les
  groupes (vides, avec leur effectif prévu) et leurs services à partir des vœux et des seuils, ce
  qui chiffre les besoins dans le TRMD dès la phase 1 (P6, premier temps) sans aucun service de
  classe (la cause du bug C7 disparaît) ; (2) **affectation des élèves aux groupes** après les
  classes, qui crée les parties de classe et y répartit les élèves. Le modèle le permet (un groupe peut
  exister avant ses parties), mais l'assistant est à refaire en deux, et les écrans comme le calcul
  doivent supporter un groupe sans parties pendant la préparation. Coût moyen à élevé.
- **C. Générer les groupes sans aucune classe** (appartenance directe d'un élève à un groupe) :
  écarté — EDT ne le fait pas non plus, et tout Skolastix (calcul, emploi du temps des élèves,
  export SIECLE des groupes) passe par les parties de classe.

**Décidé le 30 décembre 2026 (décision 4) : B, deux temps.**

**Précision du 30 décembre 2026 : sous quelle forme ? — Décidé le même jour : écran puis assistant**
(la forme recommandée ci-dessous ; figure
[p9-groupes-specialite.png](proposition_pre_rentree/p9-groupes-specialite.png))

*Ce que fait EDT* (guide p. 71-82 ; fiches 32-212, 32-213, 32-1034, 32-1039, 32-1040, 32-10040 de
la base de connaissance). Pas d'assistant : un **onglet « Spécialités et besoins »** de deux
affichages, sur des données qui restent.
- **« Liste des offres proposées »** : une offre par niveau (ses MEF) et ses spécialités ; les
  **parcours** (couples ou trios de spécialités) se génèrent depuis les vœux, avec leurs effectifs
  (« mode cumulé » : nombre d'élèves par spécialité, par couple).
- **« Génération des groupes de parcours »**, un seul écran de travail en panneaux :
  - « Besoins en groupes par matière » : effectif, **eff. min. et eff. max. saisis**, nombre de
    groupes recalculé (forçable groupe par groupe), total en rouge s'il ne couvre pas l'effectif ;
  - « Génération des groupes » : trois modes (groupes répartis sur x alignements, créneau réservé
    au tronc commun, liens minimisés), « Prédéfinir les alignements », « Tester », puis **« Générer
    les groupes nécessaires »** — qui supprime ceux d'une génération précédente ;
  - « Groupes nécessaires » : nom, alignement, effectif prévu, nombre d'élèves, **professeurs**
    (saisis ici, facultatifs : « cela permet de créer des cours prêts à être placés ») ; « Limiter le
    nombre de classes par groupe » ;
  - en bas, **« Affecter les élèves aux groupes selon leur choix d'options »**, possible seulement
    une fois les élèves dans leurs classes, et « Créer les cours des groupes sélectionnés » ; clic
    droit : « Supprimer des groupes les parties sans élèves ».
- Entre les deux temps, l'affectation aux classes se fait **ailleurs** (Élèves › Liste ou Classes ›
  Élèves), sauf avec le mode « créneau réservé », où l'écran propose lui-même les classes.
- Le même écran sert aux **groupes de besoins du collège** (français, mathématiques ; fiche 32-10040).

*Trois formes possibles chez nous.*
- **Un assistant à deux modes** (« structure » ou « élèves ») : un seul nom pour deux gestes séparés
  de trois mois ; on ne sait pas lequel lancer. Écarté.
- **Deux assistants** : « ▶ Créer les groupes de spécialité » (seuils dans sa première étape, comme
  décidé d'abord en P7 — décision 3, depuis ajustée) puis « ▶ Répartir les élèves dans les groupes ». Simple, mais le résultat du premier
  disparaît avec lui : pour revoir le nombre de groupes, un seuil, ou désigner un enseignant, il
  faut relancer ou chercher les groupes dans Ressources ; et les seuils, saisis dans un brouillon,
  n'ont pas d'écran où on les relit.
- **Retenu (décision 4) : un écran de travail puis un assistant**, comme EDT.
  1. **« 1. Besoins › Groupes de spécialité »** (février – mars), deux panneaux maître et détail :
     - à gauche, une ligne par spécialité et par niveau — c'est `SpecialtyGroupConfig`, l'écran
       « Seuils de spécialité » actuel, enrichi : **vœux**, élèves max par groupe et groupes max
       (saisis dans la ligne), **groupes** (calculé, en rouge s'il ne couvre pas les vœux), **besoin**
       en heures (groupes × horaire de la spécialité), **créés** ;
     - à droite, les groupes de la spécialité choisie : effectif prévu, élèves (vide jusqu'au
       deuxième temps), enseignant(s) ;
     - **Actions › « ▶ Créer les groupes »** sur les lignes sélectionnées : crée les groupes vides,
       avec leur effectif prévu (`Group.student_count`, existant), et **leurs services** ; le TRMD compte les heures dès ce moment ;
       relancer sur une ligne remplace ses groupes (avec l'avertissement de P8 s'il y a des cours
       placés). **Actions › « Ajouter les spécialités demandées »** crée les lignes des spécialités
       qui ont des vœux sans seuil (valeur par défaut) : fini l'aller-retour décrit en P7.
  2. **« 2. Élèves › ▶ Répartir les élèves dans les groupes »** (juin), juste après « ▶ Affecter les
     élèves aux classes » : choix du niveau, aperçu (élèves sans classe signalés et laissés de côté,
     spécialités demandées sans groupe, parties de classe à créer), puis répartition : chaque élève
     dans un groupe de chacune de ses spécialités, sans dépasser l'effectif prévu ; les parties de
     classe et leurs liens sont créés à ce moment ; option « Supprimer les parties restées vides »
     (EDT les garde « potentielles » pour faciliter les changements de classe, puis propose de les
     supprimer). Relancer remplace la répartition précédente.

*Pourquoi cette forme.*
- **Les seuils ont un écran qui reste.** Ils sont enregistrés (`SpecialtyGroupConfig`), relus et
  corrigés là où l'on voit leur effet (groupes, besoin), sans lancer d'assistant. Cela répond à
  l'objection du 30 décembre — des seuils saisis dans un assistant, modèle transitoire, ne se
  relisent nulle part — et **remplace la partie « seuils dans l'assistant » de la décision 3**.
- **La structure est une donnée de travail, pas le résultat d'un calcul jetable** : on y désigne les
  enseignants (facultatif, comme EDT), on la corrige, on la relit en juin avant de répartir les élèves.
- **Deux moments, deux entrées, chacune dans sa phase** : le besoin en février, les élèves en juin.
- **Rien de propre à cet écran** : une liste avec des champs calculés non stockés et deux champs
  modifiables dans la ligne, un détail filtré par la ligne choisie (`role: "detail"`), le menu
  Actions qui ouvre un assistant sur la sélection (§ 15.AK, existant), un assistant à étapes.
- **Laissé de côté pour l'instant** : les modes de génération d'EDT et les alignements prédéfinis
  (notre assistant d'alignements et le calcul s'en chargent), « Limiter le nombre de classes par
  groupe » (à voir avec le critère « parcours » dans l'affectation aux classes), les parcours comme
  objet (un tableau croisé des vœux par couple suffirait).

**Deux choix pris avec la forme (30 décembre 2026).**
- **Effectif max proposé pour une spécialité sans seuil** (action « Ajouter les spécialités
  demandées ») : **un réglage** de Paramètres › Réglages, « Effectif max. d'un groupe de spécialité
  par défaut », 35 au départ (`max_students_per_group` vaut 0 par défaut, ce que la règle refuse).
- **Seuil laissé vide** : la spécialité est **ignorée et signalée** — aucun groupe créé, ses vœux
  listés comme non servis (dans l'écran, colonne « Groupes », et dans l'aperçu de « Ranger les
  élèves »), comme aujourd'hui.

*Points à vérifier à la réalisation* : un groupe sans parties de classe pendant la préparation
(écrans, calcul, export SIECLE) ; le nom des groupes créés vides (`compute_group_name` le tire
aujourd'hui des parties) ; le lien entre une ligne de seuils et ses groupes (les groupes n'ont pas
de matière, seules leurs parties en ont : passer par leurs services, ou ajouter le lien).

![Figure 9 — décision 4 : l'écran de génération d'EDT (redessiné), l'écran « Groupes de spécialité » et l'assistant « Répartir les élèves dans les groupes » (retenus, décision 4)](proposition_pre_rentree/p9-groupes-specialite.png)

### P7. Moins d'entrées (C8)

- ~~Seuils de spécialité dans la première étape de l'assistant (tableau modifiable)~~ : retenu le
  29 décembre, écarté le 30 (décision 4 : les seuils vont dans l'écran « Groupes de spécialité »).
- ~~Les tableaux croisés regroupés deux à deux~~ (écarté le 29 décembre, décision 3) (un écran « Contrôle des besoins », un écran
  « Contrôle des équipes »), avec un choix des lignes, colonnes et contenu des cases.
- ~~« Liste des services » gardée comme écran ouvert par le tableau de bord, sans entrée de menu~~ :
  remplacé par « Tous les services (alignements) », qui garde son entrée (P4, mis à jour).

~~Avec P4 et P7, on passe de quinze entrées à une dizaine.~~ Écarté : le menu retenu compte 14 entrées (P4, décisions 3 et 4).

**Pourquoi fusionner les tableaux croisés** (figure
[p6-tableaux-croises.png](proposition_pre_rentree/p6-tableaux-croises.png)) :
- **Ce sont quatre réglages d'un même tableau.** Les quatre écrans sont le même composant
  (`GenericPivot`) sur la même ressource (les services) ; seuls changent les lignes (discipline ou
  professeur), les colonnes (MEF ou classe) et le contenu des cases (heures, professeurs,
  découpage). Ce sont des **vues**, pas des écrans différents — comme le tableau croisé d'Odoo, où
  l'on change lignes et colonnes sans changer d'écran.
- **Ils vont par deux, selon la phase.** « Heures par discipline / MEF » et « Répartitions par
  discipline / division » vérifient les **besoins** (le gabarit, puis le découpage et l'alignement) ;
  « Heures par professeur / division » et « Professeurs par discipline / division » vérifient les
  **équipes** (la charge de chacun, qui enseigne quoi et où). Pendant une même phase on passe de l'un
  à l'autre : un clic dans l'écran vaut mieux qu'un détour par le menu.
- **Les noms disent à quoi ils servent.** « Heures par discipline / MEF » décrit une mécanique ;
  « Contrôle des besoins » et « Contrôle des équipes » disent un usage, comme les affichages
  « Consommations par discipline » et « Équipe pédagogique » d'EDT.
- **Comment** : une évolution générique du tableau croisé, `pivotConfig.views`, liste de vues
  nommées (lignes, colonnes, contenu des cases, couleur), choisies par des boutons en tête du
  tableau ; la vue choisie est retenue dans l'adresse ; sélection, crayon et actions groupées
  (« Aligner ») inchangés. Un tableau sans `views` reste tel quel. Coût modeste.

![Figure 6 — P7, fusion des tableaux croisés (écartée à la réévaluation)](proposition_pre_rentree/p6-tableaux-croises.png)

*Écarté le 30 décembre 2026 : avec la forme retenue pour la décision 4, les seuils vivent dans l'écran
« 1. Besoins › Groupes de spécialité ». L'analyse ci-dessous reste pour mémoire ; ses arguments (voir
l'effet en saisissant, plus d'aller-retour) valent pour cet écran.*

**Pourquoi mettre les seuils de spécialité dans l'assistant** (figure
[p7-seuils.png](proposition_pre_rentree/p7-seuils.png)) :
- **Ils ne servent qu'à lui.** Un seuil (élèves max par groupe, groupes max, pour une spécialité et
  un niveau) n'a d'autre usage que la génération des groupes ; un écran de menu pour lui seul allonge
  le parcours.
- **Il supprime un aller-retour.** Aujourd'hui, une spécialité sans seuil est ignorée et signalée
  seulement à l'étape 2 (« Aucun seuil configuré ») : il faut fermer l'assistant, ouvrir « Seuils de
  spécialité », créer la ligne (matière, niveau), revenir et relancer. La démonstration n'a d'ailleurs
  aucun seuil : un premier lancement n'y produirait aucun groupe.
- **On voit la conséquence en saisissant.** Dans l'assistant, chaque spécialité qui a des vœux au
  niveau choisi a sa ligne : vœux, élèves max par groupe, groupes max, et le nombre de groupes qui en
  découle, en rouge si le plafond empêche de servir tous les vœux — ce que fait l'écran de génération
  des groupes de spécialité d'EDT (effectifs min / max par spécialité, nombre de groupes recalculé,
  total en rouge s'il n'est pas couvert, guide p. 75).
- **Comment** : l'étape 1 de l'assistant porte, sous le choix du niveau, une liste modifiable des
  seuils (lignes pré-remplies avec le seuil connu, ou une valeur par défaut) ; ils sont enregistrés
  dans `SpecialtyGroupConfig`, inchangé, et resservent au lancement suivant. L'entrée « Seuils de
  spécialité » quitte le menu. Faisabilité vérifiée le 30 décembre 2026 (voir « Vérifié dans le
  code » ci-dessous).

![Figure 7 — P7, les seuils de spécialité dans l'assistant (retenu le 29 décembre, écarté le 30 par la forme de la décision 4)](proposition_pre_rentree/p7-seuils.png)

**Réévaluation du 29 décembre 2026 (générique, compréhension, pratique d'EDT).**

*Faisabilité générique.*
- **Vues du tableau croisé** : rien n'existe aujourd'hui (`pivotConfig` est fixe). Il faudrait une
  évolution de `GenericPivot` : liste de vues nommées, boutons de choix, vue retenue dans l'adresse,
  sélection remise à zéro au changement de vue. Générique, coût modeste.
- **Seuils dans l'assistant** : les briques existent. Une étape d'assistant est un `GenericForm`, qui
  sait porter une liste intégrée modifiable ; le mécanisme `@onchange` (façon Odoo, sur un
  brouillon, `base.py`) recalcule « Groupes » à chaque saisie ; un `TransientModel` peut écrire
  ailleurs en surchargeant `update`, comme la page Réglages (`SystemSettingsForm.update`). Les deux points
  restés ouverts sont vérifiés ci-dessous.

  **Vérifié dans le code le 30 décembre 2026.**
  1. *Une étape d'assistant porte une liste modifiable* : **oui, déjà en service**. Le widget
     `list_preview` (`ListPreviewField.vue`) affiche des lignes en mémoire, modifiables dans la
     cellule avec `listConfig.editableInline: true` et `"editable": true` par colonne ; une colonne
     numérique prend le champ nombre (`registry.ts`, type déduit de la valeur). Les lignes sont
     remplies par l'appel de l'étape précédente et renvoyées, modifiées, à l'appel suivant par
     `rpcParams`. Deux assistants le font : l'import STS, étape « 2. Correspondances » (niveau d'un
     MEF, discipline d'une matière, choisis dans la ligne puis enregistrés à l'import), et les
     réglages de la grille (heures par jour). Seule différence : `@onchange` n'est employé par aucun
     assistant ; les lignes de seuils se remplissent donc par l'appel de l'étape « Niveau », d'où
     une étape de plus (1. Niveau, 2. Seuils, 3. Aperçu, 4. Résultat) que les trois étapes dessinées
     dans la figure 7.
  2. *Créer les seuils manquants à l'enregistrement de l'étape* : **rien à inventer**. L'appel de
     l'étape « Seuils » (méthode `rpc_…` décorée `@requires_access`) reçoit les lignes et, pour
     chacune, met à jour le `SpecialtyGroupConfig` existant ou le crée. Le `create` de l'ORM vérifie
     le droit de création de l'utilisateur sur les seuils (`_check_class_access`), et les règles du
     modèle s'appliquent comme à l'écran : matière marquée spécialité, effectif max > 0, un seul
     seuil par spécialité et niveau (`_unique`). Deux choix restent à faire : la **valeur
     proposée** pour une spécialité sans seuil (`max_students_per_group` vaut 0 par défaut, refusé
     par la règle : proposer 35, ou un réglage), et ce que devient une ligne **laissée vide**
     (spécialité ignorée et signalée, comme aujourd'hui).

  *Avec la forme retenue le 30 décembre pour la décision 4* (écran « Groupes de spécialité »,
  figure 9), les seuils ne sont plus dans un assistant : ils se modifient dans la liste de l'écran,
  comme toute ressource, et le point 1 disparaît. Le point 2 devient l'action « Ajouter les
  spécialités demandées » : le menu Actions n'ouvre que des assistants (`type: "wizard"`) ou des
  impressions, c'est donc un assistant d'une étape (aperçu des spécialités demandées sans seuil, puis
  création avec la valeur proposée), même mécanisme de création.

*Compréhension pour l'utilisateur.*
- **Seuils dans l'assistant : oui, nettement.** Une condition cachée (sans seuil, une spécialité est
  ignorée) devient visible au moment où elle compte, avec sa conséquence (le nombre de groupes).
- **Fusion des tableaux croisés : non, pas vraiment.** Elle raccourcit le menu, mais cache deux vues
  sur quatre derrière un bouton : on ne les trouve plus en lisant le menu. Et les quatre tableaux ne
  répondent pas à la même question : « combien d'heures par discipline et par MEF ? » (volumes) et
  « comment chaque service est-il découpé ? » (découpage, alignement) sont deux questions, tout comme
  « quelle charge pour chaque professeur ? » et « qui enseigne quoi, où ? ». Le gain de la fusion
  (des noms d'usage) s'obtient aussi en renommant les entrées.

*Pourquoi EDT découpe finement.* Index ne l'explique pas ; ce que montrent le guide et les fiches :
- **Un affichage par question.** Prévision par matière, TRMD, Consommations par discipline, Équipe
  pédagogique, Services prévisionnels, Alignement des services : chacun répond à une question et
  correspond à une étape du mode opératoire, que la documentation cite affichage par affichage.
- **Regroupés par onglet de phase.** Prérentrée › Besoins prévisionnels, › Répartition des élèves,
  › Répartition des services, › Préparation des cours : c'est exactement le menu par phase (B).
- **Un sélecteur seulement pour les variantes d'une même question** : « Calcul : MEF / Classes
  prévisionnelles » et « Choix du niveau » dans Prévision par matière et dans le TRMD (fiche 389) —
  jamais pour réunir deux questions différentes.
- **Le coût d'un écran de plus est faible dans un logiciel de bureau** : les affichages sont des
  onglets, à un clic, mis à jour en direct.

**Décidé le 29 décembre 2026 (décision 3)**, selon la recommandation révisée ci-dessous : menu
par phase B, moins « Seuils de spécialité » (13 entrées) — *ajusté le 30 décembre par la forme de
la décision 4 : 14 entrées, voir P4*. La figure 5 le montre en colonne B, à jour
de la décision 4.

**Recommandation révisée** : garder les quatre tableaux croisés séparés, rangés dans leur phase
(B), éventuellement renommés par leur usage ; ne retenir de P7 que les seuils dans l'assistant.
Menu recommandé : B moins « Seuils de spécialité », soit 13 entrées *(depuis : les seuils vont dans
l'écran « Groupes de spécialité », menu à 14 entrées, décision 4)*. Les vues du tableau croisé
restent une piste si un jour deux tableaux répondent à la même question avec des variantes.

### P8. Protéger les cours déjà placés (C6)

*Retenu le 30 décembre 2026, au lot 4 (décision 8), avec les groupes de spécialité : même génération des cours.*

Avant de générer, l'assistant compte et nomme les cours **placés** qui vont disparaître, et
demande une confirmation explicite. Pas de génération par niveau : Index lui-même recommande une
génération en une fois.

### P9. Désactiver un service (C10)

*Proposition d'origine, écartée le 30 décembre 2026 (décision 7, voir la fin de P9) : pas d'état
« désactivé », le service se met à 0 h.*

Un service (ou une ligne de MEF) peut être **désactivé** : il reste visible, grisé, mais ne compte
ni dans les besoins ni dans la génération des cours. Utile pour le CNED, et pour les spécialités
(P6) : on garde le chiffrage sans générer de cours en classe entière. Le découpage en sous-services
(« Détailler le service ») est noté en section 5, à plus long terme.

**Examen de la décision 7 (30 décembre 2026).**

*Ce que fait EDT* (guide p. 243 et 245) : une boule verte devant chaque service, au MEF comme dans
une classe prévisionnelle ; un double-clic l'active ou le désactive. « Désactiver un service
permet de ne pas le compter dans les besoins prévisionnels, sans pour autant le supprimer (utile
pour faire les remontées des cours suivis par le CNED ou dans un autre établissement). » Le
service désactivé reste donc dans la liste, et dans les remontées.

*Aujourd'hui dans Skolastix* : pas d'équivalent. Un service naît du MEF et ne se supprime pas ; les
contournements abîment la donnée — mettre ses durées à 0 perd les heures, retirer la ligne du MEF
la retire de toutes les classes. Pas d'archivage générique façon Odoo (`active`) non plus, et ce ne
serait pas le bon outil : un enregistrement archivé disparaît des listes, alors qu'un service
désactivé doit rester visible. Deux briques existent déjà :
- le champ **« Exclure de la remontée STS »** (`is_excluded_from_sts`, module `timetable_french`),
  recopié du MEF vers les services comme les autres champs miroirs — le même genre d'interrupteur,
  sur un autre axe ;
- les **décorations de ligne** des listes (`listConfig.decorations`, comme `decoration-muted`
  d'Odoo) : une ligne grisée selon une condition, sans code propre à l'écran.

*Proposé* (option « oui ») :
- un champ **« Compté dans les besoins »** (oui par défaut) sur la ligne de MEF et sur le service,
  ajouté aux champs miroirs : désactivé au MEF, il l'est dans toutes les classes, sauf celles qui
  l'ont retouché (recopie champ par champ, décision 1) ; désactivé dans une seule classe, il le
  reste quand le MEF change ;
- dans les listes (MEF › services, Services par classe, Tous les services), la ligne **grisée**
  par une décoration, et un filtre « Désactivés » ; le service reste modifiable ;
- un service désactivé **ne compte nulle part dans le calcul** : ni dans le TRMD et les tableaux
  croisés de besoins, ni dans les heures et les HSA des enseignants, ni dans l'affectation des
  enseignants (ignoré), ni dans la génération des cours (aucun cours), ni dans les points à traiter
  (« Services sans enseignant ») ;
- la **remontée STS** reste gouvernée par son propre champ : les deux interrupteurs sont
  indépendants (désactivé et remonté, comme EDT pour le CNED ; ou compté et non remonté). À vérifier
  à la réalisation : ce que STS-web attend pour un enseignement suivi au CNED, qui n'a pas
  d'enseignant de l'établissement.

*Ce qui change depuis la décision 4* : l'usage « spécialités » cité plus haut tombe — avec les deux
temps, les spécialités n'ont plus de service de classe à garder pour le chiffrage. Restent le CNED,
les enseignements suivis dans un autre établissement, et une option ouverte au MEF mais pas cette
année dans une classe.

*Coût* : moyen — un champ miroir, une décoration, et un filtre « compté » à poser dans chaque
lecteur des services (TRMD, tableaux croisés, heures des enseignants, affectation, génération des
cours, points à traiter).

**Réexamen du 30 décembre 2026 (crainte de l'utilisateur : trop de complexité, dans le code et pour
l'utilisateur).** La crainte est fondée :
- *Code* : un état « désactivé » doit être filtré **partout** où l'on lit des services ou leurs
  répartitions — une dizaine d'endroits côté serveur (TRMD, `service_planning`, heures des
  enseignants, solveur et assistant d'affectation, génération des cours, demi-pension, audit et
  import STS…) et les sept écrans, tableaux croisés et points à traiter qui portent sur les
  services. Un lecteur oublié compte en silence ce qui ne devrait pas l'être : c'est exactement
  l'incohérence redoutée. Odoo s'en sort avec `active` parce que son ORM filtre d'office ; notre
  socle n'a pas ce mécanisme, et il cacherait la ligne, ce qu'on ne veut pas.
- *Utilisateur* : un nouvel état, avec ses cas limites à expliquer (service désactivé qui a un
  enseignant, des cours déjà générés, un alignement, un groupe réduit partagé).

**Ce qui existe déjà couvre le besoin**, vérifié dans le code :
- un service **à 0 h n'est compté nulle part** : le TRMD somme des besoins nuls, l'affectation des
  enseignants ignore les services sans besoin (`teacher_assignment_solver.py`, « besoin > 0 »), la
  génération des cours ne crée rien sans répartition, les heures des enseignants restent nulles ;
- avec la **décision 1** (recopie champ par champ), mettre à 0 h le service d'**une** classe est une
  retouche locale **conservée** quand le MEF change, et l'action « **Réinitialiser depuis le MEF** » rend les
  heures du MEF quand l'option rouvre — l'aller-retour est donc sûr et réversible ;
- pour un **MEF entier**, la limite : mettre la ligne du MEF à 0 h efface ses heures (il n'y a pas
  de niveau au-dessus pour les rendre) ; il faudra les ressaisir à la réouverture. Cas rare, accepté ;
- le **CNED pour quelques élèves** relève des aménagements et élèves détachés (livrés le 24 décembre),
  pas d'un service ; la **remontée STS** garde son propre interrupteur (« Exclure de la remontée
  STS »), indépendant.

**Recommandation révisée : non, pas d'état « désactivé »** ; deux retouches d'affichage seulement,
dans `ui.json`, sans code : la ligne d'un service à 0 h **grisée** par une décoration (comme la boule
d'EDT éteinte : on distingue d'un coup d'œil un enseignement fermé cette année d'un service ordinaire ;
mécanisme générique `listConfig.decorations`, `decoration-*` d'Odoo, déjà employé pour griser les
élèves sortis — `{"muted": [["total_weekly_duration_minutes", "=", 0]]}`), et le point à traiter « Services sans enseignant » limité aux services qui ont des
heures (aujourd'hui un service à 0 h y serait compté). Le guide explique le geste : « pour ne pas
ouvrir un enseignement cette année dans une classe, mettez ses heures à 0 ; “Réinitialiser depuis le MEF” les
rétablit ».

**Décidé le 30 décembre 2026 (décision 7) : cette recommandation révisée** — pas d'état
« désactivé », le service à 0 h, les deux retouches d'affichage et la phrase du guide. La remontée
STS reste gouvernée par son propre champ, indépendant.

### P10. Voir et ôter les liens entre parties de classe (C12)

**Ce que fait EDT** (guide p. 109-110 et 135 ; fiches
[53-5097](https://docs.index-education.com/docs_fr/fr-sp-53-5097.php) et
[52-9947](https://docs.index-education.com/docs_fr/fr-sp-52-9947.php)) :
- **même règle par précaution** : chaque partie liée aux parties des autres partitions de la
  classe (« un hispaniste peut potentiellement être aussi latiniste ») ;
- un affichage **« Emploi du temps › Classes › Liens entre parties »** (« interdisent des cours
  simultanés ») : à gauche les parties, par classe et par partition ; à droite les autres parties
  de la classe, par partition, avec deux colonnes, **Parties** (le lien, ôté d'un double-clic) et
  **Élèves** (le nombre d'élèves en commun) ; des cases filtrent : ayant un lien, ayant des élèves
  en commun, sans lien ;
- **« Éditer › Supprimer les liens facultatifs »** ôte d'un coup les liens qu'aucun élève commun ne
  justifie. Tant que les élèves ne sont pas dans les groupes, « vous seul savez quels liens sont
  inutiles » : on les ôte à la main ; après, la commande le fait ;
- **depuis l'emploi du temps** : en mode diagnostic, sur la fiche du cours en conflit, clic droit
  sur le lien › « Supprimer le lien » ;
- un lien qui a des élèves communs **n'est plus facultatif** et ne se supprime pas ; pour quelques
  élèves, on les détache vers l'autre cours.

**Proposé, retenu (décision 15)** (figure 10) :
1. **Un onglet « Liens entre parties » dans la fiche Classe** (Ressources › Classes), à côté des
   partitions, qui s'y saisissent déjà : une ligne par lien — partie A, partie B (avec leur
   partition), **élèves en commun** (calculé), « créé automatiquement ». Ôter une ligne ôte le lien
   (refusé s'il a des élèves communs, règle existante) ; en ajouter une le recrée. Il faut au
   modèle de quoi rattacher un lien à sa classe : un champ `division_id` (les deux parties d'un lien
   sont de la même classe — à imposer) et un champ calculé `common_student_count`.
2. **Ressources › Classes › Actions › « Supprimer les liens facultatifs »**, sur les classes
   sélectionnées : ôte les liens sans élève commun, avec un aperçu du nombre par classe. Proposé
   aussi en option à la fin de « ▶ Répartir les élèves dans les groupes » (décision 4), comme le fait
   EDT après « Affecter les élèves aux groupes ».
3. **Le lien suit les élèves** : mettre un élève dans une partie **recrée** le lien avec chaque
   partie de sa classe où il est déjà, s'il avait été ôté. Sans cela, ôter des liens deviendrait
   dangereux.

![Figure 10 — P10, retenu (décision 15) : l'affichage « Liens entre parties » d'EDT (redessiné), l'onglet « Liens entre parties » de la fiche Classe et l'action « Supprimer les liens facultatifs »](proposition_pre_rentree/p10-liens-parties.png)

**Ajouter et ôter un lien à la main, dans l'onglet (précisé le 30 décembre 2026).** Dans EDT, un
double-clic dans la colonne « Parties » pose ou ôte le lien. Chez nous, **pas de double-clic** :
aucun écran générique n'en gère (rien dans `frontend/src`), et ce ne serait pas découvrable. On
prend les gestes ordinaires de la liste intégrée, déjà génériques (figure 10) : la croix de la ligne
ôte le lien, « + Ajouter » en crée un (partie A, partie B choisies dans la ligne). Règles, vérifiées
dans le code (`ClassPartLink`, `group.py`) :
- **Ôter** : déjà en place — refusé si les deux parties ont un élève en commun aujourd'hui
  (rattachements en cours) ; un élève passé de l'une à l'autre à des dates différentes n'empêche
  rien.
- **Ajouter** : un lien ne fait que **restreindre** le placement ; aucun élève ne peut donc
  l'interdire. Contrôles existants : deux parties d'une même partition ne se lient pas (elles sont
  disjointes), un seul lien par paire (`_unique`). **À ajouter** :
  - les deux parties doivent être de la **même classe** (rien ne l'impose aujourd'hui, et un élève
    n'appartient qu'aux parties de sa classe) ;
  - l'**ordre de la paire** remis d'office (la base exige A < B ; `create` ne le fait pas, seule la
    création automatique le fait) ;
  - un lien saisi à la main marqué **« créé automatiquement » = non** (le défaut du champ est
    « oui ») ; « Supprimer les liens facultatifs » ne touche qu'aux liens automatiques — un lien
    posé à la main est une décision de l'utilisateur ;
  - si des cours des deux parties sont **déjà placés en même temps**, l'ajout est refusé avec la
    liste des cours en cause, comme le placement refuse un chevauchement (principe d'intégrité).
- **Constat lié** : le placement à la main ne regardait pas les liens entre parties — ni, plus
  largement, les parties de classe des cours de groupe. Vérifié, puis **corrigé et testé le
  30 décembre 2026, sans attendre l'écran des liens** : voir C13.

**Branchement sur les contrôles existants (précisé le 30 décembre 2026)** — rien n'est remplacé,
tout part des deux contrôles déjà en place :
- `ClassPartLink.delete` (`group.py`) calcule déjà les **élèves en commun** des deux parties
  (rattachements en cours) pour refuser la suppression — le cas « un hispaniste est aussi
  latiniste ». Cette requête devient **une seule fonction** du lien, appelée à trois endroits :
  `delete` (refus inchangé), le champ calculé `common_student_count` (calculé pour toute la liste en
  une requête groupée, pas une par ligne), et l'action « Supprimer les liens facultatifs » (liens
  automatiques à 0 élève commun, ôtés un par un par `delete`, qui revérifie). Une seule définition
  de « élève en commun » : la colonne, le filtre, l'action et le refus ne peuvent pas diverger.
- `StudentClassPartLink._check_coherence_when_active` (`student.py`) parcourt déjà, quand un élève
  entre dans une partie, ses **autres parties en cours**, pour refuser deux parties d'une même
  partition. La recréation du lien suit ce même parcours : pour chaque autre partie (forcément
  d'une autre partition), s'assurer que le lien existe, sinon le créer (paire remise dans l'ordre,
  « créé automatiquement »). Écrite après l'enregistrement du rattachement (surcharge de
  `create` / `update`), pas dans le `@constrains`, qui ne fait que vérifier.
- La classe d'un lien se lit déjà par ses parties (`ClassPart.division_id`, champ relié à la
  partition) ; le `division_id` stocké sur le lien ne sert qu'à porter la liste de l'onglet de la
  fiche Classe (`one2many`), et à imposer « même classe » à la création.

*Générique* : un `one2many` en liste intégrée dans une fiche, un champ calculé, une action de liste
qui ouvre un assistant sur la sélection (§ 15.AK) ; rien de propre à cet écran. *Plus tard* : ôter
un lien depuis la fenêtre de conflit du visualiseur, comme le mode diagnostic d'EDT. *Écarté le 31 décembre 2026 par l'utilisateur : ce n'est pas une bonne idée.*

**Réalisé le 30 décembre 2026 (lot 5)**, avec trois précisions (plan détaillé du lot 5) : le refus
« cours déjà placés ensemble » ne vaut que pour un lien **saisi à la main** (un lien recréé par une
inscription ne bloque pas un import) ; l'option de « Répartir les élèves dans les groupes » est
**décochée** par défaut ; l'action vit dans le menu « Actions » de la **liste** des classes (le
bouton ⚙ de sa barre d'outils), comme toute action sur une sélection.

## 5. Ce qu'EDT fait et que Skolastix ne fait pas encore

Versé dans `roadmap.md` § 3 à l'archivage (31 décembre 2026) :
- répartition des élèves : verrouillage d'un élève, validation finale de la répartition,
  caractéristiques par classe (redoublants, mixité, élèves exclus), raison affichée pour un élève
  non placé, proposition préparée par des professeurs habilités ;
- effectif maximum par structure hérité établissement → matière → MEF ;
- nombre de groupes corrigeable à la main (groupes de besoins, fiche 1628) ;
- « Nb. prof. supp. » sur un alignement (professeurs supplémentaires non encore désignés) ;
- saisie commune à plusieurs MEF d'un même niveau (« matières communes à au moins deux MEF ») ;
- sous-services d'un service de classe (« Détailler le service ») ;
- statuts d'enseignant en libellés libres, chacun rattaché à « définitif » ou « provisoire » ;
- colonne « durée par élève » dans la saisie des services.

## 6. Hors du champ

- Une base par année et la copie de base : [reflexion_annees_versions_edt_quotidien.md](../reflexion_annees_versions_edt_quotidien.md).
- Le moteur d'affectation des professeurs : [teacher-assignment-proposal.md](teacher-assignment-proposal.md).

## 7. Décisions

| N° | Question | Décision |
|---|---|---|
| 1 | Garder les retouches locales des services (P3) ? | **Décidé le 29 décembre 2026 : C, champ par champ, comme EDT**, avec les trois compléments (ne recopier que les champs modifiés, « Réinitialiser depuis le MEF » et colonne « Conforme au MEF », alignements traités en bloc) |
| 2 | Place d'« Élèves » dans Ressources (P2) ? | **Décidé le 29 décembre 2026 : après « Groupes »** |
| 3 | Réorganiser le menu par phase (P4) ? | **Décidé le 29 décembre 2026 : B + seuils dans l'assistant, 13 entrées** ; *ajusté le 30 décembre 2026 par la forme de la décision 4* : les seuils ne vont pas dans l'assistant mais dans l'écran « 1. Besoins › Groupes de spécialité », et « ▶ Générer les groupes de spécialité » devient « 2. Élèves › ▶ Répartir les élèves dans les groupes » — **14 entrées** (figure 5) — menu par phase, les quatre tableaux croisés gardés séparés dans leur phase (éventuellement renommés selon leur usage), « Seuils de spécialité » remplacé par l'écran « Groupes de spécialité » ; fusion des tableaux croisés écartée |
| 4 | Groupes de spécialité et classes (P6) ? *Reformulée le 30 décembre 2026 : même EDT n'affecte les élèves aux groupes qu'une fois dans leurs classes ; seule la structure des groupes se fait avant.* | **Décidé le 30 décembre 2026 : B, deux temps comme EDT** — (1) structure des groupes et leurs services, à partir des vœux et des seuils, avant les classes (besoins chiffrés dans le TRMD dès la phase 1, plus de service de classe pour une spécialité) ; (2) élèves répartis dans les groupes après l'affectation aux classes (parties de classe créées alors). P1 (bug C7) est réalisé dans le même lot 4, comme exigence de la nouvelle action « ▶ Créer les groupes ». Le critère « parcours de spécialités » dans l'affectation aux classes (option A) peut s'y ajouter. Groupes sans classes (C) écartés. **Forme décidée le 30 décembre 2026 : écran puis assistant** — écran de travail « 1. Besoins › Groupes de spécialité » (seuils modifiables dans la ligne, groupes, besoin, Actions › ▶ Créer les groupes) puis assistant « 2. Élèves › ▶ Répartir les élèves dans les groupes » (figure 9) ; effectif max proposé pour une spécialité sans seuil : **un réglage** (35 au départ) ; seuil laissé vide : **spécialité ignorée et signalée** |
| 5 | Dotation et provisoires modifiables dans le TRMD (P5) ? | **Décidé le 30 décembre 2026 (après réexamen) : dotation oui, moyens provisoires non.** La dotation se saisit dans le panneau de dotation de l'écran « TRMD et dotation » (décisions 9 à 13) ; le TRMD est entièrement en consultation ; les moyens provisoires se saisissent dans Ressources › Enseignants (enseignant « provisoire » et ses heures par discipline), avec des liens génériques depuis le TRMD : « Ouvrir la fiche » sur chaque ligne des fenêtres « N éléments », « Ouvrir dans l'écran Enseignants » en pied de fenêtre (figure 8, lot 6), et une action de ligne qui renvoie une ouverture calculée par le serveur |
| 6 | Que devient la dotation par discipline (`TrmdBudget`) ? *Reformulée le 30 décembre 2026* : c'est la **ventilation validée** de la DHG (TRM, EPP), contrôlée par STS-web (C9, correction). | **Décidé le 30 décembre 2026 : ne rien changer pour l'instant, et laisser la saisie dans la fiche Discipline** (pas de retrait du bloc « Budgets TRMD »). Cible pour plus tard, avec l'encadré de DHG et le TRMD par établissement (décisions 9 à 13, C11), qui touchent les mêmes calculs : **la ventilation s'affiche dans le panneau de dotation en haut à droite, pas dans le TRMD** (précisé le 30 décembre) — lignes « Ventilé » (Σ `TrmdBudget` de l'établissement) et « Reste à ventiler », voir « DHG et ventilation » sous P5 ; un point à traiter signale une somme ventilée au-delà de la DHG (l'« écart TRMD » de STS-web) ; le point à traiter par discipline existant (« HSA nécessaires au-delà des HSA allouées », le contrôle des HSA par discipline de STS-web) reste, calculé établissement par établissement. Le TRMD lui-même n'ajoute pas de colonne. Défauts connus en attendant : HSA additionnées sur tous les établissements, heures postes et postes non lus. **DHG et ventilation ne sont pas deux sources d'une même vérité** (examiné le 30 décembre) : voir « DHG et ventilation » sous P5. |
| 7 | Désactiver un service (P9) ? | **Décidé le 30 décembre 2026 : non, pas d'état « désactivé »** (trop de lecteurs à filtrer, risque d'incohérence, nouvel état à expliquer). Un enseignement non ouvert dans une classe se met à **0 h** (retouche locale conservée, décision 1 ; « Réinitialiser depuis le MEF » la rétablit) ; deux retouches d'affichage dans `ui.json` : ligne d'un service à 0 h grisée, « Services sans enseignant » limité aux services qui ont des heures ; une phrase dans le guide. « Exclure de la remontée STS » reste indépendant |
| 8 | Ordre de réalisation | **Décidé le 30 décembre 2026 : six lots, voir la section 8, « Plan de réalisation »** (lot 1 réalisé le 30 décembre 2026 : C13 et C14) |
| 9 | Panneau de dotation de l'écran « TRMD et dotation » (P5) : où calculer ? | **Décidé le 29 décembre 2026 : modèle de synthèse transitoire (B)**, les 3 valeurs saisies rangées sur l'établissement |
| 10 | Unité des IMP dans l'encadré (P5) ? | **Décidé le 29 décembre 2026 : en heures**, comme la colonne IMP actuelle du TRMD |
| 11 | Montage de l'écran TRMD + dotation (P5) ? | **Décidé le 29 décembre 2026 : montage S2** (liste des établissements, fiche de dotation, TRMD de l'établissement choisi), disposé en panneaux imbriqués (décision 13) ; sélecteur d'établissement global écarté |
| 12 | Avec un seul établissement, sélectionner d'office l'unique ligne du haut (P5) ? | **Décidé le 29 décembre 2026 : oui, par un mécanisme entièrement générique** (toute liste principale qui pilote d'autres panneaux et n'a qu'une ligne) |
| 13 | Disposition de l'écran TRMD + dotation (P5) ? | **Décidé le 29 décembre 2026 : panneaux imbriqués** (figure 2 bis) ; l'imbrication de panneaux devient une évolution générique du cadre d'écrans |
| 14 | Depuis le TRMD, ouvrir et modifier la fiche d'un enseignant, d'un service ou d'une répartition listés derrière « N éléments » ? | **Décidé le 29 décembre 2026 : non, consultation seule, comme EDT** — pas de modification dans la fenêtre ; on ouvre la fiche ou l'écran Enseignants pour modifier (« Ouvrir la fiche », « Ouvrir dans l'écran Enseignants », décision 5 revue le 30 décembre, lot 6) |
| 15 | Voir et ôter les liens entre parties de classe (P10) ? | **Décidé le 30 décembre 2026 : complet** — onglet « Liens entre parties » dans la fiche Classe (ajouter, ôter, champ calculé « Élèves en commun », `common_student_count`), action « Supprimer les liens facultatifs », lien recréé quand un élève entre dans les deux parties, règles d'ajout de P10. **Contrôle des liens au placement à la main : oui, premier lot (C13, décision 8), réalisé le 30 décembre 2026** |

## 8. Plan de réalisation

Ordre décidé le 30 décembre 2026 (décision 8). Chaque lot suit le cycle du projet : la règle dans
`spec.md` (et `architecture.md` pour un mécanisme générique), puis le code et ses tests, une
vérification dans le navigateur quand l'écran change, un commit par étape testée.

| Lot | Contenu | Décisions et propositions | Dépend de | État |
|---|---|---|---|---|
| 1. Intégrité du placement et vue des classes | Le placement à la main raisonne en parties de classe : classe entière contre groupe, même groupe, même partie, parties liées refusés ; enfants alignés d'un cours composé acceptés ensemble. La vue d'une classe et l'impression de son emploi du temps montrent aussi les cours de ses groupes et de ses parties. | C13, C14 ; décisions 8 et 15 (contrôle au placement) | — | **Réalisé le 30 décembre 2026** (commits `a56c056a`, `debb3437`, `1f025423`) |
| 2. Menu et rangement | Menu de la pré-rentrée par phase (1. Besoins, 2. Élèves, 3. Équipes, 4. Cours), tableaux croisés rangés dans leur phase, frise du tableau de bord dans le même ordre (MEF → Élèves → Services → Cours). « Élèves » dans Ressources, après « Groupes », avec Liste · Projets d'accompagnement · Aménagements. Services à 0 h : ligne grisée (`decorations`), « Services sans enseignant » limité aux services qui ont des heures, phrase du guide. Les entrées des spécialités restent celles d'aujourd'hui jusqu'au lot 4. | P2, P4 ; décisions 2, 3, 7 ; figure 5 | — | **Réalisé le 30 décembre 2026** (menu en quatre phases, Ressources › Élèves, services à 0 h grisés et hors du point à traiter, frise réordonnée ; Salles, Matériels et Aménagements déclarés directement dans Ressources) |
| 3. Recopie du MEF champ par champ | Modifier une ligne de MEF ne recopie que les champs modifiés, et seulement dans les services qui ne les ont pas retouchés ; alignements traités en bloc ; colonne « Conforme au MEF » ; action « Réinitialiser depuis le MEF ». Rend sûr le geste « mettre à 0 h » de la décision 7. | P3 (C2) ; décision 1 | — | **Réalisé le 30 décembre 2026** (recopie champ par champ, règle des alignements, colonnes « Services retouchés » et « Conforme au MEF », action « Réinitialiser depuis le MEF » dans Services par classe et Tous les services (alignements) ; le message après enregistrement prévu par P3 est remplacé par la colonne « Services retouchés », faute de mécanisme générique) |
| 4. Groupes de spécialité en deux temps | Écran « 1. Besoins › Groupes de spécialité » (seuils modifiables dans la ligne, vœux, groupes, besoin, créés ; Actions › « Créer les groupes », « Ajouter les spécialités demandées » ; réglage « Effectif max. d'un groupe de spécialité par défaut », 35 ; seuil vide : spécialité ignorée et signalée) ; assistant « 2. Élèves › Répartir les élèves dans les groupes ». Exigences de P1 : aucune ligne de MEF de spécialité ne crée de service de classe, relancer remplace groupes et services, test qui compte tous les services et cours. Protection des cours placés avant « Générer les cours » (P8). Menu ajusté (14 entrées). | P6, P7 (écarté ; son aller-retour réglé par « Ajouter les spécialités demandées »), P1 (bug C7), P8 ; décisions 3 (ajustée), 4 ; figures 5, 9 | 2 (menu), 3 (services) | Réalisé |
| 5. Liens entre parties de classe | Onglet « Liens entre parties » de la fiche Classe (`division_id` stocké sur le lien, champ calculé « Élèves en commun ») ; règles d'ajout (même classe, paire remise dans l'ordre, lien saisi marqué non automatique, refus si des cours des deux parties sont déjà placés ensemble) ; action « Supprimer les liens facultatifs », proposée aussi à la fin de « Répartir les élèves dans les groupes » ; lien recréé quand un élève entre dans deux parties non liées. | P10 (C12) ; décision 15 ; figure 10 | 1 (contrôle au placement), 4 (assistant de répartition) | Réalisé |
| 6. TRMD par établissement et dotation | Écran « TRMD et dotation » en panneaux imbriqués (liste des établissements, fiche de dotation, TRMD de l'établissement choisi) ; modèle de synthèse de la dotation, trois valeurs saisies sur l'établissement, IMP en heures ; sélection d'office d'une liste à une seule ligne (générique) ; imbrication de panneaux (générique) ; TRMD en consultation, liens « Ouvrir dans l'écran Enseignants » ; loupes du TRMD (colonnes, ouverture d'une fiche ou d'un écran depuis une ligne). | P5 (C3, C9, C11) ; décisions 5, 9 à 14 ; figures 2 bis, 4, 8 | 2 (entrée de menu) | Réalisé |

### Plan détaillé du lot 4 (30 décembre 2026)

*Réalisé le 30 décembre 2026, étape par étape (un commit chacune).*

Choix pris avec l'utilisateur au lancement du lot, après lecture des fiches 1628 et 393 d'Index :
- **EDT** garde la spécialité comme un service de MEF ordinaire (un par classe), aligne ces services
  et saisit le nombre de groupes dans « Prévision par matière » (le besoin compte les groupes) ; avant
  de générer les cours, Index conseille de **désactiver** ces services et de créer groupes et cours
  dans Emploi du temps › Spécialités, sans service. Skolastix suit la décision 4 (services de groupe
  qui portent le besoin) et la décision 7 (pas de désactivation) ;
- **ligne de MEF** : un champ « Service par classe » (oui par défaut). À non, aucun service de classe
  n'est créé pour cette ligne, ni pour les classes déjà rattachées ni pour une classe ajoutée plus
  tard ; « Créer les groupes » le met à non pour la spécialité ;
- **services de classe déjà créés** pour une spécialité (la démonstration en a 168) : **mis à 0 h**
  quand leur ligne passe à « pas de service par classe » — gardés, grisés, comptés nulle part,
  réversibles par « Réinitialiser depuis le MEF » ; c'est l'équivalent de la désactivation d'EDT ;
- **relancer « Créer les groupes »** sur une spécialité qui a déjà des groupes **remplace**, comme EDT
  (« les groupes et parties créés lors d'une génération précédente seront supprimés ») : l'aperçu
  annonce ce qui disparaît (groupes, élèves répartis, cours générés, dont placés), puis remplace après
  confirmation.

Étapes, un commit par étape testée :
1. *Ligne de MEF « Service par classe »* (`base_school`) : champ, génération sautée à la création
   d'une ligne ou d'un rattachement de classe, services existants mis à 0 h au passage à non.
2. *Écran « 1. Besoins › Groupes de spécialité »* : `SpecialtyGroupConfig` enrichi de champs calculés
   (vœux, groupes nécessaires et couverture, besoin en heures, groupes créés, liste des groupes —
   le lien seuil → groupes passe par les services de groupe, sans nouveau champ), seuils modifiables
   dans la ligne, détail des groupes ; action « Ajouter les spécialités demandées » et réglage
   « Effectif max. d'un groupe de spécialité par défaut » (35).
3. *Assistant « ▶ Créer les groupes »* sur la sélection : aperçu (groupes à créer, ce qui disparaît),
   création de groupes vides avec leur effectif prévu et un service chacun, sur la ligne de MEF de la
   spécialité passée à « pas de service par classe » ; remplacement à la relance. Exigences de P1 et
   test qui compte tous les services et cours.
4. *Assistant « 2. Élèves › ▶ Répartir les élèves dans les groupes »* : **l'ancien assistant « ▶ Générer
   les groupes de spécialité », transformé** (précisé le 30 décembre 2026 : on garde son choix du
   niveau, son aperçu, la création des parties de classe par classe et le nettoyage de la répartition
   précédente) ; il ne crée plus ni groupe ni service, il répartit les élèves dans les groupes créés à
   l'étape 3, sans dépasser leur effectif prévu. Élèves sans classe et spécialités sans groupe
   signalés ; option « Supprimer les parties restées vides » ; relancer remplace la répartition.
5. *Protection des cours placés (P8)* dans « ▶ Générer les cours » : les cours placés qui vont
   disparaître sont comptés et nommés, confirmation explicite.
6. *Menu et nettoyage* : « Groupes de spécialité » dans 1. Besoins (avant TRMD), « ▶ Répartir les élèves
   dans les groupes » dans 2. Élèves ; « Seuils de spécialité » retiré (fait à l'étape 2) ; documentation (spec.md, guide) et jeu de démonstration (seuils
   semés).

### Plan détaillé du lot 5 (30 décembre 2026)

*Réalisé le 30 décembre 2026, étape par étape (un commit chacune).*

Choix pris à la lecture du code, au lancement du lot :
- **`division_id` du lien** : une vraie clé vers la classe (la liste intégrée de la fiche Classe en a
  besoin), posée par `create` d'après les deux parties, qui doivent être de la même classe. Pas de
  champ calculé stocké : il donne un entier, pas une clé, et un lien ne se modifie jamais (une partie
  ne change pas de classe). Migration de `base_school` : remplir la colonne des liens existants ;
- **« créé automatiquement »** : le défaut du champ passe à non ; seule la création automatique (à la
  création d'une partie, et quand un élève entre dans deux parties non liées) le met à oui. Le champ
  n'est pas saisissable ;
- **refus « cours déjà placés ensemble »** : contrôlé pour les liens **saisis à la main** seulement.
  Un lien recréé parce qu'un élève entre dans les deux parties ne bloque pas cette inscription (un
  import SIECLE ne doit pas échouer pour un emploi du temps déjà placé) ; le conflit est alors signalé
  par le placement, comme tout conflit d'élèves.

Étapes, chacune testée et commitée à part :
1. *Modèle* : `division_id`, paire remise dans l'ordre, même classe imposée, défaut « créé
   automatiquement » à non ; une seule fonction « élèves en commun », appelée par `delete` (refus
   inchangé) et par le champ calculé `common_student_count` (calcul groupé pour une liste) ; refus de
   l'ajout si des cours des deux parties sont placés en même temps (extension de `timetable_base`) ;
   relation `Division.class_part_link_ids` ; migration.
2. *Onglet « Liens entre parties » de la fiche Classe* (Ressources › Classes) : liste intégrée
   (partie A, partie B, élèves en commun, créé automatiquement), parties proposées limitées à la
   classe ; la croix ôte, « + Ajouter » crée.
3. *Action « Supprimer les liens facultatifs »* (Ressources › Classes › Actions, sur la sélection) :
   assistant avec aperçu du nombre de liens par classe ; liens automatiques sans élève commun
   seulement. Proposée aussi en option, décochée, à la fin de « ▶ Répartir les élèves dans les
   groupes ».
4. *Le lien suit les élèves* : une inscription dans une partie recrée, s'il avait été ôté, le lien
   avec chaque autre partie de la classe où l'élève est inscrit.
5. *Documentation et clôture* : spec.md, guide, lot 5 marqué réalisé.

### Plan détaillé du lot 6 (30 décembre 2026)

*Réalisé le 30 décembre 2026, étape par étape (un commit chacune). Écarts : la grille de dotation
parle en heures décimales, comme EDT (le widget de durée, une liste faite pour un cours, ne convient
pas à plusieurs centaines d'heures) ; pas de sélection d'office sur téléphone (ouvrir la fiche la
ferait passer devant la liste) ; deux correctifs génériques trouvés en chemin — une fenêtre de liste
ignorait une colonne déclarée sur un champ calculé, et la colonne d'actions, figée à 40 px, coupait les
libellés des actions par ligne.*

Choix pris à la lecture du code, au lancement du lot :
- **TRMD par établissement** : une ligne par établissement et par discipline, pour les seules
  disciplines qui ont, dans cet établissement, un besoin, un enseignant ou une ventilation
  (`TrmdBudget`) — sans quoi chaque établissement listerait toutes les disciplines de la base, la
  plupart vides. Le besoin d'un établissement vient des services de ses MEF (`Mef.school_id`) ; ses
  moyens, des enseignants qui y sont rattachés (« Établissement principal ») ;
- **tableau de bord** : l'anneau et sa comparaison « HSA nécessaires / allouées » lisent la synthèse
  de dotation (`trmd_dotations`, DHG saisie) au lieu des `TrmdBudget` ; le point à traiter par
  discipline reste, calculé par établissement ;
- **la grille 3 × 4 d'EDT** : trois groupes titrés (Dotation, Besoins, Écart) de quatre champs,
  sans nouveau mécanisme de fiche (choix par défaut prévu sous P5).

Étapes, chacune testée et commitée à part :
1. *Panneaux imbriqués (générique)* : un panneau peut être un conteneur (`layout`, `panels`, sans
   composant) ; schéma et assemblage des `ui.json` récursifs ; `SplitPanel.vue` se rend lui-même
   pour un conteneur ; le contrôleur d'écran lit les panneaux à plat ; téléphone : un panneau à la
   fois, dans l'ordre aplati ; `architecture.md` et tests.
2. *Sélection d'office de l'unique ligne (générique, décision 12)* : une liste principale qui pilote
   un détail ou une fiche, qui n'affiche qu'une ligne et où rien n'est sélectionné, sélectionne
   cette ligne ; jamais juste après une désélection de l'utilisateur ; sans changer de panneau sur
   téléphone ; `architecture.md` et tests.
3. *Modèle* : DHG sur l'établissement (`dhg_total_minutes`, `dhg_hsa_minutes`, `dhg_imp_minutes`,
   extension de `timetable_preparation`) ; `TrmdLine.school_id` et TRMD par établissement ;
   modèle transitoire `TrmdDotation` (une ligne par établissement, 12 champs, dont 3 écrits sur
   l'établissement) ; tests ; spec.md.
4. *Écran « TRMD et dotation »* : panneaux imbriqués (établissements et dotation en haut, TRMD de
   l'établissement en bas) ; tableau de bord (anneau sur la dotation, point à traiter « HSA
   nécessaires au-delà de la DHG ») ; DHG semée par le jeu de démonstration.
5. *Loupes du TRMD* : colonnes déclarées des trois fenêtres (Besoins, Moyens définitifs, Moyens
   provisoires) ; action par ligne « Ouvrir la fiche » (`open` des `rowActions`, générique).
6. *« Ouvrir dans l'écran » (générique)* : bouton de pied des fenêtres de liste, sur les
   enregistrements listés ; une méthode appelée par une action peut renvoyer une ouverture
   (`{"open": {"resource", "ids" ou "domain"}}`).
7. *Documentation et clôture* : guide, lot 6 marqué réalisé.

**Reporté, hors lots** : la cible de la décision 6 (ventilation par discipline affichée dans le
panneau de dotation) ; ce qu'EDT fait et que Skolastix ne fait pas encore (section 5) — tous deux
versés dans `roadmap.md` § 3 à l'archivage.
