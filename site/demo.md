---
title: Essayer
description: Essayer Skolastix en ligne ou l'installer sur son poste avec le jeu de démonstration.
---

# Essayer Skolastix

## La démonstration en ligne

Une instance de démonstration, remplie avec une cité scolaire fictive complète, est en préparation. Son
ouverture sera annoncée dans les [actualités](./news/) et sur
[le forum](https://skolastix.discourse.group/).

## L'installer sur son poste

En attendant, le plus simple est d'installer Skolastix sur une machine Linux ou macOS (ou Windows
via WSL2) avec le même jeu de démonstration :

```bash
git clone https://github.com/Skolastix/skolastix.git
cd skolastix
./install.sh
backend/.venv/bin/python -m backend.app.demo.init_demo
./start_services.sh start
```

Le jeu de démonstration est une cité scolaire fictive : un collège de 20 classes et 500 élèves, à
l'emploi du temps déjà placé, et un lycée de 13 classes et 455 élèves, spécialités en barrettes,
dont l'emploi du temps reste à construire. Sa création prend environ deux minutes.

Ouvrez ensuite <http://localhost:3000> et connectez-vous avec le compte de démonstration :
identifiant `demo@skolastix.app`, mot de passe `Demo1234!`.

`install.sh` installe les dépendances (paquets système, Rust, Python, Node.js), compile le moteur
de calcul et l'interface ; comptez plusieurs minutes la première fois. Le
[guide du super-administrateur](./guide/latest/super-administrator-guide#2-installation-et-démarrage) détaille
les prérequis, les ports, et l'installation sur un vrai serveur.

## Et pour aller plus loin

- Le [guide du chef d'établissement](./guide/latest/school-head-guide) suit, étape par étape, la
  construction d'un emploi du temps, de la base vide à la grille publiée.
- Une question, un blocage, une idée ? [Le forum](https://skolastix.discourse.group/) est là pour
  ça.
