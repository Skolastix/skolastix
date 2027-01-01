# Feuille de route fonctionnelle — lots

Les lots fonctionnels envisagés pour l'implémentation complète de Skolastix (anciennement dans
le `README.md`). C'est une liste d'intentions, pas un état d'avancement : le comportement réel de
l'application est décrit par [spec.md](spec.md) et les guides de [user_doc/](../user_doc/).


### 1. Socle de l'architecture
*Réalisé (V1, mai 2026) : spécification supprimée depuis, son contenu encore utile est repris dans
`architecture.md` §2.D et §8.B.3.* Ce lot définissait le périmètre d'une V1 "Tranche Verticale" pour Skolastix. L'objectif est de poser une première version fonctionnelle complète d'un flux d'emploi du temps, de sa persistance à son optimisation automatique via un moteur de contraintes, jusqu'à sa visualisation dans une interface utilisateur interactive de qualité professionnelle.

### 2. Emploi du temps annuel
- IHM
    - Composants d'IHM de base : onglets/pannels, tables et formulaires génériques
    - Composants d'IHM spécifiques : composant "préférences", composant emploi du temps / planning, fiche T (fiche récapitulative des cours d'une sélection)
    - Visualiseur : choisir les jours affichés, une case par jour où l'établissement a des créneaux
      dans les réglages de la grille (toutes cochées par défaut, mémorisées par base). Repris tel
      quel par le visualiseur de la gestion quotidienne (lot 4), avec des valeurs relatives
      (aujourd'hui, demain, jusqu'à la fin de la semaine) — voir
      [reflexion_annees_versions_edt_quotidien.md](reflexion_annees_versions_edt_quotidien.md) §11.2.
      *Fait le 2026-12-30 pour l'annuel* (`spec.md`, « Filtres Cumulatifs » § 5 ;
      `architecture.md` § 15.AL)

- Modélisation des ressources de l'emploi du temps:
    - Classes / parties de classe / groupes d'élèves
    - Enseignants / équipes pédagogiques
    - Personnels non-enseignants (surveillance, vie scolaire)
    - Matières / Disciplines
    - Matériels
    - Salles / sites / groupes de salles
    - Créneaux temporels
    - Cours
    - Ajout d'un commentaire à l'objet préférence et à l'objet contrainte

- Calculs : 
    - Intégration du moteur de contraintes pour la résolution de l'emploi du temps
    - Planification avancée annuelle (Alternances A/B, Groupes)
    - Expliquer à l'utilisateur pourquoi il n'est pas possible de placer un cours sur tel créneau
    - Montrer sur le calendrier les "poids" des différentes créeaux sur lesquels on pourrait placer un cours
    - Lister tous les cours non placés qui peuvent aller dans ce créeaux (et les classer par "poids")
    - Afficher les permuttaions possibles de cours déjà placés.
    - Voir les salles libres sur un créneau et les cours sans salle
    - Demi-pension : garantir à chaque classe et à chaque enseignant un service de repas libre,
      sans en imposer l'heure, et respecter la capacité de chaque service en élèves — fait le
      2026-12-24 (`spec.md`, BR-006 ; `archive/plan_demi_pension.md`)
    - Sites distants : temps de trajet entre sites, changement de site aux seules pauses, nombre
      maximal de changements de site par jour et par semaine (enseignants, classes), site d'un
      cours déduit de ses salles (un seul site par groupe de salles), site sur la grille et dans la
      Fiche T — fait le 2026-12-25, dans les deux moteurs (`spec.md`, BR-007)
    - Placer une sélection de cours (le reste gelé), depuis le menu « Actions » de la liste des
      cours — fait le 2026-12-27, dans les deux moteurs et dans le navigateur (`spec.md`,
      « Placer une sélection de cours » ; `architecture.md` § 26.D, `PlacementScope`) ; complété
      le même jour du gel souple (déplacer d'autres cours seulement s'il le faut), d'un arrêt
      « sans amélioration » réglable et d'un bilan de fin de calcul
    - Placer d'abord les cours les plus contraints lors de la construction de la solution
      initiale (tri par difficulté, équivalent d'un « First Fit Decreasing ») — mesuré et adopté
      le 2026-12-27 (`architecture.md` § 26.K, outil `backend/tools/bench_construction_order.py`)
    - Lenteur de la construction : 23 règles de matière formaient toutes les paires (ou triplets)
      de cours avant de chercher une règle saisie — réécrites pour partir des règles, dans les deux
      moteurs, le 2026-12-28. SolverForge construit 252 cours en 1 s (non fini en 300 s avant),
      Timefold en 80 s (non fini en 180 s avant) (`architecture.md` § 26.L)
    - Recherche locale de SolverForge qui n'améliorait rien (menu « Optimisation » sans effet) :
      coups de semaine sans effet acceptés en boucle et recherche par défaut du crate inadaptée —
      corrigé le 2026-12-28 (semaine sans choix pour un cours hebdomadaire, acceptation tardive,
      recuit simulé pour la passe souple du gel). SolverForge finit désormais devant Timefold sur
      les quatre jeux de mesure (`architecture.md` § 26.M)
    - Construction de SolverForge en `CheapestInsertion` (meilleur créneau au lieu du premier) —
      adopté le 2026-12-28 : même construction que Timefold, 30 à 70 fois plus vite, première
      solution faisable avec trois fois moins de trous (`architecture.md` § 26.K)
    - Lenteur révélée par le jeu de démonstration refondu (lycée de 455 élèves en barrettes) : le
      placement du lycée calait vers 85 cours sur 318 ; les règles de matière, cause principale,
      vérifient désormais la classe commune dès la jointure et l'indexent sur la matière — lycée
      placé en 75 s, le 2026-12-28 (`architecture.md` § 26.L et § 34.D)
    - Trou du modèle de conflits (classe entière contre groupe d'une classe à une seule partition,
      deux cours d'un même groupe) : règle « Conflit de partie de classe » ajoutée le 2026-12-28,
      dans les deux moteurs (`spec.md` BR-001, `architecture.md` § 34.D)
    - Longueur des noms de groupe STS : la limite de 8 caractères (`sts_naming.py`) est gardée
      (décision du 2026-12-28). La contradiction apparente venait de `3AGL1.GR.1`, nom de groupe
      d'un export d'emploi du temps lu par GEPI et non code STS-web, et du fichier d'exemple
      `emp_sts` (codes de 9 caractères, raccourcis à l'import de la démonstration)

- Paramétrage : 
    - du calendrier de l'année (jours travaillés, horaires, etc) de chaque établissement
    - de l'établissement
    - des disciplines et de leurs enseignants


### 3. Pré-rentrée
- Gestion du TRMD
- Paramétrage des spécificités et parcours de formation (Options 2ndes, Spécialités 1eres et Terminales...)
- Génération automatique des cours
- Affections automatique des élèves aux classes
- Génération automatique des groupes et affectation automatique des élèves aux groupes
- Fonction d'ajustement en masse des liens entre groupes en fonction de la répartition des élèvs dans les groupes
  (livrée le 2026-12-30 : « Supprimer les liens facultatifs », lot 5 de
  [archive/proposition_pre_rentree.md](archive/proposition_pre_rentree.md))
- Restes de la proposition Pré-rentrée (archivée le 2026-12-31) :
  - ventilation par discipline (`TrmdBudget`) affichée dans le panneau de dotation de l'écran
    « TRMD et dotation » : lignes « Ventilé » et « Reste à ventiler », point à traiter « Ventilation
    au-delà de la DHG » (cible de la décision 6) ;
  - ce qu'EDT fait et que Skolastix ne fait pas encore (tri du 2026-12-31 ; seuls les points non
    écartés restent ici) :
    - nombre de groupes corrigeable à la main (groupes de besoins) : le calcul (2 pour un
      dédoublement, selon la mutualisation pour un effectif réduit) reste la valeur par défaut, avec
      une retouche locale qui reste en place, comme les retouches de services — priorité moyenne ;
    - « Nb. prof. supp. » sur un alignement : un champ « groupes supplémentaires » (3 classes
      alignées, 4 groupes donc 4 professeurs), compté dans le besoin du TRMD et qui génère les cours
      en plus ; cas réel en LV2 et en spécialités — priorité moyenne ;
    - sous-services d'un service de classe (« Détailler le service », ex. FRANÇAIS 4 h en classe
      entière + 12 h FRANÇAIS UPE2A en effectif réduit) : un service propre à une classe, sans ligne
      de MEF, ou une ligne de MEF limitée à certaines classes — demande une proposition dédiée ;
    - colonne « durée par élève » dans la saisie des services : champ calculé (heures que suit un
      élève), en colonne dans « Services par classe » et dans les lignes de MEF, avec un total par
      classe — peu coûteux, en attente d'accord.


### 4. Emploi du temps opérationnel (hebdomadaire)
- Déclinaison de l'emploi du temps annuel en emploi du temps hebdomadaire
- Gestion des suppressions / ajouts de cours
- Gestion des remplacements et absences de professeurs/personnels
- Gestion des changements de salles
- Gestion des élèves et de leurs responsables
- Gestion des services de la demi-pension 
- Rafinement de l'affichage de la grille pour impression
- Gestion des récréations (par classe)
- Gérer des groupes à effectfi variable, et la liste des participants à la semaine
- Élèves détachés et aménagements d'emploi du temps : *fait le 2026-12-24* (lignes de l'élève,
  emploi du temps effectif, ressource du solveur, Fiche T, impression, accompagnants AESH, dates
  qui suivent le projet — `spec.md`, section du même nom). Restes :
    - ~~filtre « Élève » du visualiseur~~ : *fait le 2026-12-27* (morceaux de cours, bandeau) ;
      reste la recherche des élèves sur le serveur au-delà de quelques milliers d'élèves ;
    - droit pour un enseignant de détacher un élève dans ses propres cours ;
    - mentions « détaché » et « partiel » sur la feuille d'appel, aménagements datés appliqués aux
      séances (avec l'emploi du temps quotidien) ;
    - dispenses annuelles, avec le module de suivi des absences ;
    - accompagnants : détail des heures par lien, couleur selon l'écart à la notification.
- Gestion des permanences / CDI
- Listes de présence pour le PPMS : où est chaque élève à un instant donné, imprimables ou
  consultables hors ligne
- Autorisations de sortie des élèves (distinctes du régime) et listes d'entrées et de sorties,
  recalculées quand une séance est annulée
- Recherche des salles disponibles
- Gestion des statistiques
- Fonction permettant de supprimer tous les liens inutiles entre parties de classe une fois les élèves affectées aux parties de classe.
  *Réflexion en cours (décembre 2026) : application datée du modèle au quotidien, séances
  matérialisées, absences, diffusion, archivage des référentiels — voir
  [reflexion_annees_versions_edt_quotidien.md](reflexion_annees_versions_edt_quotidien.md).*

### 5. Imports et export des données
- Import des fichiers SIECLE / STSWeb
- Export des données vers STSWeb (groupe, affectation des élèves aux groupes, emploi du temps)
- Intégration des webservices Omogen (anciennement Netsynchro)
- Import / export génériques (CSV, XLSX, ODS ; XML écarté pour l'instant) — voir [plan_import_export.md](archive/plan_import_export.md)
- Capacité à exporter des données tabulaires via CTR/Cmd + C / CTRL/Cmd + V dans un tableur (libreoffice / excel ...)
- Capacité à importer des données tabulaires via CTRL/Cmd + C / CTRL/Cmd + V depuis un tableur (libreoffice / excel ...)

### 6. Conseils de classe
- Paramétrage des délégués des parents et des élèves sur les classes
- Planification des conseils de classe
- Génération automatique des créneaux de conseil de classe

### 7. Rencontres parents professeurs
- Paramétrage des rencontres parents professeurs
- Collecte des vœux des parents et des professeurs
- Génération automatique des créneaux de rencontre

### 8. Gestion des utilisateurs et des droits
- Intégration d'une gestion fine des droits d'accès
- Intégration d'une gestion des permissions par profil
- Connexion locale ou via SSO
- Traçabilité des actions (qui a fait quoi, quand)
  
### 9. Communication avec les acteurs
- Impression des emplois du temps (PDF)
- Publication des emplois du temps (portail intranet / ENT)
- Envoi d'emails / SMS / notifications aux parents / professeurs / élèves
  *Notifications Web Push livrées pour les personnels (décembre 2026, fin d'un calcul serveur) —
  `architecture.md` § 32.E ; les familles suivront l'emploi du temps quotidien
  ([plan_montee_en_charge_multi_base.md](plan_montee_en_charge_multi_base.md) §3.6), avec une file
  d'envoi en base et la prise en charge de `pushsubscriptionchange`.*

### 10. Ergonomie / pilotage
- Intégration d'un "cockpit" pour visualiser les indicateurs clés du quotient
  *Première étape implémentée (décembre 2026) : le « Tableau de bord » (frise d'avancement, points
  à traiter, dotation horaire globale, trous hebdomadaires moyens par élève et par enseignant) —
  voir `spec.md`, « Tableau de bord », et `architecture.md` § 28.Q. Suite : les points à traiter
  non encore livrés (catalogue de la spec) et les autres indicateurs de qualité.*
- Intégration de tableaux de bord de suivi de la qualité des emplois du temps
- Tablette et téléphone : restes du chantier de décembre 2026
  ([archive/plan_pwa_mobile.md](archive/plan_pwa_mobile.md) ; livré : petits écrans, application
  installable, notifications, glisser-déposer au doigt — `spec.md`, « Tablette et téléphone ») :
  - essais sur les appareils de référence (iPhone, iPad, tablette Android) : installation, remise
    des notifications, glisser au doigt (les tests automatiques tournent sur Chromium seulement) ;
  - taille de problème que le calcul dans le navigateur tient sur l'iPad de référence, et message
    clair si le moteur manque de mémoire ;
  - adresse définitive de l'application à trancher avant de l'annoncer largement (origine unique du
    plan de montée en charge, § 3.6) ;
  - consultation hors ligne (lot 5), à réexaminer après l'emploi du temps quotidien.
- Design et accessibilité : restes de l'audit de décembre 2026
  ([archive/audit_design_rgaa.md](archive/audit_design_rgaa.md), dont le plan d'action § 4) :
  - audit de conformité RGAA au sens strict (échantillon de pages, 106 critères, lecteurs d'écran) ;
  - liste générique : redimensionner et déplacer une colonne au clavier ; ne pas perdre le focus
    d'une ligne qui sort de l'affichage en mode virtuel ;
  - liste en panneau étroit (zoom à 200 %) : colonnes encore tronquées ;
  - couleur par module : titre de section du module dans le menu quand un deuxième module (Notes,
    Absences…) existera ; teintes `violet` et `raspberry` déjà prévues.
- Filtres de liste à plusieurs objets (« niveau 2 », `architecture.md` § 15.AO) : chemins pointés
  dans la popin « Filtre personnalisé » (flèche « › » pour descendre dans les champs d'une relation,
  comme Odoo) et filtre sur les sous-listes (« cours dont une salle requise est sur le site
  Annexe »). Suppose de confier le filtre au serveur : la route de lecture d'une liste accepte un
  domaine, compilé par `compile_domain` (qui suit déjà les chemins), droits vérifiés à chaque
  segment. Livré : listes multiples (contient l'un de, aucun de, texte, vide, correspond à).
- Barre du haut et sélecteur de base : restes du chantier de décembre 2026
  ([archive/proposition_barre_du_haut.md](archive/proposition_barre_du_haut.md) ; livré : menu Aide
  avec aide par écran, guide et forum, menu du compte avec langue en sous-menu, sélecteur de base en
  tête du menu, bandeau « autre onglet » — `spec.md`, « Barre du haut, aide et choix de la base ») :
  - pastille d'état des bases (en service, en préparation, archivée) et liste sans ouvrir chaque
    base : avec le catalogue d'instance (plan de montée en charge, lot 3) ;
  - comptes locaux sur plusieurs bases : fournisseur d'identité local au niveau de l'instance
    (option 2 de la proposition, § 5.3), ou serveur OpenID externe documenté pour l'hébergeur ;
  - clé `guide` sur les écrans qui n'en ont pas encore (ils héritent de leur rubrique).
- Visualiseur d'emploi du temps : restes de la revue d'ergonomie du 2026-12-23
  ([archive/visualiseur_ergonomie/maquettes.html](archive/visualiseur_ergonomie/maquettes.html), `architecture.md`
  § 15.AL ; livrés : panneau de réglages mémorisés, plein cadre, sélecteurs avec recherche, infobulle
  en français, désélection au clic extérieur, fiche T accrochée) :
  - vues enregistrées (combinaisons de filtres nommées, mémorisées dans le navigateur) ;
  - regroupement des listes des sélecteurs (classes par niveau, enseignants par discipline) et
    information secondaire par ligne ;
  - recherche globale unique dans la barre (« 6A », « Teacher_9 », « Salle 104 »), façon facettes ;
  - infobulle : détail en clair des règles moyennes (trou de 2 h le mardi…), pas seulement des
    conflits de ressource.
- Visualiseur d'emploi du temps : restes des neuf évolutions livrées du 2026-12-27 au 2026-12-28
  ([archive/proposition_visualiseur_evolutions.md](archive/proposition_visualiseur_evolutions.md)
  § 12) :
  - fenêtre de conflit au dépôt : choisir, cours par cours, lesquels des cours gênants retirer
    (aujourd'hui il faut tous les retirer) ;
  - mise en page « une colonne par ressource » : en-têtes modifiables comme en « une grille par
    ressource », et préremplissage de la colonne à la création en dessinant.
- Assistants de calcul : restes de la proposition livrée le 2026-12-28
  ([archive/proposition_assistants_calcul.md](archive/proposition_assistants_calcul.md)) : erreur
  du serveur rattachée au champ (la contrainte « arrêt ≤ durée maximale » est signalée en bandeau),
  seconde phrase d'introduction du placement complet (maquette 3).
- Page de réglages : restes de la proposition E livrée le 2026-12-28
  ([archive/proposition_parametres_systeme.md](archive/proposition_parametres_systeme.md)) :
  - créer les lignes manquantes à la mise à niveau (lot 2 ; la valeur par défaut est lue quand la
    ligne manque, et écrite au premier enregistrement) ;
  - lien vers l'assistant « Grille horaire » à côté de la durée du créneau ;
  - réglages d'administration à part (proposition F, question ouverte n° 3).
- Texte mis en forme : suites de l'éditeur livré le 2026-12-29
  ([archive/proposition_texte_mis_en_forme.md](archive/proposition_texte_mis_en_forme.md)) :
  titres, surlignage et couleurs (§ 2), autres champs que la première vague (§ 5), champs de
  fusion des futurs modèles de publipostage (§ 6).

- Widgets relationnels : options d'Odoo qui manquent encore
  ([archive/proposition_widgets_relationnels.md](archive/proposition_widgets_relationnels.md) § 3.7 ;
  livré le 2026-12-28 : règle unique de choix du widget, one2many en liste intégrée, colonnes
  unifiées, poignée, puis `domain`, `context`, `default_order`, `decoration-*`,
  `many2many_checkboxes`, `create_text`, ajout / édition / suppression conditionnels, moyenne en
  pied de colonne, `many2one_avatar`, radio sur un many2one — `architecture.md` § 31.E) :
  - `statusbar` (many2one en barre d'étapes), si les étapes de la pré-rentrée deviennent un modèle ;
  - mode `kanban` d'un x2many (les responsables en cartes) ;
  - plusieurs boutons d'ajout (`<control>`), sans besoin identifié ;
  - `default_order` d'un `many2many` (l'ordre affiché y est celui de la table d'association).

### 11. Gestion des gros volumes d'établissements
- Migration vers PostgreSQL
  - *À tester (noté le 2026-12-30, suivi de l'audit d'architecture n° 15) :* la **restauration
    d'une base PostgreSQL** quand plusieurs processus serveur tournent (plusieurs workers et
    l'exécuteur des calculs à part, réglage par défaut du paquet depuis BACK-8). Sous SQLite, chaque
    processus suit désormais le fichier remplacé ; sous PostgreSQL, les autres processus peuvent
    garder des connexions vers l'ancienne base. Piste : `pg_terminate_backend` avant le `DROP`, et
    `pool_pre_ping`. Il faut une vraie instance PostgreSQL pour l'essayer.
- Possibilité de versionner / snapshot de la base de données (que l'on travaille en local ou sur le serveur centralisé)
  *Réflexion en cours (décembre 2026) : les essais d'emploi du temps par duplication de base (pas de
  photos dans la base), et une base par année scolaire — voir
  [reflexion_annees_versions_edt_quotidien.md](reflexion_annees_versions_edt_quotidien.md). Montée
  en charge à des milliers de bases : [plan_montee_en_charge_multi_base.md](plan_montee_en_charge_multi_base.md).*
- IHM d'administration des bases de données et pilotage technique de l'infrastructure
- Mode "calcul annuel" en local : 
    - Verrouillage des données du serveur centralisé quand un planificateur travaille sur son poste en mode déconnecté.
    - Intégration dans la JVM locale ou bien capacité à faire tourner le moteur de calcul Timefold en local. Les résultats des calculs sont ensuite renvoyés au serveur centralisé à la reconnexion.
      *Réalisé autrement : le moteur SolverForge tourne dans le navigateur (WebAssembly, mode
      client par défaut), et une distribution Windows autonome fait tourner tout Skolastix sur un
      poste — voir `specs/archive/plan_migration_multi_solver.md` §3.3 et §5.*
    https://gemini.google.com/share/77be84df8d17

### 12. Traduction
- Faire évoluer le socle pour supporter la traduction
  *Réalisé (décembre 2026, lot 9 du chantier modularité) : langue du compte et de la requête,
  catalogues `.po` séparés par module, rapports dans la langue du lecteur ou du destinataire — voir
  `architecture.md` § 28.L et § 28.O. Reste : les textes français enregistrés en base par
  l'application (par exemple le nom d'un cours composé), qui ne suivent pas encore la langue du
  lecteur ; et la relecture humaine des catalogues anglais, traduits automatiquement.*
- Traduire en anglais, espagnol, portugais, italien et allemand les textes de l'application

### 13. Assistant IA
*Lots 0 à 7 livrés en décembre 2026 (module `llm_base`) : questions en langage naturel sur les données
et sur le logiciel, en lecture seule, avec les droits de l'utilisateur — voir `spec.md`, « Assistant »,
et `architecture.md` § 28.P. Conception et détail des lots restants :
[archive/reflexion_integration_llm.md](archive/reflexion_integration_llm.md) (§ 9 et § 10).*

- **Écriture par l'assistant** (lot 10) : faire exécuter des modifications décrites en langage naturel
  — une contrainte ou une préférence (« pas de maths le vendredi après-midi pour les 6e »), une action
  en masse (« décale tous les cours de M. X du lundi au mardi »), l'import du contenu d'une pièce
  jointe. Principes déjà fixés :
  - toute écriture est confirmée par l'utilisateur à l'écran, jamais par le modèle ;
  - mêmes chemins que l'interface (API générique et méthodes RPC, avec la session de l'utilisateur) :
    mêmes droits, mêmes validations (aucun chevauchement strict enregistré), champs d'audit à son
    nom, jeton d'écriture respecté ;
  - outils d'écriture génériques dans `llm_base`, outils métier dans le fichier `llmTools` de chaque
    module ;
  - des skills, probablement indispensables pour construire une contrainte avant de la soumettre ;
  - la confirmation devient le garde-fou contre l'injection par les données.

  À trancher au début du lot : la forme de la confirmation (carte récapitulative dans le panneau, ou
  formulaire prérempli que l'utilisateur enregistre lui-même) et, pour une action en masse,
  l'enregistrement en une fois (tout ou rien) et la possibilité d'annuler.
- **Évaluation sur gpt-oss-120b et skills** (lot 8), préalable à toute mise en service : passer les
  30 questions de référence sur gpt-oss-120b (`openweight-large` d'Albert, ou le même modèle chez un
  autre fournisseur ; les essais sur d'autres modèles ne sont qu'indicatifs), corriger d'abord les
  descriptions d'outils, l'aide des champs ou le prompt (Q11 et Q04 déjà repérées), puis écrire un
  skill par échec récurrent à partir des quatre brouillons, relus par un personnel de direction.
  L'assistant n'a encore jamais été essayé sur Albert avec une vraie clé.
- **Pièces jointes dans le chat, en lecture** (lot 9) : tableurs, PDF, documents Word et images,
  convertis dans le navigateur ; demande un modèle qui voit les images (`openweight-medium` d'Albert,
  ou un paramètre `LLM_VISION_MODEL` réservé aux messages qui en contiennent).
- Petits restes : aide des champs à compléter sur les objets principaux (les contraintes en ont, les
  cours sur cinq champs seulement, les enseignants, classes et salles aucune) ; chapitre
  `user_doc/comment_le_logiciel_calcule.md` à compléter de la demi-pension.


### 14. Dépendances et sécurité
*Points restés ouverts à la fin de l'audit d'architecture (décembre 2026 ; détail dans
[archive/suivi_audit_architecture.md](archive/suivi_audit_architecture.md), entrée 9). Les exceptions
correspondantes sont dans `security/exceptions.yaml`, à réexaminer au plus tard le 31 mars 2027.*

- **Trois alertes Java** : le moteur Timefold apporte avec sa wheel des bibliothèques Java
  (Micrometer, Logback, AssertJ) qui ont des alertes de sécurité connues. Exceptions acceptées le
  2027-01-01 (le code Java n'est pas touché) : risque jugé acceptable, ces bibliothèques ne servant
  que pendant un calcul Timefold, moteur optionnel absent des paquets. Reste à monter de version dès
  qu'une version de Timefold embarque des bibliothèques corrigées.
- **PyO3 0.22 → 0.29** : la bibliothèque Rust qui relie le moteur SolverForge à Python a deux alertes
  de sécurité en 0.22 (inscrites en exceptions). Les lever demande de passer à la 0.29, qui change
  plusieurs API de liaison : petit chantier de migration, avec recompilation et tests de parité du
  moteur.
- **Outils étrangers dans `backend/.venv`** : l'environnement Python du serveur de développement
  contient des outils qui ne servent pas à Skolastix (`edge-tts`, `moviepy`, `markitdown`,
  `playwright`… pour la vidéo de démonstration `user_doc/demo_video/` et d'autres usages). Ils tirent
  des paquets vulnérables (aiohttp, urllib3, soupsieve…), et `moviepy` exige Pillow < 12 alors que
  Skolastix est passé à Pillow 13 (conflit signalé par `pip check`). Absents des paquets livrés
  (installés depuis les fichiers verrouillés). À sortir dans un environnement à part, réservé à la
  vidéo de démonstration.
- **À vérifier ou à configurer sur une vraie installation** (restés hors de portée de la VM de
  développement) :
  - le paquet `.deb` n'a jamais été installé sous un vrai systemd (unités durcies, exécuteur des calculs
    à part, plusieurs workers : seuls les tests statiques les couvrent) ;
  - les tests Playwright adaptés pendant l'audit n'ont pas été relancés ;
  - PostgreSQL : donner `CREATEROLE` au rôle applicatif, sans quoi la restauration d'une sauvegarde est
    refusée ;
  - assistant IA : ajouter à `llm_base.allowed_hosts` l'hôte d'un fournisseur autre qu'Albert ;
  - connexion par fournisseur d'identité : vérifier, fournisseur par fournisseur, s'il envoie
    `email_verified`, et sinon décider s'il mérite `trust_email: true` (jamais essayé contre
    EduConnect) — sans l'un des deux, l'administrateur désigné d'une base n'est pas rattaché à sa
    première connexion.
