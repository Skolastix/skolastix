# Feature Specification: Améliorations Fonctionnelles et Socle Technique pour l'Emploi du Temps Annuel

**Corpus** : spécification fonctionnelle UNIQUE de Skolastix, mise à jour au fil des évolutions (issue de l'ancien dossier spec-kit `specs/002-yearly-timetabling-core`, voir `AGENTS.md`).

**Created**: 2026-05-17

**Status**: Draft

## Clarifications

### Session 2026-05-17
- Q: Mode d'interaction et filtrage pour la gestion multi-établissement (Cité Scolaire) → A: Option A (Affichage contextuel : un menu déroulant global permet de sélectionner l'établissement actif. La grille et les listes n'affichent par défaut que ses ressources/classes/cours, tout en préservant la visibilité et la protection contre les conflits des professeurs et salles partagés).
- Q: Échelle et volume de données cibles (Stress-test & Performance) → A: Option B (Structure pilote / Petite taille : jusqu'à 500 élèves, 40 enseignants, 30 salles, 20 classes).
- Q: Déclarations de Hors-Scope (Out-of-Scope) → A: Option A (Exclusion de l'affectation nominative/individuelle des élèves dans les groupes, et de la synchronisation collaborative temps réel).
- Q: Résolution des conflits lors de la modification de structures déjà planifiées → A: Option A (Dépositionnement automatique des cours impactés vers le statut UNPLACED avec boîte de dialogue de confirmation et historique de diagnostic).
- Q: Consolidation visuelle des attributs divergents dans la Fiche T (Fiche Cours Cumulée) → A: Option A (Consolidation par Chips stylisées : les attributs communs s'affichent normalement et les attributs divergents sont regroupés sous forme de pastilles/chips avec un indicateur visuel de divergence et un badge de proportion comme `[2/3]`).
- Q: Positionnement de la Fiche T sur l'écran → A: Popin déplaçable (draggable) par glisser-déposer de son en-tête pour ne pas masquer la grille horaire en dessous.

## Out of Scope
Pour cette itération, les fonctionnalités suivantes sont explicitement exclues du périmètre technique et fonctionnel :
1. **Affectation nominative individuelle des élèves** : Le système gère uniquement les structures (Divisions, ClassParts, Groupes) avec leurs effectifs numériques globaux. Aucun suivi nominatif individuel ou gestion d'inscriptions d'élèves par fiche n'est inclus.
2. **Synchronisation collaborative temps réel** : La gestion des conflits d'édition simultanée par plusieurs utilisateurs (type Google Docs) est exclue. Le verrouillage standard de la base SQLite et des sessions utilisateur classiques suffit.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Saisie et gestion du socle via le CRUD Générique (Priority: P1)

En tant qu'administrateur scolaire, je veux pouvoir ajouter, modifier, lister et supprimer l'ensemble des ressources de base de l'établissement (Matières, Professeurs, Groupes, Salles, Classes, Parties de classe, Alternances, Sites, Matériels, Créneaux) via des formulaires et des listes unifiés et génériques, afin de ne pas avoir à réimplémenter du code répétitif pour chaque nouvel écran de saisie.

**Why this priority**: C'est le fondement indispensable de l'application. Sans saisie propre de l'ensemble de ces données de base interconnectées, aucun emploi du temps ne peut être planifié ou calculé.

**Independent Test**: L'utilisateur peut ajouter n'importe quelle ressource (ex: un nouveau Site ou un nouveau Matériel) via le système de formulaires génériques, et la voir instantanément dans la table générique associée, prête à être rattachée à des cours.

**Acceptance Scenarios**:

1. **Given** un formulaire générique de création vide pour n'importe quelle entité de base, **When** l'utilisateur remplit les champs requis et valide, **Then** la ressource est enregistrée en base de données et listée dynamiquement.
2. **Given** un cours existant, **When** le planificateur consulte sa fiche ou sa popin, **Then** il peut y rattacher de manière optionnelle ou obligatoire les différentes ressources correspondantes (Matières, Professeurs, Groupes, Salles, Classes, Parties de classe, Alternances, Sites, Matériels), et l'affecter à au plus 1 créneau (0 ou 1) de la grille.

---

### User Story 2 - Planification avancée annuelle (Alternances A/B, Groupes) (Priority: P1)

En tant que planificateur, je veux pouvoir définir des alternances (Semaine A / Semaine B) pour les cours en quinzaine, et découper mes divisions (classes) en sous-groupes (ex: demi-classes, groupes de spécialités), afin de gérer la complexité réelle d'un établissement scolaire.

**Why this priority**: C'est ce qui distingue un prototype d'un véritable outil d'emploi du temps annuel pour collèges et lycées.

**Independent Test**: L'utilisateur peut diviser la classe de "3ème A" en deux groupes "Groupe 1" et "Groupe 2", et planifier un cours de TP de Physique pour le "Groupe 1" uniquement en Semaine A, et un autre pour le "Groupe 2" en Semaine B.

**Acceptance Scenarios**:

1. **Given** une division existante, **When** l'utilisateur définit un découpage en groupes, **Then** ces sous-groupes deviennent éligibles comme destinataires d'un cours.
2. **Given** un cours de quinzaine, **When** le cours est assigné à la Semaine A, **Then** le solveur s'assure qu'aucun conflit n'est généré sur la semaine B pour les mêmes ressources.

---

### User Story 3 - IHM Métier : La Fiche T (Priority: P2)

En tant que planificateur, lorsque je sélectionne un ou plusieurs cours sur ma grille ou dans ma liste latérale, je veux voir apparaître une popin qui résume visuellement toutes les données de ces cours, par type de ressource liée (matière, enseignant, division, groupe, partie de classe, salle, personnel, matériel), afin d'avoir une vision synthétique claire de ma sélection. Si je n'ai sélectionné qu'un seul cours, je veux pouvoir modifier directement chacune de ces ressources depuis la Fiche T, sans avoir à ouvrir un autre écran. Je veux que cette popin, compacte, s'ouvre **à côté du cours cliqué** (à droite, ou à gauche ou dessous s'il n'y a pas la place) et ne réserve une ligne qu'aux ressources renseignées ; je veux pouvoir la détacher (glisser-déposer de son en-tête) pour la poser ailleurs sur l'écran, et je veux qu'elle disparaisse dès que je clique en dehors d'un cours ou que je quitte l'écran du Visualiseur (elle ne doit pas rester affichée, avec une sélection obsolète, derrière un autre écran de l'application).

**Why this priority**: Permet un diagnostic, une consultation et une correction rapide des ressources d'un cours (ou d'une sélection complexe de cours) sans surcharger l'écran principal ni multiplier les allers-retours vers un formulaire séparé.

**Independent Test**: Sélectionner un seul cours sur la grille, modifier directement l'une de ses ressources (ex: ajouter un enseignant) depuis la Fiche T, et valider que le changement est persisté et immédiatement répercuté sur la grille. Sélectionner ensuite 3 cours distincts, ouvrir la Fiche T, déplacer la popin par drag-and-drop, et valider que l'ensemble de leurs détails consolidés s'affiche fidèlement en lecture seule. Enfin, changer d'écran (ex: vers la liste des Enseignants) et valider que la Fiche T disparaît.

**Acceptance Scenarios**:

1. **Given** un seul cours sélectionné, **When** l'utilisateur ajoute ou retire une ressource (enseignant, division, groupe, partie de classe, salle, personnel, matériel) depuis la Fiche T, **Then** le changement est enregistré côté serveur (soumis aux mêmes règles de validation et de détection de conflit que toute autre modification de cours) et la Fiche T se met à jour avec l'objet cours complet renvoyé par le serveur (une modification pouvant en cascader une autre, ex: cascade `groups` ↔ `class_parts`).
2. **Given** un cours composé sélectionné dont `decomposition_status` n'est pas `FULLY_VENTILATED`, **When** la Fiche T affiche ses ressources, **Then** les ressources listées dans `underventilated_resource_ids` (absentes de tous ses enfants) sont visuellement signalées (fond rouge) dans leur étiquette respective.
3. **Given** plusieurs cours sélectionnés, **When** l'utilisateur ouvre la Fiche T, **Then** les attributs communs (ex: même matière) s'affichent normalement et les attributs divergents (ex: salles différentes) sont clairement identifiés et consolidés, en lecture seule (l'édition directe n'est proposée qu'à 1 seul cours sélectionné).
4. **Given** la Fiche T affichée, **When** l'utilisateur clique-glisse l'en-tête de la popin, **Then** la popin se détache du cours, suit le mouvement de la souris et se repositionne à l'endroit désigné, sans interférer avec la grille d'emploi du temps sous-jacente ; elle se raccroche au prochain cours sélectionné.
4bis. **Given** un cours sélectionné sur la grille, **When** la Fiche T s'ouvre, **Then** elle est accrochée à la carte du cours (flèche vers le cours), suit le cours au défilement et après un déplacement, et se masque pendant un glisser-déposer. Matière, enseignants, classes et salles ont toujours leur ligne ; groupes, parties de classe, personnels et matériels n'ont une ligne que s'ils sont renseignés, sinon un lien « Ajouter : … » les fait apparaître. L'en-tête porte la matière, la durée, l'alternance et les actions verrouiller, retirer de la grille et fermer.
5. **Given** la Fiche T affichée avec une sélection de cours, **When** l'utilisateur navigue vers un autre écran de l'application, clique en dehors d'un cours ou appuie sur Échap, **Then** la sélection est vidée et la Fiche T disparaît.
6. **Given** la Fiche T affichée, **When** l'utilisateur regarde son pied, **Then** il y trouve, selon ses droits sur les cours : **« Ouvrir la fiche »** (un seul cours) — la fiche complète du cours s'ouvre en fenêtre large (75 % de la largeur de l'écran, comme « Détail » dans la liste des cours) par-dessus la grille, filtres conservés, et la Fiche T se ferme ; avec <kbd>Ctrl</kbd>+clic ou un clic du milieu, la liste des cours s'ouvre dans un nouvel onglet sur ce cours ; **« Dupliquer »** (droit de création, modèle duplicable) — la copie, sans créneau ni verrou, arrive dans le volet des cours à placer, sélectionnée, pour que l'aide au placement montre aussitôt où la poser ; la **corbeille** (droit de suppression) — même parcours de confirmation que dans les listes (impact annoncé, puis confirmation) ; **« Placer les N »** (plusieurs cours, si le module de calcul est actif) — l'assistant de placement automatique s'ouvre sur la sélection (« Placer une sélection de cours »). L'en-tête, déjà plein, garde verrouiller, retirer de la grille et fermer.
7. **Given** un seul cours sélectionné dont une ressource compte beaucoup de valeurs (ex. les dix parties de classe d'une barrette de langues), **When** la Fiche T s'ouvre, **Then** chaque ressource tient sur deux lignes d'étiquettes au plus, suivies de « +N » ; « +N », ou l'entrée dans le champ pour le modifier, montre toutes les valeurs, « Réduire » les replie. Le titre de la Fiche T, comme celui de la carte du cours sur la grille et dans le volet, est la matière du cours, sinon son nom (un cours composé comme « Barrette LV1 6e » n'a pas de matière), « Aucune matière » à défaut.

---

### User Story 4 - Saisie et Gestion Générique des Vœux et Indisponibilités (Priority: P2)

En tant que planificateur ou enseignant, je veux pouvoir colorer une grille horaire réutilisable pour définir les préférences et indisponibilités des ressources qui en portent (enseignants, personnels non enseignants, salles, classes et cours — liste fermée, voir **ResourcePreference** §11 ; pas les groupes, parties de classe, matières, sites ni matériels) : rouge pour "Indisponible" (strictement bloquant), orange pour "Souhait d'absence" (pénalisé par le solveur), et vert pour "Souhait de présence" (favorisé/récompensé par le solveur), afin que l'emploi du temps généré respecte toutes les contraintes de l'établissement.

*(Cette user story est implémentée via l'architecture modulaire de Grille Temporelle unifiée décrite dans la section "Spécifications de l'Architecture de la Grille Temporelle", en configurant la grille avec `preferenceMode = 'edit'` et `coursesMode = 'none'`)*

**Why this priority**: C'est une fonctionnalité essentielle pour la flexibilité et la qualité globale de l'emploi du temps. La gestion générique évite de devoir réécrire un modèle de contrainte pour chaque type de ressource.

**Independent Test**: Définir une salle de sport (Gymnase) indisponible le lundi matin (Rouge), un enseignant souhaitant ne pas travailler le mardi après-midi (Orange), et une classe de Terminale souhaitant être libérée le mercredi matin (Orange) mais favorisant le jeudi matin (Vert). Lancer le solveur et valider que toutes ces règles de ressources diverses sont arbitrées et respectées.

**Acceptance Scenarios**:

1. **Given** la grille des vœux générique d'une ressource sélectionnée, **When** l'utilisateur clique-glisse avec le pinceau (rouge, orange, vert), **Then** les créneaux horaires stockent la préférence correspondante pour cette ressource.
2. **Given** une ressource affectée à un cours sur un créneau marqué en rouge pour elle, **When** le solveur tente de placer le cours, **Then** une contrainte dure (Hard Constraint) bloque ce placement.
3. **Given** une ressource affectée à un cours sur un créneau marqué en orange ou vert, **When** le solveur arbitre la solution, **Then** le score des objectifs (niveau medium, voir « Hiérarchie du score » ci-dessous) est respectivement pénalisé ou récompensé en fonction de la préférence.

### User Story 4b - Grille de Vœux en Multi-sélection et Légende Interactive (Priority: P2)

En tant que planificateur, je veux pouvoir sélectionner plusieurs enseignants (ou autres ressources) simultanément et visualiser une synthèse de leurs vœux sur la grille horaire du milieu :

*(Cette user story est implémentée via le composant de filtrage multi-critères "GridFilterBar.vue" et la superposition des couches de la grille temporelle décrits dans la section "Spécifications de l'Architecture de la Grille Temporelle")*

- Si un créneau a la même couleur (vert, orange, rouge ou neutre) pour tous les enseignants sélectionnés, le créneau s'affiche dans cette couleur pleine.
- Si le créneau a des préférences différentes ou partielles, il s'affiche dans un motif hachuré :
  - **Hachuré rouge** : au moins un enseignant est indisponible (rouge) sur ce créneau et les autres sont neutres.
  - **Hachuré orange** : au moins un enseignant souhaite éviter ce créneau (orange) et les autres sont neutres.
  - **Hachuré vert** : au moins un enseignant préfère ce créneau (vert) et les autres sont neutres.
  - **Hachuré bleu** : les contraintes diffèrent entre les enseignants (mélange de différentes couleurs actives, par exemple vert + orange, vert + rouge, etc.).
- Si je peins un créneau de la grille en multi-sélection, le vœu s'applique simultanément à l'ensemble des enseignants sélectionnés (ce qui le transforme en couleur pleine lors de l'actualisation).
- Je veux pouvoir ouvrir une popin d'aide contenant la légende complète de la grille en cliquant sur un bouton d'aide (point d'interrogation ❓) en haut à droite du composant.
- **Sélection obligatoire de période** : Lorsqu'un type de période est sélectionné (par exemple Trimestre), l'application sélectionne par défaut toutes les périodes de ce type. Pour assurer la cohérence logique des vœux, l'utilisateur ne peut pas décocher toutes les périodes : si la dernière période cochée restante est décochée par l'utilisateur, l'action est annulée et la période reste cochée.
- **Compteur numérique en multi-sélection** : Pour les cases hachurées (divergences/préférences partielles en multi-sélection), un compteur au format `X/Y` (ex: `2/3`) est affiché au centre de la case pour indiquer la proportion de ressources ayant une préférence active (non-neutre) sur ce créneau.
- **Tooltip détaillé dynamique** : Au survol d'une case de la grille, si et seulement si celle-ci présente une hétérogénéité (case hachurée indiquant des divergences temporelles ou entre ressources), un tooltip contextuel affiche le détail nominatif des vœux de chaque ressource sélectionnée par semaine (A/B/W) et par période d'application. Si les préférences sont parfaitement uniformes, le tooltip ne s'affiche pas pour ne pas surcharger l'interface. Ce tooltip se masque également automatiquement lors d'une action de dessin (clic enfoncé) pour libérer la vue lors de la saisie.

**Acceptance Scenarios**:
1. **Given** plusieurs enseignants sélectionnés, **When** la grille des vœux est affichée, **Then** les créneaux avec des préférences identiques sont colorés en couleur pleine, et les créneaux avec des préférences mixtes/partielles s'affichent sous forme hachurée (rouge, orange, vert ou bleu selon la règle).
2. **Given** plusieurs enseignants sélectionnés, **When** l'utilisateur clique ou glisse pour peindre un créneau, **Then** le vœu est sauvegardé en base de données pour chacun des enseignants sélectionnés en parallèle.
3. **Given** la grille de vœux, **When** l'utilisateur clique sur le bouton d'aide ❓ en haut à droite, **Then** une popin d'aide s'ouvre, affichant la légende des couleurs, des hachures, et le compteur numérique de multisélection.
4. **Given** un type de période actif, **When** l'utilisateur essaie de décocher toutes les périodes, **Then** la dernière période restante est maintenue cochée pour forcer au moins une période sélectionnée.
5. **Given** la grille de vœux en multi-sélection, **When** l'utilisateur survole une cellule hachurée (non uniforme), **Then** un tooltip s'affiche avec la répartition détaillée par ressource, et **When** la cellule survolée est uniforme (couleur pleine ou neutre) ou que le bouton de la souris est enfoncé (mode dessin/peinture), le tooltip disparaît immédiatement.

### User Story 5 - Navigation fluide et structurée via Notebooks Imbriqués et Multi-panneaux (Priority: P2)

En tant que planificateur, je veux naviguer dans l'application via une interface structurée sous forme d'onglets (notebooks) imbriqués configurables dynamiquement, et pouvoir diviser mes écrans de travail les plus bas en plusieurs panneaux redimensionnables verticalement par glisser-déposer, afin de visualiser et d'éditer simultanément différentes données (par exemple, afficher la liste des enseignants à côté de leur formulaire d'édition).

**Why this priority**: Cette ergonomie moderne élimine la navigation complexe par menus séparés, améliore la productivité en permettant le multi-panneaux côte à côte (ex: liste + formulaire), et standardise le squelette visuel complet de l'application sous forme de configuration déclarative.

**Independent Test**:
Charger une configuration JSON décrivant un arbre de notebooks avec au niveau 1 "Emploi du temps" (pleine largeur) et "Paramètres". Dans "Paramètres", accéder au sous-onglet "Enseignants" divisé verticalement en 2 panneaux : la liste générique à gauche et le formulaire générique à droite. Cliquer sur la barre de séparation entre les deux panneaux et la faire glisser pour modifier leur largeur respective. Vérifier que la nouvelle largeur est appliquée de façon fluide.

**Acceptance Scenarios**:

1. **Given** une structure JSON de configuration valide fournie à l'application, **When** l'application démarre, **Then** elle génère dynamiquement l'arbre complet des onglets à un ou plusieurs niveaux de profondeur, avec le titre, la couleur de fond ou la couleur de liseré supérieur définie pour chaque onglet.
2. **Given** un onglet feuille contenant plusieurs panneaux verticaux juxtaposés, **When** l'utilisateur clique-glisse sur la barre de séparation (splitter) située entre deux panneaux, **Then** la largeur des deux panneaux adjacents est mise à jour dynamiquement selon la position de la souris sans altérer leur rendu fonctionnel.
3. **Given** un onglet avec fond coloré défini dans le JSON, **When** l'onglet est rendu à l'écran, **Then** son en-tête affiche la couleur de fond spécifiée et son texte s'affiche en gras et en blanc.
4. **Given** un onglet avec liseré supérieur coloré défini dans le JSON, **When** l'onglet est rendu à l'écran, **Then** son en-tête affiche une bordure supérieure colorée de la couleur spécifiée.

---

### Edge Cases

- **Chevauchement de vœux et de cours verrouillés** : Si un cours est manuellement épinglé (pinned) sur un créneau qu'un professeur a marqué en rouge (Indisponible), le système doit alerter l'utilisateur de ce conflit direct.
- **Suppression d'une ressource utilisée par des cours placés** : supprimer un professeur, un personnel non enseignant, une salle, une classe ou un groupe alors que des cours qui l'utilisent sont placés sur la grille retire ces cours de la grille (leur créneau est libéré, leurs salles sont retirées, ils redeviennent « non planifiés »). Après la confirmation habituelle de la suppression, une seconde fenêtre, « Cours retirés de la grille », liste les cours touchés (nom et créneau ; ceux que l'utilisateur n'a pas le droit de voir sont seulement comptés) ; « Supprimer et retirer de la grille » confirme, « Annuler » ne change rien. La suppression et le retrait des cours forment une seule opération : si la suppression est refusée (par exemple une classe dont une partie de classe sert encore à un cours), aucun cours n'est retiré. La règle vaut pour toute suppression, y compris d'une sélection de plusieurs lignes (les cours touchés par plusieurs éléments ne sont listés qu'une fois) et par l'API (mécanisme : architecture.md § 15.AJ, « Suppression avec impact »).

## Requirements *(mandatory)*

### Nom du produit et des modules

Le produit s'appelle **Skolastix** : c'est la suite de gestion d'établissement scolaire, avec son socle
et tous ses modules. **Klepsydrix**, son nom historique, désigne désormais l'application **emplois du
temps** de la suite, c'est-à-dire les modules `timetable_*`.

| Où | Nom affiché |
|---|---|
| Logo, favicon, titre des pages, fenêtre et installateur de l'application de bureau, README, site, organisation et dépôt GitHub (`skolastix/skolastix`) | Skolastix |
| Présentation de l'emploi du temps (documentation, site) | « Klepsydrix, l'application emplois du temps de Skolastix » — jamais seul, comme s'il s'agissait d'un autre produit |
| Menus et écrans | Le nom fonctionnel (« Emploi du temps », « Pré-rentrée ») |
| Distribution Windows : installateur (`Skolastix-<version>-setup.exe`), archive, lanceur `Skolastix.cmd`, dossiers `%LOCALAPPDATA%\Programs\Skolastix` et `%LOCALAPPDATA%\Skolastix`, entrée de démarrage automatique | Skolastix (renommés avant la première version publiée : aucune installation à migrer) |
| Messages du serveur et de l'application de bureau, courriels, assistant IA, documentation | Skolastix ; l'assistant sait que l'application emplois du temps s'appelle Klepsydrix |
| Noms techniques : paquet `skolastix_desktop`, en-tête HTTP `X-Skolastix-Database`, cookies `skolastix_db` et `skolastix_session`, services systemd (`skolastix`, `skolastix-solver`), filtres fail2ban (`skolastix-*`), journaux (`/var/log/skolastix`, `skolastix.log`), préfixe des bases PostgreSQL (`skolastix_`), compte de démonstration `demo@skolastix.app`, adresses internes `skolastix:` et `skolastix-report:` des liens de l'assistant, variables d'environnement `SKOLASTIX_*` (l'ancien `KLEPSYDRIX_CONFIG` reste lu à défaut de `SKOLASTIX_CONFIG`) | Skolastix |
| Noms techniques encore en `klepsydrix` : crates Rust `klepsydrix_solver_*`, paquet Java `org.klepsydrix.heatmap`, quelques noms internes (réglages et fichiers temporaires) | Inchangés pour l'instant : les renommer touche la compilation du moteur |

Les futurs grands modules pourront recevoir à leur tour un nom en « -ix », formé sur une racine latine ou
grecque comprise dans les principales langues européennes, à côté de leur nom fonctionnel.

**Logo.** Un sablier vu de face, dont les deux triangles dessinent le X de Skolastix, avec un petit tas
de sable en bas : il garde le lien avec la clepsydre de Klepsydrix. Pictogramme blanc au trait dans un
carré indigo (`#6366f1`), comme avant.

### Modules de l'application

L'application est découpée en modules, que l'administrateur de l'instance choisit (voir
[architecture.md § 28](architecture.md)) :

| Module | Ce qu'il apporte à l'utilisateur |
|---|---|
| `base_school` (« Établissement ») | Établissements, matières, enseignants, personnels, élèves et responsables, classes, groupes, MEF, services (qui enseigne quoi à qui), périodes, vacances, comptes et paramètres. Toujours présent : c'est ce dont une application scolaire a besoin, emploi du temps ou non |
| `base_school_french` | Identifiants nationaux, carrière des enseignants, imports SIECLE et STS-web, export SIECLE, OMOGEN |
| `timetable_base` (« Emploi du temps ») | Cours, grille horaire et placement à la main, salles, matériels, alternances, vœux et contraintes, impression des emplois du temps |
| `timetable_preparation` (« Pré-rentrée ») | Horaires des services, TRMD, génération des cours, affectation des enseignants, répartition des élèves |
| `timetable_solver` | Calcul automatique, score, aide au placement |
| `timetable_french` | Remontée de l'emploi du temps vers STS-web |
| `llm_base` (« Assistant ») | Assistant conversationnel : répond aux questions sur les données et sur le logiciel, avec les droits de l'utilisateur, en lecture seule (voir « Assistant » ci-dessous) |

**Avec `base_school` seul**, le menu présente deux rubriques : « Établissement » (classes, groupes,
enseignants, personnels, matières, MEF, élèves, et les imports si `base_school_french` est là) et
« Paramètres ». Chaque module de l'emploi du temps reprend ensuite les menus qui le concernent dans les
rubriques actuelles (« Emploi du temps », « Pré-rentrée ») ; **avec tous les modules, le menu est
exactement celui d'avant le découpage** et « Établissement », devenue vide, n'est pas affichée. Le
« Tableau de bord » (ci-dessous), ajouté après le découpage, coiffe le menu quels que soient les modules.

**Modules actifs par base.** Les modules choisis pour l'instance sont actifs dans toutes ses bases. La
console d'administration permet, pour une base, d'en **désactiver** : le module disparaît alors de
cette base seulement (menus, écrans, champs qu'il ajoute, droits, rapports, accès par l'API, et
règles qu'il impose aux enregistrements des autres modules : sans `base_school_french`, un
établissement se crée sans code UAI, une matière sans code nomenclature), mais ses données restent et
reviennent s'il est réactivé. Un module dont dépend un module actif ne se désactive pas ; un module ne
se réactive pas avant ceux dont il dépend.

### Tableau de bord

*Statut : implémenté (décembre 2026), première version.* Mécanisme : [architecture.md § 28.Q](architecture.md).

**Pourquoi.** Le planificateur ouvre Skolastix pour avancer sa campagne (préparation de rentrée,
construction de l'emploi du temps, remontée STS-web). Le tableau de bord répond, dès la connexion, à
trois questions : **où en suis-je ?**, **qu'est-ce qui reste à traiter ?** et **l'emploi du temps
obtenu est-il bon ?** Il ne cherche pas à montrer que tout va bien : un indicateur qui n'appelle aucune
action n'y a pas sa place.

**Accès.** Entrée « Tableau de bord », **première du menu**, seule au-dessus des rubriques. C'est la page
ouverte à la connexion quand l'URL ne désigne pas un autre écran (une URL profonde garde la priorité).
Visible de tout compte de la base ; chacun n'y voit que ce que ses droits lui permettent de lire.

**Disposition.** Deux colonnes. À gauche (la plus large), les étapes d'avancement disposées en
serpentin — trois par ligne (deux si la colonne est étroite), une ligne de gauche à droite, la suivante
de droite à gauche, reliées par un trait coloré jusqu'à la première étape non terminée —, puis les
points à traiter. À droite, la dotation horaire globale puis la qualité de l'emploi du temps. Les
textes sont dimensionnés pour une lecture confortable au zoom 100 %.

#### 1. Avancement de la campagne

Une frise d'étapes, chacune avec son état et une ligne de détail chiffrée. L'état est **calculé** à
partir des données, jamais coché à la main :
- *à faire* : l'étape n'est pas commencée (condition de la dernière colonne ci-dessous) ;
- *terminée* : elle est commencée et aucun de ses points à traiter n'est *bloquant* ou *à corriger*
  (§ 2) — les points *à vérifier* n'empêchent pas une étape d'être terminée ;
- *en cours* : dans tous les autres cas.

Les étapes suivent l'ordre des phases de la pré-rentrée (MEF, Élèves, puis Services pourvus d'un
enseignant, Cours ; ordre revu le 2026-12-30). Une étape dont le module est absent ou désactivé disparaît de la frise. **Un clic sur une étape filtre
les points à traiter sur cette étape** ; un second clic retire le filtre.

| Étape | Module | Détail affiché | Commencée quand |
|---|---|---|---|
| Établissement | `base_school` | nombre de classes | au moins une classe existe |
| MEF | `timetable_preparation` | nombre de MEF | au moins un MEF existe |
| Élèves | `timetable_preparation` | classes avec élèves / total | au moins une classe a des élèves |
| Services | `timetable_preparation` | services pourvus / services qui ont des heures (un service à 0 h n'est pas compté) | au moins un service existe |
| Cours | `timetable_preparation` | nombre de cours (hors cours composés parents) | au moins un cours existe |
| Placement | `timetable_base` | cours placés / total (hors cours composés parents) | au moins un cours est placé |
| Salles | `timetable_base` | cours placés encore en attente de salle | au moins un cours placé a une exigence de salle |
| Remontée STS-web | `timetable_french` | cours à remonter | au moins un cours est placé |

L'étape « Services » appartient à `timetable_preparation`, qui porte les écrans des services : sans
lui, aucun service n'est visible dans l'application. Les étapes « MEF » et « Élèves » lui
appartiennent aussi : ce sont des étapes de la pré-rentrée, et elles nourrissent les pastilles de son
menu (voir « Menu de la pré-rentrée » ci-dessous). L'étape « Élèves » compte les classes et non les
élèves, pour ne pas charger tous les élèves d'un lycée à chaque affichage.

Une étape est donc terminée exactement quand ses points à traiter sont réglés : « Placement » l'est
quand plus aucun cours n'est non placé ni en violation d'une règle stricte.

#### 2. Points à traiter

Une liste d'anomalies. Chaque ligne donne un libellé, un nombre, sa gravité et son étape, et ouvre, d'un
clic, **la liste filtrée exactement sur les éléments comptés** : le nombre affiché et le nombre de lignes
de la liste ouverte sont toujours égaux (le serveur compte et filtre, y compris pour le point « Projets
d'accompagnement dont des cours n'ont aucun accompagnant », qui dépend du jour et se calcule à chaque
filtre — voir `architecture.md` § 5.I, point 6). Quand un écran permet de corriger directement (assistant de
ventilation, de génération…), la ligne propose cette action en plus du lien. Une anomalie à zéro n'est
pas affichée ; sans aucune anomalie, le bloc affiche « Rien à traiter ». Pendant le chargement, une
anomalie encore en calcul occupe déjà sa place, avec « … » à la place du nombre et sans lien, et les
anomalies à zéro restent affichées, grisées, jusqu'à la fin des calculs : les lignes ne bougent pas
sous le pointeur.

**Gravités**, dans l'ordre de tri :
- **bloquant** : empêche le calcul automatique ou l'export, ou rend l'emploi du temps invalide ;
- **à corriger** : le calcul tourne, mais son résultat sera faux ou incomplet (un élève qui ne suit pas
  un enseignement, une salle trop petite) ;
- **à vérifier** : situation souvent voulue, mais à confirmer (un enseignant en sous-service).

À gravité égale, l'ordre suit celui des étapes de la frise.

**Catalogue.** La liste est ouverte : chaque module apporte ses points à traiter sans toucher aux
autres. La colonne « V1 » marque ceux livrés dans la première version ; les autres sont retenus, à
livrer ensuite, dans l'ordre que l'usage dictera.

| Étape | Point à traiter | Module | Gravité | V1 |
|---|---|---|---|---|
| Établissement | Élèves absents d'une partition de leur classe (ils ne suivent aucun des cours de cette partition ; normal pour une option facultative) | `base_school` | à vérifier | |
| Établissement | Groupes dont l'effectif déclaré diffère du nombre d'élèves inscrits dans ses parties | `base_school` | à vérifier | |
| Établissement | Classes sans élève | `base_school` | à vérifier | ✔ |
| MEF | Classes rattachées à aucun MEF (elles ne reçoivent aucun service) | `timetable_preparation` | à corriger | ✔ |
| Services | Services sans enseignant | `timetable_preparation` | à corriger | ✔ |
| Services | Besoins non couverts par l'affectation automatique des enseignants | `timetable_preparation` | à corriger | |
| Services | Enseignants en sous-service par rapport à leur obligation | `timetable_preparation` | à vérifier | ✔ |
| Services | Enseignants en sur-service par rapport à leur obligation | `timetable_preparation` | à vérifier | ✔ |
| Services | Disciplines dont les besoins dépassent les moyens (HSA nécessaires) au-delà des HSA allouées | `timetable_preparation` | à vérifier | ✔ |
| Élèves | Élèves sans classe (inscrits mais pas encore affectés, voir §6ter « Élève sans classe ») | `base_school` | à corriger | |
| Élèves | Groupes de spécialité sous leur seuil d'ouverture | `timetable_preparation` | à vérifier | |
| Élèves | Élèves sans vœu de spécialité, ou dont un vœu n'est servi par aucun groupe | `timetable_preparation` | à corriger | |
| Cours | Services dont les heures ne sont pas entièrement couvertes par des cours générés | `timetable_preparation` | à corriger | |
| Cours | Cours composés non ou partiellement ventilés | `timetable_base` | bloquant | ✔ |
| Cours | Cours sans enseignant | `timetable_base` | à vérifier | |
| Cours | Cours sans public (ni classe, ni groupe, ni partie de classe, ni élève détaché) | `timetable_base` | à corriger | |
| Placement | Ressources dont les heures de cours dépassent les créneaux où elles sont disponibles (placement impossible par construction) | `timetable_base` | bloquant | |
| Placement | Services de demi-pension non conformes à la grille horaire (le calcul refuse de démarrer) | `timetable_base` | bloquant | |
| Placement | Cours non placés (hors cours composés parents) | `timetable_base` | à corriger | ✔ |
| Placement | Cours placés en violation d'une règle stricte (indisponibilité ajoutée après coup, cours verrouillé en conflit, salle trop petite ou inadaptée…) | `timetable_solver` | bloquant | ✔ |
| Placement | Cours qui privent une classe (ou un groupe d'élèves) ou un enseignant de pause déjeuner, un jour donné : les cours placés dont le retrait améliorerait la règle « Demi-pension : aucun service libre » | `timetable_solver` | bloquant | ✔ |
| Placement | Élèves sans place au réfectoire un jour donné (capacité d'un service dépassée), d'après la répartition au réfectoire | `timetable_solver` | à corriger | ✔ |
| Placement | Projets d'accompagnement dont des cours n'ont aucun accompagnant (§ « Élèves détachés et aménagements d'emploi du temps ») | `timetable_base` | à vérifier | |
| Salles | Cours placés en attente de salle (exigence portant encore sur un groupe de salles) | `timetable_base` | à corriger | ✔ |
| Salles | Cours dans une salle trop petite pour leur effectif | `timetable_solver` | à corriger | (dans les règles strictes) |
| Salles | Cours dans une salle d'un type inadapté | `timetable_solver` | à corriger | (dans les règles strictes) |
| Remontée STS-web | Anomalies bloquantes de l'audit d'export | `timetable_french` | bloquant | ✔ |
| Remontée STS-web | Avertissements de l'audit d'export | `timetable_french` | à vérifier | ✔ |

« Élèves sans classe », d'abord écarté parce que la classe d'un élève était obligatoire, redevient un
point à traiter : la classe est désormais facultative (§6ter, « Élève sans classe »). Les
salles trop petites ou inadaptées sont des règles strictes du placement : elles apparaissent, avec leur
libellé, dans la liste des cours en violation d'une règle stricte.

**Écrans ouverts par les points à traiter.** Chaque point ouvre une liste existante filtrée (classes,
cours, enseignants, TRMD), ou l'un des quatre écrans ajoutés pour l'occasion, tous en lecture seule :
- **Pré-rentrée › 1. Besoins › Tous les services (alignements)** (ancienne « Liste des services ») : tous les services, à plat (classe, groupe, matière,
  discipline, enseignants, effectif, durée hebdomadaire) ;
- **Pré-rentrée › Contrôle de la remontée STS-web** : les anomalies de l'audit d'export (gravité,
  contrôle, objet en cause, anomalie), sans avoir à lancer l'assistant d'export ;
- **Emploi du temps › Qualité** : voir § 4 ;
- **Emploi du temps › Règles strictes enfreintes** : un cours par ligne, avec les règles qu'il enfreint
  (libellé français pour les plus courantes, nom de la contrainte sinon).

Les points du module `timetable_solver` reprennent les contraintes du moteur (même définition, même
nom) : ils ne sont donc affichés que si ce module est actif. Les dépassements des **objectifs**
(trous au-delà de la tolérance, vœux orange non respectés…) ne sont pas des points à traiter : ils
relèvent de la qualité (§ 4).

#### 3. Dotation horaire globale

Graphique en anneau, à partir de la synthèse de la dotation (`TrmdDotation`, une ligne par
établissement, sommée sur tous les établissements ; 2026-12-30, lot 6 de `proposition_pre_rentree.md`,
avant : la synthèse TRMD et la ventilation `TRMDBudget`). Le centre affiche les **besoins totaux** (heures pondérées + ARE). Les
segments les répartissent :

| Segment | Calcul (somme sur les disciplines du TRMD de chaque établissement) |
|---|---|
| Heures postes employées | `min(total_needs, total_ressource_duration_minutes)` (`covered_duration_minutes`) |
| Heures supplémentaires nécessaires | `total_hsa_duration_minutes` (`need_hsa_minutes`) |

et un troisième segment, à part (anneau extérieur ou segment grisé), pour les **heures postes non
employées** (`total_gap_duration_minutes` : moyens au-delà des besoins, `unused_hp_duration_minutes`).
La légende donne les trois valeurs en heures. Sous l'anneau, une ligne compare les **HSA nécessaires**
aux **HSA de la DHG** saisie (`dotation_hsa_minutes`, « allouées (DHG) ») et passe en rouge en cas de
dépassement ; le point à traiter « Établissements dont les HSA nécessaires dépassent la DHG »
(`hsa_over_dhg`) le signale par établissement, à côté de celui des disciplines (ventilation).
Un clic ouvre l'écran « TRMD et dotation ». Sans dotation
saisie, la ligne l'indique (« aucune dotation saisie »). Le bloc n'existe qu'avec
`timetable_preparation`.

#### 4. Qualité de l'emploi du temps

Le bloc mesure l'emploi du temps **tel qu'il est en base** (placé à la main ou calculé), et non le
dernier calcul. Il est **fourni par le moteur de résolution** (module `timetable_solver`) : un trou, un
vœu respecté ou une amplitude y sont calculés par le même code que les contraintes, ce qui garantit que
le tableau de bord et le solveur parlent de la même chose (règle des semaines A/B, déduction du repas
BR-006 comprises). Sans `timetable_solver`, le bloc est absent.

Première version, deux indicateurs principaux :

- **Trous par élève** : somme des heures de trou hebdomadaires de tous les élèves, divisée par le
  **nombre total d'élèves** ;
- **Trous par enseignant** : somme des heures de trou hebdomadaires des enseignants, divisée par le
  **nombre total d'enseignants qui ont au moins un cours** (placé ou non).

**Dénominateur.** La moyenne porte sur toute la population, pas sur ceux qui ont des trous : un élève ou
un enseignant sans aucun trou compte pour zéro et pèse dans la moyenne comme les autres. Un élève sans
aucun cours placé compte aussi pour zéro : la moyenne n'a donc de sens qu'une fois le placement avancé,
ce que la frise rend visible. Tous les élèves qui ont une classe comptent ; un élève sans classe, qui
n'a pas encore d'emploi du temps, n'est pas compté, pas plus que les enseignants sans aucun cours (absents de l'emploi du temps de l'établissement). Le
nombre retenu au dénominateur est affiché sous la moyenne (« sur 812 »).

Le **trou hebdomadaire** a la définition de BR-003 : temps libre entre le premier et le dernier cours de
chaque journée (jamais les bords de journée), sommé sur la semaine ; avec des cours en alternance, on
calcule la semaine A et la semaine B et on retient la pire des deux ; la pause déjeuner est déduite
(BR-006) dès que la demi-pension est en place. Seuls les cours placés comptent.

Chaque moyenne est accompagnée du **maximum** et du **nombre d'élèves (ou d'enseignants) au-delà de
leur tolérance** (`max_gap_hours_per_week` de la contrainte de leur classe, ou de l'enseignant). Ce
nombre ouvre un nouvel écran **« Qualité »** (rubrique « Emploi du temps »), filtré sur ces lignes : il
liste chaque enseignant et chaque profil d'élèves (voir ci-dessous) avec son trou hebdomadaire et sa
tolérance, triés du plus grand trou au plus petit — y compris ceux qui n'ont aucun trou, en fin de liste.
L'écran reprend les mêmes statistiques en tête, à gauche de la liste.

**Emploi du temps d'un élève.** Le solveur raisonne sur les classes, les parties de classe et les
groupes, jamais sur les élèves. La moyenne par élève ne peut pas se déduire des trous de la classe :
si la moitié A a cours à 8h et la moitié B à 9h, la classe n'a aucun trou, mais chaque élève en a un.
Un élève suit un cours placé si l'une des conditions suivantes est vraie :
- le cours vise une de ses parties de classe (directement, ou par un groupe qui la contient) ;
- le cours vise sa classe sans la restreindre à des parties.

Une fois les élèves détachés implémentés, la règle devient celle de l'emploi du temps effectif
(§ « Élèves détachés et aménagements d'emploi du temps ») : cours détachés en plus, plages communes
et cours non suivis en moins, et le profil intègre les lignes actives de l'élève.

Les liens élève–partie de classe retenus sont ceux en cours (`student_class_part_links` sans date de
fin, comme partout ailleurs dans l'application : `Student.class_parts`). Les élèves qui ont exactement la même classe et les mêmes parties de classe ont le même
emploi du temps : le calcul se fait par **profil** (combinaison distincte classe + parties), pondéré
par le nombre d'élèves du profil — quelques centaines de profils au plus, même pour un grand lycée.

Indicateurs suivants, retenus pour plus tard : amplitude moyenne des journées (élèves, enseignants),
demi-journées libérées des enseignants, part des vœux orange respectés et des vœux verts obtenus,
nombre de jours de présence des enseignants, score `H / M / S` courant.

#### Fraîcheur

Les chiffres sont recalculés à chaque affichage de la page et par un bouton « Actualiser » ; pas de mise
à jour en temps réel. L'heure du calcul est affichée. Le bloc qualité, plus coûteux, se charge après les
autres, sans retarder l'affichage de la page.

#### Hors de la première version

À reconsidérer selon l'usage : personnalisation par l'utilisateur (choix et disposition des blocs) ;
historique et évolution dans le temps ; tableau de difficulté par enseignant (indisponibilités, charge)
avant calcul ; question à l'assistant à partir d'une anomalie.

### Menu de la pré-rentrée : un parcours guidé

*Statut : implémenté (décembre 2026).* Mécanisme : [architecture.md § 28.Q](architecture.md), « Le
menu guidé ».

**Pourquoi.** La rubrique « Pré-rentrée » alignait quinze entrées à plat, dans l'ordre où les
fonctionnalités avaient été ajoutées, et mêlait trois natures d'écrans : la saisie (MEF, services),
le contrôle (tableaux croisés, TRMD) et des assistants qui écrivent en base (génération,
affectation). Rien ne disait par où commencer ni ce qui restait à faire. La rubrique est désormais un
**parcours en quatre phases numérotées, dans l'ordre du calendrier de la campagne**, chacune avec son
état ; chaque écran de contrôle est rangé dans la phase qu'il vérifie. *Réorganisé le 2026-12-30 (lot 2
de `proposition_pre_rentree.md`, décisions 2, 3 et 7) : la version précédente comptait cinq
sous-groupes suivant les dépendances (1. Structure, 2. Services, 3. Contrôler, 4. Élèves,
5. Générer).*

| Phase | Écrans et assistants, dans l'ordre | État (étape du tableau de bord) |
|---|---|---|
| 1. Besoins (novembre – mars) | MEF · Services par classe · Tous les services (alignements) · Heures par discipline / MEF · Répartitions par discipline / division · Groupes de spécialité · TRMD et dotation | MEF |
| 2. Élèves (juin) | Élèves à regrouper / séparer · ▶ Affecter les élèves aux classes · ▶ Répartir les élèves dans les groupes | Élèves |
| 3. Équipes (juillet) | ▶ Affecter les professeurs · Heures par professeur / division · Professeurs par discipline / division | Services (services pourvus d'un enseignant) |
| 4. Cours (juillet) | ▶ Générer les cours | Cours |

La **liste des élèves** n'est pas dans la pré-rentrée : c'est une ressource, rangée dans
**Ressources › Élèves**, après « Groupes », avec ses deux voisins (**Liste · Projets
d'accompagnement · Aménagements**). « Tous les services (alignements) » est l'ancienne « Liste des
services » : son menu Actions propose « Aligner » et « Désaligner » sur une sélection de services de
plusieurs classes. Les groupes de spécialité se font en deux temps (lot 4 de la proposition,
réalisé le 2026-12-30) : l'écran « Groupes de spécialité » en « 1. Besoins », avant le TRMD, puis
l'assistant « ▶ Répartir les élèves dans les groupes » en « 2. Élèves » (4octies).

**L'ordre suit le calendrier, et respecte les dépendances entre écrans et assistants :**
- le **MEF** d'abord : c'est le gabarit des services ; le modifier ensuite se recopie champ par champ
  sur les services, sans écraser les retouches locales (§ 4bis) ;
- les **besoins** se chiffrent sur des effectifs prévisionnels, avant que les élèves ne soient connus :
  la répartition des moyens (TRMD) se fait en février – mars ;
- **Élèves à regrouper / séparer avant Affecter les élèves aux classes**, qui lit ces contraintes et
  donne une classe aux élèves qui n'en ont pas encore (§6ter, « Élève sans classe ») ;
  **Affecter les élèves aux classes avant Répartir les élèves dans les groupes**, qui met les élèves
  de chaque classe dans les groupes de spécialité ; ces groupes et leurs services (un par groupe)
  sont créés plus tôt, en « 1. Besoins › Groupes de spécialité », pour que leurs heures entrent dans
  le TRMD (4octies) ;
- **Affecter les professeurs avant Générer les cours** : l'affectation n'écrit que dans les services,
  et la génération recopie les enseignants des services dans les cours qu'elle crée. L'étape
  « Services » du tableau de bord, portée par « 3. Équipes », est terminée quand chaque service qui a
  des heures a son enseignant, à la main ou par l'assistant ;
- **Générer les cours protège les cours déjà placés** (2026-12-30, P8 de
  `proposition_pre_rentree.md`) : la génération supprime tous les cours avant de les recréer ; son
  écran de confirmation compte et nomme (dix noms au plus, les séances d'un même cours regroupées
  en « × N », puis « … et N autres ») les cours placés qui quitteront la grille, et le serveur refuse de générer tant que la case « Je confirme : les cours
  placés quitteront la grille » n'est pas cochée. La case n'apparaît que s'il y a des cours placés.
  Pas de génération partielle (par niveau) : Index la déconseille aussi.

**Un enseignement non ouvert cette année dans une classe** se met à **0 h** dans le service de la
classe (retouche locale) ; sa ligne est grisée dans les listes de services, et il ne compte ni dans les
besoins, ni dans l'affectation des enseignants, ni dans la génération des cours, ni dans le point à
traiter « Services sans enseignant ». Il n'y a pas d'état « désactivé » (décision 7 de la proposition).

**Guidage dans le menu :**
- **Pastille d'état** devant chaque sous-groupe qui porte une étape : *à faire* (cercle vide),
  *en cours* (point orange), *terminée* (coche verte). C'est l'état de l'étape du même nom dans la frise
  du tableau de bord, calculé de la même façon (§ « Tableau de bord » ci-dessus). Une étape illisible pour l'utilisateur (droits) ou
  absente (module désactivé) ne donne pas de pastille.
- **Compteur** à droite d'un écran : le nombre d'un point à traiter du tableau de bord qui ouvre cet
  écran (ex. « Services sans enseignant » sur « Tous les services (alignements) »). Même nombre que sur le tableau de
  bord ; masqué à zéro ; rouge pour *bloquant* et *à corriger*, orange pour *à vérifier* ; le libellé du
  point en infobulle. Un clic sur l'entrée ouvre l'écran comme d'habitude.
- **Icône « lancer »** (▶) devant les assistants : on distingue d'un coup d'œil ce qui consulte de ce
  qui écrit en base. Cette icône vaut pour **tout le menu**, pas seulement la pré-rentrée : toute entrée
  qui lance un assistant la porte (Placement automatique, imports STS-web et SIECLE, Grille horaire…).

Les pastilles et compteurs sont calculés quand la rubrique est dépliée (ou affichée en fenêtre, menu
replié), avec les données déjà chargées par les listes, et suivent chaque modification faite dans
l'application. Seule la rubrique « Pré-rentrée » a des pastilles et des compteurs pour l'instant.

Les adresses des écrans déplacés changent (le chemin de l'URL suit le menu) : un favori pris sur
l'ancienne adresse ne mène plus à l'écran. Les liens du tableau de bord et de l'assistant, qui
désignent un écran par son identifiant, suivent le déplacement.

### Assistant (module `llm_base`)

Conception et choix : [archive/reflexion_integration_llm.md](archive/reflexion_integration_llm.md) ; mécanismes :
[architecture.md § 28.P](architecture.md).

- **Accès** : bouton ✦ de la barre du haut ou Ctrl + . ; panneau latéral droit, redimensionnable comme
  les autres panneaux, qui reste ouvert pendant la navigation. Réservé au groupe « Assistant », attribué
  à tous les comptes de la base (à l'installation du module et à chaque création de compte) ;
  l'administrateur peut en retirer un compte.
- **Configuration, base par base** : quatre paramètres système, `LLM_ENDPOINT` (adresse, jusqu'à `/v1`,
  URL complète exigée), `LLM_API_KEY` (clé, paramètre secret : jamais renvoyée en clair), `LLM_MODEL`
  (nom ou alias du modèle) et `LLM_DAILY_TOKEN_QUOTA` (jetons par compte et par jour, nombre entier,
  0 = sans plafond). Une base neuve les reçoit préremplis pour Albert (DINUM), clé vide, quota de
  2 millions de jetons. Tant
  que l'un manque, le panneau explique quoi faire (lien vers les paramètres pour un administrateur),
  rappelle les exigences SecNumCloud et RGPD et renvoie à la page « Choisir un fournisseur
  conforme » (`user_doc/choisir_un_fournisseur_llm.md`).
- **Lecture seule** : l'assistant lit avec les droits de l'utilisateur, jamais les comptes, les droits,
  les filtres personnels ni les assistants (wizards). Il ne modifie rien : il donne la démarche et un
  lien vers l'écran. Toute écriture future sera confirmée par l'utilisateur.
- **Liens** : seuls les liens vers un écran accessible à l'utilisateur (`skolastix:<écran>?id=…&domain=…`)
  et vers un rapport (`skolastix-report:<rapport>?ids=…`) sont cliquables ; aucun lien externe.
- **Conversation** : dans le navigateur seulement (sessionStorage, par base et par compte), effacée par
  le bouton du panneau et à la déconnexion. Sous les bulles, au survol : **copier une réponse** (texte
  brut et mise en forme ; liens rendus par leur libellé, tableaux en colonnes pour un tableur),
  **modifier une question** (la suite de la conversation est effacée, puis la question modifiée est
  posée) et, sous une erreur, **réessayer**. Pas de conversations multiples ni d'avis sur les réponses :
  ils demanderaient de conserver des conversations. Le serveur ne journalise que des métadonnées.
- **Périmètre** : l'assistant ne traite que ce qui relève du logiciel et de l'organisation de
  l'établissement (emplois du temps, services, classes, salles, contraintes, calcul, TRMD, rentrée) ;
  toute autre demande est refusée en une phrase. Ces règles sont posées par le serveur : le navigateur
  ne peut pas les remplacer.
- **Limites** : 30 questions par minute et par compte ; quota quotidien de jetons par compte (question
  et réponse, tous allers-retours compris), au-delà duquel le compte est refusé jusqu'au lendemain ;
  8 appels au modèle au plus par question ; conversation de 200 messages au plus.

### Langue de l'interface

Chaque utilisateur choisit sa langue (français ou anglais) depuis le menu de son compte (sous-menu
« Langue ») ; sans choix,
c'est la langue de l'instance (français par défaut), et avant la connexion celle du navigateur. Deux
personnes connectées en même temps à la même base peuvent donc travailler l'une en français, l'autre
en anglais : menus, écrans, libellés des champs, messages d'erreur, et **rapports imprimés** (dans la
langue de celui qui imprime). Le choix est enregistré par base, puisqu'un compte existe par base.

Les valeurs livrées avec l'application (régimes, modalités de cours…) s'affichent traduites tant que
l'établissement ne les a pas modifiées ; une saisie de l'établissement reste telle quelle. Les textes
enregistrés en base par l'application elle-même (nom d'un cours composé) restent pour l'instant dans
la langue de celui qui les a créés.

Dans une autre langue que le français, les heures, dates et nombres suivent les conventions de cette
langue (en anglais : « 08:30 », « 17/12/2026 », « 1,234.5 ») et les quantités s'accordent (« 1 lesson »,
« 2 lessons ») ; le français garde les conventions habituelles de l'application (« 08h30 », « 1h30 »).

**Langue du destinataire.** Chaque personne (enseignant, personnel, élève, responsable) peut porter une
**langue pour les documents** (champ facultatif de sa fiche). Un document qui lui est destiné est alors
rédigé dans cette langue, quelle que soit celle de l'utilisateur qui imprime : un même PDF peut contenir
une page en français pour M. X et une page en anglais pour Mme Y, sans rien choisir au moment
d'imprimer. L'en-tête répété (« Édité le… — Page… ») suit la langue de chaque page. Sans langue pour
les documents, ou pour un document qui ne s'adresse pas à une personne (emploi du temps d'une salle,
d'une classe, liste des cours), c'est la langue de celui qui imprime. Aujourd'hui, les emplois du temps
d'un enseignant et d'un personnel suivent cette règle.

### Barre du haut, aide et choix de la base

> *Spécifié et implémenté le 2026-12-27.* Proposition et maquettes :
> [archive/proposition_barre_du_haut.md](archive/proposition_barre_du_haut.md) ; mécanismes :
> [architecture.md § 15.AP et § 16.H](architecture.md) ; guides : `user_doc/chef_etablissement_doc.md`
> (§ 3) et `user_doc/superadmin_doc.md`.

**Où l'on travaille, en tête du menu.** Le premier élément du menu latéral est le **sélecteur de
base** : l'établissement (plusieurs noms pour une cité scolaire), l'année scolaire (« 2026-2027 ») et
le **nom de la base** (« Emploi du temps », « Essai demi-groupes »). Une pastille aux initiales de
l'établissement le représente quand le menu est replié ; sur téléphone, il est en tête du tiroir. Un
clic ouvre la liste des bases où l'utilisateur a un compte, regroupées par établissement (avec le
code UAI), années les plus récentes d'abord, la base ouverte cochée ; au-delà de 7 bases, un champ
de recherche (établissement, code UAI, année, nom). « Toutes mes bases… » ouvre la page de choix de
base, qui affiche les mêmes libellés.

- **Changer de base** recharge l'application sur le même écran, sans la fiche qui était ouverte (les
  enregistrements diffèrent d'une base à l'autre). Une saisie non enregistrée déclenche d'abord la
  question habituelle (Enregistrer, Abandonner, Rester). La conversation de l'assistant est propre à
  chaque base.
- **Compte local** (identifiant et mot de passe propres à une base) : son mot de passe ne vaut que
  pour la base où il a été créé ; le sélecteur n'affiche qu'elle, avec ce message : « Votre mot de
  passe ne vaut que pour cette base. Pour en ouvrir une autre, déconnectez-vous et connectez-vous
  avec le compte de cette base. » Une même adresse ne prouve pas qu'il s'agit de la même personne
  d'une base à l'autre (l'administrateur d'une base écrit lui-même l'adresse des comptes locaux).
  Les comptes ENT ou OpenID voient toutes leurs bases.
- **Nom de la base** : saisi par celui qui crée la base (console d'administration, aujourd'hui le
  super-administrateur), à la création ou à la duplication, et modifiable au même endroit
  (« Renommer ») ; affiché en lecture seule dans « Paramètres système ». Sans nom, le sélecteur
  affiche le nom technique.
- **Plusieurs onglets** : chaque onglet garde la base qu'il a ouverte. Si un autre onglet ouvre une
  autre base, cet onglet affiche un bandeau (« Cet onglet affiche … ; un autre onglet a ouvert une
  autre base. Les enregistrements sont bloqués ici. ») et refuse tout enregistrement jusqu'à ce que
  l'utilisateur clique sur « Revenir à cette base » ; il continue d'afficher les données de sa base.

**La barre du haut** ne garde que trois éléments, de gauche à droite : ceux des modules (l'Assistant
IA), le menu **Aide** et le menu du **compte** (pastille aux initiales). Sous 1 024 px de large,
icônes seules ; sur téléphone, trois boutons, et le titre de l'écran garde sa place.

**Aide et forum.** Le menu « Aide » propose :

- **Aide sur « *écran* »** : la section du guide du chef d'établissement qui traite l'écran affiché
  (ou, à défaut, sa rubrique) ; absente si aucune ne s'applique ;
- **Guide de l'utilisateur** ; sur téléphone, le guide **Sur tablette et téléphone** en plus ;
- **Forum d'entraide** (poser une question, proposer une idée) et **Nouveautés** du site ;
- en pied, la **version** de Skolastix et la base ouverte, avec un bouton **Copier** qui place ces
  informations (et le navigateur utilisé) dans le presse-papiers, à coller dans un message du forum.

Les liens s'ouvrent dans un nouvel onglet. Les adresses sont celles du projet (site skolastix.app,
forum), sans réglage par instance ; le guide ouvert est celui de la version installée (`latest` tant
qu'aucune version n'est publiée).

**Le menu du compte** : nom et adresse ; **Apparence** (Clair, Sombre, Contrasté), mémorisée sur
l'appareil ; **Langue**, en sous-menu (chaque langue écrite dans sa propre langue, puis dans celle de
l'interface : « Deutsch — Allemand »), qui s'ouvre à côté du menu sur ordinateur et à sa place sur
téléphone ; Notifications, Installer l'application, Changer mon mot de passe (mêmes conditions
qu'avant) ; **Console d'administration** (administrateurs seulement) ; Se déconnecter ; **Me
déconnecter de tous mes appareils** (juste en dessous, absent de l'instance de démonstration).

**Sessions** (décidé le 2026-12-30, audit d'architecture SEC-5) :

- **Se déconnecter** ferme la session de ce navigateur pour de bon : le même cookie, recopié sur un
  autre poste (poste partagé, logiciel espion), est refusé ensuite. Les autres appareils du compte
  restent connectés.
- **Me déconnecter de tous mes appareils** ferme, après confirmation, toutes les sessions du compte,
  celle-ci comprise : tout le monde se reconnecte. Pour un compte ENT ou OpenID, dans toutes les
  bases où il a un compte. C'est aussi l'effet d'un changement de mot de passe, à ceci près que le
  changement de mot de passe garde ouvert le navigateur qui l'a fait. Refusé sur l'instance de
  démonstration (compte partagé : il déconnecterait tous les visiteurs).
- **Durée de vie** : une session expire après 12 heures sans activité, et dans tous les cas 12 heures
  après la connexion, même en restant actif (réglages `auth.session_idle_timeout_minutes` et
  `auth.session_absolute_timeout_minutes` d'`instance.yaml`).
- **Console d'instance** : se déconnecter d'une session ouverte avec le mot de passe maître (ou d'une
  session de super-administrateur) ferme toutes les sessions de console ouvertes avant ; les autres
  super-administrateurs se reconnectent pour y revenir.

### Tablette et téléphone

> *Spécifié et implémenté le 2026-12-23 (lots 1 à 4 du chantier) : consultation sur petit écran,
> installation, notifications, glisser-déposer au doigt.* Chantier et lots :
> [archive/plan_pwa_mobile.md](archive/plan_pwa_mobile.md) ; mécanismes : [architecture.md § 32](architecture.md) ;
> guide : `user_doc/tablette_et_telephone.md`.

Skolastix s'utilise aussi sur tablette et sur téléphone, dans le navigateur ou **installé sur
l'écran d'accueil** (application web installable, PWA) : il s'ouvre alors dans sa propre fenêtre,
sans barre d'adresse, et peut recevoir des notifications. Il n'y a pas d'application à télécharger
dans un magasin.

**Chaque appareil a son usage.** Le téléphone sert à consulter, la tablette à consulter et à
retoucher, l'ordinateur à construire :

| Usage | Téléphone | Tablette | Ordinateur |
|---|---|---|---|
| Consulter un emploi du temps (le sien, une classe, une salle) | Oui, jour par jour | Oui, à la semaine | Oui |
| Consulter une fiche, une liste | Oui (l'une après l'autre) | Oui | Oui |
| Petites retouches (une fiche, un champ) | Possible | Oui | Oui |
| Déplacer un cours dans la grille | Non | Oui, au doigt | Oui |
| Lancer un calcul | Non | Oui, comme sur ordinateur | Oui |
| Construire un emploi du temps, importer, paramétrer | Non | Non | Oui |
| Recevoir une notification | Oui (sur iPhone : application installée) | Oui | Oui (navigateur) |

« Non » veut dire que l'écran reste accessible et ne casse pas, sans être pensé pour cet appareil.

**Ce qui change sur un petit écran** (téléphone, moins de 640 px de large ; la même mise en page
sert à un ordinateur très zoomé) :

- **Menu** en tiroir, ouvert par le bouton ☰ de la barre du haut, refermé par le fond, Échap ou le
  choix d'un écran. Sur tablette, le menu reste à gauche, replié en icônes.
- **Barre du haut** : trois boutons (assistant, aide, compte) ; la base se choisit en tête du
  tiroir du menu (voir « Barre du haut, aide et choix de la base »).
- **Liste et fiche** : une seule à la fois. La liste occupe l'écran (le tableau défile
  horizontalement s'il a beaucoup de colonnes) ; ouvrir ou créer un enregistrement, ou choisir une
  ligne d'une liste maître, affiche la fiche ou la liste détail, avec un bouton « Retour à la
  liste » qui retrouve la liste telle qu'on l'a laissée (page, filtres, sélection).
- **Fiches** : une colonne.
- **Fenêtres** (popins, assistants) : en plein écran.
- **Cibles tactiles** : au doigt (tablette, téléphone), boutons et icônes cliquables font au moins
  44 px.
- **Emploi du temps** : un jour par écran sur téléphone, on glisse pour passer au jour suivant ; la
  semaine entière sur tablette. La fiche T s'ouvre accrochée au cours, à la largeur de l'écran. Sur
  téléphone, les filtres (établissement, enseignants, personnels, classes, salles) sont rangés dans un
  **tiroir** en bas de l'écran, ouvert par un bouton qui rappelle la sélection (« 6A ») ; les
  **réglages de la grille** s'ouvrent aussi en tiroir ; le volet **« Cours à placer »** se replie
  en languette (« 1 à placer ») qui l'ouvre en tiroir et le referme ; pendant le glisser d'un cours
  depuis ce tiroir, il s'efface pour libérer la grille, et revient au lâcher.

**« Mon emploi du temps ».** Sur tout appareil, le visualiseur s'ouvre sur l'emploi du temps de
l'enseignant rattaché au compte connecté (sans choix déjà fait) ; un compte sans enseignant rattaché
voit la première classe, comme avant.

**Ce qui est masqué :** sur téléphone, les entrées de menu qui lancent un calcul (placement
automatique, attribution des salles, optimisation).

**Calculer depuis une tablette.** Le calcul se fait au même endroit que depuis un ordinateur : dans le
navigateur ou sur le serveur, selon le réglage de l'instance, qui vaut pour tous les appareils. Dans
le navigateur, la même protection contre la mise en veille que sur ordinateur s'applique (voir « Où
tourne le calcul ») ; quitter l'application arrête le calcul.

**Glisser-déposer au doigt (tablette).** Un appui long saisit l'élément (un geste rapide fait
défiler, comme d'habitude) : un aperçu suit le doigt, la zone défile seule quand le doigt approche de
son bord, et le lâcher dépose. Cela vaut pour tout ce qui se glisse à la souris : cours de la grille
et du panneau des cours non placés, listes ordonnées, colonnes des listes. Dans la grille, l'aide au
placement colore les créneaux pendant le geste, comme à la souris.

**Installer.** Le menu du compte propose « Installer l'application » tant que Skolastix n'est pas
installé : l'installation se lance aussitôt là où le navigateur le permet (Chrome, Edge, Android) ;
ailleurs, un message donne la marche à suivre (Safari : Partager ou Fichier ; Firefox ne sait pas
installer d'application web).

**Mises à jour.** Une nouvelle version de Skolastix installée sur le serveur est prise au chargement
suivant de l'application, installée ou non : l'appareil ne garde jamais une ancienne interface.
L'application ne se recharge jamais d'elle-même au milieu d'une saisie.

**Notifications.** Elles s'activent **appareil par appareil**, depuis la page « Notifications » du
compte (bouton « Activer sur cet appareil ») ; l'application ne demande jamais l'autorisation à
l'ouverture. La page liste les appareils abonnés (chacun peut être retiré) et les événements, à cocher
un par un. Un clic sur une notification ouvre Skolastix sur le bon établissement et le bon écran.
Sur iPhone et iPad, il faut d'abord installer l'application sur l'écran d'accueil (iOS 16.4 ou plus
récent). Premiers événements, actifs par défaut, adressés à celui qui a lancé le calcul : **calcul
terminé**, **calcul arrêté** (avec le nom de celui qui l'a arrêté, si ce n'est pas l'auteur), **calcul en échec**. Rien ne s'affiche quand Skolastix est déjà au
premier plan (l'écran le dit). Pour un calcul dans le navigateur, c'est l'onglet qui l'a lancé qui
prévient, s'il n'est pas au premier plan. Le bouton « Envoyer un essai » vérifie qu'un appareil
reçoit bien les notifications.
Une notification ne contient jamais de donnée sensible. Les notifications n'existent pas sur
l'instance de démonstration, et l'administrateur de l'instance peut les couper. Dans la version
Windows, seule existe la notification de fin d'un calcul fait dans le navigateur ; Skolastix peut en
revanche y être installé comme ailleurs, dans sa propre fenêtre avec une icône dans le menu
Démarrer.

**Hors ligne.** Sans réseau, l'application affiche « Vous êtes hors ligne » ; elle ne garde aucune
donnée de l'établissement sur l'appareil. Rien ne se modifie hors ligne.

### Import et export de données

Fonction du socle, disponible sur **toute liste générique** et pour **tout modèle**, sans
développement propre à chaque écran (mécanisme : architecture.md § 29 ; chantier :
[plan_import_export.md](archive/plan_import_export.md)).

**Qui peut exporter.** Deux conditions cumulées : appartenir au groupe **« Export de données »**, et
avoir le droit de lecture sur le modèle. Les lignes exportées restent filtrées par les domaines de
l'utilisateur : un export ne montre jamais plus que l'écran (FR-017). Le groupe Admin implique
« Export de données » et « Import de données » ; les autres comptes n'en font pas partie par défaut,
l'administrateur les y ajoute dans « Comptes & droits ».

**Ce qui est exporté.** Depuis la section **« Importer / Exporter »** du menu « Actions » de la barre
de la liste (FR-022 ; intitulé « Exporter » ou « Importer » seulement pour un compte qui n'a qu'un
des deux droits) :
- les lignes **sélectionnées**, ou, sans sélection, **toute la liste telle qu'elle est affichée**
  (filtres et tri appliqués, toutes pages confondues), dans l'ordre affiché ;
- les **colonnes visibles**, sous leur libellé d'écran ;
- les **valeurs affichées** : libellé d'une sélection, nom de l'objet lié pour une relation, noms
  séparés par des virgules pour une relation multiple, « Oui »/« Non » pour un booléen en CSV.
- Une désignation incomplète (une ligne sélectionnée devenue inaccessible) est refusée, plutôt que
  de produire un fichier amputé d'apparence complète.

**Formats.** Excel (`.xlsx`), LibreOffice (`.ods`), CSV (UTF-8 avec BOM, séparateur point-virgule,
virgule décimale : ce qu'Excel ouvre correctement en français). Les classeurs gardent les types
(dates, nombres, booléens). Le XML générique n'est pas proposé : les formats propres à un système
tiers (STS-web, SIECLE) gardent leurs assistants dédiés.

**Copier vers un tableur (Ctrl+C / Cmd+C).** Sur une liste, avec au moins une ligne sélectionnée et
le droit d'exporter : les lignes sélectionnées (colonnes visibles, valeurs affichées, en-têtes
compris) sont copiées en texte séparé par des tabulations, que LibreOffice ou Excel collent en
cellules. Sans effet quand du texte est sélectionné à l'écran (copie normale du navigateur) ou quand
le curseur est dans un champ de saisie.

**Sécurité des fichiers.** Une valeur qui ressemble à une formule de tableur (`=`, `+`, `-`, `@` en
tête) est neutralisée à l'export, pour qu'un tableur ne l'exécute jamais. XLSX et ODS sont refusés
au-delà de 200 Mo une fois décompressés (« bombe ZIP »).

**Export compatible import.** Menu « Actions » › « Exporter pour réimporter » : le même export, avec
en tête une colonne `id` (identifiant externe), les relations désignées par l'identifiant externe de
leur cible (colonnes `champ/id`), les colonnes titrées par leur nom technique, et une relation à
plusieurs lignes (one2many) écrite sur une ligne par enfant. C'est le point de départ recommandé pour
modifier des données existantes dans un tableur puis les réimporter.

**Qui peut importer.** Appartenir au groupe **« Import de données »**, et avoir sur le modèle le droit
de création (lignes nouvelles) ou de modification (lignes existantes) ; un domaine de droits
s'applique aussi (une ligne hors domaine ne peut pas être mise à jour). Toutes les listes sont
importables, sauf un modèle qui le refuse explicitement (`__importable__ = False`) et les assistants.

**Déroulé de l'import** (menu « Actions » › « Importer… », assistant en quatre étapes) :
1. **Fichier** : CSV (séparateur et encodage détectés), Excel (`.xlsx`) ou LibreOffice (`.ods`),
   feuille au choix ; la première ligne non vide donne les noms des colonnes.
2. **Correspondance des colonnes** : proposée d'office (nom technique du champ, puis libellé, sans
   tenir compte des accents ni de la casse), corrigible colonne par colonne ; une colonne sans champ
   est ignorée, et signalée.
3. **Test** : l'import est exécuté en entier — conversions, relations, règles métier et contrôles
   d'intégrité compris — puis annulé. Le rapport donne, par ligne du fichier, chaque erreur.
4. **Import** : la même exécution, enregistrée **seulement s'il n'y a aucune erreur**.

**Règles d'import.**
- **Tout ou rien** : la moindre erreur annule tout l'import ; le rapport liste toutes les erreurs du
  fichier, pas seulement la première.
- **Identification des lignes** : une colonne `id` porte l'identifiant externe. Identifiant connu →
  la ligne met à jour l'enregistrement ; identifiant inconnu → elle crée un enregistrement qui porte
  cet identifiant (un fichier venu d'un autre logiciel, `logiciel_x.prof_1234`, se réimporte ensuite
  sans doublon) ; identifiant présent deux fois dans le fichier → erreur sur les deux lignes ;
  identifiant d'un enregistrement que l'utilisateur ne peut pas lire → refus, sans dire s'il existe.
  **Sans colonne `id`**, chaque ligne crée un enregistrement : réimporter deux fois le même fichier
  crée des doublons.
- **Relations** : `champ/id` désigne la cible par son identifiant externe ; `champ` par son nom affiché
  exact (à défaut, sans tenir compte de la casse), parmi les enregistrements lisibles. Introuvable ou
  porté par plusieurs enregistrements → erreur, jamais un choix au hasard. Une relation multiple
  (many2many) s'écrit comme une liste séparée par des virgules.
- **Lignes enfants (one2many possédé)** : une ligne dont les colonnes du parent sont vides continue
  l'enregistrement précédent ; ses colonnes `relation/champ` décrivent un enfant, `relation/id` son
  identifiant. **Par défaut**, on ajoute et modifie : les enfants existants absents du fichier sont
  conservés. L'option **« Remplacer les lignes enfants »** supprime les enfants absents ; le test
  annonce combien. Une seule relation one2many par import.
- **Valeurs** : dates `JJ/MM/AAAA` ou `AAAA-MM-JJ` ; nombres à virgule ou à point, espaces de milliers
  tolérés ; booléens oui/non, vrai/faux, 1/0, x ; sélection par sa valeur ou son libellé ; une cellule
  vide d'une colonne associée vide le champ. Un champ obligatoire absent d'une création est signalé
  par son libellé.
- **Plafond** : 10 000 lignes par fichier par défaut, réglable par le paramètre système
  `DATA_IMPORT_MAX_ROWS`.
- L'auteur des enregistrements créés ou modifiés (champs d'audit) est l'utilisateur qui importe.

**Export avec choix des colonnes.** Menu « Actions » › « Exporter en choisissant les colonnes… » :
une fenêtre propose l'arbre des champs exportables de la liste ; une relation se déplie pour exporter
un champ de l'objet lié (ex. « Établissement Principal / Code UAI »), sur trois niveaux au plus. Les
colonnes choisies s'ordonnent (monter, descendre, retirer). Une cible que l'utilisateur ne peut pas
lire donne une cellule vide, sauf son nom. Format et export compatible import au choix.

**Modèles d'export.** Un choix de colonnes s'enregistre sous un nom, pour la liste concernée ; il est
**privé** (vu de son seul auteur) ou **partagé** (vu de tous). Seul l'auteur le modifie ou le
supprime. Une colonne qui n'existe plus (champ d'un module retiré) est écartée à l'application du
modèle, avec un message, sans bloquer l'export.

**Correspondances mémorisées.** Après un import réussi, la correspondance colonne → champ est gardée
pour cette liste et ce même en-tête de fichier (aux accents, à la casse et aux espaces près) ; elle
est reproposée au fichier suivant qui a les mêmes colonnes, ce que l'assistant signale. Partagée par
toute la base. Une colonne dont le champ a disparu depuis est à réassocier.

**Coller depuis un tableur (Ctrl+V / Cmd+V).** Sur une liste, avec le droit d'importer : des lignes
copiées dans LibreOffice ou Excel ouvrent l'assistant d'import, avec le collage comme fichier. Les
colonnes collées sont associées, dans l'ordre, aux colonnes visibles de la liste ; une première ligne
identique aux en-têtes de la liste (copiée avec Ctrl+C) n'est pas importée. La suite est celle de
tout import : correspondance, test, import. Sans effet quand le curseur est dans un champ de saisie.

### Champs de saisie des fiches

*Statut : implémenté (décembre 2026), chapitre 3 de [l'audit de design et RGAA](archive/audit_design_rgaa.md).*
Mécanismes : [architecture.md § 31.E](architecture.md).

**Choisir un enregistrement lié (many2one, many2many).** La frappe filtre la liste sans tenir compte
des majuscules ni des accents (« eleve » trouve « Élève »). La liste propose 8 résultats au plus,
puis :
- **« Rechercher plus… »** ouvre la liste complète de l'écran concerné, avec sa recherche, ses
  filtres, ses regroupements et ses tris, pour choisir une ligne (many2one) ou en cocher plusieurs
  (many2many, bouton « Ajouter (n) ») ;
- **« Créer « xxx » »** crée l'enregistrement d'après le seul texte saisi, quand le modèle n'exige
  qu'un libellé (un groupe, par exemple) ;
- **« Créer et modifier… »** ouvre la fiche de création dans une fenêtre, préremplie avec la saisie.

Un champ peut masquer ces créations (listes fermées : niveaux, civilités…) ; elles disparaissent
d'office sans le droit de créer. Tout cela vaut aussi dans les cellules d'une liste modifiable ; une
valeur choisie par une fenêtre y est enregistrée aussitôt. Un many2one choisi s'ouvre par le bouton flèche placé à sa droite,
dans une fenêtre au-dessus de la fiche (ou, selon le champ, sur l'écran de l'enregistrement). Dans
un many2many, choisir une valeur ferme la liste ; les valeurs déjà choisies n'y figurent plus ; une
étiquette prend la couleur de son enregistrement quand il en a une. **Une valeur enregistrée n'est
jamais masquée** : si elle ne fait plus partie des choix proposés (filtre, droits), elle reste
affichée en pointillés, avec la mention « Valeur hors de la liste proposée ».

**Listes ordonnées** (salles d'un cours, cours d'une contrainte d'ordre…) : chaque ligne se déplace
par sa poignée, à la souris ou au clavier (Espace, flèches, Espace) ; un retrait s'annule depuis la
notification qui le confirme.

**Booléens** : une case à cocher ; l'interrupteur est réservé aux réglages qui prennent effet
immédiatement. **Couleurs** : une palette de 12 teintes nommées, accordées à la charte et lisibles
sous un texte blanc. **Champs en lecture seule** : lisibles, en texte secondaire.

**Relations « possédées »** (lignes d'une fiche, par exemple les répartitions d'un service) : en
étiquettes avec une fenêtre de liste, ou, selon l'écran, en liste modifiable directement dans la
fiche. Un bouton de relation résume ce qui est lié (« 12 élèves ») au lieu d'une simple loupe.

**Heures et créneaux** : une heure hors de la plage permise n'est plus corrigée en silence ; elle
reste affichée, le champ signale l'erreur et l'enregistrement est refusé. Les récréations ne
proposent que les créneaux de la journée de l'établissement.

**Photos et fichiers** : la photo s'agrandit d'un clic ; « Prendre une photo », « Remplacer… » et
« Supprimer » sont des boutons explicites. Un fichier se dépose sur son champ ; un fichier trop
lourd est signalé dans la page ; supprimer une photo ou effacer un fichier s'annule depuis la
notification. **Clé secrète** (clé d'API de l'assistant…) : la saisie d'une nouvelle valeur peut être
relue avant d'enregistrer (œil dans le champ) ; la valeur enregistrée, que le serveur ne renvoie
jamais, ne peut pas être affichée.

### Élèves détachés et aménagements d'emploi du temps

> *Statut : conçu le 2026-12-23, implémenté le 2026-12-24 (lots 1 à 5).* Mécanismes techniques
> (emploi du temps effectif, ressource du solveur, actions par ligne des listes, confirmation à
> l'enregistrement, impression) : [architecture.md § 33](architecture.md). Guide :
> `user_doc/chef_etablissement_doc.md`, § 8.4.

**Pourquoi.** Certains élèves ont un emploi du temps individuel, différent de celui de leur classe :
- **ULIS** (unité localisée pour l'inclusion scolaire, l'ancienne UPI ; circulaire 2015-129) : un
  dispositif, pas une classe. L'élève est inscrit dans une classe ordinaire, sa *classe de
  référence*, et va en regroupement avec le coordonnateur selon son projet personnalisé de
  scolarisation (PPS) ;
- **UPE2A** (élèves allophones arrivants ; circulaire 2012-141) : l'élève est inscrit dans une
  classe ordinaire et en sort quelques heures (6 à 9 h) pour le français langue seconde, avec une
  inclusion qui augmente par étapes au fil de l'année ;
- **SEGPA** en inclusion dans une classe générale, **PPS** sans ULIS (séances de SESSAD,
  ergothérapie sur le temps scolaire), changement de groupe de besoin.

SIECLE ne transmet que la classe de référence, le MEF et un « regroupement » : l'emploi du temps
individuel est à construire par le logiciel d'emploi du temps. Aujourd'hui, Skolastix ne le permet
pas : un élève ne suit des cours qu'à travers sa classe et ses parties de classe, et une partie de
classe appartient obligatoirement à la classe de l'élève (6ter, « Cohérence de division »). Pour qu'un
élève de 4e B suive les maths de la 4e A, il faudrait créer dans la 4e B une partition à son seul nom,
que le cours viserait ; mais ses propres cours de 4e B, en classe entière, le viseraient aussi au
même moment : conflit, sans moyen de dire lequel il suit.

#### Deux notions

1. **Élève détaché dans un cours.** L'élève est ajouté à un cours qui ne vise ni sa classe, ni ses
   parties de classe, ni ses groupes : un cours d'une autre classe, le regroupement ULIS, une séance
   d'ergothérapie. Ce cours est **prioritaire** : là où il recouvre un cours de la classe, il le
   remplace, sans qu'on ait rien à retirer. Le remplacement ne porte que sur la **plage commune**,
   en heures et en semaines : un regroupement ULIS de 10 h à 11 h sur des maths de 10 h à 12 h
   rend l'élève aux maths à 11 h ; un regroupement en semaine A ne le retire des maths que les
   semaines A.
2. **Cours non suivi.** L'élève ne suit pas un cours de sa classe, et rien ne le remplace. Sert
   aussi à la variante « cours entier » : pour que l'élève de l'exemple rate toutes les maths, on
   ajoute une ligne « non suivi » sur ce cours de maths.

Une ligne vise toujours un **cours réel** (simple ou enfant), jamais un cours composé parent, qui
n'est qu'un conteneur.

Un cours peut n'avoir pour public que des élèves détachés (regroupement ULIS, ergothérapie) : il
n'est pas un « cours sans public » au sens des points à traiter, et ses élèves détachés comptent
comme ressource pour la règle de la dernière ressource d'un cours (1. Course) : un cours
d'ergothérapie sans enseignant, avec un seul élève détaché, est valide.

Les **dispenses annuelles** (EPS…) ne relèvent pas de ces notions : elles seront un objet distinct
du futur module de suivi des absences, si le besoin se confirme.

#### Données

Les lignes **appartiennent à l'élève** : il n'existe qu'une liste par élève, quel que soit le
nombre de ses dispositifs, et le dispositif n'y est qu'un motif. Une ligne (nom technique à choisir,
par exemple `StudentCourseAdjustment`, dans le module `timetable_base`) porte :

| Champ | Contenu |
|---|---|
| Élève | obligatoire |
| Cours | obligatoire |
| Mode | **détaché** ou **non suivi** |
| Dispositif | facultatif : un projet d'accompagnement (`StudentAccompanimentProject`) **de cet élève**, dont le type porte un emploi du temps aménagé |
| Date de début, date de fin | avec un dispositif : vides par défaut, la ligne suit alors les dates du projet (ci-dessous) ; elle peut aussi avoir les siennes. Sans dispositif : date de début obligatoire, date de fin facultative |
| Commentaire | facultatif, texte mis en forme (FR-024 ; texte court de 255 caractères jusqu'à `timetable_base` 1.10.0, texte long sans mise en forme jusqu'à 1.11.0) |

Le dispositif reste facultatif : un élève ULIS a toujours aussi un PPS, et rattacher ses lignes à
l'un ou à l'autre ne change rien à son emploi du temps ; et le PPS arrive parfois tard, alors que
l'emploi du temps ne doit pas l'attendre.

**Nomenclature des dispositifs** (`RefAccompanimentProjectType`) :
- une case **« porte un emploi du temps aménagé »** : oui pour ULIS, UPE2A et PPS ; non pour PAP,
  PAI et PPRE, qui aménagent la pédagogie, pas l'emploi du temps. Elle ne sert qu'à filtrer le
  dispositif proposé sur une ligne ; l'assistant d'affectation des élèves aux classes n'est pas
  concerné ;
- un type **UPE2A**, qui manque aujourd'hui.

**Règles de cohérence**, bloquantes :
- un mode **détaché** vise un cours que l'élève ne suit pas déjà par sa classe, ses parties ou ses
  groupes ; un mode **non suivi** vise un cours qu'il suit par l'une de ces voies ;
- pas deux lignes pour le même élève et le même cours sur des périodes qui se recouvrent (sinon un
  « détaché » et un « non suivi » se contrediraient) ;
- les dates d'une ligne rattachée à un dispositif restent dans celles du projet ;
- **un élève détaché est une ressource comme une autre** : il ne peut pas être détaché dans deux
  cours qui se chevauchent (heures, semaines et périodes des deux lignes). C'est une ressource
  comme les autres, ni plus ni moins, y compris pour le solveur : mêmes refus dans la grille, mêmes
  signalements dans les règles strictes (§ « Méthode de travail et solveur »). Un recouvrement entre un cours où l'élève est détaché et un cours de sa
  classe n'est **pas** un conflit : c'est la règle de priorité.

La règle « Cohérence de division » des parties de classe (6ter) est inchangée : le détachement
passe à côté d'elle, par construction.

#### Dates qui suivent le projet

Une ligne rattachée à un dispositif et dont les dates sont vides prend celles du projet : quand le
projet change de dates, elle suit, sans rien à actualiser. C'est le cas courant (un détachement
ULIS aussi long que le PPS) et le défaut d'une ligne créée depuis la fiche du projet. Une ligne
rattachée après coup dont les dates sont identiques à celles du projet se voit proposer de les
vider.

Une ligne qui a ses propres dates (une étape d'inclusion UPE2A qui s'arrête en février) peut être
touchée quand le projet change de dates. **À l'enregistrement du projet**, une fenêtre de
confirmation liste les lignes concernées et propose :

| Situation de la ligne | Proposition |
|---|---|
| Dans la nouvelle période | Rien. Exception : une borne égale à l'ancienne borne du projet (la dernière étape finissait avec lui) est proposée au décalage, case pré-cochée |
| Déborde de la nouvelle période | La raccourcir à la nouvelle période (par défaut), ou la détacher du projet |
| Entièrement hors de la nouvelle période | La clore ou la supprimer |

Si, avec leurs nouvelles dates, des détachements entrent en conflit (un élève détaché dans deux
cours en même temps), l'enregistrement est refusé avec le nom de l'élève. La fenêtre vient avant
l'enregistrement : sans elle, la règle « les dates d'une ligne restent dans celles du projet »
le refuserait.
Elle repose sur un mécanisme générique de confirmation à l'enregistrement (l'enregistrement renvoie
les effets à confirmer, l'utilisateur choisit, l'enregistrement est rejoué), réutilisable ailleurs.

#### Emploi du temps effectif d'un élève

À une date donnée, l'élève suit :
1. les cours de sa **structure** : ceux qui visent sa classe sans la restreindre à des parties, ou
   une de ses parties de classe en cours (directement ou par un groupe) ;
2. **plus** les cours où il est **détaché** (ligne active à cette date) ;
3. **moins**, pour chaque cours de la structure, sa plage commune (heures et semaines) avec un cours
   où il est détaché ;
4. **moins** les cours **non suivis** (ligne active à cette date), en entier.

Ce calcul est **le seul**, partout : élèves d'un cours (onglet « Élèves » de la fiche cours, où un
élève détaché porte la mention « détaché » et un élève partiellement remplacé la mention
« partiel »), droits d'accès (un élève ne voit que ses cours), emploi du temps imprimé de l'élève,
trous par élève du tableau de bord (§ 4 : le profil devient classe + parties + lignes
actives), exports. Les vues de la classe et de l'enseignant ne changent pas : les maths de la 4e B
restent de 10 h à 12 h ; seule la liste des élèves présents varie selon l'heure.

#### Méthode de travail et solveur

**Les classes d'abord, les aménagements ensuite**, comme le recommande la méthode d'EDT et comme
l'impose le menu de Skolengo : on calcule l'emploi du temps des classes, puis on saisit les
détachements et on place les cours propres aux élèves détachés (regroupement ULIS…).

**Le solveur traite l'élève détaché comme toute autre ressource**, dans les deux moteurs
(SolverForge et Timefold), au même titre qu'un enseignant ou un personnel non enseignant :
- **règle stricte « Conflit d'élève détaché »** : deux cours où le même élève est détaché ne se
  chevauchent pas. Elle compose les mêmes conditions que les autres conflits de ressources (jour,
  semaine, période du cours, hiérarchie des cours composés, chevauchement horaire), plus une
  seule condition propre : les **périodes des deux lignes** de l'élève se recouvrent. Un élève
  détaché de septembre à février dans un cours, puis de mars à juin dans un autre au même créneau,
  n'est pas en conflit ;
- **la règle de priorité reste hors du moteur** : un cours où l'élève est détaché n'est jamais
  comparé aux cours de sa classe ;
- comme la grille recalcule le score après chaque action manuelle, le même contrôle s'applique au
  glisser-déposer, sans code à part ; la règle apparaît, avec son libellé, dans les règles strictes
  enfreintes du tableau de bord ;
- **cours composés** : le solveur ne place que les cours de premier niveau ; les élèves détachés
  d'un cours enfant sont portés par son parent, comme les autres ressources (1. Course) ;
- **pas de vœux** : les élèves n'ont pas de vœux ni d'indisponibilités (`ResourcePreference`), ni
  détachés ni autres ;
- **pas de verrouillage automatique ni d'avertissement** au lancement du calcul. Un nouveau calcul
  peut changer le cours de la classe que remplace un détachement (le français au lieu des maths) :
  ce risque est assumé, et l'emploi du temps de l'élève montre toujours ce qu'il suit réellement.

Écartés, faute de besoin avéré : une donnée de référence « remplace : maths de la 4e B » comparée
après chaque calcul ; une contrainte du solveur sur la matière à remplacer.

#### Écrans

- **Ressources › Élèves › Aménagements**, juste après **Projets d'accompagnement** (2026-12-28 ; l'entrée
  était sous Emploi du temps, loin des projets qui la justifient) : toutes les lignes (élève, cours,
  mode, dispositif, dates effectives, état *en cours / à venir / passé*). La fiche range ses champs en
  deux groupes, « Aménagement » (élève, cours, mode, dispositif) et « Période » (dates ; les dates
  effectives n'apparaissent que si la ligne suit celles de son projet). L'entrée rejoindra la
  rubrique de gestion quotidienne quand elle existera, avec les dispenses et les absences.
- **Fiche de l'élève**, onglet « Emploi du temps aménagé » : ses lignes (dispositif en colonne),
  modifiables ; le cours se choisit comme tout enregistrement lié (« Rechercher plus… » ouvre la
  liste des cours, avec ses filtres). Son emploi du temps effectif se consulte par l'impression
  (ci-dessous), pas dans l'onglet.
- **Fiche du projet d'accompagnement** : les mêmes lignes, filtrées sur ce projet.
- **Fiche cours et Fiche T** : **« Élèves détachés » est une ressource du cours comme les autres.**
  Dans la Fiche T, elle a sa ligne quand elle est renseignée, sinon un lien « Ajouter : élèves
  détachés » (comme les groupes ou les personnels) ; dans la fiche cours, un champ du même nom. Le
  champ montre les élèves dont une ligne *détaché* sur ce cours est en cours ou à venir (sans date
  de fin, ou une date de fin non passée). C'est aussi le chemin du moteur de droits : « un élève ne
  voit que ses cours » devient `class_parts.students.user_id`, `divisions.students.user_id` ou
  `detached_students.user_id`. Ajouter un
  élève crée une ligne *détaché* sans dispositif, qui commence aujourd'hui (ou au premier jour de
  l'année scolaire, si elle n'a pas commencé) ; ses dates et son dispositif se précisent ensuite dans
  les lignes de l'élève. Retirer un élève clôt sa ligne la veille si elle avait commencé, la supprime
  sinon.
- **Fiche du projet d'accompagnement** : champ « Accompagnants » et action « Affecter les
  accompagnants aux cours » (§ suivant).
- **Ressources › Élèves › Projets d'accompagnement** (nouvelle entrée) : tous les projets, avec les heures
  d'accompagnement quand le module emploi du temps est actif (§ suivant).

**Emploi du temps imprimé de l'élève.** Un nouvel état imprimé **« Emploi du temps (élève) »**,
sur le même gabarit que les emplois du temps imprimés existants (classe, groupe, partie de classe,
personnel, salle, matériel), une page par élève. Il est proposé sur deux ressources :
- **les élèves** (fiche ou liste) : les élèves choisis ;
- **les classes** (fiche ou liste), sous le nom **« Emplois du temps des élèves »** : tous les élèves
  des classes choisies, classe par classe, dans l'ordre alphabétique. Il s'ajoute à « Emploi du
  temps (classe) », qui reste l'emploi du temps de la classe, sans les aménagements.

Il imprime l'emploi du temps effectif à la date du jour (au premier jour de l'année scolaire si elle
n'a pas commencé) :
- un cours partiellement remplacé n'est imprimé que sur les heures réellement suivies, avec la
  mention « partiel » : maths de 11 h à 12 h sous le regroupement ULIS de 10 h à 11 h ; avec une
  ergothérapie de 10 h 30 à 11 h 30 au milieu de maths de 10 h à 12 h, deux morceaux de maths
  (10 h – 10 h 30 et 11 h 30 – 12 h) encadrent l'ergothérapie ;
- les morceaux ne se chevauchent jamais (c'est la règle de priorité) et tombent toujours sur les
  lignes de la grille : un cours commence sur un multiple du pas horaire et dure un multiple de ce
  pas ([architecture.md § 10.C](architecture.md)), donc toute plage commune et tout reste aussi ;
- un cours non suivi n'est pas imprimé ; un cours où l'élève est détaché l'est comme les autres.

**Filtre « Élèves » du visualiseur.** La barre du visualiseur a un sélecteur **« Élèves »**, à côté
des enseignants, personnels, classes et salles, quand la base compte des élèves et que l'utilisateur
a le droit de les lire. La liste est rangée par classe ; la recherche trouve un nom ou une classe
(« 6A »). Pour chaque élève choisi, la grille montre **son emploi du temps effectif, avec les règles
de l'impression ci-dessus, à la même date** : morceaux réellement suivis, mention « partiel », cours
où il est détaché comme les autres, cours non suivis absents. Un bandeau sous la barre rappelle
l'élève, sa classe et ses groupes, la date, et que **déplacer un cours le déplace pour tous les
élèves qui le suivent** : un élève n'est pas une ressource du placement. Glisser un morceau déplace
le cours entier ; un morceau n'a pas de poignées de durée. En vue assemblée, un morceau s'efface
devant le cours entier quand une autre ressource choisie l'affiche déjà ; la mise en page « une
grille par ressource » compare plusieurs élèves (◀ ▶ passent à l'élève voisin, dans sa classe
d'abord). Le ciblage automatique ne choisit jamais d'élève : il retire ceux qui sont choisis, et
choisir un élève à la main le coupe, comme toute ressource. La grille se recalcule après chaque
changement d'un cours.

#### Accompagnants (AESH)

Un élève peut être accompagné par un AESH, individuel ou mutualisé (un AESH pour plusieurs élèves).
L'AESH doit apparaître dans les cours de l'élève, pour que son emploi du temps se construise et se
lise comme celui de tout personnel.

- **Le projet d'accompagnement porte ses accompagnants, datés.** Un lien (nom technique à choisir)
  relie le projet à un personnel non enseignant (`NonTeachingStaff`, quel que soit son rôle saisi),
  avec une date de début et une date de fin. Comme pour les lignes de l'élève, des dates vides
  veulent dire « celles du projet », et la fenêtre de confirmation du changement de dates du projet
  traite aussi ces liens. Plusieurs liens peuvent être actifs en même temps : deux AESH qui se
  partagent les heures notifiées d'un élève, ou un AESH individuel et un AESH collectif d'ULIS.
- **Un changement d'accompagnant ne clôt pas le projet.** Le PPS et ses dates viennent de la
  notification de la MDPH, et ne changent pas quand l'AESH change. Clore le projet pour en rouvrir
  un obligerait à rattacher de nouveau les lignes de l'élève, et casserait l'historique. On clôt le
  lien de l'ancien AESH et on en ouvre un pour le nouveau, comme pour l'appartenance d'un élève à
  une partie de classe (`StudentClassPartLink`).
- **Action « Affecter les accompagnants aux cours »**, sur la fiche du projet : un assistant en trois
  étapes (calcul, affectations proposées, résultat). Chaque accompagnant **dont le lien est actif à
  la date de l'action** est proposé pour les cours que l'élève suit (emploi du temps effectif) à
  cette date ; une case « Affecter » par ligne, cochée, puis « Appliquer ». L'action peut être
  relancée sans risque : elle ne propose que ce qui manque. Les **indisponibilités**
  de l'AESH (ses vœux rouges, comme pour tout personnel) sont respectées : deux AESH qui se partagent
  un élève, l'un le matin et l'autre l'après-midi, n'ont chacun que leurs cours.
- **Les cours ne sont pas datés.** Leurs personnels non enseignants décrivent la situation **du
  moment**, comme les parties de classe d'un élève ne retiennent que ses liens en cours. Quand l'AESH
  change, on relance l'action : elle ajoute le nouveau et propose de retirer l'ancien (ci-dessous).
  L'historique est dans les liens datés. Un AESH différent selon les semaines relèvera de
  l'emploi du temps quotidien (séances datées).
- **Un AESH est une ressource comme une autre** : il ne peut pas être dans deux cours en même temps,
  et le contrôle générique s'applique. L'action ne passe donc pas en force, elle laisse de côté et
  liste dans son compte rendu :
  - les cours que l'élève ne **suit que partiellement** (maths de 10 h à 12 h, regroupement ULIS de
    10 h à 11 h) : l'AESH, affecté au cours entier, serait aussi dans le regroupement de 10 h à 11 h ;
  - les cours où l'AESH est **déjà pris** au même moment (un autre élève accompagné, ailleurs), ou
    **indisponible** (vœu rouge).

  Exemple : « 14 cours affectés ; 2 laissés de côté : Mathématiques 4e B (suivi partiellement),
  Français 5e A (Mme Durand déjà en SVT 4e C) ». L'utilisateur tranche à la main.
- **Les retraits sont proposés, jamais automatiques.** Quand l'emploi du temps de l'élève a changé,
  l'action liste, avec une case « Retirer » décochée, les cours où l'accompagnant figure alors
  qu'aucun des élèves qu'il accompagne ne les suit plus. Un AESH peut avoir été ajouté à un cours pour une autre raison : on ne
  le retire pas sans confirmation.
- Comme les détachements, l'affectation des accompagnants se fait **après** le calcul. Ensuite, un
  nouveau calcul les prend en compte comme toute ressource d'un cours.

**Suivi des heures d'accompagnement.** Le projet porte un champ facultatif **« Heures
d'accompagnement notifiées »** (durée hebdomadaire, celle de la notification de la MDPH). Une
nouvelle entrée **Ressources › Élèves › Projets d'accompagnement** (module `base_school`, qui porte le modèle)
liste tous les projets : élève, dispositif, dates. Le module `timetable_base` y ajoute, par une
extension du modèle, des durées hebdomadaires calculées à partir de l'emploi du temps effectif de
l'élève et de ses liens d'accompagnement actifs :

| Durée | Calcul |
|---|---|
| Heures de cours de l'élève | Ses cours effectifs, morceaux compris |
| Heures accompagnées | La part de ces heures où au moins un de ses accompagnants actifs est affecté au cours |
| Heures notifiées | Saisies sur le projet |

plus le **nombre de cours sans accompagnant** et un indicateur **« En dessous de la notification »**
(heures accompagnées inférieures aux heures notifiées), filtrable. Avec des alternances, une durée
est la **moyenne des semaines A et B** (un cours d'une semaine sur deux compte pour moitié), comme
une notification hebdomadaire. Ces durées sont des champs calculés du projet, non stockés ; un projet
sans accompagnant actif n'a rien à calculer et vaut zéro partout. Retenus pour plus tard : le détail
par accompagnant sur chaque lien, la couleur selon l'écart à la notification.

**Point à traiter.** « Projets d'accompagnement dont des cours n'ont aucun accompagnant »
(*à vérifier* : la notification ne couvre pas forcément toutes les heures), module `timetable_base`.
C'est un compteur ordinaire sur les projets d'accompagnement, avec un domaine sur le champ calculé
`nombre de cours sans accompagnant > 0`, compté par le serveur comme tous les domaines du tableau de
bord (le champ, calculé chaque jour à nouveau, déclare une méthode de recherche : `architecture.md`
§ 5.I, point 6), et marqué *différé* (calcul serveur plus coûteux). Il ouvre l'écran « Projets
d'accompagnement » filtré sur ces projets : même ressource, même domaine, donc même nombre.

**Cours sans accompagnant.** L'onglet « Emploi du temps aménagé » de la fiche de l'élève liste, dans
une liste intégrée en lecture seule, une ligne par couple *cours sans accompagnant × accompagnant
disponible* à ce moment-là, c'est-à-dire ni dans un autre cours sur ce créneau, ni indisponible
(vœu rouge). Les accompagnants de l'élève (lien actif) viennent en premier, puis les autres
accompagnants de l'établissement (personnels liés à au moins un projet), pour un remplacement ; une
colonne l'indique. **Un bouton « Affecter » sur chaque ligne** affecte l'accompagnant au cours, en
un clic ; la liste se met à jour (le cours disparaît, et l'accompagnant n'est plus proposé ailleurs
sur ce créneau).

Ce bouton repose sur un **mécanisme générique d'actions par ligne** des listes (`GenericList`,
listes intégrées comprises), à construire pour l'occasion et réutilisable partout : la
configuration de la liste déclare des boutons de ligne (libellé, icône, méthode du modèle à
appeler, condition d'affichage évaluée sur la ligne, confirmation facultative). Un clic appelle la
méthode par l'appel générique de méthode, avec les droits habituels, en lui passant la ligne ; dans
une liste intégrée, la méthode est celle de l'enregistrement de la fiche, et la fiche se recharge
ensuite.

#### Plus tard

- **Droit pour un enseignant** de détacher un élève dans ses propres cours.
- **Filtre « Élève » du visualiseur**, avec les morceaux de cours (carte découpée quand le
  détachement est au début ou à la fin du cours, carte recouverte et atténuée quand il est au
  milieu) ; utile au-delà des aménagements (vérifier l'emploi du temps d'un élève à options).
- **Feuille d'appel** : mentions « détaché » et « partiel », quand la vie scolaire existera ; un
  aménagement daté s'appliquera alors aux séances (voir
  [reflexion_annees_versions_edt_quotidien.md](reflexion_annees_versions_edt_quotidien.md)).
- **Dispenses annuelles**, dans le module de suivi des absences.

### Functional Requirements

- **FR-001**: **Moteur CRUD Générique (Socle)** : Le système doit fournir un mécanisme générique côté backend et frontend pour générer les formulaires et les listes pour toutes les entités de base (y compris les nomenclatures) : *Matières, Professeurs, Groupes, Salles, Classes, Parties de classe, Alternances, Sites, Matériels, Créneaux, MEFs, Disciplines, Missions, Méthodes d'élection et Périodes*.
- **FR-002**: **APIs Génériques** : Le backend doit exposer des points d'accès API unifiés, typés et réutilisables pour les opérations CRUD de chaque type de ressource de base. Les mises à jour s'effectuent via la méthode HTTP `PATCH` (au lieu de `PUT`) pour permettre des modifications partielles et groupées (bulk updates). Le serveur ne met à jour en base de données que les champs qui ont été explicitement fournis dans le corps de la requête JSON (grâce à l'utilisation de `exclude_unset=True` sur le schéma Pydantic de validation). Seules les champs modifiés dans la vue formulaire (ou la vue liste si elle est en mode édition) sont envoyés au serveur.
- **FR-003**: **Composants Frontend Réutilisables** : Le frontend doit utiliser des composants de tableau (`GenericList`) et de formulaire (`GenericForm`) dynamiques pour éviter la duplication de code pour tous les types de ressources.
- **FR-004**: **Génération Dynamique Low-Code via OpenAPI** : Les formulaires (`GenericForm`) et les listes (`GenericList`) du panneau d'administration doivent être générés dynamiquement par le frontend en introspectant le schéma OpenAPI (`/openapi.json`) exposé par le backend (à l'adresse http://localhost:8000/api/docs). Les champs, types de données, validations (requis, min, max, format) et métadonnées UI (label, placeholder, type de composant, info-bulles d'aide) sont déduits automatiquement des modèles Pydantic via l'attribut `json_schema_extra`. Cela élimine totalement le besoin de définir statiquement "en dur" la structure des entités ou leurs formulaires dans le code frontend.
Concernant le composant `GenericList`, il doit offrir nativement les fonctionnalités suivantes :
  1. Pagination (par défaut 30 éléments par page, avec possibilité de modifier ce nombre).
  2. Redimensionnement manuel de la largeur des colonnes.
  3. Réordonnancement des colonnes via glisser-déposer (drag-and-drop) de leurs en-têtes.
  4. Sélecteur de colonnes accessible via un bouton icône dans l'en-tête Action permettant de cocher/décocher les colonnes à afficher.
  5. Tri des données en cliquant sur l'en-tête de n'importe quelle colonne.
  6. Recherche / filtrage spécifique sur chaque colonne.
  7. **Multisélection par cases à cocher** : Une colonne de cases à cocher à gauche de la liste, avec une case à cocher globale dans l'en-tête pour tout cocher/décocher.
  8. **Mise en surbrillance** : Toute ligne sélectionnée par sa case à cocher ou via les raccourcis se colore de manière distincte en surbrillance.
  9. **Badge de comptage de sélection** : Dès qu'au moins un élément est sélectionné, un badge affiche le nombre d'éléments sélectionnés en bas dans la zone de pagination.
  10. **Raccourcis de sélection** :
      - *Maj + Clic* : Sélectionne tous les éléments contigus entre le premier et le dernier élément cliqué.
      - *Ctrl + Clic / Cmd + Clic* : Sélectionne/désélectionne des éléments non contigus.
      - *Ctrl + A / Cmd + A* : Sélectionne d'un coup tous les éléments affichés de la liste.
  11. **Bulle d'aide Markdown (attribut `help`)** : Les colonnes peuvent être configurées avec un attribut optionnel `help` contenant du texte d'aide au format Markdown. Un point d'interrogation en exposant (couleur bleue `rgba(1, 128, 165)`) s'affiche alors à droite du libellé de l'en-tête de colonne. Au survol de la souris, un tooltip sur fond sombre s'affiche avec le texte d'aide formaté en HTML (Markdown converti, respectant les sauts de ligne).
Concernant le composant `GenericList`, il doit offrir nativement les fonctionnalités suivantes :
  12. **Structure de configuration optionnelle (`listConfig`)** :
      - `editableInline` : booléen indiquant si l'on peut éditer les enregistrements directement dans la liste (par défaut `true`).
      - `allowMultiSelect` : booléen permettant ou non d'activer la multisélection/les cases à cocher (par défaut `true`).
      - `columns` : configuration fine pour chaque colonne, comprenant :
        - `visibleByDefault` : booléen (par défaut `true`) coché par défaut dans le sélecteur de colonnes.
        - `label` : intitulé optionnel surchargé (s'il est spécifié).
        - `readOnly` : booléen (par défaut `false`) pour rendre un champ ou une colonne non modifiable en ligne.
        - `required` : booléen (par défaut `false`) indiquant si la saisie est obligatoire pour cette colonne lors de l'édition en ligne.
        - `help` : texte d'aide au format Markdown décrivant le rôle ou le fonctionnement de la colonne.
Concernant le composant `GenericForm`, il doit offrir les fonctionnalités suivantes :
  1. **Bulle d'aide Markdown (attribut `help`)** : Les champs de saisie peuvent être configurés avec un attribut optionnel `help` contenant du texte d'aide au format Markdown. Un point d'interrogation en exposant (couleur bleue `rgba(1, 128, 165)`) s'affiche à droite du libellé du champ. Au survol, un tooltip sur fond sombre affiche le texte Markdown formaté, y compris ses sauts de ligne.
  2. **Structure de configuration optionnelle (`formConfig`)** :
     - `editableForm` : booléen indiquant si l'on peut éditer les enregistrements dans le formulaire (par défaut `true`).
     - `fields` : configuration fine et structurée pour la mise en page et la sélection des éléments du formulaire. Si non spécifié, tous les attributs du modèle sont intégrés par défaut. Cette structure supporte les balises de structure de type Odoo suivantes pour organiser les formulaires de manière professionnelle :
       - **Champs standards** :
         - `key` : clé de l'attribut (ex: `code`, `last_name`).
         - `readOnly` : booléen (par défaut `false`) indiquant si l'attribut est en lecture seule dans le formulaire.
         - `required` : booléen (par défaut `false`) indiquant si la saisie de l'attribut est obligatoire dans le formulaire.
         - `label` : intitulé textuel optionnel pour surcharger l'étiquette par défaut (`null` : aucun libellé, le champ prend toute la largeur).
         - `help` : texte d'aide au format Markdown pour décrire le rôle ou le fonctionnement du champ.
       - **Structure `group`** : Définit un conteneur organisant ses enfants sous forme de colonnes (par exemple un layout sur 2 colonnes ou plus, avec un alignement soigné des étiquettes et des champs). Un groupe peut éventuellement porter une étiquette de titre (`label`). Les éléments enfants (`children`) d'un groupe peuvent être des champs ou d'autres sous-structures.
       - **Balise `separator`** : Ajoute un séparateur visuel horizontal (`<hr>`) accompagné d'un titre optionnel, idéal pour structurer les différentes sections logiques d'un formulaire dense.
       - **Balise `newline`** : Force un saut de ligne dans le layout en cours, permettant aux éléments suivants de commencer sur une nouvelle ligne de la grille (utile dans les mises en page multi-colonnes).
  3. **Comportement en Multi-sélection (Édition en masse)** : Lorsque plusieurs ressources sont sélectionnées dans la liste associée, le formulaire s'affiche en mode d'édition groupée :
     - **Champs identiques** : Si un champ possède la même valeur pour toutes les ressources sélectionnées, il est pré-rempli avec cette valeur commune.
     - **Champs divergents** : Si un champ possède des valeurs différentes parmi les ressources sélectionnées, il est affiché vide avec un fond grisé (et un placeholder indicatif) mais reste éditable.
     - **Indicateurs visuels de modification** : Lorsqu'un champ (qu'il soit identique ou divergent) est modifié par l'utilisateur, sa bordure se colore en vert et un badge vert `✏️ Modifié` s'affiche à côté de son libellé.
     - **Bandeau d'information contextuel** : Un bandeau d'explication clair s'affiche en haut du formulaire pour expliquer à l'utilisateur que seuls les champs modifiés (marqués du badge `✏️ Modifié` et de la bordure verte) seront enregistrés et appliqués en masse lors du clic sur le bouton "Enregistrer".
     - **Enregistrement partiel (PATCH)** : La soumission du formulaire envoie des requêtes HTTP `PATCH` contenant uniquement les champs explicitement modifiés, préservant ainsi les valeurs non éditées des autres champs pour chaque ressource sélectionnée.
- **FR-004**: **Gestion des Alternances (Quinzaine)** : Le modèle de données et le solveur doivent supporter les alternances temporelles (Semaine A / Semaine B / Toutes les semaines).
- **FR-005**: **Gestion des Groupes et Sous-groupes** : Les divisions doivent pouvoir être partitionnées en sous-groupes (ex: demi-classes, groupes de spécialités), avec support des conflits d'intersection d'élèves par le solveur.
- **FR-006**: **Fiche T** : Une popin métier unifiée doit permettre de visualiser, et — lorsqu'un seul cours est sélectionné — de modifier directement les ressources d'un cours (matière, enseignants, divisions, groupes, parties de classe, salles, personnel, matériels) via les mêmes widgets génériques que les vues génériques (sélecteur simple pour la matière, multiselect avec étiquette + croix de suppression + recherche pour les autres). Avec 2 cours sélectionnés ou plus, l'affichage repasse en consultation synthétique et consolidée en lecture seule : les ressources communes (ex: même matière) s'affichent de façon standard, tandis que les ressources divergentes (ex: enseignants ou salles différents) sont regroupées sous forme de pastilles (chips) stylisées dotées d'un indicateur visuel de divergence (bordure ou couleur contrastée) et d'un badge de proportion (ex: `[2/3]`). Un compteur de ressources distinctes est affiché à gauche de chaque type. Pour un cours composé pas encore `FULLY_VENTILATED`, les ressources listées dans `underventilated_resource_ids` sont surlignées. **La popin doit être déplaçable (draggable) par glisser-déposer (drag-and-drop) de son en-tête**, afin de permettre au planificateur de dégager la vue sur la grille horaire sous-jacente, et disparaît dès que le planificateur quitte l'écran du Visualiseur.
- **FR-007**: **Grille de Vœux Générique** : L'IHM doit proposer une grille interactive réutilisable permettant de saisir graphiquement les indisponibilités (Rouge - contrainte dure), les souhaits d'absence (Orange - contrainte souple négative) et les souhaits de présence (Vert - contrainte souple positive) pour chaque type de ressource qui porte des vœux (Enseignants, Personnels non enseignants, Salles, Divisions, Cours — liste fermée, voir **ResourcePreference** §11).
- **FR-008**: **Calcul Polymorphique des Vœux** : Le moteur de résolution doit intégrer les vœux et indisponibilités de manière générique dans son modèle de contraintes (Hard pour les créneaux rouges de toute ressource affectée, pénalité d'objectif pour les créneaux oranges, bonus d'objectif pour les créneaux verts).
- **FR-009**: **Objet Cours, Durée et Attributs Métiers** : Chaque cours doit porter des attributs propres définis en amont de son placement : une durée (exprimée en nombre de créneaux élémentaires ou minutes), un libellé (généré dynamiquement à partir des ressources rattachées), un mémo (texte libre) et une planification sur la grille horaire via des séances rattachées (0 ou 1 créneau de départ, avec extension contiguë sur la durée du cours).
- **FR-010**: **Données de Démo Réalistes** : La base de données SQLite doit être alimentée par défaut avec un jeu d'essai réaliste et complet couvrant les 9 types de ressources rattachables, plusieurs cours complexes N-à-N créés, et des grilles de vœux pré-remplies (avec créneaux rouges, oranges, verts) pour plusieurs profs/salles, afin de permettre un test direct.
- **FR-011**: **Filtrage Multi-Établissement (Cité Scolaire)** : L'interface utilisateur doit proposer un menu déroulant global permettant de sélectionner l'établissement actif (ex: Collège). La grille et les listes n'affichent par défaut que les ressources (classes, cours) de l'établissement actif, tout en préservant la protection contre les conflits et la visibilité des ressources partagées (professeurs, salles communes).
- **FR-012**: **Notebooks Imbriqués Génériques par Configuration JSON** : L'application doit structurer son ergonomie globale sous forme d'un arbre d'onglets (notebooks) à plusieurs niveaux de profondeur. Ce composant de navigation et de mise en page doit être entièrement générique et alimenté par une structure JSON décrivant l'arbre complet des onglets, leurs titres, leurs attributs de style (couleur de fond, liseré supérieur) et les panneaux qu'ils contiennent.
- **FR-013**: **Affichage Multi-Panneaux Verticaux** : Lorsqu'un onglet se situe au niveau le plus bas de la hiérarchie (une feuille de l'arbre), il peut être divisé verticalement en 1 à N panneaux. Chaque panneau doit pouvoir afficher au choix :
  1. Un composant liste générique (`GenericList`)
  2. Un composant formulaire générique (`GenericForm`)
  3. L'un des composants personnalisés de l'application (comme la grille d'emploi du temps `TimetableGrid` ou la grille de saisie des vœux/contraintes `PreferenceGrid`).
- **FR-014**: **Redimensionnement Dynamique des Panneaux (Splitter)** : Lorsqu'un onglet contient plusieurs panneaux verticaux juxtaposés, une barre de redimensionnement vertical (splitter) doit séparer chaque panneau. L'utilisateur doit pouvoir cliquer sur cette barre et la faire glisser (drag-and-drop) pour modifier en temps réel et de manière fluide la largeur des panneaux adjacents.
- **FR-015**: **Personnalisation Visuelle des Onglets via la Configuration JSON** : Chaque onglet défini dans la structure JSON de configuration peut porter des attributs de style spécifiques pour son en-tête (titre) :
  - **Option Fond Coloré** : L'en-tête de l'onglet est entièrement rempli avec une couleur de fond spécifiée. Le texte du titre de l'onglet s'affiche alors automatiquement en blanc et en gras.
  - **Option Liseré Supérieur Coloré** : L'en-tête de l'onglet conserve son fond neutre mais affiche un liseré (bordure supérieure colorée) d'une épaisseur de quelques pixels de la couleur spécifiée dans le JSON.
- **FR-016**: **Thème Général Clair bg-gray-300** : Le thème visuel de l'application doit être unifié vers une apparence claire et premium. L'arrière-plan de l'application doit utiliser un ton gris/blanc cassé doux correspondant à la teinte standard de design `bg-gray-300` (ou son équivalent hexadécimal/HSL clair), offrant un excellent contraste avec les textes sombres et les onglets colorés.

- **FR-017**: **Confidentialité de toute lecture** : Un utilisateur ne voit jamais, par quelque écran, rapport, export ou assistant que ce soit, un enregistrement que ses droits ne lui permettent pas de lire. Seules exceptions : le nom d'un objet lié, et les champs liés (`related_field`) que l'auteur d'un modèle a choisi d'y exposer. Désigner un objet lié illisible (en suivant une relation many2one) est refusé, plutôt que présenté comme une valeur vide. Les contrôles d'intégrité et les cascades, eux, voient toutes les données : un doublon ou un chevauchement avec une ligne que l'utilisateur ne voit pas est refusé quand même. Mécanisme : architecture.md § 18.M.
- **FR-018**: **Barres d'actions compactes** : La barre d'actions d'une liste (sélection, « Regrouper par », « Filtrer », bascule arbre/liste, menu « Actions ») et l'en-tête d'une fiche restent entièrement utilisables quelle que soit la largeur du panneau : dès que leur contenu ne tient plus, chaque bouton n'affiche plus que son icône (et ses compteurs), son libellé restant en infobulle ; le badge de sélection se réduit à « ✓ N ». Le sélecteur de colonnes prend la hauteur de toutes ses lignes ; un ascenseur n'apparaît que si la fenêtre est trop basse pour les afficher. Mécanisme : architecture.md § 15.AG, § 15.K.
- **FR-019**: **En-tête d'actions de la fiche** : Une fiche (formulaire d'un enregistrement, dans un panneau ou une popin) n'a plus de barre de boutons en bas : son en-tête porte, à gauche, le nom de l'enregistrement affiché (« Ajouter un élément » en création, « Modification groupée » en édition groupée) et, à droite, un menu **Actions** (actions métier de l'enregistrement, puis ses impressions sous l'intitulé « Imprimer », **Dupliquer** (FR-023), et **Supprimer** en dernière entrée, à part et en rouge — une action destructrice ne doit pas se trouver, en icône, à côté d'Enregistrer), puis deux boutons en icône seule aux couleurs habituelles : **Annuler** (croix) et **Enregistrer** (coche). Dans un panneau, Annuler et Enregistrer n'apparaissent que s'il y a une saisie en cours (ou en création) ; dans une popin, ils restent visibles. **Ctrl+S** enregistre la fiche. Annuler revient aux valeurs enregistrées. Les assistants gardent leur pied de page (« Précédent », bouton de l'étape). Mécanisme : architecture.md § 15.AH.
- **FR-020**: **Saisie non enregistrée** : Quitter une fiche modifiée mais non enregistrée — même si la modification a été faite sur un autre onglet de la fiche que celui affiché — se confirme toujours. Changer de page dans l'application, sélectionner une autre ligne, créer un nouvel élément, revenir en arrière avec le navigateur ou suivre un lien de l'assistant ouvre la boîte **« Modifications non enregistrées »** : **Enregistrer** (la validation habituelle s'applique : si elle échoue — champ obligatoire vide, refus du serveur —, on reste sur la fiche, l'onglet en défaut affiché avec le message d'erreur), **Abandonner les modifications** ou **Rester sur la page** (la sélection de la liste revient à la fiche en cours). Rafraîchir la page, fermer l'onglet ou saisir une autre adresse déclenche l'avertissement du navigateur, dont le texte et les deux choix (partir, rester) sont imposés par le navigateur : aucun enregistrement n'y est possible. Il n'y a pas d'enregistrement automatique : une saisie n'est jamais enregistrée sans un geste de l'utilisateur. Mécanisme : architecture.md § 15.AI.
- **FR-021**: **Supprimer une sélection** : Dès qu'au moins une ligne est sélectionnée dans la liste principale d'un écran, le menu « Actions » de sa barre propose en dernière entrée **Supprimer les N lignes sélectionnées** (en rouge, à part des autres entrées) ; en édition groupée, le menu « Actions » de la fiche propose en dernière entrée **Supprimer les N éléments**. Une confirmation précède toujours la suppression (« Voulez-vous vraiment supprimer ces N éléments ? ») ; si la suppression a un impact ailleurs (ex. : cours retirés de la grille), le serveur le fait confirmer ensuite, cumulé sur tous les éléments, un cours touché par plusieurs d'entre eux n'étant listé qu'une fois. La suppression est **tout ou rien** : si un seul des éléments ne peut pas être supprimé (droits, élément disparu, contrainte d'intégrité), aucun ne l'est et le motif est affiché. Absent quand la suppression est interdite (droits en lecture seule, `listConfig.disableDelete`, `formConfig.deletable: false`). Mécanisme : architecture.md § 15.AJ.
- **FR-022**: **Menu « Actions » de la liste** : Les actions de la barre d'une liste sont regroupées dans un seul menu **Actions** (engrenage, à droite), sur le modèle de celui de la fiche (FR-019) ; à gauche ne restent que les outils d'affichage (sélection, « Regrouper par », « Filtrer », vue arbre/liste). Dans l'ordre : les **actions groupées** du métier sur les lignes sélectionnées (seulement s'il y a une sélection, et si l'action s'applique à cette sélection) ; les impressions sous l'intitulé **Imprimer** ; les exports et l'import sous l'intitulé **Importer / Exporter** (« Exporter » ou « Importer » selon les droits) ; **Dupliquer les N lignes sélectionnées** (FR-023) ; enfin **Supprimer les N lignes sélectionnées** (FR-021), à part et en rouge. Impression et export portent sur la sélection, sinon sur toute la liste affichée ; l'intitulé de section indique le nombre de lignes sélectionnées (« Imprimer (2) »). Le menu est absent s'il n'a aucune entrée. Mécanisme : architecture.md § 15.AK.
- **FR-023**: **Dupliquer des enregistrements** (comme le « Dupliquer » d'Odoo) : le menu « Actions » d'une fiche propose **Dupliquer** (en édition groupée : **Dupliquer les N éléments**), et celui de la barre d'une liste **Dupliquer la ligne sélectionnée** / **Dupliquer les N lignes sélectionnées** dès qu'une ligne est sélectionnée. Chaque élément est recopié en un nouvel enregistrement, aussitôt créé ; les copies sont ensuite sélectionnées (une seule copie s'ouvre dans la fiche, plusieurs passent en édition groupée). Si la fiche porte une saisie non enregistrée, la boîte « Modifications non enregistrées » (FR-020) est proposée d'abord : on duplique toujours ce qui est enregistré. La duplication est **tout ou rien** : si une seule copie est refusée (droits, règle métier, unicité), aucune n'est créée et le motif est affiché.
  - **Ce qui est recopié** : par défaut, toutes les valeurs saisies et les liens vers d'autres enregistrements (many2one, many2many) ; **jamais** l'identifiant, l'identifiant externe, les champs d'audit (créé par, modifié par, dates), les champs calculés, les champs liés (`related_field`) ni les champs privés. Les **lignes possédées** (one2many : lignes de discipline d'un enseignant, besoins en salle d'un cours…) ne sont recopiées que si le modèle le déclare : elles sont alors recréées pour la copie, récursivement.
  - **Champs uniques** : un code ou un nom qui doit rester unique reçoit le suffixe « (copie) », puis « (copie 2) », « (copie 3) »… (raccourci si la longueur du champ l'exige ; sur un champ court, « -2 », « -3 »…). Un code national obligatoire (code MEF10, code de nomenclature d'une matière) reçoit aussi ce suffixe : il est à corriger sur la copie. Un identifiant personnel (INE, ELENOET, SIECLE, identifiant EPP) ou un compte utilisateur n'est jamais recopié, pas plus que la date de naissance et la photo d'un enseignant, ni la photo d'un élève ou d'un personnel (la copie est une autre personne), ni la conformité STS-web d'une valeur de référence (une copie n'est jamais une valeur de la nomenclature officielle).
  - **Emploi du temps** : un cours dupliqué n'est **jamais placé** (ni créneau, ni épinglage) : une copie ne peut pas créer de chevauchement.
  - **Modèles non duplicables** : comptes, groupes et droits d'accès, paramètres système, établissement, réglages par jour de la grille, créneaux, calendrier des semaines, préférences et contraintes de ressource, services générés (services MEF, services, répartitions), et les lignes dont une règle d'unicité porte sur le couple lui-même (ex. : lien MEF/classe, pondération enseignant/cours, rattachement d'un élève à une partie de classe ou à un responsable, vœu de spécialité, seuil de spécialité). L'action n'y est pas proposée, et le serveur la refuse ; ces lignes restent recopiées avec leur parent quand celui-ci le déclare (ex. : les rattachements d'un élève dupliqué).
  - **Absent** aussi quand l'utilisateur n'a pas le droit de **création** sur la ressource, ou quand l'écran l'exclut (`listConfig.disableDuplicate`, `formConfig.duplicable: false`). Mécanisme : architecture.md § 15.AM.
- **FR-023 bis**: **Doublons refusés avec un message clair** (depuis le 30 décembre 2026, audit d'architecture GEN-6 point 2) : enregistrer un doublon — par la fiche, la liste, un import, un assistant ou l'assistant IA — est refusé avec le message de la règle violée, dans la langue de l'utilisateur (« Ce MEF est déjà rattaché à cette classe. », « Une période de ce calendrier porte déjà ce code. »…), et non plus le message générique « Cette opération viole une contrainte d'unicité ou de référence en base. ». Une règle sans message propre (un code de classe, de salle, de matière déjà pris…) nomme le champ en cause : « La valeur du champ « Code de la classe » est déjà utilisée par un autre enregistrement. ». Deux personnes qui enregistrent le même doublon au même moment ne passent plus toutes les deux : la base de données refuse la seconde. Une règle ne s'applique qu'aux lignes dont tous les champs concernés sont remplis (un enseignant sans date de naissance ou sans prénom, une ville sans code postal ne sont pas contrôlés). Mécanisme : architecture.md § 5.K.
- **FR-023 ter**: **Saisie refusée par le serveur, champ par champ** (depuis le 30 décembre 2026, audit d'architecture SEP-6 point 4, décision n° 14) : quand le serveur refuse l'enregistrement d'une fiche (dans un panneau ou une fenêtre) parce qu'une valeur est mal formée (nombre attendu, valeur hors bornes, texte trop long…), chaque champ en cause est **entouré de rouge avec son message en dessous**, exactement comme un champ obligatoire laissé vide ; l'onglet (ou le groupe repliable) qui contient le premier champ en erreur s'ouvre et le curseur y est placé. L'erreur d'un champ disparaît dès qu'on le modifie, celle des autres reste. La notification se contente alors de « Enregistrement refusé : un champ est à corriger. » (ou « N champs ») ; un champ cité que la fiche n'affiche pas garde son message dans la notification. Les refus qui ne portent pas sur un champ précis — chevauchement (fenêtre « Ce créneau est occupé »), doublon (FR-023 bis), règle métier — restent une notification, comme avant. **Dans une liste modifiable en ligne** (depuis le 31 décembre 2026) : la cellule en cause garde la valeur refusée, est entourée de rouge, son message s'affiche en infobulle au survol et quand le curseur y est, et le curseur y revient ; corriger la valeur la renvoie aussitôt, Échap rétablit la valeur d'avant et efface l'erreur. Tant que l'erreur reste, la ligne n'est pas enregistrée ; si l'on quitte la liste sans corriger, la modification est abandonnée et une notification le dit. Un champ cité qui n'est pas une colonne affichée et modifiable garde son message dans la notification. **Bornes des nombres** (depuis le 31 décembre 2026) : la valeur minimale et la valeur maximale d'un champ (ex. capacité d'un service de demi-pension : au moins 1) sont vérifiées par le serveur à chaque enregistrement — fiche, liste modifiable, liste intégrée, import (un message par ligne du fichier), assistants —, et plus seulement par le champ du navigateur ; le refus s'affiche comme ci-dessus (« Le champ « Capacité (élèves) » doit valoir au moins 1. »). Une valeur déjà enregistrée hors bornes reste affichée et n'empêche pas de modifier les autres champs de la ligne : seule une nouvelle valeur du champ est vérifiée. Mécanisme : architecture.md § 15.AX, « Refus du serveur », et § 5.L.
- **FR-024**: **Texte mis en forme** (commentaires et notes de suivi) : un champ déclaré « texte mis en forme » se saisit dans la fiche avec une **barre fixe** au-dessus de la zone, et un petit jeu de formats : gras, italique, souligné, liste à puces, liste numérotée, lien (adresses `https`, `http`, `mailto` seulement, ouvertes dans un nouvel onglet), « effacer la mise en forme » ; raccourcis Ctrl+B, Ctrl+I, Ctrl+U, Ctrl+K, et « - » ou « 1. » puis espace pour commencer une liste. Rien d'autre n'est gardé, à la saisie comme au collage (ni police, ni taille, ni couleur, ni image, ni tableau). La forme ne se voit que dans la fiche : une cellule de liste, l'export et l'assistant IA prennent le **texte brut** (« - » ou « 1. » devant un élément de liste, l'adresse d'un lien entre parenthèses) ; un tel champ ne se modifie pas dans la liste. Le serveur nettoie la valeur à **chaque** enregistrement, quelle qu'en soit l'origine ; un texte sans balise (import, ancienne valeur) devient des paragraphes. L'export « compatible import » garde la valeur stockée. Champs concernés (première vague) : commentaire d'un aménagement, mémo d'un cours, notes d'un projet d'accompagnement. Décisions : specs/archive/proposition_texte_mis_en_forme.md ; mécanisme : architecture.md, « Texte mis en forme ».
- **FR-025**: **Listes servies par le serveur** (depuis le 30 décembre 2026, audit d'architecture SEP-5) : la liste d'une ressource ne charge que la page affichée ; le filtre, le tri, la pagination, les regroupements et leurs sous-totaux sont calculés par le serveur, quelle que soit la taille de la table. Ce que l'utilisateur voit changer :
  - **Sélectionner tout le filtre** : la case de l'en-tête coche la page ; le lien **« Sélectionner les N lignes correspondantes »** (ou Ctrl+A) sélectionne toutes les lignes du filtre, y compris celles des autres pages. Suppression, duplication, modification groupée, impression, export et actions groupées portent alors sur ces N lignes. Au-delà de 200 lignes, la fiche groupée n'affiche pas de valeur commune (champs vides) et écrit la valeur saisie sur toute la sélection.
  - **Regroupement** : l'effectif d'un groupe compte ses lignes (comme Odoo) ; les lignes d'un groupe déplié arrivent par paquets de la taille de page choisie en bas de la liste (1 000 pour « Tout »), puis « Voir plus » ; les groupes dépliés d'office arrivent avec leurs premières lignes, sauf au-delà de 50 groupes affichés ensemble (réglable par écran), où aucun n'est déplié d'office ; une date se regroupe par jour, semaine, mois ou année (plus de trimestre dans ces listes) ; seule une colonne dont la somme est calculable par la base a un sous-total.
  - **Colonnes** : une colonne que le serveur ne sait pas trier (champ calculé, colonne sans champ) n'est plus présentée comme triable ; le tri d'une liste de choix suit l'ordre de ses valeurs, celui d'un lien le nom de l'enregistrement lié, les vides en dernier.
  - **Filtre devenu invalide** : un filtre enregistré qui porte sur un champ que le serveur ne filtre plus affiche « Ce filtre ne peut pas être appliqué : … » à la place des lignes, avec **Retirer les filtres** (les filtres enregistrés ne sont pas supprimés). « Correspond à » (sous-filtre sur les enregistrements liés) est calculé par le serveur.
  - **Ligne modifiée** : comme dans Odoo, une ligne modifiée qui ne vérifie plus le filtre, ou que le tri place ailleurs, quitte la page au rechargement qui suit l'enregistrement ; une ligne ajoutée par la saisie directe reste en tête de la page jusqu'à son enregistrement.
  - Les listes intégrées à une fiche en cours de saisie, les lignes d'un assistant et les listes calculées sans table (TRMD, qualité de l'emploi du temps, contrôle STS…) restent filtrées et triées dans le navigateur. Le tableau de bord, le menu guidé de la pré-rentrée et les tableaux croisés demandent leurs nombres et leurs totaux au serveur ; leurs chiffres sont inchangés. Mécanisme : architecture.md § 15.AT.

### Business Rules & Solver Logic

Cette section documente les lois fondamentales que le moteur de résolution et les validateurs backend (SQLAlchemy) doivent respecter de manière absolue ou prioriser selon le type de contrainte. Deux moteurs les implémentent à l'identique, sous les mêmes noms de contraintes : **SolverForge** (par défaut) et **Timefold** (optionnel) — voir `architecture.md` §26.

**Typologie des règles :**
- 🔴 **Hard Rule (Stricte)** : Règle absolue. Le solveur n'a pas le droit de l'enfreindre. Toute violation rend l'emploi du temps "irréalisable" ou "invalide".
- 🟢 **Soft Rule (Souple / Facultative)** : Règle d'optimisation. Le solveur doit faire le maximum pour la respecter (en pénalisant ou récompensant le score), mais est autorisé à l'enfreindre si c'est le seul moyen d'obtenir une grille complète.

**Hiérarchie du score (placement des cours)** : le score compte trois niveaux, comparés dans cet
ordre — un niveau inférieur ne départage que des solutions égales sur les niveaux supérieurs :
1. **Hard** : les règles strictes 🔴 (un cours non placé coûte 1 point, toute autre violation
   1000, pour qu'il soit toujours préférable de laisser un cours non placé que de le placer en
   conflit) ;
2. **Medium** : les objectifs, c'est-à-dire les règles souples 🟢 (vœux orange et vert,
   regroupement des cours d'une journée, variété des matières, trous, versions facultatives des
   contraintes entre cours et entre matières…) ;
3. **Soft** : uniquement la **stabilité** (−1 par cours éloigné de son créneau d'origine), qui ne
   sert qu'à départager deux solutions égales sur tout le reste. Un objectif n'est donc jamais
   sacrifié pour éviter de déplacer un cours.

L'interface affiche ce score sous la forme `H / M / S`. L'attribution des salles garde un score à
deux niveaux (hard, soft).

**BR-001: Règle Globale d'Exclusivité des Ressources (Grille Hebdomadaire)**
> **Nature : 🔴 Hard Rule (Stricte)**
> **Principe d'interdiction :** Il est strictement interdit à deux cours distincts d'occuper simultanément une même ressource (Enseignant, Salle, Division, Personnel) sur une même case de la grille de modélisation hebdomadaire. *Cas particulier de la Salle : voir « Domaines de résolution du solveur » ci-dessous — l'exclusivité d'une salle-feuille précise déjà résolue est vérifiée dès le placement horaire, tandis qu'un simple besoin de groupe (pas encore résolu en salle précise) n'est vérifié qu'en capacité agrégée à ce stade, la résolution précise étant déportée à une résolution automatique dédiée.*
> 
> **Exceptions (Principe d'Orthogonalité) :** Ce chevauchement virtuel sur la grille est autorisé si et seulement si les deux cours satisfont l'une des trois conditions d'orthogonalité suivantes :
> 1. **Orthogonalité Structurelle (Inclusion - Cours Composés) :** Les deux cours représentent le même événement physique (ex: l'un est le cours composé parent et l'autre est son cours simple enfant, ou il s'agit de deux cours simples enfants issus du même cours composé). Leurs ressources sont donc naturellement partagées et ne sont pas en double réservation.
> 2. **Orthogonalité Hebdomadaire (Alternance) :** Les cours n'ont jamais lieu la même semaine (ex: Semaine A vs Semaine B).
> 3. **Orthogonalité Périodique (Calendrier) :** Les cours n'ont jamais lieu au cours de la même période de l'année (ex: Semestre 1 vs Semestre 2). L'orthogonalité s'apprécie sur les **dates** des périodes, pas sur leur identité : un cours du trimestre 1 et un cours du semestre 1 ne sont pas orthogonaux (septembre–novembre commun), pas plus qu'un cours annuel et un cours semestriel, ni deux cours des semestres 1 de deux établissements d'une cité scolaire. Le placement manuel et les deux moteurs appliquent la même règle (voir `architecture.md` §26.D, « Masques de périodes »).
> 
> **Mécanisme d'Incompatibilité Transitive (Classes, Parties et Groupes) :**
> Si les ressources simples (enseignant, salle) sont naturellement exclusives, les entités d'élèves nécessitent une évaluation spécifique en raison de leurs imbrications. La `ClassPart` (ou `Division` si non subdivisée) agit comme la ressource atomique standard, mais son exclusivité s'étend via :
> - **Lien d'Incompatibilité (`ClassPartLink`)** : Deux parties de classe distinctes ne peuvent avoir cours en même temps si elles partagent un lien d'incompatibilité (indiquant des élèves en commun) ou si elles appartiennent à la même division sans être issues de partitions orthogonales.
> - **Partie de classe partagée** : Deux cours qui contiennent une même `ClassPart` — un cours de classe entière contient toutes les parties de sa classe — ne peuvent pas se chevaucher (règle « Conflit de partie de classe », 2026-12-28). Sans elle, un cours de classe entière et un cours de groupe d'une classe n'ayant qu'une partition (ses seules langues, par exemple), ou deux cours d'un même groupe, n'étaient vus en conflit par aucune règle. Une paire qui partage déjà une classe directe relève du conflit de classe et n'est pas comptée deux fois.
> - **Transitivité sur les Groupes** : Un `Group` n'étant qu'un conteneur abstrait agrégeant plusieurs `ClassParts`, le solveur interdit automatiquement le placement simultané de deux groupes si au moins une `ClassPart` du premier groupe est en conflit avec une `ClassPart` du second. Il n'y a donc aucun "lien de groupe" en base de données : tout se déduit par transitivité.
>
> **Contrôle immédiat au placement à la main (2026-12-30).** Placer ou déplacer un cours applique la même règle que le moteur, sur les **parties de classe** : un cours de classe entière occupe toutes les parties de sa classe, un cours de groupe les parties de ses groupes, un cours de parties ses parties. Le placement est refusé — fenêtre de conflit habituelle, cours gênants listés avec la partie en cause — si un cours qui chevauche (mêmes exceptions d'orthogonalité) a **une partie en commun** (« partie de classe commune ») ou **une partie liée** à l'une des siennes par un `ClassPartLink` (« parties de classe liées »). Une paire qui partage déjà une classe directe relève du conflit de classe et n'est pas signalée deux fois. Avant cette date, le contrôle à la main ne connaissait côté élèves que la classe directe : un cours de classe entière et un cours de groupe de cette classe, deux cours d'un même groupe ou deux cours de parties liées pouvaient être placés au même moment (constat C13 de `proposition_pre_rentree.md`) ; seule la carte de chaleur de la grille et le rapport de qualité le montraient.
>
> **Saisie manuelle d'une salle (contrôle immédiat).** La règle est vérifiée à chaque saisie, quel que soit le chemin : placer ou déplacer un cours, modifier ses salles depuis sa fiche, mais aussi **ajouter une salle précise seule à un cours déjà placé** (liste des salles d'un cours, import). Dans ce dernier cas, la salle est refusée si elle est déjà occupée par un autre cours qui chevauche (mêmes exceptions d'orthogonalité), avec le même message (« La salle est déjà occupée sur ce créneau »). Ce dernier chemin n'était pas contrôlé avant le 2026-12-30 (audit d'architecture, SEP-1). Une exigence de **groupe** de salles n'est pas contrôlée à la saisie (sa faisabilité relève du calcul), et les salles attribuées **par un calcul** ne sont pas revalidées à l'enregistrement (décision du 2026-12-29) : un éventuel conflit y apparaît dans le score.

**BR-002: Politique d'Arbitrage des Vœux (Préférences Temporelles des Ressources)**
> **Nature : Hybride (🔴 Hard & 🟢 Soft)**
> La grille de vœux permet d'exprimer des desiderata temporels pour chaque ressource (enseignant, salle, classe, etc.) ainsi que pour chaque **Cours** directement. Le solveur doit appliquer le traitement suivant :
> - **Indisponibilité Stricte (Rouge) :** 🔴 **Hard Rule**. Le solveur n'a jamais le droit de placer un cours (ou une ressource impliquée) sur ce créneau.
> - **Souhait d'Absence (Orange) :** 🟢 **Soft Rule (Pénalité)**. Le solveur doit faire le maximum pour éviter ce créneau. S'il est forcé de l'utiliser, le score global de qualité de l'emploi du temps diminue.
> - **Souhait de Présence (Vert) :** 🟢 **Soft Rule (Bonus)**. Le solveur doit être encouragé à utiliser ce créneau préférentiellement aux autres créneaux neutres.
>
> **Cas particulier des préférences de Cours** :
> Une préférence associée directement à un cours (`resource_type == 'Course'`) s'applique obligatoirement à **toutes les semaines** (`week_type = 'W'`, non modifiable pour ce type de ressource) et à **l'année entière** (aucune `Period` associée — liste `periods` vide). Ce n'est plus une valeur héritée du `Course` référencé et resynchronisée à chaque modification de celui-ci (cette propagation automatique existait dans une version antérieure de ce document et a été retirée : elle reposait sur une incompréhension du besoin réel) — c'est une contrainte fixe sur ce type de ressource, imposée dès la création et à toute modification ultérieure.

**BR-003: Respect des Limites de Travail et Logistiques (ResourceConstraints)**
> **Nature : Majoritairement 🔴 Hard Rule (Stricte)**
> Les contraintes structurelles définies par ressource (ex: Max heures par jour, limitation du nombre de demi-journées, temps de trajet inter-sites — voir **BR-007**) garantissent la viabilité légale, logistique et physiologique de l'emploi du temps. 
> Ces plafonds sont des règles absolues que le solveur doit respecter intégralement sous peine d'échec de la validation.
> *Note d'optimisation : Seuls certains paramètres qualitatifs liés au confort agissent comme des règles souples (🟢 Soft, niveau medium du score). C'est le cas des **trous** (`max_gap_hours_per_week`, enseignants et classes) : le trou d'une journée est le temps libre entre le premier et le dernier cours de la ressource (jamais les bords de journée), sommé sur la semaine, et calculé séparément pour la semaine A et la semaine B (la pire des deux est retenue). Chaque minute de trou est pénalisée, même sous le seuil ; la part qui dépasse `max_gap_hours_per_week` l'est dix fois plus.*
> *Cours composés (2027-01-01, calcul par séance, étape 1 — proposition_decomposition_cours.md, lot 3 bis) : le placement réserve chaque ressource d'un cours composé sur tout son bloc, mais le trou se compte **séance par séance**. Un enseignant, une classe ou un groupe d'élèves qui n'a cours que pendant une partie du bloc attend le reste du temps : si cette attente tombe entre deux cours, c'est un trou, pour les objectifs du calcul comme pour le tableau de bord. Exemple : séance A (Mme Martin) puis séance B (M. Durand) dans un bloc de 9 h à 11 h ; si Mme Martin a cours à 8 h et M. Durand à 11 h, « B puis A » donne une heure de trou à chacun, « A puis B » aucune. Une ressource qu'aucune séance ne porte (cours pas entièrement décomposé) reste comptée sur tout le bloc. Les conflits, les règles de charge et le contrôle à l'enregistrement lisent toujours le bloc entier : réorganiser les séances d'un cours placé ne crée jamais de conflit.*
> *Demi-pension (BR-006) : pour une ressource soumise à la demi-pension et non dispensée, le trou d'une journée est diminué du temps du repas. Parmi les services qui la concernent ce jour-là, on retient ceux pendant lesquels elle est entièrement libre et qui se situent entre son premier et son dernier cours ; la durée du plus long est déduite du trou. Seul le temps libre au-delà reste un trou : avec des services d'une heure, une coupure de 12h30 à 13h30 ne compte pas, une coupure de 11h30 à 13h30 compte pour une heure.*

**BR-004: Option de Non-Chevauchement des Récréations (`Course.forbid_break_overlap`)**
> **Nature : 🔴 Hard Rule (Stricte, opt-in par cours)**
> Un cours peut activer l'option `forbid_break_overlap` pour interdire qu'il chevauche une récréation (matin et/ou après-midi) définie au niveau système (`SystemSetting.HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT` / `HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT`, voir « Grille horaire » ci-dessous).
>
> **Sémantique du chevauchement** : la récréation n'est stockée en base que par sa minute de *début* (aucune durée). Un cours est donc considéré en chevauchement s'il **contient strictement** cet instant (heure de début du cours strictement antérieure à la récréation ET heure de fin strictement postérieure) — bornes strictes : un cours qui démarre ou se termine exactement à la minute de la récréation est autorisé. Chaque récréation (matin, après-midi) est évaluée indépendamment, et ignorée si elle n'est pas définie au niveau système.
>
> **Application** : vérifié à la fois en placement manuel (`Course.validate_placement_conflicts`, rejet immédiat côté API) et par le solveur automatique (contrainte dure `course_break_overlap`) — un cours avec l'option activée pour lequel aucun créneau valide n'existe reste non placé plutôt que d'être forcé sur un créneau qui chevauche la récréation.

**BR-005: Retour immédiat après un déplacement manuel**
> **Nature : information (aucun blocage)**
> Après chaque action manuelle sur la grille (déplacement, retrait, verrouillage), le score est recalculé et comparé au précédent **dans l'ordre hard, puis medium, puis soft** (voir « Hiérarchie du score ») :
> - score dégradé au niveau hard : alerte « 🚨 Attention », qui nomme la règle enfreinte ;
> - score dégradé au niveau medium ou soft seulement : alerte « ⚠️ Info », qui nomme l'objectif dégradé ;
> - score amélioré : message « ✨ Amélioration du planning », avec le nouveau score `H / M / S` ;
> - score inchangé : simple confirmation de l'action.
>
> La règle nommée est celle dont l'impact s'est le plus dégradé, avec un libellé en français quand il existe. Retirer un cours de la grille dégrade le score hard (un cours non placé coûte 1 point), mais n'enfreint aucune règle : l'alerte reste alors générique (« Le planning a été dégradé »).

**BR-006: Demi-pension**
> **Nature : 🔴 Hard Rule (Stricte), active dès qu'au moins un service de demi-pension est paramétré** — *spécifiée le 2026-12-18, revue le 2026-12-24 ; implémentée le 2026-12-24 dans les deux moteurs : règle 1 (« Division half board », « Teacher half board ») et règle 2 (« Half board capacity ») ; équilibrage des services (« Half board balance », préférence souple) et paramètres système le 2026-12-24.*
>
> **Besoin** : chaque élève et chaque enseignant doit pouvoir déjeuner. L'établissement sert ses repas en un ou plusieurs **services** à heures fixes (par exemple un 1er service de 11h30 à 12h30 et un 2e de 12h30 à 13h30), et chacun doit être libre pendant l'un d'eux. Le logiciel choisit lequel, en optimisant les emplois du temps, ce qui permet de faire déjeuner les classes à des heures différentes. Le réfectoire a une capacité : un service ne peut pas accueillir plus d'élèves qu'il n'a de places. Quand tout l'établissement déjeune à heure fixe selon un planning établi, la demi-pension n'a pas besoin d'être paramétrée : un créneau rouge dans la grille des vœux (BR-002) suffit.
>
> **Deux règles, un seul calcul.** La demi-pension se traduit par deux règles, qui ne mesurent pas la même chose :
> - la **règle 1, « un service libre »**, est une question d'**horaire** : chaque élève et chaque enseignant a-t-il, chaque jour, un service pendant lequel il n'a pas cours ? Elle ne compte personne, et s'applique dès qu'un service est paramétré ;
> - la **règle 2, « capacité des services »**, est une question de **nombre** : compte tenu des horaires, les élèves peuvent-ils se répartir entre les services sans dépasser les places ? Elle ne s'applique que si au moins un service a une capacité.
>
> Ce ne sont pas deux options entre lesquelles choisir : ce sont deux contraintes de plus dans le **même calcul**, comme celles qui existent déjà (un enseignant à deux endroits à la fois, un maximum d'heures par jour, les trous…). À chaque essai de placement, le solveur additionne les pénalités de toutes les contraintes, ces deux-là comprises, et retient l'emploi du temps qui en a le moins. Sans capacité saisie, la pénalité de la règle 2 vaut toujours zéro et seule la règle 1 joue.
>
> *Exemple* (deux services de 100 places, 11h30–12h30 et 12h30–13h30) : la 6e A a cours jusqu'à 12h30 puis est libre jusqu'à 13h30, elle a un service libre, la règle 1 est respectée. Si les 6e A, B, C et D ont toutes cette journée, avec 40 élèves comptés chacune, chacune respecte la règle 1, mais leurs 160 élèves n'ont que le 2e service, qui compte 100 places : la règle 2 pénalise les 60 élèves en trop. Le solveur déplace alors, par exemple, le cours de 11h30 de la 6e C pour la rendre libre au 1er service, et continue jusqu'à ce que tout rentre.
>
> **Paramétrage** :
> - les **services de demi-pension** (`HalfBoardService`, §0ter) : horaires, jours, publics concernés (classes, enseignants ou les deux) et capacité en élèves. Un jour sans aucun service (par exemple le mercredi) n'est pas soumis à la règle ;
> - par ressource, la case `half_board_exempt` d'une contrainte enseignant ou classe (`ResourceConstraint`, §15.A et §15.C) **dispense** la ressource : un enseignant qui ne travaille que le matin, une classe d'externes ;
> - deux **paramètres système** communs à toute la base (§0ter) : le **mode d'évaluation des classes** (`HALF_BOARD_EVALUATION_MODE`), « Automatique » par défaut, ou forcé à « Par classe » ou « Par élèves » (ci-dessous), et l'**équilibrage des services** (`HALF_BOARD_BALANCE`), activé par défaut (ci-dessous, « Équilibrage des services »).
>
> **Deux modes d'évaluation des classes.** Les enseignants sont toujours évalués un par un. Pour les classes, la précision dépend de l'avancement de la rentrée : tant que les élèves ne sont pas répartis dans les classes et les groupes, le logiciel ne peut pas savoir qui suit quel cours. Il y a donc deux modes :
>
> | | **Mode « par classe »** | **Mode « par élèves »** |
> |---|---|---|
> | **Quand** | les élèves ne sont pas encore répartis | les classes sont peuplées et les élèves répartis dans les groupes |
> | **Règle 1 : qui doit avoir un service libre** | chaque **classe** : un service pendant lequel elle n'a **aucun** cours, ni en classe entière ni dans aucun de ses groupes | chaque **profil d'élèves** : un service pendant lequel les élèves de ce profil n'ont pas cours |
> | **Règle 2 : qui occupe des places** | chaque classe, pour son **effectif prévisionnel** (`Division.total_forecast_student_count`, à défaut `Division.student_count`), tous les élèves comptés, tous les jours | chaque profil, pour ses élèves **demi-pensionnaires** qui déjeunent **ce jour-là** |
> | **Données nécessaires** | aucune donnée élève | les élèves, leurs parties de classe, leur régime et leurs jours de demi-pension |
>
> Le mode « par classe » est **prudent** : il garantit que tout le monde peut déjeuner, mais il est plus contraignant que la réalité. Une classe dédoublée au midi (G1 en cours de 11h30 à 12h30, G2 de 12h30 à 13h30) est en défaut, alors que chaque élève a un service libre ; et une classe compte pour tout son effectif, externes compris. Le mode « par élèves » lève ces deux excès, à condition que la répartition soit à jour.
>
> **Choix du mode : un réglage visible.** Le mode est un paramètre système, un seul pour toute la base : **Paramètres > Réglages**, rubrique « Demi-pension et sites », « Mode d'évaluation des classes » (`HALF_BOARD_EVALUATION_MODE`). Ce réglage vaut aussi pour les règles de trajet entre sites (**BR-007**, « Classes : par classe ou par élèves ») : il est renommé « Mode d'évaluation des classes » (`CLASS_EVALUATION_MODE`) depuis le lot 1 de BR-007 (timetable_base 1.9.0), sans changer de valeur. Trois valeurs :
> - **Automatique** (par défaut) : le mode se déduit des données, à chaque évaluation, **établissement par établissement**. C'est le mode « par élèves » pour un établissement qui compte au moins un élève et **aucun élève sans classe** (un élève sans classe appartient à l'établissement de son MEF), le mode « par classe » sinon. Tant que la rentrée n'est pas faite (élèves pas encore importés, ou importés mais pas encore affectés à une classe), le calcul reste donc prudent ; il devient précis de lui-même une fois les classes peuplées. Dans une cité scolaire, le collège peut ainsi être évalué par élèves pendant que le lycée, pas encore réparti, l'est encore par classe ;
> - **Par classe** : force le mode prudent pour tous les établissements, par exemple tant que la répartition des élèves dans les groupes n'est pas terminée ;
> - **Par élèves** : force le mode précis pour tous les établissements.
>
> Le mode retenu vaut **partout de la même façon** : calculs de placement et d'optimisation, score de l'emploi du temps, aide au placement (heatmap), alerte après un déplacement manuel, tableau de bord. Il n'y a pas d'état caché : aucun assistant ne modifie le réglage. Les assistants « Placement automatique » et « Optimiser l'emploi du temps » se contentent d'afficher, quand au moins un service est paramétré, le mode qui va s'appliquer et sa raison (« Demi-pension : classes évaluées par classe pour Collège X (12 élèves n'ont pas encore de classe) »), avec l'état de l'équilibrage des services et un lien vers les paramètres système. Depuis le 28 décembre 2026, ce rappel et celui des sites distants (BR-007, transparence) forment **un seul encart, « Pris en compte par le calcul »** : les deux règles évaluent les classes avec le même mode, que l'encart ne dit qu'une fois, en regroupant les établissements de même mode et de même raison ; les avertissements (élèves sans régime, cours sans site connu) y sont mis en évidence.
>
> Le critère « aucun élève sans classe » repose sur la classe facultative de l'élève (§6ter, « Élève sans classe »).
>
> **Principe d'évaluation : au plus près de l'emploi du temps réellement vécu.** La règle ne s'évalue jamais sur un emploi du temps « aplati » qui superposerait des cours ne se déroulant pas ensemble. Elle s'évalue sur chaque **emploi du temps réel**, défini par trois axes :
> 1. **qui** : l'enseignant ; pour une classe, la classe entière (mode « par classe ») ou chacun de ses profils d'élèves (mode « par élèves ») ;
> 2. **quand dans l'année** : chaque **tranche de calendrier** (ci-dessous) ;
> 3. **quelle semaine** : la semaine A et la semaine B (un cours `W` est présent dans les deux, un cours `A` ou `B` dans la sienne seulement).
>
> **Profils d'élèves (mode « par élèves »).** Un profil réunit les élèves d'une classe qui suivent exactement les mêmes parties de classe (`Student.class_parts`) ; il porte son effectif. Ce sont les profils du tableau de bord de qualité de l'emploi du temps. Leur nombre est borné par la réalité : quelques-uns par classe, jamais une combinaison que personne ne suit. Un cours concerne un profil s'il porte sur la classe entière, ou s'il porte sur une partie de classe du profil, directement ou par un groupe qui la contient (y compris un groupe inter-classes). Deux profils qui suivent exactement les mêmes cours n'en font qu'un.
>
> **Tranches de calendrier.** L'année scolaire est découpée en tranches aux dates de début et de fin de toutes les périodes (`Period`) portées par les cours de la ressource. Ce découpage se fait sur les **dates**, et non sur l'identité des périodes : un cours du trimestre 1 et un cours du semestre 1 coexistent bien de septembre à novembre. Un cours sans période (cours annuel) est présent dans toutes les tranches ; un cours avec périodes est présent dans les tranches couvertes par l'une d'elles. Un cours **annuel coexiste donc toujours avec un cours semestriel ou trimestriel** : l'année contient chaque semestre, et le cours annuel est présent dans chaque tranche où l'autre l'est. Il en va de même si l'établissement a créé une période explicite couvrant toute l'année (type « Année ») : sur les dates, elle contient chaque semestre et chaque trimestre. Deux tranches dont les ensembles de cours présents sont identiques n'en font qu'une. C'est le découpage qu'utilisent déjà les moteurs pour l'orthogonalité périodique (BR-001).
>
> **Règle 1 — un service libre.** Pour chaque emploi du temps réel et chaque jour qui a au moins un service concernant la ressource, la ressource doit être **entièrement libre pendant au moins un de ces services** : aucun de ses cours présents ce jour-là ne recoupe les horaires du service. Seuls comptent les services ouverts ce jour-là et destinés à son public (un service réservé aux enseignants ne compte pas pour une classe).
>
> La règle 1 vaut pour **tous les élèves, quel que soit leur régime** : un externe doit aussi pouvoir déjeuner, chez lui. Le régime ne sert qu'à la règle 2, en mode « par élèves ». Une classe dont on ne veut pas protéger le midi garde la dispense `half_board_exempt`. Conséquences :
> - une ressource sans cours pendant l'un des services respecte la règle, qu'elle ait cours le reste de la journée ou non ;
> - le temps libre au-delà de la fermeture de la grille compte comme libre : une classe qui finit à 11h30 un jour fermé l'après-midi est libre pendant tous les services ;
> - une classe qui a cours de 12h00 à 13h00 alors que les services sont 11h30–12h30 et 12h30–13h30 est en défaut : elle a une heure libre, mais à cheval sur les deux services.
>
> **Pénalité de la règle 1** : niveau hard, graduée. Pour un emploi du temps réel et un jour, on mesure, dans chaque service concernant la ressource, le temps occupé par ses cours, et on retient le service le moins occupé : 1000 points (le poids d'une violation, voir « Hiérarchie du score ») par pas horaire occupé, arrondi au pas supérieur. Pour une ressource et un jour, on retient la pire tranche et la pire semaine, puis on additionne : sur les jours, et, en mode « par élèves », sur les profils en défaut de la classe. Ainsi, libérer un service pour un profil améliore toujours le score, même si d'autres profils restent en défaut. Exemple au pas de 30 minutes : un service le moins occupé l'est 30 minutes = 1000 points, entièrement = 2000 points pour un service d'une heure. Libellé : « Demi-pension : aucun service libre » (noms techniques `division_half_board` et `teacher_half_board`, identiques dans les deux moteurs).
>
> **Règle 2 — capacité des services, comptée en élèves.** Les élèves doivent pouvoir être répartis entre les services sans dépasser la capacité de chacun (`HalfBoardService.capacity`, vide = pas de limite). Les enseignants n'occupent pas de place : la capacité ne compte que les élèves.
> - **Unités de répartition** : un groupe d'élèves qui ont le même emploi du temps, et donc les mêmes services libres ; ses élèves peuvent se répartir entre ces services. En mode « par classe », chaque classe est une unité, qui ne peut aller qu'à un service pendant lequel elle n'a aucun cours. En mode « par élèves », chaque profil est une unité, qui ne peut aller qu'à un service pendant lequel ce profil est libre (ses cours : ceux de la classe entière et ceux de ses parties).
> - **Qui compte, et quel jour** :
>   - en mode « par classe » : l'**effectif prévisionnel** de la classe, tous les jours, sans distinguer les régimes. C'est une estimation par excès, puisque les externes sont comptés ;
>   - en mode « par élèves » : un élève ne compte un jour donné que s'il est demi-pensionnaire **et** qu'il déjeune habituellement à la cantine ce jour-là. Son régime est celui d'un demi-pensionnaire ou d'un interne : code SIECLE commençant par `DP` ou `DI` (voir `RefRegime`) ; les externes ne comptent jamais, un élève sans régime renseigné non plus. Le jour fait partie de ses jours de demi-pension (`Student.half_board_days`, §6ter ; vide = tous les jours où un service est ouvert, le forfait « toutes journées ») : un élève au forfait 4 jours sans le mercredi ne compte pas le mercredi. L'effectif d'une unité varie donc d'un jour à l'autre. Au lancement du calcul, si au moins un service a une capacité, le logiciel signale par un avertissement non bloquant le nombre d'élèves sans régime renseigné : ils ne sont pas comptés, et une base où les régimes n'ont pas été importés rendrait la règle 2 sans effet sans que personne ne le voie.
> - **Répartition** : pour chaque jour, chaque tranche et chaque semaine, le logiciel cherche une répartition des unités entre les services où elles sont libres qui respecte les capacités. Ce calcul est **exact** (un problème de flot maximal, petit : quelques services, quelques dizaines de classes ou quelques centaines de profils) : s'il existe une répartition sans dépassement, il la trouve. Il ne s'agit pas d'une nouvelle décision du solveur : la répartition se déduit des cours placés. Une unité qui n'a **aucun** service libre n'entre pas dans ce calcul : elle relève de la règle 1, qui la pénalise déjà.
> - **Pénalité** : niveau hard, 1000 points par élève qui ne trouve pas de place, en retenant la pire tranche et la pire semaine de chaque jour, puis en additionnant sur les jours. Libellé : « Demi-pension : capacité dépassée » (nom technique `half_board_capacity`, contrainte « Half board capacity »).
> - **Restitution** : une répartition des élèves entre les services (quelles classes, quels groupes, combien d'élèves à chaque service, chaque jour), pour la vie scolaire et le service de restauration : **Paramètres › Demi-pension › Répartition au réfectoire** (ressource `half_board_distribution_lines`), une ligne par jour, semaine réelle (seulement si l'emploi du temps alterne), service et groupe d'élèves, et une ligne « Sans place » pour les élèves qui n'en trouvent pas. Les périodes n'y sont pas distinguées : tous les cours placés sont pris en compte, ce qui donne la journée la plus chargée de l'année. Le tableau de bord compte ces lignes « Sans place ».
>   - **Une lecture de l'emploi du temps actuel, jamais une décision enregistrée.** Le moteur ne choisit pas de service : il place des cours, et vérifie seulement qu'une répartition respectant les capacités (et, avec l'équilibrage, aussi égale que possible) existe. Le tableau se recalcule à chaque ouverture, à partir des cours placés en base à cet instant, qu'ils viennent d'un calcul, d'un placement à la main ou des données de démonstration : il change dès qu'un cours bouge, et n'attend pas de calcul pour s'afficher (sans aucun cours placé, chacun est libre à tous les services).
>   - **Service imposé ou proposé.** Un groupe qui a cours pendant un service ne peut déjeuner qu'aux autres : si un seul lui reste, son service est imposé par les horaires. Un groupe libre à plusieurs services pourrait aller à l'un ou à l'autre : la ligne montre alors une proposition, une répartition qui tient dans les capacités (la plus égale possible avec l'équilibrage), que la vie scolaire reste libre d'organiser autrement.
>
> **Équilibrage des services (préférence souple).** Quand le paramètre « Équilibrer automatiquement les services » (`HALF_BOARD_BALANCE`) est activé (par défaut), le logiciel cherche en plus, chaque jour, une fréquentation **aussi égale que possible** entre les services qui accueillent les classes. C'est l'équivalent de l'option « Équilibrer automatiquement » des logiciels du marché, mais en **préférence** et non en règle stricte : on répartit des classes entières ou des groupes d'élèves qui déjeunent ensemble, et un partage exact est souvent impossible (trois classes de 25, 26 et 27 élèves ne se partagent pas en 39 / 39).
> - **Qui compte** : les mêmes élèves que la règle 2, selon le mode (effectif prévisionnel en mode « par classe », demi-pensionnaires et internes du jour en mode « par élèves »).
> - **Mesure** : pour chaque jour, chaque tranche et chaque semaine, la charge du service le plus rempli dans la répartition la plus égale possible, compte tenu des services libres de chacun et sans jamais laisser plus d'élèves sans place que la règle 2 seule ; on la compare à la charge qu'on atteindrait si tous les élèves étaient libres à tous les services (l'équilibre idéal, compte tenu des capacités : 100 et 300 places pour 400 élèves donnent 100 / 300 sans écart). L'écart est compté en élèves.
> - **Pénalité** : niveau medium (celui des trous), 2 points par élève au-delà de l'équilibre, en retenant la pire tranche et la pire semaine de chaque jour, puis en additionnant sur les jours : une classe de 30 entièrement mal placée coûte à peu près une heure de trou. Libellé : « Demi-pension : services déséquilibrés » (nom technique `half_board_balance`, contrainte « Half board balance »).
> - **Capacité et équilibrage se combinent** : la capacité reste la limite physique du réfectoire (règle stricte), l'équilibrage une préférence en deçà. Avec l'équilibrage, la restitution « Répartition au réfectoire » montre la répartition la plus égale possible.
>
> **Placement manuel** : les deux règles dépendent de l'ensemble des cours de la journée, pas du seul cours déplacé. Comme les autres contraintes par ressource (BR-003), elles **ne bloquent pas** le placement manuel côté API. Elles dégradent le score hard, et l'alerte « 🚨 Attention » de BR-005 les nomme. L'aide au placement (heatmap) en tient compte d'office, puisqu'elle repose sur le score.
>
> **Interaction avec les trous (BR-003)** : sans précaution, le temps du repas compterait comme un trou et la minimisation des trous, toujours active, pousserait le solveur à remplir le midi. Le calcul du trou d'une journée en déduit donc le service, voir la note de BR-003.
>
> **Interaction avec l'amplitude** : `max_presence_hours_per_day` (enseignants) ne change pas, le repas reste compris dans l'amplitude de présence.
>
> **Pseudo-cours « Repas »** : le contournement qui crée un cours de matière filtrable (`is_excluded_from_sts`) pour représenter le repas devient inutile, et même nuisible : comme tout cours, il occupe la ressource et l'empêche d'être libre pendant un service. Un établissement qui l'utilisait doit supprimer ces cours en paramétrant ses services.
>
> **Mise en œuvre en deux temps** : la règle 1 d'abord (services, dispense, deux modes, déduction des trous), puis la règle 2 (effectif prévisionnel des classes, régimes et jours de demi-pension des élèves, unités de répartition, capacité, restitution). Sans capacité renseignée sur aucun service, la règle 2 est sans effet : la première étape est donc utilisable seule.
>
> **Limites assumées (hors périmètre)** :
> - dans une cité scolaire, les services sont communs à tous les établissements de la base (un seul réfectoire) ;
> - le mode « par classe » est plus contraignant que la réalité : une classe dédoublée au midi est en défaut, et la capacité compte tout l'effectif prévisionnel, externes compris ;
> - le mode « par élèves » suppose la répartition des élèves dans les classes et les groupes à jour : un élève pas encore placé dans une partition est vu sans les cours de cette partition, donc libre plus souvent qu'il ne le sera. Le mode automatique y passe dès que toutes les classes sont peuplées, même si la répartition dans les groupes n'est pas finie : le réglage « Par classe » permet alors de le retarder ;
> - le régime, les jours de demi-pension et les parties de classe pris en compte sont ceux en vigueur au moment du calcul, sans suivre leurs changements en cours d'année.
>
> **Scénarios d'acceptation** (services : 1er de 11h30 à 12h30, 2e de 12h30 à 13h30, du lundi au vendredi, pour les classes et les enseignants, pas de 30 minutes ; mode « par classe » sauf mention contraire) :
> 1. **Given** une classe ayant cours de 8h00 à 12h30 puis de 13h30 à 17h00, **When** le score est calculé, **Then** la règle 1 est respectée (2e service libre) et le trou de la journée vaut 0 (le service est déduit).
> 2. **Given** une classe ayant cours de 8h00 à 12h00 puis de 13h00 à 17h00, **When** le score est calculé, **Then** elle a une heure libre, mais chaque service est occupé 30 minutes : la classe est pénalisée de 1000 points hard.
> 3. **Given** un enseignant dont la contrainte porte `half_board_exempt`, **When** il a cours de 8h00 à 14h00 sans interruption, **Then** aucune pénalité de demi-pension n'est appliquée.
> 4. **Given** aucun service paramétré, **When** le solveur tourne, **Then** son résultat est identique à celui d'avant l'introduction de la règle.
> 5. **Given** des services ouverts du lundi au vendredi sauf le mercredi, **When** une classe a cours le mercredi de 8h00 à 14h00, **Then** aucune pénalité n'est appliquée pour ce mercredi.
> 6. **Given** un 3e service de 13h30 à 14h30 réservé aux enseignants, **When** une classe n'est libre que de 13h30 à 14h30, **Then** la classe est en défaut : ce service ne la concerne pas.
> 7. **Given** une classe dont les seuls cours entre 11h30 et 13h30 sont un cours en semaine A de 11h30 à 12h30 et un cours en semaine B de 12h30 à 13h30, **When** le score est calculé, **Then** chaque semaine laisse un service libre et la règle 1 est respectée.
> 8. **Given** une classe partagée en deux demi-groupes G1 et G2 (partition « Demi-classe »), en classe entière de 8h00 à 11h30 et de 13h30 à 17h00, G1 ayant cours de 11h30 à 12h30 et G2 de 12h30 à 13h30, **When** le score est calculé en mode « par classe », **Then** la classe n'a aucun service sans cours et elle est pénalisée de 2000 points hard. **When** il est calculé en mode « par élèves », les élèves étant répartis entre G1 et G2, **Then** le profil G1 a le 2e service libre, le profil G2 le 1er, et la règle 1 est respectée.
> 9. **Given** en mode « par élèves » une classe avec une partition « LV2 » (Espagnol, Allemand) et une partition « Latin » (une seule partie, Latin), en classe entière de 8h00 à 11h30 et de 13h30 à 17h00, le Latin ayant cours de 11h30 à 12h30 et l'Allemand de 12h30 à 13h30, **When** aucun élève ne suit à la fois le Latin et l'Allemand, **Then** aucun profil n'est en défaut et la règle 1 est respectée ; **When** un élève suit les deux, **Then** son profil n'a aucun service libre et la classe est pénalisée de 2000 points hard.
> 10. **Given** un enseignant ayant cours de 8h00 à 11h30 et de 13h30 à 17h00 toute l'année, un cours du semestre 1 de 11h30 à 12h30 et un cours du semestre 2 de 12h30 à 13h30, **When** le score est calculé, **Then** chaque semestre laisse un service libre et la règle 1 est respectée. **Given** le même enseignant avec le second cours au trimestre 1 au lieu du semestre 2, **Then** la tranche commune au trimestre 1 et au semestre 1 n'a aucun service libre, et l'enseignant est pénalisé.
> 11. **Given** le même enseignant, avec un cours annuel de 11h30 à 12h30 (sans période, ou rattaché à une période couvrant toute l'année) et un cours du semestre 2 de 12h30 à 13h30, **When** le score est calculé, **Then** la tranche du semestre 2 n'a aucun service libre (le cours annuel y est présent) et l'enseignant est pénalisé ; la tranche du semestre 1 garde le 2e service libre.
> 12. **Given** deux services de 100 places et deux classes d'effectif prévisionnel 60, toutes deux libres seulement pendant le 1er service, **When** le score est calculé, **Then** 20 élèves n'ont pas de place : pénalité de 20 000 points hard. **When** l'une des classes est aussi libre pendant le 2e service, **Then** une répartition sans dépassement existe (une classe à chaque service) et la règle 2 est respectée.
> 13. **Given** une classe d'effectif prévisionnel 30 dont 10 externes, **When** les places sont comptées en mode « par classe », **Then** elle occupe 30 places ; **When** elles sont comptées en mode « par élèves », **Then** elle en occupe 20.
> 14. **Given** en mode « par élèves » une classe dont les demi-groupes G1 (12 demi-pensionnaires) et G2 (13) ont chacun un service libre différent, **When** la répartition est calculée, **Then** G1 et G2 sont comptés chacun dans son service (12 et 13 places), et non la classe entière dans un seul.
> 15. **Given** en mode « par élèves » une classe de 25 demi-pensionnaires dont 10 au forfait 4 jours sans le mercredi, et des services ouverts le mercredi, **When** les places sont comptées, **Then** la classe occupe 25 places du lundi au vendredi sauf le mercredi, où elle en occupe 15.
> 16. **Given** en mode « par élèves » une classe de 25 élèves dont 5 sans régime renseigné et 20 demi-pensionnaires, **When** les places sont comptées, **Then** elle occupe 20 places, et le lancement du calcul affiche un avertissement mentionnant les 5 élèves sans régime.
> 17. **Given** deux services de 100 places et les 6e A, B, C et D de l'exemple ci-dessus (effectif prévisionnel 40 chacune), toutes libres seulement pendant le 2e service, **When** le score est calculé, **Then** la règle 1 ne pénalise aucune classe et la règle 2 pénalise 60 élèves (60 000 points hard), dans le même score. **When** la 6e C est rendue libre pendant le 1er service, **Then** la pénalité de la règle 2 tombe à 20 élèves (20 000 points hard).
> 18. **Given** le réglage « Automatique » et un établissement dont tous les élèves ont une classe, **When** le score est calculé, **Then** la demi-pension est évaluée par élèves ; **Given** au moins un élève sans classe, **Then** elle est évaluée par classe. **Given** le réglage « Par classe », **When** tous les élèves ont une classe, **Then** elle reste évaluée par classe. Dans tous les cas, l'assistant « Placement automatique » affiche le mode retenu et sa raison, et le score, l'aide au placement et le calcul utilisent le même mode.

**BR-007: Sites distants — temps de trajet et changements de site**
> **Nature : 🔴 Hard Rule (Stricte), active dès qu'une donnée de site la déclenche** (un temps de trajet, un moment de changement « aux pauses » ou un nombre maximal de changements) — *spécifiée le 2026-12-24 ; lots 1 à 5 livrés les 2026-12-24 et 2026-12-25 (données et saisie, timetable_base 1.9.0 ; préparation des données du calcul ; règles 1 et 2 dans les deux moteurs ; affichage) ; choix tranchés le 2026-12-24 (en fin de règle).*
>
> **Besoin** : un établissement réparti sur plusieurs sites (bâtiments éloignés, annexe, gymnase municipal, lycée professionnel associé) doit laisser à un enseignant ou à une classe le temps d'aller d'un site à l'autre entre deux cours, et limiter le nombre de ces déplacements. Sans cette règle, le calcul automatique peut placer un cours au site principal de 9h00 à 10h00 puis un cours à l'annexe à 10h00, et l'enseignant comme la classe arrivent en retard.
>
> **Référence : ce que fait EDT** (Index Éducation, guide pratique 2023 p. 62-63 et base de connaissance en ligne, fiches 1485-175, 51-6877, 54-1964 et 54-183, consultées le 2026-12-24) :
>
> | Fonction d'EDT | Ce que nous retenons |
> |---|---|
> | Interrupteur « Activer » la gestion des sites (Paramètres > Établissement > Sites) | Pas d'interrupteur : la règle s'applique dès qu'un paramètre la déclenche, comme la demi-pension (BR-006). Pas d'état caché. |
> | Liste des sites, avec une couleur facultative | Idem (`Site.color`). |
> | Tableau des trajets inter-sites, une durée **par sens** (A → B et B → A), par pas de 30 minutes, 0h00 possible | Une seule ligne par couple de sites, valable dans les deux sens (décidé le 2026-12-24) : le cas d'un trajet plus long dans un sens est rare, et l'on saisit alors la durée la plus longue. Durée en minutes. |
> | Par couple et par sens, « Permettre le changement » pour les professeurs/personnels et pour les classes : « À tout moment », « Aux récréations », « Aux pauses » | Par couple (les deux sens), pour les enseignants et pour les classes : « À tout moment » ou « Aux pauses », les pauses étant les récréations et la césure de midi déjà paramétrées. |
> | Jusqu'à trois heures de pause par public (Pause 1, 2, 3) | Non repris : les récréations et la césure de midi de la grille horaire en tiennent lieu (décidé le 2026-12-24). |
> | Nombre maximal de changements de site par jour et par semaine, valeur par défaut pour les professeurs/personnels et pour les classes | Pas de valeur par défaut globale (décidé le 2026-12-24) : le maximum est propre à chaque enseignant et à chaque classe, dans sa fiche de contraintes, comme les autres maximums (heures par jour, demi-journées…). Pour le donner à tous, on utilise la modification groupée de la liste. |
> | Valeur propre à un enseignant (par jour, par semaine), ou dispense des contraintes de site pour cet enseignant | Maximum par enseignant **et par classe** (`ResourceConstraint`, ligne précédente). **Pas de dispense** (décidé le 2026-12-24) : personne ne se téléporte, le temps de trajet vaut pour tous. Une ressource sans maximum n'a pas de limite de changements. |
> | Site renseigné sur la salle (le cours en hérite), ou sur le cours si les salles sont affectées après le placement | Site renseigné sur la salle seulement. Un cours demande dès sa création une salle ou un groupe de salles d'un seul site : son site est donc connu dès le placement, sans champ sur le cours (ci-dessous, « Site d'un cours »). |
> | Toutes les salles d'un groupe de salles doivent être sur le même site | Idem : toutes les salles d'un groupe, sous-groupes compris, sont sur le même site, ou toutes sans site (décidé le 2026-12-24, voir `Classroom.site_id`, §10). |
> | Afficher le site sur les cours, ou colorer les cours selon leur site (Mes préférences > Grilles > Contenu des cours) | Repris dans un lot d'affichage (ci-dessous, « Mise en œuvre »). |
>
> **Site d'un cours.** Les règles raisonnent sur le **site effectif** de chaque cours : le site commun à toutes ses salles, salles précises demandées comme groupes de salles demandés (`CourseClassroomRequirement`, §10bis). Un groupe de salles n'ayant qu'un site (§10), il suffit de demander une salle ou un groupe de l'Annexe pour que le cours soit à l'Annexe, dès le placement et avant l'attribution de la salle précise. Il n'y a pas de site sur le cours : un cours d'EPS au gymnase municipal demande une salle « Gymnase municipal » rattachée au site « Gymnase », ce qui fait aussi apparaître le lieu dans les emplois du temps.
>
> Le site est **inconnu** quand le cours n'a aucune salle, quand ses salles n'ont pas de site, ou quand il demande des salles de plusieurs sites. Un cours de site inconnu **n'est soumis à aucune des deux règles** et **interrompt l'enchaînement** : on ne vérifie ni le trajet qui y mène, ni celui qui en part, et aucun changement de site n'est compté de part et d'autre. C'est la conduite prudente envers l'utilisateur : le logiciel ne suppose jamais un lieu qu'on ne lui a pas donné.
>
> Cours composés : chaque cours enfant a son propre site effectif. Le site d'une ressource à un moment donné est celui du cours qu'elle suit réellement : le cours enfant qui la porte, à défaut le cours parent.
>
> **Paramétrage** :
> - les **sites** (`Site`, §8) et le **site des salles et des groupes de salles** (`Classroom.site_id`, §10) ;
> - les **temps de trajet entre sites** (`SiteTravelTime`, §8b) : la durée et, pour chaque public, le moment où le changement est permis ;
> - par ressource, dans la fiche de contraintes d'un enseignant ou d'une classe (`ResourceConstraint`, §15.A et §15.C) : le **maximum de changements de site** par jour et par semaine, vide par défaut (pas de limite) ;
> - le **mode d'évaluation des classes**, commun avec la demi-pension (ci-dessous, « Classes : par classe ou par élèves »).
>
> **Qui est concerné.** Les **enseignants**, un par un : on sait toujours où est un enseignant, puisque ses cours sont les siens. Les **classes**, selon le mode d'évaluation des classes (ci-dessous). Les **personnels** non enseignants sont soumis à la règle 1 (délai et moment, avec le moment de changement des enseignants) ; ils n'ont pas de maximum de changements, faute de fiche de contraintes. Les élèves détachés ne sont pas évalués individuellement.
>
> **Classes : par classe ou par élèves.** Pour une classe partagée en groupes, savoir qui se déplace suppose de savoir quels élèves suivent quels cours. Exemple : une 2nde A a de 10h00 à 11h00 l'Espagnol au Principal et l'Allemand à l'Annexe (partition « LV2 »), puis à 11h00 le Latin, suivi par quelques élèves seulement, au Principal. Les latinistes doivent-ils traverser ? Seulement si certains d'entre eux font de l'Allemand.
> - **Mode « par classe »** : tant que les élèves ne sont pas répartis dans les groupes, le logiciel ne peut pas répondre. Il suppose alors que n'importe quel élève peut suivre n'importe quel groupe, et évalue la classe avec **tous** ses cours, en classe entière et dans tous ses groupes. Il voit l'enchaînement Allemand (Annexe) → Latin (Principal) sans délai et pénalise, même si aucun germaniste ne fait de Latin. C'est **prudent** : aucun déplacement réel n'échappe à la règle, au prix de contraintes parfois inutiles. Il compte aussi les changements de site de tous les groupes ensemble : si G1 change de site à 10h00 et G2 à 14h00, la classe compte deux changements dans la journée, alors que chaque élève n'en fait qu'un.
> - **Mode « par élèves »** : une fois les élèves répartis, le logiciel évalue chaque **profil d'élèves** séparément (les élèves de la classe qui suivent exactement les mêmes parties de classe, BR-006, « Profils d'élèves »). Le profil « Allemand sans Latin » n'a pas de Latin : il ne traverse pas ; le profil « Espagnol et Latin » reste au Principal. Aucune pénalité si aucun profil ne cumule Allemand et Latin. C'est **exact**, à condition que la répartition soit à jour.
>
> C'est exactement le dilemme de la demi-pension (BR-006, « Deux modes d'évaluation des classes »), pour la même raison : la précision dépend de l'avancement de la rentrée. Les deux règles partagent donc **un seul réglage** (décidé le 2026-12-24) : « Mode d'évaluation des classes », **Paramètres > Réglages**, avec les mêmes trois valeurs et le même fonctionnement. En position « Automatique » (par défaut), chaque établissement est évalué par élèves dès qu'il compte au moins un élève et aucun élève sans classe, par classe sinon ; « Par classe » et « Par élèves » forcent le mode pour tous. Deux réglages poseraient deux fois la même question (« les élèves sont-ils répartis ? »), sans cas réaliste où l'on voudrait évaluer la demi-pension par classe et les sites par élèves, ou l'inverse. Ce réglage s'appelait « [Demi-pension] : mode d'évaluation des classes » (`HALF_BOARD_EVALUATION_MODE`) : il est renommé au lot 1, libellé et clé (`CLASS_EVALUATION_MODE`), par une migration du module timetable_base qui conserve la valeur choisie (§0ter). Les assistants « Placement automatique » et « Optimiser l'emploi du temps », qui affichent déjà le mode retenu et sa raison pour la demi-pension, l'affichent aussi quand une donnée de site déclenche BR-007.
>
> **Principe d'évaluation.** Comme la demi-pension, la règle s'évalue sur chaque **emploi du temps réel** (BR-006, « Principe d'évaluation ») : une ressource, une tranche de calendrier, une semaine (A ou B), un jour. On y range les cours par heure de début. Un cours C2 **suit** un cours C1 quand il commence à la fin de C1 ou après, et qu'aucun autre cours de la ressource ne commence entre la fin de C1 et le début de C2. Deux cours qui se chevauchent (deux demi-groupes en parallèle, en mode « par classe ») ne se suivent pas ; chacun est comparé au cours qui le suit. Un **changement de site** est un couple de cours qui se suivent, de sites effectifs connus et différents.
>
> **Règle 1 — délai de trajet et moment du changement.** Pour chaque changement de site, du site S1 (cours C1) au site S2 (cours C2) :
> - **délai** : le temps libre entre la fin de C1 et le début de C2 doit être au moins égal au temps de trajet de S1 à S2 (§8b) ;
> - **moment** : si le changement entre S1 et S2 n'est permis qu'« aux pauses » pour ce public, une pause doit tomber entre la fin de C1 et le début de C2, bornes comprises. Les pauses sont la récréation du matin et celle de l'après-midi (`HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT`, `HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT`, §0bis), quand elles sont définies, et la césure de midi (celle qui sépare la matinée de l'après-midi pour les demi-journées, §15.A).
>
> Sans ligne de trajet pour un couple de sites, la durée vaut 0 et le changement est permis à tout moment ; il compte tout de même pour la règle 2.
>
> **Pénalité de la règle 1** : niveau hard, graduée. Délai : 1000 points (le poids d'une violation, voir « Hiérarchie du score ») par pas horaire manquant, arrondi au pas supérieur. Moment : 1000 points par changement hors pause. Pour une ressource et un jour, on retient la pire tranche et la pire semaine, puis on additionne sur les jours (et, en mode « par élèves », sur les profils). Libellés : « Sites : temps de trajet insuffisant » (nom technique `site_travel_time`) et « Sites : changement de site hors pause » (`site_change_moment`), identiques dans les deux moteurs.
>
> **Règle 2 — nombre de changements de site.** Le nombre de changements de site d'une ressource ne dépasse pas son maximum par jour, ni, additionné sur les jours de la semaine, son maximum par semaine. Le maximum est celui de la fiche de contraintes de la ressource ; vide, pas de limite. Un maximum de 0 interdit tout changement de site. En mode « par élèves », chaque profil d'une classe reçoit le maximum de sa classe.
>
> **Pénalité de la règle 2** : niveau hard, 1000 points par changement au-delà du maximum, par jour pour le maximum quotidien, par semaine pour le maximum hebdomadaire, en retenant la pire tranche et la pire semaine. Libellé : « Sites : trop de changements de site » (`site_max_changes`).
>
> **Pas de dispense** : contrairement à la demi-pension, où l'on peut accepter qu'une personne n'ait pas de pause déjeuner (case « Pause déjeuner non exigée »), aucune ressource n'est dispensée de ces règles : un enseignant ou une classe ne peut pas être à deux endroits sans le temps d'aller de l'un à l'autre. Seul le nombre de changements se règle par ressource (son maximum).
>
> **Application** :
> - **placement des cours** (`COURSE_PLACEMENT`), dans les deux moteurs, avec le score, l'aide au placement (heatmap), l'alerte après un déplacement manuel (BR-005) et le tableau de bord ;
> - **placement manuel** : comme les autres contraintes par ressource (BR-003), les deux règles **ne bloquent pas** le placement côté API (seul un chevauchement strict le bloque) ; elles dégradent le score hard, et l'alerte « 🚨 Attention » de BR-005 les nomme ;
> - **attribution des salles** (`CLASSROOM_ASSIGNMENT`) : rien à faire. La salle précise est choisie dans le groupe demandé, donc sur le site déjà connu au placement : l'attribution ne change jamais le site d'un cours ;
> - **transparence** : quand une donnée de site déclenche la règle, les assistants « Placement automatique » et « Optimiser l'emploi du temps » affichent le nombre de cours de site inconnu, qui échappent à la règle (« 14 cours n'ont pas de site connu : ils ne sont pas soumis aux temps de trajet »), avec un lien vers la liste de ces cours.
>
> **Saisie** :
> - **Paramètres > Sites**, un seul écran à deux listes superposées (2026-12-28, auparavant deux onglets) : « Sites » (code, nom, couleur) au-dessus, « Temps de trajet entre deux sites » en dessous — tous les trajets, quel que soit le site sélectionné —, une liste à saisie directe, colonnes « Site A », « Site B », « Durée (min) », « Changement des enseignants », « Changement des classes » (« À tout moment » / « Aux pauses ») ;
> - fiche de la salle : le champ « Site / Bâtiment » existe déjà ; sur un groupe, il s'applique à toutes ses salles (§10) ;
> - contraintes enseignant et classe : un groupe « Sites » (maximum de changements par jour, par semaine) ;
>
> **Mise en œuvre en cinq lots.** Chaque lot livre son code, ses tests, ses traductions et sa documentation, et laisse la base cohérente et l'application utilisable. Ordre : 1 → 2 → 3 → 4 ; le lot 5 ne dépend que du lot 1. Tant que le lot 3 n'est pas livré, les données de site n'ont aucun effet sur le calcul.
>
> **Lot 1 — Données et saisie** (module timetable_base). *Fait le 2026-12-24 (timetable_base 1.9.0, migration `v1_9_0/pre_sites.py`, tests `backend/app/modules/timetable_base/tests/test_sites.py`). À la fin : tout se saisit, le calcul n'en tient pas encore compte.* Ce qui existe déjà et reste tel quel : les tables `sites` (code, nom) et `site_travel_times` (couple de sites, durée de 0 à 180 minutes, une ligne par couple avec `from_site_id < to_site_id`), le site d'une salle (`Classroom.site_id`, déjà dans la fiche Salle), la table unique `ResourceConstraint` dont les colonnes servent aux enseignants comme aux classes, et le mécanisme des paramètres système. À faire :
> - `Site.color` (couleur facultative, même sélecteur que la couleur des alternances) ;
> - `SiteTravelTime` : les colonnes `teacher_change_moment` et `division_change_moment` (« À tout moment », par défaut, ou « Aux pauses ») ; les libellés « Site A » / « Site B » au lieu de « départ » / « arrivée » ; les deux sites rangés dans l'ordre avant l'enregistrement (aujourd'hui, une saisie dans l'autre ordre se heurte à une erreur brute de la base) ;
> - `ResourceConstraint` : `max_site_changes_per_day` et `max_site_changes_per_week` (entiers facultatifs, vide = pas de limite) ; suppression de `max_travel_trips_per_day` et du type de ressource `Site` (jamais saisis) ;
> - un seul site par groupe de salles (§10) : rattachement d'une salle d'un autre site refusé, changement du site d'une salle membre refusé, site d'un groupe reporté sur toutes ses salles ;
> - renommage du mode d'évaluation des classes : libellé « Mode d'évaluation des classes », clé `CLASS_EVALUATION_MODE`, dans le code, les tests et les guides de la demi-pension ;
> - migration de timetable_base : colonnes ajoutées, colonne et lignes `Site` supprimées, clé renommée en gardant sa valeur ;
> - écrans : **Paramètres > Sites** (listes « Sites » et « Temps de trajet », superposées) ; groupe « Sites » (maximums par jour et par semaine) dans les fiches de contraintes enseignant et classe ;
> - jeu de démonstration : deux sites, des salles et des groupes sur chacun, quelques trajets, sans empêcher le placement automatique de trouver une solution ;
> - tests : règle des groupes, rangement des sites, migration ; guide du chef d'établissement (paramétrage des sites).
>
> **Lot 2 — Préparation des données du calcul**, commune aux deux moteurs (module timetable_solver, sur le modèle de la préparation de la demi-pension). *Fait le 2026-12-24 (`sites_collection.py`, architecture.md § 26.D, tests `test_sites_collection.py`). À la fin : rien de visible, tout se teste à part.*
> - le site effectif de chaque cours **pour chacune de ses ressources** : pour un cours composé, celui du cours enfant qui porte l'enseignant ou le groupe ; le marqueur « site inconnu » qui interrompt l'enchaînement ;
> - la matrice des trajets et ses moments, les instants de pause (récréations et césure de midi), les maximums de chaque enseignant et de chaque classe ;
> - le mode d'évaluation et les profils d'élèves, repris de la demi-pension ;
> - tests unitaires : site déduit d'une salle ou d'un groupe, cours composé, salles de plusieurs sites, cours sans salle, salle sans site.
>
> **Lot 3 — Règle 1, délai et moment**, dans les deux moteurs. *Fait le 2026-12-25 (contraintes « Site travel time » et « Site change moment », tests `test_sites_engines.py` et tests Rust `site_tests`). À la fin : le placement automatique respecte les temps de trajet et les pauses ; un déplacement manuel fautif déclenche l'alerte.*
> - SolverForge : contraintes `site_travel_time` et `site_change_moment`, évaluées par ressource, jour, tranche de calendrier et semaine, avec les fonctions de la demi-pension ; liaison Python et moteur WebAssembly du navigateur reconstruits ;
> - Timefold : les mêmes contraintes ;
> - libellés pour l'alerte après un déplacement (BR-005) et le tableau de bord ; message des assistants (cours de site inconnu, mode d'évaluation retenu) ; vérification de l'aide au placement (heatmap), qui suit le score ;
> - tests : les deux moteurs comparés sur les scénarios 1 à 4, 7, 8 et 10 à 14 ; temps de calcul mesuré sur le jeu de démonstration.
>
> **Lot 4 — Règle 2, nombre de changements**, dans les deux moteurs. *Fait le 2026-12-25 (contrainte « Site max changes »). À la fin : les maximums par jour et par semaine sont respectés.*
> - contrainte `site_max_changes`, comptée sur les enchaînements du lot 3, avec les maximums préparés au lot 2 ;
> - libellé, traductions, scénarios 5 et 6.
>
> **Lot 5 — Affichage.** *Fait le 2026-12-25 (site calculé côté interface par `dataStore.courseSiteId`, même règle que le calcul). À la fin : on voit sur la grille où se passe chaque cours.*
> - **Réglages de la grille**, section « Présentation » (réglages mémorisés dans le navigateur) : une ligne « Couleur des cours » (« Matière », par défaut, ou « Site »), proposée seulement s'il existe au moins deux sites ; un cours de site inconnu, ou d'un site sans couleur, en gris neutre ; un interrupteur « Afficher le site sur les cours » ;
> - une ligne « Site » dans la Fiche T, déduite des salles, en lecture seule.
>
> **Limites assumées (hors périmètre)** :
> - pas d'heures de pause libres par public (les Pause 1, 2, 3 d'EDT) ;
> - les personnels n'ont pas de maximum de changements ;
> - pas d'évaluation par élève détaché ;
> - le trajet depuis le domicile (premier cours de la journée) et vers le domicile (dernier cours) n'est jamais compté.
>
> **Décisions du 2026-12-24** : les pauses sont les récréations et la césure de midi déjà paramétrées, sans heures de pause propres ; toutes les salles d'un groupe sont sur un même site, ou toutes sans site ; pas de site sur le cours ; le mode d'évaluation des classes est commun avec la demi-pension ; une seule durée de trajet par couple de sites, valable dans les deux sens ; aucune dispense des règles de site ; pas de valeur par défaut globale du maximum de changements, qui se saisit par enseignant et par classe. Plus aucune question ouverte.
>
> **Scénarios d'acceptation** (sites « Principal » et « Annexe », trajet de 30 minutes dans les deux sens, permis à tout moment ; pas de 30 minutes ; récréation du matin à 10h00 ; mode « par classe ») :
> 1. **Given** un enseignant ayant cours au Principal de 9h00 à 10h00 puis à l'Annexe de 10h00 à 11h00, **When** le score est calculé, **Then** il est pénalisé de 1000 points hard (« Sites : temps de trajet insuffisant »).
> 2. **Given** le même enseignant, son second cours commençant à 10h30, **When** le score est calculé, **Then** aucune pénalité de site n'est appliquée.
> 3. **Given** un trajet de 45 minutes et le second cours à 10h00, **When** le score est calculé, **Then** la pénalité vaut 2000 points (deux pas manquants, 45 minutes arrondies au pas supérieur).
> 4. **Given** un changement permis « aux pauses » pour les classes, une classe ayant cours au Principal de 8h00 à 9h00 puis à l'Annexe de 9h30 à 10h30, **When** le score est calculé, **Then** le délai est respecté mais aucune pause ne tombe entre 9h00 et 9h30 : 1000 points (« Sites : changement de site hors pause »). **Given** les cours de 9h00 à 10h00 puis de 10h30 à 11h30, **Then** la récréation de 10h00 tombe entre les deux : aucune pénalité.
> 5. **Given** un enseignant dont la fiche de contraintes porte un maximum de 1 changement de site par jour, qui a cours Principal, puis Annexe, puis Principal le même jour (délais respectés), **When** le score est calculé, **Then** il est pénalisé de 1000 points (« Sites : trop de changements de site »). **Given** son maximum est vide ou vaut 2, **Then** aucune pénalité.
> 6. **Given** une classe dont la fiche de contraintes ne porte aucun maximum, **When** elle enchaîne Principal, Annexe, Principal le même jour avec les délais de trajet, **Then** aucune pénalité n'est appliquée ; **Given** le même enchaînement sans délai, **Then** le temps de trajet est pénalisé : l'absence de maximum ne lève jamais la règle 1.
> 7. **Given** un cours sans salle ni site entre un cours au Principal et un cours à l'Annexe, sans temps libre entre eux, **When** le score est calculé, **Then** aucune pénalité de site n'est appliquée et aucun changement n'est compté.
> 8. **Given** un cours en semaine A à l'Annexe de 10h00 à 11h00 et un cours en semaine B au Principal au même horaire, précédés d'un cours hebdomadaire au Principal de 9h00 à 10h00, **When** le score est calculé, **Then** seule la semaine A est en défaut, et la pénalité vaut 1000 points (pire semaine).
> 9. **Given** un groupe de salles dont toutes les salles sont au Principal, **When** on y rattache une salle de l'Annexe, **Then** l'enregistrement est refusé avec un message nommant la salle, son site et celui du groupe.
> 10. **Given** un cours qui demande le groupe « Labos Annexe », dont toutes les salles sont à l'Annexe, et qui n'a pas encore de salle précise, **When** le score est calculé, **Then** le cours est considéré à l'Annexe.
> 11. **Given** aucun temps de trajet, aucun moment « aux pauses » et aucun maximum, **When** le solveur tourne, **Then** son résultat est identique à celui d'avant l'introduction de la règle.
> 12. **Given** un déplacement manuel qui crée un trajet trop court, **When** le cours est déposé, **Then** le placement est enregistré et l'alerte « 🚨 Attention » nomme « Sites : temps de trajet insuffisant ».
> 13. **Given** la 2nde A de l'exemple (Espagnol au Principal et Allemand à l'Annexe de 10h00 à 11h00, Latin au Principal à 11h00) et aucun élève qui cumule Allemand et Latin, **When** le score est calculé en mode « par classe », **Then** la classe est pénalisée de 1000 points (Allemand → Latin sans délai) ; **When** il est calculé en mode « par élèves », **Then** aucune pénalité n'est appliquée.
> 14. **Given** un trajet Principal → Annexe saisi à 30 minutes, **When** un enseignant enchaîne l'Annexe puis le Principal, **Then** le même délai de 30 minutes s'applique.

### Domaines de résolution du solveur : Placement des cours et Attribution des salles

**Module.** Tout le calcul automatique — placement, attribution des salles, optimisation, aide au
placement (heatmap), score de l'emploi du temps et alertes après un déplacement — forme le module
`timetable_solver` (voir [architecture.md § 28.H](architecture.md)). Sans lui, l'emploi du temps
se construit à la main : la grille, le glisser-déposer, le verrouillage et le retrait d'un cours
fonctionnent, mais ni les assistants de calcul, ni le score, ni l'interrupteur « Placement
assisté » ne sont proposés.

Contrairement à une hypothèse initiale de conception, la salle n'est **pas** une variable résolue dans la même passe de résolution que le créneau horaire et la semaine d'alternance. Une étude comparative des logiciels du marché les plus matures a montré qu'ils séparent structurellement le placement horaire de l'attribution précise des salles — et que ce découplage répond à un problème réel : les préférences de salle (fines, volatiles) ne doivent influencer qu'un choix secondaire, une fois la grille horaire posée, plutôt que de polluer le score qui pilote l'acceptation des mouvements du solveur principal. La salle est donc, pendant le placement horaire, une **ressource contrainte** (une exigence de quantité sur un groupe de salles, garantissant qu'« au moins une salle du groupe sera libre », voir **CourseClassroomRequirement**, section 10bis) plutôt qu'une variable résolue directement — le choix de la salle précise est déporté vers une résolution dédiée, ultérieure, pilotée par les préférences (professeur, division, ordre, capacité).

Deux domaines de résolution distincts en résultent, désignés `COURSE_PLACEMENT` (créneau + semaine) et `CLASSROOM_ASSIGNMENT` (salle précise) dans tout ce document, plus un troisième point d'entrée (Optimisation) qui rejoue ces deux domaines à la suite — ce n'est pas un troisième domaine indépendant :

| # | Point d'entrée | Domaine / ce qui est résolu | Population des cours concernés | Conditions d'arrêt | Sémaphore/file | Mode exclusif |
|---|---|---|---|---|---|---|
| 1 | Heatmap (aide au placement, voir plus bas) | Aucune résolution — évaluation de score répétée sur le domaine `COURSE_PLACEMENT` | Cours sans parent (même domaine que `COURSE_PLACEMENT`) | N/A | Non (exempté) | Non |
| 2 | Bouton « Placement automatique » (remplace l'ancien « Générer ») | `COURSE_PLACEMENT` : créneau + semaine | Cours sans parent | 1ère solution faisable OU 5 min — le premier atteint | Oui | Oui |
| 2bis | Action « Placer automatiquement la sélection » (liste des cours, menu « Actions ») | `COURSE_PLACEMENT`, même assistant que la ligne 2 | Les cours sans parent de la sélection ; tous les autres sont gelés (voir ci-dessous) | Gel strict : 1ère solution faisable OU sans-amélioration (réglable, défaut 30 s) OU 5 min. Gel souple : sans-amélioration OU 5 min | Oui | Oui |
| 3 | Bouton « Attribuer les salles » | `CLASSROOM_ASSIGNMENT` : la salle précise, sur les besoins de groupe | Tous les cours (parent ou enfant, quiconque porte une exigence de groupe à quantité > 0) | Durée max (5 min) + sans-amélioration (10 s) | Oui | Oui |
| 4a | Wizard « Optimiser l'emploi du temps », étape 1/1 ou 1/2 | `COURSE_PLACEMENT` | Cours sans parent | Durée max paramétrable par l'utilisateur (≤ 12h, défaut 1h) OU sans-amélioration paramétrable (défaut 15 min) | Oui | Oui |
| 4b | Wizard « Optimiser l'emploi du temps », étape 2/2 (si la case « remettre les salles à l'état groupe » est cochée) | `CLASSROOM_ASSIGNMENT` | Tous les cours | Durée max + sans-amélioration paramétrables (repli sur les valeurs de la ligne 3 si non renseignées) | Oui | Oui |

Un seul solve actif par base à la fois, quel que soit son type (pas de résolution `COURSE_PLACEMENT` et `CLASSROOM_ASSIGNMENT` en parallèle sur la même base) — la Heatmap est la seule exemption : elle continue de tourner indépendamment de tout solve en cours. Entre les étapes 4a et 4b du wizard d'optimisation, la remise à l'état groupe des salles déjà attribuées (si la case est cochée) est une simple opération de données, pas une résolution — un arrêt demandé par l'utilisateur à cet instant précis est pris en compte explicitement avant de lancer l'étape 4b, pour ne jamais laisser des salles remises à l'état groupe sans être réattribuées.

**Placer une sélection de cours (ligne 2bis).** Depuis la liste des cours, l'utilisateur coche des cours puis choisit « Placer automatiquement la sélection » dans le menu « Actions ». Le même assistant que « Placement automatique » s'ouvre, avec le bandeau « Porte sur les N lignes sélectionnées » et un texte propre à ce cas. Règles :
- **seuls les cours sélectionnés peuvent bouger**, y compris ceux déjà placés : le calcul peut les déplacer pour faire de la place aux autres cours de la sélection (le critère de stabilité limite les déplacements inutiles) ;
- **un cours épinglé reste à sa place**, même sélectionné ; l'action n'est proposée que si la sélection contient au moins un cours non épinglé, et une sélection sans cours à déplacer est refusée avec un message ;
- **un cours enfant d'un cours composé compte pour son parent** : c'est le parent qui est placé, ses enfants le suivent ;
- **tous les autres cours sont gelés** : un cours placé garde son créneau et sa semaine, et le calcul en tient compte (ressources occupées, contraintes) ; un cours non placé hors sélection reste non placé et n'est pas compté comme « à placer », sans quoi aucune solution ne serait jamais jugée faisable ;
- **gel souple, sur demande** : le choix « Les autres cours… peuvent être déplacés si c'est nécessaire » (deux boutons radio depuis le 28 décembre 2026, « restent à leur place » par défaut ; c'était une case « Déplacer d'autres cours si c'est nécessaire pour placer la sélection ») permet au calcul de déplacer des cours placés non sélectionnés (jamais un cours épinglé), uniquement quand cela permet de placer un cours de plus — jamais pour améliorer les objectifs d'un emploi du temps. Le calcul se fait alors en deux passes : d'abord sans rien déplacer ; si toute la sélection est placée, rien d'autre n'a bougé ; sinon, une seconde passe fait de la place aux cours restants. Un cours non sélectionné ne sort jamais de l'emploi du temps : il est déplacé, au pire laissé à sa place. Sans cette case, un cours sélectionné qui ne trouve pas de créneau compatible avec les cours gelés reste non placé, alors qu'un placement complet l'aurait peut-être placé ;
- **arrêt « sans amélioration »**, réglable dans l'assistant (comme l'assistant d'optimisation, 30 s par défaut, entre 1 s et le plafond de 5 min) : une sélection qui ne peut pas être entièrement placée n'atteint jamais la « première solution faisable » et irait sinon jusqu'au plafond. En gel souple, c'est le seul arrêt avant le plafond : la première solution faisable peut encore comporter un déplacement inutile, que la suite du calcul corrige ;
- **bilan en fin de calcul** : un message indique combien de cours sélectionnés n'ont pas pu être placés (avec la piste : gel souple, ou placement complet) et, en gel souple, combien de cours non sélectionnés ont été déplacés ;
- une contrainte entre cours (`CourseToCourseConstraint`) ne s'applique qu'entre les cours présents dans le calcul : la sélection et les cours placés hors sélection ;

Usages visés : placer quelques cours ajoutés en cours d'année sans toucher au reste ; placer d'abord une ossature (alignements, options), la vérifier, l'épingler, puis lancer le reste ; replacer les cours d'une classe après les avoir retirés de la grille. Placer « les plus difficiles d'abord » en plusieurs vagues n'est en revanche **pas** une méthode recommandée avec ce moteur : une vague gelée contraint les suivantes sans pouvoir être remise en cause, là où une résolution unique arbitre entre tous les cours (voir `roadmap.md`, tri des cours par difficulté dans le moteur).

Le même périmètre existe par établissement (`school_id`, US2, multi-établissement) : un cours d'un autre établissement est gelé de la même façon.

**Où tourne le calcul : dans le navigateur par défaut.** Par défaut (`timetable_solver.execution_mode: client`), les résolutions 2 à 4b et la heatmap s'exécutent **dans le navigateur** de l'utilisateur, avec le moteur SolverForge compilé en WebAssembly : le serveur fournit le problème, puis enregistre le résultat. Conséquences pour l'utilisateur :
- la progression s'affiche et le calcul peut être arrêté comme en mode serveur ; la meilleure solution trouvée est enregistrée ;
- **fermer l'onglet interrompt le calcul, mais il peut reprendre** (décision du 29 décembre 2026, audit d'architecture SEP-1) :
  - pendant le calcul, fermer l'onglet, le rafraîchir ou changer d'adresse demande d'abord une confirmation. Le texte de cette boîte est celui du navigateur (« Quitter le site ? Les modifications pourraient ne pas être enregistrées ») : aucun navigateur ne permet d'y écrire « calcul en cours ». Elle n'est pas garantie partout (fermeture du navigateur entier, arrêt du système, téléphone). Changer d'écran dans Skolastix, lui, n'arrête pas le calcul et ne demande rien ;
  - le calcul est sauvegardé dans le navigateur au fil de l'eau (quand il progresse, au plus toutes les 30 s) : une reprise perd au plus 30 secondes de calcul ;
  - à la réouverture de Skolastix dans **le même navigateur**, même après l'avoir redémarré, un bandeau propose : « Votre calcul a été interrompu à 6 min 40 s (onglet fermé). Personne n'a modifié la grille depuis. [Reprendre le calcul] [Abandonner] ». **Reprendre** rouvre la fenêtre du calcul, qui repart de la sauvegarde avec le temps qui lui restait, puis enchaîne la suite (passe souple d'un placement, phase « salles » d'« Optimiser ») ; **Abandonner** rend la grille modifiable. Tant que la question est posée, la grille reste verrouillée pour les autres ;
  - la reprise est impossible si quelqu'un a modifié la grille ou lancé un calcul entre-temps (« Claire Martin a modifié la grille à 14 h 07 : le calcul ne peut pas reprendre », avec un bouton **Relancer** qui refait le même calcul depuis le début sur les données du jour), ou si une nouvelle version de Skolastix est arrivée (« rechargez la page, puis relancez le calcul ») ;
  - si le calcul tourne encore dans un autre onglet du même navigateur, rien n'est proposé : cet onglet affiche le bandeau « Votre calcul tourne dans un autre onglet » ;
  - sans sauvegarde (autre ordinateur, autre navigateur, données du site effacées), le calcul est perdu : la grille se libère au plus tard 3 minutes après la fermeture, dès que quelqu'un en a besoin ;
- **la mise en veille aussi** : pendant un calcul dans le navigateur, Skolastix empêche l'écran de
  s'éteindre (et donc l'ordinateur ou la tablette de se mettre en veille faute d'activité), et un
  bandeau rappelle de garder l'onglet ouvert et l'appareil allumé. Cette protection cesse tant que
  l'onglet n'est pas au premier plan, et n'empêche pas une mise en veille demandée (capot fermé,
  bouton de veille) ;
- **la base est verrouillée pendant le calcul, comme en mode serveur** (décision du 29 décembre 2026, audit d'architecture SEP-1) : la colonne « Mode exclusif » du tableau ci-dessus s'applique aussi. Le navigateur prend le verrou avant de lire les données ; personne ne peut les modifier avant l'enregistrement du résultat (refus « Une résolution automatique est en cours »). Un deuxième calcul est refusé tant que le premier tourne (« Un calcul lancé par … est déjà en cours sur cette base ») ;
- **un onglet resté sur une ancienne version** de Skolastix (mise à jour du serveur pendant la nuit, application installée) est refusé avant de calculer : un bandeau « Une nouvelle version de Skolastix est disponible » propose de recharger la page, et le calcul ne se lance qu'après. Le même bandeau apparaît dès que le serveur sert une autre version de l'interface ;
- **un onglet qui ne donne plus de nouvelles** (réseau coupé, onglet fermé, ordinateur en veille) garde le verrou tant que personne n'a besoin de la base. Au-delà de 3 minutes sans nouvelles, la première personne qui modifie quelque chose est prévenue (« Le calcul de A. Dupont ne donne plus de nouvelles depuis 4 min. Continuer annulera ce calcul ») et peut continuer : le calcul est alors abandonné, son auteur voit « Calcul interrompu » et rien de son résultat n'est enregistré. Un autre calcul lancé pendant ce temps reprend aussi la main. Fermer l'onglet prévient le serveur, quand le navigateur y parvient : la première personne qui a besoin de la base reprend alors la main sans attendre les 3 minutes (son auteur, lui, ne pourra plus reprendre le calcul). Si le réseau revient et que personne n'a rien modifié, le calcul continue normalement ; un résultat qui ne peut pas partir est renvoyé dès le retour du réseau ;
- le contenu du résultat envoyé par le navigateur n'est pas revérifié par le serveur (choix assumé).

Le mode serveur (`timetable_solver.execution_mode: server`) reste disponible, avec le tableau ci-dessus tel quel.

**Suivre un calcul, puis son bilan (décidé le 29 décembre 2026).** Pendant un calcul (lignes 2 à 4b), une fenêtre s'affiche au centre de l'écran, sur un voile gris foncé qui bloque l'application — **chez l'auteur du calcul seulement** (voir « Les autres pendant un calcul » ci-dessous). Elle parle en cours et en trous, jamais en score technique : le score « dur / moyen / souple » n'a pas de sens pour un utilisateur métier et n'y figure plus. Repères pris chez les concurrents : Skolengo (cours traités, sans solution, trous moyens par élève et par enseignant), EDT (cours placés, non placés, en échec ; critères suivis entre valeur de départ et valeur courante), Charlemagne (cours placés sur le total, durée). Maquettes : `specs/archive/overlay_calcul/`. La fenêtre montre :
- **le calcul et son étape** : « Placement automatique en cours… », « Attribution des salles en cours… », « Optimisation en cours… » avec ses deux étapes nommées (1. Emplois du temps, 2. Salles) quand elle en a deux ;
- **le périmètre** : le nombre de cours à placer et, s'il y en a, de cours figés qui restent à leur place (épinglés, ou hors de la sélection placée) ;
- **l'avancement** : une barre en trois parts — cours **placés**, **en conflit** (placés, mais en infraction à une règle stricte), **non placés**. Pour l'attribution des salles : cours avec salle, en conflit, sans salle. Ces nombres portent sur les cours que le calcul peut bouger, pas sur les cours figés ;
- **la qualité**, pour le placement des cours : trous hebdomadaires moyens **par élève** et **par enseignant**, avec la définition et les moyennes de l'écran « Qualité » du tableau de bord (moyenne par élève pondérée par le nombre d'élèves de chaque profil). L'optimisation ajoute les **cours placés sur un créneau à éviter** (préférence « à éviter » d'une ressource). En optimisation, chaque ligne a deux colonnes, **au départ** et **maintenant**, une amélioration en vert ; le placement n'affiche que la valeur actuelle, la valeur de départ — la plupart des cours non placés — n'ayant pas de sens ;
- **le temps** : temps écoulé, plafond (« au plus tard à 5 min »), rythme d'actualisation (toutes les 5 s pour un calcul dans le navigateur, qui avance par paquets de 5 s ; toutes les 3 s pour un calcul sur le serveur), ancienneté de la dernière amélioration et règle d'arrêt (« S'arrête dès que tous les cours sont placés sans conflit », « S'arrête après 1 min sans amélioration ») ;
- en file d'attente (calcul sur le serveur), seulement la position dans la file, comme avant ;
- un bouton **« Arrêter et garder le résultat »** : la meilleure solution trouvée est enregistrée, comme avant — le libellé le dit désormais.

**Bilan.** À la fin du calcul, la même fenêtre devient un bilan : « Placement terminé » (ou « Calcul arrêté » après un arrêt, « Calcul interrompu » quand un calcul fait dans le navigateur a perdu la main — rien n'est alors enregistré, et le bilan dit qui a repris la grille), sa durée, « le résultat est enregistré », la barre finale, les trous, un lien **« Voir les N cours non placés »** (liste des cours filtrée sur les cours non placés, s'il en reste) et un bouton « Fermer ». Le résultat est enregistré directement, sans étape de validation, comme chez les concurrents. Le bilan ne s'affiche que dans l'onglet qui suivait le calcul. Un placement de sélection garde en plus son message de fin (cours de la sélection non placés, cours déplacés en gel souple).

Avec le moteur Timefold (optionnel), les chiffres de cours et de trous ne sont pas calculés : la fenêtre n'affiche que le temps et le bouton d'arrêt.

**Les autres pendant un calcul (décidé le 29 décembre 2026, dans les deux modes).** La fenêtre, sa progression et le bouton « Arrêter » ne s'affichent que chez l'auteur du calcul : dans tous ses onglets pour un calcul sur le serveur, dans le seul onglet qui calcule pour un calcul dans le navigateur. Partout ailleurs — autres utilisateurs, autres onglets de l'auteur d'un calcul dans le navigateur —, un **bandeau** en haut de l'écran, sans voile : « Calcul en cours, lancé par A. Dupont à 14 h 02 : la grille est en lecture seule jusqu'à la fin. » On peut consulter, imprimer, exporter ; une modification est refusée. Le bandeau disparaît à la fin du calcul (vérifié toutes les 45 s), et les données affichées sont rechargées. Quand un calcul dans le navigateur ne donne plus de nouvelles, le bandeau le dit (« Le calcul de A. Dupont ne donne plus de nouvelles depuis 4 min »).

**Arrêt d'une résolution** : le bouton « Arrêter » interrompt la résolution et enregistre la meilleure solution trouvée. Il est **réservé à l'auteur du calcul**. Recours : un membre du groupe « Admin » de la base peut arrêter le calcul sur le serveur lancé par un autre (bouton « Arrêter le calcul de A. Dupont » du bandeau, après confirmation) ; la meilleure solution est enregistrée, et l'auteur est prévenu par la notification de fin de calcul, qui nomme celui qui l'a arrêté. Un calcul fait dans le navigateur ne s'arrête que depuis l'onglet qui calcule (ou en fermant cet onglet). Un arrêt ou un redémarrage du **serveur** pendant une résolution serveur fait de même, dans la limite d'un délai configurable (`timetable_solver.shutdown_timeout_seconds`, 60 s par défaut).

**Pourquoi un moteur de contraintes plutôt qu'un algorithme classique pour l'attribution des salles (`CLASSROOM_ASSIGNMENT`)**

Sans la notion de continuité (limiter les déplacements — réutiliser autant que possible la même salle pour un même professeur ou une même division à travers ses différentes séances), l'attribution des salles serait un **problème d'affectation biparti classique** par créneau : associer, pour chaque créneau, les besoins de salle aux salles libres du groupe, avec un coût = préférence + rang. Ce cas-là se résoudrait exactement et instantanément par un algorithme classique (matching biparti pondéré, type Hongrois), un par créneau, indépendamment des autres — optimal garanti, déterministe, trivial à expliquer à l'utilisateur.

**La continuité casse cette décomposition.** Elle couple les créneaux entre eux : minimiser le nombre de salles distinctes utilisées par un même professeur sur la semaine n'est plus un coût additif par affectation individuelle, c'est plus proche d'un problème de type facility-location imbriqué dans un assignment — un algorithme « classique » qui le prendrait en compte correctement (flot à coûts fixes, ILP dédié) n'a plus rien de simple à écrire ni à maintenir.

Le choix retenu est donc de rester dans le moteur de contraintes pour cette résolution (Timefold à l'origine, SolverForge aujourd'hui, qui en reprend le même modèle de contraintes), pour trois raisons concrètes :
1. C'est exactement le type de contrainte molle, transversale, pondérée que les Constraint Streams savent exprimer nativement (regroupement par professeur/division, pénalisation du nombre de salles distinctes) — un algorithme classique réinventerait une partie du même mécanisme, sans l'outillage déjà en place (scoring, tests, infrastructure de solve).
2. Le sous-problème reste petit : le créneau et la semaine sont déjà figés par `COURSE_PLACEMENT` avant d'entrer dans `CLASSROOM_ASSIGNMENT`.
3. Coût de maintenance : un seul paradigme à faire évoluer dans le temps plutôt que deux en parallèle — chaque futur critère reste une ligne de contrainte en plus, pas une reformulation potentielle d'un algorithme spécialisé.

Le déterminisme et l'explicabilité qu'un algorithme classique aurait apportés sur le cas simple ne sont pas sacrifiés pour autant : l'heuristique de construction reproduit un comportement glouton par ordre/priorité (première salle-feuille libre du groupe dans l'ordre) comme point de départ — la recherche locale n'intervenant qu'ensuite, brièvement, pour améliorer la continuité.

**Affectation automatique des besoins aux professeurs — pourquoi un algorithme classique, pas le moteur de contraintes**

Contrairement au placement horaire (`COURSE_PLACEMENT`/`CLASSROOM_ASSIGNMENT` ci-dessus), l'affectation d'un professeur à un `Service` non verrouillé n'est pas un problème de planification temporelle mais un **problème de transport / affectation généralisée sous capacité** : des besoins pondérés (`Service` × volume horaire, typés par discipline) à faire correspondre à des professeurs à capacité bornée (apport déclaré par discipline, puis HSA), avec un coût par correspondance (priorité de niveau, compatibilité horaire) et des exclusions dures (qualification, incompatibilités entre professeurs). Même sans aucun couplage, ce n'est déjà pas un matching biparti pur comme pour les salles par créneau : la capacité d'un professeur se consomme à travers plusieurs besoins simultanément — le baseline est donc déjà un problème de transport, classique, exactement soluble par un flot à coût minimal.

**Exigence produit qui a déterminé l'algorithme** : l'établissement doit minimiser globalement le volume d'HSA généré — si un besoin peut être couvert sans en demander à personne, il doit l'être. Un glouton qui traiterait les besoins un par un dans l'ordre de priorité ne le garantit pas (un premier besoin peut accaparer le seul professeur disponible en capacité normale et forcer un besoin suivant, de la même discipline, à déborder inutilement en HSA). Un flot à coût minimal à deux paliers de capacité par professeur (capacité normale à coût quasi nul, capacité HSA à coût volontairement écrasant) garantit cette minimisation **par construction** : il sature nécessairement tout le palier normal disponible avant de faire passer la moindre unité par le palier HSA, quel que soit l'ordre de traitement des besoins.

Les incompatibilités entre professeurs (portée : jamais dans la même équipe pédagogique, voir 3.) sont le seul couplage non représentable proprement dans ce flot — traitées par une passe de réparation après résolution (interdire l'arête du professeur en conflit et relancer une résolution complète ; si le conflit persiste, tenter l'inverse ; seulement si les deux tentatives échouent, il est surfacé comme avertissement à l'utilisateur, une certitude garantie par l'optimalité du flot et non une estimation).

Contrairement à l'attribution des salles, ce sous-problème n'a pas de sous-problème captif dans une résolution déjà en cours : il a lieu **en amont de toute la chronologie de résolution** (phase pré-rentrée, avant que `Course`/`Timeslot` existent). Introduire le moteur de contraintes ici serait donc un second solveur autonome à maintenir (nouvelle entité de planification, nouvelle configuration de score, nouvelle orchestration), pas une ligne de contrainte en plus dans le pipeline existant. Voir `architecture.md` §20 pour l'implémentation (graphe de flot, paliers de capacité, passe de réparation) et `specs/archive/teacher-assignment-proposal.md` pour l'historique complet de la conception.

Ce module ne vérifie pas la faisabilité agrégée multi-professeurs d'une même classe (ex. trois matières confiées chacune à un professeur disponible un seul jour, pour une classe fermée ce jour-là) — cette vérification reste le rôle de `COURSE_PLACEMENT`, en aval, qui dispose déjà de toutes les contraintes réelles.

**Groupes de spécialité (réforme du lycée) — pourquoi aucun alignement précalculé n'est nécessaire**

Les groupes de spécialité se font en deux temps (4octies) : « Créer les groupes » crée en février – mars, avant les classes, les **Group** vides et un **Service** par groupe ; puis, une fois les élèves affectés à leurs classes, l'assistant « Pré-rentrée › 2. Élèves › ▶ Répartir les élèves dans les groupes » (`wizards/specialty_group_generation.py`, 2026-12-30) répartit, niveau par niveau, les élèves de chaque spécialité (vœux **StudentSpecialtyChoice**, 6quater) dans ces groupes, sans dépasser leur effectif prévu, en gardant autant que possible ensemble les élèves d'une même classe, et compose chaque groupe de ses **ClassPart** (une par classe, dans la **Partition** de la spécialité de chaque classe). Il ne crée ni groupe ni service. Élèves sans classe, spécialités sans groupe et élèves sans place (effectifs prévus atteints) sont signalés à l'aperçu ; une option, cochée par défaut, supprime les parties de classe restées vides ; relancer remplace la répartition précédente de la spécialité (les inscriptions ouvertes de ses parties sont supprimées, pas closes : en pré-rentrée, la répartition n'a pas d'historique). Jusqu'au 2026-12-30, cet assistant (« Générer les groupes de spécialité ») créait tout d'un coup ; il écrivait d'ailleurs les élèves par un lien en lecture seule (`ClassPart.students`), si bien qu'aucun n'entrait réellement dans les parties — les inscriptions passent par `StudentClassPartLink`. Contrairement à ce que suggère l'usage du mot « barrette » chez les éditeurs concurrents, aucun **Alignment** (§4septies) n'est construit par ces assistants : la non-collision entre les spécialités d'un même élève est entièrement garantie par le mécanisme générique déjà en place (`ClassPartLink` auto-généré entre partitions d'une même division, contrainte solveur `group_link_conflict`) — un alignement précalculé resterait un raffinement optionnel (compacité des grilles élèves), pas une condition de correction. Voir `architecture.md` §21 pour le détail complet (comparatif des trois éditeurs étudiés, modèle de données, algorithme).

### Modes de déploiement

- **Serveur** (cas général) : une instance sert un ou plusieurs établissements (une base par établissement), derrière un reverse proxy HTTPS, avec SQLite ou PostgreSQL. Voir `user_doc/superadmin_doc.md`.
- **Poste Windows autonome** : installation sur un seul poste, sans droits administrateur ni serveur, servie uniquement en local (`127.0.0.1`). Périmètre volontairement restreint : SQLite et moteur SolverForge uniquement (ni PostgreSQL, ni Timefold). Mise à jour automatique sur accord de l'utilisateur ; démarrage à l'ouverture de session optionnel, désactivé par défaut. Voir `desktop/README.md`.
- **Instance de démonstration publique** : une instance serveur ordinaire, ouverte à tous, avec un compte public partagé. Voir ci-dessous.

### Instance de démonstration publique

Une instance de démonstration fait essayer le produit sans inscription : tout visiteur se connecte
avec un même compte public, qui n'est pas administrateur. Elle se distingue d'une instance ordinaire
par un seul réglage, `demo_instance: true` dans `instance.yaml`. Le code propre à la démo est réduit
au minimum : le reste passe par des mécanismes qui servent aussi ailleurs (droits, sauvegarde,
réglages existants).

**Ce que déclenche le réglage :**
- **Bandeau** sur toutes les pages, page de connexion comprise, non masquable et traduit :
  « Instance de démonstration publique. N'intégrer aucune donnée personnelle réelle ! Cette base est
  réinitialisée régulièrement. » ;
- **mots de passe** : ni changement ni réinitialisation, pour aucun compte de la base. Sans cela, le
  premier visiteur qui changerait le mot de passe du compte partagé fermerait la démo aux autres.
  Les liens correspondants disparaissent de l'interface ;
- **aucun envoi d'email**, quelle que soit la configuration SMTP : personne ne peut faire envoyer de
  message à une adresse de son choix ;
- **calcul automatique dans le navigateur uniquement** : le serveur refuse de démarrer si le calcul
  est réglé côté serveur. Chaque visiteur calcule avec sa propre machine ;
- **pages non indexées** par les moteurs de recherche.

**Ce qui ne demande pas de code propre à la démo :**
- **compte public** : membre du groupe « Gestionnaire » (voir « Key Entities ») : il peut tout
  essayer sur les données, mais ne voit ni les comptes ni les droits, et ne modifie pas les
  paramètres système. Les écrans qui écrivent des paramètres (réglages de la grille horaire, par
  exemple) lui refusent donc l'enregistrement ;
- **réinitialisation** : chaque nuit, la base est remplacée par une sauvegarde modèle, construite à
  partir du jeu de démonstration ;
- **assistant** : conservé, avec la clé du fournisseur saisie dans les paramètres de la base, que le
  compte public ne peut ni lire ni modifier, et le quota quotidien par compte existant ;
- **impression et envoi de fichiers** : plafonnés par les réglages existants d'`instance.yaml`.

**Limites acceptées du compte partagé** : les visiteurs simultanés travaillent sur les mêmes
données ; ce qu'un visiteur saisit est vu par les suivants jusqu'à la réinitialisation ; la langue
choisie est commune à tous ; un visiteur peut épuiser pour la journée le quota de l'assistant.

Mise en ligne : `user_doc/superadmin_doc.md` §12. Mécanismes : architecture.md §27.I.

### Key Entities

- **Groupes « Export de données » et « Import de données »** (socle, `core/security.json`) : droits
  fonctionnels d'exporter et d'importer, en plus des droits sur chaque modèle. Groupes système (ni
  renommables ni supprimables), impliqués par les groupes Admin et Gestionnaire.
- **Groupe « Gestionnaire »** (socle) : tous les droits métier, sans l'administration. Il ne voit ni
  les comptes, ni les groupes, ni les droits, ni les jetons de réinitialisation, et lit les
  paramètres système sans pouvoir les modifier. C'est le profil de la personne qui construit
  l'emploi du temps sans gérer les comptes, et celui du compte public d'une instance de
  démonstration. Il peut corriger le nom d'une personne rattachée à un compte (le compte suit), mais
  pas supprimer cette personne, puisque la suppression emporte le compte. Groupe système, comme
  Admin et Consultation.
- **ExportTemplate (modèle d'export)** (socle) : nom, liste concernée (`resource`), colonnes (chemins,
  liste JSON), export compatible import, partagé ou non, propriétaire (posé par le serveur, jamais
  réassigné). Unique par (propriétaire, liste, nom).
- **DataImportMapping (correspondance d'import mémorisée)** (socle) : liste concernée, empreinte de
  l'en-tête du fichier, correspondance (liste JSON d'un chemin de champ ou vide par colonne). Unique
  par (liste, empreinte). Écrite par l'assistant d'import, jamais saisie.
- **Identifiant externe (`external_id`)** : colonne commune à tous les objets, comme les champs
  d'audit. Texte de la forme `préfixe.nom`, unique dans la table, attribué dès la création
  (`__auto__.<table>_<12 caractères aléatoires>` : un même identifiant ne désigne jamais deux
  enregistrements de deux bases différentes), ou fixé par un import (`logiciel_x.prof_1234`). Un seul
  identifiant par enregistrement. Le préfixe `__auto__` est réservé à l'application. Lisible par
  l'API, jamais modifiable par elle, masqué d'office dans les écrans.

- **Course (Cours)** : Un cours porte des attributs propres définis en amont de son placement : une durée (exprimée en nombre de créneaux élémentaires ou minutes), un libellé (généré dynamiquement à partir des ressources rattachées), un mémo (texte libre), une liste de ressources rattachables (voir ci-dessous) et une planification sur la grille horaire via des séances rattachées (0 ou 1 créneau de départ, avec extension contiguë sur la durée du cours).
  *   **Cours Simple** : Un cours qui n'est pas décomposé en cours simples enfants. Il est affiché comme un seul bloc sur la grille horaire.
  *   **Cours Composé** : Un cours dont le détail des ressources est subdivisé en plusieurs **cours simples enfants** pour l'affichage. Ces cours simples enfants peuvent être organisées en parallèle (alignements, ex : barrettes de langues, groupes de spécialités) ou en succession temporelle contrainte.
  **Le solveur automatique travaille toujours au niveau du cours de premier niveau (CoursSimple ou CoursComposé). Il place et déplace ces cours de premier niveau sur la grille horaire.**
  La cinémaique de définition des cours simples enfants est souple et permet :
  *   **Cinématique top-down** : Définir les ressources au niveau du cours → le marquer comme composé → créer ses cours simples enfants dans un second temps.
  *   **Cinématique bottom-up** : Créer des cours simples indépendants non placés → les regrouper en cours composé. **Contrainte** : un cours simple déjà placé sur un créneau ne peut pas être intégré dans un cours composé ; il doit d'abord être dépositionné.
  *   **Regrouper et dissocier depuis la liste des cours** (actions groupées du menu « Actions », 2026-12-30) :
      *   **Regrouper en un cours composé** (`Course.group_courses_bulk`) : au moins 2 cours sélectionnés, tous de premier niveau (ni enfant, ni déjà composé), non placés, munis d'une matière et du même établissement — sinon refus sans rien créer. Un nouveau cours parent les reçoit comme enfants : durée = la plus longue des enfants, ressources = l'union des leurs (besoins de salle : quantité maximale par salle), matière = celle des enfants s'ils la partagent, sinon aucune (pôle de plusieurs matières).
      *   **Dissocier les cours composés** (`Course.ungroup_courses_bulk`) : chaque cours composé sélectionné rend ses enfants indépendants (ils redeviennent des cours simples avec leurs ressources) puis est supprimé. Les cours simples de la sélection sont ignorés. Un cours composé **placé** se dissocie aussi (D5, 2026-12-31) : chaque séance garde son créneau et sa semaine (retirée de la grille, le cours supprimé, puis replacée avec le contrôle de conflit habituel ; un conflit refuse tout).
  *   **Assistant « Décomposer le cours »** (menu « Actions » de la fiche ; décisions de `proposition_decomposition_cours.md`, 2026-12-31) — sur un cours placé ou non (D5) : sur un cours placé, chaque séance prend à l'enregistrement le créneau du cours, avancé de son décalage (« Commence après »), à sa propre semaine ; une séance qui sortirait du cours, ou un conflit (le cours s'élargit sur une semaine occupée), est refusé et rien n'est enregistré ; l'aperçu montre le créneau de chaque séance (« Créneau », « mar. 10 h – 11 h ») :
      *   **Étape 1, « Séances et organisation »** : une ligne par séance (professeurs, matière, public — groupes, parties de classe ou classes, un seul type par ligne —, salles), puis l'« Organisation dans le temps ». Les lignes proposées à l'ouverture : la dernière répartition validée dans l'assistant ; sinon, si le cours a déjà des enfants (regroupés par « Regrouper », jeu de démonstration), **une ligne par enfant** — le groupe d'un enfant l'emporte sur ses parties de classe, qui en découlent — et l'organisation « Côte à côte » si tous couvrent le cours entier à sa semaine, « Les unes en dessous des autres » s'ils se suivent sans se chevaucher et remplissent le cours ; sinon une ligne par professeur, ciblant les classes du cours, ou, pour un cours **sans classe** (barrette de groupes), le groupe (à défaut la partie de classe) du cours dont la matière est celle du professeur. Les listes Professeurs, Groupes, Parties de classe et Classes ne proposent **que les ressources du cours** (D1) ; les salles restent libres (la plupart des cours n'en déclarent aucune).
      *   **Mode simplifié** (D2, par défaut) : sous les lignes, « Comment ces séances se placent-elles ? », trois cases — « Côte à côte » (en même temps, mode 1 d'EDT), « Les unes en dessous des autres » (avec « Côte à côte » : l'échange à mi-cours, mode 3 ; seule, la **succession**, mode 10 : une séance par ligne, à la suite les unes des autres, la durée du cours partagée en heures de grille — D3, ouverte le 1er janvier avec l'étape 1 du calcul par séance ; un bandeau prévient que chaque ressource reste réservée sur tout le bloc et que ces heures comptent comme des trous), « Une semaine sur deux » (modes 2 et 4) — pré-cochées d'après la dernière organisation. Une **mini-grille** montre le résultat, recalculé au serveur à chaque changement (sans rien enregistrer), une colonne par professeur, et un **bilan** de ce qui sera créé à la validation. Les publics manquants sont proposés « à créer » (D10) : une partie de classe par matière (« Partie de classe à créer : 1G1 / PC »), deux moitiés de classe (dédoublement alphabétique) si deux séances d'une seule classe ont la même matière, un groupe par séance sur plusieurs classes ; une partition qui existe déjà est réutilisée. Rien n'est créé avant « Valider ». Le **mode complet** (les 9 modes) est un groupe replié, ouvert d'office pour une organisation 5 à 9 ou au-delà de 4 séances.
      *   **Organisation dans le temps** (mode complet) : boutons radio en cartes, chacune avec un pictogramme et une phrase, calculées d'après les lignes saisies (une ligne compte si elle a un professeur et un public) : « Côte à côte » (mode 1 d'EDT), « Côte à côte, par quinzaine » (2), « Échange à mi-cours » (3, si la durée se coupe en deux créneaux entiers), « Échange à mi-cours, une semaine sur deux » (4), « Échange de classes chaque quinzaine » (5), « Trois groupes pour deux classes » (6), « Un groupe par période » (7), « Échange de groupes à chaque période » (8), « Un professeur par période » (9), « Les unes en dessous des autres » (10, la succession, absente d'EDT : au moins deux lignes et une heure de grille par séance). Tant qu'aucune ligne n'a de professeur et de public, le champ dit quoi faire au lieu d'une liste vide.
      *   **Étape 2, « Aperçu des séances »** : la mini-grille des séances générées, **au glisser-déposer** : glisser une séance la décale (au pas de la grille, sans sortir du cours), tirer son bord bas change sa durée, la poser sur la moitié gauche ou droite de sa colonne la met en semaine A ou B (au milieu : hebdomadaire), la poser sur une autre séance les échange ; au clavier, flèches haut et bas (Maj : durée), A, B ou H (semaine). Un clic sur une séance ouvre sa **Fiche T**, modifiable, et, dessous, la **barre des périodes** de la séance (un segment par période du type de période du cours, largeur selon ses dates, un clic l'allume ou l'éteint ; aucune allumée : toute l'année — D4, dans l'assistant seulement) ; à côté, la Fiche T **du cours**, en lecture seule, où les ressources portées par aucune séance sont surlignées et se glissent sur une séance. Tout reste un brouillon jusqu'à « Valider » ; le tableau des séances reste disponible, replié.
      *   **Cours à décomposer mis en évidence** (D6) : statut « Décomposition » en pastille dans la liste des cours (« Partiel » orange, « Décomposé » vert, « Non décomposé » rouge), ligne en rouge tant qu'il n'est pas entièrement décomposé ; dans la fiche, un bandeau qui en dit les conséquences et le bouton « Décomposer le cours » sorti du menu « Actions » ; sur la grille, une pastille « à décomposer » sur la carte (infobulle : les ressources portées par aucune séance) et un bouton « Décomposer… » dans la Fiche T ; au tableau de bord, l'anomalie « Cours composés non entièrement ventilés » ouvre directement l'assistant quand elle ne vise qu'un cours. Les cours simples « Non décomposé » (D7) sont signalés de même : pastille rouge, ligne rouge, filtre « Décomposition incomplète », bandeau propre (« Décomposez-le, ou cochez « Co-enseignement » si les professeurs enseignent ensemble »), bouton « Décomposer le cours », pastille rouge sur la carte et « Décomposer… » dans la Fiche T, point à traiter « Cours à plusieurs professeurs à décomposer » (avertissement) au tableau de bord.
  *   **Ajout post-placement** : Il est possible d'ajouter des ressources à un cours composé déjà positionné. La ventilation de ces ressources dans les cours simples enfants pourra être complété ultérieurement.
- **Ressources de base rattachables à une séance (Relations N-à-N / Many-to-Many)** :
  *   **Subjects (Matières)** : La ou les matières enseignées lors de la séance (ex : Mathématiques, Physique-Chimie).
  *   **Teachers (Professeurs)** : Le ou les enseignants encadrant la séance (supportant le co-enseignement).
  *   **Divisions (Classes)** : La ou les classes d'élèves entières associées (regroupements de classes).
  *   **ClassParts (Parties de classe)** : Une ou plusieurs sous-parties de classes (ex : Demi-classe de 3ème A - Groupe 1).
  *   **Groups (Groupes)** : Un ou plusieurs regroupements d'élèves (ex : Groupe d'Allemand LV2, Spécialité Physique).
  *   **Sites** : Le ou les sites physiques ou campus géographiques associés à la séance.
  *   **Materials (Matériels / Équipements)** : Le ou les matériels mobiles ou fixes réservables (ex : Valise d'iPad, Projecteur 3D).
  *   **Classroom requirements (Exigences de salle)** : Les besoins de salle du cours, chacun ciblant soit une salle précise (ex : Salle 102), soit un groupe de salles interchangeables (ex : Labo SVT) assorti d'une quantité — voir **CourseClassroomRequirement** (section 10bis). L'attribution d'une salle précise à partir d'un besoin de groupe est résolue par une résolution automatique dédiée, distincte du placement horaire (voir « Domaines de résolution du solveur » ci-dessous).
- **ResourcePreference** : Association polymorphique entre n'importe quel type de ressource listé ci-dessus, un créneau (Timeslot) et un niveau de préférence (Disponible [Blanc], Souhait d'absence [Orange], Indisponible [Rouge], Souhait de présence [Vert]), qualifiée par un type de semaine (Semaine A/B/Toutes) et associée à des périodes d'application.
- **Period (Période)** : Découpage temporel séquentiel de l'année scolaire (trimestres, semestres, etc.).
- **PeriodType (Type de Période)** : Catégorie ou modèle de découpage temporel de l'année scolaire (Trimestre, Semestre, etc.).
- **AlternationCalendar (Calendrier d'Alternance)** : Modélisation du rythme cyclique des semaines (Semaine A / Semaine B / Toutes) pour chaque établissement scolaire.
- **ResourceConstraint (Contrainte de Ressource)** : Définition globale pour toute l'année des contraintes réglementaires, pédagogiques ou géographiques rattachées à une ressource unique (matière, enseignant, classe, etc.). Les caractéristiques de ces contraintes s'adaptent dynamiquement selon le type de ressource.

## Spécification Détaillée des Objets et de leurs Attributs

Voici la définition formelle de chaque objet et de sa structure de données :

> [!IMPORTANT]
> **Convention transverse : toute colonne nommée `code` est déclarée `unique=True` et
> `nullable=False`**, dans tous les modèles qui en portent une — sans exception, quel que soit le
> périmètre auquel l'objet appartient. Un `code` n'est jamais un libellé local : c'est un
> identifiant, et il doit pouvoir désigner l'objet partout — impressions, imports, exports
> STS-web, URL profondes.
>
> **Un code n'est jamais suffixé ni réécrit pour contourner une collision.** Aucun mécanisme de
> génération « code libre le plus proche » n'existe dans le projet : ce serait détruire la
> propriété même qui fait d'un code une clé. Une collision est une donnée en conflit, pas un
> incident à absorber — elle est refusée par la contrainte, ou signalée à l'utilisateur.
>
> Un code **auto-généré** est donc construit pour être unique **par construction**, en reprenant
> ce sur quoi porte la recherche de l'objet. La partition de la classe `6A` couvrant les matières
> MATHS et SVT se code `6A-SCI-MATHS+SVT` : code de division (déjà unique), libellé, puis ce qui
> distingue la partition de ses sœurs de la même division (voir `partition_code`).

### 0. School (Établissement)
Représente une entité administrative scolaire autonome (un collège, un lycée général, un lycée professionnel) coexistant au sein de la même base de données (concept de **Cité Scolaire**). Cela permet aux établissements de partager les ressources communes (professeurs partagés, salles communes, même campus) tout en conservant une gestion budgétaire, des imports/exports STSWEB et des structures de classes strictement séparés.
*   `id` : Clé primaire (Entier)
*   `uai` : Code national unique de l'établissement (anciennement RNE) (Chaîne de 8 caractères, ex: "0751234A")
*   `name` : Nom officiel de l'établissement (Chaîne, ex: "Lycée Molière")
*   `type` : Type d'établissement (Enum : `COLLEGE`, `LYCEE`, `LYCEE_PRO`, `AUTRE`)
*   `city` : Ville (Chaîne)
*   `postal_code` : Code postal (Chaîne)
*   `student_start_date` : Date de rentrée des élèves (Date, e.g. "2026-09-02")
*   `student_end_date` : Date de sortie des élèves (Date, e.g. "2027-07-04")
*   `max_pedagogic_weight_per_day` : Limite du poids pédagogique cumulé autorisé par jour (Flottant, optionnel)
*   `max_pedagogic_weight_per_morning` : Limite du poids pédagogique cumulé autorisé par matinée (Flottant, optionnel)
*   `max_pedagogic_weight_per_afternoon` : Limite du poids pédagogique cumulé autorisé par après-midi (Flottant, optionnel)

> [!NOTE]
> **Gestion globale de la granularité et combinatoire :**
> La durée standard d'un créneau élémentaire (`STANDARD_TIMESLOT_DURATION`) est un paramètre global commun à toute la base de données, configuré au niveau de l'application (entier compris entre 5 et 60 minutes, diviseur de 60, par défaut `30`).
> Une base neuve démarre **sans aucun `Timeslot`** (voir §0bis ci-dessous) : contrairement à l'ancienne version de ce paramétrage (grille initialisée d'office au pas le plus fin), la grille est désormais paramétrée explicitement via le wizard « Grille horaire », qui génère les `Timeslot` réellement nécessaires (jours ouverts × pas horaire courant) plutôt qu'une combinatoire fixe au quart d'heure.

### 0bis. Grille horaire (`SystemSetting`, `GridDaySettings`, `Timeslot`)
Paramétrage de la grille horaire de l'établissement — premier jour de la semaine, pas horaire, heures d'ouverture par jour, récréations, horaires affichés au public —, saisi via le wizard **« Grille horaire »** (menu Paramètres, `WizardGridSettings`, 6 étapes : premier jour + pas horaire → heures d'ouverture par jour → récréations → aperçu des horaires publics → confirmation chiffrée → résultat). Rien n'est écrit en base avant la confirmation de l'avant-dernière étape : les étapes 1 à 4 ne font que calculer des aperçus en mémoire. L'étape « heures d'ouverture » valide néanmoins les heures saisies dès sa propre soumission (`rpc_validate_day_rows`, mêmes règles que `GridDaySettings`, sur une instance jamais persistée) — l'erreur (ex: fermeture antérieure à l'ouverture) apparaît donc à l'étape où l'utilisateur peut la corriger, pas seulement à la toute dernière étape de confirmation.

**Nouveaux `SystemSetting`** (voir `architecture.md` §15.F pour le mécanisme des champs calculés-stockés, non applicable ici — ce sont de simples réglages globaux) :
*   `FIRST_DAY_OF_THE_WEEK` : premier jour de la semaine affiché sur la grille (Entier 1-7, 1=lundi, repli sur `1` tant que non saisi). Pilote uniquement l'ORDRE d'affichage des colonnes jour (écran et rapports imprimés) — aucun impact sur les données elles-mêmes.
*   `HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT` / `HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT` : heure de début (minutes depuis minuit) des deux récréations, optionnelles (absentes = pas de récréation), multiples du pas horaire courant, comprises entre l'heure d'ouverture la plus matinale et l'heure de fermeture la plus tardive de `GridDaySettings`, la récréation du matin devant strictement précéder celle de l'après-midi quand les deux sont définies. Marquage visuel par défaut (ligne grise en surimpression sur la grille) — depuis **BR-004** ci-dessous, également consommé par le solveur et par la validation de placement manuel pour tout cours ayant activé `Course.forbid_break_overlap`, sinon sans effet sur le placement. L'ACTIVATION de l'affichage (ligne grise) n'est pas un réglage système : voir `BaseGrid.vue::displayBreaks` ci-dessous, un simple paramètre du composant graphique, indépendant de l'effet sur le solveur.
*   `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` : JSON `{"<numéro_séquence>": [<début_minutes>, <fin_minutes>], ...}` — les horaires à afficher (écran/impression) pour chaque numéro de séquence intra-journée, éventuellement différents de l'heure réelle du créneau (ex: un créneau réel à 8h05 affiché "8h00"). Une séquence absente de ce réglage retombe sur son heure réelle. **Lecture seule** dans la vue générique « Paramètres système » (`readOnlyExpr`) : ce JSON n'est écrit que par l'étape de confirmation du wizard « Grille horaire » (`rpc_apply`), jamais à la main.

**`GridDaySettings`** — une ligne par jour de la semaine (7 lignes fixes, seedées par `init_db.py`, aucune création/suppression possible via l'ORM ni l'IHM) :
*   `day_of_week` : jour de la semaine (Entier 1-7, 1=lundi, unique, lecture seule)
*   `hour_day_start_minutes_after_midnight` : heure d'ouverture (Entier, minutes depuis minuit, optionnel — `null` = jour fermé, ex: dimanche)
*   `hour_day_end_minutes_after_midnight` : heure de fermeture (Entier, minutes depuis minuit ; obligatoire dès que l'heure d'ouverture est renseignée, interdite sinon ; postérieure à l'heure d'ouverture, multiple du pas horaire, ≤ 23h59)
*   `display_name` : jour en toutes lettres (calculé, ex: "Lundi")

Défauts seedés : lundi-vendredi 8h-18h, samedi 8h-12h (fermé l'après-midi), dimanche entièrement fermé.

**Affichage des récréations sur la grille** : `BaseGrid.vue` accepte une prop `displayBreaks` (Booléen, défaut `true`) qui active/désactive le rendu des lignes de récréation — ce n'est pas une donnée métier (pas de `SystemSetting` dédié), seulement un paramètre du composant graphique.

**Réconciliation des `Timeslot` (`Timeslot.update_timeslot_on_weekgrid_change(db, day_of_week)`)** : appelée automatiquement à chaque modification d'une ligne `GridDaySettings` (heure d'ouverture/fermeture) — et par le wizard pour les 7 jours quand seul le pas horaire change. **Différentielle**, pas un « tout supprimer / tout recréer » : un créneau dont la minute reste dans la nouvelle amplitude (et multiple du pas courant) garde son `id` inchangé, donc les `Course.timeslot_id` qui le référencent restent posés — seuls les créneaux qui disparaissent réellement (hors nouvelle amplitude, ou non multiples du nouveau pas) dépositionnent les cours qui les occupaient avant d'être supprimés. Élargir une amplitude, ou réduire le pas horaire vers un sous-multiple du précédent, ne dépositionne donc aucun cours. Les services de demi-pension (§0ter), qui ne référencent pas de créneau, ne sont pas touchés par la réconciliation : l'assistant les contrôle à part (voir §0ter, « Modification de la grille horaire »).

**Nouveaux champs calculés de `Timeslot`** (non stockés, calculés à la demande) :
*   `intraday_sequence_number` : numéro de séquence dans la journée — `(minutes_from_midnight - <plus petite heure d'ouverture parmi tous les GridDaySettings>) / STANDARD_TIMESLOT_DURATION + 1`. Calculé sur l'heure d'ouverture la plus matinale TOUS JOURS confondus : le premier créneau d'un jour n'ouvrant que l'après-midi n'a donc pas la séquence 1.
*   `public_display_start_minutes_after_midnight` / `public_display_end_minutes_after_midnight` : horaires à afficher pour ce créneau, lus dans `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` via `intraday_sequence_number` ; repli sur l'heure réelle du créneau si la séquence est absente de ce réglage.

**Auto-lancement** : si aucun `Timeslot` n'existe et que l'utilisateur a le droit d'écriture sur `wizard_grid_settings`, le wizard s'ouvre automatiquement à la connexion.

### 0ter. HalfBoardService (Service de demi-pension)
Un créneau de repas de l'établissement, pendant lequel les élèves et les enseignants concernés peuvent déjeuner (voir **BR-006**). Saisi dans l'écran **Paramètres > Demi-pension**, une liste de services. Aucun service = demi-pension non gérée par le logiciel.
*   `id` : Clé primaire (Entier)
*   `name` : Libellé (Chaîne, ex: "1er service")
*   `start_minutes_after_midnight` : heure de début du service (Entier, minutes depuis minuit, multiple du pas horaire courant).
*   `duration_minutes` : durée du service (Entier, minutes, strictement positive, multiple du pas horaire courant). Même représentation que les cours (`Course.duration_minutes`), que les moteurs manipulent déjà sous la forme (début, durée). Le service doit tenir dans les heures d'ouverture de chacun de ses jours (`GridDaySettings`).

    Le service ne référence **pas** un créneau (`Timeslot`) : un créneau est un couple (jour, heure), alors qu'un service est ouvert plusieurs jours. Il ne dépend donc pas de la réconciliation des créneaux (§0bis), mais l'assistant « Grille horaire » le contrôle (voir ci-dessous).
*   Deux services peuvent se chevaucher : une suite de services décalés (11h30–12h30, 12h00–13h00, 12h30–13h30) laisse au logiciel une heure de repas glissante.
*   `days_of_week` : jours où le service est ouvert (liste d'entiers 1-7, 1=lundi, au moins un jour). Un jour sans aucun service n'est pas soumis à la règle (ex: le mercredi d'un collège sans repas ce jour-là).
*   `for_divisions` : le service accueille les classes (Booléen, par défaut `True`)
*   `for_teachers` : le service accueille les enseignants (Booléen, par défaut `True`). Au moins l'un des deux est coché. Un établissement qui ne veut gérer que la pause des enseignants ne coche que celui-ci sur tous ses services, et inversement.
*   `capacity` : nombre maximal d'élèves accueillis par ce service (Entier, optionnel, vide = pas de limite). Compte des élèves, jamais les enseignants : l'effectif prévisionnel des classes en mode « par classe », les demi-pensionnaires et internes qui déjeunent ce jour-là en mode « par élèves » (BR-006, règle 2). C'est une donnée physique (les places du réfectoire, ou ce que la cuisine sert en un service) : pour une fréquentation égale entre les services, on active l'équilibrage (paramètre ci-dessous) plutôt que de serrer les capacités.

**Paramètres système de la demi-pension** (`SystemSetting`, **Paramètres > Réglages**, rubrique « Demi-pension et sites », déclarés par le module timetable_base) : communs à toute la base, comme les services, qui n'appartiennent à aucun établissement.
*   `HALF_BOARD_EVALUATION_MODE` — « Mode d'évaluation des classes » : liste déroulante `auto` / `division` / `students` (« Automatique », « Par classe », « Par élèves »), par défaut `auto`. En position « Automatique », chaque établissement est évalué selon ses propres élèves ; une position forcée vaut pour tous. Voir **BR-006**, « Choix du mode ». **Commun avec BR-007** (sites distants), qui pose la même question pour les trajets des classes : renommé « Mode d'évaluation des classes » (`CLASS_EVALUATION_MODE`) au lot 1 de BR-007, par la migration 1.9.0 de timetable_base qui conserve la valeur.
*   `HALF_BOARD_BALANCE` — « Équilibrer automatiquement les services » : case à cocher (`true` / `false`), par défaut `true`. Voir **BR-006**, « Équilibrage des services ».

Une base neuve reçoit ces deux valeurs à l'installation ; une lecture sans valeur enregistrée retombe sur les mêmes. Jusqu'à la version 1.8.0 de timetable_base, le mode était un champ de l'établissement (`School.half_board_evaluation_mode`) : la mise à niveau le recopie s'il était le même pour tous les établissements (« Automatique » sinon), active l'équilibrage et supprime la colonne.

**Affichage sur la grille** : les services apparaissent en surimpression légère sur la grille — un liseré à gauche des cellules couvertes par un service ouvert ce jour-là, qui ne masque ni la couleur des vœux ni les cours — avec la même prop `displayBreaks` que les récréations (`useTimeslotGrid.halfBoardServiceAt`).

**Modification de la grille horaire** : un changement de pas horaire ou d'heures d'ouverture peut rendre un service non conforme : début ou durée non multiples du nouveau pas, ou service débordant des heures d'ouverture d'un de ses jours. L'étape de confirmation chiffrée de l'assistant « Grille horaire » liste ces services à côté des cours dépositionnés. L'application n'est pas bloquée, car corriger les services avant de changer la grille est parfois impossible (passage d'un pas de 45 à 60 minutes, par exemple). Les services restent en base tels quels, et tant qu'un service est non conforme, le calcul automatique refuse de démarrer avec un message qui le nomme, jusqu'à sa correction dans **Paramètres > Demi-pension**. Le logiciel ne les ignore pas en silence et ne les recale pas d'office : l'heure du repas est un choix de l'établissement.

### 0quater. Réglages de la base (`SystemSetting`, **Paramètres › Réglages**)

Les paramètres système de la base (une valeur par clé, déclarée par le module qui s'en sert) se
règlent sur une seule page, **Paramètres › Réglages** (2026-12-28 ; avant : « Config globale », une
liste clé/valeur) :

*   **Rubriques**, dans cet ordre quand leurs modules sont présents : Année scolaire, Grille horaire,
    Nommage des parties de classe, Nommage des groupes, Demi-pension et sites, Pré-rentrée, Import et
    export, Assistant IA, Administration. Un sommaire, à gauche, y mène et compte les réglages
    modifiés non enregistrés.
*   **Un champ par réglage**, avec son type (case à cocher, liste, nombre avec son unité et ses
    bornes, heure, texte), son aide et sa valeur par défaut, affichée tant que la base n'en a pas
    d'autre. Une clé ne se crée, ne se renomme ni ne se supprime : la liste des réglages est celle que
    déclarent les modules actifs dans la base.
*   **Lecture seule** : les horaires affichés par séquence (calculés par l'assistant « Grille
    horaire », résumés en « N séquences »), le numéro du dernier envoi SIECLE, le nom de la base
    (console d'administration).
*   **Secret** (clé d'accès de l'assistant IA) : jamais réaffiché ; le champ montre la fin de la
    valeur enregistrée, une saisie la remplace, « Effacer » la vide.
*   **Enregistrement d'un seul coup** : seuls les réglages modifiés sont écrits, avec les contrôles de
    leur module ; si l'un est refusé, aucun n'est enregistré, et le message le nomme par son libellé.
*   **Droits** : l'administrateur modifie ; le gestionnaire et la consultation lisent.

### 1. Course (Cours)
Le conteneur logique de cours — l'entité effectivement placée par le solveur sur la grille. Contrairement à une ancienne version de ce document, les ressources (professeurs, classes, groupes) sont portées par de vraies relations N-à-N, pas par des clés étrangères singulières : un cours simple en porte typiquement une seule de chaque, mais un cours composé parent ou un cours en co-enseignement peut en porter plusieurs. **Ces deux notions sont indépendantes** : `is_composed` (voir ci-dessous) ne dépend que de la présence de cours enfants, jamais du nombre de ressources liées — un cours multi-ressource (ex: co-enseignement à 2 profs) n'est pas nécessairement composé, et réciproquement.
*   `id` : Clé primaire (Entier)
*   `parent_id` : Clé étrangère optionnelle vers un **Course** parent (Entier, relation N-à-1). Renseigné uniquement sur les cours enfants issus de la décomposition d'un cours composé.
*   `subject_id` : Clé étrangère vers la **Matière** enseignée (Entier, relation N-à-1). Optionnelle uniquement pour un cours composé parent sans matière propre (ex: "Pôle Sciences") — **obligatoire dès que `parent_id` est renseigné** : un cours enfant doit toujours porter sa propre matière (`validate_child_requires_subject`).
*   `timeslot_id` : Clé étrangère optionnelle vers le **Timeslot** de départ du placement (Entier, relation N-à-1). Le cours occupe ensuite ce créneau et les suivants de manière contiguë, sur une durée totale de `duration_minutes`.
*   `parent_timeslot_offset` : Décalage en nombre de créneaux standard par rapport au créneau du cours parent (Entier, par défaut `0`), utilisé pour les cours enfants d'un cours composé dont le placement est décalé (ex: rotation de sous-groupes en barrette).
*   `week_type` : Type d'alternance de semaine (Enum `CourseWeekType`, distincte de l'enum `WeekType` de **ResourcePreference** : `A`, `B`, `W` pour Toutes les semaines, ou `Q` pour Quinzaine à déterminer, par défaut `W`). Libellés d'affichage (Hebdomadaire / Quinzaine à déterminer / Semaine A / Semaine B) portés par `options` dans le dict `info` de la colonne (mécanisme générique déjà utilisé pour tout champ `select`, ex: `CourseToCourseConstraintScope.scope`), donc automatiquement exposés dans le schéma OpenAPI plutôt que dupliqués côté frontend — consommés par le badge de semaine de l'en-tête de la Fiche T (User Story 3). `Q` matérialise qu'un cours aura lieu en quinzaine sans que la semaine A/B soit encore choisie (résolution différée au placement manuel ou automatique, voir section « Synchronisation Service ↔ ServiceRepartition » et `Q` ci-dessous) :
    *   Un cours dont `timeslot_id` est renseigné ne peut jamais avoir `week_type = Q` — un placement (création ou mise à jour) tentant cette combinaison est rejeté.
    *   **Agrégation d'un cours composé parent (`_sync_parent_week_type`)** — pseudo-code de référence :
        ```
        if au moins un enfant est W                    -> parent = W
        elif au moins un enfant A ET au moins un enfant B -> parent = W
        elif tous les enfants sont A                    -> parent = A
        elif tous les enfants sont B                    -> parent = B
        else                                             -> parent = Q
        # c'est-à-dire :
        #   soit tous les enfants sont Q
        #   soit les enfants sont une combinaison de A et Q
        #   soit les enfants sont une combinaison de B et Q
        ```
        | Ensemble des valeurs des enfants | `parent.week_type` |
        |---|---|
        | `{A}` | `A` |
        | `{B}` | `B` |
        | `{Q}` | `Q` |
        | `{A, Q}` | `Q` |
        | `{B, Q}` | `Q` |
        | `{A, B}` (avec ou sans `Q`), `{W}`, ou tout ensemble contenant `W` | `W` |

        Un parent affichant `Q` (que ses enfants soient tous Q, ou un mélange de A+Q / B+Q) peut être résolu par le solveur (§ ci-dessous) : la lettre choisie est alors reportée à TOUS ses enfants, y compris ceux déjà individuellement résolus dans l'état précédent — un enfant déjà `A`, mélangé à un enfant encore `Q`, peut donc se retrouver basculé en `B` si c'est le choix retenu pour l'ensemble du groupe. Seul un vrai conflit (`A` et `B` déjà tous deux présents parmi les enfants, ou un enfant `W`) bloque toute résolution automatique (`W`, jamais de choix).

        **Limite assumée** : un cours composé déjà placé (son `timeslot_id`, cascadé à chacun de ses enfants) ne peut pas recevoir un nouvel enfant `Q`, ni voir un enfant existant repasser à `Q` — la règle ci-dessus ("un cours dont `timeslot_id` est renseigné ne peut jamais avoir `week_type = Q`") s'applique à CET enfant lui-même, qui porte déjà le `timeslot_id` cascadé de son parent placé, et rejette donc la tentative. Il faut d'abord déplacer/déposer le cours composé (`timeslot_id = None`) avant de pouvoir y ajouter ou y repasser un enfant en `Q`.
    *   `Q` n'existe que sur **Course** — l'enum `WeekType` de **ResourcePreference** ne le contient pas. Une préférence de type Course n'hérite d'ailleurs plus du `week_type` (ni des `periods`) de son cours : elle s'applique toujours à toutes les semaines et à l'année entière, quel que soit l'état du cours (voir BR-002, "Cas particulier des préférences de Cours").
    *   Un cours en semaine `A` ou `B` peut librement basculer vers l'autre lors d'un déplacement (placement manuel via glisser-déposer scindé, voir section « Structure du Composant Grille » ci-dessous, ou résolution automatique par le solveur).
    *   Un cours en semaine `W` (Toutes) ne peut en revanche jamais basculer vers `A` ou `B` **lors d'un placement** (créneau posé en même temps que la semaine, dans le même appel) — garde dédiée, indépendante de la garde `Q` ci-dessus. Changer la semaine d'un cours `W` hors placement (sans toucher au créneau dans le même appel) reste libre.
    *   **Résolution automatique par le solveur** : tout cours — simple OU composé — dont le `week_type` (agrégat, pour un composé) vaut `A`, `B` ou `Q` se voit offrir un vrai choix `{A, B}` par le moteur de résolution ; seul `W` reste hors de portée du solveur (jamais de choix). Voir `architecture.md` § 12.D pour le mécanisme (`ValueRangeProvider` à portée entité) et la cascade de write-back qui reporte la lettre choisie par le solveur à tous les enfants d'un cours composé (sûr grâce à l'uniformité garantie par `_sync_parent_week_type` ci-dessus). Un cours déjà résolu (`A`/`B`) peut donc être rebasculé par le solveur si c'est meilleur — ce n'est plus réservé aux cours nés `Q`.
*   `period_type_id` : Clé étrangère optionnelle vers le **PeriodType** (Entier, relation N-à-1) définissant le type de période du cours
*   `periods` : Relation N-à-N vers les **Périodes** scolaires sur lesquelles s'applique ce cours (les périodes associées doivent toutes être du type défini par `period_type_id`)
*   `name` : Libellé du cours (Chaîne optionnelle, 100 caractères, ex: "Pôle Sciences" pour un cours composé sans matière propre), champ « Nom / Libellé » de la fiche. **Calculé** tant qu'il n'a pas été saisi : recalculé et enregistré dès que la matière, les classes, les groupes, les parties de classe, les enseignants ou le caractère composé du cours changent — « Matière - Classes, Groupes - Professeurs » (« Composé : Matière » pour un cours composé, « Cours » sans matière). Un cours composé **sans matière** est nommé d'après les matières de ses enfants puis ses classes et groupes (« Composé : Français / Histoire-géographie - 2D1 », coupé à 100 caractères), recalculé quand un enfant le rejoint ou change de matière. **Saisi** : un nom différent du nom enregistré et du nom calculé n'est plus recalculé (`has_custom_name`) ; renvoyé tel quel (la fiche envoie tous ses champs), il reste calculé ; effacé, il redevient calculé. Fourni à la création, il est saisi, sauf s'il égale le nom calculé (import d'un export) ou si l'appelant transmet `has_custom_name` (copie).
*   `has_custom_name` : Nom saisi (Booléen, `False` par défaut, caché, jamais écrit par l'API) — voir `name`. **Nom affiché** du cours (listes, sélecteurs, colonnes « Cours ») : ce libellé, ou à défaut le même nom construit à la volée — un cours sans libellé (cours enfant créé sans toucher à ses ressources, données insérées directement en base) ne s'affiche donc jamais par son seul numéro.
*   `memo` : Texte mis en forme (FR-024, facultatif) pour les notes du planificateur
*   `duration_minutes` : Durée du cours définie en amont du placement (Entier, exprimée en minutes, ex: `55` pour un cours standard d'une heure)
*   `weighting_coefficient_id` : Clé étrangère vers **RefWeightingCoefficient** (Entier, défaut `1` = `1.00`), et non un flottant libre — voir plus bas « Nomenclatures fermées ». Recopiée telle quelle depuis `Service.weighting_coefficient_id` au moment de la génération (voir `wizard_course_generation.py`), reste au défaut pour un cours créé manuellement sans **Service** d'origine — aucune conversion, la FK voyage à l'identique. `Course` n'a et ne doit pas avoir de lien de retour vivant vers **Service** (cohérent avec le reste de la génération, qui copie plutôt que référence).
*   `weighted_duration_minutes` : `duration_minutes` × la valeur pointée par `weighting_coefficient_id`, calculé à la demande (non stocké).
*   `weekly_average_duration_minutes` : **durée hebdomadaire moyenne**, ce que le cours pèse dans le service de l'enseignant (non stocké) = `duration_minutes` × part des semaines où il a lieu (`week_fraction()`). Cette part est **forfaitaire**, comme le besoin (une `ServiceRepartition` « une semaine sur deux » compte 0,5) : ½ pour un cours `A`, `B` ou `Q`, 1 pour `W` ; multipliée, si le cours n'a lieu que sur certaines périodes, par leur part de l'année (jours de ses périodes / jours de toutes les périodes de son type). Ce n'est **pas** l'alternance (`Alternation`), qui décrit le calendrier exact des semaines pour STS-web : un cours `Q` n'en a pas, et un service compté au calendrier réel ferait apparaître, face à un besoin forfaitaire, des écarts fictifs. Consommé par `Teacher.taught_raw_duration_minutes` et `taught_weighted_duration_minutes` (voir 3. plus haut).
*   `is_composed` : Indicateur s'il s'agit d'un cours composé (Booléen, par défaut `False`)
*   `is_co_teaching` : Indicateur si le cours est dispensé en co-enseignement (Booléen, par défaut `False`)
*   `lock_structure` : Si vrai, verrouille l'ordre ou la répartition des cours enfants à l'intérieur du cours composé (Booléen, par défaut `False`)
*   `mission_id` : Clé étrangère optionnelle vers une **Mission** (Entier, ex: pour lier un cours à un rôle spécifique comme Professeur Principal)
*   `election_method_id` : Clé étrangère optionnelle vers une **ElectionMethod** (Entier, ex: pour lier à un cours de type DNL)
*   `family_id` : Clé étrangère optionnelle vers une **Family** de type `Course` (Entier, ex: pour regrouper des cours d'une même option ou spécialité)
*   `school_id` : Clé étrangère vers la **School** de rattachement (Entier, relation N-à-1)
*   `is_pinned` : Indicateur si le cours est verrouillé de manière permanente sur son créneau (et sa salle) par le planificateur, empêchant tout déplacement — aussi bien manuel (glisser-déposer sur la grille, désactivé côté IHM et rejeté côté serveur pour un cours qui reste épinglé après l'appel) qu'automatique (solveur, via `@PlanningPin`) — (Booléen, par défaut `False`)
*   `forbid_break_overlap` : Si vrai, interdit à ce cours de chevaucher une récréation (matin et/ou après-midi) définie au niveau système — voir **BR-004** ci-dessous pour la sémantique exacte (Booléen, par défaut `False`)
*   `status` : État de planification du cours (simple ou composé) matérialisé en base de données, mis à jour lors de chaque modification (Chaîne, par défaut `UNPLACED`) :
    *   `UNPLACED` : Le cours n'est pas planifié (`timeslot_id = None`).
    *   `PLACED` : Le cours est planifié (`timeslot_id` renseigné).

*   `decomposition_status` : État structurel de ventilation des ressources d'un cours composé (`is_composed = True`) matérialisé ou calculé en base (Chaîne, par défaut `UNVENTILATED`) — mesure uniquement la répartition des ressources du parent vers ses enfants, indépendamment de leur état de placement sur la grille (voir `status` ci-dessus, un diagnostic distinct) :
    *   `UNVENTILATED` (« Non décomposé ») : un cours **simple** de premier niveau à plusieurs professeurs, non déclaré en co-enseignement (`is_co_teaching`) — le « cours complexe non précisé » d'EDT, à décomposer (D7, 2026-12-31 ; migration `timetable_base` 1.15.0) ; pour un cours composé, n'existe qu'un instant, pendant la suppression du dernier enfant. Tout autre cours sans enfant n'a pas de statut (`NULL`).
    *   `PARTIALLY_VENTILATED` (« Partiel ») : Le cours composé possède des cours enfants, mais certaines ressources du cours composé n'ont pas encore été ventilées vers au moins un enfant.
    *   `FULLY_VENTILATED` (« Décomposé ») : Toutes les ressources du cours composé ont été ventilées dans des cours enfants — que ces enfants soient ou non déjà placés sur la grille (`status`).

*   `underventilated_resource_ids` : Détail par type de ressource des IDs insuffisamment ventilés (JSON, nullable), recalculé au même moment que `decomposition_status` (même méthode `recompute_status`) — un dict `{champ_ressource: [ids présents sur ce cours composé mais absents de TOUS ses enfants]}` (ex: `{"teacher_ids": [12]}`), ne listant que les types réellement en défaut. Exception : pour `classroom_requirement_ids` (voir ci-dessous), la valeur est `{classroom_id: quantité restant à ventiler}` (ex: `{"classroom_requirement_ids": {4: 2}}`) plutôt qu'une simple liste — la seule des relations de ressources à porter une quantité. `None` si le cours n'est pas composé, n'a aucun enfant, ou est `FULLY_VENTILATED`. Consommé par la Fiche T (User Story 3) pour surligner les ressources concernées.
*   `has_conflict` : Indique si le cours présente un conflit de ressources (double réservation d'enseignant, salle, classe) ou le non-respect d'une indisponibilité stricte (`RED`). Cette information dynamique est séparée du statut matérialisé et calculée uniquement à la demande.
*   *Relations hiérarchiques* : `parent` (le **Course** composé parent, le cas échéant), `children` (Liste des **Course** enfants issus de la décomposition — suppression en cascade)
*   *Relations (N-à-N)* : `teachers` (Professeur(s) affecté(s) — plusieurs en cas de co-enseignement), `divisions` (Classe(s) visée(s)), `groups` (Groupe(s) visé(s)), `class_parts` (Partie(s) de classe visée(s)), `materials` (Matériel(s)), `non_teaching_staffs` (Personnel(s) non-enseignant(s))
*   *Relation possédée (1-à-N)* : `classroom_requirements` — voir **CourseClassroomRequirement** (section 10bis). Remplace une ancienne relation N-à-N simple `classrooms` : contrairement aux 6 relations ci-dessus (simple présence/absence par id), une exigence de salle porte une quantité et peut cibler soit une salle précise, soit un groupe de salles interchangeables dont l'attribution précise est résolue par une résolution automatique dédiée (voir « Domaines de résolution du solveur » ci-dessus).

    **Cascade de membership `groups` ↔ `class_parts`** — un **Group** « est composé de » une ou plusieurs **ClassPart** (voir section 6). Cette composition impose une propagation à sens unique lors de tout ajout/retrait sur un **Course**, appliquée en un seul passage atomique avant écriture (`Course._apply_group_class_part_cascade`) :
    1. **Ajout d'un `Group` au cours** → ajoute automatiquement toutes ses `ClassPart` au cours.
    2. **Ajout d'une `ClassPart` au cours** → **aucun effet** sur les `groups` du cours (pas de cascade inverse : posséder une des parties d'un groupe ne signifie pas posséder le groupe entier).
    3. **Retrait d'un `Group` du cours** → retire du cours toutes ses `ClassPart`, **sauf** celles encore requises par un autre `Group` demeurant sur le cours (un `Group` présent doit toujours voir la totalité de ses `ClassPart` présentes, invariant posé par la règle 1).
    4. **Retrait d'une `ClassPart` du cours** → retire du cours tout `Group` composé de cette `ClassPart` — mais **sans réaction en chaîne** : ce retrait de `Group` ne provoque pas à son tour le retrait de ses AUTRES `ClassPart` (la règle 3 ne s'applique qu'à un retrait de `Group` explicitement demandé par l'appelant, jamais à un retrait de `Group` déclenché par la règle 4 elle-même).

    **Contraintes structurelles parent/enfant (`validate_child_constraints`)** — appliquées à tout `Course` portant un `parent_id` :
    *   **Profondeur** : un enfant ne peut pas lui-même avoir des enfants, et ne peut pas avoir pour parent un cours qui est lui-même un enfant — 2 niveaux maximum (parent composé + enfants simples, jamais de petit-enfant).
    *   **Fenêtre temporelle** : le créneau effectif de l'enfant (`parent.timeslot` décalé de `parent_timeslot_offset`) doit tomber le même jour que le parent, ne peut pas commencer avant le début du parent, ni finir après la fin du parent (`parent.timeslot.minutes_from_midnight + parent.duration_minutes`).

    **Cascade de membership des ressources parent/enfant** — s'applique à `teachers`, `non_teaching_staffs`, `divisions`, `groups`, `materials` et `class_parts` (**pas** à `subject_id`, qui suit sa propre règle ci-dessus, indépendante et non cascadée) :
    1. **Ajout d'une ressource à un enfant** → ajoutée aussi au parent si celui-ci ne l'avait pas déjà (`Course._cascade_resources_to_parent`). Rattacher un cours déjà pourvu de ressources à un nouveau parent (`parent_id` posé après coup) fait remonter la TOTALITÉ de ses ressources existantes, pas seulement celles ajoutées dans le même appel.
    2. **Ajout d'une ressource au parent** → **aucun effet** sur les enfants (pas de cascade inverse, symétrique à la règle 2 de la cascade Group/ClassPart ci-dessus).
    3. **Retrait d'une ressource sur un enfant** → **aucun effet** sur le parent (les autres enfants, ou le parent lui-même, peuvent toujours en avoir besoin).
    4. **Retrait d'une ressource sur le parent** → retire cette ressource de TOUS ses enfants (`Course._cascade_resource_removal_to_children`). Si ce retrait en cascade viderait complètement un enfant de toute ressource, l'opération entière est rejetée (voir règle « dernière ressource » ci-dessous) — le retrait sur le parent doit alors être précédé d'un retrait manuel sur l'enfant concerné.

    `classroom_requirements` (section 10bis) suit une variante consciente de la quantité de cette même cascade, plutôt que les 4 règles ci-dessus telles quelles : voir **CourseClassroomRequirement** pour le détail (la décrémentation y remplace la simple présence/absence d'id).

    **Règle de la dernière ressource (`validate_has_at_least_one_resource`)** : un `Course` (parent, enfant, ou simple) doit toujours conserver au moins une ressource, tous types confondus (`teachers` + `non_teaching_staffs` + `classroom_requirements` + `divisions` + `groups` + `materials` + `class_parts`) — un retrait qui viderait complètement ces 7 relations est rejeté. Cette règle ne se déclenche que si l'appelant touche explicitement l'un de ces champs : elle n'a donc aucun effet rétroactif sur un cours existant modifié sans toucher ses ressources, ni sur la création d'un cours « coquille » sans aucune ressource (avant sa première affectation).


### 2. Subject (Matière)
*   `id` : Clé primaire (Entier)
*   `code` : Code abrégé interne ou de gestion pour l'affichage (Chaîne, e.g. "MATHS", "SVT", "ACCPE")
*   `code_nomenclature` : Code national réglementaire de la nomenclature issu de la base nationale (Chaîne, e.g. `006600` pour l'accompagnement personnalisé)
*   `short_label` : Libellé court abrégé utilisé pour l'affichage compact dans les grilles horaires (Chaîne, e.g. `ACCOMPAGNEMT. PERSO.`)
*   `long_label` : Libellé long national officiel de la matière (Chaîne, e.g. `ACCOMPAGNEMENT PERSONNALISE`)
*   `edition_label` : Libellé d'édition personnalisé pour l'impression des bulletins et documents (Chaîne, e.g. `Accompagnement personnalisé`)
*   `is_etp` : Indicateur si la matière est comptabilisée dans les Equivalents Temps Plein (ETP) pour les dotations et le TRMD (Booléen, par défaut `False`)
    *   ⚠️ **Point ouvert, à régler plus tard** : ce champ est saisissable dans l'écran Matières, mais aucun calcul ne le lit (le TRMD compte toutes les matières). Restent à définir son effet exact sur le TRMD et les dotations, et sa valeur par défaut (`True` dans le code, `False` ci-dessus).
*   `is_specialty` : Indicateur si la matière est une spécialité (ou option) (Booléen, par défaut `False`). Cet attribut permet de filtrer l'interface utilisateur pour n'afficher que les matières de spécialité lors de la constitution des barrettes complexes d'alignement.
*   `color` : Code couleur d'affichage (Chaîne hexadécimale ou HSL pour la grille)
*   `pedagogic_weight` : Facteur de poids pédagogique (Réel, e.g. 1.5 pour matières dites « lourdes » nécessitant d'être réparties de manière équilibrée dans la semaine)
*   `discipline_id` : Clé étrangère vers la **Discipline** d'enseignement pour l'export national STSWEB (Entier, relation N-à-1)
*   `family_id` : Clé étrangère optionnelle vers une **Family** de type `Subject` (Entier, ex: pour regrouper les matières scientifiques)

### 2bis. Discipline
La nomenclature nationale des enseignements (discipline d'enseignement / de poste) indispensable pour l'export STSWEB et l'affectation budgétaire des professeurs.
*   `id` : Clé primaire (Entier)
*   `code` : Code national ou unique (Chaîne, e.g. "L0100" pour Philosophie, "L1400" pour Technologie)
*   `name` : Nom complet de la discipline (Chaîne, e.g. "Philosophie", "Technologie")

### 2ter. TRMDBudget (Budget de Répartition des Moyens par Discipline)
Représente la dotation budgétaire d'heures et de postes (issue de la Dotation Globale Horaire / DGH) allouée par le chef d'établissement à une discipline donnée. Cette entité constitue le socle du **TRMD** (Tableau de Répartition des Moyens par Discipline). 

Le système compare en temps réel :
1. **Les Besoins Prévisionnels (Requis)** : Volume total d'heures nécessaires pour assurer tous les enseignements. Il est calculé en faisant la somme pour chaque classe (`Division`) du volume horaire hebdomadaire défini par le `MEFService` de la matière de cette discipline (ex: `weekly_hours * nombre_de_classes`).
2. **Les Moyens Réels (Disponibles / Apports)** : Somme des heures de service hebdomadaires que les enseignants titulaires (`Teacher`) affectés à cette discipline doivent contractuellement assurer dans l'établissement (`max_weekly_hours`).
3. **La Balance Budgétaire (Écart)** : Différence dynamique calculée $\text{Moyens Réels} - \text{Besoins Prévisionnels}$. Une balance négative indique un sous-effectif nécessitant le recrutement de contractuels ou l'attribution d'heures supplémentaires, tandis qu'une balance positive indique un sur-effectif d'heures dans la discipline.

*   `id` : Clé primaire (Entier)
*   `discipline_id` : Clé étrangère vers la **Discipline** concernée (Entier, relation unique 1-à-1)
*   `allocated_hp` : Volume d'Heures Postes (HP) budgétées pour la discipline (Réel, ex: `180.0` heures régulières)
*   `allocated_hsa` : Volume d'Heures Supplémentaires Annuelles (HSA) budgétées pour la discipline (Réel, ex: `18.0` heures supplémentaires)
*   `allocated_posts` : Nombre de postes d'enseignants titulaires (Equivalent Temps Plein / ETP) alloués à la discipline (Réel, ex: `10.0`)

### 2quinquies. TrmdLine (Synthèse TRMD calculée)
Modèle virtuel (`TransientModel`, non stocké — voir `architecture.md` §5.A), une ligne calculée par **établissement et par Discipline** (2026-12-30, lot 6 de `proposition_pre_rentree.md`, C11), comparant en temps réel le besoin théorique en heures d'enseignement (issu de `MEFService`/`Service`/`ServiceRepartition`) aux moyens humains réellement affectés (`Teacher`, définitifs et provisoires). Distinct de **TRMDBudget** (2ter, ci-dessus) : `TRMDBudget` porte une dotation budgétaire saisie manuellement par le chef d'établissement (HP/HSA/postes alloués), `TrmdLine` calcule le besoin et la ressource RÉELS à partir des données de structure — les deux sont complémentaires pour piloter le TRMD, ni l'un ni l'autre ne remplace l'autre.

*   `id` : Identifiant de ligne (Entier, pas une clé stockée), stable : établissement × 100 000 + discipline
*   `school_id` : L'**établissement** de cette ligne (Entier) — le besoin vient des services de ses MEF (`Mef.school_id`), les moyens des enseignants qui y sont rattachés (« Établissement principal », `Teacher.school_id`)
*   `discipline_id` : La **Discipline** de cette ligne (Entier)
*   `need_ids` : Les **ServiceRepartition** dont le `Service.mef_service.discipline_id` correspond à cette discipline — dédupliquées si mutualisées entre plusieurs divisions (voir « Mutualisation de l'effectif réduit » ci-dessus : ne garder que la ligne dont la division est l'id minimal du pool `{division propre} ∪ shared_divisions`, calculé sur l'ensemble des `MEFService` de la discipline, pas MEFService par MEFService — un partage n'est pas restreint à un même MEFService).
*   `def_teacher_ids` / `temp_teacher_ids` : Les **Teacher** rattachés à cette discipline via `TeacherDiscipline`, répartis selon `is_temporary_support` (définitifs / provisoires)
*   `need_raw_duration_minutes` : Heures enseignées — somme des `raw_need_weekly_duration_minutes` des lignes de `need_ids`
*   `need_weighted_duration_minutes` : Heures pondérées — somme des `weighted_need_weekly_duration_minutes` des lignes de `need_ids`
*   `are_duration_minutes` : ARE — somme de `teacher.are_duration_minutes` (part de la discipline, `durations_for_discipline`) pour tous les `Teacher` de la discipline (définitifs + provisoires)
*   `total_needs` : Besoins totaux = `need_weighted_duration_minutes + are_duration_minutes`
*   `def_teacher_count` / `temp_teacher_count` : Nombre de postes définitifs / provisoires
*   `def_teached_duration_minutes` / `temp_teached_duration_minutes` : Heures enseignées définitives / provisoires = somme de `teacher.discipline_duration_minutes - teacher.ara_duration_minutes` (part de la discipline, `durations_for_discipline`)
*   `def_given_duration_minutes` / `temp_given_duration_minutes` : Heures données à un autre établissement, définitives / provisoires = somme de `teacher.other_school_duration_minutes` (part de la discipline, `durations_for_discipline`) — comptées de la même façon pour les deux statuts (rien n'empêche en pratique de saisir un `TeacherOtherSchool` pour un professeur à statut temporaire)
*   `def_gap_duration_minutes` : Écart ressources déf. − besoins déf. = `def_teached_duration_minutes - def_given_duration_minutes - total_needs`
*   `total_ressource_duration_minutes` : Moyens totaux = `(def_teached - def_given) + (temp_teached - temp_given)`
*   `total_gap_duration_minutes` : Ressource > besoin = `max(0, total_ressource_duration_minutes - total_needs)`
*   `total_hsa_duration_minutes` : HSA, ressource < besoin = `max(0, total_needs - total_ressource_duration_minutes)`
*   `imp_duration_minutes` : IMP (Indemnité pour Mission Particulière) — somme de `teacher.particular_mission_duration_minutes` (part de la discipline, `durations_for_discipline`) ; pas de modèle dédié, `RefParticularMission`/`TeacherParticularMission` (3ter) porte déjà ce concept.

**Par établissement (2026-12-30)** : `TrmdLine.read()` rend une ligne par établissement et par discipline, pour les seules disciplines qui ont, dans cet établissement, un besoin, un enseignant ou une ventilation (`TrmdBudget`) — sans quoi chaque établissement listerait toutes les disciplines de la base, la plupart vides. Filtres reconnus : `school_id` (le TRMD de l'établissement choisi dans l'écran « TRMD et dotation ») et `id`. `allocated_hsa_duration_minutes` lit la ventilation du **même** établissement.

### 2sexies. Dotation horaire globale (DHG) et TrmdDotation (synthèse de la dotation)

*Ajouté le 2026-12-30 (lot 6 de `proposition_pre_rentree.md`, décisions 9 à 11).* La DHG est notifiée à chaque établissement : trois valeurs saisies, annuelles, rangées sur l'établissement (`School`, extension `SchoolPreparation` de `timetable_preparation`, en minutes comme les autres durées) :
*   `dhg_total_minutes` : dotation horaire globale (heures postes et HSA) ;
*   `dhg_hsa_minutes` : dont HSA (refusé au-delà de la dotation globale) ;
*   `dhg_imp_minutes` : IMP, comptées en heures comme la colonne IMP du TRMD (décision 10).

**TrmdDotation** (`trmd_dotations`) : modèle virtuel, une ligne par établissement (`id` = celui de l'établissement), la grille « Gestion de la dotation » d'EDT — trois lignes, quatre colonnes, 12 valeurs dont 3 saisies :

| | Global | Heures postes | HSA | IMP |
|---|---|---|---|---|
| **Dotation** (`dotation_*`) | saisi (`dhg_total_minutes`) | Global − HSA | saisi (`dhg_hsa_minutes`) | saisi (`dhg_imp_minutes`) |
| **Besoins** (`need_*`) | Σ `total_needs` du TRMD de l'établissement (B) | B − H | Σ `total_hsa_duration_minutes` (H) | Σ `imp_duration_minutes` |
| **Écart** (`gap_*`) | Dotation − Besoins | idem | idem | idem |

Lire calcule ; enregistrer la fiche écrit les trois valeurs saisies sur l'établissement (`School.update`, avec ses droits et contrôles), sur le patron de la page Réglages. Le calcul n'a lieu que là où on le demande (écran « TRMD et dotation », tableau de bord), jamais à chaque lecture d'un établissement. Champs de support du tableau de bord, jamais à l'écran : `covered_duration_minutes` (Σ besoins couverts par les postes), `unused_hp_duration_minutes` (Σ heures postes non employées), `hsa_over_dhg` (HSA nécessaires au-delà de la DHG). La ventilation par discipline (`TrmdBudget`) ne change pas (décision 6) ; sa comparaison à la DHG (« Ventilé », « Reste à ventiler ») viendra plus tard.

**Écran « Pré-rentrée › 1. Besoins › TRMD et dotation »** (2026-12-30, montage S2 en panneaux imbriqués, décisions 11 à 13) : en haut à gauche, la liste des établissements (`trmd_dotations`) ; en haut à droite, la fiche de dotation de l'établissement choisi, une grille sans titres de groupe (pour tenir dans un bandeau de 25 % de la hauteur, 2026-12-31) : trois lignes, Dotation, Besoins, Écart (l'étiquette de la première valeur nomme la ligne), de quatre valeurs (Global, Heures postes, HSA, IMP), **en heures décimales** comme dans EDT — seules les trois valeurs de la DHG se saisissent ; en bas, le TRMD de cet établissement (`trmd_syntheses`, liste de détail filtrée sur `school_id`), **en consultation**, aux colonnes étroites et sous-titres courts sous les sur-en-têtes (Enseignées, Pondérées, Total, Postes…) ; ses loupes n'affichent que le nombre (« 49 🔍 », `countLabel`), comme la flèche d'EDT. Avec un seul établissement, sa ligne est sélectionnée d'office (sélection d'office de l'unique ligne, `architecture.md` § 15.E). Enregistrer la fiche recharge la liste, la fiche et le TRMD.

### 2quater. Family (Famille / Catégorie)
Regroupement transversal et hiérarchique de ressources permettant de mutualiser des contraintes ou de filtrer l'affichage (ex: familles de matières "Sciences", familles de cours "Spécialités Terminale", familles de professeurs "Sciences Humaines").
*   `id` : Clé primaire (Entier)
*   `code` : Code unique de la famille (Chaîne, e.g. "SCIENCES")
*   `name` : Libellé de la famille (Chaîne, e.g. "Sciences Expérimentales")
*   `resource_type` : Type de ressource concernée par ce regroupement (Enum : `Subject`, `Course`, `Teacher`, `Classroom`)

### 3. Teacher (Professeur)
Un professeur est défini globalement au niveau de la cité scolaire (permettant le partage de service entre collège et lycée), mais possède un établissement principal de rattachement administratif. Au-delà des données de planification (matières, contraintes), la fiche porte l'ensemble du dossier RH utile au planificateur : état civil, coordonnées, données administratives et de carrière.
*   `id` : Clé primaire (Entier)
*   `code` : Trigronyme ou identifiant unique (Chaîne, e.g. "DUPONT.J")
*   `last_name` : Nom de famille (Chaîne, requis)
*   `first_name` : Prénom (Chaîne optionnelle)
*   `max_hsa_duration_minutes` : Plafond d'heures supplémentaires annuelles (HSA) — palier 2 de capacité pour l'affectation automatique des besoins aux professeurs (voir « Affectation automatique des besoins aux professeurs » plus bas et `architecture.md` §20). Entier (minutes), défaut 120 (2h00). Remplace l'ancien `max_weekly_hours` (scorie historique, retiré — la capacité « normale » d'un professeur n'est plus un plafond scalaire séparé, elle découle directement de l'apport déclaré par discipline, voir `TeacherDiscipline` en 3ter).
*   `school_id` : Clé étrangère vers la **School** de rattachement principal (Entier, relation N-à-1)
*   `preferred_subject_id` : Clé étrangère optionnelle vers la **Subject** préférée (Entier, relation N-à-1, `RESTRICT`). Calculée et stockée automatiquement (`_sync_preferred_subject`) lorsqu'une seule matière enseignée est déclarée ; librement éditable sinon.
*   *Relations (N-à-N)* : `subject_ids` (Matières enseignées, table de jointure `teacher_subjects`)
*   `grade_preference_line_ids` : relation 1-à-N possédée vers **TeacherGradePreference** (voir 3quinquies) — une ligne générée automatiquement par niveau de formation existant.
*   `incompatible_teacher_ids` : relation N-à-N indépendante et symétrique vers **Teacher** lui-même (table `teacher_incompatibilities`, stockée dans un seul sens en base mais maintenue symétrique en écriture — voir `Teacher._mirror_incompatibilities`) — professeurs qui ne doivent jamais se retrouver affectés à la même division (portée « équipe pédagogique », consommée par l'algorithme d'affectation automatique). Un professeur ne peut pas être déclaré incompatible avec lui-même.

> **État civil** : `title_id` (Clé étrangère optionnelle vers **RefTitle**), `birth_last_name` (Nom de naissance, Chaîne optionnelle), `birth_date` (Date optionnelle), `birth_city_id` (Clé étrangère optionnelle vers **RefCity**), `photo` (champ binaire générique, voir `architecture.md` §15.Q — `widget: "image"`), `photo_diffusion_authorized` (Booléen, défaut `False`).

> **Coordonnées** : `phone` (Chaîne optionnelle), `phone_diffusion_authorized` (Booléen, défaut `False`), `email` (Chaîne optionnelle), `email_diffusion_authorized` (Booléen, défaut `False`), `address_line1` à `address_line4` (Chaîne optionnelle), `address_zipcode` (Chaîne optionnelle — sert uniquement à filtrer dynamiquement les options de `address_city_id`, voir `architecture.md` §15.R), `address_city_id` (Clé étrangère optionnelle vers **RefCity**), `address_country_id` (Clé étrangère optionnelle vers **RefCountry**, pré-rempli automatiquement à la sélection de `address_city_id` via `@onchange`, librement modifiable ensuite).

> **Doublon** : deux enseignants de même nom, prénom et date de naissance sont refusés (« Un enseignant avec le même nom, prénom et date de naissance existe déjà. », règle `uq_teachers_identity` tenue par la base, architecture.md § 5.K). Sans date de naissance — ou, depuis le 2026-12-30, sans prénom —, rien n'est contrôlé.

> **Données administratives** : `epp_id` (Chaîne optionnelle, **unique** dans la base), `is_epp` (Booléen, défaut `True`), `is_board_member` (Membre du conseil d'administration, Booléen, défaut `False`).
>
> `epp_id` est l'**identifiant STS de l'individu** — `INDIVIDU/@ID` du flux `sts_emp`, dit
> « identifiant EPP ». C'est la clé d'appariement de l'enseignant avec la base académique, et
> donc la clé de la remontée : un « enseignant sans identifiant STS » est une anomalie bloquante.
> Anciennement nommé `numen`, renommé parce que le NUMEN est un autre identifiant, qui ne circule
> pas dans ce flux.
>
> `is_epp` porte `INDIVIDU/@TYPE` : `True` pour un personnel géré dans la base académique
> (`epp`), `False` pour un personnel saisi directement dans STS par l'établissement (`local`).
> Non reconstructible depuis nos données, donc conservé tel que reçu pour être rendu à
> l'identique à la remontée. Volontairement **pas** dérivé de `epp_id is None` : rien n'établit
> qu'un individu `local` soit dépourvu d'identifiant.

> **Données propres à l'enseignement** : `function_id` (Clé étrangère optionnelle vers **RefFunction**), `support_id` (Clé étrangère optionnelle vers **RefSupport**), `support_type_id` (Clé étrangère optionnelle vers **RefSupportType**), `is_temporary_support` (Support temporaire/suppléant, Booléen, défaut `False`), `support_comment` (Chaîne optionnelle).

> **Dossier administratif — données propres au poste** : `degree_id` (Diplôme le plus élevé, Clé étrangère optionnelle vers **RefDegree**), `administrative_group_id` (Corps, Clé étrangère optionnelle vers **RefAdministrativeGroup**), `administrative_group_entry_date` (Date optionnelle), `level_id` (Grade, Clé étrangère optionnelle vers **RefLevel**), `level_entry_date` (Date optionnelle), `step` (Échelon, Entier optionnel — nombre libre, sans table de référence), `step_entry_date` (Date optionnelle), `recruit_discipline_id` (Discipline de recrutement, Clé étrangère optionnelle vers **Discipline**), `affectation_mode_id` (Clé étrangère optionnelle vers **RefAffectationMode**), `affectation_date` (Date optionnelle).

> **Dossier administratif — dernière inspection** : `last_inspection_date` (Date optionnelle), `last_inspection_note` (Chaîne optionnelle — texte libre, les grilles de notation ayant beaucoup évolué avec PPCR), `last_inspection_inspector_id` (Clé étrangère optionnelle vers **RefInspector**), `service_mode_id` (Modalité de service, Clé étrangère optionnelle vers **RefServiceMode**).

> **Volumes horaires annexes** (voir 3ter ci-dessous) : `ara_line_ids`, `are_line_ids`, `discipline_line_ids`, `particular_mission_line_ids`, `pacte_mission_line_ids`, `other_school_line_ids` — relations 1-à-N possédées vers les objets **TeacherAra**/**TeacherAre**/**TeacherDiscipline**/**TeacherParticularMission**/**TeacherPacteMission**/**TeacherOtherSchool**.

> **Discipline obligatoire** : un enseignant doit toujours être rattaché à au moins une **TeacherDiscipline** (évite une ligne "Sans discipline" dans le TRMD). Garantie en deux temps, aucune des deux seule n'étant suffisante : côté backend, la suppression de la DERNIÈRE `TeacherDiscipline` restante d'un professeur est bloquée (mais la suppression du `Teacher` lui-même, qui supprime forcément toutes ses lignes en cascade, reste possible) ; côté IHM, `discipline_line_ids` bloque la soumission du formulaire tant que la collection est vide, y compris si le champ est placé sur un onglet non actif. **Limite assumée** : un `Teacher` fraîchement créé reste transitoirement sans discipline le temps que le planificateur ajoute sa première ligne dans le même formulaire, avant le premier enregistrement — impossible à empêcher autrement, le panneau détail créant les lignes après coup.

> **Champs calculés pour le TRMD** (**stockés**, recalculés à chaque écriture d'une ligne de volume horaire, voir 2quinquies ci-dessous et `architecture.md` § 5.I et §15.V) : `discipline_duration_minutes` (somme des `discipline_line_ids.duration_minutes`), `are_duration_minutes`, `ara_duration_minutes`, `particular_mission_duration_minutes`, `pacte_mission_duration_minutes`, `other_school_duration_minutes` (mêmes lignes annexes que ci-dessus, mais attribuées en bloc à la **discipline majeure** du professeur — celle de sa `discipline_line` au `duration_minutes` le plus élevé — plutôt que filtrées ligne à ligne, puisqu'elles ne portent elles-mêmes aucune discipline propre). Ces 6 champs valent la somme totale du professeur, toutes disciplines ; la part d'**une** discipline (filtrée ligne à ligne pour `discipline_duration_minutes`, tout ou rien selon la discipline majeure pour les cinq autres) se lit par `Teacher.durations_for_discipline(discipline_id)`, pour le TRMD et l'affectation automatique.

> **Champs calculés HSA/sous-service réels** (**stockés**, recalculés quand un cours du professeur change — durée, alternance, périodes et leurs dates, pondération, cours enfants — ou qu'il change d'enseignants ; portée globale, toutes disciplines — voir `architecture.md` §20 et § 5.I) : `taught_raw_duration_minutes` (somme des **durées hebdomadaires moyennes** des `Course` sans enfant rattachés au professeur, placés ou non — `duration_minutes` × `week_fraction()`, voir Course en 1. : un cours une semaine sur deux compte pour moitié, comme dans le besoin ; arrondie une seule fois, sur la somme), `taught_weighted_duration_minutes` (même somme, chaque terme multiplié par la pondération du cours), `hsa_duration_minutes` = `taught_weighted_duration_minutes` + `are_duration_minutes` + `ara_duration_minutes` + `other_school_duration_minutes` − `discipline_duration_minutes`. Positif : surservice, HSA à payer. Négatif : sous-service. ARE et ARA sont toutes deux **ajoutées** (jamais décrémentées) : ce sont deux crédits qui comptent comme du service déjà rendu sans passer par un vrai `Course`.

> **Contrainte d'intégrité** : le triplet (`last_name`, `first_name`, `birth_date`) doit être unique dans la base — vérifié uniquement quand `birth_date` est renseignée (contrainte applicative, pas une `UniqueConstraint` SQL, `birth_date` étant nullable).

### 3bis. Tables de référence RH (`ref_*`)
Ensemble de tables de référence en texte libre alimentant la fiche Enseignant, toutes construites sur le même gabarit minimal : `id`, `name` (Chaîne, requis, unique). Aucune ne peut être supprimée tant qu'au moins un enregistrement y fait encore référence (suppression protégée générique, voir `architecture.md` §15.H) :

`RefAra`, `RefAre`, `RefParticularMission`, `RefPacteMission`, `RefExternalSchool`, `RefTitle`, `RefCountry`, `RefDegree`, `RefAdministrativeGroup`, `RefLevel`, `RefAffectationMode`, `RefInspector`, `RefServiceMode`, `RefFunction`, `RefSupport`, `RefSupportType`.

**Cas particulier `RefCountry`** : `code` en plus (Chaîne optionnelle, unique, code ISO 3166-1 en deux lettres, ex. `FR`). La nomenclature est **livrée** par `base_school`, module le plus haut qui porte un attribut pays (adresses des enseignants et des responsables, pays d'une ville) : `base_school/data/ref_countries.json`, les 249 pays ISO 3166-1 avec leur nom français (base CLDR), qui suit le fichier à chaque version du module (`"update": true`). SIECLE ne transmet que le libellé du pays (`LL_PAYS`, en capitales sans accents) : l'import le rapproche du pays livré par son nom normalisé (`RefCountry.find_by_name` : sans accents, casse ni ponctuation, « FRANCE » retrouve « France ») et ne crée un pays, sans code, que s'il n'en reconnaît aucun. À la mise à niveau 1.8.0, les pays déjà présents reçoivent leur code par ce même rapprochement avant le chargement du fichier (migration `v1_8_0/pre_ref_countries_codes.py`) : ils gardent leur ligne, donc les fiches qui les désignent, et prennent le nom livré.

**Cas particulier `RefAcademie`** (module `base_school_french`, table `ref_academies`) : `code` (Chaîne, requis, unique, code BCN de l'académie en deux chiffres, celui de `PARAMETRES/UAJ/ACADEMIE/CODE` du flux STS-web) et `name` (Chaîne, requis). La nomenclature est **livrée** : `base_school_french/data/ref_academies.json`, les 34 académies en vigueur (de 01 Paris à 70 Normandie, Caen et Rouen ayant fusionné en 2020), avec leur nom usuel, qui suit le fichier à chaque version du module (`"update": true`, livrée en 1.3.0).

**Cas particulier `RefDepartement`** (module `base_school_french`, table `ref_departments`, depuis 1.4.0) : `code` (Chaîne, requis, unique, code INSEE du département : « 75 », « 2A », « 971 »), `name` (Chaîne, requis) et `academie_id` (Clé étrangère requise vers **RefAcademie**, `RESTRICT`). Une académie regroupe des départements entiers : chaque département relève d'une seule académie (vérifié sur l'annuaire de l'Éducation nationale, 68 549 établissements). Nomenclature **livrée** : `base_school_french/data/ref_departments.json`, les 101 départements et six collectivités d'outre-mer (975 Saint-Pierre-et-Miquelon, 977 Saint-Barthélemy, 978 Saint-Martin, 986 Wallis-et-Futuna, 987 Polynésie française, 988 Nouvelle-Calédonie), qui suit le fichier à chaque version du module.

**Académie d'un établissement : lue sur sa ville.** Avec `base_school_french`, une ville porte en plus `department_id` (Clé étrangère optionnelle vers **RefDepartement**, `SET NULL`), **calculé et stocké, en lecture seule** — et, en champ lié, l'académie de ce département. Le département n'est calculé que pour une ville de **France** (pays de code `FR`) : d'après son **code INSEE**, toujours exact (deux premiers caractères, trois en outre-mer), à défaut d'après son **code postal** (deux premiers chiffres, trois en outre-mer ; pour la Corse, 2A en dessous de 20200, 2B au-delà) ; toute autre ville, ou une ville sans pays, n'en a pas. Le code postal se trompe pour quelques communes desservies depuis le département voisin et pour des codes CEDEX : les 39 couples commune + code postal que l'annuaire de l'Éducation nationale fait connaître sont **livrés** avec leur code INSEE (`data/ref_cities.json`, clé nom + code postal, `"update": true`). **La France est le pays par défaut d'une ville** avec ce module : dans le formulaire, et pour une ville créée sans pays par un import (STS-web, SIECLE) ; un pays vidé à la main reste vide. `School.academie_id` est un **champ lié** (ville → département → académie), en lecture seule : l'import STS-web ne l'écrit plus (la balise `ACADEMIE` du flux est ignorée) et un établissement sans commune n'a pas d'académie. Les imports retrouvent une ville par son nom et son code postal, nom comparé sans accents ni casse (`RefCity.find_by_name_zip` : « SAINT-MARTIN » retrouve la ville livrée « Saint-Martin »). **Mise à niveau 1.4.0** : la colonne `schools.academie_id` est supprimée ; les villes existantes qui correspondent à une ville livrée en prennent le nom ; les villes sans pays reçoivent la France, puis toutes leur département (`hooks.complete_french_cities`, joué aussi à l'installation du module sur une base qui a déjà des villes).

**Cas particulier `RefCity`** : `name` (Chaîne, requis), `country_id` (Clé étrangère optionnelle vers **RefCountry**, `RESTRICT`), `zip_code` (Chaîne optionnelle, un seul code postal par ville). **Contrainte d'intégrité** : le couple (`name`, `zip_code`) doit être unique dans la base — règle tenue par la base de données (`uq_ref_cities_name_zip_code`, architecture.md § 5.K), message « Une ville du même nom avec le même code postal existe déjà. » (il citait le nom et le code postal ; une violation reconnue par la base ne les connaît plus). **Une ville sans code postal n'est pas contrôlée** (deux valeurs vides sont distinctes pour la base) : c'est le cas des arrondissements de Paris créés par l'import SIECLE à partir du seul code INSEE, tous nommés « PARIS » ; l'import cherche d'abord la commune par son code INSEE et n'en crée donc pas de doublon. Avec `base_school_french`, la règle est la même : le code INSEE n'y entre plus (avant le 2026-12-30, deux homonymes au même code postal n'étaient des doublons que de même code INSEE, et deux villes sans code postal de même nom et même code INSEE l'étaient).

### 3ter. Volumes horaires annexes de l'enseignant (`teacher_*`)
Six objets de liaison, tous construits sur le même gabarit : `id`, `teacher_id` (Clé étrangère, `CASCADE` — supprimé automatiquement à la suppression de l'enseignant), un champ de référence (Clé étrangère, `RESTRICT` — la suppression de la référence est bloquée tant qu'une ligne l'utilise), `duration_minutes` (Entier, défaut `0`) :

| Objet | Champ de référence |
|---|---|
| `TeacherAra` | `ref_ara_id` → **RefAra** |
| `TeacherAre` | `ref_are_id` → **RefAre** |
| `TeacherDiscipline` | `discipline_id` → **Discipline** |
| `TeacherParticularMission` | `ref_particular_mission_id` → **RefParticularMission** |
| `TeacherPacteMission` | `ref_pacte_mission_id` → **RefPacteMission** |
| `TeacherOtherSchool` | `ref_external_school_id` → **RefExternalSchool** |

`TeacherDiscipline` est indépendant du lien `Teacher.subject_ids` (matières enseignées) — il permet de suivre un volume horaire par discipline distinct de l'affectation pédagogique aux matières.

### 3quater. RefGrade (Niveau de formation)
Nomenclature nationale des niveaux de formation (ex: 6ème, 5ème, ..., Terminale), seedée dans toute base de production (`init_db.py`, au même titre que `STANDARD_TIMESLOT_DURATION` — contrairement aux tables `ref_*` RH du §3bis, laissées vides). Sert de **frontière de mutualisation de l'effectif réduit** entre `Service` de `MEF` différents (voir « Mutualisation de l'effectif réduit » plus bas) : deux MEF différents peuvent mutualiser un groupe à effectif réduit dès lors qu'ils portent le même niveau (ex: MEF Général et MEF SEGPA de 6ème, cf. point 3 ci-dessous) — jamais entre deux niveaux différents.
*   `id` : Clé primaire (Entier)
*   `name` : Libellé du niveau (Chaîne, unique, e.g. "6EME", "TERMINALE")
*   `sequence` : **Ordre** du niveau dans la scolarité (Entier, croissant ; 2026-12-31). C'est l'ordre naturel des niveaux : celui de leur liste, et celui de tout lien vers un niveau trié ou regroupé (colonnes d'un tableau croisé rangées par niveau, groupes d'une liste regroupée par niveau) — 6EME avant TERMINALE, et non l'ordre alphabétique (1ERE, 2NDE, 3EME…). Le référentiel livré va de 10 (6EME) à 70 (TERMINALE) ; un niveau créé sans ordre se range après les autres (le plus grand ordre + 10) ; la mise à niveau 1.18.0 de `base_school` range les niveaux existants dans leur ordre de création.
*   `specialty_choice_limit` : Plafond de vœux de spécialité pour ce niveau (Entier optionnel, `NULL` = niveau non concerné par les enseignements de spécialité) — 3 en Première, 2 en Terminale selon le référentiel officiel. Voir **StudentSpecialtyChoice** (6quater) et `architecture.md` §21.
*   **Suppression protégée** : `RESTRICT` — un `RefGrade` référencé par au moins un `MEF` ne peut pas être supprimé (garde-fou générique piloté par le schéma, voir `architecture.md` §15.H).

### 3quinquies. TeacherGradePreference (Préférences d'affectation par niveau)
Préférences d'un professeur pour un niveau de formation donné — priorité d'affectation et plafond optionnel de classes distinctes — consommées par l'algorithme d'affectation automatique des besoins aux professeurs (voir « Affectation automatique des besoins aux professeurs » plus bas et `architecture.md` §20). Une ligne par couple (`teacher_id`, `ref_grade_id`), générée automatiquement à la création de l'un ou l'autre (voir « Cascade de création » ci-dessous) — même patron que MEFService/MefDivision → Service (voir 4bis).
*   `id` : Clé primaire (Entier)
*   `teacher_id` : Clé étrangère vers **Teacher** (Entier, relation N-à-1, `CASCADE`)
*   `ref_grade_id` : Clé étrangère vers **RefGrade** (Entier, relation N-à-1, `CASCADE`)
*   `priority` : Priorité d'affectation sur ce niveau (Entier, 1 à 5, défaut `2`) — 1 = à affecter en priorité, 5 = en dernier ; plusieurs niveaux peuvent partager la même priorité.
*   `max_class_count` : Nombre maximum de classes distinctes de ce niveau que le professeur souhaite porter (Entier optionnel, défaut vide = aucun plafond).
*   **Contrainte d'intégrité** : le couple (`teacher_id`, `ref_grade_id`) doit être unique dans la base.

> **Cascade de création** (même patron que MEFService/MefDivision → Service, voir `architecture.md` §15.G) : créer un `Teacher` génère automatiquement une ligne `TeacherGradePreference` (priorité 2, aucun plafond) pour chaque `RefGrade` déjà existant ; créer un `RefGrade` génère symétriquement une ligne pour chaque `Teacher` déjà existant. Le seed (`init_db.py`/`init_demo.py`), insérant en SQL brut, ne passe jamais par `create()` — la cascade ne s'y déclenche donc pas ; `init_demo.py` reproduit à la main le produit cartésien professeurs × niveaux qu'elle aurait généré.

### 4. MEF (Module Élémentaire de Formation / Niveau de formation)
Représente une formation ou un niveau d'enseignement réglementaire national défini par le ministère (ex: "Troisième Générale", "Seconde Générale et Technologique", "Première Spécialité"). C'est le socle technique indispensable pour l'import de la structure depuis STSWEB et pour calculer les dotations horaires globales.

Le MEF est un concept structurant pour :
1. **L'intégration nationale** : Il porte le code national obligatoire à 11 chiffres requis pour l'exportation réglementaire de rentrée vers STSWEB/SIECLE.
2. **Le calcul automatique des besoins** : En modifiant les services d'un MEF, le planificateur met à jour instantanément les besoins de l'ensemble des classes associées, évitant de ressaisir les matières et volumes horaires classe par classe.
3. **La gestion des structures composites** : Il permet de distinguer les élèves de formations différentes réunis au sein d'une même classe physique (ex: double-niveau ou classe de 3ème réunissant des élèves de MEF Général et MEF SEGPA).

*   `id` : Clé primaire (Entier)
*   `school_id` : Clé étrangère vers la **School** concernée (Entier, relation N-à-1)
*   `code_national` : Code national unique standardisé sur 11 caractères (Chaîne, e.g. "20310010110" pour une 3ème Générale)
*   `name` : Libellé complet de la formation (Chaîne, e.g. "Troisième Générale")
*   `ref_grade_id` : Clé étrangère **obligatoire** vers le **RefGrade** (niveau) de ce MEF (Entier, relation N-à-1, `RESTRICT`, voir 3quater) — frontière de mutualisation de l'effectif réduit entre MEF différents.
*   `forecast_student_count` : Nombre prévisionnel d'élèves affectés à cette formation dans l'établissement (Entier)
*   `max_students_per_class` : Limite conseillée ou réglementaire d'élèves par division (Entier, ex: `30` pour le collège, `35` pour le lycée)
*   *Relations (1-à-N)* : `mef_services` (Liste des dotations d'heures réglementaires par matière pour ce niveau), `division_links` (Liste des **MefDivision** rattachant ce MEF à une ou plusieurs classes)

### 4bis. MEFService (Service standard de formation)
Gabarit réglementaire d'enseignement lié à un MEF. Il sert de « patron » pour générer un **Service** (opérationnel) par classe (`Division`) associée au MEF, évitant la saisie manuelle répétitive pour chaque classe. La propagation entre `MEFService` et `Service` ne va que dans un sens : le gabarit donne ses valeurs à ses `Service` à la création, puis **propage ses modifications champ par champ** sans écraser les retouches locales (voir ci-dessous) ; modifier un `Service` n'impacte jamais son `MEFService` d'origine.

> **Génération automatique (création)** : la création d'un `MEFService` génère automatiquement un `Service` pour chaque `MefDivision` déjà rattachée à son MEF ; symétriquement, la création d'un `MefDivision` génère automatiquement un `Service` pour chaque `MEFService` déjà existant de son MEF (voir `Service.generate_from_mef_service`).

> **Ligne sans service par classe (`generates_class_services`, « Service par classe », 2026-12-30)** : une ligne de MEF à « non » ne génère **aucun** service de classe — ni pour les classes déjà rattachées, ni pour une classe rattachée plus tard. C'est le cas d'une spécialité enseignée en groupes : ses services sont des services de groupe, créés par « Créer les groupes » (écran « Groupes de spécialité »), qui met la ligne à « non ». Passer une ligne à « non » **met à 0 h** ses services de classe déjà créés (module `timetable_preparation`, qui porte les durées) : ils restent, grisés, et ne comptent plus nulle part (même règle qu'un enseignement non ouvert, voir « Menu de la pré-rentrée ») ; « Réinitialiser depuis le MEF » les rétablit. Repasser la ligne à « oui » ne crée rien d'office. EDT garde au contraire les services de classe d'une spécialité et les désactive avant de générer les cours (fiche 393 d'Index).

> **Propagation champ par champ (modification, 2026-12-30)** : quand un `MEFService` est modifié, **seuls les champs miroirs dont la valeur a changé** sont recopiés, et chacun **seulement sur les `Service` où ce champ vaut encore l'ancienne valeur du gabarit**. Un champ retouché dans une classe garde la retouche ; les autres champs de ce même service suivent le gabarit. Exemple : la 3e D a pris « Lettres modernes » comme discipline de français ; passer le français du MEF de 4h à 4h30 la fait passer à 4h30, et elle reste en « Lettres modernes ». Une modification sans rapport avec les champs miroirs (l'effectif attendu, par exemple) ne touche aucun service — le découpage retouché d'un service n'est donc plus régénéré pour rien. Comme EDT (proposition_pre_rentree.md, décision 1). Remplace la « propagation forcée » d'avant cette date, qui réécrasait tous les champs miroirs de tous les services à chaque modification.
> - **Alignements** : les services d'un même alignement partagent leur découpage (voir « Alignement » plus bas). Une **durée** n'est donc recopiée que sur **tout** l'alignement ou sur **aucun** de ses services : aucun si l'un d'eux l'a retouchée, ou si l'alignement compte des services d'une autre ligne de MEF.
> - **Effectif réduit** : `reduced_group_student_count` n'est pas un champ miroir (lu en direct sur le gabarit) ; quand il change, les répartitions en effectif réduit de tous les services du gabarit sont recalculées.
> - **Suivi** : la ligne de MEF affiche le nombre de ses services qui s'en écartent (`diverging_service_count`, « Services retouchés »), et chaque service l'indicateur `is_synced_with_mef_service` (« Conforme au MEF »).
> - **Réinitialiser depuis le MEF** : action groupée sur une sélection de services (Services par classe, Tous les services (alignements)), qui leur redonne toutes les valeurs de leur gabarit ; seul moyen de défaire une retouche d'un coup.
> - `student_count` n'est jamais propagé (voir ci-dessous).

> **Suppression en cascade** : supprimer un `MEFService` supprime aussi tous les `Service` (et leurs `ServiceRepartition`) générés à partir de lui. Un `Service` référence toujours un `MEFService` (voir 4quinquies) — il ne peut donc jamais y avoir de `Service` orphelin après cette suppression.

> **Unicité `(mef_id, subject_id)`** : un seul `MEFService` par couple MEF/matière — condition nécessaire à la recherche "find-or-create" du wizard de génération des groupes de spécialité (voir `architecture.md` §21), qui réutilise le `MEFService` existant plutôt que d'en créer un doublon.
*   `id` : Clé primaire (Entier)
*   `mef_id` : Clé étrangère vers le **MEF** parent (Entier, relation 1-à-N)
*   `ref_grade_id` : Niveau du MEF d'origine (Entier, related field en lecture seule dérivé de `mef_id.ref_grade_id`)
*   `subject_id` : Clé étrangère vers la **Subject** (Matière) enseignée (Entier, relation N-à-1)
*   `discipline_id` : Clé étrangère **obligatoire** vers la **Discipline** (Entier, relation N-à-1) — peut diverger du `discipline_id` par défaut de la matière, pour une déclaration budgétaire différente du rattachement pédagogique usuel, mais ne peut jamais être vide (voir « Discipline obligatoire partout » plus bas — le TRMD ne doit jamais gérer de ligne "Sans discipline"). Si omis à la création, dérivé automatiquement de `Subject.discipline_id`.
*   `election_method_id` : Clé étrangère optionnelle vers une **ElectionMethod** (Entier, ex: classification réglementaire/export STSWEB)
*   `student_count` : Effectif attendu par division (Entier). Sert de valeur par défaut copiée dans chaque `Service` généré ; n'est volontairement pas comparé par `is_synced_with_mef_service` sur `Service`, l'effectif réel divergeant naturellement d'une division à l'autre.
*   `weighting_coefficient_id` : Clé étrangère vers **RefWeightingCoefficient** (Entier, défaut `1` = `1.00`) — pondération de type HSA/HP, et non un flottant libre (voir plus bas « Nomenclatures fermées »). Distinct de `Subject.pedagogic_weight`, qui sert lui à l'équilibrage de la grille par le solveur.
*   `weekly_duration_full_class_minutes` : Durée hebdomadaire en classe entière, en minutes (Entier, affiché en heures côté IHM)
*   `weekly_duration_reduced_minutes` : Durée hebdomadaire en effectif réduit, en minutes (Entier, mêmes règles)
*   `weekly_duration_split_minutes` : Durée hebdomadaire en effectif dédoublé, en minutes (Entier, mêmes règles)
*   `reduced_group_student_count` : Nombre d'élèves concernés par l'effectif réduit sur ce service (Entier)
*   `total_weekly_duration_minutes` : Durée hebdomadaire totale (Entier, propriété calculée non stockée) = somme des trois durées précédentes
*   *Relations (1-à-N)* : `services` (Liste des **Service** générés à partir de ce gabarit)

> **Note historique** : `weekly_hours` (volume horaire unique) et `is_divided` (booléen) ont été remplacés par cette décomposition en trois types de comptage, un même volume horaire pouvant se répartir différemment entre classe entière, effectif réduit et effectif dédoublé (ex: 2h30 = 2h en classe entière + 30min en effectif dédoublé).

### 4ter. Division (Classe)
*   `id` : Clé primaire (Entier)
*   `school_id` : Clé étrangère vers la **School** à laquelle la classe appartient (Entier, relation N-à-1)
*   `code` : Code unique de la classe (Chaîne, e.g. "3EME_A")
*   `name` : Libellé de la classe (Chaîne, e.g. "Troisième A")
*   `student_count` : Nombre total d'élèves de la classe (Entier)
*   `color` : Code couleur d'affichage (Chaîne)
*   `main_teacher_id` : Clé étrangère optionnelle vers le **Teacher** professeur principal (Entier, relation N-à-1, `SET NULL`)
*   *Relations (1-à-N)* : `mef_links` (Liste des **MefDivision** rattachant cette classe à un ou plusieurs MEF — voir ci-dessous), `partitions`, `courses`
*   `mefs` : Raccourci en lecture seule vers les **MEF** liés (Relation N-à-N traversant `mef_links`, `viewonly`). La gestion réelle du lien passe par `mef_links`/`MefDivision`, pas par ce raccourci.
*   `services` : Raccourci en lecture seule vers tous les **Service** de tous les MEF liés à cette classe (Relation N-à-N traversant `Division → MefDivision → Service` en un seul saut, `viewonly`). Permet d'afficher tous les services d'une classe indépendamment du nombre de MEF auxquels elle est rattachée.
*   `total_forecast_student_count` : Effectif prévisionnel total de la classe (Entier, champ calculé **stocké**, recalculé à chaque écriture d'un lien MEF–classe) = somme des `forecast_student_count` de tous les `mef_links`
*   `total_computed_student_count` : Effectif calculé total de la classe (Entier, champ calculé **stocké**, recalculé quand un élève entre dans la classe, en sort ou change de MEF) = somme des `computed_student_count` de tous les `mef_links`, c'est-à-dire tous les élèves de la classe (le MEF d'un élève est toujours un des MEF de sa classe). Zéro : « Classes sans élève » du tableau de bord. Les deux effectifs se trient, se filtrent et se regroupent dans la liste des classes, et comptent tous les élèves, quels que soient les droits de lecture de l'utilisateur (`architecture.md` § 5.I).
*   `ref_grade_id` : Niveau de la classe (lien vers `RefGrade`, champ calculé **stocké**, 2026-12-31) = le niveau de ses MEF quand ils sont tous du même niveau ; vide pour une classe sans MEF ou dont les MEF sont de niveaux différents (classe à plusieurs niveaux : rien ne l'interdit). Lecture seule ; il sert à regrouper la liste des classes par niveau (Pré-rentrée › Besoins › Services par classe, regroupée par niveau par défaut), comme celle des MEF.

### 4quater. MefDivision (Effectif MEF / Division)
Objet de liaison porté par la relation N-à-N entre **MEF** et **Division**. Une classe physique peut réunir des élèves de plusieurs MEF différents (ex: double-niveau, ou classe de 3ème réunissant des élèves de MEF Général et MEF SEGPA) ; chaque couple (MEF, Division) possède donc son propre effectif attendu.
*   `id` : Clé primaire (Entier)
*   `mef_id` : Clé étrangère vers le **MEF** concerné (Entier, relation N-à-1)
*   `division_id` : Clé étrangère vers la **Division** concernée (Entier, relation N-à-1)
*   `forecast_student_count` : Effectif prévu pour ce couple MEF/Division, saisi manuellement par le planificateur (Entier)
*   `computed_student_count` : Effectif réellement affecté, calculé automatiquement en comptant les **Student** partageant à la fois cette division (`division_id`) et ce MEF (`mef_id`) — champ calculé **stocké**, recalculé à chaque écriture d'un élève (`architecture.md` § 5.I). Sur une division composite (double-niveau), chaque `MefDivision` ne compte donc que les élèves de son propre MEF.
*   `display_name` : Libellé d'affichage composite (Chaîne, ex: "6EME GENERALE - 6ème A") = `"{nom du MEF} - {nom de la Division}"`

> **Suppression bloquée si un Service en dépend encore** (comportement confirmé explicitement, par opposition à une suppression en cascade) : contrairement à `MEFService` (suppression en cascade, voir 4bis), supprimer un `MefDivision` ne supprime jamais les `Service` qui le référencent — leur `mef_division_id` est mis à `NULL`. Si un `Service` ainsi affecté ne dispose d'aucun `group_id` de repli, il se retrouverait sans aucune structure (violation de l'exclusivité de structure, voir 4quinquies), donc la suppression du `MefDivision` est **refusée** tant que ce cas se présente. Choix délibéré : `MefDivision` représente une classe réelle (potentiellement déjà porteuse de professeurs assignés, de répartitions et de cours placés), au rayon d'action de suppression plus large et plus risqué que celui d'un gabarit `MEFService` encore en cours de paramétrage — on préfère forcer un traitement explicite (supprimer le `Service` ou lui donner un `Group` de repli) plutôt que de risquer une perte de configuration accidentelle en cascade.

### 4quinquies. Service (Service opérationnel)
L'affectation réelle qui lie une structure (Division via **MefDivision**, ou **Group**), un ou plusieurs professeurs, et une matière. Toujours généré à partir d'un **MEFService** (un `Service` par Division associée au MEF), jamais créé ni supprimé directement — uniquement via la propagation MEFService/MefDivision (voir 4bis) — mais librement modifiable ensuite sans impact sur son gabarit d'origine, la propagation MEFService → Service étant à sens unique. **L'IHM ne propose ni création ni suppression directe d'un `Service`** ; seule l'édition de ses champs reste possible.
*   `id` : Clé primaire (Entier)
*   `mef_service_id` : Clé étrangère **obligatoire** vers le **MEFService** d'origine (Entier, relation N-à-1) — un `Service` sans gabarit réglementaire n'est pas permis.
*   `mef_division_id` : Clé étrangère optionnelle vers un **MefDivision** (Entier, relation N-à-1). Mutuellement exclusif avec `group_id` — un service cible soit une Division (via son lien MEF), soit un Groupe, jamais les deux, jamais aucun des deux.
*   `division_id` : Division ciblée (Entier, propriété calculée non stockée, dérivée de `mef_division_id.division_id`)
*   `mef_id` : MEF ciblé (Entier, propriété calculée non stockée, dérivée de `mef_division_id.mef_id`)
*   `ref_grade_id` : Niveau du MEFService d'origine (Entier, related field en lecture seule dérivé de `mef_service_id.ref_grade_id`, lui-même dérivé du MEF) — frontière de mutualisation de l'effectif réduit (voir « Mutualisation de l'effectif réduit » plus bas).
*   `school_id` : Établissement du MEF d'origine (Entier, related field en lecture seule dérivé de `mef_service_id.school_id`, lui-même dérivé du MEF ; 2026-12-31) — pour filtrer ou regrouper les services par établissement (filtre personnalisé, tableau croisé).
*   `group_id` : Clé étrangère optionnelle vers un **Group** (Entier, relation N-à-1)
*   `subject_id` : Clé étrangère vers la **Subject** enseignée (Entier, relation N-à-1). Copiée du MEFService à la génération, éditable ensuite.
*   `discipline_id`, `election_method_id`, `student_count`, `weighting_coefficient_id`, `weekly_duration_full_class_minutes`, `weekly_duration_reduced_minutes`, `weekly_duration_split_minutes`, `total_weekly_duration_minutes` : mêmes définitions que sur **MEFService** (voir 4bis), copiées à la génération puis librement éditables. `discipline_id` obligatoire, comme sur MEFService.
*   `reduced_group_student_count` : **N'est plus un champ propre au Service** — related field en lecture seule vers `mef_service_id.reduced_group_student_count` (Entier). Le nombre d'élèves en effectif réduit n'est modifiable QUE sur le MEFService, jamais localement sur un Service généré — élimine ce champ de toute divergence possible.
*   `alignment_id` : Clé étrangère optionnelle vers un **Alignment** (Entier, relation N-à-1)
*   `teachers_locked` : Verrouillage explicite pour l'algorithme d'affectation automatique des besoins aux professeurs (Booléen, défaut `False`, voir `architecture.md` §20) — quand `True`, l'algorithme n'écrit jamais dans `teacher_ids` pour cette ligne, qu'elle soit vide ou déjà pourvue (couvre aussi le verrouillage partiel d'un co-enseignement). Purement une consigne pour cet algorithme précis — n'empêche pas une édition manuelle de `teacher_ids` via l'IHM/l'API.
*   *Relations (N-à-N)* : `teacher_ids` (Professeur(s) affecté(s) à ce service — plusieurs en cas de co-enseignement)
*   *Relations (1-à-N)* : `repartitions` (Liste des **ServiceRepartition** décomposant ce service — voir ci-dessous)
*   `is_synced_with_mef_service` : Indicateur de dérive (Booléen, propriété calculée non stockée). Compare `subject_id`, `discipline_id`, `weighting_coefficient_id`, `election_method_id` et les trois durées hebdomadaires du service à son `MEFService` d'origine (`reduced_group_student_count` en est exclu depuis qu'il n'est plus un champ mirroré mais une lecture directe — il ne peut plus diverger). La dérive est **durable** : une modification ultérieure du `MEFService` ne recopie un champ que sur les services où il n'a pas été retouché (voir 4bis, « Propagation champ par champ »). Affiché dans Services par classe (colonne « Conforme au MEF ») ; l'action « Réinitialiser depuis le MEF » remet le service aux valeurs de son gabarit.

> **Contraintes d'intégrité de Service :**
> - **Gabarit obligatoire :** `mef_service_id` doit toujours être renseigné — un `Service` sans `MEFService` d'origine n'est pas permis (voir aussi « L'IHM ne propose ni création ni suppression directe » ci-dessus).
> - **Exclusivité de structure :** `mef_division_id` et `group_id` ne peuvent pas être renseignés simultanément, et l'un des deux est obligatoire.
> - **Cohérence MEF :** Si `mef_division_id` est renseigné, il doit porter sur le même MEF que `mef_service_id` (`mef_service.mef_id == mef_division.mef_id`).
> - **Unicité du couple MEFService/MefDivision :** il ne peut exister qu'un seul `Service` par couple (`mef_service_id`, `mef_division_id`) — empêche la création d'un doublon en plus de celui déjà généré automatiquement.
> - **Homogénéité d'alignement :** Un service ne peut rejoindre un `Alignment`, ni voir ses `ServiceRepartition` modifiées ensuite, que si l'ensemble de ses lignes de répartition reste strictement identique à celui des autres services du même alignement (voir Alignment ci-dessous).

### 4sexies. ServiceRepartition (Ligne de répartition)
Décompose un `Service` en occurrences de créneaux hebdomadaires, servant de patron à la génération des `Course`. Un service de 2h30 peut par exemple se décomposer en 2 lignes : 2 occurrences d'1h chaque semaine, et 1 occurrence d'1h une semaine sur deux.
*   `id` : Clé primaire (Entier)
*   `service_id` : Clé étrangère vers le **Service** parent (Entier, relation 1-à-N)
*   `mef_service_id` : MEFService d'origine (Entier, related field en lecture seule dérivé de `service_id.mef_service_id`)
*   `occurrence_count` : Nombre de séances **par élève** générées par cette ligne chaque semaine (Entier, ex: `2`) — depuis la séparation avec `group_count` ci-dessous, ne représente plus le nombre de `Course` à générer (voir `group_count`).
*   `group_count` : Nombre de **groupes parallèles** nécessaires pour délivrer cette ligne (Entier, calculé et stocké) — `1` pour `FULL_CLASS`, `2` pour `SPLIT` (fixe : deux demi-classes sont toujours deux cours parallèles avec deux professeurs distincts, jamais fusionnées), variable pour `REDUCED` (voir « Mutualisation de l'effectif réduit » ci-dessous). Le nombre réel de `Course` générés par cette ligne est `occurrence_count × group_count`.
*   `duration_minutes` : Durée de chaque occurrence (Entier, doit être un multiple exact du créneau standard de l'établissement — même validation que `Course.duration_minutes`)
*   `periodicity` : Périodicité (Enum : `WEEKLY` chaque semaine, `BIWEEKLY` une semaine sur deux). Une ligne `BIWEEKLY` ne précise pas encore si l'occurrence tombera en semaine A ou B — ce choix se fait à la génération du `Course` (`week_type`).
*   `raw_need_weekly_duration_minutes` : Besoin brut en heures-professeur hebdomadaires de cette ligne (Entier, calculé et stocké) = `occurrence_count × duration_minutes × (0.5 si BIWEEKLY sinon 1) × group_count`. Consommé par le TRMD (voir plus bas).
*   `weighted_need_weekly_duration_minutes` : Besoin pondéré (Entier, calculé et stocké) = `raw_need_weekly_duration_minutes × ` la valeur pointée par `Service.weighting_coefficient_id`.
*   `shared_divisions` : Divisions avec lesquelles cette ligne (uniquement si `group_type=REDUCED`) mutualise son effectif réduit (Relation N-à-N, calculée et stockée, **jamais éditée manuellement** — voir « Mutualisation de l'effectif réduit »).
*   `name` : Nom d'affichage calculé et stocké en base (Chaîne, ex: `2x1h(H)` ou `1x1h30(Q)`), recalculé automatiquement à chaque création/modification à partir de `occurrence_count`, de `duration_minutes` (converti en heures via l'utilitaire générique `minutes_to_hours` — heure non paddée, minutes omises si nombre exact d'heures) et de `periodicity` (`H` pour hebdomadaire, `Q` pour quinzaine)

### Synchronisation Service ↔ ServiceRepartition

Synchronisation entre les objets Service et ServiceRepartition, dans les deux sens.

Synchronisation dans le sens Service ==> ServiceRepartition :
-------------------------------------------------------------
Si je change la valeur de weekly_duration_full_class_minutes :
	return generate_repartitionService(service_id, group_type='FULL_CLASS', target_weekly_duration=weekly_duration_full_class_minutes, group_count=1)

Si je change la valeur de weekly_duration_split_minutes :
	return generate_repartitionService(service_id, group_type='SPLIT', target_weekly_duration=weekly_duration_split_minutes, group_count=2)

Si je change la valeur de weekly_duration_reduced_minutes, student_count, reduced_group_student_count, ou l'alignment_id du service :
	pool = reduced_pool_services(service_id)  # voir « Mutualisation de l'effectif réduit »
	pool_student_count = student_count + somme(student_count des services du pool)
	groups_need = 1 si reduced_group_student_count vide, sinon ceil(pool_student_count / reduced_group_student_count)
	return generate_repartitionService(service_id, group_type='REDUCED', target_weekly_duration=weekly_duration_reduced_minutes, group_count=groups_need, shared_divisions=[divisions du pool])
	# propagé récursivement (garde de réentrance) à chaque service du pool : leur group_count/shared_divisions dépendent aussi de ce même pool.


def generate_repartitionService(service_id, group_type, target_weekly_duration, group_count, shared_divisions=[]):
	- On supprime les ServiceRepartition de type group_type liés à ce service_id
	- Si target_weekly_duration > 0 : # on regénère les ServiceRepartition
		nombre_cours_heures_pleine = target_weekly_duration // 60
		reste = target_weekly_duration %% 60
		Si reste > 0 :
			Si nombre_cours_heures_pleine > 0 :
				créer un ServiceRepartition : service_id=service_id, group_type=group_type, periodicity=WEEKLY, duration_minutes=60+reste, occurrence_count=1, group_count=group_count, shared_divisions=shared_divisions
				nombre_cours_heures_pleine -= 1
			Sinon :
				créer un ServiceRepartition : service_id=service_id, group_type=group_type, periodicity=WEEKLY, duration_minutes=reste, occurrence_count=1, group_count=group_count, shared_divisions=shared_divisions

		Si nombre_cours_heures_pleine > 0 :
			créer un ServiceRepartition : service_id=service_id, group_type=group_type, periodicity=WEEKLY, duration_minutes=60, occurrence_count=nombre_cours_heures_pleine, group_count=group_count, shared_divisions=shared_divisions

FULL_CLASS et SPLIT ont un group_count fixe (1 et 2), imposé même sur une ligne créée/éditée directement hors de cette synchronisation (édition en ligne du tableau de répartitions).


Synchronisation dans le sens ServiceRepartition ==> Service :
-------------------------------------------------------------
Si je supprime, crée ou modifie un objet ServiceRepartition, on actualise les valeurs de l'objet Service lié — formule désormais UNIFORME pour les 3 group_type (plus de division par un nombre de groupes, ni de validation de divisibilité : occurrence_count et group_count varient indépendamment) :
	tmp_weekly_duration_full_class_minutes = 0
	tmp_weekly_duration_split_minutes = 0
	tmp_weekly_duration_reduced_minutes = 0

	for repartition in ServiceRepartition_ids :
		inverse_periodicity_multiple = 0.5 si periodicity==BIWEEKLY sinon 1
		tmp_weekly_duration_<group_type> += duration_minutes * occurrence_count * inverse_periodicity_multiple

	Service.weekly_duration_full_class_minutes = tmp_weekly_duration_full_class_minutes
	Service.weekly_duration_split_minutes = tmp_weekly_duration_split_minutes
	Service.weekly_duration_reduced_minutes = tmp_weekly_duration_reduced_minutes

### Mutualisation de l'effectif réduit (`reduced_pool_services`)

Le nombre de groupes réduits nécessaires pour un Service peut dépendre de l'effectif d'AUTRES Service, quand plusieurs classes/divisions mutualisent le même effectif réduit (ex: une option rare partagée entre deux classes, ou entre deux MEF d'un même niveau — ex: MEF Général et MEF SEGPA de 6ème). Le "pool" d'un Service (les autres Service avec lesquels il mutualise) dépend du paramètre système `MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT` (Booléen texte `"true"`/`"false"`, défaut `"false"`) :

*   Si `"true"` : le pool = tous les Service ayant la même discipline_id ET le même niveau (`ref_grade_id` identique, voir 3quater), indépendamment de tout Alignment et de leur MEF respectif.
*   Si `"false"` (défaut) : le pool = les Service du même Alignment que ce Service, partageant la même subject_id (matière) ET le même niveau (`ref_grade_id`).

Dans les deux cas : **jamais de mutualisation entre deux NIVEAUX différents** (`ref_grade_id` différent), même entre services alignés ou du même MEF — en revanche, deux services de **MEF différents** peuvent mutualiser dès lors qu'ils portent le même niveau (c'est précisément le rôle de `RefGrade`, distinct d'une frontière par MEF). Seuls les Service utilisant eux-mêmes l'effectif réduit (`weekly_duration_reduced_minutes > 0`) entrent dans un pool.

`ServiceRepartition.shared_divisions` (les divisions des autres membres du pool) et `group_count` sont recalculés pour CHAQUE membre du pool à chaque changement affectant l'un d'eux (garde de réentrance par ensemble d'ids, pour éviter la boucle infinie). Ce champ n'est **jamais saisi manuellement** dans l'IHM.

### 4septies. Alignment (Alignement / Barrette)
Regroupe plusieurs **Service** devant avoir lieu strictement au même moment (ex: barrette de LV2, groupes de spécialités). Tous les services d'un même alignement doivent partager un modèle de répartition rigoureusement identique (même ensemble de lignes `ServiceRepartition`) pour être alignables. Lorsqu'un alignement est rempli, un `Course` composé (`is_composed=True`) est généré par occurrence de répartition, avec une ligne de mapping par service aligné — décomposé selon le Mode 1 de `composition_mode.py` (un cours enfant par professeur).
*   `id` : Clé primaire (Entier)
*   `code` : Code unique (Chaîne, ex: `BARRETTE_LV2_3EME`)
*   `name` : Libellé (Chaîne, ex: `Barrette LV2 - Niveau 3ème`)
*   *Relations (1-à-N)* : `services` (Les **Service** membres de cet alignement)

### 4octies. SpecialtyGroupConfig (Seuil de groupe de spécialité)
Seuils de constitution des groupes de spécialité (réforme du lycée), pour un couple (**Subject**, **RefGrade**) — jamais par **MEF** : un établissement propose en général une seule offre de spécialités pour tous ses MEF d'un même niveau (voir `architecture.md` §21).
*   `id` : Clé primaire (Entier)
*   `subject_id` : Clé étrangère vers la **Subject** de spécialité (Entier, `CASCADE`) — doit obligatoirement être marquée `is_specialty=True`.
*   `ref_grade_id` : Clé étrangère vers le **RefGrade** concerné (Entier, `CASCADE`)
*   `max_students_per_group` : Effectif maximal accepté par groupe (Entier, obligatoire, strictement > 0)
*   `max_groups_count` : Nombre maximal de groupes acceptable (Entier optionnel, `NULL` = aucun plafond) — si le besoin calculé le dépasse, le nombre de groupes est plafonné et un avertissement explicite est renvoyé au wizard (jamais une troncature silencieuse).
*   **Contrainte d'intégrité** : le couple (`subject_id`, `ref_grade_id`) doit être unique dans la base.
*   *Champs calculés (non stockés), 2026-12-30* : `wish_count` (« Vœux » : élèves du niveau, par leur MEF, qui ont demandé la spécialité, avec ou sans classe) ; `groups_needed` (« Groupes nécessaires » : vœux ÷ effectif max, arrondi au-dessus, plafonné à `max_groups_count`) ; `unserved_wish_count` (« Vœux non servis » : vœux au-delà de groupes × effectif max, quand le plafond bloque) ; `group_weekly_duration_minutes` (« Horaire d'un groupe » : la ligne de MEF de la spécialité au niveau, la plus longue s'il y en a plusieurs, sinon 4h en Première et 6h en Terminale) ; `need_minutes` (« Besoin » : groupes nécessaires × horaire) ; `group_ids` (« Groupes créés » : les groupes qui portent un service de cette spécialité à ce niveau — le lien seuil → groupes passe par les services de groupe, sans champ sur le groupe ; affichés en loupe, le nombre puis leur liste au clic) ; `planned_group_sizes` (« Effectifs prévus » : l'effectif prévu de chaque groupe créé, « 30 · 30 · 30 »).

> **Écran « Pré-rentrée › 1. Besoins › Groupes de spécialité » (2026-12-30, remplace « Seuils de spécialité »)** : une liste pleine largeur, triée par niveau, d'une ligne par spécialité et par niveau — seuils modifiables dans la ligne (spécialité et niveau figés une fois la ligne enregistrée), vœux, groupes nécessaires, vœux non servis (ligne en rouge s'il y en a), besoin, groupes créés (loupe : leur liste, d'où ouvrir la fiche d'un groupe, dont l'effectif prévu reste modifiable), effectifs prévus, total du besoin en pied ; une ligne qui a des groupes, mais pas autant que de groupes nécessaires, est en orange (seuil changé depuis la création : relancer « Créer les groupes »). Jusqu'au 2026-12-31, un panneau de droite montrait les groupes de la ligne choisie : vide jusqu'à « Créer les groupes », il a été retiré au profit de la loupe. Menu Actions : **« Ajouter les spécialités demandées »**, offerte même sans sélection, crée une ligne pour chaque couple (spécialité, niveau) demandé par au moins un élève et qui n'en a pas, avec l'effectif max du réglage **Paramètres › Réglages › Pré-rentrée › « Effectif max. d'un groupe de spécialité par défaut »** (35 au départ). C'est le premier temps des groupes de spécialité (proposition_pre_rentree.md, décision 4) ; la création des groupes et la répartition des élèves sont décrites plus bas.

> **« Créer les groupes » (menu Actions de l'écran, sur les lignes sélectionnées, 2026-12-30)** : un assistant (« Prévisualiser », puis « Créer les groupes ») qui crée pour chaque ligne les groupes nécessaires, **vides** (aucune partie de classe : les élèves y entrent au second temps), chacun avec son **effectif prévu** (les vœux répartis au plus juste, jamais au-delà du seuil) et **un service de groupe**. Ces services sont rattachés à la ligne de MEF de la spécialité du MEF le plus demandé du niveau — créée au besoin avec l'horaire par défaut, et passée à « pas de service par classe » (§ 4bis), ce qui met ses services de classe existants à 0 h : le besoin compte dans le TRMD par les services de groupe dès la phase 1, jamais en double (constat C7). Ces groupes ne sont pas « générés par le système » : le nettoyage automatique des groupes sans partie de classe ne les efface pas. **Relancer remplace**, comme EDT : les groupes précédents de la ligne, leurs services, leurs cours (même placés) et leurs parties de classe disparaissent ; l'aperçu le dit (groupes remplacés, élèves retirés, cours retirés dont placés, avec les noms des cours placés).

### 5. ClassPart (Partie de classe)
Une composante élémentaire issue d'une partition de classe (ex : Demi-classe 1, Esp1, Latin).
*   `id` : Clé primaire (Entier)
*   `code` : Code unique (Chaîne, e.g. "3A_G1")
*   `name` : Libellé (Chaîne, e.g. "Groupe 1 (Demi-classe)")
*   `partition_id` : Clé étrangère vers la **Partition** parente (Entier, relation 1-à-N)
*   `student_count` : Nombre d'élèves de cette partie (Entier)

> **Suppression (Surcharge delete) :** Impossible de supprimer une `ClassPart` rattachée à au moins un `Course` "réel" (`is_composed = False`, directement ou via un `Group` qui la contient) — l'erreur retournée précise le nombre de cours concernés et leurs noms. Un cours composé PARENT qui la référence encore en transit (cascade de ressources enfant → parent, voir section **1. Course**) n'est PAS compté, même exclusion que pour le nettoyage automatique ci-dessous. Une `ClassPart` d'une `Partition` typée (`special_type`, voir 5bis) ne peut de plus jamais être ajoutée ni retirée manuellement — seul le retrait de la `Partition` entière l'emporte (composition).

### 5bis. Partition (Partition de classe)
Découpage logique disjoint des élèves d'une Division (ex : la partition "Langues" contient les parties Esp1, Esp2, All ; la partition "Demi-classe" contient G1, G2).
*   `id` : Clé primaire (Entier)
*   `code` : Code unique de la partition (Chaîne, e.g. "LV2", "AP", "OPTIONS")
*   `name` : Libellé de la partition (Chaîne, e.g. "Langue Vivante 2", "Accompagnement Personnalisé")
*   `division_id` : Clé étrangère vers la classe parente **Division** (Entier, relation 1-à-N)
*   `special_type` : Type spécial d'une partition entièrement générée et gérée par le système (Enum `PartitionSpecialType`, optionnel, `None` par défaut) :
    *   `HALF_ALPHA` : dédoublement en 2 parties fixes ("P1"/"P2").
    *   `HALF_GENDER` : répartition filles/garçons en 2 parties fixes ("Garçons"/"Filles").
    *   **Écriture système uniquement** : ce champ ne peut jamais être défini ni modifié depuis l'IHM/l'API — seul un point d'entrée interne (voir `find_or_create_partition` ci-dessous) peut l'attribuer.
    *   **Verrouillage structurel** : une `Partition` dont `special_type` n'est pas `None` ne peut plus être renommée (`name`/`code`), et ses `ClassPart` ne peuvent plus être ajoutées ni retirées manuellement (ni via `Partition.class_part_ids`, ni via `ClassPart.create`/`delete` direct) — sa structure (nombre et rôle fixes de ses parties) est entièrement gérée par le système. Seule la suppression de la `Partition` entière (composition, voir ci-dessous) échappe à ce verrou.
*   *Relations (1-à-N)* : `class_parts` (Les parties de classe qui composent cette partition)

> **Composition avec ClassPart :** Supprimer une `Partition` supprime automatiquement toutes ses `ClassPart` (relation de composition, `ondelete=CASCADE`) — y compris pour une `Partition` typée (`special_type`), le verrouillage structurel ci-dessus ne s'appliquant qu'au retrait MANUEL d'une partie isolée, jamais à la suppression de la partition qui la contient.

> **Résolution dynamique (`find_or_create_partition`, `backend/app/modules/base_school/models/group.py`) :** point d'entrée réutilisable (composition de cours, mais pas seulement) pour trouver ou créer, pour une Division donnée, la `Partition` correspondant à exactement UNE des trois stratégies mutuellement exclusives :
> - `subject_ids` (liste de matières) : réutilise la première `Partition` de cette Division dont les `ClassPart` couvrent AU MOINS ces matières (des matières supplémentaires sur la partition existante sont tolérées) ; sinon en crée une nouvelle (non typée), avec une `ClassPart` par matière (`is_system_generated=True`).
> - `special_type` : réutilise la `Partition` de cette Division déjà typée avec ce `special_type` ; sinon en crée une nouvelle avec ses deux `ClassPart` fixes (voir ci-dessus), `is_system_generated=True`.
> - `part_count` (nombre de parties) : réutilise la `Partition` de cette Division qui possède exactement ce nombre de `ClassPart` ; sinon en crée une nouvelle (non typée) avec N `ClassPart` (`is_system_generated=True`).

### 6. Group (Groupe)
Regroupement d'élèves (éventuellement à effectif variable) constitué par l'assemblage d'une ou plusieurs **ClassParts** (parties de classe) issues d'une ou plusieurs Divisions (ex : le groupe "Allemand LV2" associe la partie "All" de la 3ème A et la partie "All" de la 3ème B).
*   `id` : Clé primaire (Entier)
*   `name` : Identifiant du groupe (Chaîne, **unique**, 8 caractères maximum, e.g. "6GALL1")
*   `student_count` : Nombre total d'élèves participant au groupe (Entier)
*   `is_variable_size` : Indicateur si le groupe est à effectif variable en cours d'année (Booléen, par défaut `False`)
*   *Relations (N-à-N)* : `class_parts` (Les parties de classe composant ce groupe)

> [!IMPORTANT]
> **Le `name` du groupe EST son identifiant STS** : c'est lui qui part dans `GROUPE/@CODE` du
> flux. Le modèle n'a délibérément pas de champ `code` distinct, qui ferait doublon. Il porte
> donc les trois contraintes de STS-web, toutes **dures** et vérifiées à la saisie
> (`Group._check_sts_name`, `backend/app/modules/base_school_french/models/sts_naming.py`) :
> 1. **8 caractères au maximum.** L'usage courant est de tronquer silencieusement au-delà, à
>    l'export ; on préfère refuser à la création plutôt que découvrir la troncature au moment de
>    la remontée.
> 2. **Jeu de caractères restreint** : lettres, chiffres, point, tiret, souligné. Un nom de groupe
>    contenant des caractères spéciaux est refusé à l'export.
> 3. **Unicité dans l'espace de noms partagé avec `Division.code`.** Une classe et un groupe ne
>    peuvent pas porter le même identifiant, bien qu'ils vivent dans deux tables distinctes —
>    d'où une règle partagée (`check_structure_name_is_unique`) appelée depuis les deux modèles
>    plutôt que dupliquée. Classes, groupes et regroupements partageant un nom sont un point
>    bloquant à l'export.
>
> `compute_group_name` produit par construction un nom conforme : assainissement, puis
> troncature du préfixe en réservant la place du suffixe, puis incrémentation jusqu'à trouver un
> identifiant libre dans l'espace de noms partagé.

> Voir section **1. Course**, « Cascade de membership `groups` ↔ `class_parts` » pour la propagation de cette composition lors de l'ajout/retrait d'un `Group` sur un `Course`.

> **Méthodes et logique métier de Group :**
> - **Recherche des groupes liés (`get_linked_groups`) :** Retourne tous les autres groupes qui possèdent une partie de classe incompatible avec l'une des parties du groupe actuel.
>   * *Définition du lien* : Un groupe $G'$ est lié à $G$ s'il contient au moins une partie de classe $CP'$ qui est liée (via `ClassPartLink`) à l'une des parties de classe $CP$ de $G$.
>   * Un groupe n'est jamais lié à lui-même (le groupe actuel est exclu du résultat).
> - **Résolution dynamique (`find_or_create_group`, `backend/app/modules/base_school/models/group.py`) :** point d'entrée réutilisable (composition de cours, mais pas seulement) qui, à partir d'une liste de `ClassPart` et d'une matière, cherche le `Group` composé EXACTEMENT de ces `ClassPart` (même ensemble, ordre indifférent — jamais un `Group` qui en contiendrait un sous-ensemble ou un sur-ensemble) ; s'il n'existe pas, en crée un nouveau (`is_system_generated=True`).

> **Partition** : son `code` est unique dans toute la base comme n'importe quel autre `code`
> (voir la convention en tête de section), et unique **par construction** : `partition_code` le
> compose du code de division, du libellé, puis de ce qui distingue la partition de ses sœurs de
> la même division — l'ensemble des matières couvertes (`6A-SCI-MATHS+SVT`) ou le nombre de
> parties. Le libellé seul n'y suffit pas : deux partitions d'une même division peuvent porter le
> nom de la matière chapeau d'un même cours composé tout en couvrant des matières différentes.

### 6bis. ClassPartLink (Lien entre parties de classe)
Lien d'incompatibilité logique. L'existence d'un lien entre deux parties de classe indique qu'elles ont (ou peuvent avoir) des élèves en commun. Par conséquent, le solveur de conflits s'assure que deux séances affectées à ces deux parties respectives ne peuvent pas être planifiées en même temps.
*   `id` : Clé primaire (Entier)
*   `class_part_a_id` : Clé étrangère vers la première **ClassPart** (Entier)
*   `class_part_b_id` : Clé étrangère vers la seconde **ClassPart** (Entier)
*   `division_id` : Clé étrangère vers la **Division** des deux parties (Entier) — posée par `create`, jamais saisie ; porte l'onglet « Liens entre parties » de la fiche Classe (2026-12-30, lot 5 de `proposition_pre_rentree.md`). Facultative en base pour s'ajouter à une table existante (migration `base_school` 1.16.0, qui la remplit), toujours remplie par `create`.
*   `is_system_generated` : « Créé automatiquement » (Booléen, par défaut `False`) — vrai pour un lien posé par l'application (création d'une partie de classe, élève inscrit dans deux parties non liées), faux pour un lien saisi à la main ; jamais saisi, déduit par `create` (`_system_write`). « Supprimer les liens facultatifs » ne touche qu'aux liens automatiques.
*   `common_student_count` : « Élèves en commun », calculé (non stocké, en une requête groupée pour une liste) — les élèves inscrits aujourd'hui dans les deux parties (rattachements en cours). Une seule définition (`common_student_counts`, `group.py`), partagée par cette colonne, le refus de suppression et « Supprimer les liens facultatifs ».

> **Contraintes et règles métier de ClassPartLink :**
> - **Tri des IDs :** La base de données impose `class_part_a_id < class_part_b_id` afin d'éviter les doublons de paires désordonnées ; `create` remet la paire dans l'ordre, et refuse une partie liée à elle-même.
> - **Même classe (Surcharge create) :** les deux parties d'un lien sont de la même classe (un élève n'appartient qu'aux parties de sa classe) ; la classe passée par l'onglet d'une fiche Classe doit être la leur.
> - **Cours déjà placés (module `timetable_base`, @constrains) :** un lien **saisi à la main** est refusé si des cours des deux parties sont déjà placés en même temps (même chevauchement et mêmes parties occupées que le contrôle au placement), avec les cours en cause. Un lien posé par l'application n'est pas bloqué — une inscription ou un import ne doit pas échouer pour un emploi du temps déjà placé : le conflit est alors signalé par le placement.
> - **Unicité :** Il existe une contrainte d'unicité sur le couple `(class_part_a_id, class_part_b_id)`.
> - **Orthogonalité stricte (@constrains) :** Il est strictement interdit de lier deux `ClassPart` appartenant à la même `Partition`. Au sein d'une même partition, les parties sont disjointes par nature.
> - **Immutabilité (Surcharge update) :** Il est strictement impossible de modifier un `ClassPartLink` après sa création. Pour changer un lien, il faut le supprimer et le recréer.
> - **Validation de suppression (Surcharge delete) :** Un utilisateur ne peut supprimer un lien d'incompatibilité que si et seulement si l'intersection des élèves inscrits dans les deux parties de classe est vide (aucun élève n'est membre des deux parties à la fois).
> - **Écran (2026-12-30, lot 5 de `proposition_pre_rentree.md`) :** onglet « Liens entre parties » de la fiche Classe (Ressources › Classes), une liste intégrée — partie A, partie B, élèves en commun, créé automatiquement. La corbeille ôte un lien, « Ajouter un lien » en pose un, parties proposées limitées à la classe ; tout s'applique à l'enregistrement de la fiche. Les parties d'une ligne déjà enregistrée ne se modifient pas (`readOnlyExpr` : `id` renseigné) ; `update` accepte une ligne renvoyée inchangée et ne refuse que la modification d'une partie ou de la classe.
> - **Le lien suit les élèves (2026-12-30, lot 5) :** une inscription en cours dans une partie (`StudentClassPartLink`, créée ou rouverte) recrée, « créé automatiquement », le lien avec chaque autre partie de la classe où l'élève est inscrit, s'il avait été ôté — écrit après l'enregistrement (`create` / `update`), le `@constrains` ne faisant que vérifier. Ôter un lien reste ainsi sans danger.
> - **« Supprimer les liens facultatifs » (2026-12-30, lot 5) :** Ressources › Classes › Actions, sur les classes sélectionnées (assistant `wizards/optional_link_removal.py` de `base_school` : présentation, aperçu par classe — liens, facultatifs ôtés, avec élèves en commun, saisis à la main —, résultat). Un lien est **facultatif** s'il a été créé automatiquement et qu'aucun élève n'est inscrit aujourd'hui dans ses deux parties ; un lien saisi à la main ou qui a des élèves en commun reste. Chaque lien est ôté par `delete`, qui revérifie. « Répartir les élèves dans les groupes » le propose aussi, en option décochée, pour les classes du niveau. À lancer une fois les élèves dans leurs groupes : avant, seul l'utilisateur sait quels liens sont inutiles (Index).

### 6ter. Student (Élève)
Représente un élève physique inscrit dans l'établissement, rattaché à un MEF (sa formation propre), en général à une division, et éventuellement à plusieurs parties de classe.
*   `id` : Clé primaire (Entier)
*   `first_name` : Prénom de l'élève (Chaîne, max 50 car.)
*   `last_name` : Nom de l'élève (Chaîne, max 50 car.)
*   `division_id` : Clé étrangère **optionnelle** vers la **Division** (Entier, `SET NULL`). Vide = **élève sans classe**, voir ci-dessous.
*   `mef_id` : Clé étrangère vers le **MEF** (formation) de l'élève (Entier). Distinct de la Division : c'est ce qui permet de distinguer, au sein d'une même classe physique, les élèves de formations différentes (ex: double-niveau, MEF Général / MEF SEGPA).
*   `tutor_id` : Clé étrangère optionnelle vers le **Teacher** tuteur de l'élève (Entier, relation N-à-1, `SET NULL`)
*   `regime_id` : Clé étrangère optionnelle vers le **RefRegime** de l'élève (Entier, `SET NULL`) : demi-pensionnaire (`DP`), interne (`DI`, rattaché à `DP`) ou externe (`EX`). Importé de SIECLE (`CODE_REGIME`).
*   `half_board_days` : jours où l'élève déjeune habituellement à la cantine (liste d'entiers 1-7, 1=lundi, optionnelle). Vide = tous les jours où un service de demi-pension est ouvert. Sans effet pour un externe ou un élève sans régime. Saisi dans Skolastix : l'import SIECLE actuel ne lit que le régime. Sert au calcul de la capacité des services en mode « par élèves » (BR-006, règle 2).
*   `photo` (champ binaire générique, `widget: "image"`, comme celle de l'enseignant) et `photo_diffusion_authorized` (Booléen, défaut `False`) — *ajoutés le 2026-12-28 (base_school 1.9.0)*, avec les mêmes champs sur le **personnel non enseignant** (`NonTeachingStaff`, groupe « Photo » de l'onglet « Général »). Ni copiées avec la fiche, ni exportées. Elles servent d'avatar (la photo en rond, sinon les initiales) devant le nom de l'élève, de l'enseignant ou du personnel partout où un champ le désigne : professeur principal, tuteur, enseignants, personnels et élèves détachés d'un cours, accompagnants d'un projet, etc. (widgets `many2one_avatar` et `many2many_tags_avatar`). Les listes des enseignants et des personnels commencent par une colonne Photo (vignette) ; pas celle des élèves, trop longue pour charger toutes les photos.

> **Fiche de l'élève** (`students_form`, mise en page à onglets comme la fiche Enseignant, 2026-12-24) : un bandeau toujours visible (prénom, nom, classe, MEF) au-dessus de quatre onglets. **État civil** : sexe, naissance, photo, identifiants nationaux (INE, ELENOET, SIECLE — `base_school_french`), compte utilisateur et langue des documents. **Scolarité** : tuteur, redoublement, demi-pension (régime et jours), entrée et sortie, année précédente, critères de répartition (`timetable_preparation`), vœux de spécialité, parties de classe. **Responsables**. **Accompagnement** : projets d'accompagnement, emploi du temps aménagé et cours sans accompagnant (`timetable_base`). Chaque module insère ses champs dans l'onglet qui leur revient (`ui.json`, `"into"`) ; un champ qu'aucun module ne place n'apparaît pas dans la fiche.

> **Contraintes d'intégrité de Student :**
> - **Unicité de partition :** Un élève ne peut pas appartenir à deux parties de classe différentes de la même partition (les parties d'une même partition étant disjointes par nature).
> - **Cohérence de division :** Un élève ne peut appartenir qu'à des parties de classe associées à sa propre division (c'est-à-dire que le `division_id` de la partition d'attachement doit correspondre au `division_id` de l'élève). Un élève sans classe n'appartient donc à aucune partie de classe.
> - **Cohérence MEF/Division :** Quand l'élève a une classe, son `mef_id` doit obligatoirement correspondre à l'un des MEF liés à sa Division via un enregistrement **MefDivision** existant. Sans classe, seul le MEF est exigé.
>
> Pour suivre un cours hors de sa classe (ULIS, UPE2A, inclusion), l'élève y est **détaché** : voir « Élèves détachés et aménagements d'emploi du temps » (section Requirements), qui laisse la cohérence de division inchangée.

> **Élève sans classe** — *spécifié et implémenté le 2026-12-24 (base_school 1.5.0).* À la pré-rentrée, les élèves sont connus avant d'être affectés à une classe : SIECLE livre les nouveaux inscrits avec leur MEF mais sans classe, et c'est l'assistant « Affecter les élèves aux classes » qui doit la leur donner. La classe d'un élève est donc facultative ; son MEF, qui dit dans quel niveau et quelle formation il entre, reste obligatoire.
> - **Import SIECLE** : un élève que le fichier ne rattache à aucune classe (pas de structure de type D) est **créé sans classe**, au lieu d'être écarté comme aujourd'hui, pourvu que son MEF existe dans la base. Ses groupes restent écartés, comme aujourd'hui : on ne peut pas rattacher à un groupe un élève sans classe.
> - **Affecter les élèves aux classes** : l'assistant ne place que les élèves **sans classe** des MEF du niveau choisi, dans les classes liées à leur MEF (décision du 2026-12-31 ; il redistribuait auparavant tout le niveau). Un élève qui a déjà une classe y reste, et compte dans l'effectif de sa classe, dans ses critères « Répartir »/« Regrouper » et dans les contraintes nominatives : un élève à séparer d'un élève déjà placé va dans une autre classe, un élève à regrouper avec des élèves déjà tous dans la même classe les y rejoint. Pour tout redistribuer, on retire d'abord la classe des élèves concernés (Ressources › Élèves, modification groupée), puis on relance ; il n'y a donc pas de verrouillage d'élèves. Sans élève à placer, l'assistant le dit et ne calcule rien. L'aperçu donne par classe le nombre d'élèves et ceux placés maintenant ; le bilan, le nombre d'élèves placés. C'est le moyen normal de donner une classe à un nouvel inscrit ; la fiche de l'élève permet aussi de la choisir à la main.
> - **Élèves non placés ou placés malgré une règle** (2026-12-31) : l'aperçu de l'assistant nomme chaque élève que le calcul n'a pas pu placer comme demandé, avec sa classe proposée et la raison — non placé faute de classe rattachée à son MEF (en tête de liste), placé au-delà de l'effectif prévu (toutes les classes possibles pleines), placé avec un élève à séparer (chaque classe possible en avait déjà un, nommé), placé seul (les élèves à regrouper avec lui n'ont aucune classe commune à leurs MEF). La liste n'apparaît que s'il y en a ; les avertissements chiffrés restent au-dessus.
> - **Critères « Répartir » / « Regrouper »** (calcul corrigé le 2026-12-31) : pour chaque critère, un élève compte le nombre d'élèves de sa case (même sexe, redoublant ou non…) déjà dans une classe, rapporté à la part attendue de cette case par classe (son effectif sur le niveau divisé par le nombre de classes) ; « Répartir » pénalise une classe au-dessus de sa part, « Regrouper » la favorise. Le calcul comparait une proportion, indifférente à la taille de la classe : une case très majoritaire (presque aucun redoublant) remplissait une classe sans fin (54 élèves contre 18 en 6e sur la démonstration).
> - **Plafond d'une classe** (2026-12-31) : son effectif prévisionnel (somme de ses liens MEF), sinon la « Capacité maximale par classe » de ses MEF — la plus grande, une classe pouvant mêler un MEF à petit effectif et un MEF ordinaire —, affichée « 30 (capacité du MEF) » dans l'aperçu. Une classe n'est sans plafond (« Illimité ») que si ni l'un ni l'autre n'est renseigné.
> - **Changement ou retrait de classe** : quand la classe d'un élève change ou est vidée, ses appartenances ouvertes aux parties de son ancienne classe sont closes (date de fin), puisqu'il ne peut appartenir qu'aux parties de sa classe.
> - **Suppression d'une classe** : ses élèves ne sont plus supprimés avec elle (l'ancien `CASCADE`) ; ils redeviennent **sans classe** (`SET NULL`), et leurs appartenances aux parties de cette classe disparaissent avec elles.
> - **Emploi du temps** : un élève sans classe ne suit que les cours où il est détaché, le cas échéant ; son emploi du temps est sinon vide. Les listes d'élèves d'une classe, les profils d'élèves et la génération des groupes de spécialité (qui répartit les élèves de chaque classe) l'ignorent ; l'assistant de génération des groupes de spécialité signale le nombre d'élèves du niveau encore sans classe.
> - **Export SIECLE** : l'élève est exporté sans classe.
> - **Tableau de bord** : le point à traiter « Élèves sans classe » (étape Élèves) les compte, et les moyennes de trous par élève ne comptent que les élèves qui ont une classe.
> - **Demi-pension** : en mode « Automatique », la demi-pension est évaluée par élèves seulement quand il n'y a plus aucun élève sans classe (BR-006, « Choix du mode »).

### 6quater. StudentSpecialtyChoice (Vœu de spécialité)
Vœu de spécialité d'un élève (réforme du lycée) : une matière de spécialité classée par rang de préférence — alimente le calcul des parcours et la génération des groupes de spécialité (voir `architecture.md` §21). Exposé sur **Student** via le widget générique `many2many_ordered_list` (même patron que `Mef.mef_services`, 4bis).
*   `id` : Clé primaire (Entier)
*   `student_id` : Clé étrangère vers l'**Student** (Entier, `CASCADE`)
*   `subject_id` : Clé étrangère vers la **Subject** de spécialité (Entier, `RESTRICT`) — doit obligatoirement être marquée `is_specialty=True`.
*   `rank` : Rang de préférence (Entier, ≥ 1) — ne peut pas dépasser `RefGrade.specialty_choice_limit` du niveau de l'élève (via `Student.mef.ref_grade`) ; erreur explicite si ce plafond n'est pas configuré pour ce niveau.

> **Contraintes d'intégrité de StudentSpecialtyChoice :**
> - **Matière de spécialité obligatoire :** la `Subject` visée doit avoir `is_specialty=True`.
> - **Plafond de rang :** `rank` ne peut pas dépasser le plafond du niveau de l'élève (voir 3quater) ; le niveau doit avoir un plafond configuré.
> - **Unicité :** le couple (`student_id`, `subject_id`) doit être unique — un élève ne peut avoir qu'un seul vœu par matière.

> [!NOTE]
> **Règles d'intégrité de la structure des groupes (déjà implémentées dans `group.py`) :**
> - **Partition :** Il est strictement interdit de modifier l'association `division_id` d'une partition après sa création (immutabilité de la division d'attachement).
> - **ClassPart :** Il est strictement interdit de modifier l'association `partition_id` d'une partie de classe après sa création (immutabilité de la partition d'attachement).
> - **Génération automatique de liens à la création (Surcharge create) :** Lors de la création d'une nouvelle `ClassPart`, le système génère automatiquement des liens `ClassPartLink` avec toutes les autres parties de classe déjà existantes appartenant aux autres partitions de la même division (orthogonalité).

> [!NOTE]
> **Pourquoi n'y a-t-il pas de lien d'incompatibilité direct entre les Groupes (`GroupLink`) ?**
> Le Groupe n'est qu'un conteneur (un agrégateur) de parties de classe (`ClassPart`), qui sont les véritables briques élémentaires du système.
> Puisque le solveur raisonne toujours au niveau de ces briques élémentaires, l'incompatibilité entre deux Groupes se déduit mathématiquement de l'incompatibilité de leurs parties sous-jacentes. Si une `ClassPart` du Groupe A est en conflit (via `ClassPartLink` ou par appartenance à la même division sans orthogonalité) avec une `ClassPart_B` du Groupe B, le solveur saura interdire le placement simultané de ces deux groupes.
> Modéliser un lien d'incompatibilité explicitement au niveau du Groupe serait donc redondant et source d'incohérences de données.

### 7. AlternationCalendar (Calendrier d'Alternance)
Modélise pour un établissement donné le découpage hebdomadaire de l'année scolaire en attribuant à chaque semaine calendaire réelle un type de semaine spécifique.
*   `id` : Clé primaire (Entier)
*   `school_id` : Clé étrangère vers l'**School** (Entier, relation 1-à-N)
*   `start_date` : Date de début de la semaine (Date)
*   `end_date` : Date de fin de la semaine (Date)
*   `week_type` : Type d'alternance de semaine (Chaîne: 'A' pour Semaine A, 'B' pour Semaine B, ou 'W' pour Toutes les semaines / Hebdomadaire, par défaut 'W')

> [!NOTE]
> **Croisement Périodes vs Alternances :**
> * **La Période (Découpage horizontal séquentiel)** : Tranche de dates continue dans l'année (ex: Trimestre 1 de Septembre à Décembre).
> * **L'Alternance (Découpage vertical cyclique)** : Rythme cyclique récurrent des semaines (ex: Semaine A, Semaine B).
>
> Chaque semaine réelle de l'année appartient à **une (ou plusieurs) période(s)** et possède **un type d'alternance**. Les séances et les vœux de ressources s'appliquent sur des ensembles de semaines réelles par intersection. Par exemple, un vœu lié à la période "Trimestre 1" et à la semaine "A" s'appliquera uniquement lors des semaines de type A comprises entre septembre et décembre.

### 8. Site
*   `id` : Clé primaire (Entier)
*   `code` : Code unique (Chaîne, e.g. "CAMPUS_A")
*   `name` : Nom du site géographique (Chaîne, e.g. "Campus Nord")
*   `color` : Couleur du site (Chaîne, code hexadécimal, optionnel), pour colorer les cours selon leur site sur la grille (BR-007, lot 5). *Champ livré au lot 1 (2026-12-24) ; son usage sur la grille au lot 5.*

Un site sert aux règles de trajet (**BR-007**) à travers le site des salles et des groupes de salles (`Classroom.site_id`) : un cours est sur le site de ses salles. Saisie : **Paramètres > Sites** (BR-007, « Saisie »).

### 8b. SiteTravelTime (Temps de trajet inter-sites)
Matrice des temps de trajet entre sites : la durée nécessaire pour aller d'un site à l'autre, et le moment où ce changement de site est permis, pour les enseignants et pour les classes. Les moteurs s'en servent pour imposer un délai entre deux cours qui se suivent sur des sites différents (**BR-007**, règle 1).
*   `id` : Clé primaire (Entier)
*   `from_site_id` : Clé étrangère vers le premier **Site** du couple (Entier, suppression du site → suppression de la ligne)
*   `to_site_id` : Clé étrangère vers le second **Site** du couple (Entier, même suppression)
*   `duration_minutes` : Durée du trajet en minutes (Entier, de `0` à `180`, par défaut `15`). `0` : pas de délai, la ligne ne sert alors qu'au moment du changement
*   `teacher_change_moment` : Moment où un enseignant (ou un personnel) peut changer de site entre ces deux sites (Énumération : `anytime` « À tout moment », par défaut, ou `breaks` « Aux pauses » — récréations et césure de midi, voir BR-007)
*   `division_change_moment` : Même chose pour une classe (Énumération, mêmes valeurs, par défaut `anytime`)
*   **Une seule ligne par couple, valable dans les deux sens** (décidé le 2026-12-24) : contrainte `from_site_id < to_site_id` et unicité sur `(from_site_id, to_site_id)`, déjà en place. La durée et les moments valent pour l'aller comme pour le retour ; un trajet plus long dans un sens (une montée à pied) se saisit avec la durée la plus longue. L'écran présente donc « Site A » et « Site B », jamais « départ » et « arrivée », et range les deux sites dans l'ordre attendu quelle que soit la saisie. Sans ligne pour un couple, la durée vaut 0 et le changement est permis à tout moment.

*État actuel (2026-12-24)* : colonnes de moment et écran **Paramètres > Sites › Temps de trajet** livrés (BR-007, lot 1) ; les sites saisis dans l'autre ordre sont rangés à l'enregistrement, un second trajet pour le même couple est refusé. Aucun moteur ne la lit encore (lots 2 à 4).

### 9. Material (Matériel / Équipement)
*   `id` : Clé primaire (Entier)
*   `code` : Code abrégé unique (Chaîne, e.g. "KIT_IPAD")
*   `name` : Nom de l'équipement (Chaîne, e.g. "Chariot de Tablettes Tactiles")
*   `quantity` : Nombre total d'unités disponibles en stock (Entier)

### 10. Classroom (Salle)
Représente une salle physique unique, ou un **groupe de salles** interchangeables (ex : "Laboratoires sciences") permettant de saisir un besoin générique lors de la création d'un cours, avec attribution précise différée à une résolution dédiée (voir « Domaines de résolution du solveur » ci-dessus). Contrairement à une version antérieure de ce document, un groupe n'est pas une salle fictive porteuse d'un simple compteur de disponibilité : c'est un nœud d'un **arbre de salles**, dont les enfants directs sont soit des salles physiques réelles (les « feuilles »), soit d'autres groupes (imbrication à profondeur arbitraire — un cours peut référencer un groupe à n'importe quel niveau de l'arbre, pas seulement les groupes-feuilles).
*   `id` : Clé primaire (Entier)
*   `code` : Code unique de la salle ou du groupe (Chaîne, e.g. "S102", "GRP-LABOS")
*   `name` : Libellé de la salle ou du groupe (Chaîne, e.g. "Salle 102 - Physique", "Laboratoires sciences")
*   `capacity` : Capacité maximale d'accueil d'élèves (Entier, optionnel — `NULL` signifie une capacité illimitée, jamais vérifiée par le solveur lors de l'attribution). Toutes les salles d'un même groupe (mêmes enfants directs d'un même parent) doivent être homogènes en capacité : soit toutes à `NULL`, soit toutes à la même valeur numérique — jamais un mélange.
*   `parent_classroom_id` : Clé étrangère optionnelle vers une autre **Classroom** (Entier, relation N-à-1, suppression du parent → `NULL` sur les enfants plutôt que suppression en cascade) — désigne le groupe dont cette salle ou ce sous-groupe est membre direct. `NULL` pour une salle ou un groupe racine. Une salle devient un **groupe** dès qu'elle reçoit au moins un enfant, et redevient une salle simple dès qu'elle n'en a plus aucun — c'est purement dérivé de la présence d'enfants, pas un champ séparé. Toute tentative de cycle (rattacher une salle comme sa propre descendante, directement ou via un ancêtre commun) est rejetée.
*   `ref_classroom_type_id` : Clé étrangère optionnelle vers **RefClassroomType** (section 10ter) — le type pédagogique de la salle (ex : Salle scientifique, CDI, Atelier). Réservé aux salles-feuilles : dès qu'une salle gagne son premier enfant (devient un groupe), ce champ est silencieusement remis à `NULL` (jamais un rejet de l'opération de rattachement).
*   `site_id` : Clé étrangère vers le **Site** géographique (Entier, relation 1-à-N, optionnel). **Un seul site par groupe** (décidé le 2026-12-24, comme EDT) : toutes les salles d'un groupe, sous-groupes compris, ont le même site, ou aucune n'en a. Modifier le site d'un groupe le reporte sur toutes ses salles et sous-groupes ; rattacher à un groupe une salle ou un sous-groupe d'un autre site est refusé (message nommant la salle, son site et celui du groupe), de même que changer le site d'une salle membre d'un groupe. C'est ce qui donne à un cours qui demande un groupe un site connu dès le placement (**BR-007**, « Site d'un cours »). Une salle sans site rattachée à un groupe prend le site du groupe (et un groupe sans site refuse une salle qui en a un). *Livré au lot 1 de BR-007 (2026-12-24) ; une base existante dont un groupe mélange déjà plusieurs sites n'est pas corrigée d'office : les cours qui demandent ce groupe auront un site inconnu jusqu'à la correction, que le changement du site du groupe opère d'un coup.*
*   *Relations hiérarchiques* : `parent_classroom` (le groupe parent, le cas échéant), `children_classrooms` (Liste des salles ou sous-groupes membres directs)

### 10bis. CourseClassroomRequirement (Exigence de salle d'un cours)
Table de liaison entre un **Course** et une **Classroom**, portant une quantité — remplace une ancienne relation N-à-N simple `classrooms` sur **Course**, qui ne permettait aucune multiplicité. Une exigence de salle peut être saisie sur un cours composé **parent**, y compris avant même que ses enfants n'existent — exactement comme les 6 autres relations de ressources d'un cours (voir section 1, « Cascade de membership des ressources parent/enfant ») : le parent porte ses propres ressources déclarées, potentiellement plus riches que l'union de ses enfants à un instant donné, précisément parce que la décomposition (`decomposition_status`) peut être incomplète.
*   `id` : Clé primaire (Entier)
*   `course_id` : Clé étrangère vers le **Course** (Entier, relation N-à-1, suppression en cascade)
*   `classroom_id` : Clé étrangère vers la **Classroom** demandée — une salle-feuille précise, ou un groupe à n'importe quel niveau de l'arbre (Entier, relation N-à-1, suppression en cascade)
*   `quantity` : Nombre de salles du groupe nécessaires (Entier, par défaut `1`, borné à `[1, 20]`). Une exigence sur une salle-feuille précise (pas un groupe) ne peut porter que sur `quantity = 1`.
*   Contrainte d'unicité sur `(course_id, classroom_id)` : au plus une ligne par couple cours / salle-ou-groupe — la multiplicité passe par `quantity`, jamais par des lignes dupliquées.
*   **Cascade de décrémentation** : quand un cours (typiquement un enfant) reçoit une nouvelle exigence — salle-feuille précise ou groupe, y compris un sous-groupe — qui est un descendant-ou-égal (au sens de l'arbre de salles) d'un groupe déjà déclaré sur son cours **parent** avec une quantité restante non nulle, la ligne de groupe du parent est décrémentée d'autant (supprimée si elle atteint 0). Si la nouvelle exigence de l'enfant est elle-même une salle-feuille précise, elle est en plus recopiée sur le parent (comme pour les 6 autres relations de ressources). Grâce à cette cascade, la quantité stockée sur chaque ligne reste en permanence la quantité **réellement restant à pourvoir** — c'est ce qui alimente `underventilated_resource_ids` (section 1) pour cette relation, sous la forme `{classroom_id: quantité restante}` plutôt qu'une simple liste d'ids comme pour les 6 autres relations.
*   **Résolution automatique (domaine `CLASSROOM_ASSIGNMENT`, voir « Domaines de résolution du solveur » ci-dessus)** : toute ligne à `quantity > 0` pointant vers un groupe, portée par n'importe quel cours (parent ou enfant), est un besoin candidat à la résolution automatique de la salle précise. Le résultat transforme la ligne en salle-feuille précise (si elle ne portait qu'une seule unité), ou la scinde en une nouvelle ligne précise plus une décrémentation de la ligne de groupe d'origine (si elle en portait plusieurs) — sans jamais dépasser la quantité initialement demandée, et sans jamais réapparaître comme besoin non résolu au run suivant une fois consommée.

### 10ter. RefClassroomType (Type de salle)
Nomenclature de référence (ministérielle) des types pédagogiques de salle (ex : Salle scientifique, CDI, Atelier de maintenance), rattachable uniquement aux salles-feuilles (voir **Classroom**, `ref_classroom_type_id`).
*   `id` : Clé primaire (Entier)
*   `code` : Code de la nomenclature (Chaîne — non unique dans le référentiel source, plusieurs types y partagent le même code)
*   `name` : Nom court (Chaîne)
*   `long_name` : Libellé long (Chaîne)

### 11. ResourcePreference (Vœux / Préférence)
Association polymorphique entre n'importe quel type de ressource, un créneau (Timeslot), un niveau de préférence (Disponible, Vœu, Indisponible), rattachée obligatoirement à **1 à N périodes** (Trimestre, Période spécifique).
*   `id` : Clé primaire (Entier)
*   `resource_type` : Type de ressource concernée (Chaîne : `Teacher`, `NonTeachingStaff`, `Classroom`, `Division`, `Course`). Les `Group`, `ClassPart`, `Subject`, `Site` et `Material` sont exclus de cette table : il n'est pas possible de créer des vœux pour ces ressources.
*   `resource_id` : Identifiant de la ressource concernée (Entier)
*   `timeslot_id` : Clé étrangère vers le créneau **Timeslot** (Entier)
*   `level` : Niveau de vœu (Enum : `RED` (Indisponibilité impérative / Rouge), `ORANGE` (Indisponibilité optionnelle / Orange), `GREEN` (Souhait de présence / Vert), `WHITE` (Disponible / Blanc))
*   `week_type` : Type d'alternance de semaine (Chaîne: 'A', 'B' ou 'W' pour Toutes les semaines, par défaut 'W'). Pour `resource_type = 'Course'`, obligatoirement `'W'` (voir BR-002, "Cas particulier des préférences de Cours").
*   *Relations (N-à-N)* : `periods` (Liaison vers **1 à N périodes** d'application de ce vœu ou indisponibilité). Pour `resource_type = 'Course'`, obligatoirement vide (préférence annuelle).

### 12. Mission
Mission d'enseignement ou d'accompagnement rattachée à un cours (ex : Professeur Principal).
*   `id` : Clé primaire (Entier)
*   `code` : Code unique (Chaîne, e.g. "PP", "COORD_MAT", "TUTO")
*   `name` : Libellé de la mission (Chaîne, e.g. "Professeur Principal", "Coordonnateur de Matière")
*   `hours_allowance` : Décharge horaire ou volume d'heures forfaitaire attribué (Réel)

### 13. ElectionMethod (Modalité d'élection)
Modalité pédagogique et administrative indispensable pour la reconnaissance des services de DNL et l'export STSWEB / LSL / Parcoursup.
*   `id` : Clé primaire (Entier)
*   `code` : Code unique de la modalité (Chaîne, e.g. "CG", "DNL", "AP")
*   `name` : Libellé complet (Chaîne, e.g. "Cours Général", "Discipline Non Linguistique", "Accompagnement Personnalisé")
*   `export_code` : Code technique d'exportation vers STSWEB (Chaîne)

### 14. Period (Période)
Découpage temporel de l'année d'enseignement (ex: Semestres, Trimestres, Périodes de stage).
*   `id` : Clé primaire (Entier)
*   `period_type_id` : Clé étrangère vers le **PeriodType** (Entier, relation N-à-1)
*   `school_id` : Clé étrangère vers l'**School** (Entier, relation N-à-1)
*   `code` : Code abrégé (Chaîne, e.g. "T1", "T2", "T3", "S1", "S2"), **unique dans le calendrier** :
    deux périodes d'un même type et d'un même établissement n'ont jamais le même code, mais « P1 »
    peut exister pour le trimestre et le semestre, ou pour le collège et le lycée d'une cité
    scolaire (jusqu'au 2026-12-30, le code était unique dans toute la base et l'écran, qui propose
    P1, P2… pour chaque calendrier, échouait au deuxième)
*   `name` : Libellé de la période (Chaîne, e.g. "Trimestre 1", "Semestre 1")
*   `start_date` : Date de début de la période (Date)
*   `end_date` : Date de fin de la période (Date)

### 14bis. PeriodType (Type de Période)
Représente une catégorie ou un modèle de découpage de l'année scolaire de l'établissement (e.g. Trimestres, Semestres).
*   `id` : Clé primaire (Entier)
*   `label` : Libellé du type de période (Chaîne, e.g. "Trimestre", "Semestre")

> [!IMPORTANT]
> **Contraintes de cohérence temporelle pour un type de période et un établissement :**
> Pour chaque type de période (ex: "Trimestre") de l'établissement sélectionné :
> 1. **Couverture complète de l'année scolaire** : L'union temporelle de toutes les périodes rattachées à ce type pour cet établissement doit couvrir exactement son année scolaire. La date de début de la première période doit correspondre à la `student_start_date` de l'établissement, et la date de fin de la dernière période doit correspondre à la `student_end_date` de l'établissement.
> 2. **Absence de recouvrement et de trou** : Il ne doit y avoir aucun trou ni aucun recouvrement entre les périodes d'un même type pour cet établissement (l'intersection deux à deux des plages de dates doit être vide, et les périodes doivent être contiguës).
> 3. **Types par défaut à l'initialisation** : Par défaut, à la création de la base de données, deux types de périodes doivent être créés : "Trimestre" et "Semestre".
>
> **Ces règles sont tenues par le serveur** (depuis le 2026-12-30, audit d'architecture GEN-6),
> quel que soit le chemin d'écriture — écran, route générique, import, assistant IA :
> * toute création ou modification d'une période contrôle son calendrier (type et établissement) :
>   une période qui finit avant de commencer, un trou, un chevauchement, une première période qui ne
>   commence pas à la rentrée ou une dernière qui ne finit pas à la sortie sont refusés, avec un
>   message qui nomme les périodes en cause. Sans dates de rentrée et de sortie sur la fiche
>   établissement, seules la continuité et l'ordre des dates sont contrôlés ;
> * supprimer une période qui laisserait un trou est refusé ; supprimer la seule période d'un
>   calendrier, ou supprimer l'établissement ou le type de période (et leurs périodes avec), est
>   permis ;
> * **un calendrier de plusieurs périodes s'enregistre en une fois** : couper une période en deux,
>   c'est raccourcir l'une et créer l'autre, et la première écriture seule laisserait un trou. L'écran
>   envoie donc tout le calendrier en un seul appel (`PeriodType.set_calendar`), qui supprime les
>   périodes retirées, modifie les autres, crée les nouvelles et ne contrôle qu'à la fin — tout ou
>   rien. Conséquence : un calendrier de plusieurs périodes ne s'importe pas ligne à ligne (la
>   première ligne seule ne couvre pas l'année) ; il se saisit dans **Paramètres › Calendrier ›
>   Périodes** ;
> * **changer la rentrée ou la sortie de l'établissement déplace le début de la première période et
>   la fin de la dernière** de chaque calendrier ; un déplacement qui viderait une période est
>   refusé. Enregistrer la fiche établissement sans changer ces dates ne contrôle pas les calendriers
>   (une base ancienne peut en avoir d'incomplets : ils se corrigent à l'écran des périodes, qui les
>   recale à l'ouverture).
>
> **Facilitation de saisie dans l'IHM (UX) pour respecter ces contraintes :**
> Afin de garantir le respect strict et sans effort de ces contraintes par l'utilisateur :
> * Un sélecteur d'établissement est présent en haut du panel de droite pour filtrer les périodes configurées.
> * Les dates de début et de fin individuelles de chaque période ne sont pas saisies de manière indépendante en texte libre.
> * L'utilisateur édite uniquement les **dates de transition** (les dates de basculement entre deux périodes successives).
> * La modification d'une date de fin d'une période $N$ met à jour automatiquement la date de début de la période suivante $N+1$ au jour suivant.
> * Les bornes extérieures (début de la première période et fin de la dernière période) sont verrouillées sur les dates de rentrée (`student_start_date`) et de sortie (`student_end_date`) de l'établissement sélectionné.
> * « Ajouter une période » coupe la dernière période en deux à mi-chemin et propose le code `P{n}` ;
>   une période de deux jours ou moins ne se coupe pas (message). « Supprimer » fusionne l'intervalle
>   avec la période voisine.
> * « Enregistrer » envoie tout le calendrier en un appel ; le succès comme le refus du serveur
>   s'affichent dans les notifications de l'application.

### 14ter. Modality (Modalité de cours)
Type d'enseignement dispensé, issu de la Base Académique des Nomenclatures. C'est le
`CODE_MOD_COURS` porté par chaque service du flux STS-web. Donnée de référence **nationale** :
seedée par `init_db.py`, présente dans toute base de production, au même titre que `RefGrade`.
*   `id` : Clé primaire (Entier)
*   `code` : Code officiel sur 2 caractères (Chaîne, unique, e.g. "CG", "TD", "TP")
*   `name` : Libellé court (Chaîne, e.g. "COURS", "TD")
*   `long_name` : Libellé long (Chaîne, e.g. "COURS GENERAL", "TRAVAUX DIRIGES")

Les neuf valeurs seedées sont, dans l'ordre : `CG` (cours général), `EC` (enseignement
complémentaire), `AT` (atelier), `TD` (travaux dirigés), `AP` (atelier de pratique), `TP`
(travaux pratiques), `AI` (aide individualisée — soutien), `PL` (pluridisciplinaire), `MO`
(module mono-disciplinaire).

> [!IMPORTANT]
> `CG` est inséré **en premier**, et `Course.modality_id` vaut `1` par défaut : c'est la
> modalité par défaut d'un cours : c'est aussi la valeur de repli d'usage, un cours de modalité
> inconnue se remontant en `CG`. Réordonner la liste du seed casserait ce défaut.
>
> À ne pas confondre avec `RefServiceMode` (« modalité de service »), qui qualifie le service de
> l'enseignant et non le type d'enseignement.

### 15. ResourceConstraint (Contrainte de Ressource)
L'objet générique portant les contraintes spécifiques à une ressource, définies de manière globale pour toute l'année d'enseignement (sans liaison temporelle avec les périodes).
*   `id` : Clé primaire (Entier)
*   `resource_type` : Type de ressource concernée (Chaîne : `Teacher`, `Division`, `Classroom` ; `Site` a disparu, voir D)
*   `resource_id` : Identifiant de la ressource concernée (Entier)

#### Attributs spécifiques dynamiques selon le type de ressource :

##### A. Contraintes sur les Enseignants (`resource_type == 'Teacher'`)
Garantit les conditions de service et l'aménagement du temps de travail des professeurs. Ces contraintes régissent la planification de leur temps de travail :

*   **Max Horaire** (Limitation de la charge de cours effective) :
    *   `max_hours_per_day` : Nombre maximum d'heures de cours par journée (Réel, optionnel)
    *   `max_hours_per_am` : Nombre maximum d'heures de cours par matinée (Réel, optionnel)
    *   `max_hours_per_pm` : Nombre maximum d'heures de cours par après-midi (Réel, optionnel)

*   **Maximum Présentiel / Amplitude** : deux règles **indépendantes**, chacune optionnelle (et non un couple « N jours d'au plus H heures ») :
    *   `max_presence_days_per_week` : Nombre maximum de jours de présence par semaine, un jour comptant dès qu'il porte au moins un cours (Entier, ex: `4` jours)
    *   `max_presence_hours_per_day` : Amplitude de présence maximale, **chaque jour**, entre le début du premier cours et la fin du dernier (Réel, ex: des journées d'au plus `6h00`). Le dépassement est pénalisé à la minute, cumulé sur les jours ; avec des cours en alternance, chaque semaine réelle (A, B) est évaluée séparément et la pire est retenue.

*   **Horaires Aménagés** (Aménagements pour arrivées tardives ou départs précoces certains jours) :
    *   `late_start_days_per_week` : Nombre de jours par semaine concernés par l'arrivée tardive (Entier)
    *   `late_start_time` : Heure minimale de début de journée pour ces jours (Sélection via une liste déroulante allant de `08h00` à `18h00` au format `HHhMM` avec un pas basé sur la durée standard d'un créneau de l'établissement, stockée en base sous la forme `HH:MM`, ex : `09:00`)
    *   `early_end_days_per_week` : Nombre de jours par semaine concernés par le départ anticipé (Entier)
    *   `early_end_time` : Heure maximale de fin de journée pour ces jours (Sélection via une liste déroulante allant de `08h00` à `18h00` au format `HHhMM` avec un pas basé sur la durée standard d'un créneau de l'établissement, stockée en base sous la forme `HH:MM`, ex : `17:00`)

*   **Plages Libres Garanties** (Garanties de repos et de jours libres) :
    *   `min_free_days_per_week` : Nombre minimal de journées libres garanties par semaine (Entier)
    *   `min_free_half_days_per_week` : Nombre de demi-journées libres garanties par semaine (Entier, ex: `2`). La semaine compte deux demi-journées (matin, après-midi, de part et d'autre de la césure de midi) par jour de la grille horaire, et non cinq jours supposés ; une demi-journée est occupée dès qu'un cours y commence. Semaines A et B évaluées séparément, la pire est retenue.

*   **Maximum de Demi-journées de Travail** (Répartition des demi-journées de service) :
    *   `max_worked_am_per_week` : Nombre maximum de matinées travaillées par semaine (Entier)
    *   `max_worked_pm_per_week` : Nombre maximum d'après-midis travaillés par semaine (Entier)
    *   `only_one_half_day_per_day` : Si vrai, interdit de travailler plus d'une demi-journée par jour (Booléen, par défaut `False`)

*   **Demi-pension** (voir **BR-006**) :
    *   `half_board_exempt` : case « Pause déjeuner non exigée » — lève pour cet enseignant la règle de demi-pension : le calcul ne lui garantit plus de service libre (Booléen, par défaut `False`). Sans service de demi-pension paramétré, ce champ est sans effet.

*   **Sites** (voir **BR-007**, *saisie livrée le 2026-12-24 ; pris en compte par le calcul au lot 4*) — groupe « Changements de site maximum » de l'onglet « Contraintes mobiles » :
    *   `max_site_changes_per_day` : Nombre maximum de changements de site par jour (Entier, optionnel ; vide = pas de limite)
    *   `max_site_changes_per_week` : Nombre maximum de changements de site par semaine (Entier, optionnel ; vide = pas de limite)

*   **Préférences d'Optimisation** (Seuils tolérés lors du calcul automatique) :
    *   `max_gap_hours_per_week` : Nombre d'heures de trous tolérées par semaine (Heures de Trou Tolérées / H.T.T.) (Entier, par défaut `2`)

##### C. Contraintes sur les Classes (`resource_type == 'Division'`)
Délimite les conditions de travail des élèves d'une division (classe entière). Ces contraintes régissent le rythme scolaire hebdomadaire des élèves :

*   **Max Horaire** (Limitation de la charge d'enseignement quotidienne pour les élèves) :
    *   `max_hours_per_day` : Nombre maximum d'heures de cours par journée (Réel, optionnel)
    *   `max_hours_per_am` : Nombre maximum d'heures de cours par matinée (Réel, optionnel)
    *   `max_hours_per_pm` : Nombre maximum d'heures de cours par après-midi (Réel, optionnel)

*   **Horaires Aménagés** (Limitation pour préserver le rythme biologique et de travail des élèves) :
    *   `late_start_days_per_week` : Nombre de jours par semaine concernés par l'arrivée tardive (Entier)
    *   `late_start_time` : Heure minimale de début de journée pour ces jours (Timeslot / Heure, ex: pas avant `09h00`)
    *   `early_end_days_per_week` : Nombre de jours par semaine concernés par le départ anticipé (Entier)
    *   `early_end_time` : Heure maximale de fin de journée pour ces jours (Timeslot / Heure, ex: pas après `16h30`)

*   **Maximum de Demi-journées de Travail** (Répartition des demi-journées travaillées par la classe) :
    *   `max_worked_am_per_week` : Nombre maximum de matinées travaillées par semaine (Entier)
    *   `max_worked_pm_per_week` : Nombre maximum d'après-midis travaillés par semaine (Entier)
    *   `only_one_half_day_per_day` : Si vrai, interdit d'avoir des cours sur plus d'une demi-journée le même jour (Booléen, par défaut `False`)

*   **Demi-pension** (voir **BR-006**) :
    *   `half_board_exempt` : case « Pause déjeuner non exigée » — lève pour cette classe la règle de demi-pension : le calcul ne lui garantit plus de service libre (Booléen, par défaut `False`). Sans service de demi-pension paramétré, ce champ est sans effet.

*   **Sites** (voir **BR-007**, *saisie livrée le 2026-12-24 ; pris en compte par le calcul au lot 4*) — groupe « Changements de site maximum » de l'onglet « Contraintes mobiles » :
    *   `max_site_changes_per_day` : Nombre maximum de changements de site par jour (Entier, optionnel ; vide = pas de limite)
    *   `max_site_changes_per_week` : Nombre maximum de changements de site par semaine (Entier, optionnel ; vide = pas de limite)

*   **Préférences d'Optimisation** (Trous / Permanence des élèves) :
    *   `max_gap_hours_per_week` : Nombre d'heures de trous tolérées par semaine pour la classe (Entier, par défaut `2`)

##### D. Contraintes de site (`resource_type == 'Site'`) — supprimées en 1.9.0
Le champ `max_travel_trips_per_day`, prévu sur une contrainte de type `Site`, ne correspondait à aucun besoin : le nombre de changements de site se limite **par enseignant ou par classe**, pas par site. Il est remplacé par `max_site_changes_per_day` et `max_site_changes_per_week` des contraintes enseignant (§15.A) et classe (§15.C), sans valeur par défaut globale (**BR-007**). Le champ et le type `Site` de `ResourceConstraint` ont disparu au lot 1 de BR-007 (timetable_base 1.9.0 ; jamais saisis : aucun écran ne les proposait).

### 15bis. SubjectToSubjectConstraint (Contrainte Matière à Matière)
Sert à définir l'espacement, la succession, la charge horaire maximale et l'ordre hebdomadaire des matières dans l'emploi du temps des élèves. Chaque ligne de contrainte s'applique à un couple de matières (Matière A et Matière B). N'appartenant à aucune des deux, une contrainte se gère dans son propre écran (« Contraintes 2 à 2 ») ; la fiche d'une matière liste en consultation celles où elle figure, en A ou en B (`Subject.subject_constraint_ids`, calculé), chaque ligne renvoyant à l'écran de gestion. **Nature** (`summary`, calculée, jamais stockée) : synthèse en clair des seuls réglages actifs, ex. « Pas Maths juste après EPS », « Vœu — Phys-Chimie et SVT pas la même demi-journée », « Au plus 4h cumulées de Maths et Français par jour » (« Aucune règle active » si rien n'est réglé), traduite dans la langue de l'utilisateur. C'est aussi le nom d'usage de la contrainte (`display_name`, partout où elle est référencée), au lieu de son numéro :

*   `id` : Clé primaire (Entier)
*   `target_subject_a_id` : Clé étrangère **obligatoire** vers un premier **Subject** (Entier).
*   `target_subject_b_id` : Clé étrangère **obligatoire** vers un second **Subject** (Entier). Si elle pointe vers la même matière que `target_subject_a_id`, la contrainte s'applique de la matière A vers elle-même.
*   `is_optional` : Si vrai, la contrainte agit comme un voeu (pénalité soft). Si faux, c'est une contrainte stricte (pénalité hard). (Booléen, par défaut `True`).
*   `divisions` : Relation Many2Many vers **Division**. Si vide (null), la contrainte s'applique à **toutes** les classes. Sinon, uniquement aux classes listées.
*   **Incompatibilités** (Espacement temporel requis entre les cours de A et B). **Règle d'exclusivité** : Un seul de ces 4 attributs peut être actif à la fois :
    *   `incompatible_same_half_day` : Si vrai, interdit d'avoir des cours de A et B sur la même demi-journée
    *   `incompatible_same_day` : Si vrai, interdit d'avoir des cours de A et B le même jour. **Comportement par défaut :** S'il n'existe *aucune* contrainte spécifiée pour une même matière (`target_subject_a_id == target_subject_b_id`), alors le solveur automatique interdit par défaut de placer deux cours de cette matière le même jour pour les mêmes élèves (limite "Hard"). Cela peut bien sûr être forcé en placement manuel ou désactivé en créant explicitement une contrainte avec cette case décochée.
    *   `incompatible_two_consecutive_days` : Si vrai, interdit d'avoir des cours de A et B sur deux jours consécutifs
    *   `min_free_half_days_between` : Nombre minimum de demi-journées libres d'espacement forcé entre un cours de A et de B (Entier). Les demi-journées sont numérotées sur la semaine (lundi matin, lundi après-midi, mardi matin…) ; deux cours sont trop proches quand l'écart de numéro est inférieur ou égal au minimum (lundi matin et mercredi matin laissent 3 demi-journées libres entre eux). Chaque paire de cours trop proche est pénalisée.
*   **Succession Interdite** :
    *   `prevent_consecutive_a_then_b` : Interdit B suivant A
    *   `prevent_consecutive_b_then_a` : Interdit A suivant B
*   **Max Horaire** (durées réelles des cours des matières A et B, cumulées pour une même classe) :
    *   `max_hours_per_day` : Limite horaire maximale autorisée de ces matières par jour
    *   `max_hours_per_half_day` : Limite horaire maximale autorisée par demi-journée
    *   Le dépassement est pénalisé à la minute ; semaines A et B évaluées séparément, la pire est retenue. Pour limiter une seule matière, créer la contrainte de cette matière sur elle-même en décochant `incompatible_same_day`, sinon l'interdiction par défaut de deux cours le même jour s'applique aussi.
*   **Ordre Hebdomadaire** :
    *   `weekly_order` : Force un ordre spécifique (`NONE`, `A_BEFORE_B`, `B_BEFORE_A`).
    *   `group_course_order` : Force un ordre spécifique entre les séances en groupe (ex: TP/TD) et les séances en classe entière d'une même matière. Valeurs possibles :
        *   `NONE` : Aucun ordre imposé.
        *   `GROUP_BEFORE` : Tous les cours en groupe doivent avoir lieu **avant** le(s) cours en classe entière.
        *   `GROUP_AFTER` : Tous les cours en groupe doivent avoir lieu **après** le(s) cours en classe entière.
        *   `GROUP_BEFORE_OR_AFTER` : Les cours en groupe doivent être placés de manière cohérente : soit **tous avant**, soit **tous après** le cours en classe entière, sans être mélangés.
        *   `GROUP_BEFORE_OR_AFTER_FORTNIGHT` : Pour les cours en groupe alternés sur quinzaine (ex: Semaine A / Semaine B). Impose une répartition "en miroir" autour du cours en classe entière. Si le groupe A est avant, le groupe B doit être après (ou inversement).
*   **Séparation Max** :
    *   `max_separation` : Empêcher l'espacement excessif de deux cours d'une même matière.

**Règles Métier de Validation (API / ORM)** :
*   **1/ Immuabilité** : Il n'est pas possible de modifier `target_subject_a_id` ni `target_subject_b_id` après la création.
*   **2/ Exclusivité des Incompatibilités** : Les attributs `incompatible_same_half_day`, `incompatible_same_day`, `incompatible_two_consecutive_days` et `min_free_half_days_between` sont exclusifs.
*   **3/ Synchronisation de Succession** : Si `target_subject_a_id == target_subject_b_id` (matière sur elle-même), `prevent_consecutive_a_then_b` et `prevent_consecutive_b_then_a` ont toujours la même valeur.
*   **4/ Ordre Hebdomadaire Neutre** : Si `target_subject_a_id == target_subject_b_id`, alors `weekly_order` est forcé à `NONE`.
*   **5/ Limitation des Groupes et Espacements** : Si `target_subject_a_id != target_subject_b_id`, alors les attributs `group_course_order` et `max_separation` sont forcés à `NONE`.

### 15ter. CourseToCourseConstraint (Contrainte cours à cours)
Représente une contrainte spécifique reliant directement plusieurs instances de cours précises entre elles.
*   `id` : Clé primaire (Entier)
*   `type` : Type de contrainte temporelle à appliquer (Chaîne, valeurs autorisées). Ne peut pas être modifié après la création :
    *   `FORCE_SAME_SCOPE` : **Placement dans la même période** — Impose que les cours associés soient planifiés sur la même période de référence (définie par le paramètre `scope`).
    *   `FORBID_SAME_SCOPE` : **Interdire le placement dans la même période** — Interdit que les cours associés soient planifiés sur la même période de référence (définie par le paramètre `scope`).
    *   `ORDER` : **Ordre chronologique** — Impose un ordre de passage strict au cours de la semaine selon l'ordre défini dans la liste `courses` (le cours $N$ doit se terminer avant le début du cours $N+1$).
    *   `FORBID_CONSECUTIVE` : **Interdire la succession** — Interdit que les cours liés soient planifiés sur des créneaux horaires consécutifs directs. Force une pause ou un autre cours intermédiaire entre eux.
*   `scope` : Période de référence pour l'évaluation de la simultanéité/exclusion (Chaîne, optionnel, par défaut `SLOT`). **Obligatoire** si le type est `FORCE_SAME_SCOPE` ou `FORBID_SAME_SCOPE`, et **interdit (null)** sinon. Ne peut pas être modifié après la création :
    *   `SLOT` : Même créneau horaire et même type de semaine.
    *   `DAY` : Même journée de la semaine.
    *   `HALF_DAY` : Même demi-journée (matinée ou après-midi).
    *   `QUINZAINE` : Vérifie que les cours appartiennent au même cycle d'alternance hebdomadaire (semaines compatibles ou identiques A/B/T).
    *   `CUSTOM_HALF_DAYS` : Calcule l'index séquentiel de demi-journée de la semaine pour chaque cours, puis vérifie qu'ils tombent dans le même bloc personnalisé de $N$ demi-journées (ex: $N=4$ pour regrouper par tranches de 2 jours consécutifs).
*   `custom_half_days` : Nombre personnalisé de demi-journées ($N$) à utiliser si le scope est `CUSTOM_HALF_DAYS` (Entier, optionnel). **Obligatoire et strictement positif** si le scope est `CUSTOM_HALF_DAYS`, et **interdit (null)** sinon.
*   `label` : Libellé descriptif optionnel de la contrainte (Chaîne)
*   `is_optional` : Vrai si la contrainte est optionnelle (peut être levée par le solveur en cas d'échec), Faux si elle est impérative (Booléen, par défaut `True`)

*Relations (N-à-N)* :
*   `courses` : Liste ordonnée des cours associés à cette contrainte. Pour le type `ORDER`, l'ordre de la liste définit l'ordre chronologique attendu des cours dans la semaine. Le widget `many2many_ordered_list` est utilisé dans l'interface pour permettre l'ordonnancement manuel des cours impliqués, tout en affichant les colonnes (Classe, Prof, Matière) via les données brutes (`rawData`).

*Nom affiché* : le `label` saisi, sinon la nature de la contrainte (libellé du `type`, ex. « Imposer un ordre »).

*Affichage depuis la fiche d'un cours* : une contrainte relie plusieurs cours et n'appartient à aucun ; elle se gère dans son propre écran (« Cours › Contraintes »). La fiche d'un cours la montre en consultation dans son onglet **Contraintes** (champ calculé `Course.course_constraint_ids`, jamais stocké : les contraintes où figure le cours, que l'utilisateur peut lire) ; une ligne ouvre la contrainte dans son écran. Même choix que pour les contraintes 2 à 2 des matières (`Subject.subject_constraint_ids`, §15bis).

### 16. Configuration JSON de l'Arbre des Notebooks
La structure générale de l'interface de l'application est définie par un arbre JSON de configuration dynamique. Cet arbre est composé de nœuds (Notebooks) de niveau 1 à N, où les feuilles décrivent la disposition des panneaux de travail.

**Schéma de la structure JSON d'un nœud d'onglet :**
*   `id` : Identifiant unique de l'onglet (Chaîne, ex: "timetable", "settings_teachers")
*   `title` : Titre textuel affiché sur l'onglet (Chaîne, ex: "Emploi du temps", "Enseignants")
*   `backgroundColor` : code couleur de fond de l'ancien onglet ; encore présent sur une entrée, il n'est plus affiché par l'interface actuelle.
*   `borderColor` : **teinte du module**, sur une racine du menu seulement, par un nom de la palette contrôlée (`teal`, `slate`, `violet`, `raspberry`) — jamais un code couleur libre. Elle colore la pastille d'icône de la rubrique, l'entrée active du menu, la bande en tête d'écran et l'onglet actif d'une fiche ; voir `architecture.md` § 30, « Une couleur par module ». (Ancien « liseré supérieur de l'onglet » de l'interface à onglets.)
*   `children` : Liste optionnelle de sous-onglets (nœuds enfants) pour les niveaux imbriqués (ex: les menus de gestion du socle dans "Paramètres").
*   `guide` : page du guide en ligne, et ancre, qui traite l'écran (ex. `"school-head-guide#52-classes"`), ouverte par « Aide sur cet écran » du menu « Aide » ; héritée de la rubrique parente la plus proche. Ancres calculées comme sur GitHub et sur le site (titres de `user_doc/`) ; un test vérifie que chacune existe.
*   `layout` : Type de disposition des panneaux de l'onglet feuille (Enum : `VERTICAL`, `HORIZONTAL`, par défaut `VERTICAL`).
*   `panels` : Liste optionnelle de panneaux de contenu pour les onglets feuilles (niveau le plus bas). Chaque panneau possède :
    *   `id` : Identifiant unique du panneau (Chaîne)
    *   `width` : Largeur initiale en pourcentage ou pixels (ex: "50%")
    *   `component` : Type de composant logique à afficher dans le panneau. Valeurs supportées :
        *   `GenericList` : Le tableau dynamique introspectif avec la clé d'entité correspondante.
        *   `GenericForm` : Le formulaire dynamique d'édition.
        *   `TimetableGrid` : La grille métier de l'emploi du temps.
        *   `PreferenceGrid` : La grille de saisie des vœux et indisponibilités tricolores.
    *   `resourceKey` : Clé d'entité pour les composants génériques (`GenericList` ou `GenericForm`), désignant l'entité à charger (ex: "teachers", "classrooms").

**Toute la structure est vérifiée au démarrage** (audit d'architecture GEN-4, 2026-12-30) : chaque clé
de chaque niveau (menus, panneaux, listes, colonnes, fiches, tuiles…) est déclarée une fois, avec son
type, dans le schéma des écrans (`architecture.md` § 28.R). Une clé inconnue — une faute de frappe —,
une valeur du mauvais type ou un domaine mal formé empêche l'application de démarrer, avec un
message qui dit où (menu, panneau, champ), quel module l'a écrite, et propose la clé la plus proche.
Avant, une faute de frappe était ignorée en silence. Un libellé s'écrit toujours `label` (titre d'un
groupe ou d'un onglet, libellé d'un champ ou d'une colonne) ; `title` reste le titre d'un menu, d'un
panneau ou d'une tuile.

**Exemple de structure de configuration JSON par défaut de l'application :**
```json
[
  {
    "id": "timetable_root",
    "title": "📅 Emploi du temps",
    "borderColor": "teal",
    "panels": [
      {
        "id": "main_grid",
        "component": "TimetableGrid",
        "width": "100%"
      }
    ]
  },
  {
    "id": "settings_root",
    "title": "⚙️ Paramètres",
    "backgroundColor": "#1E293B",
    "children": [
      {
        "id": "teachers_setting",
        "title": "👨‍🏫 Enseignants",
        "layout": "VERTICAL",
        "panels": [
          {
            "id": "teachers_list",
            "component": "GenericList",
            "resourceKey": "teachers",
            "width": "50%"
          },
          {
            "id": "teachers_form",
            "component": "GenericForm",
            "resourceKey": "teachers",
            "width": "50%"
          }
        ]
      },
      {
        "id": "divisions_setting",
        "title": "🎒 Classes (Divisions)",
        "layout": "VERTICAL",
        "panels": [
          {
            "id": "divisions_list",
            "component": "GenericList",
            "resourceKey": "divisions",
            "width": "50%"
          },
          {
            "id": "divisions_form",
            "component": "GenericForm",
            "resourceKey": "divisions",
            "width": "50%"
          }
        ]
      },
      {
        "id": "classrooms_setting",
        "title": "🏢 Salles",
        "layout": "VERTICAL",
        "panels": [
          {
            "id": "classrooms_list",
            "component": "GenericList",
            "resourceKey": "classrooms",
            "width": "50%"
          },
          {
            "id": "classrooms_form",
            "component": "GenericForm",
            "resourceKey": "classrooms",
            "width": "50%"
          }
        ]
      },
      {
        "id": "preferences_setting",
        "title": "🎨 Vœux",
        "panels": [
          {
            "id": "preferences_grid",
            "component": "PreferenceGrid",
            "width": "100%"
          }
        ]
      }
    ]
  }
]
```

---

## Spécifications de l'Architecture de la Grille Temporelle (Multi-Couches & Composants)

Afin d'assurer la convergence des besoins de planification (emploi du temps) et de configuration des contraintes (vœux) de manière cohérente, le système adopte une architecture modulaire multi-couches :

### 1. Structure du Composant Grille (`BaseGrid.vue`)
Le composant de rendu physique de la grille horaire est purement présentational (Dumb). Sa structure s'adapte dynamiquement selon la mise en page (ex: "Une colonne par ressource" qui scinde chaque jour en sous-colonnes). Il est structuré en plusieurs couches superposées (Grid Stack) pour chaque sous-cellule :
*   **Couche d'Arrière-plan (Background Layer)** : Dédiée à l'affichage des contraintes et préférences colorées (Vert, Orange, Rouge, Hachures). Dans le mode par ressource, cet arrière-plan est évalué spécifiquement pour la ressource de la sous-colonne.
*   **Couche de Premier plan (Foreground Layer)** : Dédiée à l'affichage des cours assignés (Cartes de cours) et à l'interaction de déplacement (drag-and-drop). Dans le mode par ressource, seuls les cours de la ressource cible sont rendus dans sa sous-colonne.
*   **Couche de Résolution de Semaine (Split A/B Layer)** : Uniquement lorsque le filtre de semaine actif est "Toutes" (`W`) **et** que le cours actuellement glissé n'est pas lui-même de type `W` (donc `A`, `B` ou `Q`, voir `Course.week_type`) — chaque sous-cellule se scinde alors en deux zones de dépose superposées (gauche = Semaine A, droite = Semaine B), délimitées par un simple contour (aucun fond coloré, pour ne jamais masquer la couche d'arrière-plan). Déposer le cours sur une moitié fixe sa semaine à `A` ou `B` en même temps que son créneau. Un cours `W` ne déclenche jamais ce split (il occupe intrinsèquement les deux semaines) et ne peut de toute façon jamais basculer vers `A`/`B` via un placement (voir la règle sur `Course.week_type` ci-dessus). Cette couche disparaît intégralement dès la fin du glisser (dépôt réussi, annulation, ou relâchement hors zone valide). Une ombre portée grisée et transparente (jamais colorée, même logique de non-superposition avec la couche d'arrière-plan) indique en survolant une zone de dépose — qu'elle soit une moitié scindée ou une cellule entière pour un cours `W` — où le cours atterrira au relâchement.

### 2. Paramétrage des Modes d'Interaction
Le comportement de la grille est piloté par des axes de configuration orthogonaux :
*   **`preferenceMode` (Axe Vœux & Contraintes)** :
    *   `'none'` : La couche arrière reste neutre (classique).
    *   `'readonly'` : Affiche les couleurs de préférence des ressources concernées pour guider le placement sans permettre le dessin.
    *   `'edit'` : Affiche les couleurs de vœux, permet de peindre de nouvelles préférences (mode pinceau) et change le curseur en forme de pinceau au survol.
*   **`coursesMode` (Axe Emploi du Temps)** :
    *   `'none'` : Aucun cours n'est rendu au premier plan.
    *   `'readonly'` : Affiche les cours de manière statique pour information uniquement.
    *   `'edit'` : Affiche les cours et permet leur manipulation interactive (glisser-déposer, suppression rapide, pin).
*   **`showSidebar` (Axe Layout)** :
    *   `true` : Un panneau latéral (`Sidebar.vue`), « Cours à placer », contenant la liste des cours non placés est affiché à gauche (via le `SplitPanel.vue`). À droite de son compteur, si le module de calcul est actif, un bouton **« Placer les N »** ouvre l'assistant de placement automatique sur les cours du volet sélectionnés, sinon sur tous les cours du volet (un cours placé sélectionné sur la grille ne compte pas) : l'assistant dit « Porte sur les N cours à placer » et coche d'office le gel souple (« Déplacer d'autres cours si c'est nécessaire pour placer la sélection »). Pendant le glisser d'un cours **posé** sur la grille, le volet **affiché** devient une zone de dépose (« Déposer ici pour retirer de la grille ») : y lâcher le cours le retire de la grille, comme le bouton « Retirer de la grille », et le sélectionne seul dans le volet pour que l'aide au placement montre où le reposer ; un cours verrouillé y est refusé, et la zone le dit pendant le survol. Volet replié, réglé sur *jamais*, masqué faute de cours à placer, ou tiroir masqué pendant un glisser sur téléphone : pas de dépôt possible, on retire le cours par le bouton de sa carte ou de la Fiche T. Dans le visualiseur, le réglage « Afficher le volet « Cours à placer » » décide : *seulement s'il reste des cours à placer* (défaut), *toujours* ou *jamais* ; avec *jamais*, une languette « N à placer » au bord gauche rouvre le volet le temps du placement. Une croix dans l'en-tête du volet le replie en cette même languette, quel que soit le réglage, jusqu'à ce qu'on la touche ou qu'il ne reste plus de cours à placer.
    *   `false` : La liste latérale est masquée, et la grille temporelle s'étire sur 100% de la largeur de l'écran.

### 3. Correspondance des Modes d'Interaction avec les User Stories
Le comportement unifié de la grille temporelle se configure selon le besoin métier :
*   **Visualisation / Saisie des Vœux (US 4 & US 4b)** : `preferenceMode = 'edit'` (permet la peinture des cellules et change le curseur) et `coursesMode = 'none'` (ou `readonly` pour info).
*   **Placement Opérationnel / Emploi du Temps (US 1)** : `preferenceMode = 'readonly'` (pour afficher en arrière-plan les contraintes et guider le placement sans pouvoir les modifier) et `coursesMode = 'edit'` (permet le déplacement des cartes par drag-and-drop).
*   **Consultation simple de l'Emploi du Temps** : `preferenceMode = 'none'` et `coursesMode = 'readonly'`.

### 4. Schéma d'Architecture (Composants et Flux)

```mermaid
graph TD
    Parent["Page Emploi du Temps (App.vue)"] --> Container["GridContainer.vue (Coordinateur)"]
    Container --> FilterBar["GridFilterBar.vue (Filtres)"]
    Container --> BrushPalette["BrushPalette.vue (Palette de peinture)"]
    Container --> BaseGrid["BaseGrid.vue (Trame temporelle nue)"]
    
    BaseGrid -.-> |"Fournit créneau via Scoped Slots"| SlotContent["Contenu de cellule"]
    SlotContent --> |"Option A : Mode Emploi du Temps"| CourseCard["CourseCard.vue"]
    SlotContent --> |"Option B : Mode Préférences"| PreferenceCell["PreferenceOverlay.vue"]
    
    useTimeslotGrid["composable: useTimeslotGrid.ts"] --> |"Partage la logique temporelle"| BaseGrid
```

### 5. Filtres Cumulatifs (`GridFilterBar.vue`) et réglages de la grille

La barre de filtres du visualiseur tient sur une ligne et ne garde que **ce qui change à chaque
instant : quelles ressources on regarde**. Tout le reste (semaines, période, présentation, aides au
placement) passe dans un **panneau de réglages** ouvert par un engrenage en bout de barre. Les
réglages sont **mémorisés dans le navigateur, par base** ; les filtres de ressources ne le sont pas.
Maquettes : [`archive/visualiseur_ergonomie/maquettes.html`](archive/visualiseur_ergonomie/maquettes.html).

**Dans la barre :**
*   **L'établissement** : Menu déroulant (ex: Collège Jean Jaurès, Lycée Jean Jaurès), affiché seulement si la base compte au moins deux établissements.
*   **Les ressources cibles (Multi-sélection)** : un sélecteur par type de ressource (enseignants, personnels, classes, salles), qui résume la sélection (« Tous », le nom, « 3 sélectionnés »). Seules les ressources des établissements sélectionnés y figurent. Son menu offre :
    *   une **recherche au fil de la saisie** (casse et accents ignorés), avec le nombre de résultats ; « Cocher les N résultats » n'agit que sur les résultats affichés ;
    *   la **sélection épinglée** en tête de liste ;
    *   **« Seulement »** au survol d'une ligne (ou Entrée) : isole cette ressource en un clic ;
    *   le **nombre de cours à placer** de chaque ressource, en orange quand il en reste ;
    *   le clavier : ↑ ↓ pour parcourir, Espace pour cocher, Échap pour fermer.
    Quand une seule ressource est choisie, des **flèches ◀ ▶** passent à la précédente ou à la suivante (relecture classe par classe).
*   **Ce que montre une classe (2026-12-30)** : choisir une classe montre ses cours de classe entière **et les cours de ses groupes et de ses parties de classe** — un cours de groupe est un cours « partiel » de la classe, une partie seulement de ses élèves y assiste (son nom de groupe le dit sur la carte). Les classes atteintes par un cours sont ses classes directes et celles des parties de classe de ses groupes et de ses parties ; la même règle vaut pour le nombre de cours à placer d'une classe et pour l'impression « Emploi du temps (classe) ». Avant cette date, un cours de groupe, qui n'a pas de classe directe, n'apparaissait dans la vue d'aucune classe (constat C14 de `proposition_pre_rentree.md`).
*   **Puces des filtres cachés** : dès que les semaines, la période ou les jours affichés ne sont plus à leur valeur par défaut, une puce le rappelle dans la barre (« Semaine B seule × », « T1, T2 × », « Lun., mar., jeu., ven. × ») ; sa croix rétablit le défaut.
*   **Engrenage** : ouvre le panneau de réglages ; une pastille signale qu'au moins un réglage diffère du défaut.

**Dans le panneau de réglages :**
*   **Semaines** : deux interrupteurs côte à côte, « Semaine A » (bleu ciel) et « Semaine B » (ambre), aux couleurs des pastilles A et B des cartes de cours. Un clic allume ou éteint ; éteint, l'interrupteur est gris, en pointillé et barré. Les cours hebdomadaires restent toujours affichés. Au moins une semaine reste allumée (un clic sur la dernière allumée est sans effet) ; les deux allumées correspondent à « Toutes » (`W`), une seule à `A` ou `B`. En position « Toutes », déposer un cours non-`W` déclenche la Couche de Résolution de Semaine (voir section « Structure du Composant Grille » ci-dessus) ; avec une seule semaine affichée, aucune ambiguïté n'existe et la cellule entière est le seul point de dépose.
*   **La période scolaire active (Sélection dynamique)** : sélection d'un type de période par menu déroulant, puis cases à cocher pour chaque période de ce type. *Règle* : sélection obligatoire d'au moins une période (voir détails dans l'US 4b).
*   **Jours (2026-12-30)** : une case par jour où l'établissement a des créneaux, dans l'ordre de sa semaine (premier jour réglé dans les paramètres), toutes cochées par défaut. Décocher un jour retire sa colonne de la grille : ses cours ne s'y affichent plus, mais restent placés (volet des cours à placer, score et contrôles inchangés). Au moins un jour reste coché (décocher le dernier est sans effet). Un jour masqué qui n'a plus de créneau est ignoré, et un jour ajouté à la grille horaire apparaît d'office. Les onglets « Emploi du temps » des fiches, sans réglages, montrent toujours tous les jours. Le visualiseur de la gestion quotidienne reprendra ce réglage avec des valeurs relatives (`reflexion_annees_versions_edt_quotidien.md` §11.2).
*   **Mise en page** : trois vignettes dessinées, nom dessous, explication en infobulle :
    *   *Assemblé sur la grille (Défaut)* : Affiche tous les cours correspondants aux ressources sélectionnées sur une même grille standard (les jours forment les seules colonnes).
    *   *Une colonne par ressource* : Divise chaque jour en sous-colonnes (une par ressource active sélectionnée), permettant de visualiser la journée de chaque ressource en parallèle. L'en-tête de la grille affiche le jour sur la première ligne, et le nom de chaque ressource sur la deuxième ligne.
    *   *Une grille par ressource* : Divise la zone principale en plusieurs quadrants (jusqu'à 4 grilles affichées simultanément, sur deux lignes dès trois grilles). Chaque grille affiche indépendamment l'emploi du temps complet d'une des ressources sélectionnées, **dans l'ordre où l'utilisateur les a choisies** (en ciblage automatique : classes, enseignants, salles, personnels). L'en-tête de chaque grille est un **sélecteur** (toutes ressources, tous types, avec recherche) qui remplace la ressource à la même place, avec **◀ ▶** pour la précédente ou la suivante du même type et **×** pour fermer la grille. Une tuile **« Ajouter une grille »** occupe la place libre tant qu'il y a moins de 4 grilles. Au-delà de 4 ressources, la dernière grille annonce les autres (« +1 non affichée ») ; en choisir une l'affiche à sa place. Une ressource de la Fiche T (enseignant, classe, salle ou groupe de salles, personnel) **glissée et lâchée n'importe où sur une grille** la remplace ; sur la tuile, elle s'ajoute. L'alternative sans glisser est le sélecteur de l'en-tête.
*   **Cours composés (Compact / Détaillé)** : deux vignettes ; la vue compacte montre les cours composés, la vue détaillée le détail de leurs composants — sauf un cours composé **partiel** (une ressource portée par aucune séance), montré d'un bloc dans les deux vues, pour que rien de ce qu'il réserve ne disparaisse de la grille (2026-12-31, `proposition_decomposition_cours.md` D9).
*   **Afficher le volet « Cours à placer »** : *seulement s'il reste des cours à placer* (défaut), *toujours* ou *jamais* (voir § 2).
*   **Gestes sur la grille** : « Créer un cours en dessinant » et « Changer la durée à la souris » (§ 8), activés par défaut, pour qui ne veut que le glisser-déposer.
*   **Aide au placement (Heatmap)** : interrupteur, **activé par défaut** (proposé seulement si un module fournit la heatmap), qui, lorsqu'un seul cours est sélectionné **ou pendant qu'on glisse un cours**, colore chaque créneau en arrière-plan selon le score du solveur : vert (libre), orange (possible, pénalisé), rouge (impossible). Sans cours sélectionné ni glissé, la grille reste blanche. Au survol d'un créneau, et pendant un glisser sur la case visée, une **infobulle en français** donne le verdict en mots, une ligne par règle enfreinte et, pour un conflit de ressource, le cours qui l'occupe déjà (« Prof X a déjà Maths avec 6B », même si 6B n'est pas affichée) ; le score brut reste en pied d'infobulle. **Note d'intelligence du moteur** : La heatmap ne se contente pas de vérifier la disponibilité du créneau unitaire ciblé ; elle simule le démarrage complet du cours sélectionné à ce créneau précis. Si le cours possède une durée (`step`, ex: 1 heure) supérieure à la durée d'un créneau de base (ex: 30 minutes), la heatmap anticipe les débordements. Elle colorera ainsi en rouge (conflit) un créneau apparemment libre à l'instant T, s'il s'avère que le cours, en se prolongeant, entrera en collision avec une ressource occupée (salle, professeur, classe) sur le créneau suivant.
*   **Ciblage automatique (On/Off)** : filtre automatiquement la grille temporelle sur toutes les ressources du cours sur lequel l'utilisateur clique. Il s'applique rétroactivement au dernier cours sélectionné s'il est activé a posteriori, et vide les filtres lors d'une désélection. Activé, une puce **« Ciblage auto ×** » le rappelle dans la barre (sa croix le coupe). **Choisir une ressource à la main le coupe** (sélecteur de la barre, en-tête de grille, ressource glissée depuis la Fiche T), avec une notification « Ciblage auto désactivé » et un bouton **« Réactiver »** : sinon, le prochain clic sur un cours effacerait ce choix sans prévenir.
*   **Provisoire** : le score et le bouton « Réinitialiser », appelés à disparaître.
*   « Rétablir les réglages par défaut ».

**Mise en page de l'écran** : le visualiseur occupe tout le cadre, sans marge ni carte autour de la grille (panneau « nu », voir `architecture.md` § 15.AL).

### 6. Sélection des Cours (Grille et Liste Latérale)
L'interaction de sélection sur les cartes de cours (`CourseCard`) obéit aux standards d'interface utilisateur pour faciliter la visualisation consolidée via la Fiche T :
*   **Sélection simple (Clic standard)** : Un clic sur une carte de cours remplace la sélection active par ce seul cours (s'il était déjà l'unique élément sélectionné, l'action le désélectionne, agissant comme un toggle).
*   **Multisélection (Clic avec modificateur)** : Un clic combiné à la touche `Ctrl` (ou `Cmd` sur macOS) ajoute le cours à la sélection existante ou l'en retire s'il y figurait déjà, permettant d'accumuler plusieurs cours pour une consultation groupée dans la Fiche T.
*   **Désélection au clic extérieur** : un clic dans une case vide de la grille, sur le fond du volet des cours à placer ou sur le fond de la barre de filtres vide la sélection (la Fiche T se ferme, la grille redevient blanche) ; la touche Échap fait de même. Un clic dans la Fiche T ou dans les menus qu'elle ouvre ne désélectionne pas.
*   **Réinitialisation au changement d'écran** : La sélection est vidée dès que le planificateur navigue vers un autre point du menu (même en dehors du Visualiseur) — la Fiche T ne doit jamais rester affichée, avec une sélection obsolète, derrière un autre écran de l'application.


### 7. Déposer un cours sur un créneau occupé

Quand un cours déposé sur la grille heurte une ressource déjà occupée (chevauchement strict :
enseignant, personnel, salle précise, classe, élève détaché), le dépôt n'est plus simplement refusé :
une fenêtre **« Ce créneau est occupé »** liste **tous** les cours qui gênent, avec la ressource
qu'ils partagent avec le cours déposé (même s'ils ne sont pas affichés par les filtres). Elle
propose :
*   **« Retirer N cours et placer »** : les cours gênants sont retirés de la grille et le cours est
    placé, en une seule opération (tout ou rien). Un cours **épinglé** n'est jamais retiré : il est
    signalé (« déverrouillez-le pour le retirer ») et le bouton reste inactif ;
*   la case **« Replacer automatiquement les cours retirés »**, cochée par défaut, si le module de
    calcul est actif : le placement automatique part aussitôt sur ces seuls cours, sans assistant,
    en gel strict (le cours qu'on vient de poser ne bouge pas, le reste non plus) ; le bilan de fin
    dit ceux qui n'ont pas trouvé de place ;
*   **« Échanger les deux cours »**, quand un seul cours gêne, de même durée et non épinglé : il
    prend l'ancienne place du cours déposé (créneau, et semaine si les deux sont en quinzaine), ou
    retourne dans les cours à placer si le cours déposé venait du volet. Refusé s'il n'y tient pas ;
*   **« Annuler »** : rien ne change.

Seuls les conflits stricts ouvrent la fenêtre : un dépôt qui ne fait que dégrader un objectif (vœu
indisponible, trou) reste une simple notification. Écart avec la proposition : pas de case par cours
gênant, puisque le placement exige de les retirer tous.

**La même fenêtre, d'où que vienne le refus** (2026-12-30). Le chevauchement est contrôlé par le
serveur, quelle que soit la façon de modifier le cours : dépôt sur la grille, Fiche T (enseignant,
salle, semaine…), ou **fiche du cours** (créneau, semaine, durée, enseignants, salles changés dans le
formulaire puis enregistrés). Dans tous les cas, la même fenêtre s'ouvre, avec les mêmes choix. Un
cours **en cours de création** dont le créneau est pris n'ouvre pas la fenêtre (il n'existe pas
encore) : un message dit quel conflit empêche l'enregistrement.

**Depuis une fiche : la saisie part avec la place** (décidé le 2026-12-30). Quand le refus vient de
l'enregistrement d'une fiche — formulaire du cours, ligne d'une liste, champ de la Fiche T —,
l'enregistrement attend la décision prise dans la fenêtre :
*   **« Retirer N cours et placer »** retire les cours gênants, pose le cours à la place demandée **et
    enregistre toutes les autres modifications de la fiche** (enseignants, salles, options…), en une
    seule opération : **tout passe ou rien**. Si l'une de ces modifications est refusée (durée qui
    n'est pas un multiple du créneau, valeur mal formée…), rien n'est enregistré — ni la fiche, ni la
    place, ni le retrait des cours gênants — et le message s'affiche ; la fiche garde sa saisie. Si un
    autre cours gêne encore, la fenêtre se rouvre avec lui, la saisie toujours en attente. Après
    succès, la fiche n'est plus « modifiée » : elle montre l'enregistrement relu. La notification
    n'offre pas « Annuler », qui ne saurait remettre que les places ;
*   **« Échanger les deux cours »** ne pose que les places : la fiche reste « modifiée », ses autres
    changements sont à enregistrer de nouveau ;
*   **« Annuler »** : rien n'est enregistré, la fiche garde sa saisie.


### 8. Allonger ou raccourcir un cours

Sur ordinateur (pointeur précis), un cours placé, non verrouillé et simple (pas un cours composé
parent, dont la durée se déduit de ses enfants) montre au survol une poignée sur son **bord haut**
et sur son **bord bas**. Tirer le bord bas déplace la fin ; tirer le bord haut déplace le début, et
donc le créneau. Le geste suit le pas de la grille, ne descend jamais sous un pas, et une étiquette
donne pendant le geste la plage, la durée et l'écart (« 9h00 – 11h00 · 2h (+1h) »). Au relâchement :
même contrôle qu'un déplacement ; un chevauchement strict ouvre la fenêtre « Ce créneau est occupé »
(§ 7), dont « Retirer et placer » applique aussi la nouvelle durée (l'échange n'y est pas proposé).
Le réglage « Changer la durée à la souris » (rubrique « Gestes sur la grille », activé par défaut)
coupe le geste. Sans souris, la Fiche T d'un cours simple non verrouillé porte une ligne **Durée**
(« − 1h00 + », au pas de la grille). Changer la durée change aussi le service des enseignants.

### 9. Changer la semaine d'un cours ; échanger les semaines A et B

La Fiche T d'un cours simple non verrouillé porte une ligne **Semaine** : *Hebdo.*, *Sem. A*,
*Sem. B* (et *Quinzaine* à déterminer pour un cours non placé). Passer de A à B ne change que la
semaine ; passer d'hebdomadaire à quinzaine, ou l'inverse, change le volume d'enseignement et
demande une confirmation chiffrée (« 1h par quinzaine au lieu de chaque semaine ; le service de
ses enseignants compte pour moitié »).

**« Inverser A et B »** : quand la sélection ne contient que des cours placés, non verrouillés, en
semaine A ou B, tous sur le même créneau et les deux semaines représentées (une paire SVT A /
physique B, ou toutes les moitiés d'une classe), le pied de la Fiche T propose d'inverser leurs
semaines, en une seule opération. Changer les semaines une par une est impossible : le premier
changement mettrait les deux cours dans la même semaine, chevauchement que le contrôle refuse.
Glisser un cours A sur la moitié B de la case occupée par l'autre cours de la paire ouvre aussi la
fenêtre de conflit, dont « Échanger les deux cours » échange les semaines. Aucun geste sur les bords
latéraux des cartes : une demi-carte A ou B mesure environ 50 px et porte déjà ses icônes.


### 10. Créer un cours en dessinant

Sur ordinateur, avec le droit de créer des cours et le réglage « Créer un cours en dessinant »
(rubrique « Gestes sur la grille », activé par défaut) : **appuyer dans une case vide, étirer dans
la même colonne de jour, relâcher**. Pendant le geste, les cases visées sont ombrées et une étiquette
suit le pointeur (« Mardi 10h00 – 12h00 · 2h »). Un simple clic, sans changer de case, garde son sens :
il désélectionne. Au relâchement, la fenêtre **« Nouveau cours · Mardi 10h00 – 12h00 »** demande la
matière, les classes, les enseignants et la semaine ; la durée est celle de la plage. Elle propose ce
qui n'est pas ambigu : la ressource de la grille où l'on dessine (mise en page « une grille par
ressource »), sinon la seule classe et le seul enseignant filtrés ; la semaine affichée si une seule
l'est. L'établissement du cours est celui de sa classe ou de son enseignant, sinon celui du filtre,
sinon le seul de la base ; ambigu, la création est refusée avec un message. **« Créer et placer »**
crée le cours, puis le place comme un glisser-déposer : un chevauchement ouvre la fenêtre « Ce
créneau est occupé », et le cours attend dans le volet si l'on renonce. **« Plus d'options… »** ouvre
la fiche complète du cours, en fenêtre, avec ces valeurs et la plage. Un cours créé ainsi ne vient
pas d'une répartition de service : il ajoute des heures au service de ses enseignants.

### 11. Annuler un geste sur la grille

La notification d'un geste sur la grille offre **« Annuler »**, et <kbd>Ctrl</kbd>+<kbd>Z</kbd>
(<kbd>⌘</kbd>+<kbd>Z</kbd> sur Mac) annule le dernier geste, sauf pendant une saisie ou quand une
fenêtre est ouverte (la fiche T ne l'empêche pas). Gestes concernés : déplacer ou poser un cours,
le retirer de la grille (bouton ou dépôt sur le volet), changer sa durée à la souris, « Inverser A
et B », « Échanger les deux cours », « Retirer N cours et placer » (le cours posé et les cours
retirés reprennent leur place ; un replacement automatique en cours n'est pas arrêté). Annuler rend
aux cours touchés **leur créneau, leur semaine et leur durée d'avant, en une seule transaction**.
Le message dit ce qui a été défait et où sont revenus les cours : « Retrait annulé :
« Histoire-Géographie - 6A » revient lundi 10h00 – 11h00. » (trois cours nommés au plus, puis « et
N autres cours ») ; une règle de nouveau enfreinte s'y ajoute.
Une **duplication** et une **création en dessinant** s'annulent en supprimant le cours créé. Si la
grille a changé depuis (un autre cours occupe la place, le cours a été épinglé), rien n'est modifié
et un message le dit. On annule un geste une fois : sa notification se ferme alors, par Ctrl+Z
comme par son bouton ; il n'y a pas de « Rétablir ». Les changements
faits dans la fiche T (durée, semaine, ressources) se défont dans la fiche T elle-même, et une
suppression n'a pas d'« Annuler » : sa confirmation en tient lieu.

### 12. Emploi du temps dans la fiche d'une ressource

Les fiches **Enseignant, Personnel non enseignant, Classe, Groupe, Salle et Élève** ont un onglet
**« Emploi du temps »** (module `timetable_base`) : la grille du visualiseur, réduite à la ressource
de la fiche (décidé le 2026-12-28).

- **Sans barre de filtres** : ni sélecteurs de ressource, d'établissement, de semaine ou de
  période, ni réglages, ni score. La grille montre **les deux semaines** (un cours de semaine A ou B
  occupe sa moitié de case, comme dans le visualiseur) et **toute l'année**. Elle ne reprend pas les
  réglages mémorisés du visualiseur : ce qu'elle affiche ne dépend que de la fiche.
- **Contenu** : les cours placés de la ressource, comme le filtre du visualiseur sur cette
  ressource. Pour un **groupe**, les cours qui portent ce groupe. Pour un **élève**, son emploi du
  temps effectif (morceaux de cours, bandeau avec sa classe et ses groupes, voir « Filtre par
  élève »).
- **Mêmes gestes que dans le visualiseur** : glisser-déposer, durée à la souris, fiche T,
  « Annuler » et <kbd>Ctrl</kbd>+<kbd>Z</kbd>, fenêtre « Ce créneau est occupé », création en
  dessinant (la ressource de la fiche est proposée : classe ou enseignant). Les réglages des gestes
  (création en dessinant, durée à la souris, cours composés compacts ou détaillés, volet) sont ceux
  du visualiseur.
- **Volet « Cours à placer »** : seulement les cours non placés de la ressource (aucun pour un
  élève, dont l'emploi du temps ne compte que des cours placés).
- La grille de la fiche **ne touche pas aux filtres du visualiseur** : ouvrir la fiche d'un
  enseignant ne change pas ce que le visualiseur affiche.
- Fiche en création (pas encore enregistrée) : l'onglet invite à enregistrer d'abord.

La fiche Élève a déjà un onglet « Emploi du temps aménagé » (dans « Accompagnement ») : c'est la
liste de ses aménagements, pas une grille.

---

## Échanges avec STS-web

STS-web est l'application du ministère qui porte la structure pédagogique et les services des
enseignants. L'échange se fait par **deux fichiers XML dont les noms sont anagrammes l'un de
l'autre**, à ne jamais confondre :

| Fichier | Racine | Sens | Contenu |
|---|---|---|---|
| `sts_emp_<RNE>_<ANNÉE>.xml` | `STS_EDT` | descendant, STS-web → Skolastix | établissement, année, matières, MEF, enseignants, classes, groupes |
| `emp_sts_<RNE>_<ANNÉE>.xml` | `EDT_STS` | montant, Skolastix → STS-web | services, ARE, indemnités, cours et alternances |

Le format n'est pas publié par le ministère. La reconstitution utilisée est déduite du code de GEPI et CDT.

**Modules.** La remontée (fichier montant : audit, export, exclusions de la remontée, conformité
STS-web des modalités et pondérations, modalités de la nomenclature nationale) forme le module
`timetable_french` (voir [architecture.md § 28](architecture.md)). Sans lui, l'emploi du temps
fonctionne sans aucune de ces notions, avec la seule modalité « CG » (cours général). L'import
(fichier descendant), comme les imports et l'export SIECLE, les identifiants nationaux et la
carrière des enseignants, forme le module `base_school_french`.

### Import du flux descendant — implémenté

Menu **Pré-rentrée > Importer un flux STS-web**, assistant en quatre étapes
(`wizard_sts_import.py`) : *Fichier et contenu à importer* → *Correspondances* → *Aperçu* →
*Résultat*. La lecture du XML est isolée dans un module pur sans accès base
(`backend/app/modules/base_school_french/models/sts_flux.py`), donc testable sur fichier seul et remplaçable sans risque.

> [!IMPORTANT]
> **Un encart bleu, en tête de la première étape, annonce que la fonction est expérimentale** :
> le ministère ne publie pas les normes d'échange STS sur son site public et l'auteur ne dispose
> d'aucun fichier réel ; la structure a été déduite du code de GEPI et de CDT, et elle est
> probablement incomplète. L'encart invite à transmettre les spécifications officielles ou des
> fichiers pseudonymisés.

**Le contenu à importer se coche dès la première étape**, un type par case : données communes
de l'établissement, disciplines, matières, MEF, enseignants, classes, groupes, services. **Tout
est coché sauf les services.**

Les **données communes de l'établissement** viennent de `PARAMETRES/UAJ` et `ANNEE_SCOLAIRE` :
dénominations, sigle, codes nature/catégorie, statut, établissement sensible, adresse complète,
téléphone, et les dates de rentrée et de sortie des élèves. Deux référentiels sont alimentés **à
la demande** plutôt que seedés — `RefAcademie` (apparié sur son code) et `RefCity` (apparié sur
le couple nom + code postal). L'import ne crée jamais d'établissement : il complète celui que le
RNE a désigné. Une balise absente du fichier laisse le champ de la base intact, elle ne l'efface
pas.

Quatre de ces données — **code nature, code catégorie, statut, établissement sensible** — ne
servent qu'à identifier l'établissement : rien dans Skolastix ne les lit. La fiche établissement
les montre **en lecture seule**, dans un groupe « Identification STS-web », chacune avec une aide ;
seul cet import les écrit. Elles restent du **texte libre** : aucun fichier STS-web réel portant ces
balises n'a été observé, et la liste de leurs valeurs n'est pas publiée. Le code nature suit la
nomenclature nationale des natures d'établissement (340 collège, 300 lycée général et technologique,
306 lycée polyvalent, 320 lycée professionnel) ; le sens des trois autres reste une hypothèse
(catégorie, public ou privé, classement « établissement sensible » de l'éducation prioritaire).
EDT d'Index Éducation ne les reprend pas (sa fiche **Paramètres › Établissement › Identité** n'en
parle pas).

Trois référentiels supplémentaires sont appariés **sur leur code** et complétés à la demande :
`RefLevel` (`INDIVIDU/GRADE`), `RefFunction` (`INDIVIDU/FONCTION`) et `RefAcademie`. Perdre
l'information parce qu'un code n'est pas seedé serait pire que d'ajouter une ligne, dont
l'utilisateur peut toujours corriger le libellé.

> [!IMPORTANT]
> **Deux garde-fous bloquants, avant toute écriture :**
> 1. **L'année du fichier doit être celle de la base** (`SystemSettingKey.SCHOOL_YEAR`). Une base
>    Skolastix vaut pour une année et une seule, comme toute base d'emploi du temps.
> 2. **Le RNE du fichier doit être celui d'un établissement de la base**, et c'est cet
>    établissement qui reçoit tous les objets créés. Un fichier par RNE : une cité scolaire
>    s'importe en autant de passes qu'elle compte d'établissements. Le message d'erreur liste les
>    RNE connus de la base.
>
> Charger le fichier montant par erreur est détecté par sa racine (`EDT_STS`) et signalé avec le
> nom du fichier réellement attendu — c'est la confusion la plus fréquente.

**Politique d'écriture : créer ce qui manque, mettre à jour ce qui existe, ne jamais supprimer.**
Annoncée à l'utilisateur dès la première étape de l'assistant. L'appariement se fait sur le code
national de chaque objet — `Subject.code_nomenclature`, `Mef.code_national`, `Teacher.epp_id`,
`Division.code`, `Group.name` — ce qui rend une table d'appariement inutile tant que la base est
alimentée par le flux lui-même. Les champs saisis localement et absents du flux (l'effectif d'une
classe, par exemple) ne sont jamais écrasés.

**L'écart avec la base est affiché**, à l'aperçu comme au bilan : une colonne « Absents du
fichier » et le détail des objets déjà en base que le flux ne mentionne pas. Rien ne leur arrive,
mais c'est cet écart qui révèle un départ, une fermeture de classe, ou un fichier qui n'est pas
celui qu'on croyait. Les enseignants **sans identifiant EPP y figurent aussi** : faute de clé
d'appariement ils ne peuvent pas être dans le fichier, et ne remonteront jamais vers STS-web.
L'écart est calculé **avant** l'écriture, sinon il ne dirait plus rien.

#### Étape « Correspondances » — deux informations que le flux ne porte pas

`Subject.discipline_id` et `Mef.ref_grade_id` sont obligatoires ; le flux ne les contient pas.
Ils sont **pré-remplis par déduction quand c'est possible, puis soumis à l'utilisateur** dans une
liste éditable — jamais devinés en silence. Une ligne laissée vide n'est pas importée et figure
dans le rapport avec sa raison.

* **Discipline d'une matière** : remontée par la chaîne matière → services qui la référencent →
  enseignants de ces services → disciplines de ces enseignants ; retenue seulement si elle est
  unique. Cette déduction **échoue souvent** — une part significative des établissements ne
  saisit pas ses services dans STS-web, et sans service la chaîne est vide. Repli : dans les flux
  où les deux nomenclatures coïncident, la discipline porte le même code que la matière.
* **Niveau d'un MEF** : déduit par inclusion du libellé de `RefGrade` dans celui du MEF
  (« 6EME SECTION SPORTIVE » porte le niveau « 6EME »), du plus long au plus court pour que
  « TERMINALE » l'emporte sur un préfixe plus court. Échoue sur les libellés abrégés (« 6ESPOR »).

Seuls les objets **à créer** sont soumis : ceux déjà en base ont leur rattachement, l'import ne
le remet pas en cause.

#### Import des services — possible, décoché par défaut

Le flux porte les services, mais un `Service` Skolastix descend obligatoirement d'un
`MefService`, que le flux ne contient pas : ni volume horaire par MEF, ni répartition classe
entière / effectif réduit / dédoublé.

L'import **crée donc le gabarit manquant à volumes nuls**, laisse la cascade native du modèle
engendrer les `Service` (`MefService.create()` → `Service.generate_from_mef_service`), et n'y
ajoute que les enseignants du flux. Il ne crée jamais un `Service` directement.

> [!IMPORTANT]
> Trois conséquences, toutes annoncées dans le rapport :
> 1. **Les volumes horaires restent à saisir en pré-rentrée** — sauf si le fichier porte une
>    section `NOMENCLATURES/PROGRAMMES`, voir ci-dessous.
> 2. **Créer un gabarit engendre un service pour toutes les classes du MEF**, y compris celles
>    dont le fichier ne mentionne pas cette matière. C'est la cascade du modèle, pas une décision
>    de l'import. Sur le jeu d'exemple à 20 classes : 311 lignes de service au fichier → 75
>    gabarits créés → 425 `Service` engendrés.
> 3. **Les services portés par un groupe ne sont pas importés** : quand le groupe couvre
>    plusieurs classes, le MEF de rattachement du gabarit n'est pas déterminable. Ils sont listés.
>
> Quand une classe appartient à plusieurs MEF, le **premier déclaré dans le fichier** porte le
> gabarit — règle déterministe faute de mieux, le flux n'indiquant pas lequel est principal.

C'est le choix de défaut le plus courant : on importe la structure — MEF, enseignants, classes —
et l'on saisit les services ensuite. Les reprendre du flux n'a d'intérêt que s'ils y sont à jour
et qu'on veut les transformer en cours.

#### `PROGRAMMES` — la source des volumes, mais pas dans ce fichier

`PROGRAMME` associe un `CODE_MEF` à un `CODE_MATIERE`, avec `CODE_MODALITE_ELECT` et surtout
`HORAIRE` — heures hebdomadaires décimales de 0.00 à 8.00. C'est **exactement la définition d'un
`MefService`**, volume compris.

> [!WARNING]
> Cette section est **PROUVÉE dans `Nomenclature.xml`** — fichier **SIECLE**, racine
> `BEE_NOMENCLATURES` — attestée par le référentiel ministériel authentique `DONNEES_REF.xml` et
> ses 1267 programmes. Elle n'a **jamais été observée dans un `sts_emp`** : ni le schéma
> reconstitué, ni les deux fichiers d'exemple ne la portent. La seule trace côté STS est un bloc
> **entièrement commenté** du lecteur de GEPI (`lecture_xml_sts_emp.php:1024-1073`), vraisem-
> blablement recopié du lecteur SIECLE puis désactivé faute de trouver quoi que ce soit.

L'import la lit donc **de façon défensive** : si un `sts_emp` en porte une, l'horaire alimente
`weekly_duration_full_class_minutes` du gabarit et la modalité d'élection le complète ; sinon le
gabarit est créé à volumes nuls comme avant. Aucune dépendance, aucun coût.

Les deux jeux d'exemple du dossier d'analyse en portent désormais une, reprise de leur propre
`Nomenclature.xml`. Sur le jeu à 20 classes, cela donne **116 gabarits sur 174 avec un volume
horaire** et une modalité d'élection, au lieu de 174 à zéro. C'est une illustration, pas une
attestation : le niveau de preuve de cette section dans un `sts_emp` réel reste SUPPOSÉ.

L'horaire va **entièrement en classe entière** : le programme donne un volume total, jamais sa
répartition entre classe entière, effectif réduit et dédoublé — c'est au planificateur de la
ventiler. Il est arrondi au pas horaire de la grille, faute de quoi la contrainte de multiple du
modèle le refuserait.

Obtenir les volumes de façon fiable suppose donc d'aller les chercher dans `Nomenclature.xml`,
c'est-à-dire **un import SIECLE distinct**, avec son propre fichier et son propre geste — pas un
second fichier réclamé par l'import STS.

#### Les codes du flux sont des clés

Un code reçu du flux est repris **tel quel**, jamais réécrit ni suffixé : le `CODE_GESTION` d'une
matière devient son `Subject.code`, l'identifiant EPP devient le `Teacher.code`. Les suffixer
leur ferait perdre leur qualité de clé, et le prochain import ne retrouverait plus
l'enregistrement.

Si le code est déjà porté par un **autre** enregistrement de la base, c'est un conflit de données
et non un doublon à contourner : l'objet est laissé de côté et le rapport nomme l'occupant du
code, à l'utilisateur de trancher.

### Alternances (lot C) — implémenté

L'alternance attendue par STS n'est pas une fraction (un « 36/36 » n'est qu'une présentation
dérivée) mais un **calendrier nommé** : la liste explicite des semaines pendant lesquelles ses
cours ont lieu. Côté Skolastix elle correspond à la **combinatoire du `week_type`
d'un cours et de la liste de ses périodes**.

Trois objets, dont deux créés :

*   **`Holidays`** : `name`, `begin_date`, `end_date`, avec contrôle `begin_date < end_date` et
    `contains(jour)`.
*   **`WeekCalendar`** : `begin_date` (**unique**) et `week_type` (`A` ou `B` — `W` refusé, une
    semaine calendaire est d'un côté ou de l'autre). `end_date` vaut `begin_date + 6` **raboté**
    par les vacances et la fin d'année. `begin_date` ne peut être ni antérieur au début d'année,
    ni situé pendant des vacances.
    `generate_week_calendar(db, first_week_type="A")` engendre l'année entière, est **idempotent**,
    et **saute les semaines de vacances sans consommer un tour d'alternance** : la semaine qui suit
    des vacances reprend là où la précédente s'était arrêtée. La borne basse est normalisée au
    lundi de la semaine de rentrée, sans quoi cette semaine-là serait refusée par sa propre
    contrainte.
*   **`Alternation`** (auparavant une coquille vide : `code`, `name`, `color`, référencée nulle
    part) porte désormais `code`, `name`, `long_name`, `week_type` et `period_ids`.
    `Alternation.week_calendar_ids` est un **many-to-many calculé non stocké** vers `WeekCalendar`
    qui retourne toutes les `WeekCalendar` de même `week_type` que l'alternance **et** intersectant
    au moins l'une des périodes de `period_ids`.

Sur le cours, `alternation_id` est un champ **calculé et stocké** (§15.F), alimenté par
`Alternation.search_or_create(week_type, period_list)` qui retourne l'alternance existante ou la
crée — **l'ordre des périodes dans `period_list` n'est pas discriminant** (comparaison sur
ensembles).

**Un cours en `Q` n'a pas d'alternance, et ne peut pas s'en voir attribuer une.** Il n'existe pas
de calendrier « une semaine sur deux, on ne sait pas laquelle ». `alternation_id` figure parmi les
champs déclencheurs de son propre calcul : écrire ce champ ne le fixe pas, cela relance le calcul
qui l'écrase — c'est ce qui rend le rattachement impossible, y compris par l'API générique, sans
avoir à lever une erreur sur un champ que personne n'est censé saisir. L'alternance apparaît
d'elle-même quand la résolution automatique a fixé `A` ou `B`.

> [!IMPORTANT]
> **Le solveur ne doit rien savoir de tout cela.** C'est un solveur **annuel** : il raisonne sur
> une semaine type et sur `CourseWeekType` (`A`/`B`/`W`/`Q`), et il n'a pas à connaître la
> déclinaison en semaines calendaires précises. `WeekCalendar` et `Alternation` servent
> exclusivement à produire ce que STS-web attend et à l'affichage ; ils n'entrent jamais dans les
> faits passés au moteur de résolution.
>
> `Course.week_type` reste donc l'entrée du solveur, inchangée, et la résolution automatique de
> `Q` en `A`/`B` reste son affaire. `alternation_id` est un champ dérivé, calculé après coup.
> Ce lot est délibérément séparé de l'import, qui n'en dépend pas.

### Export du flux montant (lot D) — implémenté, partiel par construction

Trois des quatre familles de données que STS-web attend (services avec volumes, ARE, indemnités)
ont des balises **inconnues** : aucune source disponible ne les documente. Seuls les cours, leurs
alternances et la coquille des services le sont. Le fichier produit est donc **partiel par
construction**, et le wizard le dit en toutes lettres dans son encart bleu — comme pour l'import,
la fonction est annoncée expérimentale et un `emp_sts` réel pseudonymisé est sollicité.

#### Trois niveaux d'exclusion — et une conformité qui n'est PAS une exclusion

`is_excluded_from_sts` existe sur **`Subject`**, **`Division`** et **`Course`**. Aucun n'est
redondant : ils répondent à trois gestes différents — exclure un enseignement, exclure une classe,
exclure un cours. Ce sont les **seules** exclusions *voulues* par l'utilisateur, et `Course.
is_in_sts_scope` ne couvre plus qu'elles.

`Course.is_exported_to_sts` ajoute au périmètre quatre critères **techniques**, qu'aucun
utilisateur n'a choisis : pondération non nulle et conforme à la nomenclature STS-web, modalité
conforme, mode d'élection conforme (s'il est renseigné — le champ est facultatif), quinzaine
tranchée (un cours en `Q` ne part pas, faute d'alternance à déclarer).

> [!IMPORTANT]
> **Un défaut technique n'est pas une exclusion voulue, et ne doit donc jamais être silencieux.**
> C'est pour cette raison précise que `is_in_sts_scope` et `is_exported_to_sts` restent deux
> propriétés distinctes : un cours qui échoue sur un des quatre critères techniques reste « en
> périmètre » (`is_in_sts_scope` reste vrai), ce qui permet à `sts_audit.py` de le désigner par une
> anomalie **bloquante** dédiée à chaque critère plutôt que de le laisser disparaître de l'export
> sans qu'un mot ne le dise. Avant cette distinction, une pondération nulle non voulue disparaissait
> ainsi en silence — exactement le défaut que cette séparation corrige.

#### Pondération, modalité, mode d'élection : trois nomenclatures fermées (`StsComplianceMixin`)

`Course.weighting_coefficient_id`, `Course.modality_id` et `Course.election_method_id` pointent
chacun vers une table de référence (`RefWeightingCoefficient`, `Modality`, `RefElectionMethod`)
plutôt qu'une valeur libre — seul moyen de savoir si la valeur choisie appartient à la nomenclature
STS-web (`is_sts_compliant`) ou n'est qu'une conviction locale de l'établissement, potentiellement
rejetée à la remontée.

Les trois tables partagent **`StsComplianceMixin`** (`backend/app/models/sts_compliance.py`) :
- `is_sts_compliant` n'est **jamais** modifiable par l'API, ni à la création ni en édition — seul
  un `INSERT` SQL brut (les seeds de `init_db.py`, qui ne passent pas par `create()`) peut le
  poser à vrai. Une valeur identique à l'existante n'est pas un changement et passe silencieusement
  (un formulaire réémet l'enregistrement complet à chaque sauvegarde, champs en lecture seule
  compris) ; toute tentative de la faire *varier* est refusée.
- Une ligne conforme (`is_sts_compliant=True`) ne se supprime **jamais**, qu'elle soit référencée
  ou non. Une ligne non conforme reste une donnée ordinaire, protégée seulement si elle est
  effectivement utilisée (`ondelete=RESTRICT` côté clé étrangère, comme `modality_id`).

**Aucune conversion flottant → pointeur nulle part.** `MefService.weighting_coefficient_id` est la
seule saisie ; `Service` le recopie tel quel à la génération (voir `Service.
_MEF_SERVICE_MIRROR_FIELDS`), et `Course` le recopie à son tour depuis le `Service` d'origine (voir
`wizard_course_generation.py`) — la FK voyage à l'identique sur toute la chaîne MefService → Service
→ Course, jamais une valeur à retrouver ou créer après coup.

La nomenclature seedée par `init_db.py` : `1.00`, `0.25`, `0.5`, `0.75`, `1.25`, `1.5` — toutes
`is_sts_compliant=True` (posé par les données du module `timetable_french`). `1.00` est seedée EN PREMIER pour que le défaut (`id=1`, partagé par
`Course`/`CourseTeacherWeighting`/`MefService`/`Service`) y corresponde. De même pour
`RefElectionMethod`, déplacée de `init_demo.py` vers `init_db.py` : c'est une nomenclature
nationale, pas une donnée de démonstration.

`Course.weighting_coefficient_id` a remplacé un flottant scalaire ; les exceptions par intervenant
vivent dans une table dédiée, **`CourseTeacherWeighting`** (`course_id`, `teacher_id`,
`weighting_coefficient_id`, unicité du couple), et non dans une colonne sur `course_teachers` qui
est une simple `Table()` écrite par le mécanisme générique des `_ids`. `Course.weighting_for
(teacher_id)` est le **seul** point de lecture : la sienne si une exception est saisie, sinon celle
du cours.

STS-web n'accepte qu'une pondération par service. Plutôt qu'un arbitrage silencieux,
`has_heterogeneous_weighting` le signale en **avertissement** et l'export retient celle du cours.

#### Audit préalable (`backend/app/modules/timetable_french/models/sts_audit.py`)

Module pur, deux sévérités : **bloquant** sur les anomalies structurelles (le fichier serait rejeté
ou faux), **avertissement** sur les écarts de volume. Quinze contrôles repris des trois logiciels
comparés et de la conformité aux trois nomenclatures ci-dessus, dont : cours non placés, cours sans
public, cours composés non décomposés, co-enseignement non déclaré, enseignants sans identifiant
EPP **ou dont l'identifiant n'est pas numérique**, matières dont le code nomenclature est absent ou
mal formé (six caractères, chiffres et majuscules), groupes à effectif nul, groupes sans division
d'appartenance, classes sans MEF, alternance ne couvrant **aucune** semaine, quinzaines non
tranchées, **pondération nulle ou hors nomenclature** (y compris par intervenant), **modalité non
conforme**, **mode d'élection non conforme**. Les deux avertissements sont les pondérations
hétérogènes et les services non consommés.

Les contrôles de **format** (identifiant EPP numérique, code matière sur six caractères) sont dans
l'audit et non à la sérialisation, pour une raison d'usage : l'audit sait dire *quel* enseignant ou
*quelle* matière est en cause, là où un échec de validation ne parle que du document. Même logique
pour les trois contrôles de conformité : la ligne d'audit nomme le cours et la valeur fautive.

#### Génération du fichier (`backend/app/modules/timetable_french/models/sts_export.py`)

Le document est construit avec **`xml.etree.ElementTree`**, jamais par concaténation de chaînes :
c'est l'arbre qui garantit l'échappement, la fermeture des balises et l'encodage. Il est ensuite
**soumis au schéma reconstitué** (`backend/app/modules/timetable_french/models/emp_sts.xsd`, via `xmlschema`) avant
d'être rendu — dernier filet de sécurité. Un document non conforme signale un défaut du module et
non une donnée mal saisie : il lève `StsExportError` plutôt que de partir vers l'académie.

Ce que le fichier porte : `ALTERNANCES` limitées à celles réellement employées, puis
`DONNEES/STRUCTURE` avec `DIVISION` (`SERVICES` puis `MEFS_APPARTENANCE`) et `GROUPE`
(`LIBELLE_LONG`, `DIVISIONS_APPARTENANCE`, `SERVICES`). **L'ordre des enfants n'est pas un choix** :
il est repris du fichier descendant, où il est prouvé, et le schéma l'impose.

`MEFS_APPARTENANCE` et `GROUPE/LIBELLE_LONG` sont d'un niveau de preuve intermédiaire qu'il faut
distinguer du reste : leur **nom** est prouvé par le fichier descendant, seule leur **présence**
dans le montant est supposée. Rien n'y est inventé, ils sont donc écrits, et le schéma les déclare
facultatifs (`FORMATS_JUSTIFICATION.md` §9.11). Ce qui reste en dehors du fichier, ce sont les
balises dont le **nom** lui-même est inconnu — libellés de division, effectif de groupe, volumes de
service, ARE, indemnités : celles-là, les écrire supposerait de leur inventer un nom.

Le wizard **rejoue l'audit** au moment de générer, plutôt que de se fier au résultat de l'étape
précédente : entre les deux, l'utilisateur a pu corriger les anomalies dans un autre onglet — ou
les aggraver. Le fichier descend par un champ binaire (§15.Q), sans écriture disque côté serveur.

---

## Success Criteria *(mandatory)*


### Measurable Outcomes

- **SC-001**: Le temps nécessaire à un développeur pour ajouter un nouvel écran de saisie basique (ex: matières) est réduit de 70% grâce au socle CRUD générique.
- **SC-002**: L'utilisateur peut visualiser et analyser d'un coup d'œil les caractéristiques consolidées de 5 cours sélectionnés en moins de 1 seconde via la Fiche T.
- **SC-003**: Le solveur respecte à 100% les indisponibilités strictes (créneaux rouges) saisies sur la grille pour l'ensemble des ressources (enseignants, salles, classes, équipements).
- **SC-004**: Les souhaits d'absence (oranges, évités) et de présence (verts, favorisés) sont respectés à plus de 90% sur l'ensemble des ressources lors de la résolution automatique.
- **SC-005**: Navigation fluide : l'utilisateur peut basculer entre n'importe quel onglet configuré de l'arbre en moins de 100ms.
- **SC-006**: Redimensionnement précis : les largeurs des panneaux verticaux s'adaptent de façon pixel-perfect par rapport aux mouvements de souris (glisser-déposer) sur la barre de séparation (splitter).

## Assumptions
 
- L'interface s'intègre harmonieusement avec le design existant en utilisant TailwindCSS et Vue 3.
- Les données de vœux et d'alternance sont persistées dans la base SQLite existante via des migrations adaptées.
- Le solveur de base reste performant (recherche d'une solution stable et valide en < 10s) sous le volume cible de la structure pilote (jusqu'à 500 élèves, 40 enseignants, 30 salles, 20 classes / divisions).
- Le thème visuel de l'application est unifié sous une apparence claire haut de gamme en gris/blanc cassé bg-gray-300 pour offrir une base de contraste soignée.