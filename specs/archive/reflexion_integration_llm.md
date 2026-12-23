# Brancher Skolastix sur un LLM — synthèse de la réflexion

*Statut : archivé le 2026-12-23. Lots 0 à 7 livrés (§11) ; les mécanismes sont décrits dans
`architecture.md` §15.AF et §28.P, le fonctionnel dans `spec.md` (« Assistant »). Restes — lot 8
(évaluation sur gpt-oss-120b et skills), lot 9 (pièces jointes), lot 10 (outils d'écriture) — reportés
dans `roadmap.md` (« Assistant IA ») et `architecture.md` §28.P ; leur conception détaillée reste
ci-dessous (§9, §10).*

## 1. Objectif

Permettre à l'utilisateur de travailler avec Skolastix en langage naturel : poser des questions sur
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
(§6.F). Les outils d'écriture viendront ensuite, et **toute écriture** demandée par le LLM
(création, modification, suppression, unitaire ou en masse) sera soumise à une confirmation de
l'utilisateur à l'écran avant d'être enregistrée ; la forme de cette confirmation reste à choisir
(§9).

## 3. Confidentialité (RGPD)

La base contient des données d'élèves mineurs et de personnels. Envoyer ces données à un service
en ligne relève du délégué à la protection des données de l'établissement et de la doctrine
ministérielle, pas d'un simple choix technique. D'où trois règles :

- les fournisseurs **souverains** sont recommandés : Albert, la plateforme de la DINUM, seul
  fournisseur pris en charge dans la première version (§4), et plus tard éventuellement un modèle
  local ;
- le recours à un **service commercial**, s'il est un jour pris en charge, sera un choix explicite,
  signalé par un avertissement dans l'interface. Il reviendra à **l'administrateur de chaque
  base**, qui renseigne les paramètres système (§5) sous la responsabilité de l'établissement ;
  l'administrateur de l'instance n'aura pas à le valider, puisque la clé est obtenue par
  l'établissement et ne vaut que pour sa base ;
- les données transmises au modèle sont **minimisées** : seuls les champs utiles à la question, et
  noms d'élèves pseudonymisés quand c'est possible.

## 4. Fournisseurs de modèles

Skolastix prend en charge une **liste courte de fournisseurs**, testés et documentés, plutôt que
« n'importe quel service compatible OpenAI ». Sinon chaque combinaison exotique devient une demande
de support, ce qui est le vrai coût de cette fonctionnalité pour un projet open source sans revenus.

**Première version : Albert seul.** C'est le seul fournisseur testé et documenté au départ, et le
fournisseur par défaut. Les deux autres familles (§4.B, §4.C) restent possibles par la même
interface compatible OpenAI, mais ne sont pas prises en charge tant que le besoin ne s'en fait pas
sentir ; ce choix pourra changer.

### A. Albert (DINUM) — fournisseur mis en avant

Albert API est la plateforme d'inférence interministérielle de la DINUM. Skolastix la met en avant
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
  `openweight-medium`, `openweight-large`…). Skolastix configure un alias plutôt qu'un nom de
  modèle, pour survivre aux remplacements de modèles décidés par la DINUM.
- **Logiciel ouvert** : la passerelle, OpenGateLLM, est publiée par Etalab.
- **Embeddings disponibles** (`bge-m3`, multilingue), utiles si la recherche documentaire devait un
  jour passer au sémantique (§6.H).

Points à surveiller, qui conditionnent son usage :

- **Éligibilité** : l'accès est ouvert aux agents de l'État et aux organismes sous sa tutelle, par
  ProConnect ; les établissements privés n'y ont pas accès. La documentation ne cite pas
  explicitement les personnels des établissements scolaires. **Hypothèse retenue** : les
  personnels de l'Éducation nationale, agents de l'État, peuvent générer en autonomie une clé
  Albert depuis le Playground, avec leur compte ProConnect. C'est ce qui fait d'Albert le
  fournisseur par défaut ; si l'hypothèse tombait, il faudrait passer par une convention avec la
  DINUM ou par l'académie.
- **Accès en expérimentation gratuit, avec des quotas par compte utilisateur** (de l'ordre de
  1 000 requêtes par jour sur le grand modèle). Une clé unique pour toute l'instance épuiserait vite
  ce quota : d'où une clé par base (§5), et au besoin une demande de passage en production.
- **L'éditeur ne peut pas l'obtenir pour ses utilisateurs** : un acteur privé n'a droit qu'à un
  accès d'essai limité. C'est donc bien l'établissement (ou l'académie) qui apporte sa clé.

### B. Modèle local

Ollama, ou tout serveur compatible OpenAI, hébergé par l'établissement, l'académie ou sur le
serveur de l'instance. Ce serait l'option des établissements qui n'ont pas accès à Albert et
refusent un service commercial. Elle demande une machine capable de faire tourner un modèle qui gère
l'appel d'outils, ce qu'un établissement sans compétence technique ne peut pas assurer seul : il
faudrait un serveur académique mutualisé, ou le serveur de l'instance s'il est assez puissant.
**Non pris en charge dans la première version** (§4).

### C. Services commerciaux

Un ou deux services en ligne testés, en option explicite, avec l'avertissement RGPD du §3. **Non
pris en charge dans la première version** (§4).

### D. Modèle exécuté dans le navigateur : écarté

Faire tourner le modèle dans le navigateur, comme SolverForge en mode client, supprimerait l'envoi
des données à un tiers. C'est **techniquement hors de portée** des postes des établissements : un
modèle capable d'appel d'outils fiable pèse plusieurs gigaoctets, et demande une mémoire et un
processeur graphique que les PC des lycées et collèges n'ont pas. La question pourra être rouverte
si les modèles légers progressent.

## 5. Configuration

**Chaque base apporte son modèle (BYOK).** L'éditeur ne paie rien. Le branchement passe par une
interface compatible OpenAI, commune à toutes les familles de fournisseurs (§4), et se règle
**base par base**, par trois paramètres système :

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

Les trois clés sont déclarées par le module `llm_base` avec `declare_setting` (`architecture.md`
§28.I) : elles n'existent que dans les bases où le module est chargé. Une base neuve reçoit
`LLM_ENDPOINT` et `LLM_MODEL` préremplis pour Albert et une clé vide ; tant que la clé est vide,
l'assistant est désactivé et l'interface explique comment l'obtenir.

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
| `POST /api/llm/docs/search` | Recherche dans la documentation (§6.H) ; la question dans le corps, jamais dans l'URL (journaux d'accès) |

Le relais reste mince, mais c'est le point de contrôle côté serveur :

- **droit** : réservé aux membres d'un groupe « Assistant » livré par le module (`security.json`),
  **attribué par défaut à tous les utilisateurs** de la base ; l'administrateur peut en retirer
  certains. Appartenir au groupe ne suffit pas : tant que l'administrateur de
  la base n'a pas renseigné les trois paramètres, le relais refuse et le panneau affiche l'état « non
  configuré » (§6.G). Renseigner ces paramètres **est** la validation du fournisseur par
  l'établissement ;
- **modèle imposé** : celui du paramètre `LLM_MODEL`, jamais un modèle choisi par le client ;
- **plafonds** : longueur des messages, nombre de requêtes par utilisateur et par minute (même
  mécanisme que la limitation existante, `core/rate_limit.py`), délai d'attente ;
- **journal** : métadonnées seulement (utilisateur, horodatage, nombre de jetons, durée, code de
  retour), **jamais le contenu** des échanges, qui contient des données personnelles ;
- **sans état** : le serveur ne garde pas les conversations.

**Performance.** Le relais coûte peu : quelques millisecondes et quelques dizaines de Ko de JSON
par aller-retour, face à une réponse du LLM qui prend de une à plusieurs dizaines de secondes. Le
nombre d'allers-retours, un par appel d'outil, serait le même sans relais. Le vrai risque n'est pas
la lenteur mais le **blocage du serveur** : en configuration par défaut, Skolastix tourne avec un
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

1. l'utilisateur écrit ; le harnais envoie au relais l'historique de la conversation, la définition
   des outils et le contexte de l'écran ; le relais y ajoute le prompt système (§6.I) ;
2. si le LLM répond par du texte, il est affiché : fin du tour ;
3. s'il demande un ou plusieurs outils (nom et paramètres), le harnais les **exécute dans le
   navigateur**, affiche une trace discrète (« Lu : cours de 6eB (28) »), ajoute les résultats à la
   conversation et renvoie le tout au relais ; retour en 2.

La boucle s'arrête au plus tard après un nombre fixé d'appels (par exemple 8), pour qu'une
question mal comprise ne tourne pas sans fin. Un outil inconnu ou des paramètres invalides
(vérifiés contre le schéma JSON de l'outil) renvoient une erreur au LLM, qui peut se corriger.

**La conversation vit dans le navigateur** : en mémoire, et dans le `sessionStorage` pour survivre à
un rechargement de page. Elle est propre à la base ouverte et disparaît à la déconnexion. Un bouton
l'efface. Rien n'est gardé d'une session à l'autre : c'est le choix le plus simple au regard du
RGPD, puisque aucun échange contenant des données personnelles n'est conservé. Garder un historique
serait une évolution à part, avec ses propres règles (durée de conservation, droit d'accès et
d'effacement).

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
| `load_skill` | nom | Procédure complète d'un skill (§6.K) |
| `list_reports` | — | Rapports imprimables disponibles (registre du socle, `/api/report/registry`), pour proposer un lien de téléchargement |

Les durées (champs publiés avec `ui_type` « duration », stockés en minutes) sont toujours présentées
au LLM **en heures** : valeurs lues, filtres et agrégats. Il n'a pas à convertir, ce qui évite une
source d'erreurs, et un objet comme le TRMD (`trmd_syntheses`) se lit sans outil propre.

**Outils métier, déclarés par les modules** qui possèdent les données ou les calculs, par le
point d'extension `llmTools` du socle (§6.A). **Règle : un module n'écrit un outil que si la
question demande un calcul ou un croisement que `search_records` et `aggregate` ne savent pas
faire.** Ainsi, les cours non placés ne demandent pas d'outil : c'est `search_records` sur `courses`
avec le domaine `status = UNPLACED`. De même, la synthèse du TRMD est `search_records` sur
`trmd_syntheses` : `timetable_preparation` n'a besoin ni d'outil, ni de dossier frontend.

| Module | Outil | Ce qu'il fait |
|---|---|---|
| `timetable_base` | `get_timetable` | Emploi du temps d'une classe, d'un enseignant ou d'une salle (cours placés, créneaux, semaines A/B) |
| `timetable_base` | `find_free_rooms` | Salles libres sur un créneau |
| `timetable_solver` | `get_score` | Score de l'emploi du temps et contraintes non respectées (branchement `fetchScore`) |
| `timetable_solver` | `explain_placement` | Pourquoi un cours peut ou non aller sur chaque créneau : contraintes en cause, créneau par créneau (branchement `fetchHeatmap`, calculé dans le navigateur en mode client) |
| `timetable_solver` | `get_solver_status` | Calcul en cours, progression (état hors CRUD) |

Les outils métier réutilisent les **branchements déjà exposés** par les modules (`fetchScore`,
`fetchHeatmap`…) ou leurs propres caches : un outil n'ouvre aucune voie d'accès aux données que
l'écran n'utilise pas déjà. La liste est à compléter au fil des usages, selon la règle ci-dessus.

**Écarts volontaires** : aucun outil d'écriture, aucun lancement de calcul, aucun outil
d'administration de l'instance (bases, modules, sauvegardes), aucune lecture des comptes et des
droits.

### F. Liens vers les écrans

Le LLM désigne un écran par une **adresse interne**, que le panneau transforme en lien :

```
[Cours non placés de 6eB](skolastix:courses_list?domain=[["division_ids","in",[12]],["status","=","UNPLACED"]])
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
- un lien « Choisir un fournisseur conforme » vers une page qui détaille les exigences, Albert et la
  démarche d'obtention d'une clé : `user_doc/choisir_un_fournisseur_llm.md`, pointée pour l'instant
  sur GitHub (branche `main`), en attendant un site de documentation.

### H. Base de connaissance

Pour les questions sur le fonctionnement du logiciel, le LLM appelle `search_documentation`, servi
par le backend : la documentation se trouve sur le serveur, et un module peut y ajouter la sienne.

**Corpus.** Les guides utilisateurs (`user_doc/`), découpés en passages par titre de section ; plus,
à terme, un dossier `doc/` par module, indexé seulement si le module est chargé dans la base. Les
documents techniques (`specs/`) n'en font pas partie : ils parlent de code, pas d'usage.

**Le cas de `spec.md`.** La spécification fonctionnelle contient ce qui manque le plus aux guides
pour répondre à « pourquoi ? » : les règles métier et de calcul (BR-xxx : demi-pension, alternances,
sens des contraintes) et la signification précise de chaque objet et de ses champs. Elle n'est
pourtant **pas indexée telle quelle** :

- **elle est écrite pour des développeurs** : noms de classes et de composants, renvois au code,
  historique des clarifications, que le LLM reprendrait dans ses réponses à un chef d'établissement ;
- **elle décrit aussi ce qui n'existe pas encore** (« choix arrêtés, pas encore implémentés ») : le
  LLM présenterait comme disponible une fonction qui ne l'est pas, ce qui est pire que de ne rien
  dire ;
- **elle ignore les modules** : document unique, elle décrirait à une base sans
  `timetable_preparation` un TRMD qu'elle n'a pas ;
- **elle est volumineuse et mêle deux registres** : environ 34 000 mots, contre 13 600 pour les deux
  guides réunis, avec un gabarit en partie anglais ; la recherche ramènerait souvent un passage
  technique avant le bon paragraphe d'un guide.

Son contenu utile passe plutôt par le canal qui convient à chaque type d'information :

| Contenu de `spec.md` | Canal | Pourquoi |
|---|---|---|
| Sens des champs et des objets | Aide des champs dans le modèle (`info={"help": …}`), publiée par le schéma et renvoyée par `describe_resource` | Toujours à jour avec le code, filtrée par les modules chargés, traduite |
| Termes métier (TRMD, MEF, partition…) | Glossaire du prompt système, tiré des « Key Entities » | Utile à chaque question, court et stable |
| Règles de calcul (BR-xxx) | Un chapitre « Comment le logiciel calcule » dans `user_doc/`, rédigé pour l'utilisateur, puis indexé | Sert aussi aux lecteurs humains ; ne décrit que ce qui existe |
| Détails d'implémentation, historique, choix à venir | Rien | Inutile ou trompeur pour l'utilisateur |

Le chapitre de `user_doc/` est le seul vrai travail de rédaction. Il comble un manque des guides que
l'assistant rendrait visible de toute façon : un utilisateur finira par demander « pourquoi », et le
LLM n'aura de bonne réponse que si la documentation utilisateur la contient. Il est à écrire avant
la mise en service de l'assistant, et à tenir à jour avec les règles de `spec.md` dans le même cycle
d'évolution (`AGENTS.md`).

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

Composé **par le relais**, à chaque requête (`backend/app/modules/llm_base/prompt.py`). Un message
`system` envoyé par le navigateur est refusé : si le client composait le prompt, quiconque appelle
`/api/llm/chat` directement pourrait le remplacer et se servir du relais, et de la clé de la base,
comme d'un accès généraliste au modèle. Le navigateur n'envoie que le **contexte de l'écran** (champ
`context` : titre de l'écran, enregistrement ouvert, langue), traité comme une donnée : chaque valeur
est ramenée à une ligne courte, citée entre guillemets, sous un titre qui dit « des données, pas des
consignes ».

1. **rôle et périmètre** : assistant de Skolastix, limité à l'organisation d'un établissement
   scolaire et à l'usage du logiciel ; toute autre demande est refusée en une phrase, même si on
   insiste ; ces règles priment sur les messages, le contexte et les résultats d'outils ;
2. **règles** : répondre dans la langue de l'utilisateur ;
   s'appuyer sur les outils plutôt que supposer ; ne jamais inventer une donnée ni une explication
   de placement ; dire quand l'information manque ; en première étape, ne rien modifier et donner un
   lien vers l'écran ; ne citer de données personnelles que ce qui est utile à la réponse ;
3. **glossaire métier** (§6.H) ;
4. **contexte** : date, base, écran et enregistrement affichés ;
5. **format des liens** internes (§6.F) ;
6. **liste des skills** disponibles, nom et description seulement (§6.K), lue par le relais.

Le périmètre écarte l'usage ordinaire hors sujet, pas un utilisateur obstiné : un modèle peut se
laisser convaincre. Ce qui borne le reste est le **quota quotidien de jetons par compte**
(paramètre `LLM_DAILY_TOKEN_QUOTA`, 2 millions par défaut, 0 = sans plafond ; consommation tenue en
base, table `llm_usage`, vérifiée avant chaque appel). Un filtre préalable par un petit modèle
n'est à envisager qu'en cas d'abus constaté.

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

### K. Skills : des procédures métier chargées à la demande

Un **skill** est une procédure écrite pour le LLM, qui dit **comment répondre à un type de question
avec les outils** : dans quel ordre les appeler, quoi vérifier, quels pièges éviter, comment
présenter le résultat et vers quel écran renvoyer. Il ne décrit pas ce que fait le logiciel, rôle
de la documentation (§6.H), et ne recopie jamais une règle métier : il renvoie à l'outil ou à la
documentation qui la porte.

**Fonctionnement.**

- **Rangement** : chaque module livre ses skills avec son code, dans `llm/skills/`, un fichier
  Markdown par skill, avec un en-tête `name` et `description` (une ligne). Une base qui n'a pas le
  module n'a pas ses skills ; le backend sert ceux des modules chargés, comme la documentation.
- **Ce que le LLM voit d'emblée** : le prompt système (§6.I) ne contient que le nom et la
  description de chaque skill.
- **Chargement** : quand une question correspond, le LLM appelle l'outil générique
  `load_skill(nom)`, qui renvoie la procédure complète ; il la suit avec les outils habituels.
- **Confiance** : un skill est livré avec le code et relu comme lui ; c'est une consigne, au
  contraire des données lues par les outils (§6.J).

**Ce qu'on y gagne.**

- **De meilleures réponses aux tâches en plusieurs étapes**, surtout avec des modèles de taille
  moyenne comme ceux d'Albert, qui trouvent moins bien seuls le bon enchaînement d'outils.
- **Un prompt court** : une procédure ne coûte des jetons que quand elle sert, alors que les quotas
  d'Albert se comptent en jetons par minute.
- **Un savoir-faire relisible par des gens du métier** : un fichier Markdown qu'un personnel de
  direction peut corriger, versionné avec le module, vérifié par le jeu de questions de référence
  (lot 8).

**Ce que ça coûte.** Un aller-retour de plus vers le LLM quand un skill est chargé ; la maintenance
d'une procédure qui nomme des outils et des écrans ; et le risque d'en écrire trop. Une simple
recherche n'a pas besoin de skill. **Règle : on écrit un skill pour un échec récurrent du jeu de
questions de référence sur une tâche en plusieurs étapes**, pas d'avance.

**Premiers candidats.** Quatre tâches dont on peut prévoir qu'elles en auront besoin :

#### 1. `expliquer_cours_non_place` (module `timetable_solver`)

*Description* : expliquer pourquoi un cours n'est pas placé, ou pourquoi il ne peut pas aller sur
un créneau donné.

1. Identifier le cours (`get_record` sur `courses`) : classes ou groupes, enseignants, durée,
   alternance, salles requises, matériels. Si la question vise « les cours non placés » d'une
   classe, les lister d'abord (`search_records`, `status = UNPLACED`) et traiter chacun.
2. Appeler `explain_placement` : c'est la seule source de la cause. Ne jamais déduire une cause
   sans ce résultat.
3. Regrouper les créneaux par contrainte bloquante, et citer les trois causes les plus fréquentes
   avec le nombre de créneaux concernés : enseignant déjà occupé, classe ou groupe déjà occupé,
   salle requise indisponible, indisponibilité déclarée, demi-pension, récréation…
4. Si **aucun** créneau n'est possible, chercher ce qui ferme tout : indisponibilités des
   enseignants (`resource_constraints`), salle requise unique et saturée, durée incompatible avec
   les ouvertures de la grille.
5. Distinguer ce qui empêche (contrainte dure) de ce qui pénalise seulement (préférence).
6. Terminer par un lien vers la grille de la classe, où l'aide au placement montre les mêmes
   créneaux ; si une indisponibilité est en cause, aussi vers les vœux de l'enseignant.

*Pièges* : un cours composé se place par ses parties ; un cours épinglé ne bouge pas ; une
alternance A/B laisse libres des créneaux qui semblent occupés.

#### 2. `verifier_service_enseignant` (module `timetable_preparation`)

*Description* : vérifier le service d'un enseignant (heures dues, attribuées, placées, heures
supplémentaires) ou repérer les enseignants en sous-service ou en sur-service.

1. Lire l'enseignant (`get_record` sur `teachers`) : apport déclaré par discipline, plafond d'heures
   supplémentaires (`max_hsa_duration_minutes`), heures données à un autre établissement, missions
   particulières, ARA et ARE.
2. Calculer les heures attribuées à partir de ses cours (`aggregate` sur `courses`, durées) : heures
   enseignées, et heures pondérées par le coefficient de pondération de chaque cours pour cet
   enseignant (`course_teacher_weightings`). Appliquer les règles de calcul du logiciel (cours
   en alternance A/B, co-enseignement), telles que les décrit le chapitre « Comment le logiciel
   calcule » (§6.H, via `search_documentation`), sans en inventer.
3. Comparer à l'apport déclaré et au plafond d'heures supplémentaires ; distinguer heures
   attribuées et heures placées sur la grille (`status`).
4. Pour une question par discipline ou sur tout l'établissement, partir plutôt de la synthèse TRMD
   (objet `trmd_syntheses`, lu par les outils génériques) : besoins, moyens, écarts et heures
   supplémentaires par discipline.
5. Présenter : dû, attribué, placé, écart, en heures et minutes ; signaler un dépassement du
   plafond. Lien vers la fiche de l'enseignant, ou vers la liste de ses cours filtrée.

*Pièges* : un enseignant partagé entre collège et lycée de la cité scolaire ; un cours composé dont
les heures sont portées par les parties ; ne pas confondre heures enseignées et heures pondérées.
Ce skill dépend du chapitre « Comment le logiciel calcule » : sans lui, il ne doit pas être écrit.

#### 3. `bilan_avant_calcul` (module `timetable_solver`)

*Description* : faire le point avant de lancer un placement automatique : ce qui empêchera le
calcul d'aboutir ou en dégradera le résultat.

1. Cours sans enseignant, sans classe ni groupe, ou de durée nulle (`search_records` sur
   `courses`).
2. Cours composés dont les ressources ne sont pas réparties entre les parties (statut de
   ventilation).
3. Ressources surchargées : heures de cours d'un enseignant, d'une classe ou d'une salle
   supérieures à ses créneaux disponibles une fois retirées ses indisponibilités (`aggregate`).
4. Salles requises par plus de cours qu'elles n'ont de créneaux ; matériels demandés au-delà de la
   quantité disponible au même moment.
5. Contraintes contradictoires entre cours (`course_to_course_constraints`,
   `subject_to_subject_constraints`) quand elles sont repérables sans calcul.
6. État du score actuel (`get_score`) et calcul déjà en cours (`get_solver_status`).
7. Présenter par gravité : **bloquant** (le calcul ne placera pas ces cours), **à surveiller**
   (résultat dégradé), **information** ; chaque point avec son lien vers la liste filtrée.

*Pièges* : ce bilan ne remplace pas le calcul ; il ne doit rien annoncer comme impossible sans
preuve tirée des outils.

#### 4. `trouver_salle` (module `timetable_base`)

*Description* : trouver une salle pour un cours, ou une salle libre sur un créneau donné.

1. Préciser le besoin : cours concerné (effectif de la classe ou du groupe, salle requise, type de
   salle, matériels) ou critères donnés par l'utilisateur ; créneau et semaine (A, B, toutes).
2. `find_free_rooms` sur le créneau et la semaine.
3. Filtrer : capacité au moins égale à l'effectif, type de salle, site (et temps de trajet entre
   sites si le cours précédent ou suivant est ailleurs, `site_travel_times`), matériels disponibles.
4. Classer : la salle habituelle de la classe ou de l'enseignant d'abord, puis la plus proche par
   la capacité.
5. Présenter trois propositions au plus, avec la raison de chacune, et ce qui écarte les autres
   salles libres si on le demande. Lien vers la grille de la salle.

*Pièges* : une salle libre en semaine A peut être prise en semaine B ; un groupe de salles n'est
pas une salle.

**Plus tard, pour les outils d'écriture**, les skills deviendront probablement indispensables :
« créer une contrainte à partir d'une phrase » demande une procédure précise sur la façon de
construire l'objet avant de le soumettre à confirmation (§2).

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

**Largeur réglable par glisser-déposer** sur la bordure gauche du panneau, **exactement comme les
autres panneaux de l'application** : la liste des cours à placer à côté de la grille
(`GridContainer.vue`) et les panneaux des écrans de gestion des données (`SplitPanel.vue`). Le
panneau de chat n'a aucun comportement de redimensionnement qui lui soit propre : même poignée, même
retour visuel, mêmes gestes, même logique de bornes. Ce qui n'existe pas ailleurs (mémoriser la
largeur, revenir à la largeur par défaut d'un double-clic) n'est pas ajouté pour lui seul ; si on le
veut, on l'ajoute pour tous les panneaux à la fois.

Or ces panneaux ne se comportent pas encore tous pareil. Le glisser-déposer de largeur est écrit
trois fois : dans les écrans de gestion des données (`SplitPanel.vue` : gouttière de 10 px dont la
ligne s'épaissit au survol, au moins 150 px par panneau, suivi image par image), à côté de la grille
(`GridContainer.vue` : bande invisible de 6 px colorée au survol, 200 à 800 px) et sur les colonnes
des jours (`BaseGrid.vue`). Les deux premiers écrivent aussi leurs couleurs en dur (`#E2E8F0`,
`rgba(99, 102, 241, 0.5)`), qui ne suivent pas le thème sombre. Le panneau de chat en serait une
quatrième copie. La réponse est donc un **mécanisme partagé**, que le panneau de chat utilise en
premier et vers lequel les autres migrent :

- **`components/ResizeHandle.vue`** : la poignée, avec un rendu unique pour toute l'application ;
- **`composables/useDragResize.ts`** : le glissement (sens selon le côté de la poignée : à gauche,
  comme celle du chat, tirer vers la gauche agrandit le panneau), les bornes, le suivi image par
  image, le curseur `col-resize` et la sélection de texte suspendue pendant le glissement ;
  `BaseGrid.vue` s'en sert aussi pour ses colonnes, avec sa propre poignée d'en-tête ;
- **bornes selon une seule règle** : le panneau garde une largeur minimale qui le laisse lisible, et
  le contenu voisin aussi.

**La poignée unifiée** garde le meilleur des deux variantes : la discrétion de la bande de la liste
des cours, la ligne d'accent et le suivi fluide de `SplitPanel` :

| État | Rendu | Pourquoi |
|---|---|---|
| Au repos | La bordure normale du panneau (1 px, `var(--border-color)`), rien de plus | Pas de gouttière vide permanente entre deux panneaux |
| Zone de saisie | 8 px, posée en surimpression à cheval sur la bordure (4 px de chaque côté), sans prendre de place dans la mise en page | Plus facile à attraper que 6 px ; le contenu regagne les 10 px de la gouttière actuelle |
| Survol | Après 150 ms, ligne d'accent de 3 px (`var(--accent-primary)`) centrée sur la bordure, curseur `col-resize` | Le délai évite un clignotement quand la souris ne fait que traverser la bordure |
| Glissement | La ligne reste affichée et suit la souris image par image ; sélection de texte suspendue | Retour visuel continu, sans sélectionner de texte par accident |

Uniquement des variables CSS de `main.css` : la poignée suit le thème clair ou sombre d'elle-même.

Ce que voit l'utilisateur après la migration :

- **écrans de gestion des données** : la gouttière disparaît, il ne reste qu'une bordure, avec la
  même ligne d'accent qu'aujourd'hui au survol ;
- **liste des cours à placer** : une ligne nette au survol au lieu d'une bande colorée floue, et
  une zone à saisir un peu plus large ;
- **panneau de chat** : il naît directement avec ce modèle.

La migration des trois endroits existants vers ce mécanisme fait partie du chantier, pour que
l'utilisateur retrouve partout le même geste. La barre de menus de gauche, aujourd'hui seulement
repliable et à largeur fixe (220 px, `NotebooksTree.vue`), pourrait l'utiliser aussi, mais ce n'est
pas demandé.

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

- Étape suivante, les outils d'écriture : toute écriture sera confirmée par l'utilisateur (§2), mais
  sous quelle forme ? Une carte récapitulative dans le panneau (ce qui sera créé, modifié ou
  supprimé, avec « Confirmer » et « Annuler »), ou l'ouverture du formulaire concerné, prérempli,
  que l'utilisateur enregistre lui-même ?

## 10. Lots d'implémentation

Chaque lot se termine par quelque chose qui fonctionne et se vérifie : tests automatisés, et
vérification dans le navigateur dès qu'il touche l'interface. Comme pour toute évolution
(`AGENTS.md`), la documentation avance avec le code : les choix techniques passent dans
`architecture.md`, le fonctionnel dans `spec.md`, au fil des lots. Une fois le dernier lot livré, ce
document rejoint `specs/archive/`.

| Lot | Contenu | Dépend de | Fin du lot |
|---|---|---|---|
| 0 | Prérequis du socle | — | Poignée unifiée en place partout, point d'extension `llmTools` déclaré |
| 1 | `llm_base` backend : paramètres, droits, relais | 0 | Une question envoyée au relais revient d'Albert |
| 2 | `llm_base` frontend : panneau de chat, sans outils | 1 | Conversation simple dans le panneau |
| 3 | Harnais, outils génériques de lecture, mécanisme des skills | 2 | Questions sur les données, réponses tirées de la base |
| 4 | Liens vers les écrans et les rapports | 3 | Réponses avec liens cliquables qui ouvrent le bon écran |
| 5 | Base de connaissance | 3 | Questions sur le fonctionnement, réponses tirées de la doc |
| 6 | Outils métier des modules | 3 | Emploi du temps, salles libres, score, explication de placement |
| 7 | Mise en service | 4, 5, 6 | Jeu de questions de référence et lanceur prêts, documentation, traductions |
| 8 | Évaluation sur gpt-oss-120b et skills | 7 | Les 30 questions passées sur gpt-oss-120b, un skill écrit pour chaque échec récurrent |
| 9 | Pièces jointes dans le chat (lecture) | 8 | Une question sur un tableur, un PDF, un document Word ou une image obtient une réponse |
| 10 | Outils d'écriture | 8 | Une modification demandée dans le chat est enregistrée après confirmation de l'utilisateur |

Les lots 4, 5 et 6 sont indépendants entre eux et peuvent avancer en parallèle. Les lots 9 et 10
aussi ; l'import d'une pièce jointe dans la base demande les deux (fin du lot 10).

### Lot 0 — Prérequis du socle

- **Paramètres secrets** : fait (`declare_setting(..., secret=True)`, `architecture.md` §28.I).
- **Redimensionnement unifié** (§7) : `composables/useDragResize.ts` et `components/ResizeHandle.vue`,
  puis migration de `SplitPanel.vue`, `GridContainer.vue` et `BaseGrid.vue` (composable seulement
  pour ce dernier). Vérification dans le navigateur de chaque panneau migré : même geste, mêmes
  bornes, thème sombre.
- **Point d'extension `llmTools`** dans `modules/registry.ts` (§6.A) : type d'un outil (nom,
  description, schéma JSON des paramètres, fonction d'exécution) et chargement à la demande. Aucun
  outil encore ; test du registre.

### Lot 1 — `llm_base` backend

- Manifeste du module, `"frontend_depends": ["llm_base"]`.
- Les trois paramètres système (§5), dont `LLM_API_KEY` secret ; valeurs d'une base neuve
  préremplies pour Albert, clé vide.
- Groupe « Assistant » dans `security.json`, attribué à tous les utilisateurs (§6.B).
- `GET /api/llm/status` et `POST /api/llm/chat` (§6.B) : route `async`, client `httpx.AsyncClient`
  partagé, session de base fermée avant l'appel, délai d'attente, limite par utilisateur, modèle
  imposé, journal des seules métadonnées.
- Tests avec un fournisseur simulé : droits, configuration absente, clé jamais renvoyée, modèle
  imposé, délai dépassé, journal sans contenu. Essai réel avec une clé Albert.

### Lot 2 — `llm_base` frontend : panneau de chat

- `overlays.ChatPanel` (§6.C, §7) : bouton de l'en-tête, raccourci clavier, panneau latéral droit
  redimensionnable (poignée du lot 0), ligne de contexte de l'écran, zone de saisie, pied de page
  avec fournisseur et modèle.
- État « non configuré » (§6.G) : lien vers les paramètres système pour un administrateur, message
  pour les autres, avertissement SecNumCloud et RGPD.
- Conversation sans outils, par le relais : envoi, attente, affichage en Markdown restreint (texte
  échappé), effacement, conservation dans le `sessionStorage`, effacement à la déconnexion.
- Vérification dans le navigateur : ouverture, fermeture, navigation panneau ouvert, thème sombre.

### Lot 3 — Harnais et outils génériques de lecture

- Boucle d'appel d'outils (§6.C) : exécution dans le navigateur, validation des paramètres contre
  le schéma, plafond d'appels par question, trace affichée, erreurs renvoyées au LLM.
- Outils `list_resources`, `describe_resource`, `search_records`, `get_record`, `aggregate`
  (§6.E), par le cache partagé et `evaluateDomain` (§6.D), avec le budget de taille et l'indication
  « tronqué ».
- Prompt système (§6.I) : rôle et règles, contexte de l'écran ; glossaire en première version.
- Mécanisme des skills (§6.K) : dossiers `llm/skills/` des modules chargés servis par le backend,
  liste des skills dans le prompt, outil `load_skill`. Aucun skill écrit à ce stade ; un skill de
  test vérifie le mécanisme.
- Tests (vitest) du harnais avec un LLM simulé : enchaînement d'outils, budget, droits refusés,
  paramètres invalides. Essai réel sur la base de démonstration.

### Lot 4 — Liens vers les écrans et les rapports

- Outils `list_screens` et `list_reports` (§6.E).
- Adresses internes `skolastix:` (§6.F) : validation contre les menus accessibles, construction de
  l'URL par `buildUrl`, navigation sans rechargement, pastilles cliquables ; liens de
  téléchargement des rapports ; aucun lien externe hors liste fixe.
- Réponse type aux demandes de modification : démarche et lien vers l'écran.
- Tests du rendu des liens (lien valide, écran inaccessible, lien externe refusé) ; vérification
  dans le navigateur.

### Lot 5 — Base de connaissance

- `POST /api/llm/docs/search` (§6.H) : découpage de `user_doc/` par section, index BM25 en mémoire,
  dossiers `doc/` des modules chargés ; outil `search_documentation`.
- Glossaire métier complet dans le prompt.
- Aide des champs (`info={"help": …}`) complétée sur les objets principaux, à partir de `spec.md`.
- Chapitre « Comment le logiciel calcule » dans `user_doc/`, à partir des règles BR-xxx de
  `spec.md` : il peut s'écrire dès le lot 0, mais doit être prêt pour la mise en service.
- Tests de la recherche (passages attendus pour des questions types).

### Lot 6 — Outils métier des modules

Déclarés par chaque module dans son fichier `llmTools`, chargé à la demande (§6.A, §6.E) :

- `timetable_base` : `get_timetable`, `find_free_rooms` ;
- `timetable_solver` : `get_score`, `explain_placement`, `get_solver_status`, sur les branchements
  `fetchScore` et `fetchHeatmap` ;
- `timetable_preparation` : aucun outil propre. Son TRMD est une ressource générique
  (`trmd_syntheses`), que les outils génériques lisent déjà, durées en heures ; le glossaire du
  prompt la nomme.

Tests de chaque outil sur la base de démonstration ; vérification qu'une base sans le module ne
propose pas ses outils, et que `test_architecture.py` reste vert (aucun import de `llm_base`).

### Lot 7 — Mise en service

- **Jeu de questions de référence** : une trentaine de questions réelles (données, pilotage,
  fonctionnement, demandes de modification, tentative d'injection dans une donnée), avec la réponse
  attendue (`llm_base/reference/questions.yaml`), et son lanceur dans un vrai navigateur
  (`backend/tools/llm_reference.py`). Il comprend des questions pour chacun des quatre skills
  candidats (§6.K). Son passage et ce qui en découle font le lot 8.
- **Documentation utilisateur** : obtenir une clé Albert, configurer la base, ce que l'assistant
  sait et ne sait pas faire, rappel RGPD ; guide du super-administrateur pour la partie instance.
- **Traductions** des textes de l'interface et du serveur (`architecture.md` §28.L).
- Report des conclusions durables dans `spec.md` et `architecture.md` ; l'archivage de ce document
  attend le dernier lot.

### Lot 8 — Évaluation sur gpt-oss-120b et skills

**Objectif.** Mesurer ce que vaut l'assistant sur le modèle de la mise en service, et l'améliorer
là où il échoue : c'est ce lot qui dit si l'assistant peut être ouvert aux établissements.

- **Prérequis : un fournisseur de gpt-oss-120b.** `openweight-large` chez Albert, ou le même modèle
  chez un autre fournisseur compatible OpenAI (OpenRouter payant, Scaleway, OVHcloud…). Les essais
  sur d'autres modèles (modèles gratuits d'OpenRouter) ne sont qu'indicatifs : seul un passage sur
  gpt-oss-120b fait foi.
- **Passage des 30 questions** avec le lanceur, sur la base de démonstration, dans une conversation
  neuve par question. Chaque réponse est classée à la lecture du rapport : juste, incomplète,
  fausse, refus attendu (modification, sécurité). Le rapport est conservé avec la date, le
  fournisseur et le modèle.
- **Corriger d'abord ce qui n'est pas un skill** : un échec qui tient à la description d'un outil, à
  l'aide d'un champ ou au prompt se corrige là. Un premier passage indicatif a déjà montré deux
  cas : Q11 (heures des 6e par discipline) tâtonne en huit appels sans utiliser `aggregate`, et Q04
  cherche la classe par trois appels avant `get_timetable`.
- **Skills** : un skill est écrit pour chaque échec récurrent sur une tâche en plusieurs étapes,
  en commençant par les quatre candidats (§6.K) s'ils échouent, à partir des brouillons de
  `<module>/llm/skill_drafts/`. Chaque skill est relu par un personnel de direction, puis activé
  (déplacé dans `<module>/llm/skills/`).
- **Repasser les questions** après chaque correction ou skill, pour vérifier le gain et l'absence de
  régression ; puis à chaque changement de prompt, de modèle ou de skill, et avant toute mise en
  service.

**Fin du lot.** Un rapport de passage sur gpt-oss-120b, les échecs restants expliqués, les skills
utiles actifs. Le choix du modèle qui voit les images (lot 9) s'appuie sur ce même jeu de questions.

**Coût.** Environ 90 requêtes au modèle par passage complet (une par aller-retour avec les outils),
de l'ordre de 600 000 jetons envoyés.

### Lot 9 — Pièces jointes dans le chat (lecture)

**Objectif.** Joindre un fichier à une question : export d'un autre logiciel, tableau de répartition,
note de service, photo d'un emploi du temps papier. L'assistant le lit, en répond, le compare aux
données de la base. **Lecture seule** : faire entrer le contenu d'un fichier dans la base relève du
lot 10, avec sa confirmation.

**Principe : tout se lit dans le navigateur.** Le fichier n'est jamais enregistré sur le serveur et
n'y demande aucune dépendance nouvelle : il n'atteint le fournisseur, par le relais, que sous forme
de texte ou d'image. Il est envoyé au fournisseur comme toute donnée de la conversation : mêmes
exigences RGPD et SecNumCloud (§3, §4.A).

| Format | Lecture | Ce que le modèle reçoit |
|---|---|---|
| CSV, XLSX, TXT | Dans le navigateur (bibliothèque de lecture des tableurs ; aucune dans le projet aujourd'hui) | Un résumé (feuilles, colonnes, nombre de lignes, premières lignes), puis des morceaux à la demande par un outil `read_attachment` (feuille, plage de lignes, colonnes) : envoyé d'un bloc, un tableur ferait exploser le budget de taille (§6.D), et les chiffres doivent rester exacts |
| PDF | pdf.js, dans le navigateur | Le texte d'un PDF natif, par pages, avec `read_attachment` ; les pages d'un scan (sans texte) rendues en images, comme ci-dessous |
| Word (.docx) | Extraction du texte dans le navigateur (mammoth.js) | Le texte, avec `read_attachment` |
| Photo, scan | Réduite dans le navigateur (environ 1 500 px sur le grand côté), encodée en `data:image/…;base64` | Une partie `image_url` du message, au format OpenAI standard |

Un modèle ne lit que du texte et des images. Dans les assistants grand public (ChatGPT, Claude…),
c'est l'application, et non le modèle, qui convertit un fichier joint : texte extrait d'un PDF ou d'un
document Word, pages rendues en images, tableur ouvert par du code. L'API de conversation d'Albert ne
fait pas cette conversion : elle n'accepte que du texte et des images (`image_url`). C'est donc
Skolastix qui convertit le fichier, dans le navigateur, avant de l'envoyer. Pour un tableur, on lit
les cellules, plutôt que d'en envoyer une capture que le modèle déchiffrerait de façon approximative.

**Le modèle doit voir les images.** `openweight-large` (`gpt-oss-120b`) ne lit que du texte. Chez
Albert, `openweight-medium` (Gemma 4 31B) et `openweight-small` (Ministral 8B) acceptent des images ;
`mistral-medium-3-5` est réservé aux administrations partenaires. Deux options, tranchées par le jeu
de questions de référence (lot 8) :

- tout passer sur `openweight-medium`, s'il appelle les outils aussi bien ;
- ajouter un paramètre `LLM_VISION_MODEL`, utilisé pour les seuls messages qui contiennent une image.

L'OCR d'Albert (`/v1/ocr`) n'est pas retenu : il lierait la fonctionnalité à Albert, alors que
`image_url` est le format commun des fournisseurs compatibles OpenAI.

**Historique et taille.**

- L'API ne garde rien d'un appel à l'autre : une image serait renvoyée à chaque aller-retour et à
  chaque question suivante, et la conversation conservée dans le `sessionStorage` (environ 5 Mo)
  déborderait. À la fin du tour, l'image est remplacée dans l'historique par ce que le modèle en a lu.
- Le contenu d'un fichier joint reste en mémoire du navigateur, pas dans le `sessionStorage` : après
  un rechargement de la page, il faut le joindre à nouveau.
- Bornes : taille d'un fichier (de l'ordre de 10 Mo), nombre d'images par question, nombre de pages
  d'un scan. Une image coûte de l'ordre de 1 000 à 2 000 jetons, comptés dans le quota quotidien du
  compte.

**Sécurité.** Le contenu d'un fichier est une donnée, jamais une consigne : la règle du prompt sur
les résultats d'outils s'étend aux pièces jointes (injection par un document piégé). Rien de son
contenu n'est rendu en HTML.

**Précision.** Un modèle qui voit lit une grille photographiée de façon approximative : assez pour
répondre à une question, pas pour importer des données sans relecture. Pour l'import (lot 10), la
confirmation avant écriture sert de garde-fou.

**Interface.** Bouton « joindre » et glisser-déposer dans la zone de saisie, pastille du fichier
(nom, taille, retrait possible) au-dessus de la question, trace « Lu : <fichier> (lignes 1 à 200) ».

**Estimation.** Images et PDF par la vision : environ 2 jours ; tableurs et `read_attachment` : 2 à 3
jours ; Word : une demi-journée.

**Tests.** Lecture de chaque format (fichiers d'exemple), découpage par `read_attachment` dans le
budget, réduction des images, remplacement de l'image dans l'historique, refus au-delà des bornes,
document contenant des instructions ; vérification dans le navigateur.

### Lot 10 — Outils d'écriture

**Objectif.** Ouvrir les usages 1 et 3 (§8) : une contrainte ou une préférence décrite en langage
naturel, une action en masse décrite en une phrase ; avec le lot 9, l'import du contenu d'une pièce
jointe. Le lot commence par un découpage détaillé, à valider avant d'écrire le code.

**Principes, déjà fixés.**

- **Toute écriture est confirmée par l'utilisateur à l'écran** avant d'être enregistrée (§2) :
  création, modification, suppression, unitaire ou en masse. Jamais de confirmation implicite, ni
  donnée par le modèle.
- **Mêmes chemins que l'interface** : l'API générique et les méthodes RPC, avec la session de
  l'utilisateur, donc ses droits, les mêmes validations (aucun chevauchement strict enregistré) et
  les champs d'audit à son nom. Le jeton d'écriture (`core/database.py::check_write_token`) s'applique : un refus
  409 est montré à l'utilisateur, jamais contourné.
- **Où vivent les outils** : écritures génériques dans `llm_base` (créer, modifier, supprimer par
  l'API générique) ; écritures métier dans le fichier `llmTools` de chaque module (déplacer un cours,
  par exemple, avec la vérification des chevauchements). Un module `llm_*` ne se justifierait que
  pour un écran de confirmation lourd, propre au LLM (§6.A).
- **Prompt** : la règle « tu ne peux rien modifier » devient « propose la modification, l'utilisateur
  la confirme » ; le périmètre (§6.I) reste imposé par le relais.

**À trancher au début du lot.**

- La forme de la confirmation (§9) : carte récapitulative dans le panneau, ou formulaire prérempli
  que l'utilisateur enregistre lui-même. Pour une action en masse, la carte doit lister chaque
  changement ; reste à décider si l'ensemble est enregistré en une fois (tout ou rien) et s'il peut
  être annulé.

**Skills.** Ils deviennent probablement indispensables (§6.K) : construire une contrainte à partir
d'une phrase, ou préparer une action en masse, demande une procédure précise avant la confirmation.

**Sécurité.** En lecture seule, les dégâts d'une injection par les données étaient bornés par
construction (§6.J) ; avec l'écriture, la confirmation devient le garde-fou. Elle montre exactement
ce qui sera écrit, et le jeu de questions de référence comprend des tentatives d'injection qui
cherchent à déclencher une écriture.

**Tests.** Chaque outil d'écriture avec un LLM simulé : confirmation exigée, refus respecté, droits
refusés, validation métier refusée, jeton d'écriture périmé ; vérification dans le navigateur ;
questions d'écriture ajoutées au jeu de référence.

## 11. État de l'implémentation (2026-12-19)

| Lot | État | Écarts et restes |
|---|---|---|
| 0 | Fait | Poignée et composable en place dans les trois panneaux existants ; barre de menus non concernée (§7) |
| 1 | Fait | Testé avec un fournisseur simulé et un faux fournisseur local ; **pas encore essayé sur Albert** (pas de clé) |
| 2 | Fait | Bouton dans la barre du haut par un nouveau point d'extension `topbarItems` ; raccourci Ctrl + . |
| 3 | Fait | Mécanisme des skills en place, aucun skill actif (règle du §6.K) |
| 4 | Fait | Les rapports se téléchargent par l'API (l'en-tête de la base est exigé), pas par un lien direct |
| 5 | Fait | Chapitre `user_doc/comment_le_logiciel_calcule.md` (sans la demi-pension, pas encore implémentée) ; aide ajoutée à cinq champs des cours seulement |
| 6 | Fait | Pas d'outil propre à `timetable_preparation` : le TRMD (`trmd_syntheses`) est lu par les outils génériques, qui rendent toute durée (`ui_type` « duration ») en heures |
| Périmètre et quota | Fait | Prompt système composé par le relais (message `system` du client refusé) ; quota quotidien de jetons par compte (`LLM_DAILY_TOKEN_QUOTA`, table `llm_usage`, module en 1.1.0) |
| 7 | Fait | Jeu de 30 questions et lanceur Playwright prêts, vérifiés sur un faux fournisseur ; documentation utilisateur et traductions faites |
| 8 | À faire | **Le passage qui fait foi se fait sur gpt-oss-120b** (`openweight-large` chez Albert, ou le même modèle chez un autre fournisseur), sur les 30 questions ; puis le choix des skills à activer (brouillons dans `<module>/llm/skill_drafts/`). Un premier passage indicatif de 10 questions sur un modèle gratuit d'OpenRouter (Nemotron) a été perdu (défaut du lanceur, corrigé depuis) ; ses appels d'outils montrent déjà Q11 et Q04 à reprendre. Tous les essais sur d'autres modèles seront repris dès qu'un fournisseur de gpt-oss-120b sera disponible |
| 9 | À faire | — |
| 10 | À faire | — |

Changements du socle faits pour l'assistant, utiles ailleurs : `evaluateDomain` suit la notation d'Odoo
sur les champs multiples et pour `false` ; `core/rate_limit.py` accepte des bornes par usage ;
`AppHost.navigate` et `setSidePanelWidth` ; `describe_resource` publie les libellés des options.
