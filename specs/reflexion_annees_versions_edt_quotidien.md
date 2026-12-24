# Années scolaires, versions et emploi du temps quotidien — synthèse de la réflexion

*Statut : réflexion du 23 décembre 2026, **rien n'est décidé ni implémenté**. Elle complète le plan
de montée en charge ([plan_montee_en_charge_multi_base.md](plan_montee_en_charge_multi_base.md)),
qu'elle a fait réviser (§8) et qui fait référence pour tout ce qui touche à l'hébergement. Une fois
les choix arrêtés, le fonctionnel rejoindra `spec.md`, les mécanismes `architecture.md`, et ce
document `archive/`.*

## 1. Les questions posées

Le plan de montée en charge garde une base par établissement. Avant de le lancer, il fallait une vue
d'ensemble sur trois questions qui pèsent sur le nombre de bases, leur contenu et leur charge :

1. **Les « projets » ou « photos » de l'emploi du temps** que proposent certains concurrents :
   comment les gérer chez nous, et avec quel effet sur le nombre de bases ?
2. **Plusieurs années scolaires** : une base par gestionnaire, par année, par version ?
3. **Les modules à venir** (notes, cahier de textes, vie scolaire) : dans la même base que
   l'emploi du temps ? Et comment éviter que la base « active » dépende de la version d'emploi du
   temps en vigueur ?

En chemin est apparue une quatrième question, la plus structurante : **l'emploi du temps
quotidien**, qui tient compte au jour le jour des changements (absences, remplacements, salles)
par rapport à l'emploi du temps annuel que Skolastix gère aujourd'hui.

## 2. Ce que font les concurrents

Lecture des manuels déposés dans `edt_analysis/` (hors dépôt) :

| Logiciel | Photos et projets | Années | Quotidien |
|---|---|---|---|
| **EDT** (Index Éducation) | Copie de la base ou point de restauration ; emplois du temps provisoires préparés sur une copie, puis réimportés | Une base par année | Base commune avec PRONOTE ; modifications « à partir de la semaine N » ; module « Gestion par semaine et absences » ; nombre de semaines consultables limitable ; « Réinitialiser les EDT semaines » répercute l'annuel sur les semaines |
| **UnDeuxTemps** | — | « Préparer l'année suivante » crée un nouveau fichier | — |
| **Charlemagne** | Une sauvegarde par version | Archive de l'année précédente | Groupes partagés avec la vie scolaire et les notes |

Le détail de leur emploi du temps quotidien (EDT et PRONOTE, Skolengo, Charlemagne) est au §11.1.

Deux enseignements : **tous séparent les années**, et **EDT distingue nettement l'emploi du temps
annuel de l'emploi du temps à la semaine**, ce dernier étant celui qu'on publie et qu'on modifie au
quotidien. Les « projets » d'EDT sont des copies de fichiers, faute de mieux : chez nous, une base
de données permet de les gérer à l'intérieur de la base.

## 3. Une base par gestionnaire et par année scolaire

**La règle existe déjà** : une base Skolastix « vaut pour une année et une seule »
(`SystemSettingKey.SCHOOL_YEAR`, rappelé dans `spec.md` à propos de l'import STS). On la garde, et
on en tire les conséquences pour l'hébergement.

- **Gestionnaire** plutôt qu'« établissement » : une base peut porter plusieurs établissements
  (`school_id`), par exemple une cité scolaire qui réunit un collège et un lycée.
- **Pas de base par version d'emploi du temps.** Les photos et les versions vivent dans la base
  (§5) : la base active ne dépend donc pas de la version en vigueur.
- **Préparer l'année suivante** : la base N est copiée en N+1, puis N+1 est purgée de ce qui ne
  passe pas l'année (séances, absences, versions, notes…). Les identifiants recopiés restent
  valables dans N+1 ; `external_id` (architecture §29.H) assure la correspondance pour ce qui est
  recréé. N+1 se prépare pendant que N est en service, sur plusieurs mois.
- **Les données de N-1** servent par reprise (import depuis l'ancienne base) ou par consultation
  en lecture seule.

Pourquoi pas une seule base pluriannuelle :

- **N et N+1 vivent en même temps** pendant la préparation de la rentrée, avec des utilisateurs
  différents ;
- **le mode exclusif porte sur toute la base** : un calcul lancé sur N+1 bloquerait les écritures
  de l'année en cours ;
- **la conservation RGPD** se règle par année : archiver ou effacer une année, c'est archiver ou
  effacer une base ;
- c'est **la pratique de tous les concurrents**, donc celle qu'attendent les utilisateurs.

## 4. Les modules à venir dans la même base

Notes, cahier de textes, appel et vie scolaire vont **dans la même base que l'emploi du temps**,
comme chez Odoo (un module = des tables dans la base du client), dans la base commune
EDT/PRONOTE ou chez Charlemagne. Ils partagent les mêmes référentiels (élèves, classes, groupes,
enseignants) ; les séparer obligerait à synchroniser ces référentiels entre bases.

Le découplage entre « l'emploi du temps sur lequel travaille le planificateur » et « l'emploi du
temps que lisent les autres modules » se fait **à l'intérieur de la base**, par les niveaux décrits
au §5 : les modules lisent les séances datées, jamais le modèle annuel en cours de modification.

## 5. Quatre niveaux d'emploi du temps

| Niveau | Ce que c'est | Qui le modifie | Qui le lit |
|---|---|---|---|
| **Modèle annuel** | Le modèle d'aujourd'hui : cours, placement, solveur, grille, heatmap | Le planificateur | Le planificateur |
| **Photos** | Points de restauration du placement | Le planificateur | Le planificateur (restauration, comparaison) |
| **Versions en application** | Le modèle figé, « applicable à partir du 3 février » | Le planificateur, par une action explicite | La génération des séances |
| **Emploi du temps quotidien** | Les séances datées, générées depuis la version en vigueur à chaque date, puis modifiées au jour le jour | La vie scolaire, la direction | Tout le monde : enseignants, élèves, familles, autres modules |

### 5.1 Le modèle annuel

Inchangé. Il reste un modèle **hebdomadaire** (une semaine type, `Course.week_type`), que le
solveur optimise. Il ne connaît pas les dates, sauf à travers les alternances (`Alternation`,
calculées pour l'export STS) et les périodes.

### 5.2 Les photos

**Besoin** : revenir en arrière après un calcul décevant, comparer deux placements, garder un état
de référence (« avant la réunion du 12 juin »).

**Contenu** : une photo ne porte que **le placement**, pas les cours eux-mêmes. Restaurer une
photo, c'est rejouer un placement sur les cours existants.

| Table | Colonnes |
|---|---|
| `timetable_snapshot` | établissement (`school_id`), nom, nature (automatique ou manuelle), date, auteur, score au moment de la photo |
| `timetable_snapshot_line` | photo, `course_id` (suppression en cascade), créneau, semaine (A, B, W), épinglé, salles (JSON) |

**Règles proposées** :

- une photo **automatique avant chaque calcul** ; les 20 dernières sont gardées ;
- les photos **manuelles**, nommées, ne sont jamais purgées automatiquement ;
- la **restauration** passe par l'écriture du résultat d'un calcul qui existe déjà
  (`write_back_course_placement_assignments`) : mêmes contrôles, même intégrité. Les cours supprimés
  depuis sont ignorés, ceux créés depuis restent non placés, un créneau disparu (grille modifiée)
  laisse le cours non placé ; un rapport le dit ;
- la **comparaison** liste les cours dont le créneau, la semaine ou les salles diffèrent.

**Volume** : une ligne par cours placé, soit quelques milliers de lignes par photo. Une vingtaine
de photos automatiques et quelques photos manuelles par base : négligeable.

### 5.3 Les versions en application

**Besoin** : dire à partir de quelle date l'emploi du temps annuel s'applique. Un changement en
cours d'année (nouveau trimestre, arrivée d'un enseignant) se prépare dans le modèle, puis s'applique
« à partir du lundi 3 février », sans toucher aux semaines déjà passées.

Le mot « publication » est écarté à dessein : la **diffusion** aux enseignants, aux élèves et aux
familles est une autre question, réglée sur le quotidien (§5.5).

| Table | Colonnes |
|---|---|
| `timetable_version` | établissement, nom, applicable à partir du (date), date de création, auteur |
| `timetable_version_line` | version, matière, jour, heure de début, heure de fin, semaines calendaires (JSON : la liste des lundis, résolue depuis l'alternance du cours), ressources (JSON : enseignants, salles, classes, groupes, parties de classe), `course_id` d'origine (mis à `NULL` si le cours disparaît) |

Ce qu'une version **fige**, et pourquoi :

- **les heures, pas le créneau** : la grille horaire peut changer et supprimer des créneaux
  (`update_timeslot_on_weekgrid_change` supprime les créneaux devenus inutiles) ; une version déjà
  appliquée ne doit pas en dépendre ;
- **les semaines résolues, pas `week_type`** : la génération des séances a besoin de dates, et
  l'alternance d'un cours peut changer ensuite ;
- **les ressources en JSON** : une version n'est jamais interrogée par ressource (« le mardi de
  M. Durand ») ; c'est le rôle des séances. Pas de tables de liens figées, donc, et pas
  d'intégrité référentielle à maintenir sur des objets qui peuvent être archivés.

**Règles proposées** :

- une ligne par **partie placée** d'un cours composé ;
- une version est **refusée** s'il reste des cours non placés ou en semaine Q (quinzaine à
  déterminer) : on ne sait pas les dater. À discuter : avertir et ignorer plutôt que refuser ;
- une version appliquée est **immuable** ; pour corriger, on applique une nouvelle version ;
- **une version par établissement** (`school_id`), puisque chaque établissement d'une base a son
  calendrier.

**Volume** : une ligne par cours placé et par version, quelques versions par an.

### 5.4 L'emploi du temps quotidien

**Besoin** : l'emploi du temps **réel**, celui dont la vie scolaire et la direction ont besoin chaque
matin, même si rien n'est diffusé : séances annulées, enseignant remplacé, salle changée, séance
déplacée ou ajoutée. C'est le « module Gestion par semaine et absences » d'EDT, et le lot 4 de la
feuille de route (« Emploi du temps opérationnel »).

**Séances matérialisées.** Une ligne par séance et par date, avec ses **valeurs effectives**
recopiées à la génération puis modifiées sur place. L'autre option, ne stocker que les écarts
(« annulée », « autre salle »), obligerait chaque lecture à recombiner le modèle et les écarts.
Avec des valeurs effectives :

- « les séances de M. Durand mardi » est une requête simple et indexée ;
- les conflits se détectent en SQL ;
- chaque séance a un identifiant stable, auquel rattacher plus tard l'appel et le cahier de textes.

| Table | Colonnes |
|---|---|
| séance (nom à choisir, par exemple `timetable_session`, pour ne pas confondre avec la session SQLAlchemy ou la session de connexion) | établissement, date, heure de début, heure de fin, matière, état (prévue, annulée, déplacée), nature (ordinaire, remplacement, rattrapage…), origine (générée ou saisie) — détail au §11.4, ligne de version d'origine, modifiée à la main (oui/non), motif, auteur |
| tables de liens : enseignants, salles, classes, groupes, parties de classe de la séance | les ressources effectives |
| `resource_absence` | ressource (enseignant, salle, classe), début, fin, motif, auteur |

Une absence ne modifie rien d'elle-même : elle **liste les séances touchées**, que la vie scolaire
traite une à une ou en lot (remplacer, annuler, déplacer).

**Règles proposées** :

1. **Appliquer une version à partir d'une date D** régénère les séances à partir de D :
   - les séances **antérieures à D** ne bougent jamais ;
   - les séances **non modifiées** sont remplacées ;
   - les séances **modifiées à la main**, ou porteuses plus tard d'un appel ou d'un cahier de
     textes, sont conservées et **listées comme conflits** à arbitrer (l'équivalent de
     « Réinitialiser les EDT semaines » d'EDT).
2. **Une modification quotidienne ne remonte jamais dans le modèle annuel.** Un changement durable
   se fait dans le modèle, puis par une nouvelle version.
3. **L'intégrité vaut aussi au quotidien** (contrainte transverse d'AGENTS.md) : aucun chevauchement
   strict ne peut être enregistré sur une ressource **à une date donnée**. C'est un contrôle
   nouveau, par date, distinct du modèle hebdomadaire du solveur.
4. **Le quotidien n'est jamais bloqué par un calcul** : les tables du quotidien sont exemptées du
   mode exclusif (`__exclusive_mode_exempt__`). Un calcul lancé par le planificateur ne doit pas
   empêcher la vie scolaire de saisir un remplacement à 8 h.
5. **La génération utilise le calendrier existant** : les semaines de la ligne de version, moins
   les vacances (`Holidays`) et les jours non travaillés.
6. **Rien ne passe l'année** : versions, séances et absences ne sont pas recopiées dans N+1.

**Volume** : de l'ordre de quelques dizaines de milliers de séances par an pour un collège (une
trentaine de classes, environ 26 heures par semaine, 36 semaines, plus les groupes).

**Approfondi au §11** : scénarios de stockage et de représentation des changements, lien avec
l'annuel, application d'une version « à partir du », diagramme de classes.

**Plus tard** : l'aide du moteur pour trouver un remplaçant libre, une salle libre ou un créneau de
rattrapage, par une évaluation sur une semaine datée, comme la heatmap aujourd'hui, mais sur les
séances réelles.

### 5.5 La diffusion

Un réglage du quotidien, pas des versions :

- **par public** (enseignants, élèves, familles) ;
- avec un **nombre de semaines visibles à l'avance** (comme EDT) ;
- le **motif d'absence d'un enseignant n'est jamais diffusé** : c'est une donnée personnelle ;
- plus tard, des **notifications** (séance annulée, salle changée) envoyées par chaque base aux
  abonnés concernés ; le mécanisme est décrit dans le plan de montée en charge (§3.6).

## 6. Conséquence transverse : archiver plutôt que supprimer

Une séance passée doit garder son enseignant, sa salle, sa classe, même si l'enseignant a quitté
l'établissement en février. Les référentiels (`Teacher`, `Division`, `Group`, `ClassPart`,
`Classroom`, `Subject`) n'ont aujourd'hui **aucun champ `active`** ; ils en ont besoin :

- un champ `active`, filtré par défaut dans les listes et les sélecteurs ;
- une suppression qui **s'arrête devant une séance** : la cascade générique
  (`CRUDMixin._cascade_delete_dependents`) refuse, et l'interface propose d'archiver ;
- les objets archivés sont **exclus du solveur** et des générations.

Les élèves ne posent pas ce problème : leurs appartenances sont déjà datées
(`StudentClassPartLink.end_date`).

Ce chantier est un **prérequis** des séances, mais il est utile dès maintenant (un enseignant parti
ne devrait pas disparaître de l'historique).

## 7. Passer d'un établissement à l'autre

Un enseignant partagé entre deux collèges, un parent dont les enfants sont dans deux
établissements : chacun a un compte dans plusieurs bases. Côté utilisateur :

- **par l'adresse** : une adresse par gestionnaire ; la reconnexion est silencieuse par EduConnect
  ou l'ENT ;
- **par un futur menu « Mes établissements »**, construit **à la connexion** à partir des
  établissements que transmet l'identité nationale : l'établissement de l'élève, ou ceux des
  enfants pour un responsable (EduConnect) ; les établissements d'exercice pour un personnel
  (fédération des agents, attribut `FrEduRne`). Ces attributs **restent à vérifier** sur les
  documents d'interface lors du raccordement ;
- **la base reste la référence pour les droits** : un établissement présent dans l'identité
  n'implique pas un compte dans la base ;
- les **comptes locaux**, sans identité nationale, n'ont pas de liste : ils gardent l'adresse ;
- une future **application des familles** (PWA) réunit tous les établissements d'une personne,
  avec un seul fil de notifications, sur une adresse unique qui ne change pas à la rentrée. Une
  application par établissement est écartée : deux installations et deux connexions pour un
  parent qui a un enfant au collège et un au lycée, et une réinstallation à chaque changement
  d'établissement.

Le mécanisme (catalogue d'instance, correspondance UAI → base, absence d'index des identités,
origine unique et notifications) est décrit dans le plan de montée en charge, §3.6 et lot 3.

## 8. Impact sur l'hébergement

Reporté dans [plan_montee_en_charge_multi_base.md](plan_montee_en_charge_multi_base.md), qui fait
référence : nombre de bases doublé pendant la préparation de la rentrée (§3.5), profil de charge
changé par le quotidien (§3.1), catalogue par année (lot 3), années archivées et stockage à froid
(lot 8), réplicas en lecture à réévaluer (§7).

## 9. Ordre proposé

1. **Les photos** (§5.2) : autonome, utile tout de suite, aucun prérequis.
2. **L'archivage des référentiels** (§6) : prérequis des séances.
3. **Les versions en application, la génération des séances et la vue quotidienne**, en
   consultation (§5.3, §5.4).
4. **Les modifications quotidiennes** : absences, remplacements, annulations, changements de salle,
   séances ajoutées, contrôle des conflits datés.
5. **La diffusion** (§5.5).
6. **La vie scolaire** (appel, cahier de textes), sur les séances.

À part, côté hébergement : **« Préparer l'année suivante »** (§3), qui conditionne le catalogue par
année du plan de montée en charge.

Rangement probable dans les modules : les photos dans `timetable_solver` ou `timetable_base` ;
les versions et le quotidien dans un module nouveau qui dépend de `timetable_base` ; l'archivage
dans `base_school`.

## 10. Questions ouvertes

1. **Qui peut appliquer une version** : un droit dédié, distinct de la modification du modèle ?
2. **Qui modifie le quotidien** : un groupe « Vie scolaire » ?
3. **Export STS** : depuis le modèle annuel (comme aujourd'hui) ou depuis la version en
   application ?
4. **Cours non placés ou en semaine Q** au moment d'appliquer une version : refus ou avertissement ?
5. **Nombre de photos** automatiques conservées (20 proposé).
6. **Conservation** : combien d'années restent en ligne en lecture seule, et la durée légale de
   conservation de chaque catégorie de données (RGPD).
7. **Attributs des identités nationales** (§7) : à vérifier sur les documents d'interface
   d'EduConnect et de la fédération des agents.
8. **Modèle de l'emploi du temps quotidien** : voir les questions du §11.10.

## 11. Approfondissement : le modèle de l'emploi du temps quotidien

*Ajouté le 23 décembre 2026, à partir de trois questions : faut-il une table des séances datées qui
pointe vers le cours annuel ? Comment représenter une séance annulée ou remplacée ? Une modification
de l'annuel s'applique-t-elle forcément à partir d'une date postérieure au jour ? Toujours rien de
décidé : ce sont des scénarios, avec une recommandation.*

### 11.1 Ce que font les concurrents sur ce point

Recherche dans les documentations publiques (décembre 2026). Le site d'aide d'Index Éducation
(`doc.index-education.com`) n'était pas joignable : ce qui en vient n'est connu que par extraits.

| | **EDT + PRONOTE** (Index Éducation) | **Skolengo** (Kosmos) | **Charlemagne** (Aplim) |
|---|---|---|---|
| Modèle | Annuel + « emploi du temps de la semaine » qui peut diverger ; cours « exceptionnels » ajoutés à la semaine | Séances datées générées dans l'ENT à l'import d'EDT ; désormais un logiciel d'emploi du temps propre avec une « gestion quotidienne » | Consultation hebdomadaire, mensuelle, annuelle sur EcoleDirecte ; rien de public sur le modèle |
| Absence, annulation | L'absence d'un enseignant annule ses cours et libère la salle ; ou bien « placer en étude » sans annuler | Tableau des séances annulées ; élèves en stage signalés sur les feuilles d'appel | « Évènements imprévus » signalés aux familles |
| Remplacement | Porté par le cours annuel, ou par un cours exceptionnel créé pour l'occasion | Propositions de remplacement par la messagerie, acceptation, traçabilité ; **plusieurs remplaçants possibles sur une séance de 2 h** (remplacement partiel) | Non trouvé |
| Étiquettes | **Paramétrables par public** et liées au motif : « Absence » pour l'enseignant, « Prof. absent » pour l'élève, « Annulé » dans la grille de la classe | Non trouvé | Non trouvé |
| Modifier l'annuel | « À partir de » une date choisie au-dessus de la grille annuelle ; import d'emplois du temps modifiés avec date d'effet, en remplaçant ou en ajoutant | Non trouvé | Non trouvé |
| Passé | Semaines verrouillables, option « verrouiller automatiquement les semaines écoulées » | Non trouvé | Cahier de textes archivé cinq ans |
| Erreur de date | Défaire et refaire, dupliquer les modifications, ou « Réinitialiser les EDT semaine », qui **efface aussi l'appel et le cahier de textes** des semaines touchées | — | — |
| Statistiques | Tableau des remplacements de courte durée (absences de moins de 15 jours, motif « exportable ») : part des cours non assurés et remplacés, exportée chaque semaine au ministère | Export « SCOPE Entrée » (classes, groupes, membres, séances) | — |
| Diffusion | Répercussion en temps réel vers PRONOTE ; export ENT à partir d'une date | Bouton « Publier vers l'ENT » après chaque modification | Suivi « en temps réel » dans l'application des familles |

Ce qu'on en retient :

- **l'appel et le cahier de textes se rattachent à l'occurrence datée** : chez Index, régénérer
  une semaine les détruit. D'où, chez nous, la régénération **par différence** et les séances
  **verrouillées** (§11.6) ;
- **le passé se verrouille**, et une modification de l'annuel porte toujours une date d'effet ;
- **cause, état et étiquette sont trois choses distinctes**, et l'étiquette dépend du public ;
- **un remplacement est une séance à part, liée à la séance annulée**, qui ne disparaît jamais ;
  il peut ne couvrir **qu'une partie** de la séance ;
- **les statistiques de remplacement** attendues par le ministère supposent de connaître la durée
  de l'absence et la nature du motif.

### 11.2 L'idée directrice : trois temps, trois règles

Une séance datée ne vit pas de la même façon selon qu'elle est passée, proche ou lointaine :

| Temps | Ce que c'est | Ce qu'on s'autorise |
|---|---|---|
| **Le passé** | Ce qui s'est **réellement passé** : la référence pour l'appel, le cahier de textes, les heures non assurées, la paie des remplacements | Rien d'automatique. Une correction à la main, motivée, tracée, sous un droit dédié |
| **Le futur diffusé** (dans l'horizon de diffusion, par exemple deux semaines) | Une **promesse** faite aux élèves, aux familles et aux enseignants | Tout changement est tracé et notifié |
| **Le futur lointain** | Une **projection** de la version en vigueur | Régénérable sans trace ni notification |

Cette distinction répond à l'idée « en annule et remplace » : appliquer une nouvelle version **ne
produit jamais de « cours annulé »**. Dans le futur lointain, les séances sont simplement
régénérées ; dans le futur diffusé, elles sont modifiées et l'on notifie « emploi du temps modifié à
partir du 3 février » ; le passé n'est pas touché. Le statut « annulé » reste réservé aux
événements du quotidien (enseignant absent, sortie, stage), ceux que l'on doit afficher comme tels.

### 11.3 Stocker les séances : trois scénarios

| | **A. Tout matérialiser** (recommandé) | **B. Les exceptions seulement** | **C. Horizon glissant** |
|---|---|---|---|
| Principe | Une ligne par séance et par date, pour toute la période de la version, générée à l'application | Comme un agenda (iCalendar : règle de récurrence + exceptions) : la version **est** la règle, on ne stocke que les écarts (annulation, déplacement, séance ajoutée) | Matérialisé sur N semaines, calculé à la volée au-delà ; une tâche de nuit avance l'horizon |
| Lire « le mardi de M. Durand » | Une requête indexée | Recombiner la règle et les écarts à chaque lecture, en Python | Selon la date : requête ou calcul |
| Conflits datés en SQL | Oui | Non | En partie |
| Identifiant stable pour l'appel, le cahier de textes | L'identifiant de la séance | Un couple (ligne de version, date d'origine), comme le `RECURRENCE-ID` d'iCalendar | Seulement dans l'horizon |
| Nouvelle version | Régénération par différence (§11.6) | Rien à régénérer, mais les écarts orphelins (« séance du mardi déplacée » alors que le cours n'est plus le mardi) sont à arbitrer de toute façon | Les deux mécaniques |
| Volume | Collège : environ 30 000 séances par an, quatre à cinq liens par séance | Minimal | Minimal |
| Complexité | Faible | Toutes les lectures, tous les modules | La plus forte |

**Recommandation : A.** Le volume est négligeable pour SQLite comme pour PostgreSQL, et toutes les
lectures futures (familles, appel, statistiques, recherche d'une salle libre) deviennent de simples
requêtes. B est le modèle naturel d'un agenda personnel, mais il reporte la complexité sur chaque
lecteur. C cumule les deux mécaniques sans gain réel à cette échelle.

### 11.4 Représenter les changements : trois scénarios

**M1. Modifier sur place.** La séance porte ses valeurs effectives ; un état (prévue, annulée…) et
un journal gardent l'historique. Simple, mais un remplacement par un autre enseignement (un
professeur d'anglais qui prend la 4e B pendant l'heure de mathématiques) n'est pas la même séance :
l'appel et le cahier de textes lui appartiennent, pas à la séance de mathématiques.

**M2. Ne jamais modifier, toujours chaîner.** Chaque changement crée une nouvelle ligne qui
remplace la précédente (comme une table temporelle). Historique parfait, mais chaque changement
de salle multiplie les lignes et les lectures doivent filtrer « la dernière version de la séance ».

**M3. Hybride (recommandé)** — une séance est **une heure d'un enseignement à une date** :

| Événement | Traitement |
|---|---|
| Changement de salle, d'enseignant pour **le même enseignement** (suppléance dans la discipline), d'horaire **dans la journée** | Même ligne, modifiée sur place ; la différence avec le prévu donne l'étiquette (« changement de salle ») |
| Séance supprimée (enseignant absent non remplacé, sortie, stage) | Même ligne, état **annulée**, motif et cause (l'absence qui l'explique) |
| Séance déplacée à un autre jour, rattrapage | La ligne d'origine passe **déplacée** ; une **nouvelle** séance porte `origin_session_id` vers elle |
| Autre enseignement à la place (remplacement de courte durée par un autre professeur, devoir surveillé, séance exceptionnelle) | La ligne d'origine passe **annulée** ; une **nouvelle** séance de nature « remplacement » pointe vers elle |
| Remplacement **partiel** (deux remplaçants sur une séance de 2 h) | La séance d'origine est annulée ; chaque remplacement est une séance distincte, sur sa portion d'horaire, qui pointe vers elle |
| Élèves envoyés en permanence plutôt que cours annulé | Séance annulée ; les élèves rejoignent une séance de nature « permanence » (feuille de route : gestion des permanences) |
| Permutation de deux séances | Deux déplacements |
| Séance ajoutée (réunion, devoir commun, rattrapage sans origine) | Nouvelle ligne, origine « saisie », sans ligne de version |

Votre intuition du « remplacé = un autre cours opérationnel pointe vers le cours annulé » est donc
retenue, **mais seulement quand l'enseignement change** (ou la date). Pour une simple suppléance
ou un changement de salle, une seule ligne suffit.

Trois attributs distincts plutôt qu'un statut fourre-tout, car une séance peut à la fois changer de
salle et d'enseignant :

- **état** : prévue, annulée, déplacée ;
- **nature** : ordinaire, remplacement, rattrapage, exceptionnelle, devoir surveillé, événement
  (réunion, conseil de classe : une séance sans matière, pour que la recherche de salle libre et le
  contrôle des conflits voient tout) ;
- **écarts au prévu**, calculés par comparaison avec le **prévu** (`planned`, figé à la
  génération) : salle changée, enseignant changé, horaire changé.

Les étiquettes affichées (« Prof. absent », « Cours annulé », « Changement de salle »,
« Remplacement », « Cours déplacé », « Cours exceptionnel ») se **dérivent** de ces trois
attributs et du motif ; elles ne sont pas stockées. Comme chez Index Éducation, le libellé dépend du
**public** : « Absence » pour l'enseignant, « Prof. absent » pour l'élève et sa famille, « Annulé »
dans la grille de la classe. Un paramétrage par motif et par public suffit.

Enfin un **journal** (`timetable_session_change`) note chaque changement : qui, quand, quoi, avant,
après, motif, version à l'origine. Il sert à l'historique, à la correction des erreurs, et surtout
aux **notifications** : on notifie les changements du journal qui tombent dans l'horizon diffusé.

### 11.5 Le lien avec l'annuel : trois références, chacune son rôle

| Référence | Pourquoi | Si l'objet disparaît |
|---|---|---|
| **Ligne de version** (`version_line_id`) | La **provenance**, immuable : « générée par la version du 3 février » | Jamais : une version appliquée est immuable |
| **Cours annuel** (`course_id`) | La **clé de rapprochement** lors d'une régénération (même cours, même date ⇒ même séance) | `NULL` : la séance passée reste intacte, elle ne sera simplement plus rapprochée |
| **Enseignement** (`service_id`, matière × classe ou groupe) | L'**identité pédagogique** qui traverse les versions et les changements d'enseignant : progression du cahier de textes, heures non assurées par enseignement, appel | `NULL` (rare) ; la matière et le public effectifs restent sur la séance |

Pointer **seulement** vers le cours annuel ne suffit pas : le cours peut être modifié, supprimé ou
régénéré (assistant de génération des cours), alors que la séance passée doit rester telle quelle.
C'est pour cela que la séance recopie ses **valeurs effectives** (date, heures, matière,
ressources) et que la version fige le reste.

### 11.6 Appliquer une version « à partir du »

**La date d'application D est postérieure à aujourd'hui** : c'est la règle par défaut, et
l'interface propose le lundi suivant. Plus précisément :

1. **D au plus tôt demain** (ou plus tôt dans la journée pour les séances non commencées, à
   discuter) ; les séances antérieures à D ne bougent jamais.
2. **La version s'applique sur l'intervalle [D, D')**, D' étant la date de la version suivante si
   une version a déjà été programmée plus loin (préparer en décembre le deuxième trimestre et
   l'appliquer au 5 janvier). On peut donc avoir plusieurs versions à venir.
3. **Régénération par différence, pas « tout supprimer, tout recréer »** : on rapproche chaque
   séance générée de la nouvelle ligne de version par (`course_id`, date, partie) :
   - séance inchangée ⇒ **on ne touche à rien** (son identifiant, et donc le travail à faire déjà
     déposé, survivent) ;
   - séance changée ⇒ mise à jour sur place, `version_line_id` et `planned` mis à jour ;
   - séance sans équivalent ⇒ supprimée (futur lointain) ou listée (futur diffusé) ;
   - nouvelle ligne ⇒ séances créées.
4. **Séances verrouillées** : une séance modifiée à la main, ou qui porte un appel, un contenu de
   cahier de textes ou du travail à faire, n'est **jamais** modifiée par une régénération. Elle
   rejoint la **liste des conflits** à arbitrer (garder, appliquer la nouvelle version, annuler).
5. **Notifications regroupées** : dans le futur diffusé, une seule notification par personne
   (« votre emploi du temps change à partir du 3 février »), pas une par séance.

**Corriger le passé** reste possible, mais **séance par séance**, jamais par une version : une
version appliquée par erreur, un appel saisi sur la mauvaise séance, une salle mal notée. Droit
dédié, motif obligatoire, entrée au journal de nature « correction ».

**Les changements temporaires ne sont pas des versions.** Stage de troisième, semaine d'examens,
voyage : on déclare l'indisponibilité de la classe (`resource_absence`), on liste les séances
touchées, on les annule en lot ; la version en vigueur ne bouge pas, et tout redevient normal à la
fin de l'indisponibilité.

**Une difficulté à trancher : le modèle annuel est un brouillon unique.** Si le planificateur a
commencé à préparer le deuxième trimestre dans le modèle, et qu'une correction urgente doit
s'appliquer lundi, appliquer tout le modèle ferait partir le brouillon avec. Deux pistes :

- **application partielle** : on choisit un périmètre (des cours, des classes) ; la nouvelle version
  reprend les lignes de la version en vigueur hors périmètre et celles du modèle dans le
  périmètre ;
- **le brouillon dans une photo** (§5.2) : on photographie le brouillon, on restaure l'état de la
  version en vigueur, on corrige, on applique, puis on restaure le brouillon.

### 11.7 Ce que les besoins à venir demandent au modèle

| Besoin | Exigence sur le modèle |
|---|---|
| **Diffusion** aux élèves, aux familles, aux enseignants (ENT, application des familles, flux iCalendar personnel) | Pas de matérialisation par élève : l'emploi du temps d'un élève à la date d est l'ensemble des séances de ses classes, groupes et parties de classe **à cette date** (appartenances datées, `StudentClassPartLink`). Horizon par public, étiquettes dérivées, motif d'absence jamais diffusé |
| **Notifications** | Le journal des changements, filtré par horizon et par personne concernée |
| **Appel** | Une ligne par (séance, élève) ; la liste des élèves attendus se déduit des appartenances datées, plus des **participants à la semaine** pour les groupes à effectif variable (feuille de route, lot 4) |
| **Cahier de textes** | Contenu et travail à faire rattachés à la séance ; progression suivie par **enseignement** (`service_id`), qui survit à un changement d'enseignant (remplaçant de longue durée) |
| **Heures non assurées**, taux de remplacement (export hebdomadaire au ministère) | Séances annulées avec leur cause ; l'absence porte sa durée et un motif marqué « exportable » ; séances de nature « remplacement », par enseignement et par classe |
| **Rémunération** des remplacements de courte durée, missions du pacte | L'enseignant effectif et son rôle (titulaire, remplaçant) sur chaque séance |
| **Salles libres, remplaçant libre** | Index par (ressource, date) ; les réunions et conseils de classe sont des séances de nature « événement » |
| **Interopérabilité** (ENT tiers, export) | Identifiant stable de séance et flux des changements (le journal) |
| **Préparer l'année suivante** | Rien du quotidien ne passe dans N+1 (§5.4, règle 6) |

### 11.8 Diagramme de classes recommandé (scénarios A et M3)

```mermaid
classDiagram
direction LR

class Course {
  <<modèle annuel, brouillon>>
  +int id
  +int subject_id
  +int timeslot_id
  +WeekType week_type
}
class Service {
  <<enseignement>>
  +int id
  +int subject_id
  +int division_id
  +int group_id
}
class TimetableVersion {
  <<immuable une fois appliquée>>
  +int id
  +int school_id
  +str name
  +date applicable_from
  +datetime applied_at
  +int applied_by
}
class TimetableVersionLine {
  +int id
  +int version_id
  +int course_id
  +int service_id
  +int subject_id
  +int day_of_week
  +time start_time
  +time end_time
  +json weeks
  +json resources
}
class TimetableSession {
  <<séance datée>>
  +int id
  +int school_id
  +date date
  +time start_time
  +time end_time
  +int subject_id
  +int service_id
  +SessionState state
  +SessionKind kind
  +SessionOrigin origin
  +int version_line_id
  +int course_id
  +int origin_session_id
  +int absence_id
  +json planned
  +bool manually_modified
  +str reason
  +labels() list
  +is_locked() bool
}
class SessionTeacher {
  +int session_id
  +int teacher_id
  +TeacherRole role
}
class SessionClassroom {
  +int session_id
  +int classroom_id
}
class SessionAudience {
  +int session_id
  +int division_id
  +int group_id
  +int class_part_id
}
class SessionParticipant {
  <<groupes à effectif variable>>
  +int session_id
  +int student_id
  +bool included
}
class TimetableSessionChange {
  <<journal>>
  +int id
  +int session_id
  +datetime at
  +int author_id
  +ChangeKind kind
  +json before
  +json after
  +str reason
  +int version_id
}
class ResourceAbsence {
  +int id
  +str resource_model
  +int resource_id
  +datetime start
  +datetime end
  +int reason_id
  +bool reason_exportable
}
class PublicationSetting {
  +int school_id
  +Audience audience
  +int weeks_ahead
}
class Attendance {
  <<module appel, à venir>>
  +int session_id
  +int student_id
  +str status
}
class LessonEntry {
  <<cahier de textes, à venir>>
  +int session_id
  +int service_id
  +text content
  +text homework
}

class SessionState {
  <<enumeration>>
  PLANNED
  CANCELLED
  MOVED
}
class SessionKind {
  <<enumeration>>
  REGULAR
  REPLACEMENT
  MAKEUP
  EXCEPTIONAL
  SUPERVISED_TEST
  STUDY_HALL
  EVENT
}

TimetableVersion "1" *-- "n" TimetableVersionLine
Course "0..1" <.. "n" TimetableVersionLine : figée depuis
Service "0..1" <.. "n" TimetableVersionLine
TimetableVersionLine "0..1" <-- "n" TimetableSession : générée par
Course "0..1" <.. "n" TimetableSession : rapprochement
Service "0..1" <-- "n" TimetableSession : enseignement
TimetableSession "0..1" <-- "n" TimetableSession : origin_session_id
TimetableSession "1" *-- "n" SessionTeacher
TimetableSession "1" *-- "n" SessionClassroom
TimetableSession "1" *-- "n" SessionAudience
TimetableSession "1" *-- "n" SessionParticipant
TimetableSession "1" *-- "n" TimetableSessionChange
ResourceAbsence "0..1" <-- "n" TimetableSession : cause
TimetableSession "1" <-- "n" Attendance
TimetableSession "1" <-- "n" LessonEntry
```

Le cycle de vie d'une séance :

```mermaid
stateDiagram-v2
direction LR
[*] --> Prevue : génération (version) ou saisie
Prevue --> Prevue : salle, enseignant, horaire du jour
Prevue --> Annulee : absence, sortie, stage
Prevue --> Deplacee : déplacement, permutation
Annulee --> Prevue : absence levée
Deplacee --> Prevue : déplacement annulé
Prevue --> [*] : régénération (futur lointain, non verrouillée)
note right of Annulee
  une séance de nature « remplacement »
  peut pointer vers elle
end note
note right of Deplacee
  la nouvelle séance pointe vers elle
  (origin_session_id)
end note
```

Pour comparaison, le scénario B (exceptions seulement) :

```mermaid
classDiagram
direction LR
class TimetableVersionLine {
  <<règle de récurrence>>
  +int id
  +int day_of_week
  +time start_time
  +json weeks
  +json resources
}
class SessionOverride {
  <<exception, façon RECURRENCE-ID>>
  +int version_line_id
  +date original_date
  +SessionState state
  +date new_date
  +time new_start_time
  +json new_resources
}
class ExtraSession {
  <<séance ajoutée>>
  +date date
  +time start_time
  +json resources
}
TimetableVersionLine "1" <-- "n" SessionOverride
SessionOverride "0..1" <-- "n" ExtraSession : remplace
```

### 11.9 Scénarios déroulés

**S1. Un enseignant absent deux jours.** On saisit l'absence de M. Durand mardi et mercredi.
L'écran liste ses six séances. Mardi 10 h, Mme Martin (anglais) prend la 4e B : la séance de
mathématiques passe « annulée » (cause : l'absence) et une séance « remplacement » d'anglais est
créée, qui pointe vers elle ; l'appel de 10 h se fait sur la séance d'anglais. Les cinq autres sont
annulées en lot. Les familles voient « Prof. absent » sur les cinq, « Remplacement » mardi 10 h ;
le motif n'apparaît nulle part. Si l'absence est levée, les séances annulées par elle repassent
« prévues ».

**S2. Changement de salle ponctuel.** Jeudi, la salle 12 est indisponible (travaux) : indisponibilité
de la salle, séances listées, salle 14 affectée sur place. Étiquette « Changement de salle », écart
calculé avec le prévu ; notification si jeudi est dans l'horizon diffusé.

**S3. Rattrapage.** La séance annulée de mardi est rattrapée le vendredi suivant à 16 h : nouvelle
séance de nature « rattrapage », `origin_session_id` vers la séance annulée ; les statistiques
d'heures non assurées la décomptent.

**S4. Nouvelle version au lundi 3 février, appliquée le 20 janvier.** Dans le futur lointain, les
séances non verrouillées sont régénérées par différence, sans bruit. Le 27 janvier est déjà diffusé
mais antérieur à D : rien ne bouge. Une séance du 3 février porte déjà du travail à faire : elle
est verrouillée et listée comme conflit ; le planificateur choisit de la garder ou d'appliquer la
nouvelle version (le travail à faire suit la séance si elle est seulement déplacée dans la journée,
sinon on prévient l'enseignant). Les familles reçoivent une notification par personne.

**S5. Erreur découverte après coup.** La version du 3 février mettait la 4e B en salle 12 au lieu
de 14 ; on est le 12. On corrige le modèle, on applique une version au 13 ; les séances du 3 au 12
restent fausses dans l'historique, sauf correction séance par séance (droit dédié, motif), utile
seulement si cela compte (appel saisi par un autre enseignant, par exemple).

**S6. Stage de troisième, deux semaines.** Indisponibilité des quatre classes de 3e : leurs séances
sont annulées en lot (motif « stage »), les enseignants libérés apparaissent disponibles pour des
remplacements. Aucune version n'est créée.

**S7. Un enseignant quitte l'établissement en février.** Il est **archivé** (§6), jamais supprimé :
ses séances passées le gardent. Son successeur reprend ses enseignements (`Service`) dans le
modèle, puis une version s'applique à la date de prise de fonction. Le cahier de textes continue,
puisqu'il suit l'enseignement et non l'enseignant.

**S8. Une famille consulte l'application.** Elle voit les deux semaines diffusées de chacun de ses
enfants : les séances de leurs classes et groupes à chaque date, avec les étiquettes dérivées.
Elle est notifiée des changements du journal qui touchent ces séances.

### 11.10 Questions ouvertes ajoutées

1. **Application partielle** d'une version ou brouillon mis de côté dans une photo (§11.6) ?
2. **Date d'application le jour même** pour les séances non commencées, ou toujours au plus tôt le
   lendemain ?
3. **Nature des enseignants** sur une séance : un seul rôle « remplaçant » ou distinguer la
   suppléance dans la discipline du remplacement de courte durée (règles de rémunération
   différentes) ?
4. **Horizon de régénération** : générer toute la période de la version, ou seulement jusqu'à la
   fin de la période (trimestre) en cours ?
