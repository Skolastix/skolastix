# Plan : catalogues de traduction séparés, Babel côté serveur, vue3-gettext côté interface

Document de suivi du chantier (voir AGENTS.md), **terminé le 18 décembre 2026 et archivé** : le
mécanisme en place est décrit dans [architecture.md § 28.L](../architecture.md) ; bilan au § 13. Point de départ : les traductions livrées au lot 9 du
[plan de modularité](../plan_modularite.md) (§ 5.8, et [architecture.md § 28.L](../architecture.md)).

## 1. L'essentiel

Le lot 9 a livré un mécanisme complet, mais **écrit à la main**, et qui **mêle serveur et interface** : un même
`.po` par module contient les textes Python, `ui.json`, gabarits **et** composants Vue ; la commande de relevé
du backend lit les sources du frontend ; le serveur trie les textes de l'interface et les lui sert
(`GET /api/ui/translations`). Le backend dépend ainsi du frontend, à contre-sens du principe 1 du projet
(séparation stricte du backend et du frontend).

Ce chantier :

1. **sépare les catalogues** : le serveur ne contient et ne sert plus aucun texte de l'interface ; l'interface a
   ses propres `.po`, compilés avec elle ;
2. **outille chaque côté avec l'outil gettext standard de son écosystème** :
   - serveur : **Babel** (relevé des textes Python et Jinja, lecture et fusion des `.po`, pluriels, formats de
     dates et de nombres), avec nos extracteurs JSON branchés dessus pour `ui.json` et `data/*.json` — comme
     Odoo, qui branche sur Babel son extracteur de vues XML ;
   - interface : **vue3-gettext** (fonctions de traduction, pluriels, contextes, relevé des `.vue` et `.ts`,
     compilation en JSON) ; dates et nombres par l'API `Intl` du navigateur.

**Ce qui ne change pas** : le texte français comme clé ; la langue de chaque utilisateur (compte, instance,
navigateur) et son choix depuis le menu du compte ; la traduction à la sortie des menus, du schéma et des
actions ; un catalogue par module ; les traductions déjà faites (reprises, pas refaites).

**Décision du plan de modularité qui change** : § 5.8, « chaque `.po` couvre aussi les textes Vue de son
module » devient « chaque module a son `.po`, là où il se trouve » : un module serveur
(`backend/app/modules/<module>/`) a celui de ses textes serveur, un module d'interface
(`frontend/src/modules/<module>/`, dossier miroir) celui de ses textes d'interface. Un module serveur sans
dossier d'interface (`base_school_french`…) n'a pas de `.po` d'interface.

**Règle absolue, comme pour la modularité** : en français, l'application reste strictement identique
(comparaison à la référence, `backend/tools/iso_reference.py`, captures comprises).

## 2. Pourquoi

| Besoin | Aujourd'hui | Après le chantier |
|---|---|---|
| Séparation serveur / interface | Le serveur range, relève et sert les textes de l'interface | Chacun ses catalogues et ses outils ; le serveur ne fournit à l'interface que la **langue** de l'utilisateur |
| Pluriels (« 1 élément », « 2 éléments ») | Contournés : « élément(s) », ou deux clés | `ngettext` (Babel) et `$ngettext` (vue3-gettext), règles de chaque langue lues dans l'en-tête du `.po` |
| Texte français légèrement modifié | Traduction perdue | Gardée, marquée « à relire » (`fuzzy`), des deux côtés |
| Même mot, deux sens (« Ouvrir » un menu, une session) | Impossible | Contextes : `pgettext` / `$pgettext` |
| Relevé des `.vue` | Expression régulière | Outil de vue3-gettext, qui lit gabarits et scripts |
| Dates, heures, durées, nombres | Écrits à la main à une dizaine d'endroits ; format des rapports traduit dans le `.po` | Une fonction par format et par côté ; français inchangé, autres langues au format standard (Babel, `Intl`), voir § 6 |
| Outils | Code maison, connu de nous seuls | Outils standard, connus des développeurs et des traducteurs |

**Coût** : deux dépendances (Babel côté serveur ; vue3-gettext côté interface, plus les utilitaires
**GNU gettext** sur les postes de développement, voir § 4) ; un marquage mécanique des libellés côté serveur ;
une conversion mécanique des appels et des paramètres côté interface ; un texte présent
des deux côtés (« Enregistrer ») traduit deux fois ; corriger une traduction de l'interface demande de
recompiler l'interface, comme toute modification du frontend (activer un module, lui, ne le demande toujours
pas).

## 3. Organisation des catalogues

| Côté | Fichiers | Relevé par | Utilisé par |
|---|---|---|---|
| Serveur, socle | `backend/app/core/i18n/<langue>.po` | Babel | `core/i18n` (`_()`, traduction à la sortie) |
| Serveur, module | `backend/app/modules/<module>/i18n/<langue>.po` | Babel + extracteurs JSON | idem |
| Interface, commun | `frontend/src/i18n/<langue>.po` | `vue-gettext-extract` | vue3-gettext |
| Interface, module | `frontend/src/modules/<module>/i18n/<langue>.po` (seulement les modules qui ont un dossier d'interface : aujourd'hui `timetable_base`, `timetable_solver`) | `vue-gettext-extract` | vue3-gettext, chargé à l'activation du module |

Les `.po` de l'interface sont compilés en JSON (`vue-gettext-compile`, un fichier par langue) ; le navigateur ne
télécharge que la langue de l'utilisateur, et pour un module, seulement s'il est activé — comme ses
composants. En français, rien n'est téléchargé.

La route `GET /api/ui/translations`, `core/i18n::frontend_messages` et la lecture des sources du frontend par
`extract` disparaissent. L'interface ne demande au serveur que la langue (`GET /api/ui/preferences`).

## 4. Ce que permet vue3-gettext

Bibliothèque de traduction pour Vue 3 au fonctionnement gettext (licence MIT, successeur de `vue-gettext`), où
le **texte source sert de clé**. Vérifié dans sa documentation (jshmrtn.github.io/vue3-gettext, décembre 2026) :

**Pendant l'exécution**

| Fonction | Usage | Exemple |
|---|---|---|
| `$gettext` | Texte simple | `$gettext('Enregistrer')` |
| `$ngettext` | Pluriel : la forme est choisie selon le nombre et la langue | `$ngettext('%{n} élément', '%{n} éléments', n, { n })` |
| `$pgettext` | Contexte : un même texte, deux sens, deux traductions | `$pgettext('menu', 'Ouvrir')` |
| `$npgettext` | Pluriel et contexte | |

- Dans un gabarit, ces fonctions sont disponibles directement ; dans un `<script setup>`,
  `const { $gettext } = useGettext()`.
- Paramètres : `%{nom}` (et non `{nom}` comme aujourd'hui).
- Les valeurs des paramètres ne sont **pas échappées** par la fonction (version 4, vérifié à l'étape 0) : dans
  `{{ }}`, Vue échappe le résultat une seule fois ; un rendu par `v-html` doit échapper lui-même ses paramètres.
- Configuration : `createGettext({ availableLanguages, defaultLanguage, translations })`, puis `app.use(…)`.
- Les traductions sont réactives : remplacer `translations` ou `current` met à jour l'affichage (vérifié à
  l'étape 0).

**Pendant le développement**

- `vue-gettext-extract` lit les `.vue` (gabarit et script), `.ts` et `.js`, produit un `.pot` et met à jour un
  `.po` par langue, avec rapprochement approximatif (`fuzzyMatching`) quand un texte change.
- `vue-gettext-compile` produit le JSON chargé par l'interface ; les entrées `fuzzy` et obsolètes n'y sont pas
  reprises.
- Les noms de fonctions reconnus sont configurables (`input.parserOptions.mapping`), dans `gettext.config.js` ;
  l'option `--config` des deux commandes permet un fichier de configuration par module.
- **Seul le relevé exige les utilitaires GNU gettext** (`msgmerge`, `msginit` ; `apt install gettext`, `brew
  install gettext`, WSL sous Windows) ; la compilation est écrite en JavaScript et n'en a pas besoin (vérifié à
  l'étape 0). Seuls les postes qui relèvent les textes en ont besoin.

Les points que la documentation ne précisait pas ont été vérifiés à l'étape 0, voir § 12.

**Pourquoi elle plutôt que vue-i18n**, standard de fait de l'écosystème Vue : vue-i18n raisonne par clés
(`menu.enregistrer`) et fichiers JSON ou YAML ; il obligerait à nommer chacun des quelque 800 textes de
l'interface, à sortir le français du code (moins lisible), à télécharger un catalogue complet même en français,
et à échapper `{ } @ $ |` dans les textes. vue3-gettext garde nos choix (texte français comme clé, `.po`) au prix
d'une communauté plus restreinte (voir les risques, § 9).

## 5. Les règles d'écriture, après le chantier

| Où | Comment | Pourquoi |
|---|---|---|
| Serveur, code exécuté pendant une requête | `_("Texte {param}", param=…)` | Traduit tout de suite, dans la langue de l'utilisateur |
| Serveur, texte évalué au chargement (libellés `info={"label": …}`, `__actions__`, `declare_setting`, constantes) | `N_("Texte")` | Évalué une seule fois, au démarrage, sans utilisateur : marqué pour le relevé, traduit à l'affichage (`_lt` chez Odoo, `gettext_lazy` chez Django) |
| Serveur, message d'exception fixe | `raise ValueError(_("Texte."))` | Relevé par Babel sans règle maison |
| Serveur, pluriel | `ngettext("{count} cours", "{count} cours", count, count=count)` | |
| Serveur, gabarits de rapports | `{{ _("Texte") }}`, `{{ ngettext(…) }}` | Extracteur Jinja |
| Serveur, `ui.json` et `data/*.json` | Rien à écrire | Nos extracteurs JSON, branchés sur Babel |
| Interface, gabarit | `{{ $gettext('Texte %{name}', { name }) }}` | |
| Interface, script | `const { $gettext } = useGettext()` | |
| Interface, pluriel | `$ngettext('%{n} élément', '%{n} éléments', n, { n })` | |
| Dates, heures, durées, nombres (les deux côtés) | `formatTime`, `formatDuration`, `formatDate`, `formatDateTime`, `formatNumber` (interface) ; `format_time`… (serveur) | Jamais de format écrit à la main, voir § 6 |

## 6. Dates, heures, durées et nombres

**Ce qui ne change jamais de format, dans aucune langue** — ce sont des données, pas de l'affichage :

- les échanges entre l'interface et le serveur : dates ISO (`2026-12-17`, `isoformat()`), heures en minutes
  depuis minuit ;
- les fichiers échangés avec l'administration, au format imposé : STS-web (horaires `HHMM`, dates ISO), SIECLE
  (`DATE_IMPORT` en `jj/mm/aaaa`) ;
- les noms de fichiers (`emploi-du-temps-2026-12-17.pdf`).

**Ce qui s'affiche, et suit la langue de l'utilisateur** (inventaire de décembre 2026) :

| Quoi | Aujourd'hui (français) | Où |
|---|---|---|
| Heure de la journée | `08h30`, `8h00 - 9h00` | Interface : `utils/date.ts`, `BaseGrid.vue`, options horaires des formulaires (`timetable_base/timetable.ts`), cartes et Fiche T (`CourseCard`, `CoursePopin`, `Sidebar`). Serveur : créneaux (« Lundi 08h30 », `timeslot.py`), rapports (`reports/timetable.py`) |
| Durée | `1h30`, `2h` | Interface : `utils/duration.ts`. Serveur : `time_utils.py::minutes_to_hours` |
| Date | `17/12/2026` | Interface : `PeriodTransitionManager.vue` (déjà par `locale()`) |
| Date et heure | « Édité le 17/12/2026 à 15h47 » | Rapports (`reports/base.py`, format traduit à la main dans le `.po`) |
| Nombre | Entiers presque partout (score, effectifs) ; quelques décimaux (poids pédagogique) | Formulaires, listes |

**Les règles :**

1. **Une seule fonction par type de format, de chaque côté**, au lieu de formats écrits à la main à une dizaine
   d'endroits : `formatTime`, `formatDuration`, `formatDate`, `formatDateTime`, `formatNumber` dans
   `frontend/src/utils/` (API `Intl` du navigateur) ; `format_time`, `format_duration`, `format_date`,
   `format_datetime`, `format_number` dans `core/i18n` (Babel). Toutes prennent la langue de l'utilisateur.
2. **Le français garde exactement ses conventions actuelles** (`08h30`, `1h30`, « 17/12/2026 à 15h47 »),
   écrites explicitement : les formats standard du français (CLDR) donneraient `08:30` ou « 17 déc. 2026,
   15:47 », un écart visible contraire à l'isofonctionnalité.
3. **Les autres langues prennent les formats standard** : `Intl` dans le navigateur, Babel sur le serveur (en
   anglais britannique : `08:30`, `17/12/2026, 15:47`, `1,234.5`).
4. **Les durées** n'ont pas de format standard compact équivalent à `1h30` (Babel : seulement approximatif,
   « 2 hours » ; `Intl.DurationFormat` : trop récent dans les navigateurs) : un modèle traduisible
   (`%{h}h%{m}` en français ; en anglais `1h 30m` ou `1:30`, à choisir).

**Limites connues** : les champs de date natifs du navigateur (`<input type="date">`) suivent la langue du
navigateur, pas celle de l'application (« jj/mm/aaaa » dans l'interface en anglais) ; le premier jour de la
semaine reste un réglage de l'établissement (`FIRST_DAY_OF_THE_WEEK`), indépendant de la langue.

## 7. Étapes

Chaque étape laisse l'application fonctionnelle, les tests au vert et la comparaison à la référence identique.

| Étape | Contenu | Terminé quand |
|---|---|---|
| **0. Vérifications** (prototype, rien de commité) | **Babel** : installation (venv, paquet Windows, taille) ; l'extracteur Jinja retrouve les `_()` des rapports ; brancher un extracteur JSON. **vue3-gettext** : version et activité (`npm view vue3-gettext version time`) ; un `.po` par module (une configuration par dossier, ou un script qui lance l'outil par dossier) ; chargement d'une langue à la demande et ajout du catalogue d'un module à son activation ; forme du JSON compilé ; échappement HTML des paramètres dans `{{ }}` (pas de double échappement d'un nom contenant `&` ou `<`) ; où compiler le JSON (versionné, ou à la compilation de l'interface, ce qui ajouterait GNU gettext à `install.sh` et au paquet Windows) | Chaque point vérifié, ou son contournement connu ; **accord de l'utilisateur pour les deux dépendances** |
| **1. Dépendances** | Babel dans `backend/requirements*.txt`, `desktop/requirements-windows.txt` ; vue3-gettext dans `frontend/package.json` ; GNU gettext documenté pour les développeurs qui relèvent les textes (pas dans `install.sh`, voir § 12) ; données CLDR de Babel réduites au français et à l'anglais dans le paquet Windows | Installation et mise à jour passent sur Linux et Windows |
| **2. Serveur : marquage** | Script : `N_()` sur les libellés écrits dans les dictionnaires et `declare_setting` ; `_()` sur les messages fixes d'exception. Textes inchangés | Le relevé actuel trouve exactement les mêmes textes serveur qu'avant ; référence identique |
| **3. Serveur : relevé par Babel** | `core/i18n/po.py` remplacé par `babel.messages.pofile` ; `extract` garde sa commande et la règle « un `.po` par module », délègue à Babel (Python `_`, `N_`, `ngettext` ; Jinja ; nos extracteurs JSON) et fusionne par `Catalog.update`. Il ne lit plus le frontend | Les `.po` serveur gardent tous leurs textes et traductions ; un texte modifié pour essai garde sa traduction, en `fuzzy` |
| **4. Interface : vue3-gettext** | `createGettext` dans `main.ts`, langue fournie par `GET /api/ui/preferences` avant le montage (comme aujourd'hui) ; script de conversion : `_t(` → `$gettext(` (gabarits) et `useGettext()` (scripts), `{nom}` → `%{nom}` ; `i18n.ts` réduit au choix de la langue et à `locale()` | Rendu français identique ; vue-tsc et vitest au vert |
| **5. Interface : catalogues séparés** | Script : les entrées des `.po` serveur dont les références pointent vers `frontend/` passent dans les `.po` de l'interface (commun ou module), paramètres convertis, traductions gardées ; `vue-gettext-extract` et `vue-gettext-compile` prennent le relais ; chargement du catalogue d'un module à son activation ; suppression de `GET /api/ui/translations`, de `frontend_messages` et de la partie frontend d'`extract` | Aucun texte serveur dans les `.po` de l'interface, aucun texte d'interface dans ceux du serveur ; aucune traduction perdue (comptes avant / après) ; anglais vérifié dans le navigateur |
| **6. Pluriels** | Serveur : `ngettext` dans `core/i18n` (règle de la langue, en-tête du `.po`). Interface : `$ngettext`. Remplacement des contournements (« (s) », clés doublées : pagination, sélections, comptes) | Français identique ; en anglais « 1 item », « 2 items » ; tests des deux côtés |
| **7. Formats** | Fonctions de format des deux côtés (§ 6) ; tous les formats écrits à la main de l'inventaire passent par elles (l'entrée `%d/%m/%Y à %Hh%M` disparaît du `.po`) ; choix du format anglais des durées ; échanges et fichiers administratifs inchangés | Plus aucun format d'affichage écrit à la main (recherche dans le code) ; français identique à la référence ; en anglais, heures `08:30`, dates et nombres au format britannique, vérifiés dans le navigateur et dans un rapport ; exports STS et SIECLE identiques ; tests des fonctions de format dans les deux langues |
| **8. Documentation** | architecture.md § 28.L (catalogues séparés, outils, règles d'écriture) ; plan de modularité § 5.8 (décision modifiée) ; `superadmin_doc.md` (dépendances, GNU gettext pour les développeurs) ; ce document archivé dans `specs/archive/` | Relu |

## 8. Vérifications, à chaque étape

- **Rien de perdu** : textes relevés et entrées traduites, par fichier, avant et après
  (`python -m backend.app.core.i18n stats`, et l'équivalent côté interface).
- **Français identique** : comparaison à la référence du lot 0, captures comprises.
- **Anglais** : vérification dans le navigateur (écrans, un rapport, un message d'erreur), sur une copie de base.
- **Tests** : `backend/tests/test_i18n.py` (pluriels, formats, fusion `fuzzy`) ; tests frontend du choix de
  langue et du chargement des catalogues de module.
- **Performances** : en français, côté serveur, chaque fonction de traduction s'arrête immédiatement (mesuré au
  lot 9 : quelques dixièmes de microseconde) ; côté interface, aucun catalogue téléchargé. À garder ainsi.

## 9. Risques

| Risque | Parade |
|---|---|
| Le relevé de vue3-gettext n'est pas une vraie analyse syntaxique : une chaîne contenant une virgule suivie d'un guillemet (`"a,"`, même dans un commentaire) lui fait sauter le texte suivant ; une concaténation (`'a' + 'b'`) donne un texte tronqué (étape 0 : 3 textes sur 489 manqués, sans message) | Test frontend de contrôle : relevé par un vrai analyseur (`vue/compiler-sfc` et `typescript`, déjà présents) des premiers arguments littéraux de `$gettext`…, qui doivent tous figurer dans le `.pot` ; défaut à signaler au projet vue3-gettext |
| `msginit` (création d'un `.po` absent) recopie, pour l'anglais, chaque texte français comme traduction, et échoue au premier lancement | Ne jamais le laisser créer un `.po` : nos scripts créent les fichiers (étape 5, et toute nouvelle langue) |
| vue3-gettext a une communauté restreinte (de l'ordre d'une centaine d'étoiles sur GitHub) et pourrait être abandonnée | Le format reste le `.po` standard : en cas d'abandon, un petit chargeur maison des JSON compilés (ou vue-i18n alimenté par les `.po`) le remplace sans toucher aux traductions |
| Un catalogue par module n'est pas prévu par vue3-gettext | Vérifié à l'étape 0 ; à défaut, un script lance l'extraction et la compilation dossier par dossier |
| GNU gettext obligatoire pour le relevé côté interface (Windows : WSL) | Limité aux postes qui relèvent les textes : la compilation n'en a pas besoin (étape 0) |
| Échappement HTML des paramètres | Vérifié à l'étape 0 : pas de double échappement dans `{{ }}` ; paramètres non échappés en `v-html` (aucun usage aujourd'hui) ; un test le garde |
| La conversion des appels change un texte par erreur | Scripts mécaniques, comparaison des listes de textes, comparaison à la référence |
| Poids du paquet Windows (Babel et ses données CLDR) | Mesuré à l'étape 0 : 36 Mo, ramenés à 1,1 Mo en ne gardant que le français et l'anglais (voir § 12) |

## 10. Hors périmètre

- Les textes français **enregistrés en base** par l'application (nom d'un cours composé) : point ouvert du lot 9.
- La **langue du destinataire** des documents (lot 11 du plan de modularité).
- La **relecture humaine** des traductions anglaises produites automatiquement au lot 9.
- Changer de langue sans recharger la page.
- Un sélecteur de date propre à l'application, pour que les champs de date suivent la langue de l'application
  plutôt que celle du navigateur.

## 11. Avancement

| Étape | État | Notes |
|---|---|---|
| 0. Vérifications | Fait (18 décembre 2026) | Résultats au § 12 |
| 1. Dépendances | Fait (18 décembre 2026) | Accord donné le 18 décembre 2026. Babel 2.19 ; vue3-gettext 4.0.1 et `pofile` (lecture des `.po` à la compilation de l'interface) ; `package-lock.json` complété sans perdre les variantes des autres plateformes ; paquet Windows : données CLDR réduites à 3,2 Mo |
| 2. Serveur : marquage | Fait (18 décembre 2026) | 1 043 `N_()` et 189 `_()` dans 137 fichiers, par script (arbre syntaxique). Relevé maison identique avant / après ; Babel retrouve désormais les 1 522 textes serveur. Manifestes non marqués (lus par `ast.literal_eval`) : extracteur dédié à l'étape 3. Trois fonctions qui utilisaient `_` comme variable jetable, renommée |
| 3. Serveur : relevé par Babel | Fait (18 décembre 2026) | `po.py` supprimé ; `extract` délègue à Babel (Python, Jinja, nos extracteurs `ui.json`, `data/*.json` et `__manifest__.py` dans `core/i18n/extractors.py`) et fusionne par `Catalog.update`. Contenu des 7 catalogues identique (mise en forme Babel, références JSON avec leur ligne) ; 4 textes de l'impression jamais relevés, traduits. La partie interface d'`extract` reste jusqu'à l'étape 5. Nouveau test : catalogues à jour |
| 4. Interface : vue3-gettext | Fait (18 décembre 2026) | 581 appels `_t(` → `$gettext(` dans 54 fichiers (script), paramètres `%{nom}` ; `createGettext` dans `i18n.ts`, installé dans `main.ts` ; les fonctions s'importent de `i18n.ts` (scripts) ou s'emploient directement (gabarits). Transition : les catalogues servis par le serveur gardent `{nom}`, convertis au chargement. TypeScript vérifie désormais les paramètres (un oubli trouvé : valeur `null`) ; anglais vérifié dans le navigateur |
| 5. Interface : catalogues séparés | Fait (18 décembre 2026) | `frontend/src/i18n/en.po` (334 textes), `modules/timetable_base/i18n/en.po` (116), `modules/timetable_solver/i18n/en.po` (38), relevés par `npm run i18n:extract` (vue-gettext-extract, une configuration par catalogue) ; compilés par un greffon Vite aux règles de `vue-gettext-compile` (test d'égalité), un fichier par langue et par module ; catalogue d'un module chargé à son activation. `GET /api/ui/translations` remplacée par `GET /api/ui/language` (langue seule, avant la connexion). Aucune traduction perdue : 1 180 textes serveur et 483 textes d'interface comptés avant / après. Les 3 textes que l'outil sautait sont retrouvés (deux constructions réécrites) ; test de contrôle par un vrai analyseur |
| 6. Pluriels | Fait (18 décembre 2026) | Serveur : `ngettext`, `pgettext`, `npgettext` dans `core/i18n` (règle du pluriel lue dans l'en-tête de chaque `.po` ; sans traduction, règle du français) et `ngettext` dans les gabarits ; 3 textes convertis. Interface : 10 textes passés à `$ngettext`. **Français identique** : les deux formes françaises reprennent le texte actuel (« séance(s) ») ; les vraies formes françaises (« 1 séance », « 2 séances ») sont un changement visible, proposé à l'utilisateur. Défaut latent du lot 9 corrigé : blocage quand un module, importé pendant le chargement d'un catalogue, traduit un texte |
| 7. Formats | Fait (18 décembre 2026) | `frontend/src/utils/format.ts` et `core/i18n` (`format_time`, `format_duration`, `format_date`, `format_datetime`, `format_number`) ; 13 formats écrits à la main remplacés (en-têtes de la grille, cartes et fiche T, options horaires des formulaires, champs heure et durée, options de durée, transition de période, nom des créneaux, rapports, date d'édition, message du pas horaire ; une copie inutilisée supprimée dans `Sidebar.vue`) ; totaux des listes et du pivot passés par `formatNumber` ; l'entrée `%d/%m/%Y à %Hh%M` a quitté le `.po`. Anglais : « 08:30 », « 17/12/2026, 15:47 », « 1,234.5 », durées « 1h30 » (« 1h 30m » au départ ; « 1h30 » choisi par l'utilisateur le 18 décembre 2026). Français : nombres bruts, comme avant. Restent volontairement fixes : nom de répartition enregistré en base, noms de fichiers, SIECLE |
| 8. Documentation | Fait (18 décembre 2026) | architecture.md § 28.L réécrit ; plan de modularité § 5.8 ; spec.md (formats et pluriels dans une autre langue) ; superadmin_doc.md (GNU gettext, développeurs) ; ce document archivé |

## 12. Résultats de l'étape 0 (18 décembre 2026)

Prototype dans un dossier temporaire, sans rien installer ni modifier dans le projet : Babel 2.19.0 installé à
part, vue3-gettext 4.0.1 dans un projet npm jetable, GNU gettext 0.23.2 extrait du paquet Ubuntu sans
installation système. Les relevés lisent les vrais sources du projet, en lecture seule.

**Babel (serveur)**

| Point | Résultat |
|---|---|
| Paquet | 2.19.0, licence BSD, sans dépendance ; Python pur (`py3-none-any`), donc installable tel quel pour Windows |
| Taille | 36 Mo, dont 34 Mo de données CLDR (`babel/locale-data` : un fichier par langue et variante, 1 149 en tout — noms des mois et des jours, formats de dates et de nombres, règles de pluriel, noms de pays et de monnaies). En ne gardant que `root`, `fr*`, `en*` et `global.dat` : 1,1 Mo. Babel charge un fichier par langue utilisée, à la demande : l'élagage du paquet Windows est sans risque tant que les langues proposées y restent |
| Relevé Python (`_`, `gettext`, `N_`, `ngettext`) | Identique au relevé actuel pour les appels : 116 couples (fichier, texte) |
| Gabarits Jinja (`jinja2.ext:babel_extract`) | Les 5 textes des rapports retrouvés |
| Extracteurs JSON branchés (`module:fonction` dans la table des méthodes) | `ui.json` et `data/*.json` : 281 couples, identiques au relevé actuel |
| Bilan du relevé | 402 couples relevés par Babel = 402 du relevé actuel pour ces sources, rien en plus ni en moins, en 5 s. Restent **1 120 couples (137 fichiers)** que seul notre relevé trouve aujourd'hui — libellés de dictionnaires, `declare_setting`, messages d'exception : c'est l'étendue du marquage de l'étape 2 |
| Lecture des `.po` | Les 7 catalogues relus par Babel donnent exactement les mêmes entrées (texte, traduction, `fuzzy`) que notre lecteur |
| Écriture | Contenu identique après réécriture ; la mise en forme change une fois (en-tête complété, références sur plusieurs lignes) : diff de mise en forme attendu à l'étape 3 |
| Fusion | Un texte modifié (« du solveur » → « du moteur ») garde sa traduction, marquée `fuzzy` |
| Pluriels | Lus dans l'en-tête (`nplurals=2; plural=(n != 1)` en anglais). Le français de CLDR a 3 formes (« 1 000 000 de cours ») : sans effet, le français étant la langue source sans catalogue |
| Formats | `en_GB` : « 17/12/2026, 15:47 », « 1,234.5 » ; 9 ms au premier appel (chargement des données), 4 µs ensuite. Import de `babel.dates` : 11 ms, une fois |

**vue3-gettext (interface)**

| Point | Résultat |
|---|---|
| Version et activité | 4.0.1 (16 juin 2026) ; 4.0.0 le 4 juin 2026 après deux ans de préversions ; licence MIT ; 4 dépendances (`pofile`, `glob`, `lilconfig`, `command-line-args`) ; 2,6 Mo installé, seule la partie exécution part dans l'interface |
| Un `.po` par module | Oui : un fichier de configuration par dossier, passé par `--config` (essayé avec le commun et les deux modules d'interface) |
| Relevé, comparé au relevé actuel des `_t(` | Commun 333 / 335, `timetable_base` 115 / 116, `timetable_solver` 38 / 38. Les 3 manqués viennent d'un défaut de l'outil, voir § 9 et ci-dessous |
| Chargement d'une langue à la demande | Oui : `translations` et `current` sont modifiables après la création, et l'affichage suit |
| Catalogue d'un module ajouté à son activation | Oui : fusion des objets puis réaffectation de `translations` ; les textes du module apparaissent, ceux du commun restent (371 entrées) |
| Forme du JSON compilé | `{"en": {"texte": "traduction"}}` ; pluriel : liste des formes ; contexte : `{contexte: traduction}`. Un fichier par langue (`splitJson`) ou un fichier pour toutes. Les entrées `fuzzy` sont écartées. Catalogue commun : 19 ko, 7 ko compressé |
| Échappement HTML | La version 4 n'échappe pas les paramètres (contrairement à ce qu'indiquait la documentation) : un nom « R&D <b> » s'affiche correctement dans `{{ }}`, sans double échappement. En `v-html`, rien n'échappe : à proscrire avec des paramètres (aucun cas aujourd'hui ; `BaseTooltip` affiche une aide du serveur) |
| Français sans catalogue | Texte source et paramètres rendus ; avec `sourceCodeLanguage: 'fr'`, « 0 élément », « 2 éléments » |
| GNU gettext | Nécessaire au relevé seulement (`msgmerge`, `msginit`), pas à la compilation |

**Défauts trouvés dans le relevé de vue3-gettext**, sans aucun message d'avertissement :

- l'outil découpe le texte sans vraie analyse syntaxique et ne reconnaît une chaîne qu'après `(` ou `,` ; une
  virgule suivie d'un guillemet à l'intérieur d'une autre chaîne ou d'un commentaire (`"a,"`, le commentaire
  `"data:...;base64,"` d'`AdminConsole.vue`) le désynchronise, et le texte suivant est perdu ;
- `$gettext('a' + 'b')` est relevé « a » ;
- `msginit` recopie le texte français comme traduction anglaise à la création d'un `.po`.

Parades retenues (§ 9) : un test de contrôle par un vrai analyseur, nos scripts qui créent les `.po`, et un
signalement au projet.

**Décision proposée : où compiler le JSON.** À la compilation de l'interface (`npm run build`, et au démarrage du
serveur de développement), puisque la compilation n'exige pas GNU gettext : rien à ajouter à `install.sh` ni au
paquet Windows, et pas de fichier produit à versionner. GNU gettext n'est demandé qu'aux développeurs qui relèvent
les textes.

**Non essayé, mécanisme standard** : le découpage par Vite des JSON par langue et par module
(`import.meta.glob`, import dynamique), à mettre en place à l'étape 5.

**Reste pour passer à l'étape 1** : l'accord de l'utilisateur pour les deux dépendances (Babel côté serveur,
vue3-gettext côté interface) et pour GNU gettext sur les postes de développement.

## 13. Bilan (18 décembre 2026)

Étapes 1 à 8 faites en une journée, un commit par étape, chacune vérifiée : suites de tests serveur et
interface au vert (hors un test du solveur connu pour échouer sous charge, qui passe seul), et
comparaison à la référence : aucun écart en dehors des captures d'écran avec l'enregistrement fait juste
avant le chantier (commit de l'étape 1), captures dans la tolérance de l'outil, mêmes messages de
console. Les seuls écarts avec la référence du lot 0 sont les 7 rapports d'emploi du temps refaits par
le chantier de l'impression (commit `2ee8540`), présents à l'identique avant ce chantier.

**Écarts par rapport au plan, et pourquoi**

| Plan | Réalisé | Pourquoi |
|---|---|---|
| `vue-gettext-compile` produit le JSON | Greffon Vite (`vite-plugin-po.ts`), mêmes règles, test d'égalité avec la commande | La commande n'exporte pas sa fonction et écrit des fichiers à produire avant chaque compilation ; le greffon compile à la volée, sans fichier intermédiaire ni outil supplémentaire |
| « L'interface ne demande au serveur que la langue (`GET /api/ui/preferences`) » | `GET /api/ui/language` en plus, publique | Avant la connexion, il n'y a pas d'utilisateur : la langue du navigateur et celle de l'instance restent connues du seul serveur |
| Étape 3 : `extract` ne lit plus le frontend | Retiré à l'étape 5 | Les textes d'interface devaient rester dans les `.po` du serveur jusqu'à leur déménagement, sous peine de perdre leurs traductions |
| Nombres au format standard dans toutes les langues | Français : chiffres bruts, comme aujourd'hui | « 1 234,5 » serait un écart visible |
| Pluriels : remplacement des « (s) » | Fait, mais les deux formes françaises reprennent le texte actuel | Isofonctionnalité ; décision de l'utilisateur (18 décembre 2026) : garder « (s) » en français |

**Défauts trouvés en chemin**

- *vue3-gettext* : relevé sans vraie analyse syntaxique (textes sautés sans prévenir, concaténation
  tronquée) ; `msginit` recopie le français comme traduction anglaise. Parades : test de contrôle par un
  vrai analyseur, création des `.po` par notre script, deux constructions réécrites. À signaler au
  projet vue3-gettext.
- *Lot 9* : blocage quand un catalogue se charge avant les modules et qu'un module, importé à ce
  moment, traduit un texte (noms des jours calculés à l'import). Corrigé et testé.
- *Marquage* : trois fonctions utilisaient `_` comme variable jetable, ce qui aurait rendu `_()`
  inutilisable en leur sein (`UnboundLocalError`) ; renommées. Les manifestes, lus par
  `ast.literal_eval`, ne peuvent pas porter `N_()` : extracteur dédié.

**Décisions laissées à l'utilisateur**

- ~~Écrire les vraies formes françaises des 13 pluriels convertis (« 1 séance », « 2 séances »)~~ :
  **décidé le 18 décembre 2026, on garde « (s) »** en français ; seules les autres langues accordent.
- ~~Format anglais des durées~~ : **décidé le 18 décembre 2026, « 1h30 »** (comme en français, sans « m »).
- Relecture humaine des traductions anglaises (inchangé depuis le lot 9).
