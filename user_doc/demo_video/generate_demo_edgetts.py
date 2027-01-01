# ruff: noqa: BLE001
# Script de la vidéo de présentation (Playwright, edge-tts, moviepy) : chaque étape est faite au
# mieux, une étape ratée (élément absent, réseau, voix indisponible) est affichée et
# l'enregistrement continue.
"""
Vidéo de présentation de Skolastix — génération automatique (voix edge-tts).

Le scénario (intention, messages, textes, découpage) est dans scenario.md, même dossier : le lire
avant de modifier ce script. La vidéo a trois parties, montées bout à bout :

1. **L'animation d'ouverture** — intro_animation.html, page HTML autonome (éditable et
   prévisualisable seule dans un navigateur), filmée par Playwright (capture_html()). Elle pose le
   message : un emploi du temps qui s'adapte à l'établissement, simple, complet, efficace ; un
   navigateur suffit ; logiciel open-source. Chaque scène dure le temps de sa narration : les durées
   passent à la page par son adresse (`?durations=…`).
2. **La démonstration dans l'application** — parcours Playwright dans le vrai frontend (Vue +
   Vite) relié au backend FastAPI, sur la base de démonstration (backend/app/demo/init_demo.py) :
   import STS-web, préparation de la rentrée, vœux, calcul, retouches à la main, exploitation.
   Les fonctions expérimentales (import STS-web, export SIECLE) sont signalées à l'image : leur
   encadré « Fonction expérimentale » est entouré et un bandeau est incrusté.
3. **La carte de fin** — même page HTML, `?mode=outro`.

La narration (edge-tts) est calée sur les scènes de l'animation, sur les horodatages réels des
étapes de la capture, puis sur la carte de fin (assemble()).

Historique : ce script a remplacé deux variantes antérieures, supprimées en décembre 2026
(consultables dans l'historique git) : V1 `generate_demo.py` (F5-TTS, clonage vocal) et V2
`generate_demo_gtts.py` (gTTS). La vidéo de janvier 2027 a remplacé la visite des menus par un
récit tourné vers l'utilisateur (scenario.md).

Pourquoi edge-tts : voix neuronales Microsoft Azure (celles du service payant Azure Speech, via le
point d'accès gratuit non officiel de la lecture à voix haute d'Edge), naturelles, avec un vrai
réglage de débit et de hauteur. Pas de quota publié, pas de garantie de service non plus : usage
ponctuel seulement.

Voix : `edge-tts --list-voices` n'affiche plus que deux voix de France (Yves, Yvette), mais la
synthèse accepte toujours fr-FR-RemyMultilingualNeural (retenue), VivienneMultilingualNeural,
DeniseNeural, HenriNeural et EloiseNeural (vérifié le 2027-01-01 avec edge-tts 7.4.3). **edge-tts
7.4.3 au moins** : la 7.2.8 échoue avec une erreur 403 sur toutes les voix (le service a changé).

INSTALLATION DES DÉPENDANCES :
------------------------------
# Dépendances système : ffmpeg (requis par MoviePy)
sudo apt update && sudo apt install -y python3-pip python3-venv ffmpeg

# Dépendances Python (edge-tts 7.4.3 au moins, voir plus haut)
pip install --no-cache-dir --upgrade playwright moviepy edge-tts requests --break-system-packages

# Navigateur Chromium de Playwright et ses dépendances système
playwright install --with-deps chromium
# À défaut, un Chromium déjà installé : SKOLASTIX_DEMO_CHROMIUM=/snap/bin/chromium

# edge-tts a besoin d'un accès réseau sortant (point d'accès non officiel Microsoft), sans clé.


EXÉCUTION :
-----------
# Prérequis : backend + frontend démarrés (./start_services.sh start) et base de démonstration
# fraîche (python -m backend.app.demo.init_demo). ATTENTION : la capture lance un placement
# automatique (arrêté au bout de quelques secondes) et déplace un cours à la main : elle modifie
# la base de démonstration.
python3 generate_demo_edgetts.py

# Montage seul : réutilise les dernières captures (application et animation), sans Playwright
python3 generate_demo_edgetts.py --assemble-only

# Version courte : l'animation, puis la carte de fin (sans l'adresse du forum) à la place de
# « Voyons-le au travail », avec leur voix ; ni services ni base de démonstration
# → DEMO_SKOLASTIX_INTRO_<horodatage>.mp4
python3 generate_demo_edgetts.py --intro-only

# Animation seule (pour la mettre au point) : ouvrir intro_animation.html dans un navigateur
# (?from=N démarre à la scène N, touche R pour rejouer ; ?mode=outro pour la carte de fin).

L'état de la dernière capture (last_meta_edgetts.json : chemins des vidéos brutes dans
temp_video/, horodatage de chaque étape, durées des scènes) permet le mode --assemble-only.
Sortie : DEMO_SKOLASTIX_<horodatage>.mp4.

VIDÉOS HORS DU DÉPÔT (audit d'architecture, TRANS-2 point 2) : les captures brutes (temp_video/),
l'état de la dernière capture (last_meta_edgetts.json) et la vidéo finale (DEMO_*.mp4) sont
ignorés par git (.gitignore) — ils se régénèrent par ce script, et un binaire versionné reste dans
l'historique pour toujours. Les segments audio (temp_audio/, quelques dizaines de Ko chacun) restent
versionnés : c'est le cache qui évite de rappeler edge-tts.

PUBLICATION SUR LE SITE (architecture.md § 27.G) : la vidéo et son image d'attente sont les pièces
jointes de la version GitHub `demo-video`, sous des noms fixes (skolastix.mp4, skolastix.jpg) ;
le workflow du site (.github/workflows/site.yml) les copie dans le site à chaque construction.
Les pièces jointes gardent le nom de leur fichier (le « #texte » de gh ne change que le libellé) :
copier d'abord la vidéo et l'image sous leurs noms fixes, par exemple dans /tmp/demo-video/ :
    mkdir -p /tmp/demo-video
    cp DEMO_SKOLASTIX_INTRO_<horodatage>.mp4 /tmp/demo-video/skolastix.mp4
    cp DEMO_SKOLASTIX_INTRO_<horodatage>.jpg /tmp/demo-video/skolastix.jpg
Première fois (--latest=false : cette version ne doit pas devenir la « Latest release ») ; sa
publication relance d'elle-même la construction du site :
    gh release create demo-video --latest=false --title "Vidéo de présentation" \
      --notes "Vidéo du site web (user_doc/demo_video/)" /tmp/demo-video/skolastix.mp4 /tmp/demo-video/skolastix.jpg
Les fois suivantes :
    gh release upload demo-video /tmp/demo-video/skolastix.mp4 /tmp/demo-video/skolastix.jpg --clobber
    gh workflow run site.yml     # remplacer une pièce jointe ne relance pas la construction du site


STRUCTURE DU SCRIPT :
--------------------
- CONFIGURATION : adresses, compte de démonstration (mêmes conventions que
  frontend/scripts/doc-screenshots/lib.mjs), réglages edge-tts, scènes de l'animation.
- AUDIO : un MP3 par segment de narration, mis en cache par hash du texte et des réglages.
- CAPTURE : capture_html() filme l'animation et la carte de fin ; capture() fait le parcours dans
  l'application. Les chemins de menu et les sélecteurs suivent le script des captures des guides
  (frontend/scripts/doc-screenshots/capture-chef-etablissement.mjs), rejoué par la CI à chaque
  version : en cas d'échec, le comparer d'abord à lui. L'historique des pièges de la capture
  (fermeture des modales, arrêt du calcul…) est dans les docstrings des aides.
- MONTAGE : assemble() met bout à bout animation, application et carte de fin, et cale l'audio.
"""
import asyncio
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import moviepy as mp
from playwright.async_api import async_playwright

# --- CONFIGURATION GÉNÉRALE ---
BASE_DIR = Path(__file__).parent.absolute()
ROOT_DIR = BASE_DIR.parent.parent
AUDIO_DIR = BASE_DIR / "temp_audio"
VIDEO_DIR = BASE_DIR / "temp_video"
AUDIO_DIR.mkdir(exist_ok=True)
VIDEO_DIR.mkdir(exist_ok=True)

BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
INTRO_HTML_PATH = BASE_DIR / "intro_animation.html"

# Skolastix est une app client-serveur (frontend Vite + backend FastAPI) : les deux services
# doivent tourner avant la capture. Mêmes conventions que start_services.sh et
# frontend/scripts/doc-screenshots/lib.mjs (BASE_URL, compte et base de démo).
BASE_URL = os.environ.get("SKOLASTIX_BASE_URL", "http://localhost:3000")
BACKEND_URL = "http://localhost:8000"
DEMO_DB = "timetable"
DEMO_IDENTIFIER = "demo@skolastix.app"
DEMO_PASSWORD = "Demo1234!"

# Chromium utilisé par Playwright : le sien (`playwright install chromium`) par défaut, ou un
# Chromium déjà installé sur la machine.
CHROMIUM_PATH = os.environ.get("SKOLASTIX_DEMO_CHROMIUM") or None

# Résolution des captures (animation, application, carte de fin) : elles DOIVENT être identiques.
# MoviePy ne réconcilie pas silencieusement deux résolutions différentes lors de la concaténation —
# un décalage a déjà produit un encodage corrompu (flash sur toute la vidéo montée).
VIDEO_WIDTH = 1440
VIDEO_HEIGHT = 900

APP_SETTINGS = {
    # Backend FastAPI + frontend Vite à démarrer avant la capture (voir start_services.sh).
    "services": [
        {
            "name": "backend",
            "port": 8000,
            "check_url": f"{BACKEND_URL}/",
            "cmd": ["bash", "-c", f"PYTHONPATH={ROOT_DIR} {BACKEND_DIR}/.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"],
            "cwd": ROOT_DIR,
        },
        {
            "name": "frontend",
            "port": 3000,
            "check_url": BASE_URL,
            "cmd": ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "3000"],
            "cwd": FRONTEND_DIR,
        },
    ],
}

# --- CONFIGURATION edge-tts (voix neuronales Microsoft Azure, gratuit, non officiel) ---
# Pas de clé API, pas de modèle local. Nécessite un accès réseau sortant.
#   - voice : voix neuronale nommée (voir la docstring pour les voix françaises utilisables) ;
#   - rate  : débit natif ("+15%", "-10%"), hauteur préservée ;
#   - pitch : décalage de hauteur ("+5Hz", "-10Hz").
# Pistes non utilisées : `volume`, et communicate.stream(), dont les événements WordBoundary
# permettraient de produire des sous-titres synchronisés.
EDGE_TTS_VOICE = "fr-FR-RemyMultilingualNeural"
# Alternatives : "fr-FR-VivienneMultilingualNeural" (femme, même génération), "fr-FR-DeniseNeural",
# "fr-FR-HenriNeural", "fr-FR-EloiseNeural", "fr-FR-YvesNeural", "fr-FR-YvetteNeural".
EDGE_TTS_RATE = "+0%"
EDGE_TTS_PITCH = "+0Hz"

# --- SEGMENTS DE VOIX OFF (textes : scenario.md) ---
# Préfixe « a » : scènes de l'animation ; « b » : étapes de la démonstration ; « c » : carte de fin.
script_segments = [
    # Animation d'ouverture (intro_animation.html), une voix par scène ; la scène 0 (titre) est muette.
    {"id": "a1_etablissements", "text": (
        "Un collège de douze classes et une cité scolaire sur deux sites n'ont pas le même emploi "
        "du temps à construire.")},
    {"id": "a2_dilemme", "text": (
        "Trop souvent, il faut choisir entre un outil simple qui bute sur les cas difficiles, et un "
        "outil complet qu'il faut des semaines pour maîtriser.")},
    {"id": "a3_adaptation", "text": (
        "Skolastix s'adapte. Chaque établissement n'utilise que les fonctions dont il a besoin ; "
        "les autres ne s'imposent pas, elles attendent le jour où il en aura l'usage.")},
    {"id": "a4_piliers", "text": (
        "Simple quand vos besoins sont simples. Complet quand ils ne le sont pas. Efficace dans les "
        "deux cas.")},
    {"id": "a4b_etapes", "text": (
        "De l'import de vos données à la remontée vers STS-web, le tableau de bord suit chaque "
        "étape : les besoins et les services, les élèves et les groupes, les cours, puis leur "
        "placement et les salles.")},
    {"id": "a5_calcul", "text": (
        "Le calcul place les cours et les salles sans jamais créer de conflit. Et vous gardez la "
        "main pour ajuster.")},
    {"id": "a6_open_source", "text": (
        "Il suffit d'un navigateur web : rien à installer sur le poste de l'utilisateur. Skolastix "
        "est un logiciel open-source. Tout le monde peut installer le serveur gratuitement, et contribuer "
        "à son amélioration !")},
    {"id": "a7_transition", "text": "Voyons-le au travail."},
    # Démonstration dans l'application (capture()).
    {"id": "b1_donnees", "text": (
        "Vous partez de vos données : un import STS-web, et les enseignants, les classes, les "
        "matières et les MEF sont là. Cet import est encore expérimental : nous attendons les "
        "retours des établissements pour le finaliser.")},
    {"id": "b2_rentree", "text": (
        "La répartition des moyens se prépare au même endroit : services, TRMD, puis les cours et "
        "les groupes sont générés à partir de la structure pédagogique.")},
    {"id": "b3_voeux", "text": (
        "Les vœux de chaque enseignant et de chaque classe se peignent sur une grille : "
        "indisponibilités, préférences, contraintes.")},
    {"id": "b4_calcul", "text": (
        "Le calcul place les cours. Ses réglages avancés restent repliés tant qu'on n'en a pas "
        "besoin. Pendant qu'il tourne, l'interface reste utilisable, et aucun emploi du temps ne "
        "peut être enregistré avec un conflit.")},
    {"id": "b5_main", "text": (
        "Vous retouchez ensuite par glisser-déposer. La carte de chaleur montre où le cours peut "
        "aller, et pourquoi il ne peut pas aller ailleurs.")},
    {"id": "b6_exploiter", "text": (
        "Emplois du temps par classe, par enseignant, par salle, impression PDF, et retour des "
        "groupes vers SIECLE. Cet export est lui aussi expérimental, en attendant les retours des "
        "établissements.")},
    # Carte de fin (intro_animation.html?mode=outro).
    {"id": "c1_fin", "text": "Skolastix, la suite open-source qui s'adapte à votre établissement."},
]

# Scènes de l'animation, dans l'ordre de intro_animation.html (SCENES) : segment de voix (None :
# muette) et durée minimale en secondes. Une scène dure le temps de sa voix plus SCENE_TAIL, sans
# descendre sous son minimum (l'animation garde le temps de se dérouler).
INTRO_SCENES = [
    (None, 3.5),                   # 0 — titre
    ("a1_etablissements", 6.0),    # 1 — deux établissements
    ("a2_dilemme", 6.5),           # 2 — le dilemme
    ("a3_adaptation", 9.0),        # 3 — Skolastix s'adapte
    ("a4_piliers", 6.5),           # 4 — trois piliers
    ("a4b_etapes", 9.0),           # 4 bis — les grandes étapes (d'après le tableau de bord)
    ("a5_calcul", 8.0),            # 5 — le calcul, puis la main
    ("a6_open_source", 8.5),       # 6 — navigateur et open-source
    ("a7_transition", 2.5),        # 7 — transition
]
# Version courte (--intro-only) : toutes les scènes sauf la dernière, puis la carte de fin (sans l'adresse du
# forum) à la place de la transition « Voyons-le au travail » (intro_animation.html?mode=short).
SHORT_SCENES = INTRO_SCENES[:-1] + [("c1_fin", 6.0)]
SCENE_TAIL = 1.0       # silence après la voix d'une scène
VOICE_LEAD = 0.35      # la voix démarre un peu après le début de sa scène
OUTRO_TAIL = 2.5       # la carte de fin reste affichée après sa voix


def intro_durations(durations, scenes=INTRO_SCENES):
    """Durée de chaque scène de l'animation, d'après la durée de sa voix ; la carte de fin reste
    affichée plus longtemps après sa voix (OUTRO_TAIL)."""
    return [
        round(max(minimum, durations.get(sid, 0) + VOICE_LEAD
                  + (OUTRO_TAIL if sid == "c1_fin" else SCENE_TAIL)) if sid else minimum, 2)
        for sid, minimum in scenes
    ]

# --- SERVICES ---
def is_port_open(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_for_service(service_config):
    import requests
    name = service_config["name"]
    port = service_config["port"]
    url = service_config.get("check_url")

    print(f"⏳ Attente de {name} sur le port {port}...")
    for i in range(40):
        if is_port_open(port):
            if url:
                try:
                    resp = requests.get(url, timeout=2)
                    if resp.status_code == 200:
                        print(f"  ✅ {name} opérationnel.")
                        return True
                except Exception:
                    pass
            else:
                print(f"  ✅ {name} (port ouvert).")
                return True

        if i % 5 == 0:
            print(f"🚀 [Tentative {i // 5 + 1}] Lancement de {name}...")
            subprocess.Popen(
                service_config["cmd"],
                cwd=str(service_config["cwd"]),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        time.sleep(3)
    return False


# --- AUDIO (edge-tts, voix neuronales Microsoft Azure — gratuit, non officiel, pas de clonage) ---
async def generate_audio():
    print(f"🎙️ Phase Audio edge-tts (voix {EDGE_TTS_VOICE}, rate {EDGE_TTS_RATE}, pitch {EDGE_TTS_PITCH})...")
    try:
        import edge_tts
    except Exception as e:
        print(f"  ❌ Erreur import edge-tts : {e}")
        print("     -> pip install edge-tts")
        return {s['id']: 5.0 for s in script_segments}, {}

    durations = {}
    paths_map = {}
    for segment in script_segments:
        # Voix/rate/pitch font partie du hash : en changer invalide le cache et régénère, comme
        # un changement de texte.
        cache_key = f"{segment['text']}|{EDGE_TTS_VOICE}|{EDGE_TTS_RATE}|{EDGE_TTS_PITCH}"
        text_hash = hashlib.md5(cache_key.encode()).hexdigest()
        # Tag "_edgetts_" dans le nom de fichier ET dans le glob de nettoyage : hérité de l'époque
        # où temp_audio/ était partagé avec l'ancienne variante gTTS (qui produisait aussi des
        # .mp3), pour que chaque moteur ne nettoie que ses propres fichiers. Conservé : il ne gêne
        # pas, et le retirer invaliderait le cache audio existant.
        path = AUDIO_DIR / f"{segment['id']}_edgetts_{text_hash}.mp3"

        # Nettoyage des anciens fichiers edge-tts pour cet ID si le texte/voix/réglage a changé
        for old_file in AUDIO_DIR.glob(f"{segment['id']}_edgetts_*.mp3"):
            if old_file.name != path.name:
                old_file.unlink()

        if path.exists() and path.stat().st_size > 0:
            try:
                clip = mp.AudioFileClip(str(path))
                durations[segment['id']] = clip.duration
                clip.close()
                paths_map[segment['id']] = path
                print(f"  ✅ {segment['id']} (cache : {durations[segment['id']]:.1f}s)")
                continue
            except Exception:
                pass

        print(f"  🎙️ Génération {segment['id']} (nouveau texte/réglage détecté)...")
        try:
            communicate = edge_tts.Communicate(
                segment['text'], voice=EDGE_TTS_VOICE, rate=EDGE_TTS_RATE, pitch=EDGE_TTS_PITCH,
            )
            await communicate.save(str(path))
            clip = mp.AudioFileClip(str(path))
            durations[segment['id']] = clip.duration
            clip.close()
            paths_map[segment['id']] = path
            print(f"    -> OK ({durations[segment['id']]:.1f}s)")
        except Exception as e:
            print(f"    ❌ Échec (vérifier l'accès réseau, endpoint Microsoft non officiel) : {e}")
            durations[segment['id']] = 5.0
    return durations, paths_map


# --- UTILITAIRES CAPTURE ---
async def install_cursor(page):
    """Injections du code JS pour le curseur (définition des fonctions et style)."""
    js_code = """
    window.setupFakeCursor = function() {
        if (document.getElementById('fake-cursor')) return;
        const cursor = document.createElement('div');
        cursor.id = 'fake-cursor';
        cursor.style.position = 'absolute';
        cursor.style.zIndex = '99999';
        cursor.style.width = '20px';
        cursor.style.height = '20px';
        cursor.style.borderRadius = '50%';
        cursor.style.backgroundColor = 'red';
        cursor.style.border = '2px solid white';
        cursor.style.pointerEvents = 'none';
        cursor.style.transition = 'all 0.5s ease-out';
        cursor.style.boxShadow = '0 0 10px rgba(0,0,0,0.5)';
        cursor.style.left = '0px';
        cursor.style.top = '0px';
        document.body.appendChild(cursor);

        window.moveCursor = (x, y) => {
          cursor.style.left = (x - 10) + 'px';
          cursor.style.top = (y - 10) + 'px';
        };

        window.clickCursor = () => {
          cursor.style.transform = 'scale(0.8)';
          cursor.style.backgroundColor = 'orange';
          setTimeout(() => {
            cursor.style.transform = 'scale(1)';
            cursor.style.backgroundColor = 'red';
          }, 200);
        };
    };
    window.setupFakeCursor();
    """
    await page.add_init_script(js_code)
    try:
        await page.evaluate(js_code)
    except Exception:
        pass


async def move_cursor(page, selector=None, x=None, y=None):
    """Déplace le pointeur rouge vers un élément ou des coordonnées."""
    await page.evaluate("if(window.setupFakeCursor) window.setupFakeCursor();")

    if selector:
        try:
            box = await page.locator(selector).first.bounding_box()
            if box:
                x = box['x'] + box['width'] / 2
                y = box['y'] + box['height'] / 2
        except Exception:
            pass

    if x is not None and y is not None:
        try:
            await page.evaluate(f"if(window.moveCursor) window.moveCursor({x}, {y})")
            await asyncio.sleep(0.6)
        except Exception:
            pass


async def move_cursor_to_locator(page, locator):
    """Déplace le curseur vers un Locator déjà résolu (utile après un .filter()/hasText)."""
    try:
        box = await locator.bounding_box()
        if box:
            await move_cursor(page, None, box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    except Exception:
        pass


async def close_modal(page):
    """Ferme une modale/popin ouverte. BaseModal.vue (wizards) N'A PAS de handler Escape — appuyer
    sur Echap est un no-op qui laisse la modale ouverte et bloque tous les clics suivants (piège
    découvert en testant ce script : une modale restée ouverte après 02_import_siecle a fait
    échouer les 8 segments suivants en timeout). Seuls un clic sur .btn-close (BaseModal, CoursePopin)
    ou en dehors de la modale la ferment. .btn-close est réutilisé tel quel dans les deux contextes,
    donc cibler la première instance visible suffit (une seule modale/popin ouverte à la fois)."""
    try:
        btn = page.locator(".btn-close").first
        if await btn.count() > 0:
            await btn.click(timeout=3000)
            await asyncio.sleep(0.3)
    except Exception:
        pass


async def stop_solver_if_running(page, timeout=3000, wait_gone_timeout=30000, wait_backend_timeout=15000):
    """Arrête un calcul encore en cours et ferme sa fenêtre (SolverProgressOverlay.vue). Sans ça, la
    fenêtre plein écran reste affichée et bloque tous les clics des étapes suivantes (piège vu en
    testant ce script : chaque clic de menu échouait en 30 s, « solver-overlay-fullscreen intercepts
    pointer events »). close_modal() ne suffit pas : cette fenêtre n'a pas de .btn-close.

    Deux temps depuis la refonte de la fenêtre de calcul (2026-12-29) : le bouton « Arrêter et
    garder le résultat » arrête le calcul, puis la fenêtre affiche un bilan, fermé par « Fermer ».
    L'arrêt est asynchrone : on attend le bilan, puis la disparition réelle de la fenêtre, plutôt
    qu'une pause fixe.

    Piège plus ancien, gardé : quand le calcul tourne sur le serveur, son état (SolverState) peut
    mettre un moment à repasser à "NOT_SOLVING" après la disparition de la fenêtre ; tant que ce
    n'est pas fait, lancer un autre calcul est un NO-OP SILENCIEUX côté backend (le RPC répond
    quand même « success »). D'où le sondage de GET /api/solver/status ci-dessous."""
    overlay = page.locator(".solver-overlay-fullscreen")
    try:
        if await overlay.count() > 0:
            stop_btn = overlay.get_by_role("button", name="Arrêter et garder le résultat")
            if await stop_btn.count() > 0:
                await move_cursor_to_locator(page, stop_btn)
                await stop_btn.click(timeout=timeout)
            close_btn = overlay.get_by_role("button", name="Fermer", exact=True)
            await close_btn.wait_for(state="visible", timeout=wait_gone_timeout)
            await asyncio.sleep(1.5)       # le bilan reste lisible un instant
            await move_cursor_to_locator(page, close_btn)
            await close_btn.click(timeout=timeout)
            await overlay.wait_for(state="detached", timeout=wait_gone_timeout)
    except Exception as e:
        print(f"  ⚠️  Fermeture de la fenêtre du calcul : {e}")

    try:
        deadline = time.time() + wait_backend_timeout / 1000
        while time.time() < deadline:
            resp = await page.request.get(
                f"{BASE_URL}/api/solver/status",
                headers={"X-Skolastix-Database": DEMO_DB},
            )
            if resp.ok:
                data = await resp.json()
                if data.get("status") == "NOT_SOLVING":
                    return
            await asyncio.sleep(0.5)
    except Exception:
        pass


async def submit_wizard_step(page, timeout=8000):
    """Clique le bouton de soumission de l'étape courante d'un GenericWizard (GenericForm.vue,
    bouton primary type=submit dans .form-actions ; réutilisé tel quel par le wizard). Best-effort
    seulement : si l'étape a des champs obligatoires non pré-remplis, le clic peut échouer côté
    validation front sans lever d'exception Playwright — dans ce cas la modale reste simplement
    affichée, ce qui est un repli visuel acceptable pour la démo. Retourne True si un clic a eu lieu.

    Piège découvert en creusant l'échec reproductible de l'étape 9 (Optimiser) : `.count()` est
    une lecture INSTANTANÉE du DOM, pas une attente — contrairement à `.click()`, qui attend
    l'actionabilité. Le wizard charge ses valeurs par défaut de façon asynchrone
    (WizardOptimizeTimetable.read()) avant de rendre le formulaire ; sur cette étape précise, plus
    tardive dans la démo (session déjà bien chargée en interactions), ce rendu met parfois plus de
    temps que le tour d'horloge suivant .wait_for_selector(".generic-wizard") — le `count()`
    tombait alors à 0 et la fonction abandonnait aussitôt sans jamais retenter, alors que le
    bouton apparaissait une fraction de seconde plus tard. `wait_for(state="visible")` attend
    réellement l'apparition au lieu d'un simple instantané."""
    try:
        btn = page.locator(".generic-wizard .form-actions button[type='submit']").first
        await btn.wait_for(state="visible", timeout=timeout)
        await btn.click(timeout=3000)
        return True
    except Exception:
        pass
    return False


async def open_tree_path(page, titles, animate=True):
    """Portage Python de frontend/scripts/doc-screenshots/lib.mjs::openTreePath.

    Ouvre un chemin dans l'arborescence de gauche (NotebooksTree.vue) par les libellés
    affichés, ex. open_tree_path(page, ["Emploi du temps", "Classes", "Liste"]).
    """
    header = page.locator(".nav-group-header", has_text=titles[0]).first
    await header.wait_for(state="visible")
    if animate:
        await move_cursor_to_locator(page, header)
        await page.evaluate("window.clickCursor()")
    if "open" not in (await header.get_attribute("class") or ""):
        await header.click()

    # Dans une rubrique, à toute profondeur : sous-rubrique (.menu-group) dépliée si besoin, écran
    # (.menu-leaf) ouvert. Les entrées suivent l'en-tête de leur rubrique (MenuCollapse.vue).
    for title in titles[1:]:
        row = (
            header.locator("xpath=following-sibling::*[1]")
            .locator(":scope > .menu-children-inner > .menu-row", has_text=title)
            .first
        )
        await row.wait_for(state="visible")
        if animate:
            await move_cursor_to_locator(page, row)
            await page.evaluate("window.clickCursor()")
        row_class = await row.get_attribute("class") or ""
        if "menu-group" not in row_class:
            await row.click()
            return
        if "open" not in row_class:
            await row.click()
        header = row




async def launch_browser(p):
    """Chromium de Playwright, ou celui désigné par SKOLASTIX_DEMO_CHROMIUM."""
    return await p.chromium.launch(headless=True, executable_path=CHROMIUM_PATH)


# --- MISES EN ÉVIDENCE À L'IMAGE (fonctions expérimentales) ---
# Injectées dans la page au moment voulu : un contour ambre autour d'un élément, et un bandeau
# incrusté en bas de l'écran. Couleurs : ambre des avertissements (frontend/src/assets/tokens.css).
DEMO_MARKS_JS = """
window.demoHighlight = (selector) => {
  const el = document.querySelector(selector);
  if (!el) return false;
  el.scrollIntoView({ block: 'center', behavior: 'smooth' });
  el.dataset.demoMark = '1';
  el.style.transition = 'box-shadow .4s ease';
  el.style.boxShadow = '0 0 0 3px #fff, 0 0 0 7px #B45309';
  return true;
};
window.demoBanner = (text) => {
  let b = document.getElementById('demo-banner');
  if (!b) {
    b = document.createElement('div');
    b.id = 'demo-banner';
    Object.assign(b.style, {
      position: 'fixed', left: '50%', bottom: '36px', transform: 'translate(-50%, 12px)', zIndex: 99998,
      background: '#FFFBEB', color: '#B45309', border: '2px solid #FDE68A', borderRadius: '999px',
      padding: '14px 28px', font: '600 22px Inter, system-ui, sans-serif', opacity: '0',
      boxShadow: '0 14px 32px rgba(17,32,30,0.18)', transition: 'opacity .4s ease, transform .4s ease',
      pointerEvents: 'none', whiteSpace: 'nowrap',
    });
    document.body.appendChild(b);
  }
  b.textContent = text;
  requestAnimationFrame(() => { b.style.opacity = '1'; b.style.transform = 'translate(-50%, 0)'; });
};
window.demoClear = () => {
  document.getElementById('demo-banner')?.remove();
  document.querySelectorAll('[data-demo-mark]').forEach((el) => { el.style.boxShadow = ''; delete el.dataset.demoMark; });
};
"""
EXPERIMENTAL_BANNER = "Fonction expérimentale — vos retours sont attendus"


async def mark_experimental(page):
    """Entoure l'encadré « Fonction expérimentale » de l'assistant ouvert et incruste le bandeau."""
    try:
        await page.wait_for_selector(".generic-wizard .sk-callout", timeout=10000)
        await page.evaluate(DEMO_MARKS_JS)
        await move_cursor(page, ".generic-wizard .sk-callout")
        await page.evaluate("window.demoHighlight('.generic-wizard .sk-callout')")
        await asyncio.sleep(0.6)
        await page.evaluate("text => window.demoBanner(text)", EXPERIMENTAL_BANNER)
        print("  ✅ Encadré « Fonction expérimentale » mis en évidence")
    except Exception as e:
        print(f"  ⚠️  Mise en évidence de l'encadré : {e}")


async def clear_marks(page):
    try:
        await page.evaluate("window.demoClear && window.demoClear()")
    except Exception:
        pass


async def open_record_tab(page, tree_path, record_value, tab_label):
    """Ouvre un écran liste-fiche, sélectionne l'enregistrement dont une cellule éditable vaut
    `record_value` (à défaut, la première ligne) puis l'onglet `tab_label` de sa fiche. Même logique
    que capture-chef-etablissement.mjs (classes, onglet « Contraintes fixes ») : la liste est
    éditable en ligne, le nom est la valeur d'un <input>, d'où input[value]."""
    await open_tree_path(page, tree_path)
    rows = page.locator("tr.body-tr")
    await rows.first.wait_for(state="visible", timeout=15000)
    row = rows.filter(has=page.locator(f'input[value="{record_value}"]')).first if record_value else rows.first
    if record_value and await row.count() == 0:
        row = rows.first
    cell = row.locator("td.body-td").nth(1)
    await move_cursor_to_locator(page, cell)
    await page.evaluate("window.clickCursor()")
    await cell.click()
    if tab_label:
        tab = page.get_by_role("tab", name=tab_label, exact=True)
        await move_cursor_to_locator(page, tab)
        await tab.click()


async def drag_course_to_free_slot(page, course, steps=18):
    """Glisser-déposer d'un cours vers un créneau possible, à la souris (la grille réagit aux
    événements pointeur), le faux curseur suivant le mouvement. La carte de chaleur s'affiche dès
    que le déplacement commence : on choisit alors un créneau sans icône de conflit (aucune règle
    stricte enfreinte), pour que le dépôt n'ouvre pas la fenêtre de conflit."""
    sb = await course.bounding_box()
    if not sb:
        return False
    x0, y0 = sb["x"] + sb["width"] / 2, sb["y"] + min(18, sb["height"] / 2)
    await move_cursor(page, None, x0, y0)
    await page.mouse.move(x0, y0)
    await page.mouse.down()
    await page.mouse.move(x0 + 10, y0 + 10, steps=3)
    free = page.locator(".heatmap-overlay:not(:has(.heatmap-icons))")
    try:
        await free.first.wait_for(state="attached", timeout=15000)
    except Exception:
        await page.mouse.up()
        return False
    await asyncio.sleep(0.6)
    target = free.nth(await free.count() // 3)
    tb = await target.bounding_box()
    if not tb:
        await page.mouse.up()
        return False
    x1, y1 = tb["x"] + tb["width"] / 2, tb["y"] + min(18, tb["height"] / 2)
    for i in range(1, steps + 1):
        x, y = x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps
        await page.mouse.move(x, y)
        await page.evaluate(f"window.moveCursor && window.moveCursor({x}, {y})")
        await asyncio.sleep(0.07)
    await asyncio.sleep(0.9)       # la carte de chaleur reste visible sous le cours déplacé
    await page.mouse.up()
    return True


# --- CAPTURE DE L'ANIMATION ET DE LA CARTE DE FIN (intro_animation.html) ---
async def capture_html(query, expected_seconds, label):
    """Filme intro_animation.html avec `query` (par ex. `?durations=…` ou `?mode=outro&…`).

    Rien à cliquer : la page se joue seule au chargement et pose <body data-done="1"> à la fin.
    L'enregistrement commence à la création de la page, avant la navigation : on mesure ce délai
    (`lead`) pour le couper au montage. Retourne (chemin de la vidéo, lead en secondes)."""
    print(f"🎬 Capture de {label} ({expected_seconds:.1f}s) — {INTRO_HTML_PATH.name}{query}")
    async with async_playwright() as p:
        browser = await launch_browser(p)
        context = await browser.new_context(
            record_video_dir=str(VIDEO_DIR),
            viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT},
            record_video_size={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT},
        )
        page = await context.new_page()
        t_created = time.time()
        await page.goto(INTRO_HTML_PATH.as_uri() + query, wait_until="load", timeout=15000)
        lead = time.time() - t_created
        try:
            await page.wait_for_selector("body[data-done='1']", state="attached",
                                         timeout=int((expected_seconds + 15) * 1000))
        except Exception as e:
            print(f"  ⚠️  Fin de l'animation non signalée : {e}")
        await asyncio.sleep(0.6)
        await context.close()
        video_path = await page.video.path()
        await browser.close()
        print(f"  ✅ {label} capturé(e) (début coupé au montage : {lead:.2f}s)")
        return str(video_path), lead


# --- CAPTURE DE L'APPLICATION ---
async def capture(durations):
    print(f"🎥 Phase Capture de l'application (Playwright) — cible : {BASE_URL}")
    async with async_playwright() as p:
        browser = await launch_browser(p)
        context = await browser.new_context(
            record_video_dir=str(VIDEO_DIR),
            viewport={'width': VIDEO_WIDTH, 'height': VIDEO_HEIGHT},
            record_video_size={'width': VIDEO_WIDTH, 'height': VIDEO_HEIGHT}
        )
        page = await context.new_page()
        await install_cursor(page)

        start_capture_time = time.time()

        def get_v_time():
            return time.time() - start_capture_time

        class SyncNarrator:
            """Gère la synchronisation entre les actions de capture et la narration audio."""

            def __init__(self, durations, time_func):
                self.durations = durations
                self.get_v_time = time_func
                self.current_id = None
                self.start_v_time = 0
                self.timestamps = {}

            async def start(self, segment_id):
                if self.current_id:
                    raise RuntimeError(
                        f"❌ ERREUR SYNCHRO : Impossible de démarrer '{segment_id}' car "
                        f"'{self.current_id}' est encore en cours. Appelez .end() d'abord."
                    )
                if segment_id not in self.durations:
                    print(f"⚠️  Attention : ID audio '{segment_id}' inconnu.")
                    return
                self.current_id = segment_id
                self.start_v_time = self.get_v_time()
                self.timestamps[segment_id] = self.start_v_time
                print(f"🎙️ [Sync Start] {segment_id} à {self.start_v_time:.1f}s")

            async def end(self, padding=0.5):
                if not self.current_id:
                    return
                duration = self.durations.get(self.current_id, 5.0)
                target_end = self.start_v_time + duration + padding
                now = self.get_v_time()
                if now < target_end:
                    wait_time = target_end - now
                    print(f"⏳ [Sync Wait] Pause de {wait_time:.1f}s pour finir '{self.current_id}'...")
                    while self.get_v_time() < target_end:
                        await asyncio.sleep(0.1)
                else:
                    print(f"✅ [Sync OK] '{self.current_id}' terminé avant la fin de l'action.")
                self.current_id = None

        narrator = SyncNarrator(durations, get_v_time)
        page.on("dialog", lambda dialog: print(f"💬 Dialogue : {dialog.message}") or asyncio.create_task(dialog.accept()))

        try:
            # --- Connexion (hors vidéo : le montage coupe tout ce qui précède b1) ---
            # Authentification réelle par l'API, comme frontend/scripts/doc-screenshots/lib.mjs
            # ::loginAsDemo, puis cookie de la base courante (posé d'habitude par SelectDatabase.vue).
            print("🎬 Connexion au compte de démonstration (coupée au montage)")
            await page.goto(f"{BASE_URL}/login?db={DEMO_DB}", wait_until="load", timeout=30000)
            resp = await page.request.post(
                f"{BASE_URL}/api/auth/login/local",
                headers={"X-Skolastix-Database": DEMO_DB},
                data={"identifier": DEMO_IDENTIFIER, "password": DEMO_PASSWORD},
            )
            if not resp.ok:
                print(f"  ⚠️  Échec de connexion démo : {resp.status} {await resp.text()}")
            await context.add_cookies([{"name": "skolastix_db", "value": DEMO_DB, "url": BASE_URL}])
            await page.goto(BASE_URL, wait_until="load", timeout=30000)
            # Premier chargement du serveur de développement : les écrans se compilent à la demande.
            await page.wait_for_selector(".nav-group-header", timeout=90000)
            await page.wait_for_selector("text=Points à traiter", timeout=30000)
            await asyncio.sleep(1.5)
            print("  ✅ Connecté, tableau de bord affiché")

            # --- b1. Partir de ses données : import STS-web (expérimental) ---
            await narrator.start("b1_donnees")
            print("🎬 Import / exports — Importer un flux STS-web")
            try:
                await open_tree_path(page, ["Import / exports", "Flux STS-Web", "Importer un flux STS-web"])
                await page.wait_for_selector(".generic-wizard", timeout=15000)
                await asyncio.sleep(max(1.5, durations.get("b1_donnees", 8) * 0.45))
                await mark_experimental(page)
                await asyncio.sleep(3.5)
            except Exception as e:
                print(f"  ⚠️  Import STS-web : {e}")
            finally:
                await clear_marks(page)
                # Fermeture systématique : une modale restée ouverte bloque tous les clics
                # des étapes suivantes (voir close_modal).
                await close_modal(page)
            await narrator.end(padding=0.6)

            # --- b2. Préparer la rentrée : services, TRMD, génération des cours ---
            await narrator.start("b2_rentree")
            print("🎬 Pré-rentrée — Services par classe, TRMD, Générer les cours")
            try:
                await open_tree_path(page, ["Pré-rentrée", "1. Besoins", "Services par classe"])
                await asyncio.sleep(0.8)
                first_row = page.locator("tr.body-tr").first
                await first_row.wait_for(state="visible", timeout=15000)
                await move_cursor_to_locator(page, first_row)
                await first_row.locator("td.body-td").nth(1).click()
                print("  ✅ Services d'une classe affichés")
                await asyncio.sleep(2.2)
            except Exception as e:
                print(f"  ⚠️  Services par classe : {e}")
            try:
                await open_tree_path(page, ["Pré-rentrée", "1. Besoins", "TRMD"])
                print("  ✅ TRMD affiché")
                await asyncio.sleep(2.6)
            except Exception as e:
                print(f"  ⚠️  TRMD : {e}")
            try:
                await open_tree_path(page, ["Pré-rentrée", "4. Cours", "Générer les cours"])
                await page.wait_for_selector(".generic-wizard", timeout=15000)
                print("  ✅ Assistant « Générer les cours » affiché")
                await asyncio.sleep(2.2)
            except Exception as e:
                print(f"  ⚠️  Générer les cours : {e}")
            finally:
                await close_modal(page)
            await narrator.end(padding=0.6)

            # --- b3. Vœux d'un enseignant, puis d'une classe (onglet « Contraintes fixes ») ---
            await narrator.start("b3_voeux")
            print("🎬 Ressources — vœux d'un enseignant, puis d'une classe")
            try:
                await open_record_tab(page, ["Ressources", "Enseignants"], None, "Contraintes fixes")
                await page.wait_for_selector("text=Outil Vœu", timeout=15000)
                print("  ✅ Grille de vœux d'un enseignant affichée")
                await asyncio.sleep(2.8)
            except Exception as e:
                print(f"  ⚠️  Vœux d'un enseignant : {e}")
            try:
                await open_record_tab(page, ["Ressources", "Classes"], "6E1", "Contraintes fixes")
                await page.wait_for_selector("text=Outil Vœu", timeout=15000)
                print("  ✅ Grille de vœux de la classe 6E1 affichée")
                await asyncio.sleep(2.5)
            except Exception as e:
                print(f"  ⚠️  Vœux d'une classe : {e}")
            await narrator.end(padding=0.6)

            # --- b4. Calcul : « Optimiser l'emploi du temps », ses paramètres avancés repliés, puis
            # le calcul lancé et arrêté au bout de quelques secondes. (L'assistant « Placement
            # automatique » ouvert depuis le menu n'a pas de pli : son seul réglage avancé ne vaut
            # que pour une sélection de cours.) ---
            await narrator.start("b4_calcul")
            print("🎬 Emploi du temps — Optimiser l'emploi du temps (paramètres avancés, calcul)")
            try:
                await open_tree_path(page, ["Emploi du temps", "Optimiser l'emploi du temps"])
                await page.wait_for_selector(".generic-wizard", timeout=15000)
                await asyncio.sleep(1.5)
                fold = page.locator(".generic-wizard .form-fold-toggle", has_text="Paramètres avancés").first
                await fold.wait_for(state="visible", timeout=10000)
                await move_cursor_to_locator(page, fold)
                await page.evaluate("window.clickCursor()")
                await fold.click()
                print("  ✅ Paramètres avancés dépliés")
                await asyncio.sleep(2.5)
                await fold.click()
                await asyncio.sleep(0.8)
            except Exception as e:
                print(f"  ⚠️  Paramètres avancés : {e}")
            try:
                # Soumission best-effort (voir submit_wizard_step) : à défaut, on reste sur l'assistant.
                submit = page.locator(".generic-wizard .form-actions button[type='submit']").first
                await move_cursor_to_locator(page, submit)
                await submit_wizard_step(page)
                try:
                    await page.wait_for_selector(".solver-overlay-fullscreen", timeout=12000)
                    print("  ✅ Fenêtre du calcul affichée")
                    await asyncio.sleep(4)
                except Exception:
                    print("  ⚠️  Fenêtre du calcul non atteinte, assistant affiché à la place")
                    await asyncio.sleep(1.5)
            except Exception as e:
                print(f"  ⚠️  Calcul : {e}")
            finally:
                await stop_solver_if_running(page)
                await close_modal(page)
            await narrator.end(padding=0.6)

            # --- b5. Visualiseur : une classe, la fiche du cours et la carte de chaleur, puis un
            # cours déplacé par glisser-déposer vers un créneau possible ---
            await narrator.start("b5_main")
            print("🎬 Visualiseur — classe 6E1, carte de chaleur, glisser-déposer")
            try:
                await open_tree_path(page, ["Emploi du temps", "Visualiseur"])
                await page.wait_for_selector(".grid-settings-trigger", timeout=20000)
                await page.wait_for_selector("[data-course-id]", timeout=20000)
                # Sélecteur « Classes » : « Seulement » isole 6E1 (comme le script des guides).
                picker = page.locator(".rfp").filter(has=page.locator(".rfp-label", has_text="Classes")).first
                await picker.locator(".rfp-trigger").click()
                await page.locator(".rfp-popover input").fill("6E1")
                row = page.locator(".rfp-popover .rfp-option").filter(
                    has=page.locator(".rfp-name", has_text="6E1")).first
                await row.hover()
                await row.locator(".rfp-only").click()
                await page.keyboard.press("Escape")
                await asyncio.sleep(1.2)
                course = page.locator(".grid-wrapper [data-course-id]").last
                await move_cursor_to_locator(page, course)
                await page.evaluate("window.clickCursor()")
                await course.click()
                await page.wait_for_selector(".heatmap-overlay", timeout=20000)
                print("  ✅ Fiche du cours et carte de chaleur affichées")
                await asyncio.sleep(2.5)
                await page.keyboard.press("Escape")
                await asyncio.sleep(0.6)
            except Exception as e:
                print(f"  ⚠️  Visualiseur : {e}")
            try:
                course = page.locator(".grid-wrapper [data-course-id]").last
                if await drag_course_to_free_slot(page, course):
                    print("  ✅ Cours déplacé par glisser-déposer")
                else:
                    print("  ⚠️  Glisser-déposer : aucun créneau possible trouvé")
                await asyncio.sleep(1.5)
                await close_modal(page)
            except Exception as e:
                print(f"  ⚠️  Glisser-déposer : {e}")
            await narrator.end(padding=0.6)

            # --- b6. Exploiter : autres vues, impression, export SIECLE (expérimental) ---
            await narrator.start("b6_exploiter")
            print("🎬 Visualiseur par enseignant, impression, export SIECLE")
            try:
                picker = page.locator(".rfp").filter(has=page.locator(".rfp-label", has_text="Enseignants")).first
                if await picker.count() > 0:
                    trigger = picker.locator(".rfp-trigger")
                    await move_cursor_to_locator(page, trigger)
                    await trigger.click()
                    await asyncio.sleep(1.8)
                    await page.keyboard.press("Escape")
            except Exception as e:
                print(f"  ⚠️  Sélecteur des enseignants : {e}")
            try:
                await open_record_tab(page, ["Ressources", "Classes"], "6E1", None)
                # L'impression d'une fiche est rangée dans le menu « Actions » de son en-tête,
                # sous l'intitulé « Imprimer » (useFormActions.ts, architecture.md § 15.AH).
                actions_btn = page.locator(".form-header-actions").get_by_role("button", name="Actions").first
                await actions_btn.wait_for(state="visible", timeout=10000)
                await move_cursor_to_locator(page, actions_btn)
                await page.evaluate("window.clickCursor()")
                await actions_btn.click()
                print("  ✅ Menu « Actions » déroulé (rubrique « Imprimer »)")
                await asyncio.sleep(2.0)
                await page.keyboard.press("Escape")
            except Exception as e:
                print(f"  ⚠️  Impression : {e}")
            try:
                await open_tree_path(page, ["Import / exports", "Flux SIECLE BEE",
                                            "Exporter le rattachement élèves/groupes vers SIECLE"])
                await page.wait_for_selector(".generic-wizard", timeout=15000)
                await asyncio.sleep(0.8)
                await mark_experimental(page)
                await asyncio.sleep(3.5)
            except Exception as e:
                print(f"  ⚠️  Export SIECLE : {e}")
            finally:
                await clear_marks(page)
                await close_modal(page)
            await narrator.end(padding=1.2)

        except Exception as e:
            print(f"  ❌ Erreur critique pendant la capture : {e}")

        await context.close()
        video_path = await page.video.path()
        await browser.close()
        return str(video_path), narrator.timestamps


# --- MONTAGE ---
def assemble(intro_path, intro_lead, scene_durations, app_path, timestamps, outro_path, outro_lead,
             outro_duration, durations, audio_paths):
    """Animation, puis application (à partir de la première étape narrée), puis carte de fin ;
    chaque voix est posée à son instant, sans jamais en chevaucher une autre."""
    print("🎬 Phase Montage Final...")
    for path in (intro_path, app_path, outro_path):
        if not path or not os.path.exists(path):
            print(f"  ❌ Vidéo source introuvable : {path}")
            return

    intro_len = sum(scene_durations)
    intro_src = mp.VideoFileClip(intro_path)
    intro = intro_src.subclipped(intro_lead, min(intro_src.duration, intro_lead + intro_len))

    app_src = mp.VideoFileClip(app_path)
    first_step = min(timestamps.values()) if timestamps else 0.0
    cut = max(0.0, first_step - 0.4)
    app = app_src.subclipped(cut, app_src.duration)

    outro_src = mp.VideoFileClip(outro_path)
    outro = outro_src.subclipped(outro_lead, min(outro_src.duration, outro_lead + outro_duration))

    video = mp.concatenate_videoclips([intro, app, outro])

    # Instant de chaque voix dans la vidéo montée.
    starts = {}
    t = 0.0
    for (sid, _), dur in zip(INTRO_SCENES, scene_durations, strict=True):
        if sid:
            starts[sid] = t + VOICE_LEAD
        t += dur
    offset = intro.duration - cut
    for sid, ts in timestamps.items():
        starts[sid] = offset + ts
    starts["c1_fin"] = intro.duration + app.duration + 0.6

    audio_clips = []
    last_audio_end = 0.0
    overlaps = []
    for sid, t_start in sorted(starts.items(), key=lambda kv: kv[1]):
        path = audio_paths.get(sid)
        if not path or not path.exists():
            continue
        actual = max(t_start, last_audio_end)
        if actual > t_start:
            overlaps.append(f"{sid} (décalé de {actual - t_start:.2f}s)")
        print(f"  🔊 Calage {sid} à {actual:.1f}s")
        clip = mp.AudioFileClip(str(path)).with_start(actual)
        audio_clips.append(clip)
        last_audio_end = actual + clip.duration + 0.4

    if overlaps:
        print("\n" + "!" * 60)
        print("⚠️  ALERTE SYNCHRO : des chevauchements de voix ont été évités :")
        for msg in overlaps:
            print(f"   - {msg}")
        print("💡 Allonger la scène ou l'étape concernée (INTRO_SCENES, pauses de capture()).")
        print("!" * 60 + "\n")

    if audio_clips:
        video = video.with_audio(mp.CompositeAudioClip(audio_clips))
        if last_audio_end > video.duration:
            print(f"⚠️  La voix dépasse la vidéo de {last_audio_end - video.duration:.1f}s : image figée ajoutée.")
            last_frame = video.get_frame(video.duration - 0.05)
            freeze = mp.ImageClip(last_frame).with_duration(last_audio_end - video.duration + 1.0).with_start(video.duration)
            video = mp.CompositeVideoClip([video, freeze])

    out = BASE_DIR / f"DEMO_SKOLASTIX_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    print(f"💾 Génération de {out}...")
    video.write_videofile(str(out), codec="libx264", audio_codec="aac", fps=24)
    print(f"✨ TERMINÉ ! Fichier : {out} ({video.duration:.0f}s)")


def assemble_intro(intro_path, intro_lead, scene_durations, audio_paths, scenes=SHORT_SCENES):
    """Vidéo courte : l'animation et la carte de fin, avec leur voix (mode --intro-only)."""
    print("🎬 Montage de l'animation seule...")
    if not intro_path or not os.path.exists(intro_path):
        print(f"  ❌ Vidéo source introuvable : {intro_path}")
        return
    intro_len = sum(scene_durations)
    src = mp.VideoFileClip(intro_path)
    video = src.subclipped(intro_lead, min(src.duration, intro_lead + intro_len))
    audio_clips = []
    t = 0.0
    for (sid, _), dur in zip(scenes, scene_durations, strict=True):
        path = audio_paths.get(sid) if sid else None
        if path and path.exists():
            print(f"  🔊 Calage {sid} à {t + VOICE_LEAD:.1f}s")
            audio_clips.append(mp.AudioFileClip(str(path)).with_start(t + VOICE_LEAD))
        t += dur
    if audio_clips:
        video = video.with_audio(mp.CompositeAudioClip(audio_clips))
    out = BASE_DIR / f"DEMO_SKOLASTIX_INTRO_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    print(f"💾 Génération de {out}...")
    video.write_videofile(str(out), codec="libx264", audio_codec="aac", fps=24)
    # Image d'attente du lecteur du site (poster) : la page de garde, logo et slogan affichés.
    poster = out.with_suffix(".jpg")
    video.save_frame(str(poster), t=min(2.0, video.duration / 2))
    print(f"✨ TERMINÉ ! Fichiers : {out} ({video.duration:.0f}s), {poster.name}")


async def main():
    script_start_time = time.time()
    print("⏱️  Démarrage du script...")

    assemble_only = "--assemble-only" in sys.argv
    intro_only = "--intro-only" in sys.argv
    # État de la dernière capture (voir la note en tête de fichier) ; nom hérité de l'époque où
    # plusieurs variantes partageaient ce dossier.
    meta_path = BASE_DIR / "last_meta_edgetts.json"

    if not assemble_only and not intro_only:
        for svc in APP_SETTINGS["services"]:
            if not wait_for_service(svc):
                return

    durations, audio_paths = await generate_audio()
    scenes = intro_durations(durations)
    outro_duration = round(durations.get("c1_fin", 4.0) + 0.6 + OUTRO_TAIL, 2)
    print(f"🎞️  Scènes de l'animation : {scenes} (total {sum(scenes):.1f}s)")

    if intro_only:
        # Version courte : ni services, ni base de démonstration.
        short = intro_durations(durations, SHORT_SCENES)
        query = "?mode=short&forum=0&durations=" + ",".join(f"{d:g}" for d in short)
        intro_path, intro_lead = await capture_html(query, sum(short), "la version courte")
        assemble_intro(intro_path, intro_lead, short, audio_paths)
    elif assemble_only:
        if not meta_path.exists():
            print("  ❌ Aucun fichier 'last_meta_edgetts.json' trouvé. Lancez une capture complète d'abord.")
            return
        print("⚡ Mode Montage Seul activé. Réutilisation des dernières captures...")
        meta = json.loads(meta_path.read_text())
        if meta.get("scene_durations") != scenes or meta.get("outro_duration") != outro_duration:
            print("  ⚠️  Les durées de voix ont changé depuis la capture : relancer une capture "
                  "complète pour recaler l'animation sur la nouvelle narration.")
            scenes, outro_duration = meta["scene_durations"], meta["outro_duration"]
        assemble(meta["intro_path"], meta["intro_lead"], scenes, meta["app_path"], meta["timestamps"],
                 meta["outro_path"], meta["outro_lead"], outro_duration, durations, audio_paths)
    else:
        try:
            query = "?durations=" + ",".join(f"{d:g}" for d in scenes)
            intro_path, intro_lead = await capture_html(query, sum(scenes), "l'animation d'ouverture")
            outro_path, outro_lead = await capture_html(
                f"?mode=outro&durations={outro_duration:g}", outro_duration, "la carte de fin")
            app_path, t_marks = await capture(durations)
            meta_path.write_text(json.dumps({
                "intro_path": intro_path, "intro_lead": intro_lead, "scene_durations": scenes,
                "app_path": app_path, "timestamps": t_marks,
                "outro_path": outro_path, "outro_lead": outro_lead, "outro_duration": outro_duration,
            }, indent=2))
            assemble(intro_path, intro_lead, scenes, app_path, t_marks, outro_path, outro_lead,
                     outro_duration, durations, audio_paths)
        except Exception as e:
            print(f"❌ Échec global : {e}")
            import traceback
            traceback.print_exc()

    elapsed_time = time.time() - script_start_time
    minutes, seconds = divmod(elapsed_time, 60)
    print("\n" + "=" * 60)
    print(f"✨ Script terminé en {int(minutes)}m {seconds:.1f}s ({elapsed_time:.1f}s total)")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
