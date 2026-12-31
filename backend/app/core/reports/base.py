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
   moteur de droits de Skolastix s'applique à `read()` (voir architecture.md §18.B) : un
   `course.subject_relation` dans un gabarit contournerait le domaine de l'utilisateur. Séparer la
   collecte des données de leur mise en forme est donc une contrainte de sécurité ici, pas
   seulement une bonne pratique — et c'est aussi ce qui rend un rapport testable sans PDF.
"""
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from jinja2 import BaseLoader, Environment, TemplateNotFound, select_autoescape
from sqlalchemy.orm import Session

from backend.app.core.i18n import (
    _,
    format_datetime,
    get_language,
    ngettext,
    normalize,
    set_request_language,
    use_language,
)
from backend.app.core.pdf import get_engine

# Réexporté : la garde a déménagé avec le moteur (voir core/pdf/weasyprint_engine.py), mais les
# tests et d'éventuels rapports qui appellent WeasyPrint directement la cherchent encore ici.
from backend.app.core.pdf.weasyprint_engine import weasyprint_gc_guard  # noqa: F401

if TYPE_CHECKING:
    from backend.app.core.models.base import CRUDMixin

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
    model: "type[CRUDMixin]"  # un modèle SQL (texte : la dataclass ne l'évalue pas)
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
    # Langue du destinataire (lot 11, specs/archive/plan_modularite.md § 5.8) : chemin d'attributs, à partir de
    # l'objet imprimé sur une page, vers la langue de celui à qui la page est destinée
    # (`document_language`, ou `responsable.document_language`). Vide, ou valeur vide : langue de
    # celui qui imprime. Contrôlé au premier accès au registre (reports/__init__.py).
    language_field: Optional[str] = None


def recipient_language(language_field: Optional[str], record) -> Optional[str]:
    """Langue du destinataire d'une page, d'après `ReportDef.language_field` (None : celle de l'utilisateur qui imprime)."""
    if not language_field or record is None:
        return None
    value = record
    for part in language_field.split("."):
        value = getattr(value, part, None)
        if value is None:
            return None
    return normalize(value)


class LayeredTemplateLoader(BaseLoader):
    """
    Gabarits empilés par module (voir specs/archive/plan_modularite.md § 5.7, architecture.md § 28) : le socle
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


def template_layers(inactive: frozenset = frozenset()) -> list:
    """Couches de gabarits : le socle, puis chaque module actif (lot 10 : sans ceux désactivés dans la base)."""
    from backend.app.core.reports import module_template_dirs

    return [TEMPLATES_DIR, *module_template_dirs(inactive)]


def report_stylesheet(name: str, inactive: frozenset = frozenset()) -> str:
    """Feuille de style d'un rapport : la version la plus haute parmi les couches de gabarits.
    Publique (les tests d'un module relisent la feuille de leurs rapports, audit MOD-4)."""
    _, path = LayeredTemplateLoader(template_layers(inactive)).resolve(name)
    return path.read_text(encoding="utf-8")


def _environment(inactive: frozenset = frozenset()) -> Environment:
    environment = Environment(
        loader=LayeredTemplateLoader(template_layers(inactive)),
        # Autoescape : un nom de cours ou de matière est une saisie utilisateur libre. Sans lui,
        # une matière nommée « <b>Maths » casserait la mise en page — et le gabarit est du HTML
        # rendu, donc la même surface d'injection qu'une page web.
        autoescape=select_autoescape(["html"]),
    )
    # Textes des gabarits : `{{ _("Aucun cours à afficher.") }}`, dans la langue de l'utilisateur
    # qui imprime (voir core/i18n).
    environment.globals["_"] = _
    environment.globals["ngettext"] = ngettext
    return environment


def _page_chrome_css(printed_on: str, per_page_label: bool = False) -> str:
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

    `per_page_label` (lot 11, langue du destinataire) : un document dont des pages sont dans une
    autre langue que celle de l'utilisateur qui imprime. « Édité le… Page » suit alors la langue de
    chaque page, par le même mécanisme que l'établissement : chaque page dépose son libellé
    (`.page-printed-marker`, voir timetable.html), lu par `string(printed-label, first)`. Sinon,
    rien ne change : le libellé est écrit ici, une fois.
    """
    printed_on_escaped = printed_on.replace('"', '\\"')
    page_label = _("Édité le {date} - Page", date=printed_on_escaped) + " "
    label_content = "string(printed-label, first)" if per_page_label else f'"{page_label}"'
    marker_rule = ".page-printed-marker { string-set: printed-label attr(data-label); } " if per_page_label else ""
    shared = (
        "border-bottom: 0.75pt solid #cbd5e1; padding-bottom: 1.5mm; vertical-align: bottom; "
        "font-family: sans-serif; font-size: 8pt; "
    )
    return (
        marker_rule
        + "@page { "
        f'@top-left {{ content: string(resource-school, last); width: 50%; color: #0f172a; font-weight: bold; {shared} }} '
        f'@top-right {{ content: {label_content} counter(page) " / " counter(pages); '
        f'width: 50%; text-align: right; color: #64748b; {shared} }} '
        "}"
    )


def render_html(report: ReportDef, db: Session, ids: list, params: dict) -> str:
    """
    Rendu HTML du rapport. Exposé tel quel par l'endpoint (`?format=html`) : c'est ce qui permet
    d'itérer sur un gabarit dans le navigateur sans regénérer un PDF, et c'est sur ce rendu que
    portent les tests de contenu — bien plus lisibles en cas d'échec qu'une comparaison d'octets.
    """
    from backend.app.core.modules.activation import inactive_modules
    from backend.app.core.reports import extend_values

    inactive = inactive_modules(db)
    values = extend_values(report, db, ids, params, report.get_values(db, ids, params), inactive)
    # Date et heure dans la langue de l'utilisateur qui imprime (voir core/i18n, format_datetime).
    printed_at = datetime.now()
    printed_on = format_datetime(printed_at)
    printer_language = get_language()

    # Langue du destinataire (lot 11) : un rapport dont les pages ne sont pas toutes dans la langue
    # de celui qui imprime le dit dans `page_languages` ; « Édité le… Page » suit alors chaque page.
    page_languages = [language for language in values.get("page_languages", []) if language]
    per_page_label = any(language != printer_language for language in page_languages)
    printed_labels = {}
    for language in page_languages:
        with use_language(language):
            printed_labels[language] = _("Édité le {date} - Page", date=format_datetime(printed_at)) + " "

    def page_language(language: Optional[str]) -> str:
        """Appelé par le gabarit au début de chaque page : ses textes (`_()`) suivent cette langue."""
        set_request_language(language or printer_language)
        return ""

    stylesheet = report_stylesheet("base.css", inactive)
    if report.extra_css:
        stylesheet += "\n" + report_stylesheet(report.extra_css, inactive)
    stylesheet += "\n" + PAPERFORMATS[report.paperformat]
    stylesheet += "\n" + _page_chrome_css(printed_on, per_page_label)

    # Libellés des rapports traduits dans la langue de celui qui imprime (voir core/i18n).
    title = report.document_title(db, ids) if report.document_title else _(report.title or report.label)

    template = _environment(inactive).get_template(report.template)
    # Rendu dans sa propre langue courante : `page_language` la change page par page sans que le
    # reste de la requête (nom du fichier, messages) en soit affecté.
    with use_language(printer_language):
        return template.render(
            page_language=page_language,
            per_page_label=per_page_label,
            printed_labels=printed_labels,
            stylesheet=stylesheet,
            title=title,
            # <title> (onglet navigateur / métadonnées PDF) reste TOUJOURS le label du rapport, même
            # quand `title` (le <h1> visible) est délibérément vide (voir document_title ci-dessus) —
            # les deux n'ont pas la même fonction, une page sans titre visible garde un onglet lisible.
            meta_title=_(report.label),
            printed_on=printed_on,
            **values,
        )


def render_pdf(report: ReportDef, db: Session, ids: list, params: dict) -> bytes:
    """
    Même rendu que ci-dessus, converti en PDF par le moteur de l'instance (`printing.engine`, voir
    core/pdf et architecture.md §22.J). Seule la conversion passe par le moteur : données, droits
    et traductions sont déjà dans le HTML. `base_url` pointe sur le dossier des gabarits pour
    qu'une future ressource locale (logo de l'établissement) soit résolue — aucune ressource
    distante n'est chargée, le rendu doit rester hors-ligne et reproductible.
    """
    html = render_html(report, db, ids, params)
    return get_engine().convert(html, base_url=str(TEMPLATES_DIR))
