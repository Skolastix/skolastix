"""
Échappement HTML des valeurs interpolées dans les champs `type: "html"` des assistants (voir
architecture.md, "champ html" / widgets/fields/HtmlField.vue).

**Pourquoi ce module existe.** Un champ `type: "html"` est rendu côté frontend via `innerHTML`
(components/widgets/fields/HtmlField.vue, `v-html`) : le HTML produit ici est donc EXÉCUTÉ dans
le navigateur de l'utilisateur. Or les assistants y interpolent des libellés qui viennent de la base — et, pour
l'import STS-web, directement du fichier XML fourni par l'utilisateur. Sans échappement, un nom
d'enseignant, un libellé de MEF ou un code de division valant `<img src=x onerror=…>` suffisait à
faire exécuter du JavaScript dans la session de qui lance l'assistant (typiquement un
administrateur) : XSS stocké, avec la pleine capacité d'appeler l'API en son nom, le cookie de
session étant `HttpOnly` mais l'origine étant la même.

**Règle** : dans un f-string qui construit du HTML, toute valeur non littérale passe par `esc()`.
Seule exception : un texte traduit par `_()`/`ngettext()` (le texte vient de nos catalogues, il peut
porter des balises de mise en forme comme `<strong>`) — mais les valeurs qu'on lui passe en arguments
nommés passent, elles, par `esc()`.
Y compris les entiers — non pas qu'ils soient dangereux, mais parce qu'une règle sans exception est
la seule qui survive à une relecture rapide ; le jour où le `count` devient un libellé, personne
n'aura à s'en apercevoir. `tests/test_wizard_html_escaping.py` vérifie la propriété de bout en bout
plutôt que la présence de l'appel.
"""
import html


def esc(value) -> str:
    """Valeur prête à être insérée dans du HTML (texte comme attribut). `None` devient une chaîne
    vide, jamais la chaîne « None »."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


# --------------------------------------------------------------------------------------------
# Encadrés et avertissements des assistants (architecture.md § 15, « Encart »)
# --------------------------------------------------------------------------------------------
#
# Le serveur dit **ce que c'est** (une information, un avertissement, une erreur, un succès) par une
# classe sémantique ; l'interface décide de l'apparence, avec les jetons de couleur de la charte
# (thème sombre compris) — `HtmlField.vue`, règles `.form-html-content .sk-callout`. Plus aucune
# couleur ni mise en page n'est écrite dans le Python.

CALLOUT_KINDS = ("info", "warning", "danger", "success")


def callout_html(kind: str, body_html: str) -> str:
    """
    Encadré de couleur sémantique autour d'un fragment HTML **déjà sûr** (`body_html` : textes
    traduits et valeurs passées par `esc()`). `kind` : `info`, `warning`, `danger` ou `success`.
    """
    if kind not in CALLOUT_KINDS:
        raise ValueError(f"Type d'encadré inconnu : {kind!r} (attendu : {', '.join(CALLOUT_KINDS)}).")
    return f'<div class="sk-callout is-{kind}">{body_html}</div>'


def warnings_html(messages: list[str]) -> str:
    """
    Liste des avertissements d'un calcul d'assistant (une seule fonction pour tous les assistants) :
    « Aucun avertissement. », ou un encadré d'avertissement titré « N avertissement(s) : » suivi de
    la liste. Chaque message est échappé ; le titre est un pluriel traduit.
    """
    from backend.app.core.i18n import _, ngettext

    if not messages:
        return f"<p>{_('Aucun avertissement.')}</p>"
    count = len(messages)
    title = ngettext("{count} avertissement(s) :", "{count} avertissement(s) :", count, count=count)
    items = "".join(f"<li>{esc(message)}</li>" for message in messages)
    return callout_html("warning", f"<p><strong>{title}</strong></p><ul>{items}</ul>")
