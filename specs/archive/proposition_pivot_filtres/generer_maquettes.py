"""Génère maquettes.html (même dossier) à partir des données réelles de l'écran
Pré-rentrée › Besoins › Heures par discipline / MEF (relevées le 2026-12-31).

Usage : python3 specs/archive/proposition_pivot_filtres/generer_maquettes.py specs/archive/proposition_pivot_filtres/maquettes.html"""
import html
import sys

HEAD = ["2NDE GENERALE ET TEC", "3EME", "3ESPOR", "3MUS", "4EME", "4ESPOR", "4MUS", "5EME", "5ESPOR", "5MUS",
        "6EME", "6ème musique", "6ESPOR", "PREMIERE GENERALE", "TERMINALE GENERALE"]
ROWS = [
    ["ALLEMAND LV1", "12h30", "27h30", "5h30", "5h30", "27h30", "5h30", "5h30", "27h30", "5h30", "5h30", "20h", "4h", "4h", "8h", "8h"],
    ["ANGLAIS LV1", "15h", "27h30", "3h", "3h", "27h30", "3h", "3h", "27h30", "3h", "3h", "20h", "4h", "4h", "26h", "32h"],
    ["ARTS PLASTIQUES", "0h", "5h", "1h", "1h", "5h", "1h", "1h", "5h", "1h", "1h", "5h", "1h", "1h", "0h", "0h"],
    ["EDUCATION MUSICALE", "0h", "5h", "1h", "0h", "5h", "1h", "0h", "5h", "1h", "0h", "5h", "0h", "1h", "0h", "0h"],
    ["EDUCATION PHYSIQUE ET SPORTIVE", "10h", "15h", "3h", "3h", "15h", "3h", "3h", "15h", "3h", "3h", "20h", "4h", "4h", "8h", "8h"],
    ["ESPAGNOL LV2", "12h30", "12h30", "0h", "0h", "12h30", "0h", "0h", "12h30", "0h", "0h", "0h", "0h", "0h", "8h", "8h"],
    ["FORMATION INSTRUMENTALE", "0h", "0h", "0h", "1h", "0h", "0h", "1h", "0h", "0h", "1h", "0h", "1h", "0h", "0h", "0h"],
    ["FRANCAIS", "20h", "20h", "4h", "4h", "22h30", "4h30", "4h30", "22h30", "4h30", "4h30", "22h30", "4h30", "4h30", "32h", "24h"],
    ["HANDBALL", "0h", "0h", "6h", "0h", "0h", "6h", "0h", "0h", "6h", "0h", "0h", "0h", "6h", "0h", "0h"],
    ["HISTOIRE-GEOGRAPHIE", "17h30", "17h30", "3h30", "3h30", "15h", "3h", "3h", "15h", "3h", "3h", "15h", "3h", "3h", "30h", "38h"],
    ["ITALIEN LV2", "12h30", "12h30", "0h", "0h", "12h30", "0h", "0h", "12h30", "0h", "0h", "0h", "0h", "0h", "8h", "8h"],
    ["MATHEMATIQUES", "20h", "17h30", "3h30", "3h30", "17h30", "3h30", "3h30", "17h30", "3h30", "3h30", "22h30", "4h30", "4h30", "16h", "48h"],
    ["NUMERIQUE ET SCIENCES INFORMATIQUES", "7h30", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "16h", "24h"],
    ["PHILOSOPHIE", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "16h"],
    ["PHYSIQUE-CHIMIE", "15h", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "24h", "32h"],
    ["SCIENCES DE LA VIE ET DE LA TERRE", "7h30", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "16h", "24h"],
    ["SCIENCES ECONOMIQUES ET SOCIALES", "7h30", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "0h", "16h", "24h"],
    ["TECHNOLOGIE", "0h", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "7h30", "1h30", "1h30", "0h", "0h", "0h", "0h", "0h"],
]


def to_min(s: str) -> int:
    h, _, m = s.partition("h")
    return int(h) * 60 + (int(m) if m else 0)


def fmt(m: int) -> str:
    return f"{m // 60}h{m % 60:02d}" if m % 60 else f"{m // 60}h"


DATA = {r[0]: dict(zip(HEAD, (to_min(v) for v in r[1:]))) for r in ROWS}
DISCIPLINES = [r[0] for r in ROWS]
SCHOOL = {"Collège": ["6e", "5e", "4e", "3e"], "Lycée": ["2nde", "1re", "Tle"]}
GRADES = {
    "6e": ["6EME", "6ème musique", "6ESPOR"], "5e": ["5EME", "5ESPOR", "5MUS"],
    "4e": ["4EME", "4ESPOR", "4MUS"], "3e": ["3EME", "3ESPOR", "3MUS"],
    "2nde": ["2NDE GENERALE ET TEC"], "1re": ["PREMIERE GENERALE"], "Tle": ["TERMINALE GENERALE"],
}
BY_GRADE = [m for g in GRADES.values() for m in g]


def cell(disc, mefs):
    return sum(DATA[disc][m] for m in mefs)


def col_total(mefs, discs=DISCIPLINES):
    return sum(cell(d, mefs) for d in discs)


SHORT = {"2NDE GENERALE ET TEC": "2NDE GÉN. ET TEC", "PREMIERE GENERALE": "PREMIÈRE GÉN.",
         "TERMINALE GENERALE": "TERMINALE GÉN."}


def short(m):
    return SHORT.get(m, m)


e = html.escape


def pivot(columns, *, discs=DISCIPLINES, frozen=True, max_rows=None, groups=None, hidden=(), fixed_mefs=None,
          sticky_note=True, width=None, scrolled=False):
    """columns : liste d'entrées (kind, label, mefs) ; kind = 'mef' | 'sub' (sous-total de groupe) ;
    groups : liste de (label, colspan, state) pour un sur-en-tête ; fixed_mefs : MEF comptés dans la
    colonne fixe « Temps / élève hebdo »."""
    fixed_mefs = fixed_mefs if fixed_mefs is not None else HEAD
    rows = discs if max_rows is None else discs[:max_rows]
    fz = ' class="fz"' if frozen else ""
    fzl = ' class="fz fzl"' if frozen else ""
    style = f' style="width:{width}px"' if width else ""  # pas d'antislash dans une f-string avant 3.12
    out = [f'<div class="pw"><table class="pv"{style}><thead>']
    if groups:
        out.append(f'<tr class="grp"><th{fz} rowspan="2">Discipline</th><th{fzl} rowspan="2">Temps / élève hebdo</th>')
        for label, span, state in groups:
            if state == "closed":
                out.append(f'<th rowspan="2" class="gh g-closed">▸ {e(label)}</th>')
            else:
                out.append(f'<th colspan="{span}" class="gh">▾ {e(label)}</th>')
        out.append("</tr><tr>")
    else:
        out.append(f"<tr><th{fz}>Discipline</th><th{fzl}>Temps / élève hebdo</th>")
    for kind, label, _ in columns:
        if kind == "fold":
            continue
        out.append(f'<th class="{"sub" if kind == "sub" else ""}">{e(label)}</th>')
    out.append("</tr></thead><tbody>")
    for d in rows:
        tot = cell(d, fixed_mefs)
        out.append(f'<tr><td{fz}>{e(d)}</td><td{fzl} class="n">{fmt(tot)}</td>' if not frozen else
                   f'<tr><td class="fz">{e(d)}</td><td class="fz fzl n">{fmt(tot)}</td>')
        for kind, _, mefs in columns:
            v = cell(d, mefs)
            out.append(f'<td class="n {"sub" if kind in ("sub", "fold") else ""} {"z" if v == 0 else ""}">{fmt(v)}</td>')
        out.append("</tr>")
    if max_rows is not None and max_rows < len(discs):
        out.append(f'<tr class="more"><td colspan="{2 + len(columns)}">… {len(discs) - max_rows} autres disciplines</td></tr>')
    out.append(f'</tbody><tfoot><tr><td class="fz">Total</td><td class="fz fzl n">{fmt(col_total(fixed_mefs, discs))}</td>')
    for kind, _, mefs in columns:
        out.append(f'<td class="n {"sub" if kind in ("sub", "fold") else ""}">{fmt(col_total(mefs, discs))}</td>')
    out.append("</tr></tfoot></table></div>")
    return "".join(out)


def discs_in(mefs):
    """Disciplines ayant des heures dans le périmètre filtré : les autres n'ont aucun service retenu."""
    return [d for d in DISCIPLINES if cell(d, mefs) > 0]


def mef_cols(mefs):
    return [("mef", short(m), [m]) for m in mefs]


def grade_cols(grades, opened=()):
    cols, groups = [], []
    for g in grades:
        if g in opened:
            cols += mef_cols(GRADES[g])
            cols.append(("sub", f"Σ {g}", GRADES[g]))
            groups.append((g, len(GRADES[g]) + 1, "open"))
        else:
            cols.append(("fold", g, GRADES[g]))
            groups.append((g, 1, "closed"))
    return cols, groups


def toolbar(*parts):
    return f'<div class="tb">{"".join(parts)}</div>'


BTN_FILTER = '<span class="btn">⏷ Filtrer</span>'
BTN_COLS = '<span class="btn">▥ Colonnes</span>'
BTN_GROUP = '<span class="btn">☰ Regrouper les colonnes</span>'


def chip(label):
    return f'<span class="chip">{e(label)} <b>×</b></span>'


def screen(title, body, *, crumbs="Pré-rentrée / 1. Besoins /"):
    return (f'<div class="screen"><div class="crumb">{crumbs} <b>{e(title)}</b></div>'
            f'<div class="panel">{body}</div></div>')


def fig(num, title, sub, content, code=None, notes=None):
    parts = [f'<section class="cmp" id="f{num}"><div class="fig-title">{num}. {title}</div>'
             f'<div class="fig-sub">{sub}</div>{content}']
    if code or notes:
        parts.append('<div class="aside">')
        if code:
            parts.append(f'<div class="code"><div class="code-t">ui.json — pivotConfig</div><pre>{e(code)}</pre></div>')
        if notes:
            parts.append('<ul class="notes">' + "".join(f"<li>{n}</li>" for n in notes) + "</ul>")
        parts.append("</div>")
    parts.append("</section>")
    return "".join(parts)


CSS = """
@font-face{font-family:'InterLocal';src:url('../../../site/node_modules/vitepress/dist/client/theme-default/fonts/inter-roman-latin.woff2') format('woff2');font-weight:100 900;}
*{box-sizing:border-box;margin:0;padding:0}
body{background:#E9EAEC;padding:24px;font-family:'InterLocal','Inter',system-ui,sans-serif;color:#11201E;font-size:12px}
h1{font-size:22px;margin-bottom:6px}.intro{font-size:13px;line-height:1.5;color:#52525B;max-width:1180px;margin-bottom:20px}
.toc{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:22px}.toc a{background:#fff;border-radius:999px;padding:5px 11px;color:#0F766E;text-decoration:none;font-weight:600}
.cmp{background:#fff;border-radius:12px;padding:20px 22px 22px;margin-bottom:32px;width:1180px}
.fig-title{font-weight:600;font-size:17px;margin-bottom:4px}
.fig-sub{font-size:13px;line-height:1.45;color:#52525B;margin-bottom:14px;max-width:1120px}
.screen{background:#F1F5F4;padding:10px;border-radius:10px}
.crumb{color:#52525B;padding:2px 4px 8px;font-size:12px}.crumb b{color:#11201E}
.panel{background:#fff;border:1px solid #E4E4E7;border-radius:10px;overflow:hidden;position:relative}
.tb{display:flex;gap:6px;align-items:center;padding:8px;border-bottom:1px solid #F0F0F0;flex-wrap:wrap}
.btn{border:1px solid #E4E4E7;border-radius:999px;padding:5px 11px;color:#11201E;white-space:nowrap}
.btn.on{border-color:#0F766E;color:#0F766E;background:#E6F2F0;font-weight:600}
.chip{background:#E6F2F0;color:#0F766E;border-radius:999px;padding:4px 10px;font-weight:600}.chip b{margin-left:4px;font-weight:700}
.pw{overflow:hidden;position:relative}
table.pv{border-collapse:separate;border-spacing:0;font-size:11.5px;border-top:1px solid #E4E4E7;border-left:1px solid #E4E4E7}
.pv th,.pv td{border-right:1px solid #E4E4E7;border-bottom:1px solid #E4E4E7;padding:5px 9px;white-space:nowrap;text-align:left}
.pv th{color:#0F766E;font-size:10.5px;font-weight:700;background:#fff;box-shadow:inset 0 -1px 0 #D4D4D8}
.pv td.n{text-align:right;color:#52525B}.pv td.z{color:#C4C4CC}
.pv .fz{background:#fff;position:relative}.pv .fzl{box-shadow:inset -1px 0 0 #A1A1AA}
.pv th.fzl{box-shadow:inset -1px -1px 0 #A1A1AA}
.pv td:first-child{font-weight:500;color:#11201E}
.pv tfoot td{background:#F4F4F5;font-weight:600;color:#11201E;box-shadow:inset 0 1px 0 #A1A1AA}
.pv tfoot td.fzl{box-shadow:inset -1px 0 0 #A1A1AA,inset 0 1px 0 #A1A1AA}
.pv .sub{background:#F7FAF9;font-weight:600;color:#11201E}.pv th.sub{color:#0F766E}
.pv tfoot td.sub{background:#ECEFEE}
.pv tr.grp th{text-align:center;vertical-align:middle}.pv th.gh{background:#F7FAF9;font-size:11px;cursor:pointer}
.pv th.g-closed{background:#EEF4F3}
.pv tr.more td{color:#9CA3AF;font-style:italic;text-align:left}
.scroll{height:7px;border-radius:4px;background:linear-gradient(90deg,#A1A1AA var(--p,35%),#E4E4E7 var(--p,35%));margin:6px 8px 8px}
.aside{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;margin-top:14px}
.code{background:#0F1E1C;color:#D6F0EC;border-radius:8px;padding:10px 12px;font-size:11px;overflow:hidden}
.code-t{color:#7FB8AF;font-size:10px;text-transform:uppercase;letter-spacing:.04em;margin-bottom:6px}
.code pre{font-family:ui-monospace,Menlo,monospace;white-space:pre-wrap;line-height:1.45}
.notes{font-size:12.5px;line-height:1.5;color:#3F3F46;padding-left:18px}.notes li{margin-bottom:5px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.menu{background:#fff;border:1px solid #E4E4E7;border-radius:10px;padding:8px 0;font-size:12px}
.menu div{padding:6px 14px;color:#52525B}.menu .cur{color:#0F766E;font-weight:600;background:#E6F2F0;box-shadow:inset 3px 0 #0F766E}
.dd{position:absolute;background:#fff;border:1px solid #E4E4E7;border-radius:10px;box-shadow:0 8px 24px rgba(15,30,28,.14);padding:10px 0;z-index:5;width:270px;font-size:12px}
.dd .h{font-size:10px;font-weight:700;color:#52525B;text-transform:uppercase;letter-spacing:.04em;padding:6px 14px 4px}
.dd .i{padding:5px 14px;display:flex;gap:8px;align-items:center}.dd .i.on{color:#0F766E;font-weight:600}
.dd .sep{border-top:1px solid #F0F0F0;margin:6px 0}
.ck{display:inline-block;width:13px;height:13px;border:1.5px solid #A1A1AA;border-radius:3px;flex:0 0 auto}
.ck.on{background:#0F766E;border-color:#0F766E;position:relative}.ck.on::after{content:'✓';color:#fff;font-size:9px;position:absolute;left:1.5px;top:-1.5px}
.sw{display:inline-block;width:24px;height:14px;border-radius:7px;background:#D4D4D8;position:relative;flex:0 0 auto}.sw::after{content:'';position:absolute;left:2px;top:2px;width:10px;height:10px;border-radius:50%;background:#fff}
.sw.on{background:#0F766E}.sw.on::after{left:12px}
.lv{width:34px;font-weight:700;color:#52525B}.mn{margin-right:10px}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:10.5px;font-weight:700;margin-left:6px}
.b-cheap{background:#E6F2F0;color:#0F766E}.b-mid{background:#FEF3C7;color:#92400E}.b-heavy{background:#FDE7E7;color:#9F1239}
table.mx{border-collapse:collapse;font-size:12px;margin-top:4px;width:100%;table-layout:fixed}
.mx th,.mx td{border:1px solid #E4E4E7;padding:8px 10px;vertical-align:top;text-align:left}
.mx th{background:#F7FAF9;color:#0F766E;font-size:11.5px}
.mx td.c{text-align:center;font-weight:700;font-size:14px}.mx tr>th:first-child{width:170px}
.mx td.diag{background:#F4F4F5}
.ok{color:#0F766E}.warn{color:#B45309}
.mx .t{font-weight:400;font-size:11.5px;color:#52525B;display:block;margin-top:4px;line-height:1.4}
.hdr-strip{display:flex;gap:4px;flex-wrap:wrap;margin:6px 0 12px}.hdr-strip span{border:1px solid #E4E4E7;border-radius:6px;padding:4px 8px;font-size:11px;font-weight:600;color:#0F766E;background:#fff}
.hdr-strip span.g{background:#EEF4F3}
.lbl{font-weight:600;color:#3F3F46;margin:2px 0 4px}
"""


def build() -> str:
    first7 = ["2NDE GENERALE ET TEC", "3EME", "3ESPOR", "3MUS", "4EME", "4ESPOR", "4MUS"]
    college = [m for g in SCHOOL["Collège"] for m in GRADES[g]]
    lycee = [m for g in SCHOOL["Lycée"] for m in GRADES[g]]
    out = []

    # 0. Point de départ
    out.append(fig(0, "Point de départ : l'écran tel qu'il est maintenant",
        "Colonnes figées et ligne de total livrées (commit du 2026-12-31). Les 15 MEF tiennent sur environ "
        "2 000 px : on n'en voit que 6 ou 7 à la fois, triés par ordre alphabétique (2NDE avant 3EME, collège et "
        "lycée mélangés). Aucun moyen de restreindre ni de regrouper les colonnes.",
        screen("Heures par discipline / MEF", pivot(mef_cols(first7), max_rows=8) + '<div class="scroll" style="--p:35%"></div>')))

    # 1. Domaine fixe
    menu = ('<div class="menu"><div>MEF</div><div>Services par classe</div><div>Tous les services (alignements)</div>'
            '<div>Heures par discipline / MEF — Collège</div><div class="cur">Heures par discipline / MEF — Lycée</div>'
            '<div>Répartitions par discipline / division</div></div>')
    out.append(fig(1, 'Domaine fixe <span class="badge b-cheap">simple</span>',
        "Le filtre est écrit dans ui.json et transmis à read_group : chaque restriction devient un écran du menu. "
        "Ici, deux écrans au lieu d'un. Rien ne change dans le tableau lui-même ; l'utilisateur ne peut pas changer "
        "le filtre.",
        '<div class="two" style="grid-template-columns:260px 1fr">' + menu +
        screen("Heures par discipline / MEF — Lycée", pivot(mef_cols(lycee), discs=discs_in(lycee), max_rows=8, fixed_mefs=lycee)) + "</div>",
        code='"pivotConfig": {\n  "row": {"field": "discipline_id"},\n  "columns": [ … ],\n  "matrix": { … },\n'
             '  "domain": [["school_id", "=", "ref:lycee"]],\n  "frozenColumns": 2,\n  "showColumnTotals": true\n}',
        notes=["Le domaine filtre les <b>services</b> : la colonne « Temps / élève hebdo » et le total ne comptent "
               f"plus que le lycée ({fmt(col_total(HEAD))} → {fmt(col_total(lycee))} ici).",
               "Il faut un champ établissement sur le service, filtrable en SQL (à vérifier : le service le tient "
               "aujourd'hui par sa classe ou son MEF). La référence à l'établissement ne peut pas être un identifiant "
               "écrit en dur : forme exacte à définir.",
               "Coût : une clé de schéma, une ligne dans les trois requêtes. Duplique les écrans : bon pour 2 ou 3 "
               "vues fixes, pas au-delà."]))

    # 2. Filtres au choix
    dd = ('<div class="dd" style="left:96px;top:40px"><div class="h">Établissement</div>'
          '<div class="i on"><span class="ck on"></span>Collège</div><div class="i"><span class="ck"></span>Lycée</div>'
          '<div class="sep"></div><div class="h">Services</div>'
          '<div class="i"><span class="ck"></span>Sans enseignant</div><div class="i"><span class="ck"></span>Avec enseignant</div>'
          '<div class="i"><span class="ck"></span>Alignés</div>'
          '<div class="sep"></div><div class="h">Filtres personnalisés</div>'
          '<div class="i" style="color:#0F766E;justify-content:center">Filtre personnalisé…</div></div>')
    body = (toolbar(BTN_FILTER.replace('class="btn"', 'class="btn on"'), chip("Collège")) +
            '<div style="position:relative">' + dd +
            pivot(mef_cols(["3EME", "3ESPOR", "3MUS", "4EME", "4ESPOR", "4MUS", "5EME"]), discs=discs_in(college), max_rows=8, fixed_mefs=college) +
            '<div class="scroll" style="--p:55%"></div></div>')
    out.append(fig(2, 'Filtres au choix <span class="badge b-mid">moyen</span>',
        "Le bouton « Filtrer » des listes, réutilisé tel quel au-dessus du tableau : filtres prédéfinis groupés "
        "(cases cochables, « ou » dans un groupe, « et » entre groupes), filtres personnalisés enregistrés. "
        "Le choix s'affiche en pastille, comme dans les listes. Ici, « Collège » coché : les colonnes du lycée "
        "disparaissent, les totaux sont recalculés.",
        screen("Heures par discipline / MEF", body),
        code='"pivotConfig": {\n  …,\n  "predefinedFilters": [\n'
             '    {"name": "Collège", "group": "Établissement",\n     "domain": [["school_id", "=", …]]},\n'
             '    {"name": "Lycée", "group": "Établissement", …},\n'
             '    {"name": "Sans enseignant", "group": "Services",\n     "domain": [["teacher_ids", "=", false]]},\n'
             '    {"name": "Alignés", "group": "Services",\n     "domain": [["alignment_id", "!=", false]]}\n  ]\n}',
        notes=["Même forme que <code>listConfig.predefinedFilters</code> : mêmes domaines, même widget "
               "(GenericListFilterPicker), mêmes filtres personnalisés enregistrés.",
               "Les filtres portent sur les services, pas sur les colonnes : « Sans enseignant » montre les "
               "heures encore à pourvoir par discipline et MEF — un usage que ni 3 ni 4 ne permettent.",
               "Le pivot n'a pas de barre d'outils aujourd'hui (seulement pour la sélection) : il faut en poser une.",
               "À trancher : le filtre choisi est-il gardé dans l'URL, comme pour les listes ?"]))

    # 3. Masquer des colonnes
    masked = ("3ESPOR", "4ESPOR", "5ESPOR", "6ESPOR")
    ddc = ('<div class="dd" style="left:8px;top:40px;width:430px"><div class="h">MEF affichés, par niveau</div>' +
           "".join(f'<div class="i"><span class="lv">{g}</span>' + "".join(
               f'<span class="ck {"" if m in masked else "on"}"></span><span class="mn">{e(short(m))}</span>' for m in ms) + "</div>"
               for g, ms in GRADES.items()) +
           '<div class="sep"></div><div class="i" style="color:#0F766E">Tout afficher</div><div class="sep"></div>'
           '<div class="i"><span class="sw on"></span>Masquer les colonnes vides</div>'
           '<div class="i"><span class="sw"></span>Masquer les lignes vides</div></div>')
    shown = ["3EME", "3MUS", "4EME", "4MUS", "5EME", "5MUS", "6EME"]
    body = (toolbar(BTN_COLS.replace('class="btn"', 'class="btn on"'), '<span class="chip">4 MEF masqués <b>×</b></span>') +
            '<div style="position:relative">' + ddc + pivot(mef_cols(shown), max_rows=10) +
            '<div class="scroll" style="--p:48%"></div></div>')
    out.append(fig(3, 'Masquer des colonnes <span class="badge b-cheap">simple</span>',
        "Un sélecteur de colonnes, comme celui des listes : on décoche des MEF (ici les quatre sections sportives), "
        "et deux interrupteurs cachent les colonnes ou les lignes sans heures. Tout se passe dans le navigateur, "
        "sans nouvelle requête.",
        screen("Heures par discipline / MEF", body),
        code='"pivotConfig": {\n  …,\n  "hideEmptyColumns": true,\n  "hideEmptyRows": false\n}\n\n'
             '// la liste des MEF masqués n\'est pas dans ui.json :\n// c\'est un choix de l\'utilisateur, mémorisé',
        notes=["<b>Affichage seulement</b> : « Temps / élève hebdo » et la ligne de total comptent encore les "
               f"colonnes masquées ({fmt(col_total(HEAD))} ici). C'est la différence avec 2 : masquer n'est pas filtrer. "
               "Le dire dans le sélecteur, ou griser la colonne fixe — à trancher.",
               "Les valeurs de colonne sont des données (les MEF de la base), pas des colonnes déclarées : le choix "
               "est à mémoriser par utilisateur et par écran, et à garder quand un MEF apparaît ou disparaît.",
               "Aucune colonne vide sur cette base aujourd'hui ; l'interrupteur sert surtout combiné à 2 "
               "(« Sans enseignant » laisse beaucoup de colonnes vides)."]))

    # 4. Regroupement
    cols_a, groups_a = grade_cols(["6e", "5e", "4e", "3e", "2nde", "1re", "Tle"], opened=("6e", "5e"))
    cols_b, groups_b = grade_cols(["6e", "5e", "4e", "3e", "2nde", "1re", "Tle"])
    out.append(fig(4, 'Regrouper les colonnes sur deux niveaux d\'en-tête <span class="badge b-heavy">lourd</span>',
        "Les MEF sont rangés sous leur niveau. Chaque groupe se plie et se déplie d'un clic sur son en-tête (▸ / ▾) ; "
        "plié, il n'affiche que son sous-total. En haut : 6e et 5e dépliés, les autres pliés. En bas : tout plié, "
        "le tableau tient sans défilement.",
        '<div class="lbl">a. 6e et 5e dépliés (sous-total Σ en fin de groupe)</div>' +
        screen("Heures par discipline / MEF", toolbar(BTN_GROUP.replace('class="btn"', 'class="btn on"'), chip("Niveau")) +
               pivot(cols_a, groups=groups_a, max_rows=6)) +
        '<div class="lbl" style="margin-top:14px">b. Tous les groupes pliés : une colonne par niveau</div>' +
        screen("Heures par discipline / MEF", toolbar(BTN_GROUP.replace('class="btn"', 'class="btn on"'), chip("Niveau")) +
               pivot(cols_b, groups=groups_b, max_rows=6)),
        code='"matrix": {\n  "field": "mef_id",\n  "groupBy": "mef_grade_id",\n  "groupsFolded": true,\n'
             '  "cell": {"type": "aggregate", …}\n}',
        notes=["Le service doit exposer le niveau de son MEF (<code>mef_grade_id</code>), filtrable et regroupable "
               "en SQL comme <code>mef_id</code>. Le MEF porte ce niveau (<code>ref_grade_id</code>) ; même chose "
               "pour l'établissement si l'on veut regrouper par Collège / Lycée.",
               "Sous-totaux : une requête read_group de plus (groupée sur le niveau), qui compte chaque service une "
               "fois — même règle que la ligne de total.",
               "Le choix du regroupement peut être fixé dans ui.json ou laissé à l'utilisateur (bouton "
               "« Regrouper les colonnes » : Niveau, Établissement, aucun).",
               "Le plus coûteux : en-tête sur deux lignes, colonnes figées et pied à recaler, pliage à mémoriser."]))

    # 5. Tri
    alpha = "".join(f"<span>{e(short(m))}</span>" for m in HEAD)
    graded = "".join(f'<span class="{"g" if i % 2 else ""}">{e(short(m))}</span>'
                     for i, g in enumerate(GRADES) for m in GRADES[g])
    out.append(fig(5, 'Trier les colonnes dans un ordre défini <span class="badge b-cheap">simple</span>',
        "Aujourd'hui les colonnes suivent l'ordre alphabétique de leur libellé. Trier selon le niveau du MEF "
        "(séquence du référentiel des niveaux : 6e → Tle), puis par libellé dans un même niveau.",
        '<div class="lbl">Aujourd\'hui : ordre alphabétique</div><div class="hdr-strip">' + alpha + "</div>"
        '<div class="lbl">Proposé : par niveau, puis par libellé (fond alterné = niveau)</div><div class="hdr-strip">' + graded + "</div>",
        code='"matrix": {\n  "field": "mef_id",\n  "orderBy": "mef_grade_sequence, name",\n  …\n}',
        notes=["Besoin d'une clé de tri par valeur de colonne : le rang du niveau, à exposer sur le service "
               "(ou lu sur le MEF).",
               "Sans regroupement (4), le tri suffit à rapprocher les MEF d'un même niveau : c'est une bonne "
               "première marche, presque gratuite si le champ de 4 existe.",
               "Avec 4, l'ordre des groupes vient de la même clé ; le tri s'applique alors dans chaque groupe."]))

    # 6. Cumuls
    Y = '<span class="ok">✓</span>'
    W = '<span class="warn">✓*</span>'
    names = ["1. Domaine fixe", "2. Filtres au choix", "3. Masquer des colonnes", "4. Regrouper", "5. Trier"]
    m = {
        (0, 1): (Y, "Le domaine s'ajoute (« et ») au filtre choisi."),
        (0, 2): (Y, "Indépendants."),
        (0, 3): (Y, "Les groupes sans colonne disparaissent."),
        (0, 4): (Y, "Indépendants."),
        (1, 2): (W, "Indépendants, mais un MEF masqué puis filtré reste masqué quand il revient : garder la liste "
                     "des masqués même si la colonne disparaît."),
        (1, 3): (Y, "Sous-totaux recalculés sur les services filtrés."),
        (1, 4): (Y, "Indépendants."),
        (2, 3): (W, "Masquer un MEF ou un groupe entier. Décider si le sous-total d'un groupe compte ses MEF "
                     "masqués (proposé : oui, masquer n'est pas filtrer)."),
        (2, 4): (Y, "Indépendants."),
        (3, 4): (W, "4 impose l'ordre des groupes ; 5 trie dans chaque groupe. 5 seul suffit souvent."),
    }
    rows = []
    for i, n in enumerate(names):
        tds = []
        for j in range(len(names)):
            if i == j:
                tds.append('<td class="c diag">—</td>')
            else:
                mark, txt = m[(min(i, j), max(i, j))]
                tds.append(f'<td class="c">{mark}<span class="t">{txt}</span></td>' if i < j else f'<td class="c">{mark}</td>')
        rows.append(f"<tr><th>{n}</th>{''.join(tds)}</tr>")
    matrix = (f'<table class="mx"><tr><th></th>{"".join(f"<th>{n}</th>" for n in names)}</tr>{"".join(rows)}</table>')
    out.append(fig(6, "Ce qui se cumule",
        "Toutes les évolutions se cumulent deux à deux : aucune n'exclut une autre. ✓ = indépendantes ; "
        "<span class='warn'>✓*</span> = cumulables, avec une règle à fixer (texte dans la case). Les colonnes figées et "
        "la ligne de total vont avec toutes : la colonne fixe et le total suivent les filtres (1, 2), pas le "
        "masquage (3) ; le regroupement (4) ajoute des sous-totaux au pied.",
        matrix,
        notes=["<b>Filtrer</b> (1, 2) change les nombres ; <b>masquer, regrouper, trier</b> (3, 4, 5) ne changent "
               "que la présentation. C'est la ligne de partage à garder en tête pour chaque total.",
               "Ordre de réalisation proposé : 5 (tri) et 3 (masquer) d'abord, peu coûteux ; puis 2 (filtres), le plus "
               "utile au quotidien ; 1 vient avec 2 presque gratuitement ; 4 en dernier, si le besoin demeure "
               "après 5."]))

    # 7. Tout ensemble
    cols_c, groups_c = grade_cols(["6e", "5e", "4e", "3e"], opened=("6e",))
    cols_c = [c for c in cols_c if c[1] != "6ESPOR"]
    groups_c = [(g, s - 1 if g == "6e" else s, st) for g, s, st in groups_c]
    body = (toolbar(BTN_FILTER.replace('class="btn"', 'class="btn on"'), chip("Collège"),
                    BTN_GROUP.replace('class="btn"', 'class="btn on"'), chip("Niveau"),
                    BTN_COLS.replace('class="btn"', 'class="btn on"'), '<span class="chip">1 MEF masqué <b>×</b></span>') +
            pivot(cols_c, groups=groups_c, discs=discs_in(college), fixed_mefs=college))
    out.append(fig(7, "Tout ensemble",
        "Filtre « Collège » (2), regroupement par niveau avec la 6e dépliée (4) dans l'ordre des niveaux (5), "
        "6ESPOR masqué (3), colonnes figées et ligne de total. Le sous-total Σ 6e compte encore 6ESPOR "
        f"(masquer n'est pas filtrer) : {fmt(col_total(['6ESPOR']))} de plus que la somme des deux colonnes visibles.",
        screen("Heures par discipline / MEF", body)))
    return out


def main(path: str) -> None:
    figs = build()
    toc = "".join(f'<a href="#f{i}">{t}</a>' for i, t in enumerate(
        ["0. Départ", "1. Domaine fixe", "2. Filtres au choix", "3. Masquer", "4. Regrouper", "5. Trier", "6. Cumuls", "7. Tout ensemble"]))
    doc = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="UTF-8"><title>Maquettes — Tableau croisé : filtrer et regrouper les colonnes</title>
<!-- Maquettes du 2026-12-31 pour Pré-rentrée › Besoins › Heures par discipline / MEF (GenericPivot).
     Données réelles de la base de démonstration (Collège et Lycée Claude Bernard), sous-totaux calculés.
     Généré par generer_maquettes.py. Réalisé le même jour (architecture.md § 15.L) : filtres, colonnes
     masquées, colonnes ordonnées et regroupées par niveau. -->
<style>{CSS}</style></head><body>
<h1>Tableau croisé : filtrer et regrouper les colonnes</h1>
<p class="intro">Écran <b>Pré-rentrée › Besoins › Heures par discipline / MEF</b> (composant générique
<code>GenericPivot</code>). Cinq évolutions possibles pour s'y retrouver dans les 15 colonnes de MEF, de la plus
simple à la plus lourde, puis ce qui se cumule. Chaque évolution est une option de <code>pivotConfig</code>,
réutilisable par les autres tableaux croisés. Données réelles de la base de démonstration.</p>
<div class="toc">{toc}</div>
{''.join(figs)}
</body></html>
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)


if __name__ == "__main__":
    main(sys.argv[1])
