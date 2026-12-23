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
      sans en imposer l'heure, et respecter la capacité de chaque service en élèves (spécifiée :
      `spec.md`, BR-006)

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
- Gérer les élèves déttachés
- Gestion des permanences / CDI
- Recherche des salles disponibles
- Gestion des statistiques
- Fonction permettant de supprimer tous les liens inutiles entre parties de classe une fois les élèves affectées aux parties de classe.
  *Réflexion en cours (décembre 2026) : versions en application datées, séances matérialisées,
  absences, diffusion, archivage des référentiels — voir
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
  - voile de chargement de l'aide au placement qui refuse le dépôt tant qu'il est affiché (souris
    comme doigt) ;
  - consultation hors ligne (lot 5), à réexaminer après l'emploi du temps quotidien.
- Design et accessibilité : restes de l'audit de décembre 2026
  ([archive/audit_design_rgaa.md](archive/audit_design_rgaa.md), dont le plan d'action § 4) :
  - audit de conformité RGAA au sens strict (échantillon de pages, 106 critères, lecteurs d'écran) ;
  - liste générique : redimensionner et déplacer une colonne au clavier ; ne pas perdre le focus
    d'une ligne qui sort de l'affichage en mode virtuel ;
  - liste en panneau étroit (zoom à 200 %) : colonnes encore tronquées ;
  - couleur par module : titre de section du module dans le menu quand un deuxième module (Notes,
    Absences…) existera ; teintes `violet` et `raspberry` déjà prévues.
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

### 11. Gestion des gros volumes d'établissements
- Migration vers PostgreSQL
- Possibilité de versionner / snapshot de la base de données (que l'on travaille en local ou sur le serveur centralisé)
  *Réflexion en cours (décembre 2026) : des photos du placement dans la base plutôt que des copies
  de base, et une base par année scolaire — voir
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