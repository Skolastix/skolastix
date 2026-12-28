# Collège de démonstration — fichiers STS-web et SIECLE

Données du collège de la base de démonstration (`backend/app/demo/init_demo.py`), importées par les
assistants de l'application eux-mêmes. Ce sont des **fichiers d'exemple construits**, pas des
fichiers de référence : le ministère ne publie pas les spécifications de ces formats d'échange, que
les schémas d'origine reconstituent à partir du code de GEPI et de CDT_6000.

Origine : jeu « exemple2 » de `edt_analysis/XML_STS_SCONET/` (Collège Claude Bernard, RNE
`0750001A`, année 2026-2027), décrit en détail par son `PLAN_DATASET_EXEMPLE2.md`.

| Fichier | Sens | Contenu | Lu par |
|---|---|---|---|
| `sts_emp_0750001A_2026.xml` | STS-web → logiciel | 24 matières, 12 MEF et leurs programmes, 60 enseignants, 20 classes et leurs services | assistant « Importer un flux STS-web » |
| `ElevesAvecAdresses_0750001A_2026.xml` | SIECLE → logiciel | 500 élèves, leur classe, leurs options (langues, latin, chorale, sections) | assistant « Importer les élèves et responsables SIECLE » |
| `ResponsablesAvecAdresses_0750001A_2026.xml` | SIECLE → logiciel | 1 000 responsables, leurs adresses et rattachements | même assistant |
| `emp_sts_0750001A_2026.xml` | logiciel → STS-web | 36 groupes, 507 séances placées | `backend/app/demo/emp_sts_courses.py` (l'application n'importe pas ce sens) |
| `generer_emp_sts.py` | — | régénère `emp_sts` depuis `sts_emp` | à lancer à la main : `python3 generer_emp_sts.py` |

## Écarts avec exemple2

- **`emp_sts` régénéré** par la copie adaptée du générateur : une matière n'y a plus lieu qu'une fois
  par jour pour une classe ou une barrette, comme l'impose la règle par défaut de Skolastix (« pas
  deux fois la même matière le même jour »). Le placement d'origine la violait 37 fois ; mêmes
  séances, mêmes enseignants, mêmes groupes, créneaux parfois différents.
- **Codes de groupe sans le point** à l'import (`6LV1.ALL1` devient `6LV1ALL1`) : l'application
  limite un nom de groupe STS à 8 caractères (`modules/base_school_french/models/sts_naming.py`),
  que les codes d'exemple2 dépassent d'un.
- Les autres fichiers sont repris à l'identique, renommés `<type>_<RNE>_<ANNEE>.xml`.

## Compléments apportés par le script de démonstration

Ce que les fichiers ne portent pas et que l'import ne peut pas deviner (voir
`backend/app/demo/init_demo.py`) :
- la discipline des matières qu'aucun enseignant ne porte dans `sts_emp` (vie de classe, LV2,
  chorale, enseignements du MEF musique, latin-grec, accompagnement sportif) ;
- le niveau des 7 MEF de section (sportive, musique), tiré des quatre premiers chiffres du code.
