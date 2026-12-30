[Architecture technique](../architecture.md) › § 23

## 23. Idées pour Plus Tard

Pistes identifiées mais délibérément écartées du périmètre actuel — à reconsidérer si le contexte
qui les rend inutiles aujourd'hui change.

### A. Alembic (migrations de schéma)

Envisagé lors du chantier multi-base/multi-SGBD (voir `specs/`, plan "Klepsydrix — Multi-SGBD,
Multi-Base, Utilisateurs/IDP, Droits, Console Admin") puis explicitement écarté : le modèle de
données bouge encore très souvent en phase de conception active, et `init_db.py`
(`Base.metadata.drop_all()` + `create_all()`) reste le flux le plus rapide tant qu'aucune base de
production ne contient de données réelles à préserver entre deux changements de modèle.

**À reconsidérer** : dès qu'une vraie base de production (créée via la console d'administration
d'instance) contient des données qui doivent survivre à un changement de schéma. Alembic est
l'outil standard pour SQLAlchemy : une suite ordonnée de scripts versionnés
(`upgrade()`/`downgrade()`), une table `alembic_version` par base retenant la dernière migration
appliquée — permet de faire évoluer un schéma sans repartir de zéro. La première migration servirait
de "photo" du schéma à l'instant où elle est introduite.

### B. Intégration continue (CI)

Aucune CI n'existe dans ce repo (`.github/workflows` absent) — écarté pour le chantier
multi-base/multi-SGBD ci-dessus : les tests PostgreSQL (marqueur `pytest -m postgres`, contre le
PostgreSQL local déjà installé sur la machine de dev) et les tests frontend Vitest/Playwright
tournent en local, lancés manuellement.

**À reconsidérer** : dès que plusieurs personnes contribuent au code en parallèle, ou que le rythme
de déploiement rend une vérification manuelle systématique trop coûteuse. Mettrait en place au
minimum : un service PostgreSQL du pipeline (pas de conteneur Docker géré à la main, cohérent avec
l'environnement de dev actuel), l'exécution de `pytest backend/tests/` (SQLite et PostgreSQL) et des
suites frontend à chaque push/PR.

### C. HTTPS en production

Aucune configuration TLS dans le code ni dans `instance.yaml`/`instance.example.yaml` à ce jour —
`start_services.sh` lance uvicorn en HTTP simple (`--host 127.0.0.1 --port 8000` par défaut, sur le
réseau seulement avec `--network`, voir §27.B), cohérent avec un usage de développement local.

**Décision de principe (à affiner le jour du déploiement)** : le HTTPS sera terminé par un
**reverse proxy externe**, jamais par l'application elle-même — pratique standard pour une appli
ASGI Python (uvicorn/Gunicorn). Le proxy détient le certificat et la clé, écoute sur le port 443, et
relaie en HTTP simple vers uvicorn en local (`127.0.0.1:8000`, jamais exposé directement sur le
réseau en prod — `0.0.0.0` n'a de sens qu'en développement, et seulement sur demande). Conséquence directe
pour `instance.yaml` : **pas** de `cert_path`/`key_path` à ajouter à `server:` — cette responsabilité
reste entièrement hors de la configuration applicative, gérée au niveau du proxy/infra, découplée du
déploiement du code Python (un certificat renouvelé ne nécessite alors aucun redémarrage de
l'application). `server.allowed_origins` (voir §16, CORS) est déjà pensé pour ce scénario : une vraie
origine de production (`https://klepsydrix.mon-etablissement.fr`, sans port explicite car 443 est le
port HTTPS implicite), à la place des valeurs de dev `localhost:3000`/`127.0.0.1:3000`.

**Options de reverse proxy, aucune tranchée pour l'instant** :
- **Caddy** : HTTPS automatique (obtention ET renouvellement du certificat Let's Encrypt sans
  intervention manuelle, dès qu'un nom de domaine est déclaré), configuration très concise
  (Caddyfile). Bon candidat par défaut vu l'absence de Docker/CI dans ce projet et un déploiement
  probablement simple (une VM par établissement) — moins de pièces mobiles à opérer à la main que
  l'alternative ci-dessous.
- **nginx** (+ `certbot` pour Let's Encrypt) : plus répandu, plus de documentation/contrôle fin, mais
  le TLS y est un ajout manuel (obtention initiale + configuration d'un renouvellement périodique via
  cron/systemd timer), pas automatique par défaut comme avec Caddy.

**À reconsidérer** : au moment du premier déploiement réel hors machine de développement.

**Tranché : le reverse proxy ne connaît rien de l'application.** Le backend sert lui-même l'IHM
compilée (`server.frontend_dist`, par défaut `frontend/dist`, `core/spa.py`) : repli des routes de
l'IHM sur `index.html`, cache (`/assets/*` immuables, `index.html` revalidé), types MIME, CSP de
l'IHM. Le reverse proxy ne fait que le HTTPS, la compression et le relais de tout le trafic
(`deploy/reverse-proxy/Caddyfile.example`). C'est le même code que la distribution Windows
autonome (plan_migration_multi_solver.md §3.3), donc un seul chemin de service de l'IHM à tester
par release, au lieu de règles recopiées dans un Caddyfile et dans `spa.py`. Il reste
deux chemins en tout : Vite en développement (rechargement à chaud), le backend pour tout ce qui
est compilé. Variante documentée en commentaire dans le Caddyfile, pour un besoin de performance
mesuré : Caddy sert lui-même `/assets/*`, la seule règle sans logique applicative.

**Test de bout en bout sur le bundle servi** (audit d'architecture du 2026-12-29, SEP-2). Les deux
chemins n'ont pas la même politique de sécurité du contenu : Vite n'en pose aucune, `spa.py` pose
`script-src 'self' 'wasm-unsafe-eval'`. Les tests Playwright de `frontend/e2e/` tournent sur Vite ;
c'est ainsi qu'aucun n'a vu les expressions `new Function` des écrans échouer en production (§ 5.F,
« Conditions d'interface déclaratives »). `backend/tests/test_spa_bundle_e2e.py` couvre le chemin
compilé : instance temporaire (SQLite, base préparée par `spa_bundle_bootstrap.py`), bundle servi
par uvicorn et `spa.py`, Chromium du système piloté par `playwright-core` (`spa_bundle_harness.mjs`).
Il vérifie l'en-tête (la politique exacte de `spa.py`, sans `'unsafe-eval'`), qu'elle est appliquée
(un script inline injecté est refusé), qu'aucune violation n'a lieu pendant le parcours, et qu'une
condition d'écran (« Motif de sortie » d'un élève, en lecture seule tant qu'aucune date de sortie
n'est saisie) s'applique et suit la saisie. Contre-épreuve faite : avec le bundle d'avant le
correctif, le test échoue sur quatre violations `script-src eval`. Il est ignoré sans
`SKOLASTIX_E2E_BUNDLE=1` (un bundle plus ancien que le code donnerait un faux échec) :

    cd frontend && npm run build    # ou : npx vite build --outDir <dossier>, puis SKOLASTIX_E2E_DIST=<dossier>
    SKOLASTIX_E2E_BUNDLE=1 backend/.venv/bin/python -m pytest backend/tests/test_spa_bundle_e2e.py

Prérequis : Chromium du système (`/usr/bin/chromium-browser`, ou `SKOLASTIX_E2E_CHROMIUM`), `node`,
`frontend/node_modules`. La CI le lance à chaque poussée, après `vite build`, avec le Chromium de
Playwright (travail `bundle-e2e`, § 27.K).
