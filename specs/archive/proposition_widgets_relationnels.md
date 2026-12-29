# Widgets des champs relationnels : un seul mécanisme, comme Odoo — proposition

*Statut : **terminée le 28 décembre 2026, archivée** (lots 1 à 5 livrés ; lot 6, options
d'Odoo du § 3.7, livré le même jour sauf `statusbar`, mode `kanban` et `<control>`, restés dans
`roadmap.md`, § 10). Conclusions durables : `architecture.md` § 31.E,
« Choix du widget d'un champ relationnel ». Proposition du 28 décembre 2026. Elle porte sur les widgets des champs
many2one, many2many et one2many des fiches (`GenericForm.vue`, `FormLayoutGrid`) et des cellules de
liste (`GenericListRow.vue`). Les maquettes sont dans [widgets_relationnels/](widgets_relationnels/) :
`maquettes.html`, les images `w1` à `w4`, et on les recapture avec
`node specs/archive/widgets_relationnels/capture.mjs`. Les « avant » sont des **captures de l'écran réel**
(images `reel-*`, base de démonstration). Les « après » sont dessinés. Le texte prime sur le
dessin.*

*Mise à jour du 28 décembre — **décidé** : le défaut du one2many sera la liste, comme Odoo
(option A du § 3.4). **Livré** :*

- *l'option `widgetParams.display` est supprimée, pour le many2many comme pour le one2many ;*
- *la liste intégrée du one2many devient le widget nommé **`one2many`** (`widget: "one2many"`,
  `widgets/registry.ts`, fiche seulement), qui pose la prop `embedded` d'`OwnedRelationField` ;*
- *aucun écran ne s'en servait : rien ne change à l'écran.*

*Livré ensuite, le même jour :*

- *le **défaut** d'une relation possédée dans une fiche est la liste intégrée (lot 4) ; le widget
  **`one2many_tags`** garde les étiquettes, posé sur les cinq petites relations de l'onglet Horaires
  d'un enseignant (§ 3.5) ;*
- *les **9 tables de liaison** n'ont plus de `widget` (lot 3, partie) : elles prennent le défaut.
  Colonnes masquées au départ par `"optional": "hide"` (responsables : quatre colonnes affichées
  sur huit) ; colonne **Rang** des vœux de spécialité affichée et modifiable (§ 3.6, défaut
  corrigé), sans poignée pour l'instant ;*
- *la liste intégrée n'a plus « Regrouper par » ni « Filtrer » (`showFilterWidget`, option
  générique de `GenericList`).*

*Changement de comportement : ces tables s'enregistrent avec la fiche (bouton Enregistrer), comme
toute relation possédée ; l'ancien widget écrivait chaque ligne aussitôt.*

*Livré aussi : le **mode association** de `many2many_ordered_list` est retiré (le widget ne
garde que le many2many en liste : consultation, ajout, retrait, poignées) ; les **doublons** sont
refusés par le serveur (responsables, vœux et services d'un MEF l'étaient déjà ;
`MefDivision._check_unique_mef_division` ajouté pour les MEF d'une classe) ; les **élèves d'une
classe** sont en lecture seule dans la fiche classe (`readOnly: true` dans `base_school/ui.json`),
on les gère depuis leur propre fiche.*

*Livré pour finir (même jour) :*

- *lot 1 — **registre typé** : chaque widget déclare les natures qu'il accepte (`types`) ;
  `resolveWidget` applique la règle unique (widget déclaré s'il convient, sinon défaut de la
  nature, avertissement en console sinon) ; `many2one` et `many2many_tags` sont des widgets du
  registre ; `FormLayoutGrid` et `GenericListRow` n'ont plus de branche relationnelle (restent
  les listes de valeurs fixes, sans ressource) ;*
- *lot 2 — **une syntaxe de colonnes**, `widgetParams.columns` (`utils/relationColumns.ts`),
  pour la liste intégrée et les fenêtres de `one2many_tags` et `relation_browser` ; les 8
  configurations en `listConfig.columns` des fiches enseignant sont converties ; un module insère
  une colonne par un chemin sur `…widgetParams.columns` (`core/modules/ui.py`). Le tableau en
  lecture d'`OwnedRelationField` (`columns` sans `embedded`) est retiré : la liste intégrée en
  lecture seule le remplace ;*
- *lot 3 — `many2many_ordered_list` devient **`many2many`** (7 tableaux) ; les 2 qui étaient des
  one2many (salles requises d'une salle, cours d'une matière) passent en `one2many` lecture seule ;*
- ***poignée** (§ 3.6) : colonne `widget: "handle"`, composable `useRowReorder.ts` partagé ; rang
  des vœux de spécialité (one2many) ; cours d'une contrainte (many2many), visible pour « Imposer un
  ordre » seulement (`invisibleExpr`) ;*
- *lot 5 — `architecture.md` § 31.E à jour, document archivé.*

*Écart avec le § 3.2 : les listes des **panneaux** (`listConfig.columns` d'un écran) gardent leur
syntaxe objet ; seule celle des widgets relationnels est unifiée.*

## 1. Le constat

Point de départ : l'onglet « Responsables » de la fiche élève, une mini-table de huit colonnes aux
en-têtes sur trois lignes ([w2](widgets_relationnels/w2-responsables.png)). Ce n'est pas le widget
par défaut : `Student.parent_links` déclare `many2many_ordered_list` en mode « association ».

En dressant la liste de tous les widgets relationnels, on trouve **neuf rendus** (catalogue du
28 décembre), choisis par **sept mécanismes** différents :

| # | Mécanisme | Exemple | Où c'est codé |
|---|---|---|---|
| 1 | Le type du champ | un many2one donne `SearchableSelect` | chaîne de `if` de `FormLayoutGrid`, recopiée dans `GenericListRow` |
| 2 | La clé `widget`, dans le modèle (`info`) **ou** dans `ui.json` | `relation_browser` | `widgets/registry.ts` |
| 3 | Une détection de structure : `resource` + `parentField` | tout one2many possédé devient `OwnedRelationField` | une branche à part, ni nommée ni dans le registre |
| 4 | L'option `widgetParams.display`, qui **change de composant** | many2many `list` → `Many2ManyOrderedList` ; one2many `list` → `ListPreviewField` | deux branches à part |
| 5 | La présence de `widgetParams.columns`, qui change de rendu sans rien dire | `OwnedRelationField` passe des étiquettes au tableau en lecture | dans le widget |
| 6 | La présence de `widgetParams.pickResource`, qui change de nature | `many2many_ordered_list` devient un one2many sur une table de liaison | dans le widget |
| 7 | `contexts` (fiche / liste), et `liveSync` en cellule | `many2many_ordered_list` interdit en liste, repli silencieux sur le type | registre et `GenericListRow` |

Conséquences :

- **le nom ne dit pas ce qu'on obtient.** `many2many_ordered_list` sert à trois choses : un tableau
  en lecture seule (8 écrans, dont des one2many comme les salles requises), un many2many ordonné
  (1 écran, les cours d'une contrainte), et un one2many éditable sur une table de liaison
  (9 champs : responsables, parties de classe, vœux de spécialité, projets d'accompagnement et
  emploi du temps aménagé de l'élève ; accompagnants et emploi du temps aménagé d'un projet
  d'accompagnement ; services d'un MEF ; MEF d'une classe) ;
- **trois façons de décrire des colonnes** : `widgetParams.columns` (`Many2ManyOrderedList`,
  `OwnedRelationField` en tableau), `widgetParams.listConfig.columns.<clé>.visibleByDefault` (popin
  d'`OwnedRelationField`, `relation_browser`), et celles de `list_preview` ;
- **deux variantes jamais employées** : `display: "list"` du many2many et du one2many, décidées le
  23 décembre (audit, § 3.3 et § 3.4), sans écran pour s'en servir ;
- le choix d'un rendu ne se trouve pas au même endroit selon le cas : registre, branche du
  formulaire, ou intérieur du widget.

![Les sept mécanismes d'aujourd'hui, puis la règle unique proposée et ses six widgets nommés](widgets_relationnels/w1-mecanismes.png)

## 2. Comment fait Odoo

Documentation Odoo 17 (référence JavaScript, « Fields » ; architecture des vues, élément `field`) :

- **un seul attribut, `widget`**, posé dans la vue : `<field name="tag_ids" widget="many2many_tags"/>`.
  Sans lui, le widget par défaut du type ;
- **un seul sac d'options, `options`**, propre au widget : `options="{'no_create': True}"` ;
- **un seul registre**, `registry.category("fields")`. Chaque widget y déclare les types qu'il
  accepte (`supportedTypes`). Une variante propre à un type de vue s'y enregistre sous le même nom,
  préfixé (`list.…`, `kanban.…`) : c'est le même widget, rendu autrement, pas un autre widget ;
- **un one2many et un many2many s'affichent par défaut en liste intégrée.** Les colonnes sont une
  **sous-vue écrite dans le champ** (`<tree editable="bottom"><field …/></tree>`), avec les mêmes
  attributs qu'une liste ordinaire : `optional="show|hide"` pour le choix des colonnes, `widget`
  sur chaque colonne ;
- **les étiquettes sont un widget comme un autre** (`many2many_tags`), pas une option d'affichage ;
- **l'ordre** se règle par un widget de colonne, `handle`, posé sur le champ de tri (« un seul par
  liste ») ;
- **une table de liaison avec des colonnes en plus** (élève ↔ responsable + lien de parenté) n'a
  rien de spécial : c'est un one2many vers le modèle de liaison, dont une colonne est un many2one
  (le responsable). Aucun « mode association ».

Ce qu'Odoo n'a pas : une détection de structure qui choisit le widget, une option qui change de
composant, une présence de paramètre qui change de nature.

## 3. La proposition

**Une seule règle** : le widget est le défaut du type, sauf `widget` explicite ; `widgetParams`
ne porte que des options **du widget choisi**, jamais un autre choix de rendu.

### 3.1 Les widgets, tous nommés et rangés par type

| Widget | Types | Rendu | Remplace |
|---|---|---|---|
| `many2one` | many2one | liste déroulante avec recherche (`SearchableSelect`) | inchangé |
| `many2many_tags` | many2many | étiquettes (`SearchableMultiSelect`) | inchangé ; le nom existe enfin |
| `many2many` | many2many | liste intégrée : colonnes, ajout par recherche, poignée si la relation est ordonnée | `many2many_ordered_list` sans `pickResource` ; `display: "list"` du many2many |
| `one2many` | one2many | liste générique intégrée, éditable en ligne, « Ajouter une ligne… » | `OwnedRelationField` `display: "list"` ; `many2many_ordered_list` avec `pickResource` ; le tableau en lecture (`columns`) |
| `one2many_tags` | one2many | étiquettes + crayon qui ouvre la liste en fenêtre | `OwnedRelationField` par défaut |
| `relation_browser` | one2many, many2many | bouton « 12 éléments » + fenêtre | inchangé |
| `list_preview` | lignes en mémoire (assistants) | aperçu de liste | inchangé ; ce n'est pas une relation |

**Réponse à la question « peut-on supprimer les deux variantes inutilisées ? »**

- *many2many `display: "list"`* : **oui, l'option disparaît.** Son rendu n'est pas perdu : c'est
  celui du widget `many2many`, qui récupère les colonnes et la poignée de `many2many_ordered_list`.
  Une liste d'une seule colonne « Élément », comme celle qu'elle affiche aujourd'hui, n'a pas d'usage.
- *one2many `display: "list"`* : **l'option disparaît, mais pas le rendu.** C'est le one2many
  d'Odoo, et le bon remplaçant de la mini-table des responsables. Il devient le widget `one2many`.

![Onglet Responsables, avant/après : la mini-table de huit colonnes, puis une liste intégrée de quatre colonnes avec choix des colonnes et many2one en cellule](widgets_relationnels/w2-responsables.png)

![Many2many, avant/après : étiquettes et liste à une colonne, puis étiquettes inchangées et liste avec colonnes et poignée](widgets_relationnels/w4-many2many.png)

### 3.2 Les colonnes, une seule syntaxe

Pour `many2many`, `one2many`, la fenêtre de `one2many_tags` et celle de `relation_browser` :

```json
"widgetParams": {
  "columns": [
    {"key": "parent_id"},
    {"key": "relative_link_id"},
    {"key": "legal_guardian_id"},
    {"key": "is_contact"},
    {"key": "responsibility_level", "optional": "hide"},
    {"key": "pays_school_fees", "optional": "hide"}
  ]
}
```

- `key` seul : libellé, type et widget de cellule viennent du modèle cible, comme dans toute liste ;
- `optional: "hide"` : colonne proposée dans le choix des colonnes, masquée au départ
  (`optional: "show"` : affichée, retirable) ; sans `optional`, toujours affichée ;
- `widget` sur une colonne, comme dans une liste (`handle` pour l'ordre) ;
- `readOnly` du champ dans la fiche : la même liste, sans ajout, ni édition, ni suppression.

`listConfig.columns.<clé>.visibleByDefault` et le `label` recopié dans chaque colonne disparaissent.

### 3.3 Le registre

Chaque entrée déclare ses `types`, et éventuellement un rendu de cellule de liste, comme le
préfixe `list.` d'Odoo :

```ts
one2many:      { types: ['one2many'], form: One2ManyField, list: One2ManyTagsCell },
one2many_tags: { types: ['one2many'], form: OwnedRelationField, list: OwnedRelationField },
```

- le défaut d'un type est **une entrée du registre** (`many2one`, `many2many_tags`, `one2many`…),
  plus une branche à part : `FormLayoutGrid` et `GenericListRow` font le même appel ;
- un widget demandé sur un type qu'il n'accepte pas, ou sans rendu de cellule : le défaut du type,
  avec un avertissement dans la console (aujourd'hui : repli silencieux) ;
- `widget` reste déclarable dans le modèle (défaut pour toutes les vues) ou dans `ui.json` (cette
  vue) ; la vue l'emporte, comme aujourd'hui.

### 3.4 Le défaut du one2many — décidé le 28 décembre : option A

| Option | Effet | Écrans touchés |
|---|---|---|
| **A. `one2many` (liste), comme Odoo** — recommandée | toute relation possédée s'affiche en liste dans la fiche ; les fiches qui empilent de petites relations (volumes horaires d'un enseignant) déclarent `one2many_tags` | 34 one2many possédés n'ont pas de `widget` aujourd'hui (tous ne sont pas dans une fiche) : à passer en revue un par un |
| B. `one2many_tags`, comme aujourd'hui | aucun écran ne change de lui-même ; la liste se demande par `widget: "one2many"` | les 9 tables de liaison et les 8 tableaux en lecture, à migrer de toute façon |

Avec A, « Préférences par niveau » ([w3](widgets_relationnels/w3-one2many.png)) se lit enfin :
sept lignes « Niveau / Priorité / Classes max » au lieu de sept étiquettes « Prof Teacher_1 — 6EME ».

![Onglet Horaires d'un enseignant, avant/après : tout en étiquettes, puis étiquettes pour les petites relations et liste pour les préférences par niveau](widgets_relationnels/w3-one2many.png)

### 3.5 Revue des one2many sans `widget` (préparation du lot 4)

Relations possédées sans `widget` déclaré dans leur modèle, d'après le schéma de la base de
démonstration (34). Celles qu'une mise en page `ui.json` affiche dans une fiche :

| Fiche | Champ | Aujourd'hui | Proposé |
|---|---|---|---|
| Enseignant, Horaires | Préférences par niveau (`grade_preference_line_ids`) | étiquettes | `one2many` : niveau, priorité, classes max |
| Enseignant, Horaires | Volumes par discipline (`discipline_line_ids`) | étiquettes | `one2many` : la relation principale du groupe, obligatoire |
| Enseignant, Horaires | ARA, ARE, missions particulières, missions Pacte, service dans un autre établissement | étiquettes | `one2many_tags` : six petites relations empilées, presque toujours vides |
| Cours, Ressources | Salles requises (`classroom_requirement_ids`) | étiquettes | `one2many` : salle, nombre de salles |
| Classe, Élèves | Partitions, Élèves (`partition_ids`, `student_ids`) | tableau en lecture | `one2many` (en lecture seule pour les élèves : on les gère depuis leur fiche) |
| Matière | Services MEF (`mef_service_ids`) | tableau en lecture | `one2many` |

Les autres (cours enfants, pondérations par intervenant, partitions d'une classe vues d'ailleurs,
salles d'un site, droits d'un groupe, fournisseurs d'identité…) ne sont dans aucune mise en page :
ils n'apparaissent que dans une fiche sans mise en page déclarée. Le nouveau défaut s'y appliquera ;
on vérifiera chaque écran à la migration. À part, et à migrer de toute façon (lot 3) : les 9 tables
de liaison et les 8 tableaux en lecture qui passent aujourd'hui par `many2many_ordered_list`.

### 3.6 Quels champs ont un ordre ? (relevé du 28 décembre)

Chez Odoo, l'ordre manuel est une colonne de la liste (`widget: "handle"` sur le champ de tri) :
un widget ordonné n'a de sens que si **la position de la ligne est elle-même une donnée**. Relevé
sur les 9 tables de liaison et le many2many ordonné :

| Champ | Colonne | L'ordre est… | Widget proposé |
|---|---|---|---|
| Vœux de spécialité et options de l'élève (`specialty_choices`) | `rank` | **une donnée** : rang de préférence, `NUM_OPTION` de SIECLE à l'import, lu par « Générer les groupes de spécialité » (`specialty_group_generation.py`, tri par rang) | `one2many`, colonne `rank` en `handle` |
| Cours concernés d'une contrainte entre cours (`courses`, many2many) | `sequence_order` (`ordered_by`) | **une donnée** pour « Imposer un ordre » (`ORDER`) : le solveur lit la position de chaque cours ; sans effet pour les autres types | `many2many`, colonne `sequence_order` en `handle` ; poignée visible pour `ORDER` seulement |
| Parties de classe, projets d'accompagnement, emploi du temps aménagé (élève et projet), accompagnants d'un projet | dates de début | **chronologique** : déjà trié par date dans le modèle (`order_by`) | `one2many`, sans poignée : réordonner à la main ne changerait pas les dates |
| Responsables de l'élève | — | **sans objet** : le « responsable 1 / 2 » de SIECLE est porté par la responsabilité légale, pas par la position | `one2many`, sans poignée |
| MEF d'une classe, services d'un MEF | — | **sans objet** | `one2many`, sans poignée |

**Défaut relevé : le rang des vœux n'est pas modifiable aujourd'hui.** Le widget actuel
(`many2many_ordered_list` en mode association) n'affiche que la colonne Matière, sans
`orderColumn` : on ne voit pas le rang, on ne peut pas le changer, et un vœu ajouté dans la fiche
prend le rang 1 (défaut du modèle), comme les autres. Seul l'import SIECLE le renseigne. À corriger
avec la migration de ce champ (lot 3), par la poignée sur `rank` : la position de la ligne écrit
1, 2, 3…

### 3.7 Options d'Odoo qui nous manquent (relevé du 28 décembre)

Relevé des options des widgets relationnels d'Odoo, comparées aux nôtres. Sources : documentation
Odoo 17 (référence JavaScript, « Fields » ; architecture des vues) pour le many2one et le
many2many ; pour les listes intégrées (`default_order`, `decoration-*`, `edit`, mode `kanban`,
`<control>`), la connaissance d'Odoo, la page lue n'en donnant qu'un résumé.

**Déjà couvert** : `no_create`, `no_quick_create`, `no_create_edit`, `no_open` (`noCreate`,
`noQuickCreate`, `noCreateEdit`, `noOpen`) ; `can_create` / `can_write` (droits appliqués
d'office, `GET /api/ui/access`) ; `create_name_field` (champ de création rapide détecté,
`quickCreateFieldOf`) ; `color_field` (couleur de l'enregistrement, sans choix du champ) ;
`optional` (choix des colonnes) ; `sum` (`showColumnTotals`) ; `create="0"` / `delete="0"`
(`disableAdd`, `disableDelete`) ; `editable` (`editableInline`) ; `readonly` / `required` d'une
colonne par expression (`readOnlyExpr`, `requiredExpr` du schéma) ; `link` / `unlink` d'un
many2many (ajout et retrait de `many2many_ordered_list`).

**Manquant**, du plus utile au moins utile pour Skolastix :

| # | Option d'Odoo | Effet | Chez nous aujourd'hui | Exemple dans Skolastix |
|---|---|---|---|---|
| 1 | `domain` d'un champ relationnel | limite les choix, de façon fixe ou selon les valeurs de la fiche (`[('student_id', '=', parent.id)]`) | `dynamicOptionsFilter`, un seul champ source, par paramètre de requête ; rien pour une colonne de liste intégrée | « Emploi du temps aménagé » : la colonne Dispositif charge, d'après le code, les projets d'accompagnement de tous les élèves, pas ceux de l'élève |
| 2 | `context` avec `default_…` | préremplit l'enregistrement créé par « Créer et modifier… » ou une ligne ajoutée | seul le nom saisi est repris | un responsable créé depuis la fiche d'un élève prend l'établissement de l'élève |
| 3 | colonne `widget="handle"` | réordonne les lignes d'une liste, la position écrit le champ de tri | poignées seulement dans `many2many_ordered_list` (`orderColumn`) | rang des vœux de spécialité ; contrainte « Imposer un ordre » (§ 3.6) |
| 4 | `default_order` | ordre de tri d'une liste intégrée | ordre du modèle (`order_by` de la relation) seulement | responsables : les représentants légaux d'abord |
| 5 | `decoration-*` | couleur ou style de ligne selon une expression | `highlightField` / `highlightValues`, propre à `OwnedRelationField` | aménagement terminé grisé ; cours non placé en avant |
| 6 | `many2many_checkboxes` | un many2many à petit ensemble fixe, en cases à cocher | étiquettes ou liste | périodes d'un cours |
| 7 | `create_text` | libellé du bouton d'ajout | toujours « Ajouter une ligne… » | « Ajouter un responsable » |
| 8 | `create` / `edit` / `delete` par expression | ajout, modification, suppression permis selon l'enregistrement | `disableAdd` / `disableDelete` : oui ou non pour toute la liste | ne pas supprimer un aménagement déjà commencé |
| 9 | `avg` | moyenne en pied de colonne | somme seulement | effectif moyen par MEF |
| 10 | `many2one_avatar` | photo à côté du nom | — | élèves, enseignants (photos déjà enregistrées) |
| 11 | `statusbar` | many2one (ou liste de choix) en barre d'étapes, cliquable | — | étapes de la pré-rentrée, état d'un aménagement |
| 12 | `mode="kanban"` d'un x2many | lignes en cartes | — | responsables en cartes de contact |
| 13 | `<control>` (plusieurs boutons d'ajout) | « Ajouter une section », « Ajouter une note »… | — | pas de besoin identifié |
| 14 | `radio` sur un many2one | toutes les valeurs visibles en boutons radio | widget `radio` pour les listes de choix ; il lit `field.options`, donc probablement déjà utilisable sur un many2one, non vérifié | — |

Les n° 1 à 3 relèvent du même chantier que ce document (le n° 3 est déjà au découpage) ; les
autres sont des évolutions indépendantes, à prendre au besoin.

## 4. Ce qui change, ce qui ne change pas

- **Aucun changement de données ni d'API.** Le format écrit par `OwnedRelationField` (les
  « commandes » à la Odoo, `CRUDMixin._apply_owned_collection_commands`) reste celui du widget
  `one2many` : c'est déjà ce que fait l'affichage `list` d'aujourd'hui.
- **Les tables de liaison** (responsables, etc.) passent du mode association de
  `Many2ManyOrderedList` au widget `one2many` : la colonne `parent_id` devient un many2one éditable
  en cellule, avec recherche et « Créer et modifier… ». À vérifier en premier : l'édition en ligne
  d'un many2one dans une liste intégrée en brouillon (`ListPreviewField`).
- **La barre « Regrouper par / Filtrer »** de la liste générique n'a pas sa place dans une liste
  intégrée : masquée, avec une pagination à 40 lignes (la limite d'une sous-liste chez Odoo).
- **L'ordre des lignes** : voir le § 3.6 ; la poignée garde son usage au clavier (audit § 3.3),
  devenue une colonne `widget: "handle"`.
- **Sans changement** : `many2one`, les étiquettes du many2many, `relation_browser`,
  `list_preview`, l'autocomplétion commune et ses options (`noCreate`, `noOpen`…).

## 5. Découpage possible

1. Registre typé et défauts du type dans le registre (`FormLayoutGrid` et `GenericListRow`
   n'ont plus de branche relationnelle) ; noms `many2many_tags`, `one2many_tags`, `one2many`,
   `many2many` ; avertissement en console.
2. Syntaxe unique des colonnes (§ 3.2), avec `optional`.
3. Migration des 9 tables de liaison et des 8 tableaux en lecture vers `one2many` / `many2many` ;
   suppression du mode association et des options `display`.
4. Défaut du one2many = `one2many` (décidé, § 3.4), avec la revue du § 3.5.
5. Documentation : `architecture.md` § 31.E, puis ce document en `archive/`.
6. Options manquantes du § 3.7 : d'abord `domain` (avec les valeurs de la fiche), `context`
   (`default_…`) et la colonne `handle` ; les autres au besoin.
