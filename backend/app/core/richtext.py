"""
Texte mis en forme (specs/archive/proposition_texte_mis_en_forme.md, architecture.md « Texte mis en forme »).

Une colonne `RichText` stocke du **HTML nettoyé**, limité à un petit jeu de formats : paragraphes,
retours à la ligne, gras, italique, souligné, listes à puces et numérotées, liens. Le nettoyage a
lieu dans le type de colonne lui-même (`RichText.process_bind_param`), donc à **chaque écriture**,
quelle qu'en soit l'origine (fiche, liste, import, API, assistant, code) — comme le champ `Html`
d'Odoo. Le navigateur nettoie aussi (schéma de l'éditeur, utils/richText.ts en lecture), mais il n'est
jamais la seule barrière.

Une valeur sans balise (texte d'avant la conversion d'une colonne, import d'un tableur, réponse de
l'assistant) est lue comme du **texte** : échappée, découpée en paragraphes, retours à la ligne
gardés. Une valeur vide après nettoyage (éditeur vidé : `<p></p>`) devient NULL.

Hors de la fiche, on montre le **texte brut** (`html_to_text`) : cellule de liste, export, assistant IA.

Le type est publié `ui_type: "richtext"` par le schéma générique (generic.py) ; `type: "html"`
garde son sens : un contenu produit par le serveur, en lecture seule (core/html_text.py).
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Optional

import nh3
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

# Jeu de formats (décision du 29 décembre 2026) : un ajout (titres, surlignage, couleur de la charte)
# est une ligne ici et une extension de l'éditeur (frontend RichTextField.vue), sans reprise des données.
ALLOWED_TAGS = frozenset({"p", "br", "strong", "em", "u", "ul", "ol", "li", "a"})
ALLOWED_ATTRIBUTES = {"a": {"href", "target"}}
URL_SCHEMES = frozenset({"http", "https", "mailto"})
LINK_REL = "noopener noreferrer nofollow"

# Une valeur « est du HTML » si elle contient une balise du jeu (ou d'un traitement de texte courant) ;
# sinon c'est du texte, à échapper : « a < b » reste lisible.
_HTML_HINT = re.compile(r"<\s*/?\s*(p|br|strong|em|u|ul|ol|li|a|b|i|div|span|h[1-6])\b[^>]*>", re.IGNORECASE)


_EDGE_EMPTY_PARAGRAPHS = re.compile(r"^(?:<p>\s*(?:<br>\s*)?</p>)+|(?:<p>\s*(?:<br>\s*)?</p>)+$")
_LEGACY_TO_MARK = {"b": "strong", "i": "em"}
_LEGACY_MARKS = re.compile(r"<(\s*/?\s*)(b|i)(\s[^>]*)?>", re.IGNORECASE)


def looks_like_html(value: str) -> bool:
    return bool(_HTML_HINT.search(value))


def plain_to_html(text: str) -> str:
    """Texte → HTML : un paragraphe par bloc séparé d'une ligne vide, `<br>` pour un retour à la ligne."""
    blocks = [block for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()) if block.strip()]
    return "".join(f"<p>{'<br>'.join(html.escape(line, quote=False) for line in block.split(chr(10)))}</p>" for block in blocks)


def sanitize_richtext(value) -> Optional[str]:
    """Valeur à stocker dans une colonne RichText : HTML du jeu de formats, ou None si elle est vide."""
    if value is None:
        return None
    value = str(value)
    if not looks_like_html(value):
        value = plain_to_html(value)
    # Gras et italique à l'ancienne (`<b>`, `<i>`, fréquents dans un import ou un collage) : gardés,
    # sous leur forme du jeu de formats.
    value = _LEGACY_MARKS.sub(lambda m: f"<{m.group(1)}{_LEGACY_TO_MARK[m.group(2).lower()]}{m.group(3) or ''}>", value)
    cleaned = nh3.clean(
        value,
        tags=set(ALLOWED_TAGS),
        attributes={tag: set(names) for tag, names in ALLOWED_ATTRIBUTES.items()},
        url_schemes=set(URL_SCHEMES),
        link_rel=LINK_REL,
        set_tag_attribute_values={"a": {"target": "_blank"}},
    ).strip()
    # Paragraphes vides en tête ou en fin (ligne vide laissée par l'éditeur) : retirés.
    cleaned = _EDGE_EMPTY_PARAGRAPHS.sub("", cleaned).strip()
    if not html_to_text(cleaned).strip():
        return None
    return cleaned


class _TextExtractor(HTMLParser):
    """HTML du jeu de formats → texte : un paragraphe par ligne, « - » ou « 1. » devant un élément de
    liste, l'adresse d'un lien entre parenthèses quand elle diffère de son texte."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.lists: list[list] = []  # pile de [numérotée ?, rang]
        self.link: Optional[tuple[str, int]] = None  # (adresse, début du texte du lien)

    def _newline(self) -> None:
        if self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_starttag(self, tag, attrs):
        if tag in ("ul", "ol"):
            self._newline()
            self.lists.append([tag == "ol", 0])
        elif tag == "li":
            self._newline()
            depth = max(len(self.lists) - 1, 0)
            if self.lists and self.lists[-1][0]:
                self.lists[-1][1] += 1
                marker = f"{self.lists[-1][1]}. "
            else:
                marker = "- "
            self.parts.append("  " * depth + marker)
        elif tag == "br":
            self.parts.append("\n")
        elif tag == "a":
            self.link = (dict(attrs).get("href") or "", len(self.parts))

    def handle_endtag(self, tag):
        if tag in ("p", "li"):
            self._newline()
        elif tag in ("ul", "ol") and self.lists:
            self.lists.pop()
        elif tag == "a" and self.link:
            href, start = self.link
            label = "".join(self.parts[start:]).strip()
            if href and href != label and not href.endswith(label):
                self.parts.append(f" ({href.removeprefix('mailto:')})")
            self.link = None

    def handle_data(self, data):
        # Dans un élément de liste, le paragraphe que l'éditeur y met ne doit pas ouvrir de ligne.
        self.parts.append(data)


def html_to_text(value: Optional[str]) -> str:
    """Texte brut d'une valeur RichText (ou de tout HTML du jeu) ; une valeur sans balise est rendue telle quelle."""
    if not value:
        return ""
    if not looks_like_html(value):
        return value
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    text = "".join(parser.parts)
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line.strip()).strip()


def escape_search_term(term: str) -> str:
    """Terme d'une recherche « contient » sur une colonne RichText : échappé comme le texte stocké
    (`&` → `&amp;`, `<`, `>`), pour qu'« A & B » se trouve. Un mot coupé par une mise en forme ne se
    trouve pas entier (limite acceptée, proposition § 7, question 6)."""
    return html.escape(term, quote=False)


class RichText(TypeDecorator):
    """Colonne de texte mis en forme : `TEXT` en base, nettoyée à chaque écriture."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return sanitize_richtext(value)

    def coerce_compared_value(self, op, value):
        # Un terme de comparaison (`ilike '%mot%'`, `= 'x'`) n'est pas une valeur à stocker : jamais
        # nettoyé ni converti en paragraphe (voir escape_search_term pour la recherche).
        return Text()


def migrate_column_to_richtext(connection, table_name: str, column_name: str) -> int:
    """
    Passe une colonne de texte existante en texte mis en forme, dans une base existante : la colonne
    est élargie (`widen_to_text`, PostgreSQL) et chaque valeur est convertie comme à l'écriture
    (texte échappé et découpé en paragraphes, retours à la ligne gardés). Retourne le nombre de lignes
    modifiées ; un second passage n'en modifie aucune.
    """
    from sqlalchemy import text as sql

    from backend.app.core.modules.schema import widen_to_text

    widen_to_text(connection, table_name, column_name)
    rows = connection.execute(sql(f'SELECT id, "{column_name}" FROM "{table_name}" WHERE "{column_name}" IS NOT NULL')).all()
    changed = 0
    for row_id, value in rows:
        converted = sanitize_richtext(value)
        if converted != value:
            connection.execute(sql(f'UPDATE "{table_name}" SET "{column_name}" = :value WHERE id = :id'), {"value": converted, "id": row_id})
            changed += 1
    return changed
