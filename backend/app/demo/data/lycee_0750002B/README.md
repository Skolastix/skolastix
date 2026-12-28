# Lycée de démonstration — fichiers STS-web et SIECLE

Données du lycée de la base de démonstration (`backend/app/demo/init_demo.py`), importées par les
assistants de l'application eux-mêmes, comme celles du collège voisin (`../college_0750001A/`).
Ce sont des **fichiers d'exemple construits**, pas des fichiers de référence.

Origine : produits par `generer_lycee.py`, qui clone les éléments XML des fichiers du collège puis
les modifie (Lycée Claude Bernard, RNE `0750002B`, année 2026-2027). Les fichiers ont donc
exactement la forme que les assistants d'import savent lire. Tirage à graine fixe : relancer le
script réécrit les mêmes fichiers à l'octet près.

| Fichier | Sens | Contenu | Lu par |
|---|---|---|---|
| `sts_emp_0750002B_2026.xml` | STS-web → logiciel | 21 matières, 3 MEF (seconde, première et terminale générales), 29 enseignants, 13 classes et leurs services | assistant « Importer un flux STS-web » |
| `ElevesAvecAdresses_0750002B_2026.xml` | SIECLE → logiciel | 455 élèves, leur classe, leurs options (langue B, spécialités, maths expertes ou complémentaires) | assistant « Importer les élèves et responsables SIECLE » |
| `ResponsablesAvecAdresses_0750002B_2026.xml` | SIECLE → logiciel | 910 responsables, leurs adresses et rattachements | même assistant |
| `emp_sts_0750002B_2026.xml` | logiciel → STS-web | 52 groupes, 318 séances **sans créneau** | `backend/app/demo/emp_sts_courses.py` (l'application n'importe pas ce sens) |
| `generer_lycee.py` | — | régénère les quatre fichiers depuis ceux du collège | à lancer à la main : `python3 generer_lycee.py` |

## Organisation du lycée

D'après la réforme du lycée (horaires officiels, et non ceux, incomplets, du référentiel
`DONNEES_REF.xml`) :
- 5 secondes, 4 premières générales, 4 terminales générales, 35 élèves par classe ;
- tronc commun en classe entière, langue A (anglais) comprise ;
- langue B (espagnol, allemand, italien) en barrette par niveau ;
- spécialités en barrettes : 3 en première (4 h), 2 en terminale (6 h), une spécialité par barrette
  et par élève, chacune n'étant offerte que dans une barrette ; en terminale, maths expertes ou
  complémentaires dans une barrette d'options ;
- un groupe de barrette réunit les élèves de classes voisines, 36 élèves au plus ; son code suit
  la forme de ceux du collège, `<niveau><barrette>.<matière><rang>` (`1S1.MATH2`, `TT2.SVT2`).

## Écarts avec un vrai fichier `emp_sts`

- **Séances sans `JOUR` ni `HEURE_DEBUT`** : l'emploi du temps du lycée est laissé à construire par le
  placement automatique ; un vrai fichier `emp_sts` décrit un emploi du temps déjà fait.
  `emp_sts_courses.py` crée alors des cours non placés.
- **Codes de groupe sans le point** à l'import, comme au collège (`1S1.MATH2` devient `1S1MATH2`) :
  l'application limite un nom de groupe STS à 8 caractères
  (`modules/base_school_french/models/sts_naming.py`), que 38 des 52 codes dépassent d'un.

## Compléments apportés par le script de démonstration

Ce que les fichiers ne portent pas et que l'import ne peut pas deviner (voir
`backend/app/demo/init_demo.py`) :
- la discipline des matières qu'aucun enseignant ne porte dans `sts_emp` ;
- le caractère « spécialité » des matières de spécialité ;
- les salles, dont les laboratoires exigés par les cours de physique-chimie, SVT et NSI.
