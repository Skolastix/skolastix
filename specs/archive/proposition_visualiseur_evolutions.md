# Visualiseur d'emploi du temps : neuf évolutions — proposition et challenge

*Statut : **proposition du 27 décembre 2026, décidée et livrée du 27 au 28 décembre** (les neuf
points et le § 10, voir le § 12 ; archivée le 29 décembre, restes dans `roadmap.md`). Elle porte sur le visualiseur
(`/timetable_root/timetable_viewer`). Elle part du principe que le placement automatique d'une
sélection de cours (`spec.md`, « Placer une sélection de cours », ligne 2bis ; `architecture.md`,
`PlacementScope`), y compris sa case de placement souple (`soft_freeze`), fonctionne. Les
maquettes sont dans [visualiseur_evolutions/](visualiseur_evolutions/) : `maquettes.html`, les images
`e1` à `e8`, et la recapture se fait avec `node specs/archive/visualiseur_evolutions/capture.mjs`. Les
« avant » sont des **captures de l'écran réel** (images `reel-*`, base de démonstration, 1280 × 800) ;
les « après » sont dessinés aux proportions de cet écran. Le texte prime sur le dessin.*

*Mise à jour du 27 décembre (après relecture) : le bouton du volet passe par la case de placement
souple de l'assistant (§ 2) ; l'échange de deux cours est retenu (§ 3) ; recommandation si le besoin
est d'échanger A et B (§ 7) ; le calcul du service qui compte une quinzaine comme une semaine est
analysé et corrigé (§ 10). Deuxième relecture : la vue élève reprend les règles de l'impression
(§ 4) ; au § 5, plus de punaise ni de menu sur les puces, dépôt sur toute la grille, mise en page
inchangée, et une réponse pour le ciblage automatique et les cours à plus de 4 ressources.
Troisième échange : choisir une ressource à la main coupe le ciblage automatique (décidé) ; nouveau
point 9, retirer un cours en le glissant vers le volet des cours à placer.*

![Le visualiseur réel](visualiseur_evolutions/reel-1-visualiseur.jpg)

## 0. Synthèse

| # | Demande | Ce que je propose | Principal point de challenge | Effort |
|---|---|---|---|---|
| 1 | Fiche T : supprimer, dupliquer, ouvrir la fiche du cours | Un pied de fiche avec des libellés. La fiche complète s'ouvre **en fenêtre** par-dessus la grille ; <kbd>Ctrl</kbd>+clic ouvre la liste des cours dans un nouvel onglet | Naviguer vers la liste ferait perdre les filtres du visualiseur, qui ne sont pas mémorisés | S |
| 2 | Bouton de placement automatique dans le volet | « ✦ Placer les N » à droite du compteur. Il ouvre l'assistant existant **en mode sélection** (les cours du volet), avec la case de placement souple | Le bandeau et le texte de l'assistant doivent dire « les 12 cours à placer », pas « les cours sélectionnés » | S |
| 3 | Conflit au dépôt : lister, retirer, replacer | Une fenêtre alimentée par une **réponse 409 structurée** du serveur, un retrait atomique, puis le placement de la sélection ; « Échanger les deux cours » quand un seul cours gêne (**retenu**) | Ne pas recopier la règle de chevauchement dans le navigateur ; gérer les cours épinglés et les cours qu'on n'a pas pu replacer | M |
| 4 | Filtrer par élève | Un sélecteur « Élèves ». La grille montre l'emploi du temps effectif de l'élève **avec les règles de l'emploi du temps imprimé** (morceaux « partiel », date du jour) | Un élève n'est pas une ressource du placement : déplacer un cours le déplace pour toute la classe ; RGPD | L |
| 5 | Multi-grilles : glisser une ressource sur une grille, choisir ce qu'affiche chaque grille | L'en-tête de chaque grille devient un sélecteur (remplacer, suivante, fermer) ; une ressource de la fiche T se glisse **n'importe où sur une grille** ; une puce « Ciblage auto » ; « +N » quand le cours a plus de 4 ressources | En ciblage automatique, un choix manuel serait effacé au clic suivant : je propose qu'il coupe le ciblage, en le disant. Garder une seule vérité (une sélection ordonnée) | M |
| 6 | Créer un cours en dessinant une plage | Appuyer et étirer ouvre une fiche de création rapide, préremplie. Un réglage « Gestes sur la grille » permet de couper la fonction | Ne pas casser « un clic dans le vide désélectionne » ; préremplir sans deviner | M |
| 7 | Semaine A/B en tirant le bord gauche ou droit | Si le besoin est d'échanger A et B : **pas de geste sur les bords**, mais « Inverser A et B » sur une paire, l'échange du point 3 et un menu dans la fiche T | Les cartes A/B réelles font ~50 px de large ; passer de l'hebdomadaire à la quinzaine **change le volume d'enseignement** | S à M |
| 8 | Durée en tirant le bord haut ou bas | Le geste, avec une étiquette pendant le geste et la fenêtre du point 3 en cas de conflit, plus une puce de durée dans la fiche T | La durée change le service de l'enseignant. Les cours composés posent problème. Le vrai besoin est peut-être de fusionner ou de scinder des cours | M |
| 9 | Retirer un cours en le glissant vers le volet des cours à placer | Le volet, quand il est affiché, devient une zone de dépose pendant le glisser d'un cours posé ; volet masqué : pas de dépôt (bouton de la carte ou de la fiche T) ; refus visible pour un cours verrouillé ; « Annuler » | Le geste n'existe que volet affiché : il ne remplace pas le bouton | S |

**Ordre conseillé** (§ 12) : 1 et 2 d'abord (petits, et ils s'appuient sur l'existant), puis 3, qui
apporte le mécanisme de conflit et l'échange que 6, 7 et 8 réutilisent, puis 8, 7, 5, 6, et enfin 4,
le plus gros. La correction du calcul du service (§ 10) est indépendante et peut passer avant tout.

---

## 1. Fiche T : supprimer, dupliquer, ouvrir la fiche complète

![Fiche T, actions](visualiseur_evolutions/e1-fiche-t-actions.png)

**Ce qu'il faudrait faire**

- **Un pied de fiche** (`CoursePopin.vue`) avec « Ouvrir la fiche » et « Dupliquer » libellés, et
  la corbeille isolée à droite. Sur l'écran réel, la fiche fait 360 px de large et son en-tête est
  déjà plein : couleur, matière, « 1h00 », « Hebdomadaire » (plus les périodes s'il y en a), verrou,
  retrait et fermeture. Trois icônes de plus y tronqueraient le titre, et des icônes sans libellé se
  devinent mal. Pour un cours non placé (sélectionné dans le volet), l'en-tête n'a que la
  fermeture ; le pied, lui, est le même.
- **Ouvrir la fiche** ouvre la fiche complète en **fenêtre** par `AppHost.openRecordForm('courses',
  { id })`, le mécanisme des widgets de relation (`architecture.md` § 31.E). Après
  l'enregistrement, la grille reprend le cours renvoyé (`onCoursePopinCourseUpdated`).
  <kbd>Ctrl</kbd>+clic ou un clic du milieu ouvre `…/courses_setting/courses_list_tab?id=<id>`
  dans un nouvel onglet. L'URL profonde existe déjà : `urlState.ts::parseLocationIds` sélectionne
  la ligne et le panneau de droite l'affiche.
- **Dupliquer** appelle `api.copyGenericItems('courses', ids)` (§ 15.AM). La copie n'a ni créneau ni
  verrou (`copy: False` sur `timeslot_id` et `is_pinned`). Elle reprend les cours enfants et les
  besoins de salle. Elle arrive dans le volet des cours à placer, **en tête et sélectionnée** :
  l'aide au placement montre tout de suite ses créneaux possibles. Une notification offre
  « Annuler », qui supprime la copie.
- **Supprimer** demande confirmation : cours enfants emportés, besoins de salle, impact sur le
  service. Le calcul d'impact passe par la simulation de suppression déjà appelée avant chaque
  suppression (`timetable.ts::deleteImpact`).
- **Sélection multiple** : le pied propose « ✦ Placer les N » (placement d'une sélection, qui peut
  déplacer des cours déjà placés), « Dupliquer » et la corbeille. « Ouvrir la fiche » n'y figure pas.
- **Droits** : mêmes règles que les listes (`App.vue::isDuplicable` : drapeau `copyable` du schéma
  et droit de création ; droit de suppression pour la corbeille).

![Suppression et duplication](visualiseur_evolutions/e1b-supprimer-dupliquer.png)

**Challenge**

- **Aller vers la liste fait perdre le contexte.** Les filtres de ressources du visualiseur ne sont
  pas mémorisés (`spec.md` § 5) : à son retour, l'utilisateur retrouve une grille réinitialisée.
  D'où la fenêtre par défaut, et l'onglet seulement sur demande. Si l'on tient à une vraie
  navigation, il faudrait d'abord mémoriser les filtres dans l'URL du visualiseur.
- **Supprimer depuis la grille est rare et irréversible.** Un pied de fiche la rend visible sans
  la mettre sous le pouce. On peut aussi la réserver au menu « ⋯ » si l'on préfère un pied plus
  léger.
- **Dupliquer, c'est souvent « dupliquer puis poser ».** Avec la copie sélectionnée dans le volet et
  la heatmap, il reste un seul glisser. Une variante, plus tard : <kbd>Alt</kbd>+glisser une carte
  posée dépose une copie, comme dans un explorateur de fichiers.

## 2. Bouton « Placer » dans l'en-tête du volet

![Bouton Placer](visualiseur_evolutions/e2-bouton-placer.png)

**Ce qu'il faudrait faire**

- Dans `Sidebar.vue`, ajouter un bouton à droite du compteur. Son libellé dit toujours ce qu'il vise :
  « Placer les 12 » sans sélection, « Placer les 2 » quand des cours du volet sont sélectionnés.
  Dans un volet étroit, il ne garde que l'icône et le nombre.
- Le clic appelle `getAppHost().triggerAction({ resourceKey: 'courses', actionId: …,
  context: { active_ids } })`, le chemin d'une action `bulk_wizard`, avec `active_ids` = **les cours
  du volet** (tous, ou ceux sélectionnés dans le volet). Il ouvre **l'assistant existant**
  (`WizardCoursePlacement`) en mode sélection : il affiche alors ses champs propres à une sélection,
  dont la **case de placement souple** développée dans l'autre session (« Déplacer d'autres cours
  si c'est nécessaire pour placer la sélection », `soft_freeze`) et l'arrêt « sans amélioration ».
  Aucun calcul nouveau, aucune case nouvelle.
- **Un seul ajustement de l'assistant** : quand l'appel vient du volet, le bandeau dit « Porte sur
  les 12 cours à placer » et l'introduction « Voulez-vous placer automatiquement ces cours ? », au
  lieu de « les N lignes sélectionnées » et « les cours sélectionnés », trompeurs quand
  l'utilisateur n'a rien sélectionné. Le plus simple : un libellé passé dans le contexte de l'action
  (`context.scope_label`) que l'assistant affiche s'il est présent.
- Le bouton est désactivé pendant un calcul sur la base (un seul calcul à la fois), avec une
  infobulle.
- Le titre « Cours à **planifier** » devient « Cours à **placer** », comme la languette
  (« 12 à placer ») et le bouton.

![Assistant](visualiseur_evolutions/e2b-assistant.png)

**Challenge**

- **Trois comportements, à ne pas confondre** (tableau de la maquette 2 bis). Case décochée : les
  cours déjà placés sont gelés, et un cours sans place libre reste à placer. Case cochée (placement
  souple) : un cours déjà placé ne bouge que si cela permet de placer un cours de plus, jamais pour
  améliorer l'emploi du temps — c'est le bon réglage pour « placer les derniers cours en dérangeant
  le moins possible ». Placement automatique du menu (sans `course_ids`) : tous les cours non
  épinglés sont déplaçables, seul le critère de stabilité les freine. Le bouton du volet ne propose
  que les deux premiers ; le troisième reste au menu.
- **Case cochée par défaut depuis le volet ?** L'assistant la laisse décochée (défaut de
  `soft_freeze`). Depuis le volet, l'utilisateur veut en général que tout soit placé : je
  proposerais de la cocher par défaut **dans ce cas seulement**, par le même contexte d'action. À
  trancher (§ 13).
- **Sélection mêlée** (des cours posés sur la grille et des cours du volet) : le bouton du volet ne
  compte que les cours du volet, comme demandé. Les cours sélectionnés sur la grille relèvent de la
  fiche T (« Placer les N », point 1).
- **Établissement** : en base multi-établissement, les cours du volet sont-ils filtrés par
  l'établissement choisi ? Aujourd'hui, le volet montre tous les cours non placés, sans filtre.
  Le bouton doit viser exactement ce que le volet affiche.

## 3. Déposer sur un créneau occupé : lister, retirer, replacer

![Conflits](visualiseur_evolutions/e3-conflits.png)

**Aujourd'hui** (écran réel, haut de la maquette). Pendant le survol, l'infobulle du placement
assisté sait déjà qui gêne : « 6A a déjà Français avec Prof Teacher_2 », « Prof Teacher_9 a déjà
Maths avec 6B » (`TimetableGrid.vue::conflictDetails`, calcul côté navigateur, limité à trois
lignes). Mais au dépôt, `Course.update` refuse le chevauchement strict au **premier** conflit
trouvé (`ValueError`, « Conflit : L'enseignant est déjà occupé… ») : notification rouge, et le cours
revient à sa place (`timetable.ts::onMoveCourse`).

**Ce qu'il faudrait faire**

1. **Le serveur dit qui gêne.** Refondre les contrôles (`_check_…`, élèves détachés compris) pour
   qu'ils rassemblent **tous** les cours bloquants au lieu de lever une erreur au premier : cours,
   ressource partagée, épinglé ou non. L'API renvoie alors une 409 structurée,
   `{conflicts: [{course_id, resource, resource_id, pinned}]}`. Le navigateur ouvre la fenêtre
   sur cette réponse : aucun second appel, aucune recopie de la règle côté client. La règle couvre
   groupes, parties de classe, semaines, périodes, hiérarchie des cours composés et élèves détachés.
   Recopiée dans le navigateur, elle finirait par diverger de celle du serveur.
2. **La fenêtre** liste les cours gênants avec une case chacun (cochée par défaut). Un cours épinglé
   apparaît grisé avec « déverrouillez-le pour le retirer », et s'il en reste un, le bouton reste
   inactif. La fenêtre montre aussi les cours non affichés par les filtres. Une case « Replacer
   automatiquement les cours retirés » complète la liste. Les boutons sont « Annuler » et
   « Retirer N cours et placer ».
3. **Une seule transaction** : une méthode du serveur, par exemple
   `rpc_place_displacing(course_id, timeslot_id, week_type, displace_ids)`, retire et place en
   tout ou rien. C'est le principe d'intégrité : jamais d'état intermédiaire enregistré.
4. **Replacer** : le placement d'une sélection, avec `course_ids` égal aux cours retirés et le
   **placement souple désactivé** (`soft_freeze=False`). Le cours qu'on vient de poser est gelé
   comme tous les autres. Avec le placement souple, le moteur pourrait déplacer ce cours posé à la
   main pour replacer un cours retiré, ce qui annulerait le geste de l'utilisateur. Une notification donne le résultat :
   « Français replacé jeudi 14h ; Physique n'a pas trouvé de place, il attend dans le volet », avec
   un bouton « Annuler ».

**Challenge**

- **L'échange (retenu).** Quand un seul cours gêne et qu'il a la même durée, la fenêtre propose
  « Échanger les deux cours » : le cours gênant prend l'ancienne place (créneau **et semaine**) du
  cours déplacé, si elle lui convient ; sinon le bouton n'apparaît pas. Si le cours déplacé venait
  du volet (pas d'ancienne place), l'échange remet le cours gênant dans le volet. Une seule
  méthode du serveur, tout ou rien, comme le retrait. C'est aussi l'outil de l'échange A/B (§ 7).
- **Seuls les conflits stricts** ouvrent la fenêtre. Un vœu rouge ou un trou (règles moyennes)
  garde la notification actuelle, sinon la fenêtre deviendrait un frein permanent.
- **Le replacement peut échouer**, puisque tout le reste est gelé. C'est attendu, et la notification
  le dit. Faut-il proposer en plus « Replacer en autorisant d'autres déplacements » (calcul
  global) ? Je ne le crois pas : on viendrait de poser un cours à la main.
- **Cases cochées par défaut ?** Oui pour le retrait, puisque c'est la raison d'être de la fenêtre.
  Pour le replacement, à trancher (§ 13).

## 4. Filtrer la grille par élève

![Filtre élève](visualiseur_evolutions/e4-filtre-eleve.png)

**Ce qu'il faudrait faire**

- **Un sélecteur « Élèves »** dans la barre (`GridFilterBar.vue`, même `ResourceFilterPicker` que
  les autres, capture `reel-6-selecteur.png` : recherche, « Seulement », ◀ ▶). La liste est groupée
  par classe. Le sélecteur n'apparaît que si la base compte des élèves et si l'utilisateur a le droit
  de les lire. Il est exclu du ciblage automatique.
- **Les règles de l'emploi du temps imprimé de l'élève, à l'identique** (`spec.md`, « Emploi du
  temps imprimé de l'élève », décidé avec le chantier des élèves détachés) :
  - un cours partiellement remplacé n'apparaît que sur les heures réellement suivies, avec la
    mention « partiel » (les maths de 8h à 10h n'apparaissent que de 8h à 9h sous l'ULIS de 9h à
    10h ; une ergothérapie au milieu d'un cours donne deux morceaux qui l'encadrent) ;
  - un cours où l'élève est détaché apparaît comme les autres, sans mention ;
  - un cours non suivi n'apparaît pas ;
  - la date est celle de l'impression : le jour même, ou le premier jour de l'année scolaire si
    elle n'a pas commencé. Un bandeau la rappelle, avec l'élève et ses groupes.
- **Un seul calcul** : une route du serveur renvoie les morceaux de l'emploi du temps effectif
  (`student_timetable.py`, déjà utilisé par l'impression), et la grille les affiche au lieu des
  cours entiers. Mieux encore, l'impression et la grille partagent la même mise en forme des
  morceaux, pour ne jamais diverger. Le cache est invalidé à chaque déplacement.
- **Le bandeau** rappelle aussi que déplacer un cours le déplace pour tous les élèves qui le
  suivent.

**Challenge**

- **Un élève n'est pas une ressource du placement** (sauf s'il est détaché). Glisser un cours dans
  sa vue le déplace pour toute la classe, d'où le bandeau. Autre option : une vue en lecture
  seule. Je ne la retiens pas, car on veut justement corriger l'emploi du temps depuis cette vue.
- **Glisser un morceau** (« partiel ») déplace le cours entier, pas le morceau : c'est le cours qui
  a un créneau. L'ombre portée montre donc le cours entier pendant le glisser.
- **Pas de règle propre à la vue** : ni mention « détachée », ni encadré rouge. Deux cours de la
  structure qui se chevauchent pour cet élève apparaissent côte à côte, comme tout chevauchement de
  la grille.
- **Plusieurs élèves** : en vue assemblée, leurs cours se superposeraient sans qu'on sache à qui
  ils sont. La mise en page « une grille par ressource » les compare mieux. On l'autorise, sans
  l'encourager.
- **RGPD et volume** : des centaines d'élèves. La recherche se fait sur le serveur au-delà d'un
  seuil, et les droits de lecture des élèves s'appliquent (§ AJ).
- `spec.md` dit aujourd'hui « Le visualiseur n'a pas de filtre « Élève » : il reste dans « Plus
  tard » » : la phrase changera avec ce lot.

## 5. Choisir ce qu'affiche chaque grille

![Grilles multiples](visualiseur_evolutions/e5-grilles-multiples.png)

**Aujourd'hui** (écran réel, trois ressources, 1280 × 800). `TimetableGrid.vue::activeResources`
concatène les sélections par type (enseignants, classes, salles, personnels) et `GridContainer.vue`
n'affiche que les 4 premières, sans le signaler. L'ordre ne dépend pas de l'utilisateur. Les titres
des grilles sont de simples libellés. Dès trois grilles, elles passent sur deux lignes : cette
disposition est conservée.

**Ce qu'il faudrait faire**

- **Une sélection ordonnée** dans le store (`orderedResources: {type, id}[]`). Les quatre listes de
  la barre en deviennent des vues : cocher une ressource l'ajoute à la fin, la décocher la retire.
  Il y a une seule vérité, et les sélecteurs de la barre comme les en-têtes de grille l'éditent.
- **Un en-tête de grille** : le nom devient un sélecteur toutes ressources (recherche, tous types)
  qui **remplace** la ressource à la même place. ◀ ▶ passent à la ressource suivante du même type.
  × ferme la grille. Une tuile « Ajouter une grille » complète jusqu'à 4. Le même principe vaut pour
  les colonnes de la mise en page « une colonne par ressource ».
- **Glisser une ressource de la fiche T n'importe où sur une grille** la remplace ; sur la tuile,
  l'ajoute. Toute la grille visée s'éclaire, avec « Déposer : afficher Salle 104 dans cette
  grille ». Le glisser porte un type de donnée distinct de celui d'un cours (`dataTransfer`) : les
  cases ne montrent pas leurs zones de dépose de cours, et un dépôt sur une case ne déplace rien.
  Le geste part du corps de la puce, jamais de sa croix, qui retire la ressource du cours.
- **L'alternative sans glisser** (RGAA, critère des mouvements de glisser) est le sélecteur de
  l'en-tête, au clic et au clavier. Pas de menu supplémentaire sur les puces de la fiche T.

### Ciblage automatique et cours à plus de 4 ressources

![Ciblage auto](visualiseur_evolutions/e5b-ciblage-auto.png)

- **Pas de punaise** : en ciblage automatique, la grille suit le cours cliqué, point.
- **Faut-il griser les contrôles de ressources en ciblage ?** Je ne le recommande pas. Le réglage
  est caché dans le panneau de réglages : des sélecteurs inertes sans raison visible, et dont on ne
  sait pas comment les ranimer, sont pires qu'un choix effacé. Je propose plutôt :
  - une **puce « Ciblage auto »** dans la barre, comme les puces des filtres cachés (« Semaine B
    seule × ») : le mode se voit sans ouvrir le panneau, et sa croix le coupe ;
  - **choisir une ressource à la main coupe le ciblage** (sélecteur de la barre, en-tête de grille,
    glisser depuis la fiche T), avec une notification « Ciblage auto désactivé » et « Réactiver ».
    Sans cela, le prochain clic sur un cours effacerait ce choix sans prévenir. Le glisser depuis la
    fiche T marche donc aussi ciblage actif : il le coupe, et le dit.
- **Plus de 4 ressources sur le cours** (deux classes, deux enseignants et une salle, par exemple),
  alors qu'il n'y a que 4 grilles. Aujourd'hui, la cinquième disparaît sans un mot. Je propose :
  - en ciblage, un **ordre fixe** : classes, enseignants, salles, personnels. La classe est la vue
    qu'on vérifie d'abord ;
  - les ressources en trop sont **annoncées sur la dernière grille** (« +1 : Salle 104 ») ; un clic
    l'affiche à la place de cette grille ;
  - hors ciblage, même annonce, dans l'ordre choisi par l'utilisateur.

**Challenge**

- **Pourquoi ne pas découpler les grilles des filtres ?** Deux sources (des filtres et une mise
  en page indépendante) donneraient deux réponses à la question « qu'est-ce que je regarde ? ».
  La sélection ordonnée suffit.
- **Couper le ciblage d'office** est un changement de mode implicite ; il est annoncé par la
  notification et réversible par « Réactiver ». **Décidé le 27 décembre** : un choix manuel coupe le
  ciblage.
- **Dépôt en mise en page assemblée** (une seule grille) : déposer une ressource pourrait l'ajouter
  aux filtres. Hors du besoin exprimé, je ne le propose pas.

## 6. Créer et placer un cours en dessinant une plage

![Créer en dessinant](visualiseur_evolutions/e6-creer-en-dessinant.png)

**Ce qu'il faudrait faire**

- **Le geste** : appuyer dans une case vide, étirer verticalement dans la même colonne de jour,
  puis relâcher. `BaseGrid` émet déjà `cell-mousedown`, `cell-mouseenter` et `cell-mousemove` (la
  grille des vœux s'en sert pour son pinceau), que `GridContainer` relaie. La plage se cale sur le
  pas horaire, avec une étiquette « mar. 10h – 12h · 2 h ».
- **La fiche de création rapide** (Floating UI, comme la fiche T) demande la matière (avec le
  focus), les classes, les enseignants, la durée et la semaine. Elle est préremplie **sans
  ambiguïté** : établissement du filtre, ressource si une seule est filtrée ou si l'on dessine dans
  sa colonne ou sa grille, semaine si une seule est affichée. « Plus d'options… » ouvre la fiche
  complète en fenêtre (`openRecordForm` avec `defaults`). « Créer et placer » crée le cours, puis
  le place, avec la fenêtre du point 3 en cas de conflit.
- **Le réglage** : une nouvelle section « Gestes sur la grille » dans le panneau de réglages réel
  (« Réglages de la grille », mémorisés dans ce navigateur), juste sous « Aide au placement » et
  dans le même style (interrupteur, phrase d'explication dessous) : « Créer un cours en dessinant »,
  activé par défaut. Elle n'est proposée qu'avec le droit de créer des cours.

**Challenge**

- **Ne pas casser la désélection** : un clic dans une case vide vide la sélection (`spec.md` § 6).
  La création ne démarre qu'après un déplacement d'au moins une case. Un simple clic garde son
  sens. Un double-clic pourrait créer un cours d'un pas, à voir.
- **Réglage personnel ou réglage d'établissement ?** Je propose le panneau du visualiseur : c'est
  une préférence de geste, pas une règle de l'établissement. Si l'intention est d'interdire la
  création à certains utilisateurs, c'est le **droit** de création qui doit le faire, pas un
  réglage (§ 13).
- **Un cours créé à la main sort de la chaîne des services** (il ne vient pas d'une
  `ServiceRepartition`) : il ajoute des heures au service de l'enseignant sans que le besoin le
  prévoie. C'est normal pour un ajout en cours d'année, mais le tableau TRMD le montrera comme un
  écart.
- **Plusieurs jours d'un coup** (étirer en largeur pour créer le même cours lundi, mardi et
  jeudi) : écarté pour l'instant, un cours n'a qu'un créneau.
- **Pas sur téléphone** : appuyer puis étirer y fait défiler.

## 7. Semaine A ou B en tirant le bord gauche ou droit

![Semaine A/B](visualiseur_evolutions/e7-semaine-ab.png)

**Aujourd'hui** (écran réel). En vue « toutes les semaines », un cours A et un cours B du même
créneau sont deux **demi-cartes** côte à côte, avec leur pastille. Déposer un cours A, B ou Q sur
une moitié de case fixe sa semaine (zones de dépose scindées, déjà livrées). À 1280 px, une colonne
de jour fait environ 110 px : une demi-carte fait environ 50 px, porte déjà le verrou, le retrait
et la pastille, et son titre est tronqué (« A… »).

**Le geste tel que demandé** : des poignées latérales au survol ; tirer le bord droit d'un cours
hebdomadaire jusqu'au milieu en fait un cours A, le bord gauche un cours B ; tirer un cours A vers la
droite le rend hebdomadaire. La puce « Hebdomadaire » de la fiche T devient un menu, pour le même
changement au clavier.

**Challenge**

- **Hebdomadaire ↔ quinzaine change le volume d'enseignement** : 1 h par semaine devient 1 h par
  quinzaine. Ce n'est pas un réglage d'affichage, et le serveur refuse **exprès** qu'un cours W
  devienne A ou B « lors d'un placement » (`Course.update`, garde décrite dans `spec.md`). Il faut
  une confirmation chiffrée et une méthode du serveur dédiée à ce changement explicite. Le chiffre
  de la confirmation suppose que le service compte bien une quinzaine pour une demi-heure par
  semaine, ce qui n'est pas le cas aujourd'hui (§ 10).
- **Sur les demi-cartes, le geste ne tient pas** : une poignée de 6 px sur une carte de 50 px, à côté
  de deux icônes et du glisser de la carte entière. Il faudrait d'abord élargir les colonnes.
- **Conditions** : vue « toutes les semaines » seulement, cours placé, non épinglé, simple (pas un
  cours composé parent, dont la semaine se déduit des enfants, `_sync_parent_week_type`), pas sur
  téléphone ; les poignées latérales et verticales (point 8) laissent les coins neutres.

### Si le vrai besoin est d'échanger A et B : ce que je préconise

![Échanger A et B](visualiseur_evolutions/e7b-echanger-a-b.png)

Le cas typique : SVT en semaine A et physique en semaine B, au même créneau, pour la même moitié de
5B, et l'on veut inverser. **Changer les semaines une par une est impossible** : le premier
changement met les deux cours en A, chevauchement strict que le serveur refuse. Il faut agir sur la
paire, en une seule transaction. Je préconise donc, **sans geste sur les bords** :

1. **« ⇄ Inverser A et B »** dans le pied de la fiche T quand la sélection contient des cours A et B
   au même créneau (une paire, ou plusieurs : toutes les moitiés d'une classe). C'est une méthode du
   serveur, par exemple `rpc_swap_week_types(course_ids)`, tout ou rien, refusée si un cours est
   épinglé.
2. **Le glisser sur l'autre moitié**, qui existe déjà : si la moitié visée est libre, la semaine
   change ; si elle est prise par l'autre cours de la paire, la fenêtre du point 3 propose
   **« Échanger les deux cours »** (retenu), qui échange aussi les semaines.
3. **La puce de semaine de la fiche T** devient un menu : Semaine A et Semaine B sans confirmation ;
   « Hebdomadaire… » avec confirmation, puisque le volume change.
4. **Toute l'année** : si l'intention est de changer quelle semaine du calendrier est « A », ce
   n'est pas une affaire de cours mais du calendrier des semaines
   (`generate_week_calendar(first_week_type)`).

C'est moins de travail que le geste (aucune poignée, deux méthodes du serveur et un menu), cela
fonctionne au clavier, et cela s'appuie sur ce que le point 3 apporte déjà.

## 8. Allonger ou raccourcir en tirant le bord haut ou bas

![Durée](visualiseur_evolutions/e8-duree.png)

**Ce qu'il faudrait faire**

- **Le geste** : des poignées haute et basse sur un cours placé. Le bord bas déplace la fin ; le
  bord haut déplace le début, et donc le créneau en même temps que la durée. Le pas est celui de la
  grille, et la plage reste dans les heures d'ouverture et respecte « ne pas chevaucher les
  récréations ». Pendant le geste, une étiquette donne la plage, la durée et ce qui gêne (le texte
  de l'infobulle de la heatmap, « Prof X a déjà… »).
- **Au relâchement** : un seul appel (`duration_minutes` et, pour le bord haut, `timeslot_id`). En
  cas de conflit strict, la fenêtre du point 3 s'ouvre. La notification offre « Annuler ».
- **Sans souris** : la puce de durée de la fiche T devient un sélecteur à pas (− 1 h 30 +).

**Challenge**

- **La durée, c'est du service** : +1 h sur un cours, c'est +1 h au service de l'enseignant et un
  écart avec le besoin prévu. On l'indique dans la notification, sans bloquer.
- **Le vrai besoin est peut-être de fusionner ou de scinder.** Transformer deux heures de maths en
  un bloc de 2 h, c'est allonger l'une **et** supprimer l'autre. Allonger seul ajoute une heure.
  Deux actions de fiche T, « Fusionner avec… » et « Scinder en deux », serviraient mieux ce cas.
  Elles sont à envisager, sans remplacer le geste.
- **Cours composés** : la durée d'un parent se déduit de ses enfants et de leurs décalages
  (`parent_timeslot_offset`). Le geste est exclu en vue compacte ; en vue détaillée, il reste
  possible sur un enfant, dans les limites du parent (à confirmer).
- **Petites cartes** : un cours de 30 min fait environ 37 px de haut. Des poignées de 6 px au survol
  suffisent sur ordinateur, mais pas sur téléphone, où le geste est exclu.

---

## 9. Retirer un cours en le glissant vers le volet des cours à placer

![Retirer vers le volet](visualiseur_evolutions/e9-retirer-vers-volet.png)

**Aujourd'hui.** Pour retirer un cours de la grille, on clique sur l'icône « Retirer de la grille »
de sa carte (minuscule sur les cartes réelles, à côté du verrou) ou de l'en-tête de la fiche T. Le
volet de gauche ne reçoit pas de dépôt (`Sidebar.vue` n'a aucun gestionnaire de dépôt).

**Ce qu'il faudrait faire**

- **Le volet, et lui seul quand il est affiché, devient une zone de dépose** pendant le glisser d'un
  cours **posé** sur la grille (pas d'un cours qui vient du volet) : il s'encadre et affiche
  « Déposer ici pour retirer de la grille ».
  Le dépôt appelle `onUnassignCourse`, le même chemin que le bouton actuel : le cours garde tout,
  sauf son créneau.
- **Le cours retiré arrive en tête du volet, sélectionné** : l'aide au placement montre aussitôt où le
  reposer. La notification offre « Annuler », qui le remet à son ancien créneau (et sa semaine).
- **Quand le volet n'est pas affiché, pas de dépôt** (décidé le 27 décembre) : volet replié par sa
  croix, réglé sur « jamais », masqué faute de cours à placer (réglage par défaut), ou tiroir masqué
  pendant le glisser sur téléphone (`GridContainer.vue`, `.is-dragging`). Ni la languette « N à
  placer » ni une bande ne reçoivent le cours, et rien n'apparaît pendant le glisser. On retire
  alors le cours par le bouton de sa carte ou de la fiche T.
- **Refus visible** : un cours verrouillé ne peut pas être retiré (le serveur refuse de changer le
  créneau d'un cours épinglé). La zone passe en orange avec « Cours verrouillé : déverrouillez-le
  pour le retirer » pendant le survol, au lieu d'un échec au dépôt.

**Challenge**

- **Sélection multiple** : si le cours glissé fait partie d'une sélection de plusieurs cours,
  faut-il les retirer tous, comme dans un explorateur de fichiers ? Pratique, mais le glisser
  actuel ne porte qu'un cours, et un retrait groupé par mégarde coûte cher. Je propose un seul cours
  dans un premier temps.
- **Cours enfant** (vue détaillée) : le dépôt fait exactement ce que fait aujourd'hui le bouton
  « Retirer de la grille » sur ce même cours. Pas de règle nouvelle.
- **Dépôt hors de toute zone** (relâché dans le vide) : rien ne se passe, comme aujourd'hui. Pas
  de retrait implicite, trop facile à déclencher par erreur.

## 10. Constat : le service compte une quinzaine comme une semaine

*Corrigé le 27 décembre 2026 : `Course.week_fraction()` et `weekly_average_duration_minutes`
(`timetable_preparation/models/course.py`), service de l'enseignant (`teacher.py`), `spec.md` (Course
et « Champs calculés HSA/sous-service réels »), guide « Comment le logiciel calcule » § 6, tests dans
`test_teacher_assignment.py`. Sur la base de démonstration, 10 enseignants sur 40 ont des cours en
semaine A ou B : leurs heures enseignées sur ces cours sont divisées par deux.*

**Ce que fait le code.** Le service réel d'un enseignant (`timetable_preparation/models/teacher.py`,
`taught_raw_duration_minutes` et `taught_weighted_duration_minutes`, d'où découlent les HSA et le
sous-service) additionne la durée de ses cours **sans regarder ni la semaine ni les périodes** : un
cours A, B ou Q de 1 h compte 1 h, comme un cours hebdomadaire, et un cours du seul premier
trimestre compte comme un cours de toute l'année.

**Ce qui n'est pas cohérent.** Le besoin, lui, divise bien par deux : une ligne de répartition
« une semaine sur deux » (`ServiceRepartition.periodicity = BIWEEKLY`) compte pour moitié dans le
service à couvrir (`service_planning.py`, coefficient 0,5). La génération des cours en fait un cours
de semaine `Q` (`course_generation.py::_week_type_for`). Résultat, pour une répartition de 1 h une
semaine sur deux : besoin 0 h 30, cours généré 1 h, service réel 1 h, soit **0 h 30 de surservice
fictif** par ligne. Un enseignant qui fait SVT à une moitié de classe en semaine A et à l'autre en
semaine B est compté 2 h pour 1 h faite chaque semaine.

**L'objet Alternance n'est pas fait pour ce calcul, tel qu'il est.** `Alternation` décrit **quelles
semaines du calendrier** ont lieu les cours (semaine A ou B, croisée avec des périodes), pour
l'export vers STS-web : le fichier transporte la liste des lundis, et c'est STS qui en déduit le
volume (le « 18/36 » n'est qu'une présentation). Côté Skolastix, `alternation_id` est un champ
calculé après coup, et le service ne le lit pas. On pourrait en tirer la fraction (nombre de
semaines de l'alternance sur nombre de semaines de l'année), mais :
- un cours `Q` n'a **pas** d'alternance (choix assumé : aucune liste de semaines ne veut dire « une
  semaine sur deux, on ne sait pas laquelle »), alors qu'il doit compter pour moitié ;
- le service compte aussi les cours **non placés**, et le besoin est en moyenne hebdomadaire
  forfaitaire (0,5), pas en semaines réelles ;
- les semaines réelles dépendent du calendrier généré et des vacances (17 semaines A pour 18
  semaines B, par exemple) : on comparerait un besoin forfaitaire à un service au calendrier.

**Ce que je préconise.** Une seule propriété du cours, la **durée hebdomadaire moyenne**
(`weekly_average_duration_minutes`) = durée × fraction des semaines, avec une fraction forfaitaire
alignée sur le besoin : 1 pour `W`, ½ pour `A`, `B` et `Q`, multipliée par la part de l'année
couverte par ses périodes s'il en a. `taught_raw_duration_minutes` et
`taught_weighted_duration_minutes` l'utilisent (la pondération s'applique ensuite), et tout ce qui
en découle suit (HSA, sous-service, synthèse TRMD, tableau de bord). L'alternance reste ce qu'elle
est : le calendrier exact, pour STS-web. Il faut le documenter dans `spec.md` (section sur les HSA),
écrire les tests (un cours Q de 1 h compte 0 h 30 ; deux cours A et B de 1 h comptent 1 h) et
vérifier les enseignants en sous-service ou surservice de la base de démonstration avant et après.
Ce correctif est **indépendant** des évolutions du visualiseur et peut passer en premier.

## 11. Points transverses

- **Annuler.** Les points 1, 3, 7 et 8 multiplient les modifications directes. Une notification avec
  « Annuler » (et <kbd>Ctrl</kbd>+<kbd>Z</kbd> pour la dernière action de la grille) rétablit l'état
  d'avant par le même chemin d'API. C'est simple pour un déplacement, un redimensionnement ou une
  duplication. Pour une suppression, la confirmation tient lieu d'annulation. — **fait** (gestes de la grille ; les champs
  de la fiche T se défont dans la fiche, pas de « Rétablir »).
- **Une alternative au clavier pour chaque geste** (RGAA) : sélecteur d'en-tête de grille (5), puce
  de semaine (7), puce de durée (8). La création (6) a déjà « Plus d'options… » et la fiche complète.
- **Droits** : les actions et les gestes n'apparaissent qu'avec le droit correspondant (écriture
  pour déplacer ou redimensionner, création, suppression), comme dans les listes.
- **Téléphone et tablette** : points 1 à 5 partout ; points 6 à 8 seulement à la souris (la
  préférence `pointer: fine`), selon la règle « CSS dans les composants partagés, pas de test
  d'appareil dans les écrans ».
- **Le réglage « Gestes sur la grille »** (maquette 6) regroupe la création en dessinant et le
  redimensionnement à la souris. Qui ne veut que glisser-déposer coupe le reste.

## 12. Ordre proposé

| Lot | Contenu | Dépend de |
|---|---|---|
| 0 | § 10 : durée hebdomadaire moyenne du cours, service et HSA corrigés — **fait** | — (indépendant) |
| A | Points 1 et 2 ; renommer « Cours à placer » ; libellé de l'assistant ouvert depuis le volet — **fait** (pas encore d'« Annuler » dans les notifications, § 11) | placement d'une sélection, placement souple |
| B | Point 3 : conflits structurés côté serveur, retrait atomique, fenêtre, échange, replacement — **fait** (sans case par cours gênant : il faut tous les retirer) | A (placement de la sélection depuis la grille) |
| C | Point 7 version « échanger A et B » (inverser une paire, menu de semaine), puis point 8 (poignées de durée, puce de durée), réglage « Gestes sur la grille » — **fait** ; durée et semaine dans le corps de la fiche T (l'en-tête n'avait pas la place) ; pas d'alerte en rouge pendant le geste, la fenêtre de conflit s'ouvre au relâchement | B (fenêtre de conflit, échange) ; 0 pour les chiffres de volume |
| D | Point 5 : sélection ordonnée, en-têtes de grille, glisser depuis la fiche T sur toute la grille, puce « Ciblage auto », annonce « +N » — **fait** pour « une grille par ressource » (la mise en page « une colonne par ressource » suit l'ordre, sans en-têtes modifiables ; les salles, relation possédée, se glissent depuis la fiche T depuis le 29 décembre) | — |
| E | Point 6 : création en dessinant — **fait** (fenêtre centrée plutôt que fiche flottante ; pas en mise en page « une colonne par ressource » pour le préremplissage de la colonne) | B, C (réglage) |
| A' | Point 9 : retirer en glissant vers le volet affiché (zone de dépose, refus) — **fait** (sans « Annuler », § 11) | — (peut rejoindre le lot A) |
| F | Point 4 : route de l'emploi du temps effectif, sélecteur, morceaux de cours selon les règles de l'impression — **fait** (recherche des élèves sur le serveur au-delà d'un seuil : pas encore, voir `roadmap.md`) | — |

Chaque lot suit le cycle habituel : le fonctionnel dans `spec.md` (sections « Grille temporelle »
§ 5 et § 6, « Fiche T »), les mécanismes dans `architecture.md` § 15.AL, puis le code et les tests.

## 13. Décisions à prendre

Tranché le 27 décembre : le bouton du volet passe par l'assistant et sa case de placement souple
(point 2) ; l'échange de deux cours est retenu (point 3) ; la vue élève suit les règles de
l'emploi du temps imprimé (point 4) ; pas de punaise, glisser sur toute la grille, pas de menu
« Afficher dans… », deux lignes dès trois grilles et aucun autre changement de mise en page, et
un choix manuel de ressource coupe le ciblage automatique, avec « Réactiver » (point 5) ; retrait par
glisser seulement vers le volet affiché, jamais vers la languette ni une bande (point 9) ; le service compte une quinzaine pour moitié, au forfait comme le besoin (§ 10, corrigé).

1. **Point 1** : la fiche complète s'ouvre-t-elle en fenêtre par-dessus la grille (proposé), ou en
   allant sur la liste des cours ?
2. **Point 2** : depuis le volet, la case de placement souple est-elle cochée par défaut (proposé),
   ou laissée décochée comme dans l'assistant ouvert depuis la liste ?
3. **Point 3** : la case « Replacer automatiquement les cours retirés » est-elle cochée par défaut ?
4. **Point 6** : réglage personnel du visualiseur (proposé) ou réglage de l'établissement ?
5. **Point 7** : le besoin est-il d'échanger A et B (préconisation du § 7 : inverser une paire,
   échange, menu de semaine, sans geste sur les bords), ou bien de passer un cours hebdomadaire en
   quinzaine (changement de volume, confirmation) ?
6. **Point 8** : faut-il aussi « Fusionner » et « Scinder » dans la fiche T ? *Abandonné le 29
   décembre : jugé peu utile par l'utilisateur.*
7. **Point 9** : glisser un cours d'une sélection multiple vers le volet retire-t-il toute la
   sélection, ou seulement ce cours (proposé pour commencer) ?
