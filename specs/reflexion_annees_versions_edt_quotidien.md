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
| séance (nom à choisir, par exemple `timetable_session`, pour ne pas confondre avec la session SQLAlchemy ou la session de connexion) | établissement, date, heure de début, heure de fin, matière, état (prévue, annulée, déplacée, remplacée, ajoutée), origine (générée ou saisie), ligne de version d'origine, modifiée à la main (oui/non), motif, auteur |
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
