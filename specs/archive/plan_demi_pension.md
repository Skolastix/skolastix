# Plan : demi-pension et élève sans classe

> **Statut : terminé le 24 décembre 2026 — chantiers A (élève sans classe) et B (demi-pension) livrés.** Document de suivi d'un chantier
> au long cours (voir AGENTS.md, « Cycle d'une évolution »), archivé une fois terminé : ses conclusions
> durables sont dans `spec.md` (BR-006, §0ter, §6ter) et `architecture.md` (§ 26.D).

## 1. L'essentiel

**Objectif.** Garantir à chaque élève et à chaque enseignant le temps de déjeuner, en laissant le
logiciel choisir à quel service de demi-pension chaque classe déjeune, sans dépasser la capacité du
réfectoire. Aujourd'hui, rien ne protège le midi : la minimisation des trous pousse même le
solveur à le remplir.

**Ce qui est spécifié** (rien n'est implémenté) :
- [spec.md](../spec.md), **BR-006 « Demi-pension »** : deux règles dans le même calcul, la règle 1
  « un service libre » (une question d'horaire) et la règle 2 « capacité des services » (une
  question de nombre) ; deux modes d'évaluation des classes, « par classe » (prudent, sans donnée
  élève) et « par élèves » (profils réels, régime et jours de cantine) ; un réglage visible
  « Automatique / Par classe / Par élèves » ; 18 scénarios d'acceptation ;
- [spec.md](../spec.md), **§0ter `HalfBoardService`** : services à heures fixes (début + durée), jours,
  publics, capacité en élèves, réglage du mode, contrôle par l'assistant « Grille horaire » ;
- [spec.md](../spec.md), **§6ter, « Élève sans classe »** : la classe d'un élève devient facultative,
  pour importer de SIECLE les nouveaux inscrits avant leur affectation ;
- [architecture.md](../architecture.md), **§26.D** : un seul code moteur pour les deux modes, une
  seule fonction de résolution du mode, capacité regroupée par jour (flot maximal).

**Deux chantiers.** L'élève sans classe (chantier A) ne dépend de rien. La demi-pension
(chantier B) n'en dépend que pour son mode automatique, qui se rabat sur « au moins un élève dans
l'établissement » tant que A n'est pas fait. On peut donc livrer B1 à B5 avant A si la
demi-pension est plus urgente.

**Ce que chaque lot contient toujours**, et que les lots ne répètent pas : la spec et
l'architecture tenues à jour, les catalogues de traduction (`en.po`), les données de
démonstration (`init_demo.py`), les tests du lot (les tests Python seulement si du code Python a
changé), une vérification dans le navigateur quand un écran change, et un commit. Une migration
de module s'écrit **avant** de monter la version du manifeste (le serveur de développement met
les bases à jour dès qu'il voit la nouvelle version).

## 2. Suivi

| Lot | Contenu | Taille | État |
|---|---|---|---|
| A1 | Élève sans classe : modèle et intégrité | M | fait |
| A2 | Élève sans classe : lectures qui supposent une classe | M | fait |
| A3 | Élève sans classe : import SIECLE et assistants de pré-rentrée | M | fait |
| A4 | Élève sans classe : tableau de bord et documentation | S | fait |
| B1 | Demi-pension : données et paramétrage | M | fait |
| B2 | Demi-pension : préparation des données du calcul | M | fait |
| B3 | Demi-pension : règle 1 dans les deux moteurs | L | fait |
| B4 | Demi-pension : libellés, alertes et assistants | S | fait |
| B5 | Demi-pension : documentation de l'étape 1 | S | fait |
| B6 | Demi-pension : règle 2, capacité | L | fait |
| B7 | Demi-pension : restitution et documentation de l'étape 2 | M | fait |

Tailles indicatives : S, quelques heures ; M, une à deux journées ; L, plusieurs journées.

## 3. Chantier A — Élève sans classe

### A1. Modèle et intégrité (`base_school`)
- `Student.division_id` facultatif ; `ondelete` passe de `CASCADE` à `SET NULL` : supprimer une
  classe ne supprime plus ses élèves, ils redeviennent sans classe.
- Intégrité : cohérence MEF/classe vérifiée seulement si l'élève a une classe ; un changement ou un
  retrait de classe clôt les appartenances ouvertes aux parties de l'ancienne classe.
- Migration `base_school` 1.4.0 → 1.5.0. Sous SQLite, rendre une colonne facultative et changer
  son `ondelete` impose de reconstruire la table.
- **Tests** : créer un élève sans classe (MEF exigé) ; cohérence MEF/classe seulement avec une
  classe ; changement de classe qui clôt les liens ; suppression d'une classe ; migration d'une base
  existante.

### A2. Lectures qui supposent une classe
- Revue des endroits qui lisent la classe de l'élève, chacun devant ignorer ou signaler l'élève
  sans classe : `student_timetable.py`, `reports/timetable.py`, `course.py` (élèves d'un cours),
  `group.py`, `mef.py`, `service_planning.py`, `timetable_quality.py` (profils),
  `eleves_export.py`, `sts_audit.py`, `course_placement_common.py`,
  `classroom_assignment_common.py`. La liste se vérifie au début du lot (`git grep`).
- Interface : classe facultative sur la fiche élève (le schéma générique suit le modèle), filtre
  « Sans classe » dans la liste des élèves.
- **Tests** : un test par endroit corrigé, avec un élève sans classe dans le jeu de données : ni
  plantage, ni élève compté à tort.

### A3. Import SIECLE et assistants de pré-rentrée
- `eleves_import.py` : l'élève sans structure de classe est créé sans classe (si son MEF existe)
  au lieu d'être écarté ; ses groupes restent écartés, avec un motif reformulé.
- « Affecter les élèves aux classes » (`student_class_assignment.py`) : le périmètre inclut les
  élèves sans classe, qu'il place.
- « Générer les groupes de spécialité » : signale le nombre d'élèves du niveau encore sans classe.
- **Tests** : fichier SIECLE de test avec un élève sans structure de classe ; assistant
  d'affectation qui place les élèves sans classe ; avertissement de l'assistant des spécialités.

### A4. Tableau de bord et documentation
- Point « Élèves sans classe » à l'étape Élèves (`base_school/ui.json`, sur le modèle de
  « Classes sans élève ») ; moyennes de trous par élève limitées aux élèves qui ont une classe.
- Doc utilisateur [chef_etablissement_doc.md](../../user_doc/chef_etablissement_doc.md) : §5.1
  (import), §6.4 (Élèves), §11 (de la pré-rentrée à l'emploi du temps), FAQ.
- **Tests** : compteur du tableau de bord, dénominateur des moyennes.

## 4. Chantier B — Demi-pension

### B1. Données et paramétrage (`timetable_base`)
- Modèle `HalfBoardService` et ses validations : début et durée multiples du pas, service dans les
  heures d'ouverture de chacun de ses jours, au moins un jour, au moins un public.
- Mode d'évaluation par établissement, `School.half_board_evaluation_mode` (`auto` / `division` / `students`), plutôt qu'un réglage système : le widget des réglages système ne sait pas présenter une liste propre à un module, et une cité scolaire peut régler chaque établissement ; case
  `half_board_exempt` sur les contraintes enseignant et classe.
- Écran **Paramètres > Demi-pension** : liste des services et réglage du mode, avec les composants
  génériques ; services en surimpression sur la grille (`displayBreaks`).
- Assistant « Grille horaire » : l'étape de confirmation liste les services devenus non
  conformes ; le calcul refuse alors de démarrer, et le tableau de bord les signale.
- Migration `timetable_base` 1.6.0 → 1.7.0.
- **Tests** : validations du modèle ; services non conformes dans l'assistant de grille ; refus de
  démarrer le calcul ; API de l'écran ; surimpression sur la grille (Vitest).

### B2. Préparation des données du calcul
- Dans `course_placement_common.py` : chargement des services et des dispenses ; **une seule
  fonction de résolution du mode** (automatique → par élèves ou par classe), appelée par le calcul,
  le score, l'aide au placement et le tableau de bord ; pour chaque classe, des profils (listes de
  cours et effectifs par jour) :
  - mode « par classe » : un seul profil, tous les cours de la classe, effectif prévisionnel ;
  - mode « par élèves » : les profils réels (`student_profiles`), nombre de demi-pensionnaires par
    jour.
- **Tests** (Python) : résolution du mode dans ses trois cas ; profils dans les deux modes ;
  effectifs par jour selon le régime et les jours de repas ; fusion des profils identiques.

### B3. Règle 1 dans les deux moteurs
- Contraintes `division_half_board` et `teacher_half_board` : Timefold (`constraints.py`) et
  SolverForge (`constraints.rs`, `domain.rs`, transmission des données par
  `klepsydrix_solver_py` et `klepsydrix_solver_wasm`).
- Déduction du service dans le calcul des trous (BR-003), dans les deux moteurs et dans le calcul
  Rust des trous du tableau de bord.
- Recompilation : module Python en `--release`, WebAssembly.
- **Tests** : scénarios 1 à 11 de BR-006 dans `test_rules_enforced_by_both_engines.py` (le n°8
  dans les deux modes) ; n°4 (aucun service, résultat inchangé) ; tests différentiels
  Timefold/SolverForge ; `solve_tests.rs` ; une vraie résolution sur la base de démonstration.

### B4. Libellés, alertes et assistants
- Libellé « Demi-pension : aucun service libre » dans `solver.ts` et l'explication du score ;
  l'alerte après un déplacement (BR-005) le nomme.
- Assistants « Placement automatique » et « Optimiser » : affichent le mode retenu, sa raison et un
  lien vers le réglage.
- Point du tableau de bord « Élèves ou enseignants sans pause déjeuner ».
- **Tests** : Vitest (`solver.test.ts`) ; affichage du mode dans l'assistant ; vérification dans le
  navigateur (déplacer un cours sur le midi déclenche l'alerte).

### B5. Documentation de l'étape 1
- Doc utilisateur : [comment_le_logiciel_calcule.md](../../user_doc/comment_le_logiciel_calcule.md)
  (section « Demi-pension » dans les règles strictes, les deux modes, une phrase sur les trous) ;
  [chef_etablissement_doc.md](../../user_doc/chef_etablissement_doc.md) (paramétrage, §8.1, FAQ).
- BR-006 : « règle 1 implémentée » ; `architecture.md` §26.D complété.
- En option : compétence « bilan avant calcul » de l'assistant IA.

### B6. Règle 2 : capacité
- Champ `Student.half_board_days` (migration, fiche élève, saisie en multisélection).
- Contrainte `half_board_capacity`, regroupée par jour, avec un petit flot maximal en Rust et en
  Python.
- Avertissement au lancement : nombre d'élèves sans régime renseigné.
- Aide « Répartir également » sur l'écran des services.
- Mesure de performance sur une base réelle.
- **Tests** : scénarios 12 à 17 dans les deux moteurs ; tests unitaires du flot (Rust et Python) ;
  avertissement des élèves sans régime ; calcul de « Répartir également ».

### B7. Restitution et documentation de l'étape 2
- État ou écran « Répartition au réfectoire » : par jour et par service, les classes ou groupes et
  le nombre d'élèves.
- Point du tableau de bord « Capacité d'un service dépassée ».
- Doc utilisateur (capacité, jours de cantine, restitution) ; BR-006 et §26.D « implémentés ».
- **Tests** : état de restitution, point du tableau de bord, parcours complet dans le navigateur.

## 5. Repères

- **Concurrents** (manuels dans `/home/ubuntu/edt_analysis/`) : EDT (Index Éducation),
  Charlemagne et UnDeuxTemps évaluent tous la demi-pension par classe entière ; EDT et UnDeuxTemps
  comptent la capacité en nombre de classes, UnDeuxTemps aussi en places réelles à partir d'un
  nombre de demi-pensionnaires par classe. Le mode « par élèves » de Skolastix va plus loin.
- **Décisions prises en cours de conception** : un seul terme, « demi-pension » ; capacité comptée
  en élèves ; services stockés en début + durée, sans référence à un créneau ; seuls comptent pour
  la capacité les demi-pensionnaires qui déjeunent ce jour-là (mode « par élèves ») ; deux modes
  plutôt qu'un calcul gradué par partition, jugé trop compliqué ; le mode est un réglage visible,
  jamais modifié par un assistant.
