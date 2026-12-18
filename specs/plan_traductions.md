# Plan : catalogues de traduction séparés, Babel côté serveur, vue3-gettext côté interface

Document de suivi du chantier (voir AGENTS.md). Point de départ : les traductions livrées au lot 9 du
[plan de modularité](plan_modularite.md) (§ 5.8, et [architecture.md § 28.L](architecture.md)).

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
- Les valeurs des paramètres sont **échappées pour le HTML par défaut** ; on peut le désactiver pour un rendu
  par `v-html`.
- Configuration : `createGettext({ availableLanguages, defaultLanguage, translations })`, puis `app.use(…)`.
- Les traductions sont annoncées comme réactives ; le mécanisme de changement de langue sans rechargement n'est
  pas décrit (nous rechargeons de toute façon la page).

**Pendant le développement**

- `vue-gettext-extract` lit les `.vue` (gabarit et script), `.ts` et `.js`, produit un `.pot` et met à jour un
  `.po` par langue, avec rapprochement approximatif (`fuzzyMatching`) quand un texte change.
- `vue-gettext-compile` produit le JSON chargé par l'interface ; les entrées `fuzzy` et obsolètes n'y sont pas
  reprises.
- Les noms de fonctions reconnus sont configurables (`input.parserOptions.mapping`), dans `gettext.config.js`.
- **Ces commandes exigent les utilitaires GNU gettext** sur la machine (`apt install gettext`, `brew install
  gettext`, WSL sous Windows). Seuls les postes qui relèvent ou compilent les traductions en ont besoin, pas les
  serveurs qui exécutent l'application — si le JSON compilé est versionné ou produit à la compilation de
  l'interface (à trancher à l'étape 0).

**Non documenté** (à vérifier à l'étape 0) : plusieurs catalogues (un par module) et leur fusion à l'exécution ;
le chargement d'une langue à la demande ; la forme exacte du JSON compilé ; le traitement des arguments qui ne
sont pas des littéraux.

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
| **1. Dépendances** | Babel dans `backend/requirements*.txt`, `desktop/requirements-windows.txt` ; vue3-gettext dans `frontend/package.json` ; GNU gettext documenté pour les développeurs (et, selon l'étape 0, dans `install.sh`) | Installation et mise à jour passent sur Linux et Windows |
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
| vue3-gettext a une communauté restreinte (de l'ordre d'une centaine d'étoiles sur GitHub) et pourrait être abandonnée | Le format reste le `.po` standard : en cas d'abandon, un petit chargeur maison des JSON compilés (ou vue-i18n alimenté par les `.po`) le remplace sans toucher aux traductions |
| Un catalogue par module n'est pas prévu par vue3-gettext | Vérifié à l'étape 0 ; à défaut, un script lance l'extraction et la compilation dossier par dossier |
| GNU gettext obligatoire pour les outils de l'interface (Windows : WSL) | Limité aux postes de développement si le JSON compilé est versionné (étape 0) |
| Double échappement HTML des paramètres | Vérifié à l'étape 0, avec un test |
| La conversion des appels change un texte par erreur | Scripts mécaniques, comparaison des listes de textes, comparaison à la référence |
| Poids du paquet Windows (Babel et ses données CLDR) | Mesuré à l'étape 0 |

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
| 0. Vérifications | Non commencé | |
| 1. Dépendances | Non commencé | Demande l'accord de l'utilisateur |
| 2. Serveur : marquage | Non commencé | |
| 3. Serveur : relevé par Babel | Non commencé | |
| 4. Interface : vue3-gettext | Non commencé | |
| 5. Interface : catalogues séparés | Non commencé | |
| 6. Pluriels | Non commencé | |
| 7. Formats | Non commencé | |
| 8. Documentation | Non commencé | |
