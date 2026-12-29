# Texte mis en forme : un éditeur pour les commentaires et les notes — proposition

*Statut : **proposition du 28 décembre 2026, décidée et livrée le 29 décembre** (voir les mises à jour ci-dessous ; archivée le même jour, suites
dans `roadmap.md`). Elle fait suite au texte long sur
plusieurs lignes, livré le même jour (`architecture.md`, « Texte long » ; commit `4f60712`) : une
colonne `Text` se saisit dans une zone sur plusieurs lignes, en fiche comme en liste, mais sans
aucune mise en forme. Les maquettes sont dans [texte_mis_en_forme/](texte_mis_en_forme/) :
`maquettes.html` et les images `t1` à `t4`, qu'on recapture avec
`node specs/archive/texte_mis_en_forme/capture.mjs`. L'« avant » est une **capture de l'écran réel**
(`reel-1-fiche-amenagement.jpg`, base de démonstration, 1280 × 800, `capture_reel.mjs`) ; les
« après » sont dessinés à la même échelle. Le texte prime sur le dessin.*

*Mise à jour du 28 décembre — **décisions de l'utilisateur** : stockage en **HTML nettoyé**
(plus durable que le Markdown, et il permet davantage, des couleurs par exemple) ; **barre fixe
(B)**, plus compréhensible ; déclaration **`type: "richtext"`**, `html` restant le contenu produit
par le serveur ; **première vague de champs** du § 5 confirmée ; recherche : **au plus efficace
pour le moment** (§ 7). Le 29 décembre : **jeu de formats de base seul** (§ 2 ; titres,
surlignage et couleurs plus tard). Bibliothèque : **TipTap**
(§ 3, « Bibliothèque ») ; elle permettra aussi les champs de fusion des futurs modèles de
publipostage (§ 6).*

*Mise à jour du 29 décembre — **livrée** (lots 0 à 3) : type de colonne `RichText`
(`core/richtext.py`, nettoyage nh3 à chaque écriture), publié `ui_type: "richtext"` ; éditeur
`widgets/RichTextField.vue` (TipTap, barre fixe, chargé à la demande) ; texte brut en liste, à
l'export et pour l'assistant IA ; recherche avec le terme échappé ; migrations timetable_base 1.11.0
(commentaire, mémo) et base_school 1.10.0 (notes). Écart avec le § 4 : la lecture seule n'utilise
pas DOMPurify mais une reconstruction par liste blanche (`utils/richText.ts`), suffisante pour neuf
balises et sans dépendance. Détail : `architecture.md`, « Texte mis en forme » ; fonctionnel :
`spec.md` FR-024.*

| Maquette | Contenu |
|---|---|
| [t1-fiche.png](texte_mis_en_forme/t1-fiche.png) | La fiche d'un aménagement, avant (capture) et après, avec la proposition B |
| [t2-trois-propositions.png](texte_mis_en_forme/t2-trois-propositions.png) | Le même commentaire saisi avec A (Markdown), B (barre fixe) et C (barre au besoin) |
| [t3-lecture-liste-export.png](texte_mis_en_forme/t3-lecture-liste-export.png) | Lecture seule, cellule de liste, export, collage depuis un traitement de texte |
| [t4-lien-clavier.png](texte_mis_en_forme/t4-lien-clavier.png) | Détail de B : poser un lien, raccourcis clavier, champ non modifiable |

![La fiche d'un aménagement, avant et après](texte_mis_en_forme/t1-fiche.png)

## 1. Ce qui existe aujourd'hui

**Les champs concernés.** Peu de champs de Skolastix sont des textes libres :

| Champ | Modèle, module | Type aujourd'hui | Usage |
|---|---|---|---|
| Commentaire d'un aménagement | `StudentCourseAdjustment.comment`, timetable_base | texte long (`Text`) | suivi d'un élève détaché ou dispensé : décisions, échéances, pièces |
| Mémo / Note interne d'un cours | `Course.memo`, timetable_base | texte long (`Text`) | consignes de placement, remarques de l'équipe |
| Notes d'un projet d'accompagnement | `StudentAccompanimentProject.notes`, base_school | texte court (255) | PPS, PAP, ULIS… : ce qui a été décidé, avec qui |
| Notes d'une contrainte de regroupement | `StudentGroupingConstraint.notes`, timetable_preparation | texte court (255) | pourquoi deux élèves doivent être ensemble ou séparés |
| Commentaire sur le support | `Teacher.support_comment`, base_school_french | texte court (500) | repris de STS-web |

**Le rendu.** Depuis le 28 décembre, un texte long a une zone sur plusieurs lignes dans la fiche
(`.form-textarea`) et dans une cellule de liste (`InlineTextArea.vue`). Rien ne permet de mettre
un mot en gras, de faire une liste ou de poser un lien : la capture de `t1` montre un commentaire de
trois lignes où les échéances et les décisions se lisent mal.

**Ce qui existe déjà autour du HTML.** Un champ `type: "html"` existe, mais c'est **autre chose** :
un contenu HTML **produit par le serveur** et affiché en lecture seule (messages des assistants,
encarts), injecté tel quel (`innerHTML`) parce que le serveur échappe chaque valeur
(`core/html_text.py::esc`, `test_wizard_html_escaping.py`). Aucune saisie de l'utilisateur n'y
passe. Il n'y a ni bibliothèque d'édition, ni nettoyage de HTML saisi, côté serveur comme côté
navigateur.

**Où vont ces textes.** Dans la fiche et la liste ; dans l'export générique (`data_exchange`),
valeur brute ; dans l'import ; dans les outils de l'assistant IA, qui lisent les enregistrements. Aucun
rapport imprimé ne les reprend aujourd'hui.

**Chez Odoo.** Un champ `fields.Html` est stocké en HTML, **nettoyé par le serveur** à chaque
écriture (liste de balises et d'attributs autorisés) ; son widget est un éditeur visuel. Dans les
versions récentes, la barre apparaît sur la sélection et un menu « / » insère listes, titres, etc.

## 2. Principe commun

1. **Un petit jeu de formats, le même partout** : gras, italique, souligné, liste à puces, liste
   numérotée, lien, et « effacer la mise en forme ». Pas de police, de taille, d'image ni de tableau :
   ces textes sont des notes de travail, pas des documents. Titres, surlignage et couleurs de la
   charte ne sont pas retenus pour l'instant (§ 7, question 4). Tout ce qui sort de ce jeu, à la saisie comme au
   collage, est retiré.
2. **La forme ne se voit que dans la fiche.** Une cellule de liste, une infobulle, un export, une
   réponse de l'assistant IA prennent le **texte brut** (`t3`) : une cellule ne grandit jamais, un
   fichier exporté ne contient pas de balises.
3. **Le serveur nettoie à chaque écriture**, quelle qu'en soit l'origine (fiche, liste, import,
   API, assistant) : le navigateur n'est jamais la seule barrière. Une valeur sans balise (un import,
   un texte d'avant la conversion) est lue comme du texte et convertie en paragraphes.
4. **Une déclaration sur le modèle**, rien dans les écrans : comme le texte long, le texte mis en
   forme se déclare sur la colonne, et la fiche, la liste, l'export et l'import suivent.

## 3. Les propositions

### A. Markdown : une barre qui écrit les signes

La zone reste une zone de texte. La barre (gras, italique, liste, lien) **insère la syntaxe
Markdown** autour de la sélection (`**gras**`, `- élément`, `[texte](adresse)`) ; un onglet
« Aperçu » montre le rendu, comme sur une forge logicielle. La valeur stockée est le texte Markdown.

- **Pour** : le texte stocké se lit tel quel partout (liste, export, assistant IA) et se compare
  ligne à ligne ; rien de dangereux n'est stocké ; dépendances légères (un moteur de rendu Markdown,
  ex. markdown-it, et un nettoyeur côté navigateur, ex. DOMPurify).
- **Contre** : on écrit avec des signes, ce qui n'est pas l'habitude d'un chef d'établissement ou
  d'un CPE ; pas de souligné ; un texte collé depuis un traitement de texte perd toute sa forme.

### B. Éditeur visuel, barre fixe — **retenue**

Un éditeur où l'on voit le texte tel qu'il sera lu (« WYSIWYG »), avec une **barre fixe** au-dessus
de la zone (`t1`, `t2`, `t4`). Valeur stockée : du **HTML nettoyé**, limité au jeu de formats.

- **Moteur** : TipTap, construit sur ProseMirror (licence MIT, paquet officiel pour Vue 3, aucune
  interface imposée : la barre est dessinée avec nos composants et nos jetons de charte). Seules ses
  extensions de base servent ; on n'utilise aucune extension payante.
- **Barre** : boutons de 28 px avec infobulle et raccourci ; le format actif est marqué et annoncé
  « enfoncé » (`aria-pressed`) ; groupe `role="toolbar"`, atteint par Maj+Tab depuis la zone, flèches
  pour passer d'un bouton à l'autre. Lien : petite fenêtre (adresse, « Retirer le lien »), Ctrl+K.
- **Saisie rapide** : « - » puis espace commence une liste à puces, « 1. » puis espace une liste
  numérotée ; Tab et Maj+Tab décalent un élément de liste ; Ctrl+B, I, U.
- **Collage** : depuis un traitement de texte, seuls les formats du jeu restent (`t3`).
- **Chargé à la demande** : le composant n'est téléchargé que par un écran qui en a besoin
  (`defineAsyncComponent`), comme les autres panneaux lourds.
- **Pour** : la forme se voit en écrivant ; tout se découvre sans raccourci ; c'est le modèle le
  plus proche des outils que les utilisateurs connaissent.
- **Contre** : une dépendance de plus (poids à mesurer au lot 0, mais seulement sur les écrans
  concernés) ; du HTML stocké, donc un nettoyage serveur obligatoire et un texte brut à calculer pour
  la liste, l'export et l'assistant.

### C. Éditeur visuel, barre au besoin

Même moteur et même stockage que B, mais **pas de barre visible** : elle apparaît, flottante, sur la
sélection, et un menu « / » insère listes et lien (`t2`). C'est le choix d'Odoo.

- **Pour** : la fiche reste sobre, la zone ressemble à un simple champ.
- **Contre** : moins découvrable (il faut savoir sélectionner ou taper « / ») ; une barre flottante
  et un menu « / » sont plus délicats à rendre accessibles au clavier et au lecteur d'écran (RGAA,
  critères 7 et 12) ; peu d'intérêt pour quatre ou cinq champs.

### Bibliothèque : TipTap, et pourquoi pas les autres

On n'écrit **pas** d'éditeur : la partie difficile (saisie dans un `contenteditable`, sélection,
annuler et rétablir, collage, listes imbriquées, règles de saisie, compatibilité des navigateurs)
vient de la bibliothèque. Ce que l'on écrit : la **barre** (une dizaine de boutons avec nos
composants), la **fenêtre de lien** et l'**enveloppe** du widget (contrat du registre : `modelValue`,
`disabled`, nom accessible, erreurs).

TipTap est une couche au-dessus de **ProseMirror**, le moteur d'édition : ProseMirror apporte le
modèle du document (un schéma : quels nœuds et quelles marques sont permis), les transactions et
l'historique ; TipTap y ajoute les extensions prêtes à l'emploi (gras, listes, lien…), les commandes
(`toggleBold()`), les raccourcis, et un composant Vue 3. Le schéma est aussi notre **premier
nettoyage** : ce qu'il ne connaît pas (police, couleur, image) disparaît au collage.

| Bibliothèque | Pour | Contre | Choix |
|---|---|---|---|
| **TipTap** (sur ProseMirror, MIT) | composant Vue 3 officiel ; aucune interface imposée (barre à nos couleurs) ; schéma strict ; nœuds sur mesure, dont un nœud affiché par un composant Vue (utile au publipostage, § 6) | quelques extensions sont payantes (collaboration, etc.) : nous n'en avons pas besoin | **retenue** |
| ProseMirror sans TipTap (MIT) | le même moteur, sans couche | il faudrait réécrire ce que TipTap fournit (extensions, commandes, composant Vue) | écartée : TipTap *est* ProseMirror, plus ce travail déjà fait |
| Quill 2 (BSD) | barre fournie, simple | pas de composant Vue officiel ; HTML aux conventions propres (listes, classes), moins simple à nettoyer et à rendre ailleurs ; barre à habiller | écartée |
| CKEditor 5, TinyMCE | très complets, nœuds non modifiables possibles | lourds ; interface et style à eux ; fonctions avancées payantes (double licence GPL et commerciale) | écartées |

### Décision

**B**, sur TipTap, stockage en HTML nettoyé. C reste une variante de présentation de B, qu'on
pourrait essayer plus tard sans rien changer au stockage.

## 4. Ce qui est générique, ce qui est spécifique

Tout est générique : aucun écran ne contient de code propre à un champ.

| Pièce | Générique ? | Rôle |
|---|---|---|
| Déclaration sur la colonne (`info={"type": "richtext"}`) | oui, socle | publie le type dans le schéma, comme `multiline` |
| Nettoyage à l'écriture (`core`, bibliothèque nh3 : liaison Python de la bibliothèque Rust ammonia, licence MIT ; bleach est abandonné depuis 2023) | oui, socle | liste blanche : `p`, `br`, `strong`, `em`, `u`, `ul`, `ol`, `li`, `a[href]` (`https:`, `http:`, `mailto:`), `rel` et `target` imposés sur les liens |
| Texte brut (`html_to_text`) | oui, socle | cellule de liste, infobulle, export, assistant IA, recherche |
| Widget de fiche (`RichTextField.vue`, registre des widgets) | oui | éditeur et barre ; lecture seule = HTML nettoyé une seconde fois dans le navigateur (DOMPurify) |
| Cellule de liste | oui (`GenericListRow`) | texte brut sur une ligne, texte entier au survol ; **pas d'édition dans la liste** : la mise en forme se fait dans la fiche |
| Export, import (`data_exchange`) | oui | export : texte brut ; export compatible import : valeur stockée ; import : texte sans balise converti en paragraphes |
| Migration d'un champ existant | oui, outil du socle | texte actuel échappé et découpé en paragraphes (retours à la ligne gardés) ; colonne courte élargie (`widen_to_text`) |
| Champs choisis (§ 5) | spécifique, une ligne par champ | la déclaration sur la colonne, dans son module |

## 5. Champs proposés

- **Première vague** : le commentaire d'un aménagement, le mémo d'un cours, les notes d'un projet
  d'accompagnement (passées en texte long). Ce sont les textes de suivi, ceux qui s'allongent et
  qu'on relit.
- **Laissés en texte simple** : les notes d'une contrainte de regroupement (une phrase de
  justification) et le commentaire sur le support d'un enseignant (repris tel quel de STS-web, et
  renvoyé à STS-web).

## 6. Évolution prévue : les modèles de publipostage

Un prochain lot gérera des **modèles de publipostage** : un texte mis en forme où l'on insère des
**champs de fusion**, remplacés au moment de produire chaque document par une valeur de la base
(« Madame, Monsieur, votre enfant {Prénom de l'élève} {Nom de l'élève}… »). Rien n'est à faire
maintenant, mais le choix de la bibliothèque en tient compte :

- **Dans l'éditeur**, un champ de fusion est un **nœud atomique** du schéma : il se sélectionne et
  s'efface d'un bloc, ne se modifie pas lettre à lettre, et s'affiche comme une étiquette
  (« Nom de l'élève ») par un composant Vue (`VueNodeViewRenderer` de TipTap). Il s'insère par un
  bouton « Insérer un champ » de la barre, ou en tapant un caractère déclencheur, comme une mention
  (extension `Mention` de TipTap, que l'on peut reprendre). La liste des champs proposés vient du
  schéma publié du modèle source (libellés, relations à suivre), comme le choix des colonnes de
  l'export générique.
- **Stockage** : un élément HTML porteur du chemin du champ, par exemple
  `<span data-field="student_id.last_name">Nom de l'élève</span>`. Le libellé n'est qu'une aide de
  lecture ; seul le chemin compte.
- **Nettoyage** : la liste blanche du serveur s'étend, **pour les seules colonnes qui le déclarent**
  (ex. `info={"type": "richtext", "merge_fields": "students"}`), à cet élément et à cet attribut ; le
  chemin est vérifié contre le modèle source. Un commentaire ordinaire ne peut donc pas en contenir.
- **Production** : le serveur remplace chaque nœud par la valeur, **échappée** (`esc`), puis rend
  le document (PDF par le moteur des rapports, ou courriel) ; une valeur vide ou un chemin devenu
  invalide est signalé, jamais laissé en balise.

Les autres bibliothèques savent aussi faire des éléments non modifiables (widgets de CKEditor,
« noneditable » de TinyMCE, « blots » de Quill) ; avec TipTap, c'est un nœud de plus dans le même
schéma, rendu par un composant Vue : le choix reste le bon.

## 7. Décisions

1. **Stockage** : **HTML nettoyé** (décidé).
2. **Présentation** : **barre fixe, B** (décidé).
3. **Déclaration** : **`type: "richtext"`** (décidé) ; `type: "html"` garde son sens actuel
   (contenu produit par le serveur, en lecture seule).
4. **Jeu de formats** : **le jeu de base du § 2 seul** (décidé le 29 décembre). Plus tard, au
   besoin : titres (utile pour un long mémo), surlignage, **couleur de texte** limitée à quelques
   teintes de la charte (jamais une couleur libre, qui rendrait le texte illisible en thème sombre
   ou contrasté). Chaque ajout est une extension de TipTap et une ligne de la liste blanche : il
   viendra sans reprise des données.
5. **Champs** : **première vague du § 5** (décidé).
6. **Recherche** : **au plus efficace pour le moment** (décidé) — la recherche « contient » porte
   sur la valeur stockée, et le **terme cherché est échappé comme le serveur échappe le texte**
   (`&` → `&amp;`, `<` → `&lt;`, `>` → `&gt;`) pour une colonne `richtext`. Pas de colonne de
   plus. Limite connue : un mot coupé par une mise en forme (« PP**S** ») n'est pas trouvé entier.

## 8. Lots

| Lot | Contenu | Vérification |
|---|---|---|
| 0 | Prototype de B dans la fiche d'un aménagement ; poids mesuré du composant chargé à la demande | maquette contre prototype, lecteur d'écran |
| 1 | Socle serveur : déclaration `richtext`, nettoyage à chaque écriture (création, modification, import, API), texte brut, recherche (terme échappé), outil de migration | tests : balises interdites, liens `javascript:`, attributs, texte sans balise, export |
| 2 | Interface : `RichTextField.vue` (fiche, lecture seule), cellule de liste en texte brut, raccourcis, collage | tests de composant, parcours dans le navigateur, RGAA (barre, état des boutons, nom accessible de la zone) |
| 3 | Première vague de champs, avec leurs migrations ; documentation (`spec.md`, `architecture.md`, guides) | données de démonstration converties, export et import aller-retour |
