# Brancher Klepsydrix sur un LLM — synthèse de la réflexion

*Statut : réflexion, non décidée. Rien n'est implémenté ni planifié. Quand le sujet sera lancé, ce
document servira de point de départ à la spécification ; ses conclusions durables iront alors dans
`spec.md` et `architecture.md`, et il rejoindra `archive/`.*

## 1. Objectif

Permettre à l'utilisateur de travailler avec Klepsydrix en langage naturel : poser des questions sur
ses données ou sur le fonctionnement du logiciel, et faire exécuter des actions (créer une
contrainte, modifier un cours, lancer un calcul…) par un modèle de langage (LLM) qui agit à sa
place, comme il le ferait lui-même dans l'interface.

## 2. Accès aux données : le LLM agit avec les droits de l'utilisateur

**Le LLM peut lire et modifier tout ce que l'utilisateur connecté peut lire et modifier, et rien
d'autre.** Il n'a pas de droits propres : il agit au nom de l'utilisateur, dans la même session.

Conséquences :

- **Toutes les données de la base sont concernées**, en lecture comme en écriture, dans la limite
  des droits de l'utilisateur. Aucune liste blanche d'objets « autorisés au LLM » n'est à
  maintenir.
- **Le multi-établissement ne pose pas de problème particulier.** Un utilisateur rattaché à
  plusieurs établissements y accède par le LLM comme par l'interface ; un utilisateur rattaché à un
  seul n'en voit pas d'autre. Le cloisonnement est celui des droits (`architecture.md` §18), il n'y
  a rien à ajouter pour le LLM.
- **Les règles métier s'appliquent à l'identique.** Une modification demandée par le LLM passe par
  les mêmes validations qu'une saisie manuelle : en particulier, un emploi du temps ne peut jamais
  être enregistré avec un chevauchement strict sur une ressource. Les champs d'audit
  (`write_user_id`…) désignent l'utilisateur connecté.

Mécanisme : les outils mis à disposition du LLM (*tool calling*) s'exécutent **dans le navigateur
de l'utilisateur**, et lisent les données par le même chemin que les écrans : le cache de
l'interface, qui interroge **l'API existante** — le CRUD générique et les méthodes RPC
(`architecture.md` §5) — avec la session de l'utilisateur et donc ses contrôles d'accès
(`requires_access`, règles d'enregistrement). C'est ce qui garantit que les droits sont respectés
sans les réécrire (§6). Il en découle une seule interdiction : **le LLM ne génère jamais de SQL**,
car une requête directe contournerait ces contrôles.

Le CRUD générique ayant une forme commune à tous les modèles, les outils sont produits
génériquement à partir du schéma publié (lister, décrire, rechercher, lire), plutôt qu'écrits un par
un. Un module qui ajoute un modèle le rend ainsi accessible au LLM sans travail supplémentaire.

**Première étape : lecture seule.** Les outils ne font d'abord que lire. Pour une modification, le
LLM explique la marche à suivre et donne un lien vers l'écran où l'utilisateur la fera lui-même
(§6.F). Les outils d'écriture viendront ensuite, avec une confirmation à l'écran (§9).

## 3. Confidentialité (RGPD)

La base contient des données d'élèves mineurs et de personnels. Envoyer ces données à un service
en ligne relève du délégué à la protection des données de l'établissement et de la doctrine
ministérielle, pas d'un simple choix technique. D'où trois règles :

- les fournisseurs **souverains** sont recommandés : Albert, la plateforme de la DINUM, pour les
  établissements qui y ont accès, ou un modèle local (§4) ;
- le recours à un **service commercial** est un choix explicite de l'administrateur, signalé par un
  avertissement dans l'interface ;
- les données transmises au modèle sont **minimisées** : seuls les champs utiles à la question, et
  noms d'élèves pseudonymisés quand c'est possible.

## 4. Fournisseurs de modèles

Klepsydrix prend en charge une **liste courte de fournisseurs**, testés et documentés, plutôt que
« n'importe quel service compatible OpenAI ». Sinon chaque combinaison exotique devient une demande
de support, ce qui est le vrai coût de cette fonctionnalité pour un projet open source sans revenus.

### A. Albert (DINUM) — fournisseur mis en avant

Albert API est la plateforme d'inférence interministérielle de la DINUM. Klepsydrix la met en avant
comme **fournisseur recommandé** pour les établissements publics : elle répond d'emblée à la
question du RGPD, sans infrastructure à monter. Caractéristiques relevées dans sa documentation
(guides.ia.numerique.gouv.fr, consultée le 2026-12-19) :

- **Compatible OpenAI** : adresse `https://albert.api.etalab.gouv.fr/v1`, clé passée en jeton
  Bearer. Le client prévu pour les autres fournisseurs fonctionne tel quel.
- **Appel d'outils pris en charge** (*function calling*) par plusieurs modèles, dont `gpt-oss-120b`
  et `gemma-4-31b-it` : c'est la condition de tout le §2.
- **Hébergement** sur des infrastructures publiques (Outscale certifié SecNumCloud, Nubo de la
  DGFIP), sans appel à un fournisseur de modèle externe.
- **Aucune conservation des contenus** (*zero data retention*) : ni les questions, ni les réponses
  ne sont stockées ; seules des métadonnées techniques le sont (horodatage, modèle, nombre de
  jetons…). La DINUM agit comme sous-traitant au sens de l'article 28 du RGPD.
- **Modèles à poids ouverts**, désignés par des alias stables (`openweight-small`,
  `openweight-medium`, `openweight-large`…). Klepsydrix configure un alias plutôt qu'un nom de
  modèle, pour survivre aux remplacements de modèles décidés par la DINUM.
- **Logiciel ouvert** : la passerelle, OpenGateLLM, est publiée par Etalab.
- **Embeddings disponibles** (`bge-m3`, multilingue), utiles si la recherche documentaire devait un
  jour passer au sémantique (§6.H).

Points à surveiller, qui conditionnent son usage :

- **Éligibilité** : l'accès est ouvert aux agents de l'État et aux organismes sous sa tutelle, par
  ProConnect. La documentation ne tranche pas explicitement le cas des personnels des établissements
  scolaires, ni celui des collectivités ; les établissements privés n'y ont pas accès.
- **Accès en expérimentation gratuit, avec des quotas par compte utilisateur** (de l'ordre de
  1 000 requêtes par jour sur le grand modèle). Une clé unique pour toute l'instance épuiserait vite
  ce quota : d'où une clé par base (§5), et au besoin une demande de passage en production.
- **L'éditeur ne peut pas l'obtenir pour ses utilisateurs** : un acteur privé n'a droit qu'à un
  accès d'essai limité. C'est donc bien l'établissement (ou l'académie) qui apporte sa clé.

### B. Modèle local

Ollama, ou tout serveur compatible OpenAI, hébergé par l'établissement, l'académie ou sur le
serveur de l'instance. C'est l'option des établissements qui n'ont pas accès à Albert et refusent un
service commercial. Elle demande une machine capable de faire tourner un modèle qui gère l'appel
d'outils.

### C. Services commerciaux

Un ou deux services en ligne testés, en option explicite, avec l'avertissement RGPD du §3.

## 5. Configuration

**Chaque base apporte son modèle (BYOK).** L'éditeur ne paie rien. Le branchement passe par une
interface compatible OpenAI, commune aux trois familles de fournisseurs, et se règle **base par
base**, par trois paramètres système :

| Clé | Contenu | Exemple (Albert) |
|---|---|---|
| `LLM_ENDPOINT` | Adresse du service, jusqu'à `/v1` | `https://albert.api.etalab.gouv.fr/v1` |
| `LLM_API_KEY` | Clé d'accès, envoyée en jeton Bearer | — |
| `LLM_MODEL` | Nom ou alias du modèle | `openweight-large` |

Pourquoi des paramètres système plutôt que `instance.yaml` :

- **chaque base a son fournisseur et sa clé.** Les quotas d'Albert étant fixés par compte
  utilisateur (§4.A), une clé commune à toute l'instance serait vite épuisée ; et c'est
  l'établissement, pas l'hébergeur de l'instance, qui obtient la clé et répond de son usage au
  regard du RGPD ;
- **le réglage relève de l'administrateur de l'établissement**, depuis l'écran « Paramètres
  système », sans intervention sur le serveur ni redémarrage ;
- **la configuration suit la base** : sauvegardée, restaurée ou déplacée avec elle.

Les trois clés sont déclarées par le module `llm_base` avec `declare_setting` (`architecture.md` §28.I) :
elles n'existent que dans les bases où le module est chargé. Une base neuve reçoit `LLM_ENDPOINT` et
`LLM_MODEL` préremplis pour Albert et une clé vide ; tant que la clé est vide, l'assistant est
désactivé et l'interface explique comment l'obtenir.

**La clé est un secret.** `LLM_API_KEY` est déclarée avec `secret=True` (mécanisme du socle,
`architecture.md` §28.I) : l'API ne la renvoie jamais en clair, seulement un masque (`••••` suivi des
4 derniers caractères) ; l'écran propose une saisie masquée pour la remplacer ou l'effacer ; seul le
groupe Admin peut la modifier ; le code du module la lit en clair côté serveur.

**Un module optionnel.** La fonctionnalité forme un module à part, `llm_base` (§6.A), que
l'administrateur charge ou non. Une instance qui n'en veut pas n'embarque ni le code, ni les
paramètres, ni l'avertissement RGPD.

## 6. Architecture logicielle

### A. Deux modules miroirs `llm_base`

Comme `timetable_solver`, la fonctionnalité forme un module backend et un module frontend du même
nom (`architecture.md` §28) :

- **backend** `backend/app/modules/llm_base/` : les trois paramètres système, le relais vers le
  fournisseur, l'état de la configuration, la recherche documentaire, le groupe de droits ;
- **frontend** `frontend/src/modules/llm_base/`, déclaré par le manifeste backend
  (`"frontend_depends": ["llm_base"]`) : le panneau de chat, le harnais qui exécute les outils, les
  outils génériques.

`llm_base` ne dépend que du socle : il ne connaît aucun objet métier.

**Pas de module de liaison `llm_*` par module métier.** Les outils propres à l'emploi du temps
(§6.E) sont déclarés par les modules qui possèdent les données, sans qu'ils dépendent de `llm_base` :

- le point d'extension `llmTools` est défini **dans le socle** (`modules/registry.ts`), à côté de
  `overlays`, `panels` et des branchements `AppHooks`, et non dans `llm_base`. C'est le principe de
  `fetchHeatmap` : le socle définit le contrat, un module le remplit, un autre s'en sert ;
- un module métier y déclare ses outils dans un fichier chargé à la demande :

  ```ts
  // frontend/src/modules/timetable_base/index.ts
  export default {
    overlays: { … },
    llmTools: () => import('./llmTools'),   // téléchargé seulement si llm_base le demande
  } satisfies FrontendModuleDefinition;
  ```

- `llm_base` rassemble les outils de tous les modules actifs dans la base ; sans lui, le fichier
  `llmTools` d'un module n'est jamais téléchargé ;
- aucun module métier n'importe `llm_base` : la règle d'architecture testée
  (`test_architecture.py::test_modules_import_only_their_dependencies`) reste respectée ;
- côté serveur, si un outil a besoin d'une donnée calculée, le module métier l'expose par une route
  ou une méthode RPC de lecture ordinaire, utile aussi à l'interface, toujours sans dépendre de
  `llm_base`.

Un module `llm_*` n'aurait de sens que pour une fonctionnalité qui n'existe que pour le LLM et pèse
lourd, par exemple les futurs outils d'écriture de l'emploi du temps et leurs écrans de
confirmation. Il faudrait alors un mécanisme d'installation automatique d'un module dès que tous ses
prérequis sont chargés (l'`auto_install` d'Odoo), que le gestionnaire de modules n'a pas
aujourd'hui ; sans lui, l'administrateur devrait penser à charger le module de liaison à la main.

```mermaid
flowchart LR
    U[Utilisateur] --> P[Panneau de chat<br/>llm_base front]
    P --> H[Harnais<br/>boucle d'outils]
    H -->|messages + outils| R[Relais /api/llm/chat<br/>llm_base back]
    R -->|clé secrète| F[Fournisseur LLM<br/>Albert…]
    H -->|outil de lecture| C[Cache de l'interface<br/>TanStack Query]
    C -->|si périmé| A[API générique<br/>droits de l'utilisateur]
    H -->|search_documentation| D[/api/llm/docs/search]
```

### B. Backend : relais, état, documentation

**Le navigateur n'appelle jamais le fournisseur directement.** Il faudrait sinon lui remettre la
clé, que le socle prend justement soin de ne jamais renvoyer (§5), et que n'importe quel
utilisateur pourrait alors lire dans les outils de développement de son navigateur. Ce serait de
toute façon impossible avec Albert aujourd'hui : son API n'autorise pas les appels venant d'une page
web d'un autre domaine (CORS). Sa réponse à la requête de vérification du navigateur (`OPTIONS`,
dite *preflight*) est un refus, `405`, sans en-tête `Access-Control-Allow-Origin` (constaté le
2026-12-19). Un serveur n'est pas soumis à cette règle, qui ne vaut que pour les navigateurs. Le
module expose donc :

| Route | Rôle |
|---|---|
| `GET /api/llm/status` | Configuré ou non (les trois paramètres renseignés), nom du fournisseur et du modèle, droit de l'utilisateur à s'en servir. Jamais la clé |
| `POST /api/llm/chat` | Relais : reçoit les messages et la liste des outils (format OpenAI), ajoute la clé et le modèle lus dans les paramètres système, transmet au fournisseur, renvoie sa réponse |
| `GET /api/llm/docs/search?q=…` | Recherche dans la documentation (§6.H) |

Le relais reste mince, mais c'est le point de contrôle côté serveur :

- **droit** : réservé aux membres d'un groupe « Assistant » livré par le module (`security.json`),
  que l'administrateur attribue ;
- **modèle imposé** : celui du paramètre `LLM_MODEL`, jamais un modèle choisi par le client ;
- **plafonds** : longueur des messages, nombre de requêtes par utilisateur et par minute (même
  mécanisme que la limitation existante, `core/rate_limit.py`), délai d'attente ;
- **journal** : métadonnées seulement (utilisateur, horodatage, nombre de jetons, durée, code de
  retour), **jamais le contenu** des échanges, qui contient des données personnelles ;
- **sans état** : le serveur ne garde pas les conversations.

**Performance.** Le relais coûte peu : quelques millisecondes et quelques dizaines de Ko de JSON
par aller-retour, face à une réponse du LLM qui prend de une à plusieurs dizaines de secondes. Le
nombre d'allers-retours, un par appel d'outil, serait le même sans relais. Le vrai risque n'est pas
la lenteur mais le **blocage du serveur** : en configuration par défaut, Klepsydrix tourne avec un
seul processus web (`--workers 1`) et exécute les routes ordinaires (`def`) dans un réservoir
d'environ 40 threads. Un relais écrit ainsi garderait un thread pendant toute l'attente ; une
vingtaine de conversations simultanées suffiraient à faire attendre le reste de l'API. D'où trois
règles :

- **route `async def`**, avec un client HTTP asynchrone (`httpx.AsyncClient`) **réutilisé** d'un
  appel à l'autre, pour garder la connexion au fournisseur ouverte. L'attente n'occupe alors aucun
  thread, et des centaines de conversations peuvent coexister. Le projet le fait déjà pour les
  rapports (`api/report.py::generate_report`) ;
- **lire les trois paramètres puis fermer la session de base de données avant d'appeler le
  fournisseur**, pour ne pas garder une connexion SQL pendant l'attente ;
- **délai d'attente et limite de requêtes par utilisateur** (plafonds ci-dessus), pour qu'un
  fournisseur lent ne fasse pas s'accumuler les requêtes.

Le relais reste dans le processus web, contrairement aux calculs du solveur, qui peuvent en sortir
(`architecture.md` §9.J) : eux occupent le processeur, lui ne fait qu'attendre le réseau.

La réponse peut être relayée en flux (SSE) pour afficher le texte au fil de l'eau ; ce n'est pas
nécessaire dans un premier temps. Cela n'enlève rien aux règles ci-dessus : le texte arrive
seulement plus tôt.

### C. Frontend : panneau et harnais

Le module frontend s'appuie sur les points d'extension du registre (`modules/registry.ts`) :

- **`overlays.ChatPanel`** : le panneau de chat, monté à la racine de l'application, masqué par
  défaut, ouvert par un bouton de l'en-tête ou un raccourci clavier (§7) ;
- **`setup`** : interroge `/api/llm/status` au démarrage, et masque le bouton si l'utilisateur n'a
  pas le droit de s'en servir ;
- **`llmTools`** : `llm_base` y fournit les outils génériques, et lit ceux que les autres modules
  déclarent par ce point d'extension du socle (§6.A, §6.E).

Le **harnais** est la boucle qui fait dialoguer le panneau, le relais et les outils :

1. l'utilisateur écrit ; le harnais envoie au relais le prompt système (§6.I), l'historique de la
   conversation et la définition des outils ;
2. si le LLM répond par du texte, il est affiché : fin du tour ;
3. s'il demande un ou plusieurs outils (nom et paramètres), le harnais les **exécute dans le
   navigateur**, affiche une trace discrète (« Lu : cours de 6eB (28) »), ajoute les résultats à la
   conversation et renvoie le tout au relais ; retour en 2.

La boucle s'arrête au plus tard après un nombre fixé d'appels (par exemple 8), pour qu'une
question mal comprise ne tourne pas sans fin. Un outil inconnu ou des paramètres invalides
(vérifiés contre le schéma JSON de l'outil) renvoient une erreur au LLM, qui peut se corriger.

**La conversation vit dans le navigateur** : en mémoire, et dans le `sessionStorage` pour survivre à
un rechargement de page. Elle est propre à la base ouverte et disparaît à la déconnexion. Un bouton
l'efface.

**Le contexte de l'écran** est fourni par l'hôte (`AppHost.selection`) : ressource et feuille de
menu affichées, enregistrement ouvert, sélection. Il est ajouté au prompt système, pour que
« combien d'heures fait-il ? » vise l'enseignant affiché.

```mermaid
sequenceDiagram
    participant U as Utilisateur
    participant H as Harnais (navigateur)
    participant R as Relais /api/llm/chat
    participant L as LLM
    participant C as Cache / API générique
    U->>H: « Quels cours de 6eB ne sont pas placés ? »
    H->>R: prompt système + messages + outils
    R->>L: idem, avec clé et modèle
    L-->>R: appel d'outil search_records(courses, domaine)
    R-->>H: appel d'outil
    H->>C: fetchQuery(courses) — cache si frais
    C-->>H: enregistrements (droits de l'utilisateur)
    H->>R: résultat de l'outil (filtré, réduit)
    R->>L: idem
    L-->>R: réponse + lien vers la liste filtrée
    R-->>H: réponse
    H-->>U: texte + lien cliquable
```

### D. Accès aux données par le cache de l'interface

Les outils de lecture passent par le **cache partagé de l'interface** (TanStack Query, mis à
disposition des modules par `AppHost.queryClient`), avec la même clé que les écrans
(`genericCacheKey`, `architecture.md` §15.T) :

- `queryClient.fetchQuery({ queryKey: genericCacheKey(ressource), queryFn })` rend les données en
  cache si elles sont fraîches (moins d'une minute, `staleTime` global) et ne les recharge sinon
  qu'une fois, pour le chat comme pour les écrans qui les affichent ;
- le **filtrage** se fait dans le navigateur avec `evaluateDomain` (`utils/domain.ts`), sur le
  **même format de domaine** que les listes et que le paramètre `domain=` des URL : le filtre que le
  LLM a utilisé pour répondre sert tel quel au lien vers la liste filtrée (§6.F) ;
- les **droits** sont ceux de l'utilisateur, puisque la requête est la sienne ; une ressource qu'il ne
  peut pas lire renvoie un refus, transmis au LLM ;
- les **relations** sont remplacées par leur nom d'affichage, pour que le LLM n'ait pas à résoudre
  des identifiants.

**Volume renvoyé : le besoin décide, le contexte du modèle borne.** Un plafond fixe de lignes ne
convient pas : certaines questions demandent toute une liste, d'autres un seul chiffre.

- **Le LLM choisit selon la demande** : `limit` et `offset` (autant de lignes que nécessaire, puis la
  suite), et surtout `fields`, les seuls champs utiles. C'est souvent ce qui réduit le plus le
  volume, et c'est la minimisation du §3.
- **Le harnais impose un budget de taille, pas de lignes** : le résultat sérialisé ne doit pas
  dépasser une part de la fenêtre de contexte du modèle configuré (par exemple 20 %). Avec un modèle
  à 128 000 jetons comme `gpt-oss-120b`, cela laisse passer plusieurs centaines de lignes de quelques
  champs. La taille de la fenêtre est fournie par `/api/llm/status`, qui la lit dans la liste des
  modèles du fournisseur (`/v1/models`) quand il la publie, et retient sinon une valeur prudente.
- **Au-delà, il ne coupe pas en silence** : il renvoie le nombre total, ce qui tient dans le budget,
  l'indication « tronqué » et la marche à suivre (affiner le domaine, demander moins de champs,
  page suivante, agréger).

Trois besoins, trois réponses :

| Besoin | Exemple | Ce que fait le LLM |
|---|---|---|
| Examiner quelques enregistrements | « Pourquoi ces 4 cours ne sont pas placés ? » | Les lignes, avec les champs utiles |
| Un chiffre ou une répartition | « Heures dues par discipline », « combien de cours non placés ? » | Aucune ligne : `aggregate`, calculé dans le navigateur |
| Consulter une longue liste | « Liste des 412 cours de 6e » | Aucune ligne : le lien vers la liste filtrée (§6.F) |

Les questions de pilotage, les plus fréquentes, se traitent ainsi sans faire passer de lignes, donc
sans donnée personnelle.

### E. Outils de la première étape (lecture seule)

Les outils sont décrits au LLM dans le champ `tools` de la requête (format OpenAI : nom,
description, schéma JSON des paramètres), pas en prose dans le prompt.

**Outils génériques, fournis par `llm_base`** (valables pour tout objet, présent ou à venir) :

| Outil | Paramètres | Ce qu'il fait |
|---|---|---|
| `list_resources` | — | Objets que l'utilisateur peut lire, avec leur libellé (« Enseignants », « Cours »…) |
| `describe_resource` | ressource | Champs : nom, libellé, type, objet lié, valeurs possibles d'une liste (schéma publié, `/api/ui/schema`) |
| `search_records` | ressource, domaine, champs, tri, limite, décalage | Enregistrements qui satisfont le domaine, dans le budget de taille (§6.D) |
| `get_record` | ressource, id, champs | Un enregistrement, relations comprises |
| `aggregate` | ressource, domaine, regrouper par, mesures | Nombre, somme, moyenne, minimum, maximum, éventuellement par valeur d'un ou plusieurs champs |
| `list_screens` | ressource (facultatif) | Écrans accessibles à l'utilisateur (menus filtrés par ses droits, `/api/ui/menus`), pour construire les liens |
| `search_documentation` | question | Passages de la documentation (§6.H) |
| `list_reports` | — | Rapports imprimables disponibles (registre du socle, `/api/report/registry`), pour proposer un lien de téléchargement |

**Outils métier, déclarés par les modules** qui possèdent les données ou les calculs, par le
point d'extension `llmTools` du socle (§6.A). **Règle : un module n'écrit un outil que si la
question demande un calcul ou un croisement que `search_records` et `aggregate` ne savent pas
faire.** Ainsi, les cours non placés ne demandent pas d'outil : c'est `search_records` sur `courses`
avec le domaine `timeslot_id = false`.

| Module | Outil | Ce qu'il fait |
|---|---|---|
| `timetable_base` | `get_timetable` | Emploi du temps d'une classe, d'un enseignant ou d'une salle (cours placés, créneaux, semaines A/B) |
| `timetable_base` | `find_free_rooms` | Salles libres sur un créneau |
| `timetable_solver` | `get_score` | Score de l'emploi du temps et contraintes non respectées (branchement `fetchScore`) |
| `timetable_solver` | `explain_placement` | Pourquoi un cours peut ou non aller sur chaque créneau : contraintes en cause, créneau par créneau (branchement `fetchHeatmap`, calculé dans le navigateur en mode client) |
| `timetable_solver` | `get_solver_status` | Calcul en cours, progression (état hors CRUD) |
| `timetable_preparation` | `get_trmd_summary` | Synthèse du TRMD : heures dues et attribuées par discipline |

Les outils métier réutilisent les **branchements déjà exposés** par les modules (`fetchScore`,
`fetchHeatmap`…) ou leurs propres caches : un outil n'ouvre aucune voie d'accès aux données que
l'écran n'utilise pas déjà. La liste est à compléter au fil des usages, selon la règle ci-dessus.

**Écarts volontaires** : aucun outil d'écriture, aucun lancement de calcul, aucun outil
d'administration de l'instance (bases, modules, sauvegardes), aucune lecture des comptes et des
droits.

### F. Liens vers les écrans

Le LLM désigne un écran par une **adresse interne**, que le panneau transforme en lien :

```
[Cours non placés de 6eB](klepsydrix:courses_list?domain=[["division_ids","in",[12]],["timeslot_id","=",false]])
```

- le panneau ne rend un lien que si la **feuille de menu existe et que l'utilisateur y a accès**
  (liste de `list_screens`) ; sinon le libellé s'affiche en texte simple ;
- l'URL est construite par le mécanisme existant des URL profondes (`services/urlState.ts`,
  `buildUrl` : feuille, `id=`, `domain=`, tri) ; un clic navigue dans l'application sans la
  recharger, le panneau restant ouvert ;
- **aucun lien externe** n'est rendu, à l'exception d'une liste fixe d'adresses de documentation :
  un contenu piégé dans les données ne peut pas faire afficher un lien vers un site tiers (§6.J) ;
- les rapports donnent un lien de téléchargement (`/api/report/{nom}`).

C'est aussi la réponse aux demandes de modification de la première étape : le LLM indique la
démarche et donne le lien vers l'écran, ouvert sur le bon enregistrement.

### G. Configuration absente

Tant que les trois paramètres ne sont pas renseignés, le panneau ne propose pas de conversation. Il
affiche (maquette au §7) :

- ce qui manque, et un lien vers l'écran des paramètres système (feuille
  `system_settings_setting`), pour un administrateur ; pour les autres, l'invitation à s'adresser à
  l'administrateur de la base ;
- un avertissement : le modèle reçoit des données personnelles d'élèves, de leurs responsables et
  des personnels ; il doit être hébergé sur une infrastructure qualifiée **SecNumCloud** et convenir,
  au regard du RGPD et de la sécurité, au traitement de ces données. Albert y répond (§4.A) ;
- à terme, un lien vers une page de documentation externe qui détaille les fournisseurs conformes
  et la démarche d'obtention d'une clé.

### H. Base de connaissance

Pour les questions sur le fonctionnement du logiciel, le LLM appelle `search_documentation`, servi
par le backend : la documentation se trouve sur le serveur, et un module peut y ajouter la sienne.

**Corpus.** Les guides utilisateurs (`user_doc/`), découpés en passages par titre de section ; plus,
à terme, un dossier `doc/` par module, indexé seulement si le module est chargé dans la base. Les
documents techniques (`specs/`) n'en font pas partie : ils parlent de code, pas d'usage.

**Recherche textuelle BM25** (classement par mots-clés), écrite en Python pur, en mémoire,
reconstruite au démarrage ; elle renvoie les meilleurs passages avec leur titre et la page d'où ils
viennent, que le LLM cite. Une recherche sémantique par embeddings est écartée tant que la
documentation reste de cette taille :

- elle demanderait deux implémentations, une par base (`sqlite-vec` pour SQLite, `pgvector` pour
  PostgreSQL) ;
- calculés sur le serveur, les embeddings alourdiraient l'installation d'environ 150 Mo
  (`onnxruntime` et un modèle multilingue, les modèles courants étant anglophones) ; demandés au
  fournisseur (`bge-m3` chez Albert), ils rendraient la recherche dépendante de sa disponibilité ;
- le modèle qui indexe et celui qui interroge doivent rester identiques : changer de fournisseur ou
  de modèle impose de tout réindexer.

Les **collections** d'Albert (base documentaire hébergée chez la DINUM) ne sont pas retenues : elles
lieraient la fonctionnalité à un seul fournisseur et demanderaient une indexation par clé, donc par
base.

**Glossaire dans le prompt système.** Quelques dizaines de termes métier (TRMD, MEF, partition,
partie de classe, alternance A/B, co-enseignement…), courts et stables, sont mis directement dans le
prompt : c'est ce dont le LLM a besoin à chaque question pour comprendre la demande, sans appel
d'outil.

**Les écrans comme connaissance.** `list_screens` et `describe_resource` renseignent aussi le LLM sur
ce que l'interface permet : c'est souvent suffisant pour répondre à « comment je fais pour… ? » par
un lien vers le bon écran.

### I. Prompt système

Composé par le harnais à chaque tour :

1. **rôle et règles** : assistant de Klepsydrix ; répondre dans la langue de l'utilisateur ;
   s'appuyer sur les outils plutôt que supposer ; ne jamais inventer une donnée ni une explication
   de placement ; dire quand l'information manque ; en première étape, ne rien modifier et donner un
   lien vers l'écran ; ne citer de données personnelles que ce qui est utile à la réponse ;
2. **glossaire métier** (§6.H) ;
3. **contexte** : date, base, établissement, écran et enregistrement affichés ;
4. **format des liens** internes (§6.F).

Chaque module peut y ajouter un court paragraphe (même point d'extension que ses outils). La
définition des outils, elle, passe par le champ `tools`.

### J. Sécurité

- **Droits** : ceux de l'utilisateur, pour chaque lecture (§2) ; plus le groupe « Assistant » pour
  accéder au chat lui-même.
- **Injection par les données** : un texte saisi dans une donnée (commentaire d'un cours, nom d'un
  groupe) peut contenir des instructions adressées au LLM. Les dégâts possibles sont bornés par
  construction : lecture seule, pas de lien externe, pas d'appel réseau hors du relais et de l'API.
  Le prompt rappelle que les données lues ne sont jamais des consignes.
- **Rendu** : le texte du LLM est affiché en Markdown restreint, sans HTML (texte échappé), seuls
  les liens internes validés étant actifs.
- **Clé** : jamais transmise au navigateur (§6.B).
- **Traces** : aucun contenu d'échange conservé côté serveur (§6.B) ; côté fournisseur, Albert ne
  conserve rien (§4.A).

## 7. Design du panneau

Trois dispositions ont été comparées :

| Disposition | Avantages | Limites |
|---|---|---|
| **A. Panneau latéral droit**, pleine hauteur, refermable | L'écran reste lisible et cliquable à gauche ; place pour une trace d'outils, des listes et des liens ; contexte de l'écran affiché en tête | Réduit la largeur de l'écran pendant l'usage |
| B. Fenêtre flottante en bas à droite, style messagerie | Discrète, déplaçable | Masque une partie de la grille ; peu de place pour une réponse en tableau |
| C. Palette centrale (raccourci) | Très rapide pour une question isolée | Mal adaptée à un échange en plusieurs tours, et aux liens qu'on suit en gardant la conversation |

**Retenue : A**, adaptée à un utilisateur aguerri qui travaille sur des écrans denses et navigue
entre la réponse et l'écran. Ouverture par un bouton de l'en-tête et par un raccourci clavier ; le
panneau reste ouvert pendant la navigation. Éléments :

- en-tête : titre, effacement de la conversation, fermeture ;
- ligne de contexte : « Vous regardez : Classes › 6eB » ;
- messages : questions de l'utilisateur alignées à droite, réponses en pleine largeur, trace des
  outils en petit et en gris (« Lu : cours de 6eB (28) · matières (12) »), liens vers les écrans
  sous forme de pastilles cliquables ;
- zone de saisie ; pied de page : fournisseur et modèle, et le rappel que les réponses peuvent
  contenir des erreurs ;
- état « non configuré » : §6.G.

Le panneau suit la charte existante (variables CSS de `main.css`) et s'ouvre par une transition
native de Vue.

## 8. Usages prioritaires

1. **Du langage naturel vers une contrainte ou une préférence.** « Pas de maths le vendredi
   après-midi pour les 6e » devient un objet contrainte structuré, présenté à l'utilisateur pour
   confirmation avant d'être enregistré. C'est ce qu'un LLM fait le mieux, et l'appel d'outils y
   prend tout son sens.
2. **Reformuler les explications du solveur.** Pourquoi un cours ne peut pas aller sur un créneau :
   le diagnostic vient du moteur, qui calcule déjà, créneau par créneau, les contraintes en cause
   (aide au placement, `architecture.md` §13, fonction `heatmap_for_course` de SolverForge). Le LLM
   n'intervient qu'en **surcouche de rédaction** sur ce diagnostic. Un LLM qui devinerait seul une
   explication de non-placement serait pire que pas d'explication du tout.
3. **Les actions en masse décrites en une phrase** (« décale tous les cours de M. X du lundi au
   mardi »), qui profitent directement de l'accès à toutes les données (§2), avec la même
   confirmation avant enregistrement.

Les usages 1 et 3 demandent des outils d'écriture : ils relèvent de l'étape suivante. En première
étape, le LLM y répond par la démarche à suivre et un lien vers l'écran (§6.F).

Les simples consultations (« combien d'heures fait tel enseignant ? ») sont possibles mais
apportent peu : la fiche de l'enseignant répond déjà.

## 9. Questions ouvertes

- Les personnels de direction et de vie scolaire des collèges et lycées publics ont-ils accès à
  Albert par ProConnect ? Sinon, une convention avec la DINUM ou un accès par l'académie est-il
  envisageable ? La réponse décide si Albert peut être le fournisseur par défaut.
- Quel hébergement de modèle local pour un établissement sans compétence technique : un serveur
  académique mutualisé, ou le serveur de l'instance ?
- Qui décide du recours à un service commercial : l'administrateur de l'instance seul, ou chaque
  établissement, sous la responsabilité de son chef d'établissement ?
- Étape suivante, les outils d'écriture : quelles actions demandent une confirmation à l'écran
  avant enregistrement (toutes, ou seulement les suppressions et les modifications en masse), et
  sous quelle forme (carte récapitulative dans le panneau, ou ouverture du formulaire prérempli) ?
- Le groupe « Assistant » est-il attribué par défaut aux administrateurs, ou à personne tant que
  l'établissement n'a pas validé le fournisseur ?
- Faut-il garder les conversations d'une session à l'autre ? Le choix actuel (rien côté serveur,
  effacement à la déconnexion) est le plus simple au regard du RGPD.
- Le mode client (SolverForge dans le navigateur) a-t-il un équivalent pour le LLM, avec un modèle
  exécuté dans le navigateur ? Intéressant pour la confidentialité, mais lourd à télécharger.
