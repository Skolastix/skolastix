# Paramètres système : un écran de réglages au lieu d'une table clé/valeur — proposition

*Statut : **proposition du 28 décembre 2026 ; E livrée le même jour** (voir la mise à jour ci-dessous ; archivée le 29 décembre, restes dans
`roadmap.md`). Elle porte sur l'écran **Paramètres ›
Config globale** (`system_settings_setting`, `base_school/ui.json`) et sur le mécanisme du socle
qui l'alimente : `core/models/system_setting.py` (`declare_setting`, `SystemSetting`) et le widget
`SystemSettingValueField.vue`. Mécanisme actuel : `architecture.md` § 28.I. Les maquettes avant/après
sont dans [parametres_systeme/](parametres_systeme/) : `maquettes.html` et les images `p1` à `p4`,
qu'on recapture avec `node specs/archive/parametres_systeme/capture.mjs`. Les « avant » sont des **captures
de l'écran réel** (images `reel-*`, base de démonstration, 1280 × 800) ; les « après » sont dessinés
à la même échelle. Le texte prime sur le dessin.*

*Mise à jour du 28 décembre — **proposition E décidée et livrée**, directement (sans passer par la
liste améliorée A + B + C) : page **Paramètres › Réglages** en formulaire, rubriques déclarées
(`declare_setting_section`), aide, valeur par défaut, unité et bornes déclarées, types heure et
JSON, sommaire des rubriques et badge « Modifié » (options génériques de `GenericForm`), panneau
générique `SingleRecordForm`, widget générique `secret`. Décision de l'utilisateur :
`SystemSettingValueField` est **supprimé**, et la liste brute avec lui (pas de liste gardée pour
l'administrateur). Détail technique : `architecture.md` § 28.I ; fonctionnel : `spec.md` § 0quater.
Non faits : la création des lignes manquantes à la mise à niveau (lot 2 : la valeur par défaut est
seulement lue quand la ligne manque, et écrite au premier enregistrement), le lien vers l'assistant
« Grille horaire » à côté de la durée du créneau (l'aide le dit), et les réglages d'administration à
part (proposition F, question ouverte n° 3).*

| Maquette | Proposition |
|---|---|
| [p1-liste-rubriques.png](parametres_systeme/p1-liste-rubriques.png) | A + B + C sur l'écran actuel : rubriques, libellés courts, clés figées, colonne « Par défaut », saisie typée |
| [p2-cle-et-defaut.png](parametres_systeme/p2-cle-et-defaut.png) | B : la clé n'est plus une liste déroulante, « Revenir à la valeur par défaut » remplace la corbeille |
| [p3-saisie-typee.png](parametres_systeme/p3-saisie-typee.png) | C : heure, nombre avec unité, JSON résumé, aide en infobulle |
| [p4-page-reglages.png](parametres_systeme/p4-page-reglages.png) | E : page de réglages en formulaire, sommaire des rubriques |

![A + B + C sur l'écran actuel](parametres_systeme/p1-liste-rubriques.png)

## 1. Ce que l'on voit aujourd'hui

L'écran est une liste générique de la table `system_settings`, une ligne par paramètre, deux
colonnes : la clé (« Paramètre système ») et la valeur. Sur la base de démonstration, 21 lignes,
déclarées par sept modules ou parties du socle.

| Constat | Détail | Effet pour l'utilisateur |
|---|---|---|
| **Rubriques simulées dans le libellé** | « [Grille horaire] : … », « [Nommage groupe] : … », « [Assistant] : … » ; trois paramètres n'ont pas de préfixe (année scolaire, mode d'évaluation des classes, mutualisation des groupes réduits). | Pas de regroupement réel ; la liste mêle les sujets, et l'ordre affiché (celui des lignes en base) n'est pas celui des déclarations. |
| **Clé modifiable** | La clé est une liste déroulante des clés déclarées, éditable sur chaque ligne. | On peut transformer « Année scolaire » en « Séparateur des groupes » par erreur ; seule la clé d'un secret est protégée (`SystemSetting.update`). |
| **Ajout et suppression de lignes** | « Ajouter une ligne… » et une corbeille par ligne, y compris pour un paramètre obligatoire. | Les clés appartiennent aux modules : ajouter n'a de sens que pour une clé supprimée par erreur, et supprimer fait perdre la valeur sans retour à une valeur par défaut. |
| **Valeurs par défaut dispersées** | Chaque module crée ses lignes à sa façon : `hooks.py` (`HALF_BOARD_SETTING_DEFAULTS`), scripts de migration, insertions SQL de `init_demo.py`, repli codé dans la fonction de lecture. | Une ligne absente se voit comme « pas de ligne », sans dire quelle valeur s'applique alors. |
| **Saisie peu adaptée** | Heures en minutes après minuit (`600`, `930`) ; horaires affichés par séquence en JSON brut (lecture seule) ; quotas sans unité. | Il faut savoir que 600 veut dire 10 h 00. |
| **Pas d'aide** | `declare_setting` n'a pas de `help` ; le libellé porte toute l'explication (« jetons par compte et par jour (0 = sans plafond) »). | Libellés longs, rien sur l'effet d'un réglage. |
| **Réglages loin de leur usage** | La durée d'un créneau et le premier jour sont aussi réglés par l'assistant « Grille horaire » ; la demi-pension a son menu ; le nommage des groupes sert dans Groupes. | Deux endroits pour un même réglage, sans lien entre eux. |

Ce qui marche et qu'il faut garder : chaque module **déclare** ses paramètres (`declare_setting`,
avec type, options, obligatoire, lecture seule, secret, place dans la liste), le socle refuse une
clé non déclarée, contrôle le type à l'écriture et ne renvoie jamais un secret en clair. Toutes les
propositions ci-dessous s'appuient sur ces déclarations : aucune liste de paramètres n'est écrite
dans l'interface.

## 2. Principe

Un paramètre système est **un réglage de l'application**, pas une donnée que l'on crée ou supprime.
L'écran doit donc ressembler à une page de réglages (comme `res.config.settings` d'Odoo) : des
rubriques, un champ par réglage avec son widget et son aide, une valeur par défaut connue, et rien
pour créer, renommer ou supprimer une clé.

## 3. Propositions

Elles sont indépendantes et peuvent être livrées dans l'ordre. A à D améliorent l'écran actuel
sans en changer la nature ; E le remplace ; F est un complément.

### A. Rubrique déclarée (`section`)

`declare_setting(..., section=N_("Grille horaire"))` remplace le préfixe « [Grille horaire] : » du
libellé, qui redevient court (« Durée minimale d'un créneau »). Le socle publie la rubrique comme un
champ calculé de la ligne (`section`, exposé, lecture seule) ; la liste se regroupe dessus avec le
regroupement générique déjà en place (`listConfig.groupBy`, architecture.md § 15.Z), dépliée.

Ordre : rubriques dans l'ordre de leur première déclaration, paramètres dans l'ordre des
déclarations (`declared_settings()`), et non plus celui des lignes en base. Le plus simple : la
lecture de `SystemSetting` renvoie ses lignes triées par la place de leur clé (surcharge de `read`
côté socle). Une liste générique n'a pas aujourd'hui de tri par défaut déclarable dans `ui.json` ;
ce serait l'autre voie, plus générale, mais à construire.

Rubriques de départ : Année scolaire, Grille horaire, Nommage des parties de classe, Nommage des
groupes, Demi-pension et sites, Pré-rentrée, Import et export, Assistant IA, Administration.

### B. Clés figées et valeur par défaut déclarée

- `declare_setting(..., default="30")` : la valeur par défaut fait partie de la déclaration. Le
  socle crée à chaque mise à niveau la ligne de toute clé déclarée qui n'en a pas (comme il
  synchronise les droits, `sync_rights`), avec cette valeur. Les créations à la main dans
  `hooks.py`, les migrations et les insertions SQL du jeu de démonstration disparaissent ; la
  lecture (`get_system_setting_value`) retombe sur la valeur déclarée si la ligne manque encore.
- La liste ne propose plus ni ajout ni suppression (`disableAdd`, `disableDelete`) ; la clé n'est
  plus modifiable (`readOnly`, et refus côté modèle pour toutes les clés, plus seulement les
  secrets). La colonne affiche le libellé (`display_name`), pas la clé technique.
- « Supprimer » devient l'action **« Revenir à la valeur par défaut »** sur une sélection. Un repère
  « modifié » (point d'accent, ou colonne « Par défaut » en gris) distingue une valeur choisie de la
  valeur livrée.

### C. De vrais types de saisie

Nouveaux `value_type`, chacun publié au widget et contrôlé à l'écriture comme les types actuels :

| Type | Stockage | Saisie | Premiers usages |
|---|---|---|---|
| `time` | minutes après minuit (inchangé) | champ heure HH:MM | récréations du matin et de l'après-midi |
| `number` avec `min`, `max`, `unit` | entier | nombre borné, unité dans le champ (`unitLabel`, déjà générique dans `GenericForm`) | durée d'un créneau (min), lignes d'import, jetons par jour |
| `json` | texte JSON | résumé lisible en lecture seule (`JsonSummaryField.vue` existe déjà) | horaires affichés par séquence |

`help=N_("…")` s'ajoute à la déclaration et s'affiche en infobulle, comme l'aide d'un champ.

### D. Le réglage visible là où il sert

Chaque module peut **montrer** ses paramètres dans ses propres écrans, sans les dupliquer : un nœud
de fiche ou d'assistant qui désigne un paramètre par sa clé (ex. les deux heures de récréation dans
l'assistant « Grille horaire », l'équilibrage dans Demi-pension, le nommage dans Groupes) lit et
écrit la même ligne. La page globale reste l'index complet. À faire seulement là où un écran pose
déjà la question ; la durée du créneau, par exemple, ne doit **pas** devenir modifiable hors de
l'assistant qui recalcule la grille (aujourd'hui `read_only` n'empêche que la liste).

### E. Une page de réglages en formulaire (recommandée à terme)

Remplacer la liste par un **formulaire unique**, généré à partir des déclarations :

- une ressource virtuelle `system_settings_form` (`TransientModel`, un seul enregistrement) dont
  chaque paramètre déclaré est un champ — libellé, aide, type, options, obligatoire, lecture
  seule, secret, unité, tout vient de `declare_setting` ;
- disposition générée : une rubrique (A) = un groupe titré (`group`, `col: 1`), dans l'ordre des
  déclarations ; un sommaire des rubriques à gauche (ancre vers chaque groupe) dès qu'il y en a
  plus de quatre ;
- un seul bouton « Enregistrer » : l'écriture ne touche que les paramètres modifiés, chacun passant
  par `SystemSetting.update` (contrôles des modules compris), dans une transaction — un contrôle qui
  échoue annule tout et l'erreur est rattachée au champ en cause ;
- les secrets se saisissent comme aujourd'hui (champ masqué, valeur jamais renvoyée) ;
- la liste actuelle reste accessible aux administrateurs techniques (menu Administration), pour le
  support.

C'est le modèle d'Odoo, et le plus lisible pour un chef d'établissement : une page qu'on lit de
haut en bas, sans notion de ligne. Il demande un mécanisme nouveau (formulaire sur un
enregistrement virtuel dont les champs sont calculés), là où A à D ne font qu'étendre l'existant.

### F. Qui règle quoi (complément)

Distinguer dans la déclaration les réglages **de l'établissement** (année scolaire, nommage,
demi-pension) de ceux **de l'instance ou de l'administrateur** (assistant IA, limite d'import, nom
de la base) : `declare_setting(..., scope="admin")`. Les seconds ne s'affichent qu'au groupe
d'administration, ce que le moteur de droits ne sait pas faire aujourd'hui ligne par ligne sur
`system_settings`.

## 4. Schéma de la page visée (E)

Version dessinée : [p4-page-reglages.png](parametres_systeme/p4-page-reglages.png).

```
Paramètres › Réglages                                              [ Enregistrer ]
┌──────────────────────┬──────────────────────────────────────────────────────────┐
│ Année scolaire       │ Année scolaire                                           │
│ Grille horaire       │   Millésime de septembre        [ 2026      ]  ⓘ         │
│ Nommage              │                                                          │
│ Demi-pension, sites  │ Grille horaire                                           │
│ Assistant IA         │   Durée minimale d'un créneau   [ 30 ] min   (assistant) │
│ Import et export     │   Premier jour de la semaine    [ Lundi      ▾]          │
│                      │   Récréation du matin           [ 10:00 ]  • modifié     │
│                      │   Récréation de l'après-midi    [ 15:30 ]                │
│                      │   Horaires affichés             8 h 00 – 9 h 00, …       │
│                      │                                                          │
│                      │ Nommage des groupes                                      │
│                      │   ☑ Intégrer la première lettre du code classe           │
│                      │   ☑ Intégrer le code matière                             │
│                      │   Séparateur                    [ G ]                    │
│                      │   Numérotation                  [ Numérique ▾]           │
└──────────────────────┴──────────────────────────────────────────────────────────┘
```

## 5. Ce qui est générique, ce qui est propre aux paramètres

Tout part d'une contrainte : **une liste générique a un type par colonne, pas par ligne**. Dans la
liste, la colonne « Valeur » porte une heure sur une ligne, une case à cocher sur la suivante, un
secret plus bas : d'où le widget propre `SystemSettingValueField`, qui choisit la saisie ligne par
ligne (`widgetParams.valueTypes`, `secretKeys`). Dans un formulaire, chaque réglage devient son
propre champ, avec son propre type : les widgets génériques suffisent.

### Liste améliorée (A + B + C)

| Élément | Nature | Mécanisme |
|---|---|---|
| Regroupement par rubrique | générique, existant | `listConfig.groupBy` sur un champ exposé `section` |
| Clé figée, ni ajout ni suppression | générique, existant | colonne `readOnly`, `disableAdd`, `disableDelete` |
| Lecture seule et obligatoire par ligne | générique, existant | `readOnlyExpr`, `requiredExpr` (déjà en place) |
| Colonne « Par défaut » | générique, existant | champ exposé, affiché en texte ; le serveur le met en forme (« Oui », « 30 min ») |
| « Revenir à la valeur par défaut » | mécanisme générique, code propre | action sur la sélection (`__actions__`), écrite dans `SystemSetting` |
| Ordre des déclarations, lignes manquantes | propre au socle, serveur | lecture triée de `SystemSetting`, création à la mise à niveau |
| Saisie heure, nombre avec unité, JSON, secret, liste, case | **widget propre** | `SystemSettingValueField` grossit ; il peut réutiliser `ClockTimeField` et `JsonSummaryField`, mais le choix ligne par ligne reste propre |
| Repère « modifié » | **widget propre** | comparaison de la valeur à la valeur par défaut de la ligne |
| Lien « Modifier dans l'assistant » | **widget propre** | dans la cellule |
| Aide ⓘ propre à chaque ligne | à trancher | la liste ne connaît qu'une aide par colonne : petite option générique nouvelle (aide lue dans un champ de la ligne), ou affichage dans le widget propre |

Bilan : tout ce qui entoure la cellule « Valeur » est générique ; la cellule elle-même reste un
widget propre aux paramètres, qui refait en petit le travail d'un formulaire.

### Page de réglages (E)

| Élément | Nature | Mécanisme |
|---|---|---|
| Un champ par réglage : case, liste, nombre avec unité, heure, résumé JSON, aide, obligatoire, lecture seule | générique, existant | widgets standard de `GenericForm` (`unitLabel`, `clock_time`, `JsonSummaryField`…) |
| Rubriques | générique, existant | groupes de formulaire (`group`) |
| Enregistrer / annuler, garde des modifications | générique, existant | en-tête de fiche, `useUnsavedChanges` |
| Sommaire des rubriques (ancres, nombre de modifications) | **générique, nouveau** | option de `GenericForm`, utile aux longues fiches (enseignant, élève) |
| Champ secret (masque, œil, « Effacer ») | **générique, nouveau** | sorti de `SystemSettingValueField`, réutilisable pour toute clé d'accès |
| Badge « Modifié » par champ | **générique, nouveau** | n'existe qu'en modification groupée ; à étendre à une fiche ordinaire |
| Lien vers l'assistant | générique, à trancher | dans l'aide, ou petite option « lien d'action » à côté d'un champ |
| Ressource virtuelle à un enregistrement, champs issus des déclarations | propre au socle, serveur | son schéma varie selon les modules actifs de chaque base — partie délicate ; précédent : `activation.py` ajuste déjà le schéma de `system_settings` |
| Écriture groupée dans une transaction | propre au socle, serveur | un `SystemSetting.update` par réglage modifié, contrôles des modules compris |

Bilan : **aucun widget propre**. `SystemSettingValueField` disparaît, sauf si la liste brute reste
pour l'administrateur ; les pièces nouvelles de l'interface sont génériques et serviront ailleurs.

### Conséquence pour le choix

La liste améliorée coûte moins, mais fait grossir un widget à usage unique et demande une option de
plus pour l'aide par ligne. La page de réglages coûte un mécanisme serveur nouveau ; en échange, le
widget propre disparaît et l'interface ne gagne que des pièces génériques.

## 6. Recommandation et lots

Livrer **A + B + C** d'abord, sur l'écran actuel : c'est l'essentiel du gain (rubriques, clés
figées, valeurs par défaut, saisie lisible) pour un coût contenu, presque sans mécanisme nouveau —
seule l'aide par ligne en demande un, petit (§ 5) — mais au prix d'un widget propre plus gros. Puis
décider de **E** une fois les déclarations enrichies — elles sont exactement ce dont le formulaire a
besoin, donc rien n'est perdu, et `SystemSettingValueField` disparaît alors. D et F au cas par cas.

| Lot | Contenu | Touche |
|---|---|---|
| 1 | `section`, `help`, libellés raccourcis, ordre des déclarations, regroupement de la liste | `system_setting.py`, déclarations des modules, `ui.json`, `GenericList` (aide lue dans la ligne) |
| 2 | `default`, création des lignes manquantes à la mise à niveau, suppression des créations à la main, clé figée, « Revenir à la valeur par défaut », repère « modifié » | `system_setting.py`, `upgrade.py`, `hooks.py`, migrations, `init_demo.py` |
| 3 | types `time`, `number` borné avec unité, `json` | `system_setting.py`, `SystemSettingValueField.vue` |
| 4 | (si décidé) page de réglages en formulaire | socle (ressource virtuelle), `GenericForm` (sommaire de rubriques, badge « Modifié »), widget générique de champ secret |

Chaque lot met à jour `architecture.md` § 28.I, le guide de l'administrateur et les tests du socle
(`backend/tests`, déclarations et contrôles) ; le lot 2 demande une migration du socle pour les
bases existantes (lignes manquantes créées, rien de supprimé).

## 7. Questions ouvertes

1. **E ou pas** : formulaire unique (plus lisible, mécanisme nouveau) ou liste améliorée (A à C
   seulement, suffisante pour une vingtaine de paramètres) ?
2. **Valeur modifiée par un assistant** (durée du créneau, premier jour) : l'afficher en lecture
   seule avec un lien vers l'assistant, ou la retirer de la page ?
3. **Réglages d'administration (F)** : les séparer dès maintenant, ou attendre qu'un établissement
   non administrateur ait accès à l'écran ?
4. **Nom du menu** : « Config globale » devient-il « Réglages » ?
