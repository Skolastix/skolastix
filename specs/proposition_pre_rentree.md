# Pré-rentrée : comprendre l'enchaînement et simplifier le menu — proposition

*Statut : **proposition en cours de travail, ouverte le 29 décembre 2026** (décisions prises : n° 1, 2,
3, 5, 9 à 14 ; rien n'est implémenté). Elle porte sur la rubrique **Pré-rentrée** du menu (module `timetable_preparation`,
`backend/app/modules/timetable_preparation/ui.json`), ses écrans et ses quatre assistants
(`wizards/`), et sur les règles de propagation MEF → services (`base_school/models/mef.py`,
`service.py`). Fonctionnel actuel : `spec.md`, « Menu de la pré-rentrée : un parcours guidé » et
§ 4 à 4octies ; guide : `user_doc/chef_etablissement_doc.md` § 6.*

*Point de départ : la rubrique a été écrite en s'inspirant du module **Prérentrée** d'EDT (Index
Éducation), mais on s'y perd. Ce document explique comment les écrans s'enchaînent, quand utiliser
lequel, le compare à EDT, liste ce qui rend le parcours confus (dont un bug, à corriger plus tard)
et propose des simplifications. Les décisions à prendre sont rassemblées en section 7.*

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
  [392 Élèves non affectés](https://docs.index-education.com/docs_fr/fr-sp-99-392.php).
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
| Boule verte : service désactivé | Aucun équivalent : un service ne se désactive ni ne se supprime |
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

Dotation (fiche Discipline), heures dues, ARE, statut provisoire et préférences d'affectation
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
[reflexion_annees_versions_edt_quotidien.md](reflexion_annees_versions_edt_quotidien.md).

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

État exact du modèle (vérifié le 29 décembre 2026) : ni l'établissement (`School`), ni les
réglages (`timetable_preparation/models/settings.py`) ne portent de DHG. La seule dotation est
`TrmdBudget` (établissement × discipline) : heures postes, HSA, postes (ETP) — **pas d'IMP**. Le
TRMD (`TrmdLine`) n'en lit que les HSA, pour le point à traiter « HSA au-delà de la dotation » et
l'anneau du tableau de bord ; les heures postes et les postes alloués ne sont lus nulle part. Sa
colonne « IMP » est un **besoin**, la somme des missions particulières des enseignants, sans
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

## 4. Propositions

### P1. Corriger le double comptage des spécialités (C7)

- La ligne de MEF créée pour une spécialité ne crée **aucun** service de classe ; ou, si l'on garde
  P6, elle porte le besoin prévisionnel et l'assistant la **remplace** par les services de groupe.
- Un nouveau lancement **remplace** les services de groupe de la matière et du niveau, au lieu
  d'en ajouter.
- Un test compte **tous** les services et les cours générés.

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
- **une action « Revenir au MEF »** sur une sélection de services (B et C), pour retrouver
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
(`is_synced_with_mef_service` affiché, action « Revenir au MEF ») à la réalisation.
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

| Sous-groupe | B. Par phase (14 entrées) | B + P7, moins d'entrées (11) | Étape portée (pastille) |
|---|---|---|---|
| 1. Besoins (nov. – mars) | MEF · Services par classe · Tous les services (alignements) · Heures par discipline / MEF · Répartitions par discipline / division · TRMD et dotation | MEF · Services par classe · Tous les services (alignements) · Contrôle des besoins · TRMD et dotation | MEF |
| 2. Élèves (juin) | Élèves à regrouper / séparer · ▶ Affecter les élèves aux classes · Seuils de spécialité · ▶ Générer les groupes de spécialité | Élèves à regrouper / séparer · ▶ Affecter les élèves aux classes · ▶ Générer les groupes de spécialité (seuils dans l'assistant) | Élèves |
| 3. Équipes (juillet) | ▶ Affecter les professeurs · Heures par professeur / division · Professeurs par discipline / division | ▶ Affecter les professeurs · Contrôle des équipes | Services (services pourvus) |
| 4. Cours (juillet) | ▶ Générer les cours | ▶ Générer les cours | Cours |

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

### P5. Ramener la saisie de la campagne dans la rubrique (C3)

- Dotation et moyens provisoires **modifiables depuis le TRMD** (comme EDT), la fiche Discipline
  gardant la dotation en consultation ou en saisie.
- Un écran « Enseignants (pré-rentrée) » en liste modifiable, avec les colonnes de la campagne :
  disciplines, heures dues, ARE, statut, HSA maximum — ou au moins un lien vers les fiches.
- **Dotation globale de l'établissement** (C9), comme EDT : un encadré dans le TRMD (heures
  globales, HSA, IMP ; heures postes déduites), comparé au besoin total. **Une DHG par
  établissement** de la base (C11) : le TRMD se lit établissement par établissement (choix de
  l'établissement en tête de l'écran, ou regroupement par établissement), et l'encadré montre la
  DHG de l'établissement choisi. La dotation par
  discipline devient facultative, ou disparaît (décision 6).

#### L'encadré « Gestion de la dotation » sous le TRMD

Proposé le 29 décembre 2026, sur le modèle de la capture de la fiche 389 (étape 4, point 3).
L'écran TRMD passe en panneaux empilés (`layout: "HORIZONTAL"`, `architecture.md` § « Panneaux
empilés ») : la liste du TRMD en haut, une fiche en bas qui reprend la grille d'EDT, trois lignes
et quatre colonnes, soit **12 champs : 3 saisis, 9 calculés**.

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
| **S1. Regroupement + liste annexe** (recommandé) | TRMD **regroupé par établissement** (`groupBy: ["school_id"]`, déplié), sous-totaux par établissement | **Liste annexe** des `TrmdDotation` (`role: "detail"` sans filtre) : une ligne par établissement, 12 colonnes sous trois sur-en-têtes (Dotation, Besoins, Écart), les 3 cellules saisies modifiables dans la ligne (`editableInline`) | Un groupe, une ligne : rien à cliquer | Tout est visible d'un coup |
| S2. Maître / détail / fiche | Liste maître des `TrmdDotation` (une ligne par établissement) | TRMD en détail filtré sur l'établissement (`filterFromMasterField`), puis fiche de la dotation choisie (3 groupes de 4 champs, la grille d'EDT) | Il faut cliquer la ligne : une liste maître ne sélectionne pas d'elle-même sa première ligne | Un établissement à la fois, trois panneaux |
| S3. Filtre | TRMD avec un filtre « Établissement » | Fiche unique de la dotation | Le filtre est inutile | La fiche ne suit pas le filtre : ne convient pas |

S1 n'utilise que des mécanismes livrés, ne demande aucun clic, et montre la dotation d'une cité
scolaire entière ; il perd seulement la disposition exacte d'EDT (lignes Dotation / Besoins / Écart),
remplacée par trois sur-en-têtes de colonnes. S2 garde la grille d'EDT au prix d'un clic.

**Décidé le 29 décembre 2026 (décision 11) : S2, en trois panneaux empilés** — la liste des
établissements (très peu haute, une ligne par établissement, avec ses chiffres clés), le TRMD de
l'établissement choisi, la fiche de sa dotation ; changer la ligne du haut recharge les deux
panneaux du bas. Montage :

| Panneau | Composant | Ressource | Lien |
|---|---|---|---|
| Haut : établissements | `GenericList` (liste principale) | `trmd_dotations` | — |
| Milieu : TRMD | `GenericList`, `role: "detail"` | `trmd_syntheses` | `filterFromMasterField: "school_id"`, `filterByField: "school_id"` |
| Bas : dotation | `GenericForm` | `trmd_dotations` | l'enregistrement choisi en haut (fonctionnement liste + fiche) |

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
générique du cadre d'écrans, documentée dans `architecture.md` (section « Panneaux empilés ») et
couverte par des tests du frontend.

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
  pour plus tard, si d'autres saisies arrivent dans le TRMD.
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
- **la dotation par discipline** (`TrmdBudget`) : supprimée, ou gardée facultative (décision 6) ;
  le tableau de bord (anneau, « HSA nécessaires / allouées », point à traiter des HSA) lirait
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
  en donnent une version proche sans nouveau mécanisme.

**Maquettes** ([proposition_pre_rentree/](proposition_pre_rentree/) : `maquettes.html` et les
images `p1` à `p4`, qu'on recapture avec `node specs/proposition_pre_rentree/capture.mjs` ; les
« aujourd'hui » sont des captures de l'écran réel, base de démonstration, 1280 × 800 ; « demain »
est dessiné à la même échelle avec des valeurs illustratives ; le texte prime sur le dessin) :

| Image | Contenu |
|---|---|
| [p1-aujourdhui.png](proposition_pre_rentree/p1-aujourdhui.png) | Le TRMD actuel (début et fin du tableau), les « Budgets TRMD » de la fiche Discipline, l'anneau du tableau de bord |
| [p2-demain.png](proposition_pre_rentree/p2-demain.png) | Montage S2 (décision 11) : les établissements en haut, le TRMD de l'établissement choisi au milieu, sa dotation en bas |
| [p2b-demain-imbrique.png](proposition_pre_rentree/p2b-demain-imbrique.png) | Variante à panneaux imbriqués : établissements et dotation côte à côte en haut, TRMD en bas (décision 13) |
| [p3-edt.png](proposition_pre_rentree/p3-edt.png) | L'équivalent EDT redessiné, avec le renvoi à chaque capture de la base de connaissance |
| [p4-modele.png](proposition_pre_rentree/p4-modele.png) | Le modèle de données, avant et après |
| [p5-menu.png](proposition_pre_rentree/p5-menu.png) | Le menu de la pré-rentrée : aujourd'hui, par phase (B), par phase avec moins d'entrées (B + P7) |
| [p6-tableaux-croises.png](proposition_pre_rentree/p6-tableaux-croises.png) | P7 : les quatre tableaux croisés actuels, puis « Contrôle des besoins » avec son choix de vue |
| [p7-seuils.png](proposition_pre_rentree/p7-seuils.png) | P7 : « Seuils de spécialité » et l'assistant actuels, puis l'assistant avec les seuils dans sa première étape |

Les captures d'Index Éducation ne sont pas recopiées dans le dépôt (elles appartiennent à Index,
et le dépôt est public) : la figure 3 en reprend la structure et renvoie à la fiche 389, étape 4,
points 2 à 4.

![Demain : établissements, TRMD et dotation (montage S2)](proposition_pre_rentree/p2-demain.png)

**Changements du modèle de données** (si la décision 6 retient l'option 1) :

| Objet | Aujourd'hui | Demain |
|---|---|---|
| `School` | — | **+ 3 colonnes**, ajoutées par `timetable_preparation` (extension `SchoolPreparation`, comme `SchoolTimetable`) : `dhg_total_minutes`, `dhg_hsa_minutes`, `dhg_imp_minutes` — les seules données stockées nouvelles |
| `TrmdDotation` | — | **Nouveau modèle transitoire**, une ligne par établissement : `school_id`, `dotation_total/_hp/_hsa/_imp`, `need_total/_hp/_hsa/_imp`, `gap_total/_hp/_hsa/_imp`, `hsa_over_dhg`. Ses 3 champs saisis sont lus et écrits sur `School` (patron de la page Réglages) |
| `TrmdLine` | Une ligne par discipline, toute la base | **+ `school_id`** : une ligne par établissement × discipline ; `allocated_hsa_duration_minutes` et `hsa_over_budget` passent à `TrmdDotation` |
| `TrmdBudget` | Établissement × discipline : `allocated_hp`, `allocated_hsa`, `allocated_posts` | **Supprimé** (table `trmd_budgets`), avec la relation `Discipline.trmd_budgets` et son bloc dans la fiche Discipline |
| Tableau de bord | Anneau et « HSA nécessaires / allouées » sur `trmd_syntheses` + `TrmdBudget` ; point à traiter par discipline | Lit `TrmdDotation` ; point à traiter « Établissements dont les HSA nécessaires dépassent la DHG » |
| Mise à niveau | — | Migration du module : ajout des 3 colonnes, reprise possible de la somme des HSA de `TrmdBudget` par établissement comme valeur de départ, puis suppression de la table ; `init_demo.py` sème la DHG |

### P6. Les spécialités en deux temps (C5)

1. **Besoins** : le nombre de groupes par spécialité et par niveau (saisi, ou calculé depuis les
   vœux et les seuils) alimente les services prévisionnels et donc le TRMD.
2. **Groupes** : l'assistant crée les groupes depuis les vœux et **remplace** ces services
   prévisionnels par les services de groupe.

Question ouverte : faut-il, comme EDT, générer les groupes sans élèves dans les classes
(décision 4) ?

### P7. Moins d'entrées (C8)

- Seuils de spécialité dans la première étape de l'assistant (tableau modifiable).
- Les tableaux croisés regroupés deux à deux (un écran « Contrôle des besoins », un écran
  « Contrôle des équipes »), avec un choix des lignes, colonnes et contenu des cases.
- ~~« Liste des services » gardée comme écran ouvert par le tableau de bord, sans entrée de menu~~ :
  remplacé par « Tous les services (alignements) », qui garde son entrée (P4, mis à jour).

Avec P4 et P7, on passe de quinze entrées à une dizaine.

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
  spécialité » quitte le menu. À vérifier à la réalisation : une liste modifiable dans une étape
  d'assistant (les étapes sont des `GenericForm`, qui portent déjà des listes intégrées).

**Réévaluation du 29 décembre 2026 (générique, compréhension, pratique d'EDT).**

*Faisabilité générique.*
- **Vues du tableau croisé** : rien n'existe aujourd'hui (`pivotConfig` est fixe). Il faudrait une
  évolution de `GenericPivot` : liste de vues nommées, boutons de choix, vue retenue dans l'adresse,
  sélection remise à zéro au changement de vue. Générique, coût modeste.
- **Seuils dans l'assistant** : les briques existent. Une étape d'assistant est un `GenericForm`, qui
  sait porter une liste intégrée modifiable ; le mécanisme `@onchange` (façon Odoo, sur un
  brouillon, `base.py`) recalcule « Groupes » à chaque saisie ; un `TransientModel` peut écrire
  ailleurs en surchargeant `update`, comme la page Réglages (`SystemSettingsForm.update`). Reste à
  vérifier : les lignes d'une spécialité qui n'a pas encore de seuil (à créer à l'enregistrement de
  l'étape).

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
par phase B, moins « Seuils de spécialité » (13 entrées). La figure 5 le montre en colonne B, sans
la ligne « Seuils de spécialité ».

**Recommandation révisée** : garder les quatre tableaux croisés séparés, rangés dans leur phase
(B), éventuellement renommés par leur usage ; ne retenir de P7 que les seuils dans l'assistant.
Menu recommandé : B moins « Seuils de spécialité », soit 13 entrées. Les vues du tableau croisé
restent une piste si un jour deux tableaux répondent à la même question avec des variantes.

### P8. Protéger les cours déjà placés (C6)

Avant de générer, l'assistant compte et nomme les cours **placés** qui vont disparaître, et
demande une confirmation explicite. Pas de génération par niveau : Index lui-même recommande une
génération en une fois.

### P9. Désactiver un service (C10)

Un service (ou une ligne de MEF) peut être **désactivé** : il reste visible, grisé, mais ne compte
ni dans les besoins ni dans la génération des cours. Utile pour le CNED, et pour les spécialités
(P6) : on garde le chiffrage sans générer de cours en classe entière. Le découpage en sous-services
(« Détailler le service ») est noté en section 5, à plus long terme.

## 5. Ce qu'EDT fait et que Skolastix ne fait pas encore

À verser dans `roadmap.md` § 3 une fois tranché :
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

- Une base par année et la copie de base : [reflexion_annees_versions_edt_quotidien.md](reflexion_annees_versions_edt_quotidien.md).
- Le moteur d'affectation des professeurs : [archive/teacher-assignment-proposal.md](archive/teacher-assignment-proposal.md).

## 7. Décisions à prendre

| N° | Question | Options |
|---|---|---|
| 1 | Garder les retouches locales des services (P3) ? | **Décidé le 29 décembre 2026 : C, champ par champ, comme EDT**, avec les trois compléments (ne recopier que les champs modifiés, « Revenir au MEF » et colonne « Conforme au MEF », alignements traités en bloc) |
| 2 | Place d'« Élèves » dans Ressources (P2) ? | **Décidé le 29 décembre 2026 : après « Groupes »** |
| 3 | Réorganiser le menu par phase (P4) ? | **Décidé le 29 décembre 2026 : B + seuils dans l'assistant, 13 entrées** — menu par phase, les quatre tableaux croisés gardés séparés dans leur phase (éventuellement renommés selon leur usage), « Seuils de spécialité » intégré à l'assistant ; fusion des tableaux croisés écartée |
| 4 | Groupes de spécialité sans élèves dans les classes (P6) ? | Oui, comme EDT / Non, élèves d'abord |
| 5 | Dotation et provisoires modifiables dans le TRMD (P5) ? | **Décidé le 29 décembre 2026 : oui.** La dotation dans l'encadré (décisions 9 à 13) ; les moyens provisoires dans la colonne R du TRMD, dont la saisie crée ou met à jour un enseignant « provisoire » de la discipline, comme les blocs de moyens provisoires d'EDT (détail à spécifier) |
| 6 | Dotation saisie une fois par établissement de la base, TRMD lu établissement par établissement (P5, C9, C11) ? | Oui, la dotation par discipline disparaît (1, recommandé) / Oui, la dotation par discipline reste une ventilation facultative, la DHG faisant foi (2) / Non, la DHG est la somme des dotations par discipline (3) |
| 7 | Désactiver un service (P9) ? | Oui / Non |
| 8 | Ordre de réalisation | P1 d'abord, puis le reste |
| 9 | Encadré de dotation sous le TRMD (P5) : où calculer ? | **Décidé le 29 décembre 2026 : modèle de synthèse transitoire (B)**, les 3 valeurs saisies rangées sur l'établissement |
| 10 | Unité des IMP dans l'encadré (P5) ? | **Décidé le 29 décembre 2026 : en heures**, comme la colonne IMP actuelle du TRMD |
| 11 | Montage de l'écran TRMD + dotation (P5) ? | **Décidé le 29 décembre 2026 : S2 en trois panneaux empilés** (établissements, TRMD, dotation) ; sélecteur d'établissement global écarté |
| 12 | Avec un seul établissement, sélectionner d'office l'unique ligne du haut (P5) ? | **Décidé le 29 décembre 2026 : oui, par un mécanisme entièrement générique** (toute liste principale qui pilote d'autres panneaux et n'a qu'une ligne) |
| 13 | Disposition de l'écran TRMD + dotation (P5) ? | **Décidé le 29 décembre 2026 : panneaux imbriqués** (figure 2 bis) ; l'imbrication de panneaux devient une évolution générique du cadre d'écrans |
| 14 | Depuis le TRMD, ouvrir et modifier la fiche d'un enseignant, d'un service ou d'une répartition listés derrière « N éléments » ? | **Décidé le 29 décembre 2026 : non, consultation seule, comme EDT** ; seule saisie dans le TRMD : les moyens provisoires (décision 5) |
