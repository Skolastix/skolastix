# Vidéo de présentation de Skolastix — scénario

Scénario du 2027-01-01, mis en œuvre le même jour dans l'animation (`intro_animation.html`) et le
script de génération (`generate_demo_edgetts.py`).

## Intention

La vidéo actuelle est une visite des fonctionnalités, dans l'ordre des menus. La nouvelle
s'adresse à un chef d'établissement ou à un adjoint qui ne connaît pas le logiciel : elle dit
d'abord **ce que ça change pour lui**, puis montre le logiciel au travail.

- **Marque** : Skolastix, partout. On parle de « l'emploi du temps de Skolastix » ; le nom de
  l'application (Klepsydrix) n'apparaît pas.
- **Message principal (métier)** : un emploi du temps qui **s'adapte** à l'établissement. Un
  établissement aux besoins simples n'utilise que les fonctions simples ; celui qui a des besoins
  complexes trouve tout ce qu'il lui faut. Personne n'a à choisir entre simplicité, complétude et
  efficacité.
  - Slogan écrit (page de garde, carte de fin) : « La suite open-source qui s'adapte à votre
    établissement ». La voix off le lit à la fin : « Skolastix, la suite open-source qui
    s'adapte à votre établissement. »
  - Phrase clé : « Simple quand vos besoins sont simples. Complet quand ils ne le sont pas.
    Efficace dans les deux cas. »
  - Les fonctions avancées ne s'imposent pas : vous n'utilisez que ce dont vous avez besoin, le
    reste vous attend.
- **Messages secondaires** : un navigateur web suffit, rien à installer sur les postes ; logiciel
  open-source ; l'emploi du temps est la première application de la suite Skolastix.
- **Ton** : factuel, calme, concret. Pas de superlatifs (« révolutionnaire », « puissant »,
  « en un clic »), pas de promesse chiffrée, pas de concurrent nommé.
- **Ce qu'on ne dit pas** : l'édition simultanée « comme Google Docs » (hors périmètre,
  `spec.md`) ; les noms des moteurs (SolverForge, Timefold) ; WebAssembly, Rust.
- **Durée visée** : 2 min à 2 min 30 (45 à 55 s d'animation, le reste dans l'application).

### Preuves de chaque pilier

| Pilier | Ce qu'on montre |
|---|---|
| Simple | On démarre avec l'essentiel ; les réglages avancés restent repliés (groupe repliable des assistants de calcul) ; un module désactivé pour une base fait disparaître ses menus et ses écrans (`superadmin_doc.md`) ; une règle avancée (sites distants, demi-pension) ne s'applique que si l'établissement a saisi les données qui la concernent. |
| Complet | Parties de classe et groupes, spécialités, dédoublements, semaines A/B, sites distants et temps de trajet, demi-pension, TRMD, import STS-web. |
| Efficace | Le calcul place les cours et attribue les salles, sans jamais accepter un conflit ; l'interface ne se fige pas pendant qu'il travaille ; retouches par glisser-déposer guidées par la carte de chaleur. |

## Acte 1 — animation (`intro_animation.html`)

Page HTML autonome, jouée seule au chargement et capturée par Playwright, comme dans
`einvoicing_router/artifacts/demo_intro_animation.html`. Les durées des scènes se calent sur la
narration par l'adresse (`?durations=…`) ; `?from=N` pour l'aperçu, touche R pour rejouer ;
`?mode=outro` pour la carte de fin.

| # | Image | Narration (brouillon) |
|---|---|---|
| 0 | Logo, « Skolastix », « La suite open-source qui s'adapte à votre établissement » | — |
| 1 | Deux établissements côte à côte : un collège de douze classes (une grille simple) ; une cité scolaire sur deux sites (spécialités, dédoublements, semaines A/B, demi-pension, temps de trajet) | Un collège de douze classes et une cité scolaire sur deux sites n'ont pas le même emploi du temps à construire. |
| 2 | Deux cartes face à face : « Simple, mais vite limité » et « Complet, mais long à maîtriser » | Trop souvent, il faut choisir entre un outil simple qui bute sur les cas difficiles et un outil complet qu'il faut des semaines pour maîtriser. |
| 3 | La même interface Skolastix sur les deux établissements : à gauche, l'essentiel seulement ; à droite, les fonctions avancées dépliées une à une | Skolastix s'adapte. Chaque établissement n'utilise que les fonctions dont il a besoin ; les autres ne s'imposent pas, elles attendent le jour où il en aura l'usage. |
| 4 | Trois piliers qui s'allument : Simple · Complet · Efficace | Simple quand vos besoins sont simples. Complet quand ils ne le sont pas. Efficace dans les deux cas. |
| 4 bis | Les grandes étapes, simplifiées du tableau de bord (qui en suit huit) : Vos données (import STS-web), Besoins et services (MEF, services, TRMD), Élèves et groupes, Les cours (générés automatiquement), Placement et salles (le calcul, puis vos retouches), Remontée STS-web ; sous la première et la dernière, liées à STS-web, une étiquette « Expérimental » ; le trait qui les relie se remplit et chaque étape se coche. Légende : « Le tableau de bord suit l'avancement de chaque étape. » | De l'import de vos données à la remontée vers STS-web, le tableau de bord suit chaque étape : les besoins et les services, les élèves et les groupes, les cours, puis leur placement et les salles. |
| 5 | Le calcul remplit la grille ; un cours déplacé à la main, avec la carte de chaleur | Le calcul place les cours et les salles sans jamais créer de conflit. Et vous gardez la main pour ajuster. |
| 6 | Trois cartes : « Un navigateur suffit », « Open-source » (GNU AGPL v3, le code est public), « Installation gratuite » (chacun peut installer le serveur et contribuer). Puis les modules : « Conception des emplois du temps » avec Pré-rentrée et Emploi du temps annuel (disponibles) et Emploi du temps hebdomadaire (à venir) ; « Suite Skolastix, à venir » : conseils de classe, rencontres parents-professeurs. Légende (sans voix) : « La pré-rentrée et l'emploi du temps annuel sont les premiers modules de l'application de conception des emplois du temps. » | Il suffit d'un navigateur web : rien à installer sur le poste de l'utilisateur. Skolastix est un logiciel open-source. Tout le monde peut installer le serveur gratuitement, et contribuer à son amélioration ! |
| 7 | « Voyons-le au travail. » puis fondu au blanc ; la démonstration s'ouvre sur le tableau de bord (la connexion est coupée au montage) | Voyons-le au travail. |

### Version courte

`generate_demo_edgetts.py --intro-only` (page `?mode=short&forum=0`) : toutes les scènes, sauf la
7 (« Voyons-le au travail ») remplacée par la carte de fin, sans l'adresse du forum, avec la
lecture du slogan. Environ 1 min 20.

## Acte 2 — l'application (capture Playwright)

Parcours resserré, narration tournée vers ce que l'utilisateur y gagne. Chemins de menu et
sélecteurs repris du script des captures des guides (`capture-chef-etablissement.mjs`).

1. **Partir de ses données** — « Vous partez de vos données : un import STS-web, et les
   enseignants, les classes, les matières et les MEF sont là. Cet import est encore
   expérimental : nous attendons les retours des établissements pour le finaliser. »
   Visuel : la capture s'arrête sur l'encadré « Fonction expérimentale » que l'assistant
   d'import affiche déjà (`base_school_french/wizards/sts_import.py`) et le met en évidence
   (contour ou léger zoom), avec un bandeau incrusté : « Fonction expérimentale — vos retours
   sont attendus ».
2. **Préparer la rentrée** — « La répartition des moyens se prépare au même endroit : services,
   TRMD, puis les cours et les groupes sont générés à partir de la structure pédagogique. »
3. **Dire ce qu'on veut** — « Les vœux de chaque enseignant et de chaque classe se peignent sur
   une grille : indisponibilités, préférences, contraintes. » Visuel : onglet « Contraintes
   fixes » d'un enseignant, puis de la classe 6E1.
4. **Laisser calculer** — « Le calcul place les cours. Ses réglages avancés restent repliés tant
   qu'on n'en a pas besoin. Pendant qu'il tourne, l'interface reste utilisable, et aucun emploi du
   temps ne peut être enregistré avec un conflit. » Visuel : l'assistant « Placement
   automatique », ses « Paramètres avancés » dépliés puis repliés, puis la fenêtre du calcul.
5. **Garder la main** — « Vous retouchez ensuite par glisser-déposer. La carte de chaleur montre
   où le cours peut aller, et pourquoi il ne peut pas aller ailleurs. » Visuel : le visualiseur
   sur la classe 6E1, la fiche d'un cours avec la carte de chaleur, puis ce cours déplacé vers un
   créneau sans conflit.
6. **Exploiter** — « Emplois du temps par classe, par enseignant, par salle, impression PDF, et
   retour des groupes vers SIECLE. Cet export est lui aussi expérimental, en attendant les
   retours des établissements. » Visuel : le sélecteur des enseignants du visualiseur, le menu
   « Imprimer » de la fiche d'une classe, puis, comme à l'étape 1, la capture met en évidence
   l'encadré « Fonction expérimentale » que l'assistant d'export affiche déjà
   (`base_school_french/wizards/eleves_export.py`), avec le même bandeau incrusté.
7. **Carte de fin** — logo, « skolastix.app », « Open-source · GNU AGPL v3 », « Forum :
   skolastix.discourse.group ». Narration : la lecture du slogan, « Skolastix, la suite open-source
   qui s'adapte à votre établissement. » Slogan écrit : « La suite open-source qui s'adapte à votre établissement ».

## Voix (edge-tts)

edge-tts 7.2.8, installé sur la VM, échoue avec une erreur 403 sur toutes les voix : le service
de Microsoft a changé. La version 7.4.3 fonctionne (vérifié le 2027-01-01). Sa liste
(`--list-voices`) n'affiche que deux voix de France, Yves et Yvette, mais la synthèse accepte
aussi Rémy, Vivienne, Denise, Henri et Éloïse. Échantillons de la même phrase dans
`temp_video/voix/` (ignoré par git).

## Points à trancher

- Voix parmi les sept échantillons (`temp_video/voix/`) ; `fr-FR-RemyMultilingualNeural` en
  attendant.
- Fond musical discret sous l'animation (piste libre de droits) ou narration seule.
- Point d'exclamation de la scène 6 : le seul de la narration, à juger à l'écoute.
- Durée : l'animation dure 1 min 17 avec la narration actuelle (visée initiale : 45 à 55 s) ; la
  vidéo complète générée le 2027-01-01 durait 2 min 58 s, avant l'ajout de la scène
  4 bis. Pour raccourcir : resserrer les textes des scènes 3 et 6 et de l'étape 1.
- Carte de fin : renvoyer vers une démo en ligne le jour où elle existera.

## Mise en œuvre (2027-01-01)

- `intro_animation.html` : les huit scènes de l'acte 1 et la carte de fin (`?mode=outro`). La
  scène 6 montre les modules disponibles (Pré-rentrée, Emploi du temps annuel) et à venir, avec une
  ligne de légende, sans les citer dans la narration. `--intro-only` produit une vidéo courte de
  l'animation seule, avec sa voix.
- `generate_demo_edgetts.py` réécrit : narration (segments `a*`, `b*`, `c1_fin`), capture de
  l'animation et de la carte de fin (`capture_html()`), parcours de l'application sur les menus
  actuels, mises en évidence des fonctions expérimentales, montage en trois parties. Les anciens
  segments audio et la page de garde PIL sont supprimés.
- Étape 4 : l'assistant « Optimiser l'emploi du temps » plutôt que « Placement automatique » :
  ouvert depuis le menu, ce dernier n'a pas de « Paramètres avancés » (son seul réglage avancé ne
  vaut que pour une sélection de cours).
- Génération vérifiée le 2027-01-01 (Chromium du système, `SKOLASTIX_DEMO_CHROMIUM`) : toutes les
  étapes passent sauf le menu d'impression, corrigé ensuite (il est dans le menu « Actions » de
  la fiche) et pas encore revu en vidéo.
- La capture modifie la base de démonstration (optimisation arrêtée en cours, un cours déplacé) :
  la régénérer, ou la sauvegarder avant et la restaurer après.
- Après un glisser-déposer, une alerte « Règle enfreinte » (règle souple) peut rester affichée en
  bas à droite pendant l'étape 6.
