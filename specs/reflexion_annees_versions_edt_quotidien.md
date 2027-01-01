# Années scolaires, versions et emploi du temps quotidien — synthèse de la réflexion

*Statut : réflexion du 23 décembre 2026, révisée le 29 décembre (plus de tables de versions : on
applique le modèle annuel directement au quotidien, comme EDT, §5.2 ; plus de photos dans la base :
les essais passent par la duplication de base, §3). Les décisions prises le 29 décembre sont
rassemblées au §9 et au §10.11 ; le reste est proposé, et **rien n'est implémenté**. Le §11
(30 décembre) propose le menu « Gestion quotidienne ». Elle
complète le plan de montée en charge
([plan_montee_en_charge_multi_base.md](plan_montee_en_charge_multi_base.md)),
qu'elle a fait réviser (§7) et qui fait référence pour tout ce qui touche à l'hébergement. Une fois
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
| **EDT** (Index Éducation) | Copie de la base ou point de restauration (deux notions distinctes, voir ci-dessous) ; emplois du temps provisoires préparés sur une copie, puis réimportés | Une base par année | Base commune avec PRONOTE ; modifications « à partir de » une date de prise en compte ; module « Gestion par semaine et absences » ; nombre de semaines consultables limitable ; « Réinitialiser les EDT semaines » répercute l'annuel sur les semaines |
| **UnDeuxTemps** | — | « Préparer l'année suivante » crée un nouveau fichier | — |
| **Charlemagne** | Une sauvegarde par version | Archive de l'année précédente | Groupes partagés avec la vie scolaire et les notes |

Le détail de leur emploi du temps quotidien (EDT et PRONOTE, Skolengo, Charlemagne) est au §10.1.

Deux enseignements : **tous séparent les années**, et **EDT distingue nettement l'emploi du temps
annuel de l'emploi du temps à la semaine**, ce dernier étant celui qu'on publie et qu'on modifie au
quotidien.

**EDT a quatre notions voisines**, à ne pas confondre (aide en ligne d'Index Éducation, fiches
58-2981, 58-202, 58-207, 58-1958, 4100-4958) :

| | **Copie de la base** | **Point de restauration** | **Sauvegarde** | **Archive** |
|---|---|---|---|---|
| Ce que c'est | Un fichier `.edt` à part : une autre base | Une étape nommée de la même base, rangée par EDT | Un instantané automatique (toutes les heures par défaut) | Une conservation longue (quotidienne, 15 jours par défaut, 100 au plus) |
| Usage | **Une branche** : on la modifie à côté, sans déranger personne (remaniement après la rentrée, préparation de l'année suivante, mise en conformité STS) | **Un jalon** : « lors de la création de la base », enregistrer des essais, conseillé après chaque série du placement automatique | Perte de données | Garder les données |
| Retour | **Réimport** dans la base en service des emplois du temps de certaines classes, à une date de prise en compte (§5.2) | Consultation en lecture seule (bandeau violet), puis remise en service **en bloc** | Remise en service de la base entière | Idem |

L'aide ne dit pas ce que contient un point de restauration ; « mettre en service ce point de
restauration » laisse penser qu'il remet tout l'état de la base. Chez nous, la copie existe déjà
(« Dupliquer » dans la console d'instance) et tient aussi lieu de point de restauration : on
duplique la base avant un essai, et l'on revient à la copie s'il déçoit. Rien n'est ajouté à
l'intérieur d'une base (§3).

## 3. Une base par gestionnaire et par année scolaire

**La règle existe déjà** : une base Skolastix « vaut pour une année et une seule »
(`SystemSettingKey.SCHOOL_YEAR`, rappelé dans `spec.md` à propos de l'import STS). On la garde, et
on en tire les conséquences pour l'hébergement.

- **Gestionnaire** plutôt qu'« établissement » : une base peut porter plusieurs établissements
  (`school_id`), par exemple une cité scolaire qui réunit un collège et un lycée.
- **Les essais d'emploi du temps passent par une copie de la base** (« Dupliquer » dans la console
  d'instance), comme les copies et points de restauration d'EDT : on essaie sur la copie, ou l'on
  garde la copie comme point de retour. Pas de photos ni de versions à l'intérieur d'une base ;
  l'emploi du temps quotidien, lui, vit dans la base (§5), et la base en service ne dépend pas de
  ces essais. Une copie est une base de plus, en général temporaire. **Après la rentrée**, revenir à
  une copie écraserait le quotidien saisi entre-temps (séances, appels) : la copie ne sert plus
  qu'à essayer, et ce qu'on en retient se refait dans la base en service (pas de réimport, §9).
- **Préparer l'année suivante** : la base N est copiée en N+1, puis N+1 est purgée de ce qui ne
  passe pas l'année (séances, absences, notes…). Les identifiants recopiés restent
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

## 5. Deux niveaux d'emploi du temps, et un passage de l'un à l'autre

| Niveau | Ce que c'est | Qui le modifie | Qui le lit |
|---|---|---|---|
| **Modèle annuel** | Le modèle d'aujourd'hui : cours, placement, solveur, grille, heatmap. C'est l'atelier, l'équivalent de la copie de base d'EDT | Le planificateur | Le planificateur |
| **Emploi du temps quotidien** | Les séances datées, générées depuis le modèle annuel quand on l'applique, puis modifiées au jour le jour. L'équivalent de l'emploi du temps à la semaine d'EDT | La vie scolaire, la direction | Tout le monde : enseignants, élèves, familles, autres modules |

On passe du premier au second par une action explicite, **« Appliquer au quotidien »** (§5.2).
Il n'y a pas de niveau intermédiaire : aucune « version » du modèle n'est stockée.

### 5.1 Le modèle annuel

Inchangé. Il reste un modèle **hebdomadaire** (une semaine type, `Course.week_type`), que le
solveur optimise. Il ne connaît pas les dates, sauf à travers les alternances (`Alternation`,
calculées pour l'export STS) et les périodes.

### 5.2 Appliquer le modèle au quotidien

**Besoin** : dire à partir de quand une modification de l'emploi du temps annuel s'applique. Un
changement en cours d'année (nouveau trimestre, arrivée d'un enseignant, correction) se prépare dans
le modèle, puis s'applique « à partir du lundi 3 février », sans toucher aux semaines passées.

Le mot « publication » est écarté à dessein : la **diffusion** aux enseignants, aux élèves et aux
familles est une autre question, réglée sur le quotidien (§5.4).

**Ce que fait EDT** (guide pratique 2023, p. 149-151 et 169 ; fiches 4100-4958, 36-348, 507-2056).
Deux voies :

- **en temps réel**, sur la base commune EDT et PRONOTE : toute modification de l'annuel part
  aussitôt dans l'emploi du temps à la semaine, à partir d'une **date de prise en compte** réglée
  dans les paramètres et affichée au-dessus de la grille annuelle. Un calcul se fait en mode usage
  exclusif et se confirme en sortant de ce mode ;
- **par import**, quand les utilisateurs ne doivent pas voir les étapes : on travaille sur une copie
  de la base, puis on importe ses emplois du temps dans la base en service avec l'assistant
  « Importer des emplois du temps modifiés » (ressources, périodes, remplacer ou ajouter, date de
  prise en compte, liste des cours importés et supprimés, annuler ou valider).

EDT ne stocke pas de « version » : la liste des cours montre seulement une colonne « Semaine
d'application ».

**Chez nous : la voie de l'import, sans la copie.** Le modèle annuel joue le rôle de la copie de
base, les séances datées celui de l'emploi du temps à la semaine, dans la même base. Par défaut,
pas de répercussion en temps réel : un calcul déplace des centaines de cours d'un coup, et chaque
essai partirait chez les familles. Le temps réel reste une option à décider (§10.12).

**« Appliquer au quotidien » est une fenêtre de confirmation, pas un assistant.** L'assistant
d'import d'EDT doit tout demander parce qu'il ramène des données d'une autre base ; chez nous, la
plupart de ses choix ont une réponse évidente :

| Ce qu'EDT demande | Chez nous |
|---|---|
| Les classes à importer | **Les cours qui diffèrent de leurs séances futures** (« changements non appliqués »), tous par défaut. « Tout l'établissement » revient au même : un cours sans changement ne touche aucune séance. Pour n'en appliquer qu'une partie (le cas du brouillon, §10.7), on décoche des cours dans la liste ouverte par « Voir » dans le bandeau du visualiseur |
| La date de prise en compte | **Pré-remplie**, calculée (le lundi suivant, §10.12), modifiable ; jusqu'à la fin de l'année scolaire. Pas de date de fin : une limite dans le temps se décrit dans le modèle (périodes, alternances), un écart temporaire se fait au quotidien (§10.7) |
| Remplacer ou ajouter | **Supprimé** : la comparaison cours par cours met à jour, crée et supprime ce qu'il faut ; on ne voit pas de cas où l'on voudrait seulement créer |
| La liste des cours importés et supprimés | **Un aperçu en deux lignes** : séances mises à jour, dont celles de l'horizon diffusé et le nombre de personnes notifiées ; conflits avec des séances verrouillées et cours non datables, avec « Voir » |

Le cas courant tient en deux clics : « Appliquer au quotidien » dans le bandeau, puis « Appliquer ».
Valider écrit les séances ; le journal et les notifications suivent.

**Pas de tables de versions.** Ce qu'une version aurait figé est **déjà figé dans les séances** :

- **les heures, pas le créneau** : la grille horaire peut changer et supprimer des créneaux
  (`update_timeslot_on_weekgrid_change`) ; une séance garde ses heures ;
- **les dates, pas `week_type`** : l'alternance du cours est résolue en dates à la génération ;
- **les ressources** : dans les tables de liens de la séance ;
- **ce qui était prévu** : dans le champ `planned` de la séance, qui sert de référence à la
  comparaison suivante et aux étiquettes (« changement de salle »).

Une table de versions ne ferait que garder une seconde copie des mêmes informations. Elle ne
redeviendrait nécessaire que si l'on renonçait à matérialiser les séances (scénario B du §10.3).

**Pas de table d'application non plus.** L'application n'est pas un objet stocké, c'est une
opération sur les séances :

- **qui et quand** : les champs d'audit de l'ORM, présents sur toutes les tables
  (`create_user_id`, `write_user_id`, `create_date`, `write_date`), disent qui a généré ou mis à
  jour une séance, et quand ;
- **d'où vient une séance** : son origine (générée ou saisie) et son cours (`course_id`) ;
- **les notifications** se calculent au moment de l'application, dans la même opération, et
  partent regroupées dans la file d'envoi (une par personne, pas une par séance) ;
- **le bilan** (séances créées, modifiées, supprimées, conflits, cours ignorés) s'affiche dans
  l'aperçu, au moment de valider ;
- **les paramètres de l'action** (« le 20 janvier, à partir du 3 février, classes de 4e ») vont
  dans le journal applicatif, pour expliquer après coup un changement ; c'est la seule chose
  qu'une table aurait gardée en plus.

Les champs d'audit ne distinguent pas une séance **modifiée à la main** d'une séance **mise à jour
par une application** (la même personne peut faire les deux) : le drapeau `manually_modified` de la
séance reste indispensable, c'est lui qui la verrouille contre les applications suivantes.

**Règles proposées** :

- **la date de début peut être aujourd'hui** : seules les séances **non commencées** au moment de
  valider sont touchées ; une séance commencée ou terminée appartient au passé, qui ne se modifie
  que séance par séance (§10.7) ;
- **la comparaison se fait cours par cours** : le modèle actuel contre le champ `planned` des
  séances futures du cours ; d'où un indicateur **« changements non appliqués »** sur les cours,
  l'équivalent d'un `git status` ;
- **la « semaine d'application » d'EDT** n'a pas d'équivalent stocké : les champs d'audit des
  séances du cours disent quand elles ont été générées ou mises à jour ;
- une ligne de séance par **partie placée** d'un cours composé ;
- les cours **non placés ou en semaine Q** (quinzaine à déterminer) ne produisent **aucune séance**,
  puisqu'on ne sait pas les dater ; l'aperçu les liste comme « non datables ». Un cours qui avait
  des séances et n'est plus datable suit la règle générale : ses séances futures non verrouillées
  sont supprimées (§10.7). Pas de refus de l'application, pas de règle propre (décidé, §9) ;
- **la rentrée est une application comme une autre** : tout l'établissement, à partir du jour de la
  rentrée ;
- **une application par établissement** (`school_id`), puisque chaque établissement d'une base a son
  calendrier.

**Préparer le trimestre suivant** se fait au mieux **dans le modèle**, avec les alternances par
période qui existent déjà (« A-T1 », « A-T2 ») : l'application résout les dates, et le modèle entier
peut être appliqué sans risque. Pour le reste, on décoche des cours avant d'appliquer (§10.7).

### 5.3 L'emploi du temps quotidien

**Besoin** : l'emploi du temps **réel**, celui dont la vie scolaire et la direction ont besoin
chaque matin, même si rien n'est diffusé : séances annulées, enseignant remplacé, salle changée,
séance déplacée ou ajoutée. C'est le « module Gestion par semaine et absences » d'EDT, et le lot 4
de la feuille de route (« Emploi du temps opérationnel »).

**Séances matérialisées.** Une ligne par séance et par date, avec ses **valeurs effectives**
recopiées à la génération puis modifiées sur place. L'autre option, ne stocker que les écarts
(« annulée », « autre salle »), obligerait chaque lecture à recombiner le modèle et les écarts.
Avec des valeurs effectives :

- « les séances de M. Durand mardi » est une requête simple et indexée ;
- les conflits se détectent en SQL ;
- chaque séance a un identifiant stable, auquel rattacher plus tard l'appel et le cahier de textes.

| Table | Colonnes |
|---|---|
| `lessons` (classe `Lesson` ; « session » est écarté : une classe `Session` entrerait en collision avec `sqlalchemy.orm.Session`, importée partout, et avec la session de connexion) | établissement, date, minute de début, durée, matière, séance parente (cours composé), état (prévue, annulée, déplacée), nature (ordinaire, remplacement, rattrapage…), origine (générée ou saisie) — détail au §10.4, cours d'origine, enseignement (`service_id`), cause (l'absence qui l'explique), type de remplacement (courte ou longue durée), prévu (les valeurs à la génération), conflit avec le modèle (ce que dit le modèle quand une application l'a laissée de côté, §10.12), modifiée à la main (oui/non), motif ; l'auteur et les dates sont les champs d'audit de l'ORM |
| sept tables de liens : enseignants, personnels non enseignants, matériels, classes, groupes, parties de classe, salles | les ressources effectives (inventaire au §10.6) |
| `lesson_links`, `student_lesson_adjustments`, `lesson_change` | liens entre séances, ajustements d'un élève sur une séance, journal (§10.4 et §10.6) |
| `resource_absence` | ressource (enseignant, salle, classe, groupe, partie de classe, **élève**, **établissement** pour une fermeture), début, fin, motif. Pour un enseignant, la liste de ses **remplaçants de longue durée** (`resource_absence_substitutes` : remplaçant, du, au ; §10.4). Pour un élève : stage individuel, sortie, examen, une semaine ou quelques jours, sans toucher à ses aménagements à l'année |

À sa saisie, une absence ne modifie rien d'elle-même : elle **liste les séances touchées**, que la
vie scolaire traite une à une ou en lot (remplacer, annuler, déplacer). Une fois traitées, les
annulations et les remplacements de longue durée (sa liste de remplaçants) restent **rattachés à
l'absence** et se recalculent avec elle (§10.4, règle 2).

**Règles proposées** :

1. **Appliquer le modèle à partir d'une date D** (§5.2) met à jour les séances à partir de D, par
   différence :
   - les séances **antérieures à D**, et celles du jour déjà commencées, ne bougent jamais ;
   - les séances **non modifiées** sont mises à jour, créées ou supprimées ;
   - les séances **verrouillées** (modifiées à la main, liées à un remplacement, porteuses d'un
     appel ou d'un cahier de textes) sont conservées et **listées comme conflits** à arbitrer.
     C'est ce qui manque à « Réinitialiser les EDT semaines » d'EDT, qui les écrase. Une séance
     seulement annulée par une absence n'est pas verrouillée : elle est recalculée (§10.4, règle 2).
2. **Une modification quotidienne ne remonte jamais dans le modèle annuel.** Un changement durable
   se fait dans le modèle, puis par une nouvelle application.
3. **L'intégrité vaut aussi au quotidien** (contrainte transverse d'AGENTS.md) : aucun chevauchement
   strict ne peut être enregistré sur une ressource **à une date donnée**. C'est un contrôle
   nouveau, par date, distinct du modèle hebdomadaire du solveur.
4. **Le quotidien n'est jamais bloqué par un calcul** : les tables du quotidien sont exemptées du
   mode exclusif (`__exclusive_mode_exempt__`). Un calcul lancé par le planificateur ne doit pas
   empêcher la vie scolaire de saisir un remplacement à 8 h.
5. **La génération utilise le calendrier existant** : les semaines du cours, résolues depuis son
   alternance (`Alternation`, `WeekCalendar`), moins les vacances (`Holidays`) et les jours non
   travaillés.
6. **Rien ne passe l'année** : séances et absences ne sont pas recopiées dans N+1.

**Volume** : de l'ordre de quelques dizaines de milliers de séances par an pour un collège (une
trentaine de classes, environ 26 heures par semaine, 36 semaines, plus les groupes).

**Approfondi au §10** : scénarios de stockage et de représentation des changements, lien avec
l'annuel, application « à partir du », diagramme de classes.

**Plus tard** : l'aide du moteur pour trouver un remplaçant libre, une salle libre, un créneau de
rattrapage ou une permutation, par une évaluation sur une semaine datée, comme la heatmap
aujourd'hui, mais sur les séances réelles ; et les listes qui demandent de savoir où est chaque
élève à un instant donné (permanence, PPMS, entrées et sorties). Voir le §10.8.

### 5.4 La diffusion

Un réglage du quotidien, pas de l'application au quotidien :

- **par public** (enseignants, élèves, familles) ;
- avec un **nombre de semaines visibles à l'avance** (comme EDT) ;
- le **motif d'absence d'un enseignant n'est jamais diffusé** : c'est une donnée personnelle ;
- plus tard, des **notifications** (séance annulée, salle changée) envoyées par chaque base aux
  abonnés concernés ; le mécanisme est décrit dans le plan de montée en charge (§3.6).

Une personne présente dans plusieurs bases (deux établissements, ou les bases N et N+1 à la
rentrée) doit retrouver tous ses emplois du temps et un seul fil de notifications : application
unique des familles, menu « Mes établissements », correspondance UAI → base. C'est l'objet du plan
de montée en charge, §3.6 et lot 3.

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

## 7. Impact sur l'hébergement

Reporté dans [plan_montee_en_charge_multi_base.md](plan_montee_en_charge_multi_base.md), qui fait
référence : nombre de bases doublé pendant la préparation de la rentrée (§3.5), profil de charge
changé par le quotidien (§3.1), catalogue par année (lot 3), années archivées et stockage à froid
(lot 8), réplicas en lecture à réévaluer (§7), passage d'un établissement à l'autre et application
unique des familles (§3.6, lot 3). Les numéros de cette section renvoient au plan.

## 8. Ordre proposé

1. **L'archivage des référentiels** (§6) : prérequis des séances.
2. **« Appliquer au quotidien », la génération des séances et la vue quotidienne**, en
   consultation (§5.2, §5.3).
3. **Les modifications quotidiennes** : absences, remplacements, annulations, changements de salle,
   séances ajoutées, contrôle des conflits datés.
4. **La diffusion** (§5.4).
5. **La vie scolaire** (appel, cahier de textes), sur les séances.

À part, côté hébergement : **« Préparer l'année suivante »** (§3), qui conditionne le catalogue par
année du plan de montée en charge.

Rangement probable dans les modules : l'application et le quotidien dans un module nouveau qui
dépend de `timetable_base` ; l'archivage dans `base_school`.

## 9. Décisions et questions ouvertes

**Décidé le 29 décembre 2026 :**

1. **Pas de droit dédié pour appliquer le modèle au quotidien** : quiconque peut modifier le modèle
   annuel peut l'appliquer. Modifier l'annuel a pour finalité de changer le quotidien ; un droit
   distinct séparerait deux gestes qui n'en font qu'un. L'application reste une action explicite
   (§5.2), mais sans droit à part.
2. **Un groupe « Vie scolaire » modifie le quotidien.** Groupe de droits du module du quotidien,
   pour les CPE, les assistants d'éducation et les membres de la direction chargés des remplacements
   : création, modification et annulation des séances (`lessons` et leurs liens), absences
   (`resource_absence`), ajustements d'élèves par séance (`student_lesson_adjustments`), correction
   du passé ; lecture seule sur le modèle annuel. Il est impliqué par les groupes Gestionnaire et
   Admin, comme les autres droits métier.
3. **Export STS depuis le modèle annuel**, comme aujourd'hui, puisqu'il n'y a plus de version ;
   l'assistant d'export signale les cours qui ont des changements non appliqués.
4. **Pas de réimport depuis une copie de base** : trop lourd. Une copie sert à essayer (§3) ; ce
   qu'on en retient se refait dans la base en service.
5. **Cours non datables** (non placés ou en semaine Q) au moment d'appliquer : ni refus, ni règle
   propre. L'application se fait cours par cours : un cours non datable ne produit simplement aucune
   séance, et l'aperçu le signale. S'il avait des séances, la règle générale s'applique : ses
   séances futures non verrouillées sont supprimées, l'aperçu le montre, et l'on décoche ce cours
   avant d'appliquer si son dépositionnement n'est que provisoire (le temps d'un remaniement).

**Hors de cette réflexion** : la conservation (combien d'années restent en ligne en lecture seule,
durée légale de chaque catégorie de données au titre du RGPD) n'a pas d'impact technique sur ce
modèle ; elle se décidera plus tard.

**Encore ouvert :**

6. **Modèle de l'emploi du temps quotidien** : voir les décisions et questions du §10.11.

## 10. Approfondissement : le modèle de l'emploi du temps quotidien

*Ajouté le 23 décembre 2026, révisé le 29 (sans tables de versions), à partir de trois questions :
faut-il une table des séances datées qui pointe vers le cours annuel ? Comment représenter une
séance annulée ou remplacée ? Une modification de l'annuel s'applique-t-elle forcément à partir
d'une date postérieure au jour ? Toujours rien de décidé : ce sont des scénarios, avec une
recommandation.*

### 10.1 Ce que font les concurrents sur ce point

Recherche dans les documentations publiques (décembre 2026) : aide en ligne d'Index Éducation
(`docs.index-education.com`), guide pratique EDT 2023, documents de Skolengo. Pour Charlemagne,
presque rien n'est public.

| | **EDT + PRONOTE** (Index Éducation) | **Skolengo** (Kosmos) | **Charlemagne** (Aplim) |
|---|---|---|---|
| Modèle | Annuel + « emploi du temps de la semaine » qui peut diverger ; cours « exceptionnels » ajoutés à la semaine | Séances datées générées dans l'ENT à l'import d'EDT ; désormais un logiciel d'emploi du temps propre avec une « gestion quotidienne » | Consultation hebdomadaire, mensuelle, annuelle sur EcoleDirecte ; rien de public sur le modèle |
| Absence, annulation | L'absence d'un enseignant annule ses cours et libère la salle ; ou bien « placer en étude » sans annuler | Tableau des séances annulées ; élèves en stage signalés sur les feuilles d'appel | « Évènements imprévus » signalés aux familles |
| Remplacement | Porté par le cours annuel, ou par un cours exceptionnel créé pour l'occasion | Propositions de remplacement par la messagerie, acceptation, traçabilité ; **plusieurs remplaçants possibles sur une séance de 2 h** (remplacement partiel) | Non trouvé |
| Étiquettes | **Paramétrables par public** et liées au motif : « Absence » pour l'enseignant, « Prof. absent » pour l'élève, « Annulé » dans la grille de la classe | Non trouvé | Non trouvé |
| Modifier l'annuel | En temps réel, « à partir de » la date de prise en compte affichée au-dessus de la grille annuelle ; ou par import depuis une copie de la base : classes cochées, année complète ou période bornée, remplacer ou ajouter, date de prise en compte, liste des cours importés et supprimés, puis valider (§5.2) | Non trouvé | Non trouvé |
| Passé | Semaines verrouillables, option « verrouiller automatiquement les semaines écoulées » | Non trouvé | Cahier de textes archivé cinq ans |
| Erreur de date | Défaire et refaire, dupliquer les modifications, ou « Réinitialiser les EDT semaine », qui **efface aussi l'appel et le cahier de textes** des semaines touchées | — | — |
| Statistiques | Tableau des remplacements de courte durée (absences de moins de 15 jours, motif « exportable ») : part des cours non assurés et remplacés, exportée chaque semaine au ministère | Export « SCOPE Entrée » (classes, groupes, membres, séances) | — |
| Diffusion | Répercussion en temps réel vers PRONOTE ; export ENT à partir d'une date | Bouton « Publier vers l'ENT » après chaque modification | Suivi « en temps réel » dans l'application des familles |

Ce qu'on en retient :

- **l'appel et le cahier de textes se rattachent à l'occurrence datée** : chez Index, régénérer
  une semaine les détruit. D'où, chez nous, la régénération **par différence** et les séances
  **verrouillées** (§10.7) ;
- **le passé se verrouille**, et une modification de l'annuel porte toujours une date d'effet ;
- **cause, état et étiquette sont trois choses distinctes**, et l'étiquette dépend du public ;
- **un remplacement est une séance à part, liée à la séance annulée**, qui ne disparaît jamais ;
  il peut ne couvrir **qu'une partie** de la séance ;
- **les statistiques de remplacement** attendues par le ministère supposent de connaître la durée
  de l'absence et la nature du motif.

### 10.2 L'idée directrice : trois temps, trois règles

Une séance datée ne vit pas de la même façon selon qu'elle est passée, proche ou lointaine :

| Temps | Ce que c'est | Ce qu'on s'autorise |
|---|---|---|
| **Le passé** (séances commencées ou terminées) | Ce qui s'est **réellement passé** : la référence pour l'appel, le cahier de textes, les heures non assurées, la paie des remplacements | Rien d'automatique. Une correction à la main, motivée, tracée, sous un droit dédié |
| **Le futur diffusé** (dans l'horizon de diffusion, par exemple deux semaines) | Une **promesse** faite aux élèves, aux familles et aux enseignants | Mis à jour par une application, comme le futur lointain ; chaque changement est **notifié** |
| **Le futur lointain** | Une **projection** du modèle tel qu'il a été appliqué | Mis à jour par une application, sans notification |

Cette distinction répond à l'idée « en annule et remplace » : appliquer le modèle au quotidien **ne
produit jamais de « cours annulé »**. Toutes les séances futures non verrouillées sont mises à jour
de la même façon ; **l'horizon de diffusion ne décide que des notifications** (« emploi du temps
modifié à partir du 3 février ») ; le passé n'est pas touché. Le statut « annulé » reste réservé aux
événements du quotidien (enseignant absent, sortie, stage), ceux que l'on doit afficher comme tels.

### 10.3 Stocker les séances : trois scénarios

| | **A. Tout matérialiser** (recommandé) | **B. Les exceptions seulement** | **C. Horizon glissant** |
|---|---|---|---|
| Principe | Une ligne par séance et par date, pour toute la période appliquée, générée à l'application | Comme un agenda (iCalendar : règle de récurrence + exceptions) : une **version figée** du modèle est la règle, on ne stocke que les écarts (annulation, déplacement, séance ajoutée) | Matérialisé sur N semaines, calculé à la volée au-delà, depuis une version figée ; une tâche de nuit avance l'horizon |
| Lire « le mardi de M. Durand » | Une requête indexée | Recombiner la règle et les écarts à chaque lecture, en Python | Selon la date : requête ou calcul |
| Conflits datés en SQL | Oui | Non | En partie |
| Identifiant stable pour l'appel, le cahier de textes | L'identifiant de la séance | Un couple (ligne de version, date d'origine), comme le `RECURRENCE-ID` d'iCalendar | Seulement dans l'horizon |
| Tables de versions | **Inutiles** : les séances gardent les valeurs figées (§5.2) | Indispensables : la règle doit survivre aux changements du modèle | Indispensables au-delà de l'horizon |
| Nouvelle application | Mise à jour par différence (§10.7) | Rien à régénérer, mais les écarts orphelins (« séance du mardi déplacée » alors que le cours n'est plus le mardi) sont à arbitrer de toute façon | Les deux mécaniques |
| Volume | Collège : environ 30 000 séances par an, quatre à cinq liens par séance | Minimal | Minimal |
| Complexité | Faible | Toutes les lectures, tous les modules | La plus forte |

**Recommandation : A.** Le volume est négligeable pour SQLite comme pour PostgreSQL, et toutes les
lectures futures (familles, appel, statistiques, recherche d'une salle libre) deviennent de simples
requêtes. B est le modèle naturel d'un agenda personnel, mais il reporte la complexité sur chaque
lecteur, et oblige à stocker des versions. C cumule les deux mécaniques sans gain réel à cette
échelle.

### 10.4 Représenter les changements : trois scénarios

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
| Séance **écourtée** (enseignant en retard, sortie à 11 h sur un cours de 2 h) | Même ligne, horaire réduit sur place. Les minutes non assurées valent le prévu moins l'effectif. Étiquette « Cours écourté » |
| Séance supprimée (enseignant absent non remplacé, sortie, stage) | Même ligne, état **annulée**, motif et cause (l'absence qui l'explique) |
| Un enseignant absent sur deux en **co-enseignement** | Séance maintenue, enseignant retiré sur place ; pas d'annulation |
| Échange d'enseignants entre deux classes au même moment | Deux modifications sur place |
| Séance déplacée à un autre jour, rattrapage | La ligne d'origine passe **déplacée** ; une **nouvelle** séance la reprend (lien « déplacement » ou « rattrapage ») |
| Séance déplacée, puis déplacée de nouveau | La séance déplacée (saisie) se modifie sur place ; pas de chaîne |
| Autre enseignement à la place (remplacement de courte durée par un autre professeur, devoir surveillé, séance exceptionnelle) | La ligne d'origine passe **annulée** ; une **nouvelle** séance de nature « remplacement » la reprend (lien « remplacement ») |
| Remplacement **partiel** (deux remplaçants sur une séance de 2 h) | La séance d'origine est annulée ; chaque remplacement est une séance distincte, sur sa portion d'horaire, liée à elle |
| **Regroupement** : M. Durand absent, la 4e B rejoint la 4e C de Mme Martin en mathématiques, à la même heure | La séance de la 4e B est annulée ; la séance **existante** de la 4e C gagne la 4e B dans son public (sur place) et reprend la séance annulée (lien « regroupement ») : l'heure de la 4e B compte comme assurée |
| **Scission** : une moitié de la classe avec l'enseignant, l'autre au CDI | La séance garde l'enseignant et une partie du public (sur place) ; une nouvelle séance porte l'autre partie (lien « scission ») |
| Élèves envoyés en permanence plutôt que cours annulé | Séance annulée ; les élèves rejoignent une séance de nature « permanence » (feuille de route : gestion des permanences) |
| Permutation de deux séances | Deux déplacements |
| **Événement** qui prend des ressources (conseil de classe, réunion parents-professeurs, brevet blanc) | Séance de nature « événement » ; le contrôle des conflits datés oblige à traiter les séances touchées, en un seul geste ; elles sont annulées et liées à l'événement (lien « événement ») |
| **Fermeture de l'établissement** (neige, grève, journée banalisée, jour férié ajouté après la rentrée) | Absence de l'**établissement** (`resource_absence`), séances annulées en lot. Étiquette « Établissement fermé » |
| Séance ajoutée (réunion, devoir commun, rattrapage sans origine) | Nouvelle ligne, origine « saisie », sans cours d'origine |
| Séance faite mais jamais saisie, découverte après coup | Création dans le passé, sous le droit « corriger le passé » |
| Changement de grille horaire ou inversion des semaines A/B en cours d'année | Changement du **modèle**, puis application : tous les cours apparaissent modifiés, c'est attendu |

L'intuition de départ, « remplacé = un autre cours opérationnel pointe vers le cours annulé », est
donc retenue, **mais seulement quand l'enseignement, la date ou le public change**. Pour une simple
suppléance ou un changement de salle, une seule ligne suffit.

**Les liens entre séances : une table, pas un pointeur.** Un seul pointeur de la nouvelle séance
vers celle qu'elle reprend ne couvre qu'un sens : une séance reprise par plusieurs (remplacement
partiel) passe, mais pas une séance qui en reprend plusieurs (regroupement), ni une scission où la
séance d'origine continue. D'où une table **`lesson_links`** (séance d'origine, séance qui la
reprend, nature : déplacement, rattrapage, remplacement, regroupement, scission, événement), en
plusieurs-à-plusieurs. Les minutes réellement assurées se déduisent du chevauchement des horaires.
C'est structurant : les statistiques de remplacement et le calcul de l'emploi du temps effectif
reposent dessus.

**Règles qui accompagnent ce tableau** :

1. **Une application ne rapproche que les séances générées.** Une séance saisie (déplacée,
   rattrapage) garde son `course_id` et son `service_id`, pour que les aménagements des élèves
   détachés et le cahier de textes la suivent ; mais la règle de rapprochement (cours, date, partie)
   ne s'applique qu'aux séances d'origine « générée ».
2. **Ce que porte une absence est recalculé, un remplacement ponctuel est verrouillé.** Une séance
   seulement annulée par une absence, ou dont l'enseignant est remplacé par un remplaçant de longue
   durée de la liste de l'absence, n'est pas « modifiée à la main » : une application la met à jour,
   puis l'absence toujours en cours lui applique de nouveau son traitement. Une séance liée à un
   remplacement ponctuel, un regroupement ou un événement reste verrouillée. Le même mécanisme vaut
   quand on **modifie une absence** (dates prolongées ou raccourcies) ou qu'on la **lève** : les
   séances concernées sont réévaluées, et les remplacements devenus inutiles sont proposés à la
   suppression, jamais supprimés d'office s'ils sont verrouillés.
3. **Une absence partielle du public n'annule pas la séance.** Toute la classe absente : la séance
   est annulée. Un groupe, une partie de classe ou quelques élèves absents : la séance a lieu, la
   feuille d'appel est réduite. L'absence d'un groupe ou d'une partie de classe agit sur la liste
   des élèves, pas sur l'état de la séance.
4. **Une séance parente n'est qu'un conteneur**, comme le cours composé parent. Ce qui arrive se
   fait sur les parties (un seul professeur de langue absent n'annule que sa partie) ; l'état de la
   séance parente se déduit de celui de ses parties ; la déplacer déplace toutes ses parties.
5. **Une séance générée ne se supprime jamais à la main : elle s'annule.** Seule une séance saisie
   par erreur, sans appel ni contenu, peut être supprimée ; sinon l'historique a des trous.

Trois attributs distincts plutôt qu'un statut fourre-tout, car une séance peut à la fois changer de
salle et d'enseignant :

- **état** : prévue, annulée, déplacée ;
- **nature** : ordinaire, remplacement, rattrapage, exceptionnelle, devoir surveillé, permanence,
  événement (réunion, conseil de classe : une séance sans matière, pour que la recherche de salle
  libre et le contrôle des conflits voient tout) ;
- **écarts au prévu**, calculés par comparaison avec le **prévu** (`planned`, figé à la
  génération) : salle changée, enseignant changé, horaire changé ou écourté, public changé
  (regroupement, scission).

Les étiquettes affichées (« Prof. absent », « Cours annulé », « Changement de salle »,
« Remplacement », « Cours déplacé », « Cours exceptionnel », « Cours écourté », « Regroupement »,
« Établissement fermé ») se **dérivent** de ces trois attributs, du motif et des liens entre
séances ; elles ne sont pas stockées. Comme chez Index Éducation, le libellé dépend du
**public** : « Absence » pour l'enseignant, « Prof. absent » pour l'élève et sa famille, « Annulé »
dans la grille de la classe. Un paramétrage par motif et par public suffit.

**Remplacements de courte et de longue durée.** La réglementation ne les traite pas de la même
façon (qui décide, qui remplace, qui paie, ce qui remonte au ministère) ; le modèle doit donc les
distinguer explicitement.

*Côté réglementation* (à confirmer sur les textes : le seuil exact et les règles de rémunération ne
sont connus ici que par l'aide d'EDT, dont le tableau des remplacements de courte durée retient les
absences de moins de 15 jours dont le motif est « exportable ») :

| | **Courte durée (RCD)** | **Longue durée** |
|---|---|---|
| Absence visée | Quelques jours, en général moins de deux semaines | Plus longue : congé maladie, maternité, formation longue… |
| Qui décide | L'établissement (chef d'établissement, vie scolaire) | Le rectorat, qui nomme un remplaçant |
| Qui remplace | **Un enseignant de l'établissement**, au coup par coup, souvent d'une autre discipline (un professeur d'anglais prend la 4e B pendant l'heure de mathématiques) | **Un remplaçant extérieur** (titulaire sur zone de remplacement, contractuel), de la même discipline |
| Ce qu'il fait | Une heure ici, une heure là ; il ne reprend pas la progression | Il **reprend le service** du titulaire : ses classes, sa progression, son cahier de textes, ses notes |
| Rémunération | Par l'établissement, à l'heure (heures supplémentaires, ou mission du pacte) | Par le rectorat, sur le contrat ou le statut du remplaçant |
| Statistiques | Comptées dans les remplacements de courte durée remontés au ministère (heures non assurées, part remplacée) | Hors de ce décompte |

*Côté modèle* :

| | **Courte durée** | **Longue durée** |
|---|---|---|
| Où c'est décidé | **Séance par séance**, par la vie scolaire | **Sur l'absence** : la liste de ses remplaçants (ci-dessous) |
| Forme dans les séances | Une **nouvelle séance** de nature « remplacement », liée à la séance annulée par `lesson_links` (autre enseignement) ; ou la même séance avec un autre enseignant (même enseignement) | La **même séance**, enseignant changé sur place, en lot, sur la période de chaque remplaçant |
| Verrouillage | **Verrouillée** : c'est une décision prise à la main, qu'une application ne doit pas défaire | **Pas verrouillée** : elle se recalcule avec l'absence et sa liste de remplaçants (règle 2). Si l'absence est prolongée, le remplacement suit ; si le modèle change, il est réappliqué |
| Modèle annuel | Inchangé | Inchangé : il **garde le titulaire**, comme l'export STS et le service du titulaire |
| Cahier de textes | Rattaché à la séance de remplacement | Continue sans rupture, puisqu'il suit l'enseignement (`service_id`) et non l'enseignant ; à la fin de l'absence, les séances suivantes reviennent au titulaire sans rien faire |
| Type sur la séance (`replacement_kind`) | « courte durée » | « longue durée » |

**Le remplaçant n'arrive pas le premier jour.** C'est le cas courant d'une longue absence : le
professeur est absent à partir du lundi, le rectorat nomme un remplaçant qui arrive le jeudi de la
semaine suivante, et un second remplaçant peut prendre la suite du premier. Une seule colonne sur
l'absence ne le décrit pas ; d'où une **liste des remplaçants de l'absence**,
`resource_absence_substitutes` (absence, remplaçant, du, au), une ligne par remplaçant successif :

- les séances **antérieures à l'arrivée** du premier remplaçant sont traitées comme pour une absence
  courte : annulées (recalculées avec l'absence) ou remplacées au coup par coup (verrouillées une à
  une) ;
- les séances **couvertes par une ligne de la liste** prennent son remplaçant, sur place, en longue
  durée, et se recalculent avec la liste : ajouter un remplaçant, décaler une date d'arrivée ou
  prolonger l'absence met les séances à jour sans conflit ;
- une séance déjà remplacée à la main en courte durée, puis couverte par une ligne ajoutée après
  coup, est **verrouillée** : elle passe en conflit à arbitrer, jamais écrasée.

Le type de remplacement porté par la séance (`replacement_kind` : courte ou longue durée, vide
sinon) est donc posé par le chemin suivi : séance par séance (courte durée) ou liste des
remplaçants de l'absence (longue durée) ; il reste modifiable. Le remplaçant de longue durée est un
enseignant de la base comme un autre, créé à son arrivée.

Enfin un **journal** (`lesson_change`) note chaque changement : quoi, avant, après,
motif, nature (saisie au quotidien, application du modèle, correction) ; qui et quand sont les
champs d'audit de l'ORM. Les champs d'audit ne gardent que la dernière écriture d'une séance, d'où
ce journal : il sert à l'historique, à la correction des erreurs, et surtout aux
**notifications** : on notifie les changements du journal qui tombent dans l'horizon diffusé.

### 10.5 Le lien avec l'annuel : deux références, chacune son rôle

| Référence | Pourquoi | Si l'objet disparaît |
|---|---|---|
| **Cours annuel** (`course_id`) | La **clé de rapprochement** lors d'une nouvelle application (même cours, même date, même partie ⇒ même séance) | `NULL` : la séance passée reste intacte, elle ne sera simplement plus rapprochée |
| **Enseignement** (`service_id`, matière × classe ou groupe) | L'**identité pédagogique** qui traverse les applications et les changements d'enseignant : progression du cahier de textes, heures non assurées par enseignement, appel | `NULL` (rare) ; la matière et le public effectifs restent sur la séance |

Pointer **seulement** vers le cours annuel ne suffit pas : le cours peut être modifié, supprimé ou
régénéré (assistant de génération des cours), alors que la séance passée doit rester telle quelle.
C'est pour cela que la séance recopie ses **valeurs effectives** (date, heures, matière,
ressources) et garde **le prévu** (`planned`) : c'est elle, et non une version, qui fige l'annuel.

### 10.6 Les tables, au regard du cours annuel

Inventaire fait le 29 décembre 2026 sur `Course` (`timetable_base/models/course.py`), ses
extensions (`CourseSts` dans `timetable_french`, `CoursePlanning` dans `timetable_preparation`) et
toutes les tables qui pointent vers `courses`.

**Les tables qui ont un pendant au quotidien (huit)** :

| Annuel | Quotidien | Remarque |
|---|---|---|
| `courses` | `lessons` | La séance datée (colonnes ci-dessous) |
| `course_teachers` | `lesson_teachers` | Enseignants effectifs. Pas de colonne « rôle » : le remplaçant se déduit de l'écart avec le prévu (`planned`) |
| `course_non_teaching_staffs` | `lesson_non_teaching_staffs` | Surveillants, AESH… |
| `course_materials` | `lesson_materials` | Seulement si le matériel se réserve |
| `course_divisions` | `lesson_divisions` | |
| `course_groups` | `lesson_groups` | |
| `course_class_parts` | `lesson_class_parts` | |
| `course_classroom_requirements` | `lesson_classrooms` | **Pas une copie** : côté cours, des *exigences* (une salle ou un groupe de salles, avec une quantité) ; côté séance, les **salles effectives**, des salles précises, en simple lien plusieurs-à-plusieurs |

**Les colonnes de `courses`, une à une** :

- **reprises** : `school_id`, `subject_id`, `duration_minutes`, `is_co_teaching`, `name` (recopié
  pour l'affichage), et `parent_id`, qui devient `parent_lesson_id` pour garder la structure d'un
  cours composé (annuler tout le bloc, l'afficher comme un seul cours) ;
- **remplacées** : `timeslot_id`, `parent_timeslot_offset`, `week_type`, `alternation_id`,
  `period_type_id` et les périodes deviennent `date` et `start_minutes` (le codage de
  `Timeslot.minutes_from_midnight`) ;
- **abandonnées**, propres à la construction de l'annuel ou au solveur : `is_pinned`, `status`,
  `is_composed`, `lock_structure`, `composition_config`, `decomposition_status`,
  `underventilated_resource_ids`, `forbid_break_overlap`, `memo` ;
- **non recopiées**, lisibles par `course_id` : `modality_id`, `family_id`, et les colonnes des
  extensions (`is_excluded_from_sts`, `election_method_id`, `mission_id`,
  `weighting_coefficient_id`). Si une séance de remplacement doit un jour porter sa propre mission
  du pacte, une extension du modèle séance dans le module concerné s'en chargera ;
- **nouvelles** : `state`, `kind`, `origin`, `course_id`, `service_id`, `replacement_kind`,
  `absence_id`, `planned`, `model_conflict` (§10.12), `manually_modified`, `reason` ; qui et quand
  sont les champs d'audit de l'ORM.

**Les tables du cours sans pendant (quatre)** :

| Table | Pourquoi |
|---|---|
| `course_periods` | Les dates les remplacent |
| `course_constraint_associations` (`CourseToCourseConstraint`) | Contraintes du solveur |
| `course_teacher_weightings` | Pondération du service des enseignants, côté préparation |
| `student_course_adjustments` (aménagements, élèves détachés) | **Déjà datée** (`begin_date`, `end_date`) : les élèves d'une séance à la date d se calculent avec les aménagements valides ce jour-là, comme les appartenances aux parties de classe (`StudentClassPartLink`), par le `course_id` de la séance (§10.8, « Diffusion ») |

**Les tables vraiment nouvelles** : `lesson_links` (liens entre séances, §10.4),
`student_lesson_adjustments`, `resource_absence` et sa liste de remplaçants
(`resource_absence_substitutes`, §10.4), et le journal `lesson_change`.

`student_lesson_adjustments` est le pendant, pour une seule séance, de `student_course_adjustments`
: élève, séance (`lesson_id`), **mode** (détaché ou non suivi), motif. Mêmes modes, même règle de
priorité, même calcul de l'emploi du temps effectif (§10.8). Il couvre l'élève ajouté à une séance
d'une autre classe (détaché), l'élève dispensé d'une séance (non suivi) et les groupes à effectif
variable (« participants à la semaine »). Il ne concerne que les élèves : les enseignants, les
salles et les classes sont liés directement à la séance et modifiés sur place ; des lignes d'ajout
ou de retrait feraient pour eux une seconde source de vérité.

Les trois niveaux d'ajustement pour un élève, du plus durable au plus ponctuel :

| Durée | Outil | Exemple |
|---|---|---|
| L'année, une période | `student_course_adjustments` (détaché, non suivi), sur un cours | ULIS en mathématiques toute l'année |
| Quelques jours, une semaine | `resource_absence` sur l'élève | Stage la semaine du 9 mars |
| Une seule séance | `student_lesson_adjustments` (détaché, non suivi) | Y en mathématiques avec la 4e C pendant la sortie de sa classe (S9) |

Le stage reste une **période** dans `resource_absence`, et non une ligne « non suivi » par séance :
une séance créée ou déplacée dans la semaine après coup n'aurait pas sa ligne, et l'élève y serait
attendu à tort.

**Mutualiser le code : un mixin des ressources, pas un mixin « cours ».**

Ce qui est vraiment commun :

- **six relations de ressources, sous les mêmes noms** (`teachers`, `divisions`, `groups`,
  `class_parts`, `non_teaching_staffs`, `materials`) ; les salles restent propres à chaque modèle
  (`classroom_requirements` pour le cours, `classrooms` pour la séance). C'est l'argument décisif :
  le moteur de droits traverse des chemins par nom (« un élève ne voit que ses cours » passe par
  `class_parts.students.user_id`, `core/access_control.py`) ; avec les mêmes noms, les mêmes règles
  valent pour les séances. De même pour les widgets génériques et les métadonnées `info` ;
- **les colonnes simples** : `school_id`, `subject_id`, `duration_minutes`, `is_co_teaching`, `name`
  ;
- **la logique liée aux ressources** : nom calculé (`compute_name`, `_default_name`,
  `display_name`), règle « au moins une ressource » (`validate_has_at_least_one_resource`), cascade
  entre groupes et parties de classe (`_apply_group_class_part_cascade`), photographie des
  ressources (`_resource_ids_snapshot`), élèves de la structure (`_resolve_structural_students`), à
  condition de lui passer **une date**.

Ce qui n'y entre pas : le placement dans le temps (créneau, semaine, périodes contre date et
minutes), le solveur et la composition, les salles (exigences contre salles effectives) et les
contrôles de conflit. La requête « même ressource, même moment » a le même squelette, mais pas la
même condition de temps : un constructeur de requête commun, qui reçoit cette condition, vaut mieux
qu'une méthode partagée.

Recommandation :

- **un `CourseResourcesMixin`** pour les colonnes simples et les six relations : il garantit les
  mêmes noms, donc les mêmes droits et les mêmes widgets ;
- **des fonctions partagées** (`course_common.py`) pour la logique : nom calculé, élèves à une
  date, constructeur de requête de conflit. Plus faciles à tester et à réutiliser qu'une méthode
  héritée quand le comportement dépend du modèle temporel ;
- **pas de classe mère « cours »** : les cycles de vie (solveur et composition d'un côté ; états,
  remplacements et appel de l'autre) n'ont rien en commun.

Trois points techniques :

1. une relation plusieurs-à-plusieurs dans un mixin se déclare par `@declared_attr`, avec une
   table d'association **par classe** ; pour ne pas renommer les tables existantes
   (`course_teachers`…), le mixin doit recevoir le nom de chaque table ;
2. les relations inverses (`back_populates`, comme `Teacher.courses`) ne peuvent pas porter le même
   nom pour les deux classes : le mixin les nomme par classe (`Teacher.courses`,
   `Teacher.lessons`) ou s'en passe côté séance ;
3. les extensions de module (`ModelExtension`) étendent une classe concrète : `CourseSts` et
   `CoursePlanning` ne s'appliquent pas aux séances, et c'est voulu.

`StsComplianceMixin` montre déjà le motif (déclaré avant `Base`, pour que `super().create()`
atteigne `CRUDMixin`) ; le dispatch des `@constrains` passe par `dir(instance)` et trouve les
méthodes héritées.

**Concrètement** (esquisse, non prototypée) : le mixin reprend les déclarations que `Course` porte
aujourd'hui ; chaque classe lui fournit ses tables de liens.

```python
# timetable_base/models/course_resources.py
class CourseResourcesMixin:
    """Colonnes et ressources communes au cours annuel (Course) et à la séance datée (Lesson)."""

    __resource_tables__: dict[str, Table]               # fourni par chaque classe
    __resource_back_populates__: dict[str, str] = {}    # relations inverses, par classe

    # Colonnes simples : un mapped_column se déclare directement dans un mixin (SQLAlchemy 2.0).
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})
    subject_id: Mapped[Optional[int]] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=True, info={"label": N_("Matière")})
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60, info={"label": N_("Durée"), "type": "duration"})
    is_co_teaching: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Co-enseignement")})
    name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, info={"label": N_("Nom / Libellé")})

    # Relations plusieurs-à-plusieurs : @declared_attr, une table de liens par classe.
    @declared_attr
    def teachers(cls) -> Mapped[list["Teacher"]]:
        return relationship("Teacher", secondary=cls.__resource_tables__["teachers"],
                            back_populates=cls.__resource_back_populates__.get("teachers"),
                            info={"label": N_("Enseignants"), "widget": "many2many_tags_avatar"})
    # … idem pour divisions, groups, class_parts, non_teaching_staffs, materials

    @constrains('teacher_ids', 'non_teaching_staff_ids', 'division_ids', 'group_ids', 'material_ids', 'class_part_ids')
    def validate_has_at_least_one_resource(self, db): ...

    def _resource_ids_snapshot(self) -> dict: ...


class Course(CourseResourcesMixin, Base):           # tables actuelles, inchangées
    __tablename__ = "courses"
    __resource_tables__ = {"teachers": course_teachers, "divisions": course_divisions, ...}
    __resource_back_populates__ = {"teachers": "courses", "divisions": "courses", ...}
    # propre au cours annuel : timeslot_id, week_type, is_pinned, parent_id,
    # classroom_requirements, status, composition…

class Lesson(CourseResourcesMixin, Base):
    __tablename__ = "lessons"
    __resource_tables__ = {"teachers": lesson_teachers, "divisions": lesson_divisions, ...}
    # propre à la séance : date, start_minutes, state, kind, origin, course_id,
    # service_id, planned, manually_modified, classrooms (salles effectives)…
```

Pour `Course`, **le schéma ne change pas** : les déclarations changent seulement de place (à
vérifier en comparant le DDL généré avant et après). Ce que le mixin apporte, cas par cas :

- **les droits** : la règle « un élève ne voit que ses cours » s'écrit par chemins
  (`class_parts.students.user_id`, `divisions.students.user_id`, voir
  `tests/test_access_control.py`) ; sur `lessons`, elle s'écrit avec **les mêmes chaînes**. Sans le
  mixin, rien n'empêche qu'un jour `Lesson.classes` désigne ce que `Course` appelle `divisions`, et
  les règles divergeraient sans bruit ;
- **l'interface** : mêmes collections publiées (`teacher_ids`, `division_ids`…), mêmes métadonnées
  `info` ; les vues `ui.json` et les cartes de cours de la grille servent aux séances sans
  adaptation ;
- **l'application au quotidien** : recopier les ressources devient générique, et la comparaison
  porte sur deux photographies de même forme :

  ```python
  for rel in RESOURCE_RELATIONS:          # les six noms du mixin
      setattr(lesson, rel, list(getattr(course, rel)))
  lesson.planned = {**course._resource_ids_snapshot(), "date": ..., "start_minutes": ...}
  ```

- **les fonctions partagées** reçoivent indifféremment un `Course` ou un `Lesson` :
  `default_name(obj)`, `structural_students(obj, at_date)`, `resource_overlap_query(model, obj,
  time_clause)` (seule la condition de temps diffère) ;
- **les rapports et les outils de l'assistant IA**, qui lisent `teachers`, `divisions`…, passent
  aux séances avec peu de changements.

À prototyper sur `Course` seul avant d'écrire `Lesson` : `@declared_attr` avec une table de liens
fournie par la classe et les `back_populates` existants (`Teacher.courses`, `Division.courses`…) ;
la découverte des champs par le moteur générique (`Base.registry.mappers`, publication des
`*_ids`) ; les `@constrains` hérités, soumis comme les autres à l'ordre alphabétique de
`dir(instance)`.

### 10.7 Appliquer le modèle « à partir du »

La fenêtre « Appliquer au quotidien » est décrite au §5.2. Les règles de fond :

1. **La date de début D peut être aujourd'hui** : seules les séances **non commencées** au moment de
   valider sont touchées ; l'interface propose le lundi suivant. Les séances antérieures à D, et
   celles du jour déjà commencées, ne bougent jamais.
2. **L'application vaut de D à la fin de l'année scolaire, sans date de fin** (décidé, §10.11). Une
   date de fin laisserait les séances d'après avec l'ancienne valeur alors que le modèle porte la
   nouvelle : le cours resterait indéfiniment « non appliqué », et la prochaine application
   propagerait le changement au-delà de la date de fin. Une limite dans le temps se décrit donc
   **dans le modèle** : un cours par période grâce aux périodes et alternances (« A-T1 », « A-T2 »),
   dont l'application résout les dates, comme l'« import d'une nouvelle période » d'EDT crée une
   période dans l'annuel. Un écart temporaire se fait **au quotidien** (ci-dessous).
3. **Mise à jour par différence, pas « tout supprimer, tout recréer »** : pour chaque cours
   appliqué, on rapproche ses séances générées de ce que donne le modèle, par (`course_id`, date,
   partie) :
   - séance identique au modèle ⇒ **on ne touche à rien** (son identifiant, et donc le travail à
     faire déjà déposé, survivent) ;
   - séance différente ⇒ mise à jour sur place, `planned` mis à jour ;
   - séance sans équivalent ⇒ supprimée, y compris quand le cours a été dépositionné ou passé en
     semaine Q (il ne produit plus de séances) ;
   - date sans séance ⇒ séance créée.
4. **Séances verrouillées** : une séance modifiée à la main, liée à un remplacement ponctuel, un
   regroupement ou un événement, ou qui porte un appel, un contenu de cahier de textes ou du travail
   à faire, n'est **jamais** modifiée par une application : elle rejoint la **liste des conflits**
   à arbitrer dans l'aperçu (garder, appliquer le modèle, annuler). C'est la différence avec
   « Réinitialiser les EDT semaines », qui écrase tout. Ce que porte une absence (annulation,
   remplaçants de longue durée) ne verrouille pas : c'est recalculé (§10.4, règle 2).
5. **L'horizon de diffusion ne joue que sur les notifications** : les séances futures se traitent
   toutes de la même façon, qu'elles soient dans deux jours ou dans trois mois ; seules celles de
   l'horizon diffusé donnent lieu à une notification, regroupée par personne (« votre emploi du
   temps change à partir du 3 février »), pas une par séance. L'aperçu montre de toute façon toutes
   les séances supprimées avant de valider, et une séance proche que quelqu'un a préparée est
   verrouillée.

**Se tromper de date.** EDT propose trois remèdes (fiche 507-2056) : défaire et refaire avec la
bonne date, dupliquer les modifications sur les semaines manquantes, ou en dernier recours
réinitialiser les semaines. Chez nous, si la bonne date n'est pas passée (aujourd'hui compris, pour
les séances non commencées), on applique de nouveau avec la bonne date : la différence ne touche
que ce qui doit changer. Si elle est déjà passée, on corrige le passé séance par séance
(ci-dessous).

**Corriger le passé** reste possible, mais **séance par séance**, jamais par une application : une
application faite à la mauvaise date, un appel saisi sur la mauvaise séance, une salle mal notée.
Droit dédié, motif obligatoire, entrée au journal de nature « correction ».

**Les changements temporaires ne passent pas par le modèle.** Stage de troisième, semaine
d'examens, voyage : on déclare l'indisponibilité de la classe (`resource_absence`), on liste les
séances touchées, on les annule en lot ; le modèle ne bouge pas, et tout redevient normal à la fin
de l'indisponibilité. Deux semaines dans une autre salle, une semaine banalisée organisée
autrement : on **modifie les séances en lot, au quotidien**, sur la plage de dates voulue, comme le
« dupliquer les modifications sur d'autres semaines » d'EDT. Ces séances deviennent modifiées à la
main, donc verrouillées : une application ultérieure ne les écrase pas.

**Le modèle annuel est un brouillon unique.** Si le planificateur a commencé à préparer le deuxième
trimestre dans le modèle et qu'une correction urgente doit valoir dès lundi, appliquer tout le
modèle ferait partir le brouillon avec. Deux parades, sans réimport depuis une copie (§9) :

- **préparer le trimestre avec les alternances par période** (« A-T2 ») : les cours du deuxième
  trimestre coexistent avec ceux du premier, et l'application résout les dates ; il n'y a plus de
  brouillon à protéger. La correction urgente porte sur un cours du premier trimestre : on
  l'applique à partir de lundi, et elle s'arrête d'elle-même à la fin de sa période ;
- **n'appliquer que les cours que le brouillon ne touche pas**, en décochant les autres dans la
  liste des changements non appliqués. Si la correction porte sur un cours en cours de remaniement,
  il faut d'abord finir ou défaire ce remaniement.

### 10.8 Ce que les besoins à venir demandent au modèle

| Besoin | Exigence sur le modèle |
|---|---|
| **Diffusion** aux élèves, aux familles, aux enseignants (ENT, application des familles, flux iCalendar personnel) | Pas de matérialisation par élève. L'emploi du temps d'un élève à la date d suit **la règle de l'emploi du temps effectif** de la spec (« Élèves détachés et aménagements d'emploi du temps », § « Emploi du temps effectif d'un élève »), déjà appliquée à l'impression et aux droits, et qui doit rester **le seul calcul, partout** : les séances de sa structure à cette date (classe, parties de classe, groupes ; appartenances datées, `StudentClassPartLink`), **plus** les séances des cours où il est détaché, **moins** leur plage commune avec les séances de sa structure, **moins** les séances des cours non suivis, selon les lignes de `student_course_adjustments` actives à cette date ; **moins** les séances couvertes par une **indisponibilité ponctuelle de l'élève** (`resource_absence` sur l'élève : X en stage la semaine du 9 mars), affichées avec leur motif plutôt que retirées sans explication ; enfin les ajustements propres à une séance (`student_lesson_adjustments`) : un élève en mode **détaché** sur une séance la suit comme un élève détaché (même règle de priorité : la plage commune est retirée des séances de sa structure, et il ne peut pas être détaché dans deux séances qui se chevauchent), un élève en mode **non suivi** ne la suit pas. Les aménagements visent des cours : ils s'appliquent aux séances par leur `course_id`, et à une séance de remplacement ou déplacée par la séance qu'elle reprend (`lesson_links`). Le calcul d'aujourd'hui (`effective_roster`, `student_timetable.py`) raisonne en jours, heures et semaines ; il sera à généraliser aux séances datées. Horizon par public, étiquettes dérivées, motif d'absence jamais diffusé |
| **Notifications** | Le journal des changements, filtré par horizon et par personne concernée |
| **Appel** | Une ligne par (séance, élève) ; la liste des élèves attendus suit la même règle (emploi du temps effectif à la date de la séance), avec les **participants à la semaine** des groupes à effectif variable (feuille de route, lot 4), saisis comme des ajustements par séance (`student_lesson_adjustments`). Un élève en indisponibilité ponctuelle (stage) figure sur la feuille d'appel avec ce motif, sans être compté absent, comme le fait Skolengo pour les élèves en stage |
| **Cahier de textes** | Contenu et travail à faire rattachés à la séance ; progression suivie par **enseignement** (`service_id`), qui survit à un changement d'enseignant (remplaçant de longue durée) |
| **Heures non assurées**, taux de remplacement (export hebdomadaire au ministère) | Séances annulées avec leur cause ; l'absence porte sa durée et un motif marqué « exportable » ; minutes reprises par d'autres séances, d'après `lesson_links` et le chevauchement des horaires (remplacement, regroupement) ; minutes perdues des séances écourtées (prévu moins effectif) ; par enseignement et par classe |
| **Rémunération** des remplacements, missions du pacte | L'enseignant effectif sur chaque séance ; son rôle (titulaire, remplaçant) se déduit de l'écart au prévu et de la nature de la séance ; le type de remplacement (`replacement_kind`, courte ou longue durée) sépare les deux régimes |
| **Salles libres, remplaçant libre** | Index par (ressource, date) ; les réunions et conseils de classe sont des séances de nature « événement » |
| **Séances sans salle** à une date (pendant au quotidien de « voir les cours sans salle », feuille de route, lot 2) | Une séance peut n'avoir aucune ligne dans `lesson_classrooms` (salle fermée, déplacement, rattrapage saisi sans salle) : liste générique filtrée par domaine, et compteur dans le bandeau du visualiseur |
| **Aide au placement au quotidien** : séances ou rattrapages qui peuvent aller sur un créneau libéré, classés par poids (pendant de « lister les cours non placés qui peuvent aller dans ce créneau », lot 2) | Évaluer une journée ou une semaine **datée** (séances réelles, absences, conflits datés) avec le même moteur que la heatmap de l'annuel |
| **Permutations possibles** de séances à une date (pendant de « afficher les permutations possibles », lot 2) | Même évaluation datée, pour proposer les échanges sans conflit ; la permutation elle-même est déjà décrite : deux déplacements liés par `lesson_links` (§10.4) |
| **Listes de présence en permanence et au CDI** (lot 4, « gestion des permanences / CDI ») | Qui doit être en permanence à 10 h : les élèves **sans séance** à ce moment d'après leur emploi du temps effectif, plus ceux qu'on y envoie (séance de nature « permanence »). C'est l'emploi du temps effectif calculé **à l'envers** (d'un moment vers les élèves libres), pour tous les élèves d'un coup : à rendre rapide |
| **Listes de présence pour le PPMS** (plan particulier de mise en sûreté) | Savoir **où est chaque élève à un instant donné** : salle de sa séance, permanence, CDI, sortie, absent, en stage, sorti de l'établissement. Combine séances, salles, appel, absences et autorisations de sortie. Les listes doivent **s'imprimer ou rester consultables hors ligne** : en alerte, le réseau peut manquer |
| **Autorisations de sortie et listes d'entrées et de sorties** | Une **autorisation de sortie** sur l'élève (sortie libre, sortie en cas d'absence d'un enseignant, sortie après le dernier cours), donnée par la famille. À ne pas confondre avec le **régime** (`regime_id` : externe, demi-pensionnaire, interne), qui existe déjà. Avec les séances réelles de la journée, on en déduit le premier et le dernier cours effectifs de chaque élève, donc les listes d'entrées et de sorties, qui changent dès qu'une séance est annulée |
| **Interopérabilité** (ENT tiers, export) | Identifiant stable de séance et flux des changements (le journal) |
| **Préparer l'année suivante** | Rien du quotidien ne passe dans N+1 (§5.3, règle 6) |

Deux constats sur ce tableau :

- **rien ne remet en cause le modèle des séances.** Ces besoins reposent sur deux capacités :
  **évaluer une journée ou une semaine datée** (aide au placement, permutations, salles libres,
  séances sans salle, remplaçant libre) et **savoir où est chaque élève à un instant donné**
  (diffusion, appel, permanence, PPMS, entrées et sorties). La seconde est le calcul de l'emploi du
  temps effectif, dans un sens ou dans l'autre : il doit rester **le seul calcul** et être rapide
  sur tous les élèves d'un établissement ;
- **un seul ajout de données** : l'autorisation de sortie de l'élève, distincte du régime de
  demi-pension.

### 10.9 Diagramme de classes recommandé (scénarios A et M3)

```mermaid
classDiagram
direction LR

class CourseResourcesMixin {
  <<mixin : colonnes et relations communes>>
  +int school_id
  +int subject_id
  +int duration_minutes
  +bool is_co_teaching
  +str name
  +teachers
  +non_teaching_staffs
  +materials
  +divisions
  +groups
  +class_parts
}
class Course {
  <<modèle annuel, brouillon>>
  +int id
  +int parent_id
  +int timeslot_id
  +WeekType week_type
  +classroom_requirements
}
class Service {
  <<enseignement>>
  +int id
  +int subject_id
  +int division_id
  +int group_id
}
class Lesson {
  <<séance datée>>
  +int id
  +date date
  +int start_minutes
  +int parent_lesson_id
  +int service_id
  +LessonState state
  +LessonKind kind
  +LessonOrigin origin
  +int course_id
  +ReplacementKind replacement_kind
  +int absence_id
  +json planned
  +json model_conflict
  +bool manually_modified
  +str reason
  +classrooms
  +labels() list
  +is_locked() bool
}
class LessonResourceLinks {
  <<sept tables de liens>>
  lesson_teachers
  lesson_non_teaching_staffs
  lesson_materials
  lesson_divisions
  lesson_groups
  lesson_class_parts
  lesson_classrooms
}
class LessonLink {
  <<liens entre séances>>
  +int from_lesson_id
  +int to_lesson_id
  +LinkKind kind
}
class StudentLessonAdjustment {
  <<ajustement d'un élève sur une séance>>
  +int lesson_id
  +int student_id
  +AdjustmentMode mode
  +str reason
}
class LessonChange {
  <<journal>>
  +int id
  +int lesson_id
  +ChangeKind kind
  +json before
  +json after
  +str reason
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
class ResourceAbsenceSubstitute {
  <<remplaçants de longue durée>>
  +int absence_id
  +int teacher_id
  +date date_from
  +date date_to
}
class PublicationSetting {
  <<réglage de la base, par public>>
  +Audience audience
  +int weeks_ahead
}
class Attendance {
  <<module appel, à venir>>
  +int lesson_id
  +int student_id
  +str status
}
class LessonLog {
  <<cahier de textes, à venir>>
  +int lesson_id
  +int service_id
  +text content
  +text homework
}

class LessonState {
  <<enumeration>>
  PLANNED
  CANCELLED
  MOVED
}
class LessonKind {
  <<enumeration>>
  REGULAR
  REPLACEMENT
  MAKEUP
  EXCEPTIONAL
  SUPERVISED_TEST
  STUDY_HALL
  EVENT
}

CourseResourcesMixin <|-- Course
CourseResourcesMixin <|-- Lesson
Course "0..1" <.. "n" Lesson : générée depuis, rapprochement
Service "0..1" <-- "n" Lesson : enseignement
Lesson "1" <-- "n" LessonLink : from_lesson_id
Lesson "1" <-- "n" LessonLink : to_lesson_id
Lesson "0..1" <-- "n" Lesson : parent_lesson_id
Lesson "1" *-- "n" LessonResourceLinks
Lesson "1" *-- "n" StudentLessonAdjustment
Lesson "1" *-- "n" LessonChange
ResourceAbsence "0..1" <-- "n" Lesson : cause
ResourceAbsence "1" *-- "n" ResourceAbsenceSubstitute
Lesson "1" <-- "n" Attendance
Lesson "1" <-- "n" LessonLog
```

Le cycle de vie d'une séance :

```mermaid
stateDiagram-v2
direction LR
[*] --> Prevue : application du modèle ou saisie
Prevue --> Prevue : salle, enseignant, horaire du jour
Prevue --> Annulee : absence, sortie, stage
Prevue --> Deplacee : déplacement, permutation
Annulee --> Prevue : absence levée
Deplacee --> Prevue : déplacement annulé
Prevue --> [*] : nouvelle application (non verrouillée)
note right of Annulee
  reprise par d'autres séances
  (lesson_links : remplacement,
  regroupement, événement)
end note
note right of Deplacee
  reprise par la nouvelle séance
  (lesson_links : déplacement)
end note
```

Pour comparaison, le scénario B (exceptions seulement), qui oblige à stocker une version figée du
modèle :

```mermaid
classDiagram
direction LR
class TimetableVersionLine {
  <<règle de récurrence, figée>>
  +int id
  +int day_of_week
  +time start_time
  +json weeks
  +json resources
}
class LessonOverride {
  <<exception, façon RECURRENCE-ID>>
  +int version_line_id
  +date original_date
  +LessonState state
  +date new_date
  +time new_start_time
  +json new_resources
}
class ExtraLesson {
  <<séance ajoutée>>
  +date date
  +time start_time
  +json resources
}
TimetableVersionLine "1" <-- "n" LessonOverride
LessonOverride "0..1" <-- "n" ExtraLesson : remplace
```

### 10.10 Scénarios déroulés

**S1. Un enseignant absent deux jours.** On saisit l'absence de M. Durand mardi et mercredi.
L'écran liste ses six séances. Mardi 10 h, Mme Martin (anglais) prend la 4e B : la séance de
mathématiques passe « annulée » (cause : l'absence) et une séance « remplacement » d'anglais est
créée, qui la reprend (`lesson_links`) ; l'appel de 10 h se fait sur la séance d'anglais. Les cinq
autres sont annulées en lot. Les familles voient « Prof. absent » sur les cinq, « Remplacement »
mardi 10 h ; le motif n'apparaît nulle part. Si l'absence est levée, les séances annulées par elle
repassent « prévues », et la séance d'anglais est proposée à la suppression (elle est verrouillée
par le remplacement, donc jamais supprimée d'office).

**S2. Changement de salle ponctuel.** Jeudi, la salle 12 est indisponible (travaux) :
indisponibilité de la salle, séances listées, salle 14 affectée sur place. Étiquette « Changement de
salle », écart calculé avec le prévu ; notification si jeudi est dans l'horizon diffusé.

**S3. Rattrapage.** La séance annulée de mardi est rattrapée le vendredi suivant à 16 h : nouvelle
séance de nature « rattrapage », liée à la séance annulée (`lesson_links`, rattrapage) ; les
statistiques d'heures non assurées la décomptent.

**S4. Le modèle modifié, appliqué le 20 janvier à partir du lundi 3 février.** L'aperçu liste les
séances créées, modifiées et supprimées. Toutes les séances non verrouillées à partir du 3 février
sont mises à jour par différence ; seules celles de l'horizon diffusé donnent lieu à une
notification. Le 27 janvier est déjà diffusé mais antérieur à D : rien ne bouge. Une séance du 3
février porte déjà du travail à faire : elle est verrouillée et listée comme conflit ; le
planificateur choisit de la garder ou d'appliquer le modèle (le travail à faire suit la séance si
elle est seulement déplacée dans la journée, sinon on prévient l'enseignant). Les familles reçoivent
une notification par personne.

**S5. Erreur découverte après coup.** L'application du 3 février mettait la 4e B en salle 12 au lieu
de 14 ; on est le 12. On corrige le modèle, on applique à partir du 13, pour la seule 4e B ; les
séances du 3 au 12 restent fausses dans l'historique, sauf correction séance par séance (droit
dédié, motif), utile seulement si cela compte (appel saisi par un autre enseignant, par exemple).

**S6. Stage de troisième, deux semaines.** Indisponibilité des quatre classes de 3e : leurs séances
sont annulées en lot (motif « stage »), les enseignants libérés apparaissent disponibles pour des
remplacements. Le modèle annuel ne bouge pas.

**S7. Un enseignant quitte l'établissement en février.** Il est **archivé** (§6), jamais supprimé :
ses séances passées le gardent. Son successeur reprend ses enseignements (`Service`) dans le
modèle, puis on applique ses cours à partir de la date de prise de fonction. Le cahier de textes
continue, puisqu'il suit l'enseignement et non l'enseignant.

**S8. Une famille consulte l'application.** Elle voit les deux semaines diffusées de chacun de ses
enfants : les séances de leurs classes et groupes à chaque date, avec les étiquettes dérivées.
Elle est notifiée des changements du journal qui touchent ces séances.

**S9. Un élève accueilli dans une autre classe.** La 4e B va au musée mardi matin : une séance de
nature « événement » (« Sortie au musée »), pour la classe, remplace ses cours de la matinée. Y ne
peut pas y aller : on le **détache** dans la séance de mathématiques de la 4e C de 10 h
(`student_lesson_adjustments`, mode détaché). Par la règle de priorité, cette séance retire de son
emploi du temps la plage commune avec la sortie de sa classe : un seul geste suffit, sans le retirer
à la main de la sortie. Il figure sur la feuille d'appel de la 4e C avec la mention « détaché », et
sa famille voit « Mathématiques, 4e C » mardi à 10 h. Le contrôle des conflits l'empêche d'être
ajouté au même moment à une autre séance. Rien ne change dans le modèle annuel ni dans ses
aménagements à l'année.

**S10. Un regroupement.** M. Durand est absent mardi à 10 h ; sa 4e B rejoint la 4e C de Mme Martin,
en mathématiques elle aussi, à la même heure. La séance de la 4e B passe « annulée » (cause :
l'absence) ; la séance de la 4e C, qui existait déjà, gagne la 4e B dans son public, sur place, et
la reprend (`lesson_links`, regroupement). L'appel de la 4e B se fait sur la séance de la 4e C ; les
familles de la 4e B voient « Regroupement avec la 4e C, salle 14 » ; l'heure compte comme assurée
dans les statistiques. Si l'absence est levée avant, la 4e B est proposée au retrait de la séance de
la 4e C (elle est verrouillée par le regroupement), et sa propre séance repasse « prévue ».

### 10.11 Décisions et questions sur le modèle du quotidien

1. **Une répercussion en temps réel en option**, comme la base commune d'EDT, pour les bases qui
   la préfèrent à la validation explicite ? Proposition et maquettes au §10.12 ; la validation
   explicite reste le défaut (décidé) ; l'option elle-même est **à décider**.

Décidé le 29 décembre 2026 :

2. **Distinguer les remplacements de courte et de longue durée**, que la réglementation ne traite
   pas de la même façon (§10.4, « Remplacements de courte et de longue durée ») ; seuils et règles
   de rémunération à vérifier sur les textes.
3. **Horizon de génération : la fin de l'année scolaire.** Une application génère les séances
   jusqu'au dernier jour de l'année scolaire, pas seulement jusqu'à la fin du trimestre.
4. **Le prévu (`planned`) sert de référence** pour savoir si un cours diffère de ses séances
   futures. Le doute portait sur autre chose : la **clé de rapprochement** (`course_id`, date,
   partie). Quand un cours est recréé (assistant de génération des cours) ou recomposé (ses parties
   régénérées), il change d'identifiant : ses séances apparaissent alors comme supprimées et
   recréées plutôt que modifiées. C'est sans perte pour les séances ordinaires, et les séances
   verrouillées restent protégées (elles passent en conflits), mais l'aperçu est plus bruyant. Un
   rapprochement de secours par enseignement, date et heure (`service_id`, `date`, `start_minutes`)
   pourra le corriger si le cas se révèle fréquent.

**À fixer tôt** (revue du 29 décembre 2026 : bon marché maintenant, coûteux une fois des séances
enregistrées) :

5. **Le fuseau horaire par établissement.** Une séance garde une date et des minutes depuis minuit,
   en heure locale ; un établissement d'outre-mer n'est pas à l'heure de Paris. Le fuseau est un
   réglage de l'établissement, utilisé pour les notifications et le flux iCalendar.
6. **Les temps de trajet entre sites** (sites distants, BR-007) : le contrôle des conflits datés
   reprend la règle de l'annuel, sinon un changement de salle peut rendre un enchaînement
   impossible.
7. **Le verrouillage optimiste** : deux personnes qui modifient la même séance en même temps (la
   vie scolaire, le matin, au moment des absences) ; l'enregistrement vérifie `write_date`. C'est
   un mécanisme générique de l'ORM, critique ici.

**Hors du modèle, assumé** :

- **l'enseignant partagé entre deux bases** : son absence se saisit dans chacune, et les conflits
  entre bases restent invisibles ; c'est la conséquence d'une base par gestionnaire ;
- **la demi-pension** : ses services ne sont pas des séances.

### 10.12 Une répercussion en temps réel, en option : la proposition

Maquettes dans [reflexion_annees_versions_edt_quotidien/](reflexion_annees_versions_edt_quotidien/)
(`maquettes.html`, images `t1` à `t4` ; recapture :
`node specs/reflexion_annees_versions_edt_quotidien/capture.mjs`).

**Le réglage.** Un mode pour toute la base (pas un par établissement : une base réunit au plus
quelques établissements d'un même gestionnaire, qui travaillent de la même façon), dans
**Paramètres › Réglages** : **validation explicite** (par défaut) ou **temps réel**. En temps réel,
un **délai de regroupement des notifications** s'ajoute. L'horizon de diffusion vaut pour les deux
modes.

**La date de prise en compte n'est pas un réglage.** C'est une valeur **calculée** : par défaut le
**lundi suivant**, pour que la semaine en cours ne soit jamais touchée par une modification de
l'annuel. Elle est **modifiable là où l'on travaille** : en temps réel, dans le bandeau du
visualiseur (au-dessus de la grille, comme le menu déroulant d'EDT) et dans la fiche d'un cours ;
en validation explicite, dans la fenêtre « Appliquer au quotidien ». Elle ne descend jamais sous
« maintenant » (les séances non commencées). Un choix fait par l'utilisateur vaut pour sa session
de travail, puis le calcul par défaut reprend : une date choisie un jour ne s'applique pas, oubliée,
des semaines plus tard.

![Le réglage](reflexion_annees_versions_edt_quotidien/t1-reglage.png)

**Ce qui change au visualiseur.** En validation explicite, un bandeau compte les cours qui ont des
changements non appliqués et ouvre la fenêtre d'application ; le cours déplacé porte une pastille.
En temps réel, le bandeau rappelle que les gestes partent au quotidien et à partir de quand ; chaque
enregistrement est suivi d'un bilan (séances touchées, conflits), avec **Annuler** tant que la
notification n'est pas partie.

![Le visualiseur dans chaque mode](reflexion_annees_versions_edt_quotidien/t2-visualiseur.png)

**La fenêtre « Appliquer au quotidien »** (§5.2) : une date pré-remplie, un aperçu en deux lignes,
« Appliquer ». La liste des changements non appliqués, ouverte par « Voir », sert à décocher des
cours.

![Appliquer au quotidien](reflexion_annees_versions_edt_quotidien/t3-appliquer.png)

**Un calcul automatique suit le mode, sans étape de plus** (décidé le 29 décembre 2026). En
validation explicite, le calcul écrit dans le modèle et l'on applique ensuite, comme toute autre
modification. En temps réel, il s'applique aussitôt, comme un glisser-déposer : la fin du calcul
affiche un bilan (séances touchées, dont celles de l'horizon diffusé, conflits), pas une demande
de confirmation. Les garde-fous sont ceux du mode : la date de prise en compte calculée au lundi
suivant et le regroupement des notifications. Un calcul appliqué ne s'annule pas d'un clic : pour
un essai risqué, on duplique la base avant (§3).

**Les conflits à arbitrer** sont communs aux deux modes : une séance verrouillée n'est jamais
écrasée, elle attend « Garder » ou « Appliquer le modèle ».

![Conflits à arbitrer](reflexion_annees_versions_edt_quotidien/t4-conflits.png)

**Uniquement avec les mécanismes génériques.** Ces écrans ne doivent pas donner lieu à des
composants dédiés : chacun s'écrit avec ce qui existe déjà (architecture.md §5.F, §15.AK, §15.M,
§33.E) :

| Écran | Mécanisme générique |
|---|---|
| **Conflits à arbitrer** (figure 4) | Pas de table de conflits : une colonne de la séance (`model_conflict`), renseignée par l'application quand elle laisse une séance verrouillée de côté (ce que dit le modèle, en JSON), et un champ calculé « pourquoi elle est verrouillée ». La liste est une **liste générique** des séances (`ui.json`) filtrée par un domaine (« a un conflit avec le modèle ») ; « Garder » et « Appliquer le modèle » sont des **actions par ligne** (`listConfig.rowActions`, appel de méthode avec les droits habituels) ; les mêmes, sur une sélection, des actions groupées (`__actions__`, type `bulk_api`, paramètre `ids`) |
| **Changements non appliqués** (figure 3, à droite) | Liste générique des cours filtrée par un domaine (« diffère de ses séances futures », champ calculé) ; la sélection et le menu « Actions » de la liste lancent l'application sur les cours cochés (`bulk_api`) |
| **Fenêtre « Appliquer au quotidien »** (figure 3, à gauche) | Un **assistant générique** (`TransientModel`, `GenericWizard.vue` / `GenericForm.vue`) : la date en champ, l'aperçu en champs calculés, « Appliquer » en action |
| **Bandeau du visualiseur** (figure 2) et compteur de conflits | Un compte par domaine sur l'API générique ; le bandeau reprend le composant de bandeau existant |
| **Réglage du mode** (figure 1) | Une entrée de **Paramètres › Réglages** (`SystemSettingsForm`) |

Un manque éventuel se comble dans le mécanisme générique (une option de plus), jamais par un écran à
part.

**Ce que coûte le temps réel**, en plus de la validation explicite :

- **une mise à jour à chaque enregistrement** d'un cours : la différence porte sur un seul cours
  (une trentaine de séances), donc rapide, mais elle passe par tous les chemins d'écriture des cours
  (fiche, grille, glisser-déposer, outils de l'assistant IA, imports, écriture du résultat d'un
  calcul, `write_back_course_placement_assignments`) ;
- **des notifications regroupées** par délai, pour ne pas en envoyer une par déplacement ;
- **« Annuler »** après coup, tant que les notifications ne sont pas parties ;
- **un risque d'usage** : un glisser-déposer maladroit, ou un calcul lancé trop tôt, atteint tout
  de suite les emplois du temps diffusés. La date de prise en compte calculée au lundi suivant le
  limite.

**Recommandation** : construire d'abord la validation explicite, seule ; elle sert aussi de socle au
temps réel (même différence, mêmes conflits, mêmes notifications). Ajouter le temps réel ensuite,
si des établissements le demandent.

## 11. Le menu « Gestion quotidienne »

*Proposition du 30 décembre 2026, non décidée. Maquettes dans
[reflexion_annees_versions_edt_quotidien/](reflexion_annees_versions_edt_quotidien/)
(`maquettes_quotidien.html`, images `q1` à `q6` ; recapture :
`node specs/reflexion_annees_versions_edt_quotidien/capture.mjs maquettes_quotidien.html`).*

### 11.1 Le menu

Une nouvelle racine, **« Gestion quotidienne »**, après « Emploi du temps », dans la même teinte
(Klepsydrix, `teal` : une couleur par module, architecture.md §30) :

| Entrée | Contenu | Figure |
|---|---|---|
| **Semaine** | Le visualiseur sur une semaine datée (§11.2), avec le choix des jours affichés | q1, q3, q6 |
| **Séances** | La liste des séances, sur le modèle de la liste des Cours (§11.4) | q4 |
| **Absences** | La liste et la fiche des absences, avec leurs remplaçants et les séances touchées | q5 |
| **Conflits avec le modèle** | La liste des séances laissées de côté par une application (§10.12) | t4 |
| **Journal des changements** | Le journal `lesson_change`, en lecture seule | — |

Le menu est ouvert au groupe « Vie scolaire » (§9) et à ceux qui l'impliquent (Gestionnaire,
Admin). Les enseignants, les élèves et les familles ne passent pas par lui : ils verront leur
emploi du temps par la diffusion (§5.4). Restent dans « Emploi du temps » : le visualiseur de
l'annuel, avec le bandeau des changements non appliqués et la fenêtre « Appliquer au quotidien »
(figures t2 et t3).

### 11.2 Le visualiseur de la semaine : les ajustements proposés

![Semaine datée](reflexion_annees_versions_edt_quotidien/q1-semaine.png)

Même grille, mêmes filtres de ressources, mêmes gestes que le visualiseur de l'annuel. Ce qui
change :

1. **Une vraie semaine.** Navigation ‹ ›, « Aujourd'hui », choix d'une date ; la semaine A ou B est
   affichée (calendrier `WeekCalendar`), plus choisie ; une semaine de vacances affiche une grille
   vide avec le nom des vacances. Pas de nouveau sélecteur dans la barre : les filtres par
   ressource restent ceux de la grille de l'annuel, et les jours affichés se choisissent dans les
   réglages de la grille (point 7).
2. **Des colonnes datées.** « Mar. 5 janv. » ; le jour passé est grisé et ne se modifie plus (sauf
   le droit « corriger le passé ») ; aujourd'hui est surligné, avec la ligne de l'heure ; un jour
   fermé (absence de l'établissement, jour férié) est hachuré avec son motif.
3. **Des cartes qui montrent l'état de la séance** : à traiter (touchée par une absence, sans
   décision), annulée (hachurée, barrée), remplacement et rattrapage (filet), salle changée,
   écourtée, déplacée (fantôme à l'ancienne place), verrouillée (cadenas : appel fait, travail à
   faire), appel fait (coche). Les étiquettes sont celles du §10.4, dérivées, jamais stockées.
4. **Le volet « À traiter »** remplace « Cours à planifier » : absences sans décision, séances sans
   salle, conflits avec le modèle ; un clic filtre la grille.
5. **La fiche de la séance** remplace la Fiche T du cours : la fiche générique de `lessons` en
   fenêtre (GenericForm), avec ses actions en tête (`__actions__`) : Remplacer…, Annuler la
   séance, Changer de salle, Déplacer…, Écourter, Ouvrir le cours. Une séance passée n'offre que
   « Corriger ».

   ![Fiche de la séance](reflexion_annees_versions_edt_quotidien/q2-fiche-seance.png)

6. **Des gestes datés.** Glisser une carte dans la même journée la modifie sur place ; vers un autre
   jour, c'est un déplacement (nouvelle séance liée par `lesson_links`) ; jamais vers le passé.
   Le dépôt sur une ressource occupée ouvre la fenêtre de conflit existante, avec les contrôles
   datés. Tirer le bord d'une carte l'écourte ou la prolonge. Dessiner une plage crée une séance
   ajoutée (origine « saisie »), plus un cours.
7. **Choisir les jours affichés**, dans la section « Ce qui est affiché » du panneau des réglages
   de la grille (engrenage en bout de barre de filtres), sur les **deux** visualiseurs :
   - **visualiseur de l'annuel** : une case par jour où l'établissement a des créneaux, toutes
     cochées par défaut (donc rien ne change tant qu'on n'y touche pas), mémorisées avec les
     autres réglages de la grille, par base. Les onglets « Emploi du temps » des fiches, qui n'ont
     pas de réglages, montrent toujours tous les jours ;
   - **visualiseur de la gestion quotidienne** : des valeurs relatives à aujourd'hui, à la place de
     « Semaines » et « Période » : **toute la semaine** (défaut), **aujourd'hui**, **demain**,
     **jusqu'à la fin de la semaine**. Avec « aujourd'hui » ou « demain », les flèches ‹ › avancent
     d'un jour ; un jour fermé reste affiché, hachuré, avec son motif.

   Combiné à la mise en page « ressources en colonnes », qui existe déjà, et aux enseignants choisis
   dans le filtre « Enseignants », c'est la vue du matin pour la vie scolaire : un seul jour, une
   colonne par enseignant, qui montre d'un coup d'œil qui est libre. Aucun sélecteur
   « Enseignants / Salles / Classes » de plus : les filtres par ressource suffisent.

   ![Aujourd'hui, enseignants en colonnes](reflexion_annees_versions_edt_quotidien/q3-journee.png)

   ![Choisir les jours affichés](reflexion_annees_versions_edt_quotidien/q6-reglages-jours.png)

8. **« Remplacer… »** propose les enseignants libres à cette date, même discipline d'abord (une
   requête par ressource et date) ; glisser une séance à traiter vers la colonne d'un enseignant
   libre ouvre la même fenêtre, pré-remplie. Le classement plus fin (heatmap datée, §10.8) vient
   ensuite.
9. **Ce qui disparaît** dans ce visualiseur : le choix de la semaine A/B et des périodes, le
   placement assisté et le score, « Placer les N », l'épinglage. Ils appartiennent à l'annuel.

**Plus tard** : impression de la journée, aide au rattrapage et permutations (§10.8), listes du
jour (permanence, PPMS, entrées et sorties).

### 11.3 Ajouter cette couche sans toucher aux autres usages du visualiseur

**Ce qui existe.** Le panneau `TimetableGrid` (`TimetableView.vue`, module `timetable_base`) sert
à **sept** endroits : le visualiseur (page entière) et six onglets « Emploi du temps » de fiches
(enseignants, personnels, classes, groupes, élèves, salles), qui passent `panel.context`.
`TimetableView.vue` est l'**enveloppe** : elle lit l'état partagé du module (`timetable.ts` :
cours, filtres, semaine, sélection) et branche les gestes. Les composants de grille
(`components/TimetableGrid.vue`, `GridContainer`, `BaseGrid`, `CourseCard`, `GridFilterBar`,
`Sidebar`) sont presque entièrement **pilotés par leurs propriétés et leurs événements** ; ils ne
lisent du partagé que les réglages d'affichage (store `grid` : couleurs, gestes) et des listes de
référence. Un précédent existe : les morceaux de l'emploi du temps effectif d'un élève
(`student_piece`, `studentTimetables.ts`) sont déjà des **copies de cours adaptées** que la grille
affiche sans savoir d'où elles viennent.

**Le principe** : les composants de grille restent ceux de `timetable_base` ; le quotidien a **sa
propre enveloppe**, dans **son propre module**.

1. **Un module `timetable_daily`**, qui dépend de `timetable_base` : modèles du quotidien, menu
   (`ui.json`), et dossier miroir `frontend/src/modules/timetable_daily/` qui déclare un panneau
   `DailyTimetableGrid` → `DailyTimetableView.vue` (registre des modules, architecture.md §28).
   Sans le module, rien ne change : son code n'est même pas téléchargé.
2. **Son propre état** (`useDailyTimetable`) : semaine affichée, filtres, sélection, séances lues par
   l'API générique avec un domaine sur la date. Il ne lit ni n'écrit l'état du visualiseur de
   l'annuel (`timetable.ts`), et surtout pas `gridStore.selectedCourseIds` : la Fiche T des cours
   (`CoursePopinOverlay`, montée en permanence) s'ouvrirait sur un identifiant de séance. Les
   réglages d'affichage (couleurs, gestes) peuvent rester communs.
3. **Un adaptateur `lessonToCard`**, sur le modèle de `student_piece` : une séance devient une carte
   de la même forme qu'un cours (créneau retrouvé par le jour et la minute de début, durée,
   ressources, sous les mêmes noms grâce au mixin du §10.6), plus un champ d'interface
   `lesson_view` (état, étiquettes, verrou, séance d'origine). Règle à tenir : **une séance commence
   toujours sur un créneau de la grille**, comme un cours (le pas horaire, architecture.md §10.C).
4. **Des ajouts dans `timetable_base`, tous facultatifs**, dont la valeur par défaut reproduit
   exactement l'écran d'aujourd'hui :

   | Ajout | Composant | Sans lui (les sept usages actuels) |
   |---|---|---|
   | `timeMode: 'annual' \| 'dated'` | `TimetableGrid`, `GridFilterBar`, `GridSettingsPanel` | `'annual'` : semaine A/B et périodes, comme aujourd'hui ; `'dated'` affiche à la place le navigateur de semaine, et dans les réglages les jours relatifs (aujourd'hui, demain…) |
| `hiddenDays` (jours masqués), **fait le 30 décembre 2026** | `TimetableGrid`, `GridContainer` | Aucun jour masqué, comme avant. Le visualiseur de l'annuel le tire de ses cases à cocher ; celui du quotidien passera les jours hors de son choix relatif |
   | `dayHeaders` (libellé daté, aujourd'hui, fermé et motif) | `BaseGrid` | En-têtes actuels (« Lundi ») |
   | `nowMinutes` (ligne de l'heure) | `BaseGrid` | Pas de ligne |
   | `lesson_view` sur une carte | `CourseCard` | Carte actuelle |
   | emplacement (`slot`) du volet latéral | `Sidebar` / `TimetableGrid` | Volet « Cours à planifier » actuel |
   | `canDrop(carte, cible)` | glisser-déposer | Tout dépôt permis, comme aujourd'hui |

   Le placement assisté, le score et « Placer les N » dépendent déjà de propriétés
   (`fetchHeatmap`, `showScore`, `canPlace`) : l'enveloppe du quotidien ne les passe pas.
5. **Les gestes restent des événements** (`move`, `resizeCourse`, `selectCourse`, `createCourseAt`…),
   que chaque enveloppe interprète : `TimetableView` déplace un cours (`timetable.ts`),
   `DailyTimetableView` modifie ou déplace une séance (API des séances, déplacement = nouvelle
   séance et lien).
6. **Des garde-fous** : les tests actuels de la grille (`TimetableView.form.test.ts`,
   `GridContainer.resources.test.ts`, `CourseCard.resize.test.ts`…) passent sans changement ; un test
   vérifie qu'en l'absence des nouvelles propriétés le visualiseur et un onglet de fiche
   s'affichent comme avant ; de nouveaux tests couvrent le mode daté ; une vérification dans le
   navigateur porte sur le visualiseur, une fiche et la semaine datée.

**Écarté** : un paramètre `"mode": "daily"` sur le panneau `TimetableGrid` existant. Il ferait
cohabiter l'annuel et le quotidien dans la même enveloppe et le même état partagé, chaque
fonction testant le mode : c'est précisément ce qui toucherait les sept usages actuels.

### 11.4 La liste des séances

![Liste des séances](reflexion_annees_versions_edt_quotidien/q4-seances.png)

Sur le modèle de « Emploi du temps › Cours › Liste » : une **liste générique** de `lessons` à
gauche, la **fiche générique** à droite (`ui.json` seulement).

- **Colonnes** : horaire, matière, classes, enseignants, salles, état (avec l'étiquette dérivée) ;
  masquées par défaut : nature, origine, cours d'origine, cause, type de remplacement.
- **Regroupement par date** (`groupBy`) ; **arbre** des parties d'une séance composée
  (`treeBy: parent_lesson_id`, comme `parent_id` pour les cours).
- **Filtres prédéfinis** (`predefinedFilters`, domaines) : Cette semaine, À traiter, Annulées,
  Remplacements, Sans salle, Conflits avec le modèle (`model_conflict`), Verrouillées, Passées.
- **Fiche en onglets** : Séance (date, horaire, ressources, état, nature, cause), Élèves (emploi du
  temps effectif à la date, ajustements de la séance), Liens (`lesson_links` dans les deux sens),
  Journal (`lesson_change`), Prévu (`planned`, en lecture seule) ; mêmes actions qu'au §11.2.

### 11.5 Les objets du quotidien, et où les trouver

![Absences](reflexion_annees_versions_edt_quotidien/q5-absences.png)

| Objet | Table | Où on le trouve |
|---|---|---|
| **Séance** et ses sept tables de ressources | `lessons`, `lesson_teachers`… (§10.6) | Gestion quotidienne › Semaine (grille) et › Séances (liste) |
| **Absence** (enseignant, salle, classe, groupe, partie de classe, élève, établissement) | `resource_absence` | Gestion quotidienne › Absences |
| **Remplaçants de longue durée** | `resource_absence_substitutes` | Liste intégrée de la fiche d'une absence |
| **Liens entre séances** | `lesson_links` | Onglet « Liens » de la fiche d'une séance ; pas d'entrée de menu |
| **Ajustements d'un élève sur une séance** | `student_lesson_adjustments` | Onglet « Élèves » de la fiche d'une séance, et fiche de l'élève, à côté de ses aménagements à l'année |
| **Journal des changements** | `lesson_change` | Gestion quotidienne › Journal des changements (lecture seule), et onglet « Journal » de la fiche d'une séance |
| **Conflit avec le modèle** | colonne `model_conflict` de la séance | Gestion quotidienne › Conflits avec le modèle |
| **Changements non appliqués** | champ calculé sur les cours | Emploi du temps › Visualiseur (bandeau et liste ouverte par « Voir ») |
| **Autorisation de sortie** | colonne de l'élève | Fiche de l'élève |
| **Réglages** (mode, regroupement des notifications, horizon de diffusion) | paramètres de la base | Paramètres › Réglages |

Plus tard, une entrée « Listes du jour » réunira les listes de permanence, du PPMS et d'entrées et
de sorties (§10.8).

### 11.6 Découpage proposé

1. Le module `timetable_daily`, ses modèles, la liste **Séances** et la liste **Absences**, en
   consultation (les séances générées par « Appliquer au quotidien »).
2. La **semaine datée** en lecture : adaptateur, ajouts facultatifs de `timetable_base`, volet « À
   traiter ».
3. Les **gestes et les actions** : fiche de la séance, Remplacer…, Annuler, Déplacer, Écourter,
   traitement des absences, conflits avec le modèle.
4. Le journal des changements.

Le **choix des jours affichés** sur le visualiseur de l'annuel ne dépend pas du quotidien : il est
**fait depuis le 30 décembre 2026** (jours masqués `hiddenDays`, `spec.md` « Filtres Cumulatifs »
§ 5, `architecture.md` § 15.AL) et servira tel quel au quotidien, avec ses valeurs relatives.
