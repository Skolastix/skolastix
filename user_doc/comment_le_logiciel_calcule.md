# Comment le logiciel calcule

Ce guide explique, pour l'utilisateur, les règles que Klepsydrix applique quand il place des cours,
attribue des salles ou compte des heures. Il complète le guide du chef d'établissement : celui-ci dit
*comment faire*, celui-là dit *pourquoi le logiciel fait ainsi*. L'assistant du logiciel s'en sert
pour répondre aux questions « pourquoi ».

Les règles décrites ici sont celles du logiciel tel qu'il est livré. La référence complète, plus
technique, est la spécification fonctionnelle (`specs/spec.md`).

## 1. Les règles strictes : ce qui est interdit

### 1.1 Une ressource ne peut pas être à deux endroits à la fois

Un enseignant, une salle, une classe ou un personnel ne peut pas avoir deux cours en même temps.
C'est une règle stricte : le placement automatique ne la viole jamais, et l'aide au placement montre
en rouge les créneaux qui la violeraient.

Deux cours peuvent pourtant occuper le même créneau sans conflit dans trois cas :

- **le même événement** : un cours composé et ses parties, ou deux parties d'un même cours composé ;
- **des semaines différentes** : un cours en semaine A et un cours en semaine B ne se rencontrent
  jamais ;
- **des périodes différentes** : un cours du semestre 1 et un cours du semestre 2. La comparaison se
  fait sur les dates : un cours annuel rencontre toujours un cours semestriel, et un cours du
  trimestre 1 rencontre un cours du semestre 1 (septembre à novembre en commun).

### 1.2 Classes, parties de classe et groupes

Une classe peut être découpée en parties (demi-groupes, langues vivantes…). Deux parties ne peuvent
pas avoir cours en même temps si elles ont des élèves en commun : c'est le cas quand elles
appartiennent à la même classe sans venir de découpages indépendants, ou quand un lien entre elles
indique des élèves communs. Un groupe réunit des parties de plusieurs classes : deux groupes ne
peuvent pas avoir cours ensemble si l'une de leurs parties est en conflit avec une partie de l'autre.
Il n'y a rien à déclarer pour les groupes : le logiciel le déduit des parties.

### 1.3 Les indisponibilités (vœux en rouge)

Un créneau rouge dans la grille des vœux d'un enseignant, d'une classe, d'une salle ou d'un cours est
une indisponibilité stricte : aucun cours concerné n'y est placé.

### 1.4 Les limites de travail

Les contraintes saisies par ressource (nombre maximal d'heures par jour, demi-journées, temps de
trajet entre sites…) sont des plafonds stricts.

### 1.5 Les récréations

Un cours dont l'option « ne pas chevaucher les récréations » est cochée ne peut pas contenir l'heure
de début d'une récréation. Commencer ou finir exactement à cette heure est permis.

## 2. Les objectifs : ce qui est préférable

Au-delà de l'interdit, le logiciel cherche le meilleur emploi du temps possible :

- **vœux en orange** (souhait d'absence) : le créneau est évité autant que possible ;
- **vœux en vert** (souhait de présence) : le créneau est recherché ;
- **trous** : le temps libre entre le premier et le dernier cours d'une journée d'un enseignant ou
  d'une classe est pénalisé, d'autant plus au-delà du maximum hebdomadaire saisi. Les trous sont
  comptés séparément en semaine A et en semaine B, et la pire des deux est retenue ;
- **regroupement des cours d'une journée, variété des matières**, et les versions facultatives des
  contraintes entre cours et entre matières.

## 3. Le score : comment on compare deux emplois du temps

Le score affiché `H / M / S` compte trois niveaux, comparés dans cet ordre : un niveau ne départage
que des solutions égales sur les niveaux précédents.

1. **H (règles strictes)** : un cours non placé coûte 1 point, toute autre infraction 1000 points. Il
   vaut donc toujours mieux laisser un cours non placé que le placer en conflit. Un score `0H`
   signifie : tous les cours placés, aucune règle stricte enfreinte.
2. **M (objectifs)** : les vœux orange et vert, les trous, le regroupement, la variété…
3. **S (stabilité)** : un point par cours éloigné de son créneau d'origine. Ce niveau ne sert qu'à
   départager deux solutions égales : un objectif n'est jamais sacrifié pour éviter un déplacement.

Après un déplacement à la main, le logiciel recalcule le score : il signale par « 🚨 Attention » une
règle stricte enfreinte, par « ⚠️ Info » un objectif dégradé, et par « ✨ Amélioration du planning »
un meilleur score.

## 4. L'aide au placement

Pour un cours choisi, l'aide au placement essaie chaque créneau de la grille sans rien enregistrer et
calcule le score qu'on obtiendrait. Un créneau rouge enfreint une règle stricte ; les autres sont
classés par la qualité du résultat. Les raisons affichées au survol sont les contraintes en cause,
telles que le moteur les a comptées : c'est la source de toute explication de placement.

## 5. Placement des cours et attribution des salles : deux étapes

Le logiciel place d'abord les cours dans le temps (créneau et semaine), puis attribue les salles :

- **« Placement automatique »** : place les cours non placés ; il s'arrête à la première solution
  sans infraction stricte, ou au bout de 5 minutes ;
- **« Attribuer les salles »** : choisit une salle précise pour les cours qui demandent une salle
  parmi un groupe de salles ;
- **« Optimiser l'emploi du temps »** : améliore l'ensemble pendant une durée choisie, et peut
  remettre les salles à l'état de groupe pour les réattribuer ensuite.

Un seul calcul tourne à la fois par base. Un cours épinglé (verrouillé) n'est jamais déplacé par un
calcul.

## 6. Les heures : services et TRMD

- Un **service** est ce qu'un enseignant doit à une classe dans une matière ; sa **répartition** dit
  qui l'assure.
- Les heures se comptent de deux façons : les **heures enseignées** (durée des cours) et les **heures
  pondérées**, quand un coefficient de pondération s'applique à un cours pour un enseignant.
- La **synthèse du TRMD** compare, discipline par discipline, les besoins (heures pondérées, plus les
  ARE) aux moyens réellement affectés (enseignants définitifs et provisoires, moins les heures
  données à un autre établissement). L'écart dit s'il y a un surplus de moyens, ou combien d'heures
  supplémentaires (HSA) il faudrait.
