[Architecture technique](../architecture.md) › § 34

## 34. Jeu de démonstration : la cité scolaire Claude Bernard

`python -m backend.app.demo.init_demo` (`backend/app/demo/`) crée une base réaliste, d'une taille
d'établissement réel, **par les chemins de l'application elle-même** autant que possible : les
assistants d'import STS-web et SIECLE, l'ORM pour les cours. Refondu le 2026-12-28 ; l'ancien jeu,
écrit à la main en SQL brut, comptait 3 classes de collège et 36 élèves.

### A. Le collège : les fichiers d'exemple « exemple2 »

`data/college_0750001A/` (voir son `README.md`) : Collège Claude Bernard, RNE `0750001A`,
2026-2027 — 20 classes dont une section sportive et une section musique par niveau, 60
enseignants, 24 matières aux codes nationaux, 500 élèves et 1 000 responsables, 507 séances
placées dont 36 groupes (barrettes de langues, groupes de section).
- `sts_imports.py` appelle `WizardStsImport` puis `WizardElevesImport` comme le formulaire, et
  tranche les deux points de l'étape « Correspondances » : niveau des MEF de section (quatre
  premiers chiffres du code), discipline des matières qu'aucun enseignant ne porte.
- `emp_sts_courses.py` lit le fichier montant `emp_sts` (que l'application exporte mais n'importe
  pas) : une séance = un `Course` placé ; un groupe de barrette (`6LV1.ALL1`) prend dans chaque
  classe une partie de la partition de sa barrette (`LV1`), les parties d'une partition étant
  disjointes — les langues d'une barrette se tiennent au même moment ; un groupe d'une seule classe
  (`6E2.HANDB`) a sa propre partition ; les élèves rejoignent la partie de leur langue (options
  SIECLE) ou de leur MEF de section ; les enseignants sont aussi rattachés aux services.
- Écarts avec exemple2 : `emp_sts` **régénéré** (copie adaptée de `generer_emp_sts.py`) pour
  qu'une matière n'ait lieu qu'une fois par jour pour une classe — le placement d'origine violait
  37 fois la règle par défaut ; **codes de groupe sans le point** (`6LV1ALL1`), l'application
  limitant un nom de groupe STS à 8 caractères (`sts_naming.py`).
- Résultat : emploi du temps faisable (0 au niveau dur hors les deux cours d'élèves détachés,
  laissés à placer).

### A bis. Les barrettes en cours composés (collège et lycée)

Les groupes d'une même barrette — même niveau, même famille : `6LV1.*`, `5LV2.*`, `1S2.*`, `TOP.*` —
ont lieu en même temps. Après la création des cours, `emp_sts_courses.py::_group_barrettes` fait de
chaque séance simultanée un **cours composé** dont ces cours sont les enfants (cinématique
« bottom-up » de la spec, `Course.group_into_complex_course`), avec un nom saisi (« Barrette LV1 6e »,
« Barrette LV2 2nde », « Barrette spécialités S2 1re », « Barrette options Tle ») :
- **collège** : les cours placés d'un même créneau, d'une même semaine et d'une même durée. Ils sont
  retirés de la grille le temps du regroupement, puis le cours composé est placé sur leur créneau et
  ses enfants l'y suivent : l'emploi du temps placé est inchangé, cours par cours. 22 cours composés
  (LV1 de la 6e à la 3e, LV2 de la 5e à la 3e) ;
- **lycée** : la k-ième séance de chaque groupe, dans l'ordre du fichier ; une séance sans pendant
  reste un cours simple. 20 cours composés non placés (LV2 par niveau, spécialités S1 à S3 et T1-T2,
  options), que le placement automatique place d'un bloc ;
- un cours n'entre dans une séance que si son enseignant n'y est pas déjà : deux enfants d'un même
  cours composé ont lieu en même temps. Au lycée, quelques groupes restent ainsi en cours simples (un
  enseignant d'espagnol pour plusieurs groupes de la même barrette, par exemple).

`init_demo.py` ne compte que les cours réels (`is_composed = FALSE`) pour les matières enseignées,
les budgets TRMD et les besoins de salle.

**La moitié laissée non décomposée** (2027-01-01, étape 5 bis d'`init_demo.py`,
`emp_sts_courses.py::leave_half_undecomposed`). Un import d'EDT donne beaucoup de cours composés
« non précisés » ; la démonstration montre donc les deux états. Dans chaque barrette (même nom),
une séance sur deux à partir de la deuxième redevient **un seul cours** qui garde toutes les
ressources de ses séances (enseignants, groupes, parties de classe, créneau au collège), sans
séance : plusieurs professeurs, pas de co-enseignement, donc « Non décomposé » (D7,
`proposition_decomposition_cours.md`). Quand une barrette a un nombre impair de séances, sa dernière
l'est aussi une fois sur deux, d'une barrette à la suivante. Résultat : 11 sur 22 au collège, 10 sur
20 au lycée, et chaque sorte de barrette (LV1, LV2, options, spécialités 1re et Tle, de 1 h à 2 h)
garde au moins une séance décomposée et une non décomposée. Faite après les étapes 4 et 5 : les
matières des enseignants, les budgets et les besoins de salle sont lus sur les séances ; le cours
non décomposé reçoit la **somme** des besoins de salle de ses séances (deux séances en labo de
physique : deux labos). Ces cours sont signalés « à décomposer » (pastille, tuile du tableau de
bord) ; le placement automatique les place d'un bloc, comme les cours composés. Tests :
`backend/tests/test_demo_barrettes.py`.

### B. Le lycée : mêmes fichiers, construits

`data/lycee_0750002B/` (voir son `README.md`) contient les mêmes quatre fichiers pour le Lycée
Claude Bernard (`0750002B`), lus et importés comme ceux du collège. Ils sont construits par
`generer_lycee.py`, rangé dans le même dossier : il clone les éléments des fichiers du collège, à
graine fixe, et réécrit les mêmes fichiers à chaque lancement (`python3 generer_lycee.py`). 13 classes de la voie générale (5 secondes, 4 premières, 4 terminales, 35 élèves),
455 élèves venus en majorité de 3e du collège, 29 enseignants aux services de 12 à 20 h,
horaires officiels de la réforme du lycée :
- tronc commun en classe entière, anglais (langue A) compris ; EMC une heure par quinzaine ;
- langue B (espagnol, allemand, italien) en barrette par niveau ;
- spécialités en barrettes, une par élève et par barrette, chacune offerte dans une seule
  barrette : trois de 4 h en première, deux de 6 h en terminale ; maths expertes ou
  complémentaires dans une barrette d'options de terminale ;
- un groupe de barrette réunit les élèves de classes voisines, 36 au plus (nom de 8 caractères :
  `1S1MATH1`) ;
- **318 cours non placés** : son `emp_sts_0750002B_2026.xml` n'a ni `JOUR` ni `HEURE_DEBUT` —
  extension propre à la démonstration. Le lycée est un vrai problème pour le
  placement automatique.

### C. Ce que les fichiers ne portent pas

Ajouté par `init_demo.py` par-dessus les imports : réglages (année, récréations, demi-pension dans
la pause méridienne), semestres, alternances et vacances, calendrier des semaines, couleurs et
spécialités des matières, matières enseignées et préférée de chaque enseignant, budgets TRMD (heures
des cours par discipline), personnels non enseignants, un vœu « Indisponible » par établissement
(sur un créneau où l'enseignant n'a pas cours), deux élèves de 6e sans classe, salles et groupes de
salles (ci-dessous), deux sites à 10 minutes,
élèves détachés (ULIS en 6E1 avec AESH, UPE2A en 6E2), six contraintes « élèves à regrouper / à
séparer » (Pré-rentrée › Élèves), toutes respectées par la répartition importée : en 6e, des jumeaux
séparés, l'élève ULIS avec un nouvel inscrit (l'assistant d'affectation le met en 6E1) et l'autre
nouvel inscrit loin d'une des jumelles ; trois élèves de 5e à disperser, un tutorat en 4e, trois
sportifs de 1re,
sept contraintes entre matières aux vrais codes, compte `demo@skolastix.app`.

**Salles et groupes de salles.** Insérés en SQL brut : `add_room` écrit aussi la table d'arbre
(`classroom_closure`) de chaque salle, sa ligne réflexive comprise, que l'ORM écrirait de lui-même.
- **Collège** : « Salles banalisées » (22 salles), demandées par tous les cours sauf sciences,
  technologie, arts, musique et EPS ; « Salles de sciences du collège », avec « Salles de physique-chimie » et
  « Salles de SVT » (4 salles chacune), demandées par les cours de ces matières. Ces tailles suivent
  l'emploi du temps placé du fichier `emp_sts` (jusqu'à 19 cours ordinaires, 4 de physique-chimie et 4
  de SVT en même temps) : la capacité des groupes est respectée et l'attribution des salles du collège
  se fait entièrement (372 besoins, vérifié le 2026-12-29). Technologie, arts, musique et EPS ont une
  salle chacune, sans besoin déclaré : plusieurs de ces cours ont lieu en même temps.
- **Lycée** : 15 salles banalisées sans besoin ; « Salles de sciences », avec « Labos de SVT »,
  « Labos de physique-chimie » et « Salles informatique » (4 salles chacune), demandées par les cours
  de ces matières (cours non placés : rien à respecter).

Abandonnés faute d'équivalent dans les fichiers : le cours composé « Pôle Sciences »,
l'alignement des maths de 6e, les seuils de l'assistant des groupes de spécialité (les groupes du
lycée existent déjà).

### D. Ce que la démonstration a révélé

- **Un défaut de l'import SIECLE** : deux villes homonymes sans code postal (les arrondissements de
  Paris, créés depuis le seul code INSEE de l'établissement d'origine) tombaient sous la règle
  d'unicité nom + code postal et faisaient échouer l'import. La règle tient désormais compte du code
  INSEE (`base_school_french/models/ref_city.py`).
- **Un défaut de l'assistant des groupes de spécialité** : son volume par défaut était inversé
  (6 h en première, 4 h en terminale au lieu de 4 h et 6 h).
- **Une lenteur du solveur sur un lycée réel** : le placement des 318 cours du lycée calait vers 85
  cours en 300 s. Mesuré en retirant une fonction à la fois, les règles de matière dominaient
  (46 cours placés en 60 s avec elles, 215 sans) ; corrigé (§ 26.L, « Suite, avec des règles
  saisies ») : le lycée est placé, faisable, en 75 s. La demi-pension, les sites, les liens entre
  parties de classe et les besoins en labos pèsent peu chacun.
- **Un trou du modèle de conflits** : un cours de classe entière et un cours de groupe de la même
  classe n'étaient vus en conflit qu'à travers les liens entre parties de partitions différentes ;
  une classe qui n'a qu'une partition (les seules langues de 6e) pouvait se voir placer un cours en
  même temps que sa barrette sans alerte, et deux cours d'un même groupe aussi. Corrigé par la
  règle « Conflit de partie de classe » (`class_part_conflict`, deux moteurs, spec.md BR-001) :
  deux cours qui contiennent une même partie de classe ne se chevauchent pas — une paire qui
  partage déjà une classe directe reste au seul conflit de classe. Test :
  `test_class_part_conflict_class_course_against_its_own_barrette`.
