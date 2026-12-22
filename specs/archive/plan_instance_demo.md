# Plan : instance de démonstration publique

**Statut** : **chantier terminé le 22 décembre 2026** (lots 1 à 3), archivé. Conception rédigée et
revue le même jour pour réduire au minimum le code propre à la démo. Les conclusions durables sont
dans `spec.md` (« Instance de démonstration publique », groupe « Gestionnaire »), `architecture.md`
(§27.I, §18.L, §26.H, §28.P) et `user_doc/superadmin_doc.md` §12. Restent ouverts, pour la mise en
ligne : le point de la §6 et les questions de la §7.

**Origine** : mettre en ligne une instance de démonstration **ouverte à tous**, sans inscription.
Le visiteur se connecte avec un compte public partagé, qui n'est **pas** administrateur.

---

## 1. Principe : le moins de code propre à la démo possible

Une instance de démonstration est une instance ordinaire avec **un booléen** dans `instance.yaml` :

```yaml
demo_instance: true
```

Ce booléen ne déclenche que ce qui ne peut pas s'obtenir autrement (§3). Tout le reste passe par des
mécanismes qui existent déjà ou qui servent aussi hors démo (§4) : droits, sauvegarde et
restauration, réglages existants d'`instance.yaml`, tableau de bord du fournisseur LLM.

**Limites acceptées** du compte partagé, sans code pour les corriger :
- les visiteurs simultanés travaillent sur les mêmes données ;
- ce qu'un visiteur saisit est vu par les suivants, jusqu'à la prochaine réinitialisation ;
- la langue choisie est enregistrée sur le compte, donc commune à tous les visiteurs ;
- le quota quotidien de l'assistant LLM est par compte : un visiteur peut l'épuiser pour tous
  jusqu'au lendemain.

**Hors périmètre** : un bac à sable par visiteur (une base dupliquée à chaque connexion), les
comptes nominatifs, la modération des contenus.

## 2. Décisions prises

| # | Sujet | Décision |
|---|---|---|
| D1 | Compte partagé ou bac à sable par visiteur | **Compte partagé**. |
| D2 | Réglage | **Un booléen** `demo_instance` à la racine d'`instance.yaml`, absent = `false`. |
| D3 | Bandeau | **Oui**, traduit, sur toutes les pages (§3.1). |
| D4 | Mots de passe | **Ni changement ni réinitialisation**, pour aucun compte de la base (§3.2). |
| D5 | Emails | **Aucun envoi** (§3.3). |
| D6 | Assistant LLM | **Conservé**, avec une clé OpenRouter saisie comme aujourd'hui dans les paramètres système. Le quota par compte existant suffit (§4.3). |
| D7 | Solveur | **Calcul dans le navigateur uniquement** (§3.4). |
| D8 | Droits du compte public | Tous les droits métier, aucun sur les comptes, les droits et les paramètres système (§4.1). |
| D9 | Impression, envois de fichiers | Plafonds bas par la configuration existante (§4.4), rien de propre à la démo. Ni filigrane sur les PDF, ni blocage des champs binaires (photos). |
| D10 | Indexation | `noindex` partout (§3.5). |
| D11 | Réinitialisation | Restauration planifiée d'une sauvegarde modèle, par un script d'exploitation, sans code (§4.2). |

## 3. Ce que déclenche `demo_instance: true`

Cinq points, chacun réduit à un test de `settings.demo_instance` à un seul endroit.

### 3.1. Bandeau

Le frontend doit connaître le réglage **avant la connexion**. Plutôt qu'une nouvelle route
publique, il est ajouté à une route publique existante : `GET /api/ui/language` renvoie
`demo_instance`. Le frontend la lit une fois par chargement de page (`composables/useDemoInstance.ts`),
pour le bandeau et pour masquer les liens de mot de passe.

Composant `DemoBanner.vue`, monté à la racine de l'application (`main.ts`, avant `RouterView`), donc
sur toutes les pages, connexion comprise. Il est non masquable, tient sur une ligne (28 px) et
utilise le jeton `--accent-warning`. Sa hauteur est retirée de celle de l'application : les pages et
la coquille utilisent `--app-height` (`main.css`) au lieu de `100vh`, et le bandeau pose la classe
`demo-instance` sur `<html>`, qui fixe `--demo-banner-height`. Texte fixe, traduit avec vue3-gettext :

> Instance de démonstration publique. N'intégrer aucune donnée personnelle réelle ! Cette base est
> réinitialisée régulièrement.

### 3.2. Mots de passe

`POST /api/auth/password/change`, `POST /api/auth/password-reset/request` et
`POST /api/auth/password-reset/confirm` répondent `403`, avec un message traduit. Le frontend masque
le changement de mot de passe et le lien « Mot de passe oublié ».

Le blocage vaut pour tous les comptes de la base. Sans lui, le premier visiteur qui change le mot
de passe du compte partagé ferme la démo à tous les autres.

### 3.3. Emails

`core/mailer.py` refuse tout envoi. C'est le seul point de passage des emails, donc le seul endroit
à verrouiller, y compris pour les envois futurs. Les appelants qui tolèrent déjà un échec d'envoi
(création de base depuis la console d'administration) continuent de fonctionner.

### 3.4. Solveur

Le module `timetable_solver` refuse de démarrer si `execution_mode` n'est pas `client`, dans son
`on_startup` (`hooks.py`), à côté du contrôle de cohérence moteur/mode d'exécution qui s'y trouve
déjà. Le calcul tourne alors dans le navigateur du visiteur et ne coûte rien au serveur. Le test
est dans le module, pas dans le socle : le socle ne connaît pas les réglages des modules.

En mode client, le serveur refuse aussi de calculer pour une requête forgée à la main qui
appellerait directement un des trois RPC de lancement (`rpc_start_course_placement`,
`rpc_start_classroom_assignment`, `rpc_start_optimize`) : correction générique, faite au lot 2
dans leur point de passage commun (`executor.py::request_solve`, architecture.md §26.H).

Le calcul dans le navigateur ne prend aucun verrou (lecture du problème, puis écriture du résultat
par `POST /api/solver/{kind}/result`) : un visiteur qui ferme son onglet en plein calcul ne bloque
personne.

### 3.5. Pas d'indexation

Le middleware `core/security_headers.py` ajoute `X-Robots-Tag: noindex, nofollow` à toutes les
réponses, IHM comprise (il enveloppe aussi `core/spa.py`). Cela suffit pour les moteurs de
recherche, sans `robots.txt` à servir.

## 4. Ce qui ne demande aucun code propre à la démo

### 4.1. Droits du compte public : un groupe « Gestionnaire »

Le compte public ne doit pas être administrateur : il pourrait supprimer le compte, se retirer
des droits ou modifier les paramètres système (par exemple supprimer le quota de l'assistant, ou
changer son adresse, ce qui efface la clé et coupe l'assistant pour tous).

Il faut donc un groupe qui ait tous les droits métier sans l'administration. Il n'est pas propre à
la démo : dans un établissement réel, c'est le profil de la personne qui construit l'emploi du
temps sans gérer les comptes. Il est déclaré dans le socle, à côté d'« Admin » et de
« Consultation » (`core/modules/security.py::compute_rights`), sur le même patron :

- **« Gestionnaire »** : tous les droits (lecture, écriture, création, suppression) sur tous les
  modèles ;
- sauf (`security.json` du socle) : **aucun** droit sur `users`, `user_identity_providers`,
  `res_groups`, `ir_model_access`, `password_reset_tokens` ; **lecture seule** sur
  `system_settings`. Les filtres personnalisés ne sont pas restreints (architecture.md §18.L).

**Fait** (lot 2) : le groupe, ses surcharges, et la recopie du nom d'une personne vers son compte
passée en mode système. Un Gestionnaire peut donc corriger le nom d'un enseignant rattaché à un
compte, mais pas supprimer cet enseignant, puisque la suppression emporte le compte. Dans le jeu de
démonstration, aucune personne n'est rattachée à un compte. Détails dans architecture.md §18.L.

Paramètres en lecture seule : les écrans qui écrivent des paramètres système (réglages de la grille
horaire, par exemple) refusent l'enregistrement au compte public. C'est voulu.


### 4.2. Sauvegarde modèle et réinitialisation

**Sauvegarde modèle**, construite une fois à la main, puis à chaque mise à jour du logiciel :
1. créer la base de démo avec le jeu de démonstration (`backend/app/demo/init_demo.py`). Il crée
   déjà un compte `demo@skolastix.fr`, administrateur ;
2. dans « Comptes & droits », créer un compte administrateur au mot de passe fort, jamais publié,
   puis faire passer `demo@skolastix.fr` du groupe « Admin » au groupe « Gestionnaire » ;
3. dans les paramètres système, saisir l'adresse OpenRouter, la clé et le modèle de l'assistant ;
4. sauvegarder la base depuis la console d'administration : c'est la sauvegarde modèle.

**Réinitialisation** : aucun code. La démo tourne sous SQLite, où une base est un simple fichier.
Un script d'exploitation, lancé chaque nuit par un timer systemd (exemple dans le guide
superadmin), remplace ce fichier par la sauvegarde modèle :

```bash
#!/bin/sh
# Réinitialisation de la base de démo — chemins à adapter (database.directory d'instance.yaml).
set -e
systemctl stop skolastix
rm -f /srv/skolastix/data/demo.db-wal /srv/skolastix/data/demo.db-shm
cp /srv/skolastix/demo/modele.db /srv/skolastix/data/demo.db
chown skolastix: /srv/skolastix/data/demo.db
systemctl start skolastix
```

La démo est coupée quelques secondes, de nuit. Le redémarrage vide au passage tout ce que le
serveur garde en mémoire pour la base (règles de lecture, paramètres, état du solveur). Une
sauvegarde modèle plus ancienne que le logiciel est mise à niveau au premier accès
(`auto_upgrade: true`, le défaut) ; il vaut mieux la reconstruire à chaque mise à jour.

Les sessions des visiteurs restent valides après la réinitialisation : le compte public a le même
identifiant dans chaque restauration, puisqu'il vient toujours de la même sauvegarde modèle.

### 4.3. Assistant LLM

- clé, adresse et modèle : saisis dans les paramètres système comme aujourd'hui, et donc présents
  dans la sauvegarde modèle. Le compte public ne peut ni les lire (clé masquée) ni les modifier
  (§4.1) ;
- quota : le quota quotidien par compte existant (`LLM_DAILY_TOKEN_QUOTA`) ;
- dernier garde-fou : un plafond de crédit sur la clé, réglé dans le tableau de bord OpenRouter,
  qui permet aussi de n'autoriser que les fournisseurs qui n'entraînent pas leurs modèles sur les
  requêtes.

OpenRouter expose une interface compatible OpenAI : le client actuel doit fonctionner sans
changement, sous réserve de V1.

### 4.4. Impression et fichiers envoyés

Réglages existants d'`instance.yaml`, valeurs conseillées dans le guide superadmin :
`printing.max_queue` ≤ 5, `printing.timeout_seconds` ≤ 60, `server.max_upload_mb` ≤ 5.

## 5. Lots

| Lot | Contenu | Tests |
|---|---|---|
| 1 ✅ | Booléen `demo_instance` (§2), bandeau (§3.1), mots de passe (§3.2), emails (§3.3), solveur (§3.4), `noindex` (§3.5) | `backend/tests/test_demo_instance.py`, `TestDemoInstanceRequiresClientMode` (`timetable_solver/tests/test_solver_config.py`), `DemoBanner.test.ts` ; vérifié dans un navigateur (bandeau, liens masqués, `403`, aucune barre de défilement ajoutée) |
| 2 ✅ | Groupe « Gestionnaire » (§4.1), refus du calcul serveur en mode client (§3.4) | `backend/tests/test_gestionnaire_group.py`, `TestServerSolveRefusedInClientMode` (`test_solver_config.py`) ; vérifié dans un navigateur sur une base neuve construite selon §4.2 (menu « Comptes & droits » absent, paramètres non modifiables, RPC serveur refusé, calcul dans le navigateur possible) |
| 3 ✅ | Clôture documentaire, voir ci-dessous | — |

Chaque lot se vérifie aussi dans un navigateur (parcours réel, console, réseau), en plus des tests
automatisés.

**Lot 3 — clôture documentaire (obligatoire)** :
- `specs/spec.md` : le mode démonstration (ce qui est bloqué pour le visiteur, le bandeau), et le
  groupe « Gestionnaire » ;
- `specs/architecture.md` : le booléen et ses points d'application, le groupe « Gestionnaire »
  (§18.L), le déploiement d'une démo (§27). Mettre à jour au passage §17.G (réinitialisation de mot de passe) ;
- `user_doc/superadmin_doc.md` : mettre en ligne une instance de démonstration (booléen, sauvegarde
  modèle, clé OpenRouter et plafond de crédit, script de réinitialisation et son timer systemd,
  valeurs conseillées). Le site public
  la republie (architecture.md §27.G) ;
- `AGENTS.md` : retirer ce document des chantiers en cours, le citer dans `archive/` ;
- déplacer ce document dans `specs/archive/`.

## 6. Points à vérifier dans le code

| # | Point | Lot |
|---|---|---|
| V1 | OpenRouter : `/models` renvoie-t-il une fenêtre de contexte lisible par `llm_base/provider.py` (`context_length`) ? Le modèle choisi gère-t-il les appels d'outils ? | déploiement |

## 7. Questions ouvertes

| # | Question | Proposition |
|---|---|---|
| Q1 | Où donner les identifiants du compte public ? | Sur la page du site public qui renvoie vers la démo : rien à coder. |
| Q2 | Modèle OpenRouter ? | Un modèle bon marché qui gère les appels d'outils, choisi après V1. |
| Q3 | Nom de domaine de la démo ? | À fixer avec le déploiement sur le serveur. |
