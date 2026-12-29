# Comment le logiciel calcule

Ce guide explique, pour l'utilisateur, les règles que Skolastix applique quand il place des cours,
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

### 1.6 La demi-pension : chacun doit pouvoir déjeuner

Quand l'établissement a paramétré ses **services de demi-pension** (Paramètres › Demi-pension ›
Services, par exemple un 1er service de 11h30 à 12h30 et un 2e de 12h30 à 13h30), chaque classe et
chaque enseignant doit, chaque jour, être **entièrement libre pendant au moins un service** qui le
concerne. Le logiciel choisit lequel, ce qui permet de faire déjeuner les classes à des heures
différentes. Sans service paramétré, la règle n'existe pas.

- Un service ne compte que les jours où il est ouvert et pour son public : un service réservé aux
  enseignants ne libère pas une classe. Un jour sans aucun service (le mercredi, souvent) n'est pas
  soumis à la règle.
- Une heure libre à cheval sur deux services ne suffit pas : libre de 12h00 à 13h00 avec des services
  11h30-12h30 et 12h30-13h30, une classe n'a aucun service entièrement libre.
- Les semaines A et B, et les périodes (semestres, trimestres), sont examinées séparément : il suffit
  que chaque semaine et chaque période laisse un service libre.
- La pénalité est graduée : 1000 points par pas horaire occupé dans le service le moins occupé.
  Libérer une demi-heure améliore déjà le score.
- Une ressource peut en être **dispensée** (contraintes de l'enseignant ou de la classe, case
  « Pause déjeuner non exigée ») : le calcul ne lui garantit plus de pause déjeuner. Exemple : un
  enseignant qui ne travaille que le matin.

**Comment sont évaluées les classes.** Tant que les élèves ne sont pas répartis dans les classes et
les groupes, le logiciel ne sait pas qui suit quel cours : il évalue alors la **classe entière**
(mode « par classe »), qui doit avoir un service sans aucun cours, ni en classe entière ni dans ses
groupes. C'est prudent, mais plus contraignant que la réalité : une classe dédoublée au midi (un
demi-groupe en cours pendant chaque service) est pénalisée alors que chaque élève peut déjeuner. Une
fois les classes peuplées, le logiciel évalue chaque **groupe d'élèves qui suivent les mêmes cours**
(mode « par élèves »), et ce cas n'est plus pénalisé. Le mode se règle dans Paramètres › Config
globale, « Mode d'évaluation des classes » (le même réglage servira aux sites distants) : « Automatique » (par défaut : par
élèves, établissement par établissement, dès qu'aucun élève n'est sans classe), « Par classe » ou
« Par élèves » (alors pour tous les établissements). Les assistants de calcul affichent le mode qui
va s'appliquer et pourquoi.

**La capacité des services.** Quand un service a une capacité, chaque jour, les élèves qui déjeunent
doivent pouvoir se répartir entre les services où ils sont libres sans dépasser les places. Le
calcul de cette répartition est exact : s'il existe une façon de placer tout le monde, il la trouve,
et chaque élève qui reste sans place coûte 1000 points. En mode « par classe », chaque classe compte
pour son effectif prévisionnel (externes compris, par prudence) ; en mode « par élèves », seuls
comptent les demi-pensionnaires et internes qui déjeunent ce jour-là. Un groupe d'élèves qui n'a
aucun service libre n'entre pas dans ce calcul : la règle précédente le pénalise déjà.

**L'équilibrage des services.** Avec le réglage « Équilibrer automatiquement les services »
(Paramètres › Réglages, coché par défaut), le logiciel préfère aussi, chaque jour, des services également
fréquentés. Il calcule la répartition la plus égale que permettent les horaires de chacun, et la
compare à celle qu'on obtiendrait si tout le monde était libre à tous les services : chaque élève
d'écart coûte 2 points, au niveau des trous. Ce n'est donc qu'une préférence : avec trois classes de
25, 26 et 27 élèves, 51 et 27 coûte 24 points, sans jamais rendre l'emploi du temps impossible.

### 1.7 Les sites distants : le temps d'aller d'un site à l'autre

Quand l'établissement a plusieurs sites et que des temps de trajet sont saisis (Paramètres › Sites),
deux cours qui se suivent sur deux sites différents doivent laisser le temps du trajet : un
enseignant qui finit à 10h00 au site principal ne peut pas commencer à 10h00 à l'annexe si le trajet
dure 30 minutes. Si le changement de site n'est permis qu'« aux pauses », il faut en plus qu'une
récréation ou la césure de midi tombe entre les deux cours.

- **Le site d'un cours** est celui de ses salles (une salle précise ou un groupe de salles, toutes sur
  le même site). Un cours sans salle, avec une salle sans site, ou avec des salles de plusieurs sites
  a un site inconnu : il n'est pas soumis à la règle, et coupe l'enchaînement de part et d'autre. Les
  assistants de calcul disent combien de cours sont dans ce cas.
- **Qui est concerné** : chaque enseignant et chaque personnel, et les classes, évaluées comme pour la
  demi-pension (§1.6) : la classe entière tant que les élèves ne sont pas répartis (prudent), chaque
  groupe d'élèves qui suivent les mêmes cours ensuite (exact). Dans un cours composé (des groupes en
  même temps), chacun est sur le site de son propre groupe.
- **Un cours suit un autre** quand il commence à la fin du premier ou après, sans autre cours entre
  les deux. Les semaines A et B et les périodes de l'année sont vues séparément, la pire est retenue.
- **La pénalité** : 1000 points par pas horaire de trajet manquant (un trajet de 45 minutes enchaîné
  sans délai, avec un pas de 30 minutes, coûte 2000 points), et 1000 points par changement de site
  hors pause. Personne n'en est dispensé : on ne se téléporte pas.
- **Le placement à la main n'est jamais bloqué** : déposer un cours trop près d'un autre sur un autre
  site affiche l'alerte « Sites : temps de trajet insuffisant ».

**Le nombre de changements de site.** Le maximum par jour et par semaine, saisi dans les contraintes
de chaque enseignant et de chaque classe (vide : pas de limite), est une règle stricte : 1000 points
par changement de site au-delà, compté sur la pire semaine et la pire période. Les classes en mode
« par élèves » : chaque groupe d'élèves reçoit le maximum de sa classe. Un maximum vide ne lève jamais
le temps de trajet.

## 2. Les objectifs : ce qui est préférable

Au-delà de l'interdit, le logiciel cherche le meilleur emploi du temps possible :

- **vœux en orange** (souhait d'absence) : le créneau est évité autant que possible ;
- **vœux en vert** (souhait de présence) : le créneau est recherché ;
- **trous** : le temps libre entre le premier et le dernier cours d'une journée d'un enseignant ou
  d'une classe est pénalisé, d'autant plus au-delà du maximum hebdomadaire saisi. Les trous sont
  comptés séparément en semaine A et en semaine B, et la pire des deux est retenue. Quand la
  demi-pension est paramétrée, le repas n'est pas un trou : le plus long service entièrement libre
  situé entre le premier et le dernier cours est retiré du temps libre de la journée ;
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
- Les heures enseignées sont une **moyenne par semaine** : un cours qui n'a lieu qu'une semaine sur
  deux (semaine A, semaine B ou quinzaine à déterminer) compte pour la moitié de sa durée, et un
  cours qui n'a lieu que sur une partie de l'année (un trimestre, un semestre) compte pour la part
  de l'année que couvrent ses périodes. Un enseignant qui fait 1 h de SVT à une moitié de classe en
  semaine A et 1 h à l'autre moitié en semaine B a donc 1 h de service, pas 2 h. C'est la même règle
  que pour le besoin, où une ligne de répartition « une semaine sur deux » compte pour moitié.
- La **synthèse du TRMD** compare, discipline par discipline, les besoins (heures pondérées, plus les
  ARE) aux moyens réellement affectés (enseignants définitifs et provisoires, moins les heures
  données à un autre établissement). L'écart dit s'il y a un surplus de moyens, ou combien d'heures
  supplémentaires (HSA) il faudrait.
