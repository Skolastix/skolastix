"""
Socle d'impression PDF (voir architecture.md §22). Reprend l'architecture d'Odoo — un rapport est
une DONNÉE (métadonnées + gabarit HTML) servie par un endpoint générique, pas une route par
document — avec deux écarts délibérés :

1. **Moteur de rendu : WeasyPrint, pas wkhtmltopdf.** Pas de sous-processus, pas de fichiers
   temporaires, et surtout la pagination en CSS Paged Media natif (`@page`, `counter(page)`,
   `display: table-header-group` pour répéter un en-tête de tableau). C'est précisément ce
   qu'Odoo/wkhtmltopdf fait mal, au prix d'en-têtes et pieds de page passés en fichiers HTML
   séparés (`--header-html`).
2. **`get_values` lit via `read()`/`browse()`, jamais par traversée de relations.** Contrairement
   à Odoo, dont l'ORM applique les `ir.rules` à toute lecture y compris obtenue par traversée, le
   moteur de droits de Klepsydrix s'applique à `read()` (voir architecture.md §18.B) : un
   `course.subject_relation` dans un gabarit contournerait le domaine de l'utilisateur. Séparer la
   collecte des données de leur mise en forme est donc une contrainte de sécurité ici, pas
   seulement une bonne pratique — et c'est aussi ce qui rend un rapport testable sans PDF.
"""
import gc
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import re

from jinja2 import BaseLoader, Environment, TemplateNotFound, select_autoescape
from sqlalchemy.orm import Session

from backend.app.core.i18n import _

TEMPLATES_DIR = Path(__file__).parent / "templates"

# Formats papier — fragment CSS `@page` par nom, plutôt qu'un modèle `report.paperformat` comme
# Odoo. Odoo a besoin d'un modèle parce que ses clients configurent les marges depuis l'IHM ; tant
# que ce n'est pas un besoin exprimé, une constante suffit et évite une table de plus.
PAPERFORMATS = {
    "a4-portrait": "@page { size: A4 portrait; margin: 18mm 15mm 20mm 15mm; }",
    "a4-landscape": "@page { size: A4 landscape; margin: 15mm 12mm 18mm 12mm; }",
}


@dataclass(frozen=True)
class ReportDef:
    """
    Définition déclarative d'un rapport — l'équivalent d'un enregistrement `ir.actions.report`.

    `model` sert à rattacher le rapport à une ressource (affichage du bouton côté IHM via
    `__actions__`, et entrée du registre). `get_values(db, ids, params)` est le pendant direct de
    `_get_report_values()` d'Odoo : il retourne le dictionnaire passé au gabarit.
    """
    name: str
    label: str
    model: type
    template: str
    get_values: Callable[[Session, list, dict], dict]
    filename: Callable[[Session, list], str]
    paperformat: str = "a4-portrait"
    title: str = ""
    # Un rapport dont le <h1> générique (voir layout.html) ne convient pas — ex: timetable.py, qui
    # rend son propre en-tête compact PAR PAGE (titre + ressource fusionnés sur une ligne) et n'a
    # donc besoin d'AUCUN <h1> — fournit ici sa propre fonction de titre plutôt qu'un booléen
    # "cache le h1" : `document_title(db, ids) -> str`, une chaîne vide supprimant le <h1>
    # (layout.html ne le rend que si `title` est non vide). Absent (None) : comportement par
    # défaut, `report.title or report.label`.
    document_title: Optional[Callable[[Session, list], str]] = None
    # Nom de fichier CSS (dans templates/), propre à CE rapport, concaténé après base.css — les
    # règles réellement communes (pagination, en-tête d'établissement, table générique) restent
    # dans base.css ; tout le reste (ex: la grille d'emploi du temps) vit dans son propre fichier.
    extra_css: str = ""


class LayeredTemplateLoader(BaseLoader):
    """
    Gabarits empilés par module (voir plan_modularite.md § 5.7, architecture.md § 28) : le socle
    (`TEMPLATES_DIR`) en bas, puis le dossier `reports/` de chaque module, dans l'ordre des
    dépendances. Un nom désigne la version la plus haute ; dans un gabarit de module,
    `{% extends "timetable.html" %}` (son propre nom) désigne la version du dessous — exactement
    comme `super()` pour un modèle. Ainsi deux modules modifient le même rapport l'un après
    l'autre, chacun ne redéfinissant que les blocs voulus.
    """

    def __init__(self, layers: list):
        self.layers = layers

    def resolve(self, name: str, below: Optional[int] = None) -> tuple:
        for index in reversed(range(len(self.layers) if below is None else below)):
            candidate = self.layers[index] / name
            if candidate.is_file():
                return index, candidate
        raise TemplateNotFound(name)

    def get_source(self, environment, template):
        name, _, below = template.partition("@")
        index, path = self.resolve(name, int(below) if below else None)
        source = path.read_text(encoding="utf-8")
        source = re.sub(
            r"({%-?\s*extends\s+)([\"'])" + re.escape(name) + r"\2",
            lambda match: f'{match.group(1)}"{name}@{index}"',
            source,
        )
        return source, str(path), lambda: path.is_file()


def template_layers() -> list:
    from backend.app.reports import module_template_dirs

    return [TEMPLATES_DIR, *module_template_dirs()]


def _stylesheet(name: str) -> str:
    """Feuille de style d'un rapport : la version la plus haute parmi les couches de gabarits."""
    _, path = LayeredTemplateLoader(template_layers()).resolve(name)
    return path.read_text(encoding="utf-8")


def _environment() -> Environment:
    environment = Environment(
        loader=LayeredTemplateLoader(template_layers()),
        # Autoescape : un nom de cours ou de matière est une saisie utilisateur libre. Sans lui,
        # une matière nommée « <b>Maths » casserait la mise en page — et le gabarit est du HTML
        # rendu, donc la même surface d'injection qu'une page web.
        autoescape=select_autoescape(["html"]),
    )
    # Textes des gabarits : `{{ _("Aucun cours à afficher.") }}`, dans la langue de l'utilisateur
    # qui imprime (voir core/i18n).
    environment.globals["_"] = _
    return environment


def _page_chrome_css(printed_on: str) -> str:
    """
    En-tête COURANT (répété sur CHAQUE page, contrairement à du contenu de flux normal qui ne
    s'affiche qu'une fois) : établissement à gauche, heure d'impression + pagination à droite, un
    seul trait continu sous les deux (`@top-left`/`@top-right` à 50% chacun, même `border-bottom`).

    - `@top-right` : texte dynamique (l'heure d'impression, calculée à chaque génération) — ne peut
      mêler texte et `counter()` qu'en assemblant des chaînes littérales, d'où l'assemblage ici en
      Python plutôt que statique dans base.css.
    - `@top-left` : `content: string(resource-school, last)`, PAS une valeur codée en dur ici — la
      valeur réelle est déposée dans le flux HTML via `string-set` (voir
      base.css::.page-school-marker), un mécanisme CSS Paged Media natif ("running header"). C'est
      le seul moyen d'avoir une valeur qui change page par page (ex: timetable.py imprime une
      ressource différente par page, donc potentiellement un établissement différent) sans que ce
      module connaisse quoi que ce soit à la pagination réelle du document.
      ⚠️ `, last` est OBLIGATOIRE : `string()` sans second argument vaut `string(name, first)` par
      défaut (spec CSS GCPM) — quand DEUX marqueurs se suivent avant la fin d'une même page (le
      marqueur générique de layout.html, valeur par défaut, immédiatement suivi du marqueur propre
      à la première page d'un gabarit comme timetable.html), `first` capturerait le premier des
      deux (la valeur par défaut, potentiellement vide) au lieu du second qui doit gagner — bug
      constaté : la première page d'un document multi-ressources affichait un établissement vide
      quand elle aurait dû reprendre celui de sa propre ressource.
    """
    printed_on_escaped = printed_on.replace('"', '\\"')
    page_label = _("Édité le {date} - Page", date=printed_on_escaped) + " "
    shared = (
        "border-bottom: 0.75pt solid #cbd5e1; padding-bottom: 1.5mm; vertical-align: bottom; "
        "font-family: sans-serif; font-size: 8pt; "
    )
    return (
        "@page { "
        f'@top-left {{ content: string(resource-school, last); width: 50%; color: #0f172a; font-weight: bold; {shared} }} '
        f'@top-right {{ content: "{page_label}" counter(page) " / " counter(pages); '
        f'width: 50%; text-align: right; color: #64748b; {shared} }} '
        "}"
    )


def render_html(report: ReportDef, db: Session, ids: list, params: dict) -> str:
    """
    Rendu HTML du rapport. Exposé tel quel par l'endpoint (`?format=html`) : c'est ce qui permet
    d'itérer sur un gabarit dans le navigateur sans regénérer un PDF, et c'est sur ce rendu que
    portent les tests de contenu — bien plus lisibles en cas d'échec qu'une comparaison d'octets.
    """
    from backend.app.reports import extend_values

    values = extend_values(report, db, ids, params, report.get_values(db, ids, params))
    # Format de date traduisible : la langue de l'utilisateur qui imprime (voir core/i18n).
    printed_on = datetime.now().strftime(_("%d/%m/%Y à %Hh%M"))

    stylesheet = _stylesheet("base.css")
    if report.extra_css:
        stylesheet += "\n" + _stylesheet(report.extra_css)
    stylesheet += "\n" + PAPERFORMATS[report.paperformat]
    stylesheet += "\n" + _page_chrome_css(printed_on)

    # Libellés des rapports traduits dans la langue de celui qui imprime (voir core/i18n).
    title = report.document_title(db, ids) if report.document_title else _(report.title or report.label)

    template = _environment().get_template(report.template)
    return template.render(
        stylesheet=stylesheet,
        title=title,
        # <title> (onglet navigateur / métadonnées PDF) reste TOUJOURS le label du rapport, même
        # quand `title` (le <h1> visible) est délibérément vide (voir document_title ci-dessus) —
        # les deux n'ont pas la même fonction, une page sans titre visible garde un onglet lisible.
        meta_title=_(report.label),
        printed_on=printed_on,
        **values,
    )


# --- Garde WeasyPrint / ramasse-miettes -----------------------------------------------------------
# WeasyPrint appelle Pango, fontconfig et HarfBuzz par cffi, qui RELÂCHE LE GIL pendant chaque appel
# natif ; et il confie la libération de ces objets natifs au ramasse-miettes Python (`ffi.gc(...,
# g_object_unref)`, `FcConfigDestroy`…). Si une collecte tourne sur un AUTRE thread pendant qu'un
# rendu est dans Pango, ces destructeurs s'exécutent en parallèle d'appels Pango/fontconfig, qui ne
# sont pas thread-safe : corruption du tas, glibc avorte le process (« double free or corruption »,
# « free(): invalid next size » → « Fatal Python error: Aborted », sans hs_err de la JVM).
#
# Déclencheur en pratique : la JVM de Timefold. JPype (org.jpype.ref.JPypeReferenceQueue) garde une
# PhantomReference « sentinelle » ; à CHAQUE GC Java, son thread worker Java la récupère, prend le GIL
# et appelle `PyGC_Collect()` (JPGarbageCollection::triggered, _jpype). Dès qu'une résolution
# Timefold a démarré la JVM dans le process (tests, ou serveur avec `SOLVER_ENGINE: timefold`), des
# collectes Python arrivent donc à tout moment sur ce thread Java, y compris en plein rendu PDF. Sans
# JPype, le même cas existe en théorie (collecte automatique sur un autre thread du pool d'uvicorn),
# mais n'a jamais été observé.
#
# Parade : tout le travail WeasyPrint passe par `weasyprint_gc_guard()`, qui sérialise les rendus
# (Pango/fontconfig ne supportent pas non plus deux rendus simultanés) et désactive le ramasse-miettes
# le temps du rendu — `gc.disable()` neutralise aussi `PyGC_Collect()`, qui ne fait rien quand le GC
# est désactivé (contrairement à `gc.collect()`, que personne n'appelle ici). Une collecte déjà EN
# COURS à l'entrée (elle peut avoir relâché le GIL dans un destructeur cffi) est attendue avant de
# rendre la main, grâce au suivi par `gc.callbacks` ci-dessous. Reproduction et diagnostic :
# architecture.md §22, « Rendu PDF et ramasse-miettes ».
_weasyprint_lock = threading.RLock()
_weasyprint_depth = 0
_gc_state = threading.Condition(threading.RLock())
_gc_collecting = False


def _track_gc(phase: str, info: dict) -> None:
    global _gc_collecting
    with _gc_state:
        _gc_collecting = phase == "start"
        if not _gc_collecting:
            _gc_state.notify_all()


gc.callbacks.append(_track_gc)


@contextmanager
def weasyprint_gc_guard():
    """
    À utiliser autour de TOUT usage de WeasyPrint (import compris : il charge fontconfig), et y
    libérer aussi les objets WeasyPrint (Document, pages) : un objet Pango relâché hors de la garde
    pourrait l'être pendant le rendu d'un autre thread. Réentrant sur un même thread.
    """
    global _weasyprint_depth
    with _weasyprint_lock:
        outermost = _weasyprint_depth == 0
        gc_was_enabled = gc.isenabled()
        _weasyprint_depth += 1
        try:
            if outermost:
                gc.disable()
                with _gc_state:
                    _gc_state.wait_for(lambda: not _gc_collecting)
            yield
        finally:
            _weasyprint_depth -= 1
            if outermost and gc_was_enabled:
                gc.enable()


def render_pdf(report: ReportDef, db: Session, ids: list, params: dict) -> bytes:
    """
    Même rendu que ci-dessus, converti par WeasyPrint. `base_url` pointe sur le dossier des
    gabarits pour qu'une future ressource locale (logo de l'établissement) soit résolue — aucune
    ressource distante n'est chargée, le rendu doit rester hors-ligne et reproductible. Sous
    `weasyprint_gc_guard()` (voir plus haut) : le document intermédiaire est libéré avant la sortie.
    """
    html = render_html(report, db, ids, params)
    with weasyprint_gc_guard():
        from weasyprint import HTML

        return HTML(string=html, base_url=str(TEMPLATES_DIR)).write_pdf()
