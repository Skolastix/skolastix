[Architecture technique](../architecture.md) › § 22

## 22. Impression PDF (`backend/app/core/reports/`, `api/report.py`)

Socle repris d'Odoo — **un rapport est une DONNÉE** (métadonnées + gabarit HTML) servie par un
endpoint générique, pas une route par document. Ajouter un PDF = un module dans `reports/` + un
gabarit + une ligne dans `REGISTRY`. Jamais de route à écrire.

### A. Moteur de rendu : WeasyPrint, pas wkhtmltopdf

| | WeasyPrint (retenu) | Chromium headless (écarté) |
|---|---|---|
| Installation | wheel Python dans le venv | binaire navigateur (~150 Mo) dans l'image de déploiement |
| Rendu | HTML/CSS, **pas de JS** | fidélité pixel avec l'écran |
| Pagination | CSS Paged Media natif | partielle, via l'API `printToPDF` |
| Test | pytest pur, déterministe | nécessite de lancer un navigateur |

Le point décisif est la **pagination**. `@page`, `counter(page)/counter(pages)`,
`display: table-header-group` pour répéter l'en-tête d'un tableau qui déborde : tout est en CSS,
sans sous-processus ni fichiers temporaires. C'est précisément ce que wkhtmltopdf — donc Odoo — fait
mal, au prix d'en-têtes et pieds de page passés en documents HTML séparés (`--header-html`).

Chromium ne redeviendrait pertinent que si l'exigence devenait « le PDF doit être le pixel-perfect
de `TimetableGrid.vue` », ce qui supposerait en plus une route d'impression dans la SPA et une
session authentifiée pilotée en headless.

⚠️ Dépendance système : WeasyPrint a besoin de Pango/cairo (`libpango-1.0-0 libpangoft2-1.0-0
libharfbuzz0b` sur Debian/Ubuntu) — à prévoir dans `deploy/`.
⚠️ Le support CSS Grid de WeasyPrint est récent et incomplet : les gabarits s'en tiennent à
`<table>`, qui pagine par ailleurs bien mieux.

### B. `get_values` lit via `read()`/`browse()`, jamais par traversée

> **Mise à jour (lot 0 du chantier import/export, décembre 2026)** : les droits s'appliquent
> désormais à toute lecture de l'ORM, relations comprises (§ 18.M). Suivre une relation dans un
> gabarit ne contourne plus les règles : la contrainte ci-dessous n'est plus une contrainte de
> sécurité. La séparation `get_values` / gabarit reste utile pour ses autres raisons (tests sans PDF,
> lectures groupées). Texte d'origine conservé ci-dessous pour l'historique de la décision.

Contrainte de **sécurité**, pas de style. Le moteur de droits de Skolastix s'applique à `read()`
(§18.B), pas au graphe d'objets — contrairement à Odoo, dont l'ORM applique les `ir.rules` à toute
lecture, y compris obtenue par traversée. Un `{% for course in division.courses %}` dans un gabarit
sortirait donc **tout**, hors domaine compris.

D'où la séparation stricte : `get_values(db, ids, params)` (pendant de `_get_report_values()` chez
Odoo) collecte les données par lectures dédiées, le gabarit ne fait que mettre en forme. Bénéfice
secondaire : un rapport est testable sans produire un seul octet de PDF.

Conséquence directe et vérifiée par les tests : un élève restreint par domaine n'obtient que ses
cours, et l'en-tête d'établissement reste **vide** s'il n'a pas le droit de lire `schools`. Aucun
contrôle de droits spécifique n'est écrit dans le socle — c'est `read()` qui porte tout.

`ids` vide = **recherche** (filtrage silencieux normal). `ids` fourni = **désignation**, donc
`browse()` (§18.I) : un PDF amputé de deux classes, d'apparence complète, qui s'imprime et se
distribue, est un pire mode de défaillance qu'un refus.

### C. Endpoint générique, et pourquoi pas de `/report/download`

| Route | Rôle |
|---|---|
| `GET /api/report/{name}?ids=…` | le PDF |
| `GET /api/report/{name}?format=html` | même rendu en HTML |
| `GET /api/report/registry` | rapports disponibles |

`format=html` n'est pas un gadget (emprunt direct à `/report/html/` d'Odoo) : c'est ce qui permet
d'itérer sur un gabarit dans le navigateur sans regénérer un PDF, et c'est sur ce rendu que portent
les tests de contenu — bien plus lisibles en cas d'échec qu'une comparaison d'octets.

Odoo a besoin d'une route `/report/download` parce que le navigateur navigue directement vers
l'URL. **Ici c'est structurellement impossible** : `resolve_database` exige l'en-tête
`X-Skolastix-Database` (428 sinon, voir §16), qu'un `window.open()` ou un `<a href>` ne peut pas
porter. Le frontend télécharge donc via `apiFetch()` puis un blob
(`services/api.ts::downloadReport`) — ce qui a l'avantage de garder l'impression sur le chemin
unique qui gère le jeton d'écriture et les redirections d'authentification.

Le nom de fichier voyage dans `Content-Disposition`. Avec le téléchargement par blob, le navigateur
**ignore** nativement cet en-tête (c'est `link.download` qui nomme le fichier) : il ne sert plus
qu'à transporter la chaîne calculée par `filename()` — l'équivalent de `print_report_name` d'Odoo,
qui peut dépendre des enregistrements imprimés. Le garder évite d'avoir deux sources de vérité pour
un même nom, et fait fonctionner correctement tout consommateur qui n'est pas la SPA (`curl`, une
intégration) sans une ligne de code de plus.

⚠️ `Content-Disposition` est ajouté à `expose_headers` du middleware CORS **par précaution, pas par
nécessité** : Vite proxifie `/api` (`vite.config.ts`), donc le navigateur ne voit que du
same-origin et CORS ne s'applique jamais dans la configuration actuelle. La ligne ne devient
load-bearing que si l'IHM est un jour servie depuis une origine distincte de l'API — forme de
déploiement que `allowed_origins` prévoit explicitement. Le symptôme serait alors un nom de fichier
générique, sans aucune erreur visible.

### D. Déclaration côté modèle : type d'action `"report"`

Réutilise `__actions__` plutôt qu'un mécanisme parallèle — le répartiteur, les conditions
d'affichage et le rendu des boutons existaient déjà. Équivalent du `binding_type="report"` d'Odoo :
le bouton apparaît tout seul, aucune vue à modifier.

**Une seule action par rapport, sans `scope`** — c'est le composant appelant qui résout les ids
imprimés, pas la déclaration de l'action :

```python
__actions__ = [
    {
        "id": "print_course_list", "label": "Imprimer les cours (PDF)",
        "type": "report", "report": "course_list",
    },
]
```

Les deux vues génériques (`GenericList.vue`, `GenericForm.vue`) rangent ces actions sous une
section **« Imprimer »** de leur menu « Actions » (§ 15.AH pour la fiche, § 15.AK pour la liste ;
`ReportPrintMenu.vue` ne sert plus qu'au pied de page de la fiche), qui liste les rapports
disponibles pour l'objet ; la section est absente tant qu'aucune action `"report"` n'est déclarée
sur le modèle. Seule la résolution des ids cliqués change selon le composant :

| Composant | Ids imprimés |
|---|---|
| `GenericList.vue` | la sélection courante si elle existe, **toute la liste accessible sinon** |
| `GenericForm.vue` | l'enregistrement affiché, ou tous les enregistrements de l'édition groupée (`isMultiEdit`) |

⚠️ Une action de portée globale (l'ancien `scope="list"`) posée sur un formulaire
mono-enregistrement a été **constaté** imprimer 60 cours au lieu d'un seul dans une première
version — d'où, historiquement, deux actions distinctes. Ce risque n'existe plus : `resolveIds` est
désormais une fonction propre à CHAQUE composant (`GenericForm.vue::resolvePrintIds` /
`list/useListSelection.ts::selectedNumericIds`), jamais partagée entre les deux, donc structurellement
incapable de mélanger les deux portées — l'action elle-même n'a plus besoin de le distinguer.

Le bouton de liste affiche le nombre de lignes sélectionnées et son infobulle annonce lequel des
deux comportements s'applique — imprimer toute la liste sans sélection est un choix assumé, pas un
effet de bord (l'alternative, désactiver le bouton tant que rien n'est coché, a été envisagée puis
écartée).

### E. Premier rapport : liste des cours (`reports/course_list.py`)

Nom du cours et horaire. Deux points appris en le construisant, tous deux invisibles à la lecture
du code seul :

- **`Course.name` est un libellé dénormalisé**, recomposé à chaque écriture par
  `Course.compute_name()` (« Mathématiques - 6ème A - Dupont »). Aucune matière ni division à aller
  rechercher : la première version le faisait, c'était du code mort.
- **Trier sur le libellé d'horaire donne un ordre alphabétique des jours** (« Jeudi, Lundi,
  Mardi… »), ce qui passe pour un défaut sur une liste imprimée. Défaut vu seulement en regardant
  le PDF produit, pas dans les tests. Le tri porte donc sur `(day_of_week, minutes_from_midnight)`,
  tirés des mêmes enregistrements déjà chargés, cours non placés en fin de liste.

### F. Deuxième rapport : grille d'emploi du temps (`reports/timetable.py`)

Imprime la grille hebdomadaire d'une ressource — professeur, personnel non enseignant, salle,
matériel, classe, groupe ou partie de classe : les **7 relations** que `Course` porte vers une
ressource affectable (`Course._RESOURCE_RELATIONS` + `classroom_requirements`, voir course.py). Un
seul gabarit (`timetable_base/reports/timetable.html`, format paysage) et une seule logique Python
(`get_values_factory(model)`) servent les **7 entrées** du registre — une par modèle, parce que
`ReportDef.model` détermine le `browse()`/`read()` appliqué (§B ci-dessus) : la sécurité impose un
modèle par rapport, mais rien n'empêche de mutualiser tout le reste.

- **Résolution ressource → cours, jamais par traversée ORM** (même contrainte qu'au §B) : les tables
  d'association (`course_teachers`, `course_divisions`...) sont lues en Core pur pour ne récupérer
  que des `id` de corrélation, jamais `resource.courses` — la lecture réelle des cours passe
  ensuite par `Course.read(db, domain={"id": [...]})`, qui applique le domaine d'accès de `Course`.
  `Classroom` est un cas à part : sa table de corrélation est `CourseClassroomRequirement` (une
  vraie entité, pas une association pure), pas `course_classrooms` (supprimée, voir
  course_classroom_requirement.py).
- **Cours retenus : feuilles et placés.** `not is_composed` (colonne déjà stockée sur `Course`,
  jamais recalculée ici) exclut les cours parents — seul un cours sans enfant a un horaire propre à
  imprimer. `timeslot_id is not None` exclut les cours non placés.
- **Grille complète, pas seulement les créneaux occupés** : l'axe des lignes vient de TOUS les
  `Timeslot` existants (groupés par `intraday_sequence_number`), pas seulement ceux de la ressource
  imprimée — cohérent avec la grille écran (`TimetableGrid.vue`), cases vides comprises. Les heures
  affichées par ligne réutilisent telles quelles les propriétés déjà exposées sur `Timeslot`
  (`public_display_start/end_minutes_after_midnight`, pilotées par `PUBLIC_DISPLAY_HOURS_BY_
  SEQUENCE` — une valeur `None` explicite y reste une case blanche, pas un repli). L'ordre des
  colonnes (jours) réutilise `day_of_week_sort_key`/`get_first_day_of_week` (`modules/timetable_base/models/time_utils.py`),
  déjà mutualisé et déjà consommé par `course_list.py`.
- **Couleur, selon ce qui est imprimé** (règle produit, pas une déduction technique) :
  - Professeur / Personnel non enseignant / Salle / Matériel (une ressource qui SERT des classes) →
    couleur de la classe du cours : le `Group` s'il y en a exactement un ; sinon la `Division` s'il
    y en a exactement une ; sinon (plusieurs groupes, plusieurs divisions, ou aucun des deux)
    **aucune couleur** plutôt qu'un choix arbitraire ambigu.
  - Division / Group / ClassPart (une ressource qui EST une audience) → couleur de `Course.subject_id`
    (colonne scalaire directe, aucune traversée nécessaire).
  - Résolution mutualisée : mêmes tables d'association que pour la résolution ressource → cours
    ci-dessus, jamais `course.groups`/`course.divisions` directement.

### G. Ce qui n'est délibérément PAS repris d'Odoo

- **Le cache en pièce jointe** (`attachment`/`attachment_use`) : n'a de sens que pour un document
  légal qui ne doit plus jamais changer (facture). Un emploi du temps est toujours regénéré. À
  reconsidérer si un besoin de « figer l'EDT distribué en septembre » apparaît.
- **Le modèle `report.paperformat`** : Odoo a besoin d'une table parce que ses clients configurent
  les marges depuis l'IHM. Une constante `PAPERFORMATS` suffit tant que ce n'est pas un besoin
  exprimé.
- **Le post-traitement PDF** (fusion pypdf, Factur-X) : sans objet ici.

### H. Rendu PDF et ramasse-miettes — `weasyprint_gc_guard()`

**Symptôme.** Avec Timefold installé, la suite de tests mourait par intermittence (≈ 1 passe
complète sur 3) avec `Fatal Python error: Aborted` (code 134) en plein rendu WeasyPrint
(`test_reports_timetable.py`), précédé d'un message glibc (`double free or corruption (out)`,
`free(): invalid next size (normal)`), et sans `hs_err_pid*.log` : ce n'est pas la JVM qui avorte
mais glibc, sur un tas corrompu.

**Cause.** Deux mécanismes qui, séparément, sont sans danger :
1. WeasyPrint appelle Pango/fontconfig/HarfBuzz par cffi, qui **relâche le GIL** pendant chaque
   appel natif, et confie la libération de ces objets natifs au ramasse-miettes Python
   (`ffi.gc(pango_ft2_font_map_new(), g_object_unref)`, `FcConfigDestroy`, `PangoLayout`…).
2. JPype garde dans la JVM une `PhantomReference` « sentinelle »
   (`org.jpype.ref.JPypeReferenceQueue`) : après **chaque GC Java**, son thread worker Java prend le
   GIL et appelle `PyGC_Collect()` (`JPGarbageCollection::triggered` dans `_jpype`).

Dès qu'une résolution Timefold a démarré la JVM dans le process, une collecte Python peut donc
démarrer sur ce thread Java pendant que le thread principal est dans Pango, GIL relâché : les
destructeurs cffi détruisent des objets Pango/fontconfig en parallèle d'appels Pango/fontconfig, qui
ne sont pas thread-safe. Dans la trace faulthandler, le « thread courant » est alors soit le thread
Java (« Garbage-collecting », `<no Python frame>`), soit le thread du rendu — faulthandler affiche
« Garbage-collecting » pour le thread qui reçoit le signal dès qu'une collecte est en cours dans
l'interpréteur, quel que soit le thread qui la mène.

**Production aussi.** Même configuration dès que `timetable_solver.engine: timefold` a servi une résolution :
`generate_report` est un `def` synchrone, exécuté dans le pool de threads d'uvicorn, pendant que la
JVM tourne. Le même risque existe sans JPype (collecte automatique déclenchée par un autre thread
du pool), jamais observé.

**Correctif** (`core/pdf/weasyprint_engine.py`, réexporté par `reports/base.py`, voir §J). Tout travail WeasyPrint passe par `weasyprint_gc_guard()` :
verrou global (les rendus sont aussi sérialisés entre eux, Pango/fontconfig ne supportant pas deux
rendus simultanés), `gc.disable()` le temps du rendu (plus de collecte automatique), et un callback
`gc.callbacks`, appelé sur le thread qui collecte au début et à la fin de chaque collecte. Il tient
les deux sens : une collecte lancée depuis un autre thread pendant un rendu attend la fin du rendu
(l'attente relâche le GIL, le rendu continue), et une collecte déjà en cours à l'entrée est attendue
avant de rendre la main. Le thread du rendu lui-même n'attend jamais : il attendrait sa propre
sortie de la garde.

**Python 3.14** (constaté le 2027-01-02, première publication de version, runner `ubuntu-latest`).
Jusqu'en 3.13, `PyGC_Collect()`, l'appel de JPype, ne faisait rien quand le GC était désactivé :
`gc.disable()` suffisait. Depuis 3.14, il collecte quand même. D'où le callback qui fait attendre la
collecte, quelle que soit la version ; `test_reports_gc_guard.py` vérifie la propriété (une
collecte d'un autre thread attend la fin du rendu), plus le comportement de `PyGC_Collect()`. Hors
tests, le cas ne se présente qu'avec `printing.workers: 0` : par défaut, les rendus se font dans les
processus du pool (§J), sans JVM. Les objets WeasyPrint (Document, pages) doivent être créés ET libérés
dans la garde — `render_pdf()` et `_page_count()` (tests) le font. Coût : aucune collecte cyclique
pendant toute la durée d'un rendu, et les rendus attendent les uns après les autres. Un rendu de
grilles prend plusieurs secondes, voire plusieurs dizaines (voir §I) : pendant ce temps, toute autre
impression servie par le même processus attend.

**Reproduction** (sans la suite) : démarrer une JVM (`jpype.startJVM()`), appeler
`java.lang.System.gc()` en boucle dans un thread Python, et `weasyprint.HTML(string=...).render()`
en boucle dans le thread principal sur un HTML riche en texte et en tableaux : plantage en 5 à 15 s
sur la machine de dev (aarch64), 8 essais sur 8 (7 aborts glibc, 1 segfault) ; aucun en 40 s avec
chaque rendu sous la garde, 5 essais sur 5. Sans collecteur concurrent : aucun, 3 essais sur 3. Pistes écartées : `-Xrs` (signaux de la JVM — sans rapport, c'est glibc qui appelle `abort()`)
et la finalisation des proxys JPype (les objets libérés au moment du crash sont ceux de WeasyPrint).

### I. Performances du rendu des grilles

**Mesure** (base de démo `timetable.db`, 2026-12-18) : le rendu coûte environ **0,17 s par page de
grille**, presque entièrement dans WeasyPrint. La lecture des données et le gabarit Jinja pèsent
moins de 2 % du total.

| Rapport | Pages | Données + HTML | Mise en page | Écriture PDF | Taille |
|---|---|---|---|---|---|
| `timetable_teacher` | 40 | 0,1 s | 3,6 s | 3,3 s | 5,9 Mo |
| `timetable_division` | 8 | 0,04 s | 1,2 s | 0,7 s | 1,2 Mo |
| `course_list` | 3 | 0,02 s | 0,1 s | 0,02 s | 11 Ko |

La base de démo est presque vide (72 cours pour 40 enseignants). Dans un vrai établissement, une
grille porte une vingtaine de cours, et chaque page coûte davantage : imprimer les grilles de tous
les enseignants d'un lycée prend **plusieurs dizaines de secondes**.

**Les pointillés coûtaient la moitié du temps.** WeasyPrint dessine une bordure `dotted` point par
point, chaque point étant un cercle de 4 courbes de Bézier. Le séparateur de créneau
(`.timetable-hour-divider`) en produisait environ 130 000 sur 40 pages. Variantes mesurées sur ce
même rapport :

| Séparateur | Total | PDF |
|---|---|---|
| `1pt dotted` (avant) | 6,9 s | 5,9 Mo |
| **`1pt dashed` (retenu)** | **4,9 s** | **337 Ko** |
| `0.5pt solid` clair | 4,4 s | 151 Ko |
| `repeating-linear-gradient` | 17 s | 2,2 Mo |
| motif SVG répété en fond | 7,7 s | 1,4 Mo |

Règle : **pas de bordure `dotted` dans un gabarit répété sur de nombreuses pages**. Les tests
(`test_divider_is_dashed_and_behind_course_boxes`) le vérifient pour le séparateur de créneau.

**La structure en flexbox coûtait l'autre moitié.** Le temps restant venait de la mise en page,
écrite en Python pur. La grille était construite en flexbox, avec une centaine d'éléments en
position absolue par page : WeasyPrint recalcule plusieurs fois le contenu de chaque enfant flex,
soit environ 1 000 calculs d'éléments positionnés par page (comptés au profileur). La structure
extérieure est désormais un **tableau à largeurs fixes** (`table-layout: fixed`, une ligne
d'en-têtes, une ligne de colonnes), qui calcule chaque case une seule fois. Le positionnement en
pourcentage à l'intérieur de chaque colonne ne change pas : il vit dans une zone interne
`.timetable-col-area` en `position: relative`, parce que `position: relative` sur une case de
tableau n'est pas défini en CSS 2.1. Le gabarit ne gagne que ces deux balises ; ses blocs Jinja,
donc les surcharges des modules, sont intacts.

| Structure (40 grilles enseignants, en tirets) | Grilles de la démo (1 à 2 cours) | Grilles remplies (24 cours, simulées) |
|---|---|---|
| flexbox (avant) | 4,3 s | 10,6 s |
| **tableau fixe (retenu)** | **2,7 s** | **4,3 s** |
| éléments flottants | 2,9 s | 5,0 s |

Soit environ **0,11 s par page remplie**, contre 0,27 s. Rendu comparé à l'image : seule la largeur
des colonnes bouge d'environ un pixel. Depuis le départ (pointillés et flexbox), les 40 grilles de la
démo passent de 6,9 s à 2,7 s, et leur PDF de 5,9 Mo à 340 Ko.

Règle, qui précise le ⚠️ du §A : **pas de flexbox pour la structure d'un gabarit répété sur de
nombreuses pages**, surtout autour d'éléments positionnés ; un tableau à largeurs fixes fait la même
chose en une passe.

**Conséquence sur l'architecture.** Même divisé par deux ou trois, un rendu de grilles reste long
pour un gros établissement (de l'ordre de 15 à 20 s pour 150 enseignants, par extrapolation). Le verrou
global du §H devient un vrai goulot d'étranglement : une seule impression à la fois par processus.
Pour imprimer plusieurs documents en parallèle, il faudra faire les rendus dans des processus
séparés (chacun avec son propre Pango et son propre ramasse-miettes), avec ou sans Timefold. Côté
interface, une attente de cette durée appelle au moins un indicateur, voire un traitement en tâche
de fond comme pour la résolution.

### J. Moteur PDF interchangeable et pool d'impression (`core/pdf/`)

**Besoin.** Un rendu de grilles prend plusieurs secondes, voire plusieurs dizaines (§I), et le
verrou du §H n'en laisse passer qu'un à la fois par processus : une impression attend toutes celles
lancées avant elle, quel que soit l'établissement. Un pool de processus d'impression permet de
traiter plusieurs impressions en même temps. Il ne rend **pas** une impression isolée plus rapide :
les pages d'un même document restent dans un seul processus.

**Découpage.** Seule la conversion HTML → PDF change de place. La lecture des données (droits via
`read()`/`browse()`, §B), les traductions et le gabarit Jinja (`render_html`) restent dans le
processus du serveur, qui a la session de base et l'utilisateur. Le moteur reçoit une chaîne HTML et
rend des octets PDF : il ne touche jamais à la base ni aux droits.

**Interface de moteur.** `PdfEngine.convert(html, base_url) -> bytes`, une implémentation par moteur,
choisie par `printing.engine` dans instance.yaml — même principe que `SOLVER_ENGINE` pour les
moteurs de résolution. Les moteurs vivent dans `backend/app/core/pdf/` et non dans `reports/` :
importer `backend.app.core.reports` charge Jinja, SQLAlchemy, la configuration et le registre des modules,
alors qu'un processus d'impression ne doit importer **que** son moteur (pas de base, pas de JVM, donc
plus aucun risque du §H dans ce processus). `weasyprint_gc_guard()` y a déménagé pour la même raison
(`reports/base.py` le réexporte).

**Pool (`core/pdf/pool.py`).** Le pool ne garde **aucun état entre deux requêtes** : la requête arrive, le
PDF est rendu, la réponse part. Il fonctionne donc tel quel avec plusieurs processus uvicorn, chacun
ayant son propre pool — contrairement à `SolverState` (§16.C), qui impose aujourd'hui `--workers 1`.
Le jour où il y aurait plusieurs processus, régler (processus uvicorn × processus d'impression)
selon les cœurs.

| | WeasyPrint (bibliothèque) | Paper Muncher (ligne de commande, plus tard) |
|---|---|---|
| Forme du pool | processus Python gardés ouverts (`ProcessPoolExecutor`), en **`spawn` partout**, jamais `fork` (threads uvicorn, JVM) | un processus par document, simultanéité bornée |
| Démarrage | 0,3 s (import et préchauffage), mesuré | à mesurer |
| Mémoire | ~95 Mo après préchauffage, 150 à 170 Mo après un rendu de 40 grilles, mesuré | à mesurer |
| Plantage | le pool passe en état « cassé » : le recréer, relancer une fois les rendus en cours, chacun seul dans un processus réservé | seul ce document échoue |
| Délai dépassé | arrêter les processus et recréer le pool | arrêter le processus |
| Fuites de Pango | recyclage (`max_tasks_per_child`) | sans objet |

Mesure d'échelle (8 impressions de 5 grilles, 4 cœurs) : 7,2 s avec 1 processus, 3,8 s avec 2,
2,1 s avec 4. Sur le pool réel, 4 impressions simultanées des 40 grilles enseignants de la démo :

| | Durée totale | Attente de la dernière impression servie |
|---|---|---|
| `workers: 0` (dans le serveur, une à la fois) | 8,9 s | 8,9 s |
| `workers: 1` | 8,1 s | 8,1 s |
| `workers: auto` (3 sur 4 cœurs) | 4,6 s | 4,6 s |
| `workers: 4` | 3,3 s | 3,3 s |

**Relance après un plantage : chaque conversion seule dans son processus.** Quand un processus
meurt, `ProcessPoolExecutor` fait échouer (`BrokenProcessPool`) **toutes** les conversions en cours,
sans dire laquelle l'a tué. Une première version les relançait ensemble dans le pool recréé : le
document fautif, qui plante à chaque fois, y replantait et cassait ce nouveau pool, emportant le
second et dernier essai des conversions innocentes — `PrintEngineError` pour des impressions qui n'y
étaient pour rien, selon le seul ordre dans lequel les processus neufs prenaient les tâches. Le
défaut s'est révélé par l'échec intermittent de
`test_a_crash_does_not_lose_the_other_conversions_in_progress` (une fois sur deux lancé seul, une
fois sur trois ou quatre avec tout le fichier). Désormais, le second essai tourne dans un pool
d'**un seul processus créé pour lui**, arrêté ensuite : un second échec ne peut plus venir que de la
conversion elle-même, ce que promet `PrintEngineError`. Coût, limité aux plantages et délais
dépassés : un démarrage de processus (0,3 s, préchauffage compris) par conversion relancée ; ces
processus s'ajoutent un instant à ceux du pool, leur nombre restant borné par le sémaphore
(`printing.workers` conversions au plus). Ce processus réservé n'a pas de `max_tasks_per_child` :
Python 3.12 le remplacerait après son unique tâche, dans le thread interne de l'exécuteur, en
concurrence avec son arrêt (`TypeError` dans ce thread).

**`spawn` partout, pas `forkserver` sous Linux.** `forkserver` ferait gagner l'import de WeasyPrint
(0,3 s) à chaque création de processus, mais ses enfants ré-importent quand même le script principal
du parent, comme avec `spawn` : aucun avantage d'isolation, et un comportement différent de Windows,
où seul `spawn` existe. Un seul mode, donc le même comportement testé partout.

⚠️ **Contrainte qui en découle** : chaque processus d'impression ré-importe le script principal du
parent (`__main__`). Tout point d'entrée qui démarre le serveur doit donc protéger son lancement par
`if __name__ == "__main__":` — sinon chaque processus d'impression tenterait de démarrer un serveur
(Python lève alors « An attempt has been made to start a new process before the current process has
finished its bootstrapping phase »). Vérifié pour les trois points d'entrée actuels : le script
`uvicorn` (développement, `start_services.sh`, et production, `deploy/systemd`) et
`skolastix_desktop/__main__.py`.

**Réglages** (`printing:` dans instance.yaml, `core/config.py::PrintingConfig`) : `workers` (0 = dans
le serveur ; `auto` = cœurs moins un, entre 1 et 4), `timeout_seconds` (300, conversion seule, attente
non comprise), `max_queue` (20 impressions en attente au-delà de celles en cours), `max_tasks_per_worker`
(50 conversions avant remplacement d'un processus).

**Comportements prévus.** Pool créé à la première impression (pas 100 à 200 Mo par processus sur une
instance où personne n'imprime), arrêté à l'extinction du serveur ; file pleine → 503 « impressions
en cours, réessayez dans un instant » plutôt qu'une attente sans limite ; endpoint `async`, le HTML
préparé dans un thread (`run_in_threadpool`, la session est synchrone), la conversion attendue par
`await` — plus aucun thread uvicorn bloqué pendant un rendu.

**Codes d'erreur, choisis selon ce que l'utilisateur peut y faire** (`core/error_handlers.py`) :

| Situation | Statut | Réessayer aide ? | Affichage (`ReportPrintMenu.vue`) |
|---|---|---|---|
| File pleine (`PrintQueueFullError`) | 503 | oui, dans un instant | information bleue, qui disparaît seule (`PrintBusyError`, `services/api.ts`) |
| Délai dépassé (`PrintTimeoutError`) | 504 | non, le même document échouera de même | erreur rouge |
| Deux échecs du moteur (`PrintEngineError`) | 500 | non | erreur rouge |

Le délai dépassé renvoyait 503 dans une première version : un « réessayez » qui échouerait
forcément. Seul l'état passager du serveur mérite 503.

Version de bureau : un seul processus
d'impression plutôt que le rendu dans le serveur, pour qu'un plantage de Pango ne fasse pas tomber
toute l'application ; `WEASYPRINT_DLL_DIRECTORIES` est posé dans `os.environ` avant le démarrage du
serveur, donc hérité par les processus enfants.

**Interface utilisateur.** L'endpoint répond toujours directement avec le PDF : le bouton
« Imprimer » affichait déjà un sablier et le message d'erreur du serveur, seule la présentation du
503 change (tableau ci-dessus). Des impressions en
tâche de fond (position dans la file, téléchargement à la fin) demanderaient de garder leur état en
base, pour ne pas recréer la limite de `SolverState` : écarté tant que le besoin n'est pas avéré.

**Avancement.**
- Lot 1 (fait) : `PdfEngine`, moteur WeasyPrint, `printing.engine`, `render_pdf` branché sur le
  moteur. Rendu toujours dans le processus du serveur : aucun changement de comportement.
- Lot 2 (fait) : le pool, ses réglages, l'endpoint `async`, les erreurs 503/504/500
  (`core/error_handlers.py`), l'arrêt du pool à l'extinction du serveur, et ses tests
  (`test_pdf_pool.py` : vrais processus, parallélisme, file pleine, délai, plantage relancé une fois,
  plantage répété, conversion voisine préservée — fiabilisé ensuite, voir « Relance après un plantage » —, recyclage ; aucun module de l'application ni JPype
  chargé dans un processus d'impression ; bout en bout dans `test_api.py`).
- Lot 3 (fait) : 503 présenté comme une information, délai dépassé passé de 503 à 504. Vérifié
  dans le navigateur sur une instance de test (`workers: 1`, `max_queue: 0`) : deux impressions
  simultanées des 40 grilles, la première aboutit, la seconde affiche « Trop d'impressions en
  cours : réessayez dans un instant » en information.
- Lot 4 (fait) : valeurs par défaut. **Serveur** : `workers: auto` (cœurs moins un, entre 1 et 4 —
  un cœur reste au serveur). **Version de bureau** : 1 processus, écrit dans le gabarit
  `instance.template.yaml` des nouvelles installations, et imposé par l'environnement
  (`PRINTING__WORKERS=1`, `instance_config.environment`) aux installations antérieures qui n'ont pas
  de section `printing:` — jamais contre un réglage explicite, une variable d'environnement
  l'emportant sur instance.yaml. **Suite de tests** : `workers: 0` (`backend/conftest.py`), pour ne
  pas créer de pool à chaque test qui imprime ; le pool a ses propres tests. Exploitation :
  `user_doc/superadmin_doc.md` §3 et §10, mémoire à prévoir dans `deploy/systemd`.
  Vérifié en mode `--reload` (celui de `start_services.sh`, où le serveur tourne lui-même dans un
  processus enfant) sur une instance de test sans section `printing:` : « Pool d'impression
  démarré : 3 processus », trois impressions simultanées des 40 grilles abouties.
  ⚠️ **Non vérifié sous Windows** (aucune machine disponible) : console, DLL Pango dans le
  processus enfant et arrêt à « Quitter » sont ajoutés à la liste de `desktop/README.md`. Au
  ré-import du script principal par `spawn` (voir plus haut), le processus enfant charge
  `skolastix_desktop.__main__` sous le nom `__mp_main__` : ses imports de premier niveau sont
  légers, et son lancement est protégé.
