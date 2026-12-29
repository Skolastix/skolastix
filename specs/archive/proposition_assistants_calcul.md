# Assistants de calcul (placement, salles, optimisation) : replier les paramètres avancés — proposition et challenge

*Statut : **proposition du 28 décembre 2026, décidée et livrée le même jour** (voir les mises à
jour ci-dessous ; archivée le 29 décembre, restes dans `roadmap.md`). Elle porte sur les trois assistants du
module `timetable_solver` : « Placement automatique » (`wizards/course_placement.py`), « Attribuer
les salles » (`wizards/classroom_assignment.py`) et « Optimiser l'emploi du temps »
(`wizards/optimize_timetable.py`). Les maquettes sont dans [assistants_calcul/](assistants_calcul/) :
`maquettes.html`, les images `a1` à `a4`, et on les recapture avec
`node specs/archive/assistants_calcul/capture.mjs`. Les « avant » sont des **captures de l'écran réel**
(images `reel-*`, base de démonstration, 1280 × 800). Les « après » sont dessinés à la même échelle.
Le texte prime sur le dessin.*

*Mise à jour du 28 décembre — **décidé et livré** (choix « pli + 3 petites options ») :*

- *le groupe repliable générique (§ 3), avec résumé, réouverture sur erreur (champ obligatoire
  vide et événement `invalid` du navigateur) et pas de ligne vide ;*
- *les trois options génériques du § 4 bis : case avant son libellé avec aide en clair
  (`labelInline`), encart stylé (`form-callout`, `is-warning`), unité dans le champ avec conversion
  (`unitLabel`, `unitFactor`) — l'optimisation se règle en minutes, valeurs toujours stockées en
  secondes ;*
- *les retouches communes, très petites : fenêtre étroite (`dialogWidth`) et plus de sous-titre
  d'étape répété ;*
- *l'encart serveur fusionné (`timetable_solver/models/solver_context.py`), qui remplace
  `half_board_mode_summary_html` et `sites_summary_html`.*

*Livré aussi : une icône par ligne de l'encart (`data-icon`, § 4 bis), et le lien « Voir les cours »
ouvre la liste filtrée sur les cours sans site connu (il ouvrait toute la liste) — ce qui a demandé
de corriger la perte d'un filtre d'URL au premier chargement d'une liste (architecture.md, URLs
profondes).*

*Livré aussi, après relecture : les boutons radio d'« Attribuer les salles » (§ 4.4, en version
simple, sans texte d'explication par option), par un widget générique `radio` ; la liste ne se
monte plus deux fois à son premier chargement.*

*Non faits : l'erreur serveur rattachée au champ (la
contrainte « arrêt ≤ durée maximale » reste signalée en bandeau), la seconde phrase d'introduction
du placement complet (maquette 3). Détail technique : `architecture.md`, « Groupe repliable, unité
d'un nombre, case en ligne, encart ». Captures de l'écran livré : `assistants_calcul/livraison-*.jpg`.*

![Optimiser, livré](assistants_calcul/livraison-1-optimiser.jpg)

**La demande** : dans ces assistants, masquer par défaut les paramètres de calcul derrière une ligne
« Paramètres avancés » avec un chevron, repliée à l'ouverture.

## 0. Synthèse

| Assistant | Ce qu'il montre aujourd'hui | Ce que je propose | Effort |
|---|---|---|---|
| Optimiser l'emploi du temps | 2 durées en secondes (3600, 900), 1 case « Remettre les salles… », un bloc d'information de 8 lignes | **Les 2 durées repliées**, avec un résumé sur la ligne (« jusqu'à 1 h, arrêt après 15 min sans amélioration »), en minutes une fois dépliées. La case reste visible | S |
| Placement d'une sélection | 1 durée (30 s), 1 case « Déplacer d'autres cours… », le bloc d'information | **La durée repliée** (« arrêt après 30 s sans amélioration »). La case reste visible | S (même mécanisme) |
| Placement complet (menu) | Aucun paramètre, le bloc d'information | **Rien à replier**. Pas de ligne « Paramètres avancés » vide | — |
| Attribuer les salles | 1 liste déroulante, le seul choix de l'assistant | **Rien à replier**. Variante : deux boutons radio expliqués à la place de la liste | S (facultatif) |
| Tous | Fenêtre de 1280 px, titre d'étape qui répète le titre, bloc d'information non titré et répétitif | Fenêtre étroite, pas de sous-titre pour une étape unique, encart « Pris en compte par le calcul » de 3 lignes | S |

**En une phrase** : la demande est fondée, mais elle ne concerne que **3 champs dans 2 assistants**.
Ce qui alourdit le plus ces fenêtres, c'est surtout leur largeur, le titre répété et le bloc
d'information, plus que les paramètres. Je propose donc le pli, en générique, et ces trois
retouches avec.

---

## 1. Ce que contiennent vraiment les trois assistants

| Assistant | Champ | Nature | Proposé |
|---|---|---|---|
| Placement (sélection seulement) | Arrêt si aucune amélioration pendant (s), 30 par défaut | Réglage du moteur, garde-fou | **Replié** |
| Placement (sélection seulement) | Déplacer d'autres cours si c'est nécessaire… | **Décision** : elle change ce qui peut bouger. Le texte d'introduction y renvoie (« sauf si vous autorisez *ci-dessous* ») | Visible |
| Attribuer les salles | Priorité de continuité (professeurs / divisions) | **Décision**, et le seul champ | Visible |
| Optimiser | Durée de calcul maximale (s), 3600 par défaut, plafond 12 h | Réglage du moteur. C'est aussi « combien de temps vais-je attendre » | **Replié, avec résumé** |
| Optimiser | Arrêt si aucune amélioration pendant (s), 900 par défaut | Réglage du moteur | **Replié** |
| Optimiser | Remettre les salles déjà attribuées à l'état groupe… | **Décision** : elle enchaîne une seconde passe sur les salles | Visible |
| Placement, Optimiser | Bloc demi-pension / équilibrage / sites (`half_board_mode_summary_html` + `sites_summary_html`) | Information, avec un **avertissement** (« 48 cours n'ont pas de site connu ») | Visible, condensé (§ 4) |

## 2. Challenge

1. **Ne replier que les réglages du moteur, jamais une décision.** Replier aussi « Déplacer d'autres
   cours » ou « Remettre les salles… » donnerait une fenêtre plus courte, mais cacherait le seul
   choix qui change le résultat. Pour la case du placement souple, le texte d'introduction dit
   « ci-dessous » : il renverrait vers un pli fermé. Pour les salles, replier le seul champ
   laisserait une fenêtre vide avec un bouton.
2. **La durée maximale de l'optimisation n'est pas que technique.** Elle dit combien de temps le
   calcul peut tourner (1 h par défaut). D'où le **résumé sur la ligne repliée** : l'information
   reste lisible sans déplier. Et elle compte moins qu'il n'y paraît : « Arrêter le calcul », dans
   la progression, enregistre la meilleure solution trouvée (`chef_etablissement_doc.md` § 8).
   *Variante écartée pour l'instant* : laisser la durée visible sous forme de choix rapides
   (10 min, 1 h, la nuit). Plus parlant, mais c'est un nouveau widget pour un seul champ.
3. **Ce qui alourdit vraiment ces fenêtres** (captures `reel-*`) :
   - la fenêtre fait **toute la largeur** (1280 px sur l'écran de démonstration) : `GenericForm.vue`
     ouvre tout assistant avec `maxWidth="1600px"`, en dur. Une case de 30 secondes s'étire sur
     750 px ;
   - le **titre est répété** : « Placement automatique » en titre de fenêtre et en sous-titre
     d'étape. Pour les salles, « Priorité de continuité des salles » apparaît en sous-titre, en
     libellé et dans l'onglet du navigateur ;
   - le **bloc d'information** fait 8 lignes, sans titre, et **la liste des établissements y figure
     deux fois**, identique. `sites_summary_html` appelle le même
     `resolve_half_board_mode_with_reason` que la demi-pension : les deux listes sont donc toujours
     les mêmes ;
   - les **durées sont en secondes** (« 3600 ») ;
   - le **focus initial** tombe sur « 3600 », le champ le moins utile.
4. **Un pli ne doit pas cacher une erreur.** Deux pièges techniques, détaillés au § 3.

## 3. Le mécanisme : un groupe repliable dans `GenericForm`

![Optimiser, déplié et en erreur](assistants_calcul/a1b-optimiser-deplie.png)

Ce n'est pas une affaire d'assistant : on étend le nœud de disposition `group` de `GenericForm`, que
les étapes d'assistant acceptent déjà (`GenericWizard.vue`, `stepLayout`). Le mécanisme servira donc
à tout formulaire qui a des options avancées.

```json
{
  "type": "group",
  "string": "Paramètres avancés",
  "foldable": true,
  "summary": "jusqu'à {max_compute_seconds:duration}, arrêt après {max_no_progress_seconds:duration} sans amélioration",
  "children": [
    { "key": "max_compute_seconds", "...": "..." },
    { "key": "max_no_progress_seconds", "...": "..." }
  ]
}
```

Règles :

- **Replié à chaque ouverture** (`foldable: true` ; `folded: false` pour l'ouvrir d'office). Rien
  n'est mémorisé : de toute façon, ces assistants repartent des valeurs par défaut à chaque fois
  (`read()`).
- **La ligne est un vrai `<button>`** avec `aria-expanded` et `aria-controls`, utilisable au
  clavier. Le chevron tourne d'un quart de tour (transition native, principe 3).
- **Résumé** : modèle traduit (`N_`) dont chaque `{clé}` est remplacée par la valeur courante du
  champ. Le formateur `:duration` écrit « 30 s », « 15 min », « 1 h » ou « 1 h 30 ». Le résumé est
  masqué une fois le pli ouvert.
- **Pas de ligne vide** : la ligne n'apparaît que si le groupe contient au moins un champ visible
  (`invisibleExpr`). C'est le cas du placement complet, où le seul champ repliable n'existe que pour
  une sélection.
- **Le pli se rouvre sur erreur.** Les champs restent rendus et sont seulement masqués : un champ
  non rendu (`v-if`) échapperait aux erreurs de `GenericForm` (`fieldErrors`, `focusField`).
  Mais un champ invalide (min/max) masqué par `display:none` bloque l'envoi **sans message**
  (« An invalid form control is not focusable »). Donc on rouvre le pli sur l'événement `invalid`
  et sur toute erreur de champ, puis on donne le focus au champ.
- **Erreur rattachée au champ.** Aujourd'hui, « l'arrêt sans amélioration doit être compris entre
  1 seconde et la durée de calcul maximale » est levé par le serveur (`ValueError` dans
  `rpc_start_optimize`) et s'affiche en bandeau en haut de l'assistant, loin du champ. Pour la
  maquette 1 bis, il faut un contrôle croisé côté formulaire (ou une erreur serveur qui nomme son
  champ). Le serveur garde son contrôle.
- **Focus initial** : jamais dans un pli fermé.

Tests : un `GenericForm.foldableGroup.test.ts` (replié par défaut, résumé, `aria-expanded`, réouverture
sur erreur, pas de ligne vide, focus). Documentation : `architecture.md`, à côté de l'exception du
titre de groupe (`GenericForm.groupTitle.test.ts`).

## 4. Assistant par assistant

### 4.1 Optimiser l'emploi du temps

![Optimiser, avant / après](assistants_calcul/a1-optimiser.png)

- Les deux durées passent dans le pli. Une fois dépliées, elles sont **en minutes**, avec l'unité
  dans le champ et plus dans le libellé. Deux façons de faire : un widget générique `duration`
  qui stocke des secondes et affiche des minutes (préférable, réutilisable), ou des champs
  `max_compute_minutes` propres à l'assistant, convertis dans le RPC.
- La case devient « Réattribuer aussi les salles déjà attribuées », avec une ligne d'explication.
- Une phrase d'introduction dit ce que fait le calcul (repris du guide, § 8.3).

### 4.2 Placement d'une sélection

![Placement d'une sélection, avant / après](assistants_calcul/a2-placement-selection.png)

- « Arrêt si aucune amélioration pendant » passe dans le pli (`invisibleExpr: "!model.active_ids"`
  est conservé : le pli disparaît avec lui hors sélection). Ici les secondes restent l'unité
  naturelle.
- L'aide de « Déplacer d'autres cours… », aujourd'hui derrière l'icône « ? », s'affiche en clair
  sous la case : c'est le choix principal de l'assistant.

### 4.3 Placement complet

![Placement complet, avant / après](assistants_calcul/a3-placement-tout.png)

Aucun paramètre, donc rien à replier. L'assistant gagne seulement l'encart condensé, la fenêtre
étroite et l'absence de titre répété.

### 4.4 Attribuer les salles (variante facultative)

![Attribuer les salles, avant / après](assistants_calcul/a4-salles.png)

Ne rien replier. En revanche, la liste déroulante cache la seconde option, et le libellé n'explique
rien. Variante : une question en clair et **deux boutons radio** expliqués. Comme il n'existe pas
de widget radio (`widgets/registry.ts`), il faudrait en créer un, générique, pour tout `select` de
2 à 4 options. C'est indépendant du pli.

### 4.5 Retouches communes

- **Encart « Pris en compte par le calcul »** : une ligne demi-pension **et** trajets (les deux
  modes sont toujours identiques, voir § 2), une ligne équilibrage, l'avertissement en ambre. Il
  faut fusionner côté serveur (`half_board_mode_summary_html`, `sites_summary_html`) : une
  fonction qui produit l'encart entier, appelée par les deux assistants. Cet encart n'est **pas**
  replié, puisqu'il porte un avertissement.
- **Largeur** : une clé `dialogWidth` sur l'action `wizard` (par défaut, l'actuel `1600px`), à
  `640px` pour ces trois assistants. Les assistants à tableaux (affectation des professeurs, groupes
  de spécialité) gardent la grande fenêtre.
- **Pas de sous-titre d'étape** pour ces trois assistants à une seule étape : retirer leur `title`
  d'étape. Je ne propose pas de règle générale dans `GenericWizard`, parce que d'autres assistants
  à une étape ont un sous-titre utile.

## 4 bis. Générique ou pas : l'inventaire, élément par élément

*Ajouté le 28 décembre après relecture : vérifié dans le code, pas de mémoire.* Ce que « générique »
veut dire ici : **aucun code d'interface propre à ces assistants**. Tout ce qui change côté
navigateur est dans les composants partagés (`GenericForm`, `GenericWizard`, le registre des
widgets) et sert à tout formulaire. Les trois assistants changent seulement leurs **déclarations**
Python (champs, groupes, textes), comme tout assistant.

**Existe déjà, rien à coder**

| Élément des maquettes | Où |
|---|---|
| Textes d'introduction pleine largeur | champ `html` à `label: None` (déjà utilisé) |
| Champ affiché ou non selon le contexte (sélection ou pas) | `invisibleExpr` |
| Groupes dans une étape d'assistant | `GenericWizard.vue::stepLayout` (nœuds `group`) |
| Focus initial hors d'un pli fermé | `BaseModal` piège le focus sur le premier élément focusable ; un champ en `display:none` ne l'est pas. À vérifier au test, mais rien à écrire a priori |
| Erreur « champ obligatoire » sous le champ, avec focus | `validateRequiredFields`, qui ouvre déjà le bon onglet d'un `notebook` : le pli fera pareil |

**Générique, mais à construire** (dans les composants partagés)

| Élément | Ce qu'il faut | Taille |
|---|---|---|
| Ligne « Paramètres avancés » et pli | option `foldable` du nœud `group` de `GenericForm` (§ 3) | S |
| Résumé sur la ligne repliée | petit gabarit `{clé}` / `{clé:duration}` évalué sur le brouillon. C'est un mini-langage nouveau, volontairement limité à ces deux formes | S |
| Pli rouvert sur erreur | même logique que pour les onglets (`notebookActiveIndex`), plus l'événement `invalid` : le formulaire garde la validation native du navigateur (`<form>` sans `novalidate`), donc le piège du champ masqué invalide est réel | S |
| Pas de sous-titre pour une étape sans titre | aujourd'hui, un titre vide laisse un en-tête vide (`<h2>` toujours rendu) : ne pas rendre l'en-tête quand le titre est vide | XS |
| Fenêtre étroite | clé `dialogWidth` sur l'action `wizard`, passée à `BaseModal` (`maxWidth="1600px"` en dur aujourd'hui) | XS |
| Unité dans le champ (« min », « s ») | option `unit` des champs `number`. Le type `duration` existant **ne convient pas** : c'est une liste déroulante de multiples de la durée d'un créneau (`DurationInput.vue`), faite pour la durée des cours | S |
| Saisie en minutes d'une valeur stockée en secondes | soit un widget générique de durée (secondes en base, minutes à l'écran), soit des champs déclarés en minutes par l'assistant et convertis dans son RPC (aucun code d'interface) | S |
| Case à cocher **avant** son libellé, aide **en clair** dessous | **n'existe pas** : un booléen s'affiche aujourd'hui libellé à gauche, case à droite, aide derrière « ? ». Il faut une option d'affichage des booléens (libellé à droite, aide en clair), utile partout | S |
| Encart « Pris en compte par le calcul » (cadre, titre, ligne d'avertissement ambre) | le champ `html` n'a aujourd'hui de style que pour les paragraphes. Il faut quelques classes partagées (`form-callout`, `is-warning`) stylées dans `GenericForm`, que le serveur emploie dans son HTML | S |
| Erreur « ne peut pas dépasser la durée maximale » **sous le champ** (maquette 1 bis) | **n'existe pas** : le contrôle est fait côté serveur et s'affiche en bandeau, en haut de l'assistant (`GenericWizard::errorMessage`). Il n'y a pas de contrat d'erreur serveur rattachée à un champ. Il faut soit ce contrat (le serveur nomme le champ, `GenericWizard` le transmet à `GenericForm`), soit garder le bandeau | M |
| Deux boutons radio (salles) | nouveau widget du registre, pour tout `select` de 2 à 4 options | S |

**Propre au module, et c'est normal** : la fusion des deux résumés demi-pension et sites en un seul
encart (`timetable_solver`, côté serveur) et les nouveaux textes. C'est du contenu métier, pas de
l'interface.

**Ce que les maquettes montraient et que j'avais d'abord retiré, à tort** : une icône par ligne de
l'encart (couverts, balance). Du SVG en dur dans le HTML du serveur ne serait pas raisonnable, mais
une solution générique existe : le serveur écrit `data-icon="utensils"`, et l'interface pose l'icône
du jeu commun (`icons.ts`). *Livré le 28 décembre* (architecture.md, « Icône d'une ligne ») ; le
triangle de `is-warning`, d'abord dessiné par un masque CSS qui recopiait le tracé, passe par le même
mécanisme.

**Ce qui fait la différence avec ce qui « paraît trop beau »** : trois éléments des maquettes
n'existent pas aujourd'hui et demandent chacun une petite option générique (la case avant son
libellé, l'encart stylé, l'unité dans le champ). Un élément demande un vrai mécanisme de plus
(l'erreur serveur sous le champ). Si on ne les fait pas, le pli fonctionne quand même. La case
reste alors à droite de son libellé, l'encart reste en paragraphes simples, et une valeur refusée
s'affiche en bandeau en haut de la fenêtre, le pli se rouvrant seulement pour les erreurs détectées
dans le navigateur.

## 5. Ce que je ne propose pas

- Replier les cases de décision ou le choix des salles (§ 2, point 1).
- Replier l'encart d'information : il porte un avertissement.
- Mémoriser l'état du pli ou les valeurs d'une ouverture à l'autre : rien ne le demande
  aujourd'hui.

## 6. Ordre et documentation

1. Le groupe repliable dans `GenericForm` (§ 3), avec ses tests et `architecture.md`.
2. Optimiser et Placement d'une sélection (§ 4.1, 4.2), la largeur et les sous-titres (§ 4.5).
3. L'encart fusionné (§ 4.5) : serveur seulement, avec ses tests.
4. Facultatif : le widget `duration` (minutes), puis le widget radio (§ 4.4).

À mettre à jour avec le code : `chef_etablissement_doc.md` § 8.1 et § 8.3 (« sous Paramètres
avancés »), les captures du guide si elles montrent ces assistants, et `spec.md` si l'encart change
de contenu.

## 7. Questions à trancher

1. Replier **les deux durées** de l'optimisation, avec un résumé (recommandé), ou laisser la durée
   maximale visible ?
2. Durées de l'optimisation **en minutes** : widget générique `duration` (recommandé) ou champs
   propres à l'assistant ?
3. Retenir la **variante radio** pour « Attribuer les salles » ?
4. Faire **les retouches communes** (largeur, sous-titre, encart) dans le même lot que le pli ?
5. Parmi les options génériques à construire (§ 4 bis), lesquelles retenir ? Je recommande la case
   avant son libellé, l'encart stylé et l'unité dans le champ, toutes trois petites. L'erreur
   serveur sous le champ peut attendre : le bandeau actuel suffit pour un cas rare.

## 8. Alléger le texte du placement d'une sélection (variante B retenue et livrée)

*Décidé le 28 décembre : **variante B**, livrée le jour même. Introduction en une phrase (« Les
cours sélectionnés peuvent changer de place, même s'ils sont déjà placés. Les cours épinglés ne
bougent jamais. » ; depuis le volet : « Les cours du volet sont placés automatiquement… »), puis
« Les autres cours » en deux boutons radio (`SOFT_FREEZE_OPTIONS`, course_placement.py). Écart avec
la maquette : la question est le libellé du champ, à gauche, aligné sur la première option, et non un
titre au-dessus ; la phrase sur les cours épinglés rejoint l'introduction. Capture :
`assistants_calcul/livraison-2-placement-selection.jpg`.*

*Ajouté le 28 décembre, à la demande : le texte de l'assistant ouvert sur une sélection est lourd
(≈ 85 mots avant l'encart). Maquettes dans [assistants_calcul/maquettes_selection.html](assistants_calcul/maquettes_selection.html),
images `s1` à `s3`, recapture par `node specs/archive/assistants_calcul/capture.mjs maquettes_selection.html`.
La colonne « aujourd'hui » est la capture réelle prise avant le changement de libellé de l'encart
(« toutes les classes sont peuplées », sans icônes).*

Pourquoi c'est lourd : la phrase d'introduction (« Seuls ces cours peuvent être déplacés, y compris
ceux déjà placés. Les cours épinglés restent à leur place, et tous les autres cours de l'emploi du
temps sont gelés, sauf si vous autorisez ci-dessous… ») **explique la case** qui suit, et l'aide de
la case répète les cours épinglés. La question « Voulez-vous placer… ? » double le bouton
« Lancer le placement », et « les cours sélectionnés » double le bandeau.

![Variante A](assistants_calcul/s1-condense.png)

**A. Condenser, garder la case** (≈ 35 mots) : une phrase sur ce qui bouge, la case raccourcie, les
cours épinglés cités une fois. Seulement des textes.

![Variante B](assistants_calcul/s2-choix-radio.png)

**B. Faire du choix la question, en deux boutons radio** (≈ 40 mots), **recommandée** : « Les autres
cours de l'emploi du temps… ○ restent à leur place ○ peuvent être déplacés si c'est nécessaire »,
chaque option avec une ligne d'aide. Les deux comportements sont écrits, celui par défaut est coché :
il n'y a plus rien à expliquer, et on gagne ce que la case ne disait pas (sans elle, un cours qui ne
trouve pas de place reste non placé). Générique : le widget `radio` sur le booléen `soft_freeze`,
options `false` / `true` ; ni le RPC ni le calcul ne changent. Même traitement pour l'ouverture depuis
le volet des cours à placer.

![Variante C](assistants_calcul/s3-liste.png)

**C. Ce qui bouge et ce qui ne bouge pas, en liste** (≈ 35 mots) : lisible d'un coup d'œil (coche,
croix, par `data-icon`), mais la dernière ligne renvoie encore à la case, et l'ensemble est plus haut
que A.

