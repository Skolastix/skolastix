#!/usr/bin/env python3
"""Génère emp_sts_0750001A_2026.xml, l'emploi du temps du collège de démonstration (Skolastix).

Copie adaptée de edt_analysis/XML_STS_SCONET/xsd_et_norme/generer_emp_sts.py (jeu « exemple2 »),
avec deux différences, voir le README.md de ce dossier :
- chemins : lit et écrit dans ce dossier (fichiers nommés <type>_0750001A_2026.xml) ;
- **une matière au plus une fois par jour** pour une classe ou une barrette, comme le veut la règle
  par défaut de Skolastix (« pas deux fois la même matière le même jour ») ; le placement d'origine
  la violait 37 fois. Repli sur l'ancien comportement si aucun créneau ne la respecte.

Ancienne description :

    python3 xsd_et_norme/generer_emp_sts.py

Aucune dépendance : bibliothèque standard seulement. Les fichiers sont réécrits
en place ; le script est idempotent.

Chaque fichier montant est dérivé du sts_emp_RNE_ANNEE.xml de son propre dossier :
tout code de division, de groupe, de matière et tout identifiant d'enseignant y
existe déjà. Le placement horaire est calculé par un ordonnanceur glouton qui
garantit qu'aucune division et aucun enseignant n'a deux séances simultanées ;
les groupes parallèles d'une même barrette partagent en revanche leurs créneaux,
puisqu'ils se partagent les élèves.

Ce script produit des EXEMPLES CONSTRUITS, pas des fichiers de référence. Voir
FORMATS_JUSTIFICATION.md §9 pour ce que le schéma du fichier montant établit et,
surtout, pour ce qu'il ne couvre pas.
"""
import os
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from xml.sax.saxutils import escape

# Racine du jeu de données : le dossier parent de celui qui contient ce script.
BASE = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------
# Calendrier 2026-2027 (rentrée 02/09/2026, fin 04/07/2027 — cf. Communs.xml)
# --------------------------------------------------------------------------
def lundis_annee():
    d = date(2026, 9, 2)                       # rentrée des élèves
    d -= timedelta(days=d.weekday())           # lundi de la semaine de rentrée
    fin = date(2027, 7, 4)
    tous = []
    while d <= fin:
        tous.append(d)
        d += timedelta(days=7)
    # 8 semaines de vacances retirées : Toussaint, Noël, hiver, printemps
    vac = set()
    for debut, n in ((date(2026, 10, 19), 2), (date(2026, 12, 21), 2),
                     (date(2027, 2, 15), 2), (date(2027, 4, 12), 2)):
        for k in range(n):
            vac.add(debut + timedelta(days=7 * k))
    ouvrees = [x for x in tous if x not in vac][:36]
    return ouvrees

SEMAINES_H = lundis_annee()
SEMAINES_A = SEMAINES_H[0::2]
SEMAINES_B = SEMAINES_H[1::2]

ALTERNANCES = [
    ("H", "H", "Toutes les semaines", "Année complète", SEMAINES_H),
    ("A", "Q1", "Semaines A", "Quinzaine A", SEMAINES_A),
    ("B", "Q2", "Semaines B", "Quinzaine B", SEMAINES_B),
]

# --------------------------------------------------------------------------
# Grille horaire
# --------------------------------------------------------------------------
MATIN = ["0800", "0900", "1000", "1100"]
APRESMIDI = ["1330", "1430", "1530", "1630"]
GRILLE = {1: MATIN + APRESMIDI, 2: MATIN + APRESMIDI, 3: MATIN,
          4: MATIN + APRESMIDI, 5: MATIN + APRESMIDI}   # 1=lundi … 5=vendredi
# Ordre de remplissage : on balaie les jours avant d'avancer dans la journée,
# pour étaler les séances d'une même matière sur la semaine plutôt que de les
# empiler sur le lundi matin.
CRENEAUX = [(j, i) for i in range(8) for j in (1, 2, 4, 5, 3)
            if i < len(GRILLE[j])]

CHEVAUCHE = {"H": ("H", "A", "B"), "A": ("H", "A"), "B": ("H", "B")}


class Planning:
    """Occupation des créneaux, par alternance, pour divisions et enseignants."""

    def __init__(self):
        self.occ = {}                                   # (jour, idx, alt) -> set(ressources)
        self.jours = {}                                 # (structure, matière) -> jours déjà pris

    def _libre(self, jour, idx, alt, ressources):
        for a in CHEVAUCHE[alt]:
            if self.occ.get((jour, idx, a), set()) & ressources:
                return False
        return True

    def poser(self, ressources, alt, nb_creneaux=1, cle=None):
        """Retourne (jour, heure_debut) ou None. nb_creneaux consécutifs, même demi-journée.
        `cle` = (structure, matière) : évite d'abord les jours où cette matière a déjà lieu pour
        cette structure, puis, faute de mieux, accepte n'importe quel jour."""
        ressources = set(ressources)
        pris = self.jours.get(cle, set()) if cle else set()
        for eviter in ((True, False) if pris else (False,)):
            for jour, idx in CRENEAUX:
                if eviter and jour in pris:
                    continue
                fin = idx + nb_creneaux
                if fin > len(GRILLE[jour]):
                    continue
                # pas à cheval sur la pause méridienne
                if nb_creneaux > 1 and (idx < 4) != (fin - 1 < 4):
                    continue
                if all(self._libre(jour, k, alt, ressources) for k in range(idx, fin)):
                    for k in range(idx, fin):
                        self.occ.setdefault((jour, k, alt), set()).update(ressources)
                    if cle:
                        self.jours.setdefault(cle, set()).add(jour)
                    return jour, GRILLE[jour][idx]
        return None


# --------------------------------------------------------------------------
# Sérialisation
# --------------------------------------------------------------------------
ENTETE = """<?xml version="1.0" encoding="UTF-8"?>
<!--
  FICHIER XML EXEMPLE CONSTRUIT - NE PAS UTILISER COMME RÉFÉRENCE OFFICIELLE

  emp_sts_<RNE>_<ANNEE>.xml — SENS MONTANT, du logiciel d'emploi du temps vers
  STS-web. Pendant de sts_emp_<RNE>_<ANNEE>.xml, qui va dans l'autre sens.

  Construit d'après ../xsd_et_norme/emp_sts_RNE_ANNEE.xsd, lui-même reconstitué
  à partir du code source de CDT_6000 (import_sconet.php) et de GEPI. Le
  Ministère de l'Éducation Nationale ne publie pas publiquement les
  spécifications officielles des formats d'échange XML.

  Merci aux équipes de développement de CDT_6000 et de GEPI.

  IMPORTANT : ce fichier n'exerce que ce que le schéma sait décrire, soit une
  seule des quatre familles de données que STS-web attend d'un fichier montant
  (services, ARE, indemnités, cours et alternances). Les volumes horaires de
  service, les pondérations, les ARE et les indemnités sont absents : leurs
  balises sont inconnues. Voir les blocs « MANQUE À PRIORI » du schéma et
  ../xsd_et_norme/FORMATS_JUSTIFICATION.md §9.

  Trois balises facultatives sont néanmoins portées ici, toutes reprises du
  fichier descendant du même dossier plutôt qu'inventées : la modalité de cours
  (SERVICE/@CODE_MOD_COURS), les MEF de rattachement (DIVISION/MEFS_APPARTENANCE)
  et le libellé long des groupes (GROUPE/LIBELLE_LONG). Leur NOM est prouvé par
  le descendant ; seule leur PRÉSENCE dans le montant reste SUPPOSÉE, d'où un
  minOccurs="0" au schéma. Voir FORMATS_JUSTIFICATION.md §9.11.

  Ces fichiers seront amenés à être COMPLÉTÉS ou CORRIGÉS en cas de:
  - Découverte de champs manquants
  - Évolutions des formats officiels
  - Corrections d'erreurs d'interprétation

  Statut: DRAFT - À titre informatif uniquement
{extra}-->
"""


def xml_alternances(ind="    "):
    out = ["  <ALTERNANCES>"]
    for code, court, long_, edition, semaines in ALTERNANCES:
        out.append(f'    <ALTERNANCE CODE="{code}">')
        out.append(f"      <LIBELLE_COURT>{court}</LIBELLE_COURT>")
        out.append(f"      <LIBELLE_LONG>{long_}</LIBELLE_LONG>")
        out.append(f"      <LIBELLE_EDITION>{edition}</LIBELLE_EDITION>")
        out.append("      <SEMAINES>")
        for s in semaines:
            out.append(f"        <DATE_DEBUT_SEMAINE>{s.isoformat()}</DATE_DEBUT_SEMAINE>")
        out.append("      </SEMAINES>")
        out.append("    </ALTERNANCE>")
    out.append("  </ALTERNANCES>")
    return out


def xml_services(services, ind):
    """services : liste de (code_matiere, [(id_prof, [(alt, jour, heure, duree), ...]), ...])"""
    out = [f"{ind}<SERVICES>"]
    for code_mat, profs in services:
        out.append(f'{ind}  <SERVICE CODE_MATIERE="{code_mat}" CODE_MOD_COURS="CG">')
        out.append(f"{ind}    <ENSEIGNANTS>")
        for id_prof, seances in profs:
            out.append(f'{ind}      <ENSEIGNANT ID="{id_prof}" TYPE="epp">')
            out.append(f"{ind}        <COURS_RATTACHES>")
            for alt, jour, heure, duree in seances:
                out.append(f"{ind}          <COURS>")
                out.append(f"{ind}            <CODE_ALTERNANCE>{alt}</CODE_ALTERNANCE>")
                out.append(f"{ind}            <JOUR>{jour}</JOUR>")
                out.append(f"{ind}            <HEURE_DEBUT>{heure}</HEURE_DEBUT>")
                out.append(f"{ind}            <DUREE>{duree}</DUREE>")
                out.append(f"{ind}          </COURS>")
            out.append(f"{ind}        </COURS_RATTACHES>")
            out.append(f"{ind}      </ENSEIGNANT>")
        out.append(f"{ind}    </ENSEIGNANTS>")
        out.append(f"{ind}  </SERVICE>")
    out.append(f"{ind}</SERVICES>")
    return out


def ecrire(chemin, extra, divisions, groupes):
    """
    divisions : [(code, services, [codes_mef])]
    groupes   : [(code, [codes_division], services, libelle_long)]

    L'ORDRE des enfants n'est pas libre : SERVICES puis MEFS_APPARTENANCE sous
    DIVISION ; LIBELLE_LONG, DIVISIONS_APPARTENANCE puis SERVICES sous GROUPE.
    Il est repris du fichier descendant, et le schéma l'impose.
    """
    out = [ENTETE.format(extra=extra).rstrip("\n"), "<EDT_STS>"]
    out += xml_alternances()
    out.append("  <DONNEES>")
    out.append("    <STRUCTURE>")
    if divisions:
        out.append("      <DIVISIONS>")
        for code, services, mefs in divisions:
            out.append(f'        <DIVISION CODE="{code}">')
            out += xml_services(services, "          ")
            if mefs:
                out.append("          <MEFS_APPARTENANCE>")
                for m in mefs:
                    out.append(f'            <MEF CODE="{m}"/>')
                out.append("          </MEFS_APPARTENANCE>")
            out.append("        </DIVISION>")
        out.append("      </DIVISIONS>")
    if groupes:
        out.append("      <GROUPES>")
        for code, divs, services, libelle in groupes:
            out.append(f'        <GROUPE CODE="{code}">')
            if libelle:
                out.append(f"          <LIBELLE_LONG>{escape(libelle)}</LIBELLE_LONG>")
            out.append("          <DIVISIONS_APPARTENANCE>")
            for d in divs:
                out.append(f'            <DIVISION_APPARTENANCE CODE="{d}"/>')
            out.append("          </DIVISIONS_APPARTENANCE>")
            out += xml_services(services, "          ")
            out.append("        </GROUPE>")
        out.append("      </GROUPES>")
    out.append("    </STRUCTURE>")
    out.append("  </DONNEES>")
    out.append("</EDT_STS>")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return sum(1 for l in out if "<COURS>" in l)


# ==========================================================================
# exemple1 — jeu minimal : 1 division, 2 groupes de LV1
# ==========================================================================
POOLS = {
    "020700": ["8001", "8002", "8003", "8004", "8005", "8006", "8007", "8008"],
    "061300": ["8009", "8010", "8011", "8012", "8013", "8014", "8015", "8016"],
    "043700": ["8017", "8018", "8019", "8020", "8021", "8022"],
    "030201": ["8023", "8024", "8025", "8026", "8027", "8028"],
    "030202": ["8023", "8024", "8025", "8026", "8027", "8028"],
    "030101": ["8029", "8030", "8031"],
    "030102": ["8029", "8030", "8031"],
    "030602": ["8032", "8033", "8034"],
    "030902": ["8035"],
    "062300": ["8036", "8037", "8038", "8039"],
    "062900": ["8040", "8041", "8042", "8043"],
    "070800": ["8044", "8045", "8046", "8047"],
    "100100": ["8048", "8049", "8050", "8051", "8052"],
    "101300": ["8053"],
    "090100": ["8054", "8055"],
    "081300": ["8056", "8057"],
    "081000": ["8056", "8057"],
    "081100": ["8056", "8057"],
    "084200": ["8058"],
}

# volume hebdomadaire, en séances d'une heure sauf mention (matiere -> {niveau: n})
VOLUMES = {
    "008400": {"*": 1},          # vie de classe, en quinzaine
    "020700": {"6": 4, "*": 4},
    "061300": {"*": 4},
    "043700": {"*": 3},
    "062300": {"6": 1, "*": 2},
    "062900": {"6": 1, "*": 2},
    "070800": {"*": 1},          # une séance de 2 h
    "081300": {"*": 1},
    "090100": {"*": 1},
    "100100": {"6": 3, "*": 3},
    "030101": {"6": 4, "*": 3},
    "030201": {"6": 4, "*": 3},
    "030102": {"*": 3},
    "030202": {"*": 3},
    "030602": {"*": 3},
    "030902": {"*": 3},
    "101300": {"*": 2},
    "081000": {"*": 1},
    "081100": {"*": 1},
    "084200": {"*": 1},
}

CLASSE_ENTIERE = ["008400", "020700", "043700", "061300", "062300", "062900",
                  "070800", "081300", "090100", "100100"]
LV1 = ["030101", "030201"]
LV2 = ["030102", "030202", "030602", "030902"]
OPTIONS_DIVISION = ["101300", "081000", "081100", "084200"]

GESTION = {"030101": "ALL1", "030102": "ALL2", "030201": "AGL1", "030202": "AGL2",
           "030602": "ESP2", "030902": "ITA2", "101300": "HANDB",
           "081000": "EMUGT", "081100": "PCVOI", "084200": "FINST"}


def volume(mat, niveau):
    v = VOLUMES[mat]
    return v.get(niveau, v["*"])


def exemple2():
    r = ET.parse(f"{BASE}/sts_emp_0750001A_2026.xml").getroot()
    struct = {}
    mefs = {}
    pp = {}
    for d in r.find("DONNEES/STRUCTURE/DIVISIONS"):
        struct[d.get("CODE")] = [s.get("CODE_MATIERE") for s in d.iter("SERVICE")]
        # MEF de rattachement, repris tels quels du descendant.
        mefs[d.get("CODE")] = [m.get("CODE") for m in d.iter("MEF")]
    for i in r.iter("INDIVIDU"):
        for x in i.iter("PROF_PRINC"):
            pp[x.findtext("CODE_STRUCTURE")] = i.get("ID")
    # Libellés de matière, pour composer ceux des groupes : le descendant ne
    # déclare aucun GROUPE dans ce jeu, mais il déclare toutes les matières.
    libelle_matiere = {m.get("CODE"): (m.findtext("LIBELLE_LONG") or "").strip()
                       for m in r.iter("MATIERE")}

    p = Planning()
    tours = {m: 0 for m in POOLS}

    def prendre(mat, ressources, alt, nb=1):
        """Choisit un enseignant du vivier qui soit libre au créneau trouvé."""
        pool = POOLS[mat]
        for k in range(len(pool)):
            prof = pool[(tours[mat] + k) % len(pool)]
            pos = p.poser(set(ressources) | {prof}, alt, nb, cle=(tuple(ressources), mat))
            if pos:
                tours[mat] = (tours[mat] + k + 1) % len(pool)
                return prof, pos
        raise RuntimeError(f"placement impossible : {mat} {ressources} {alt}")

    groupes = []

    # 1. Barrettes de langues, par niveau : toutes les divisions du niveau en même temps
    for niveau in ("6", "5", "4", "3"):
        divs = sorted(c for c in struct if c.startswith(niveau + "E"))
        for famille, mats in (("LV1", LV1), ("LV2", LV2)):
            mats_offertes = [m for m in mats if any(m in struct[d] for d in divs)]
            if not mats_offertes:
                continue
            nb = volume(mats_offertes[0], niveau)
            # Les enseignants sont choisis AVANT les créneaux : une barrette
            # occupe simultanément toutes les divisions du niveau et un
            # enseignant par langue, ces derniers devant donc être libres
            # ensemble. Choisir les créneaux d'abord condamnerait les viviers
            # d'un seul enseignant (l'italien, ici) dès le deuxième niveau.
            profs = {}
            for m in mats_offertes:
                pool = POOLS[m]
                profs[m] = pool[tours[m] % len(pool)]
                tours[m] = (tours[m] + 1) % len(pool)
            ressources = set(divs) | set(profs.values())
            creneaux = []
            for _ in range(nb):
                pos = p.poser(ressources, "H", cle=((niveau, famille), famille))
                if pos is None:
                    raise RuntimeError(f"barrette {famille} niveau {niveau} impossible")
                creneaux.append(pos)
            seances = [("H", j, h, "0100") for (j, h) in creneaux]
            for m in mats_offertes:
                concernees = [d for d in divs if m in struct[d]]
                groupes.append((f"{niveau}{famille}.{GESTION[m]}", concernees,
                                [(m, [(profs[m], seances)])],
                                f"{niveau}EME {libelle_matiere[m]}"))

    # 2. Services de classe entière
    divisions = []
    for code in sorted(struct, key=lambda c: (c[0], c)):
        niveau = code[0]
        services = []
        for mat in CLASSE_ENTIERE:
            if mat not in struct[code]:
                continue
            alt = "A" if mat == "008400" else "H"
            nb_creneaux = 2 if mat == "070800" else 1
            duree = "0200" if mat == "070800" else "0100"
            seances = []
            prof_retenu = None
            for _ in range(volume(mat, niveau)):
                if mat == "008400":
                    prof, pos = pp[code], p.poser({code, pp[code]}, alt)
                    if pos is None:
                        raise RuntimeError(f"vie de classe impossible : {code}")
                else:
                    if prof_retenu is None:
                        prof, pos = prendre(mat, [code], alt, nb_creneaux)
                        prof_retenu = prof
                    else:
                        prof = prof_retenu
                        pos = p.poser({code, prof}, alt, nb_creneaux, cle=((code,), mat))
                        if pos is None:
                            prof, pos = prendre(mat, [code], alt, nb_creneaux)
                            prof_retenu = prof
                seances.append((alt, pos[0], pos[1], duree))
            services.append((mat, [(prof_retenu or pp[code], seances)]))
        divisions.append((code, services, mefs[code]))

    # 3. Options portées par un groupe d'une seule division
    for code in sorted(struct, key=lambda c: (c[0], c)):
        for mat in OPTIONS_DIVISION:
            if mat not in struct[code]:
                continue
            seances = []
            prof_retenu = None
            for _ in range(volume(mat, code[0])):
                if prof_retenu is None:
                    prof, pos = prendre(mat, [code], "H")
                    prof_retenu = prof
                else:
                    prof = prof_retenu
                    pos = p.poser({code, prof}, "H", cle=((code,), mat))
                    if pos is None:
                        prof, pos = prendre(mat, [code], "H")
                        prof_retenu = prof
                seances.append(("H", pos[0], pos[1], "0100"))
            groupes.append((f"{code}.{GESTION[mat]}", [code],
                            [(mat, [(prof_retenu, seances)])],
                            f"{code} {libelle_matiere[mat]}"))

    extra = """
  Ce fichier est le pendant montant du sts_emp_RNE_ANNEE.xml du même dossier :
  mêmes codes de division, mêmes codes matière, mêmes identifiants d'enseignant.
  Il ajoute ce que le fichier descendant ne porte pas : les groupes, le
  rattachement des enseignants aux services, et les séances placées.

  Trois structures y coexistent :
    - les divisions, pour les enseignements en classe entière ;
    - les regroupements de langues, un par niveau et par langue, rattachés aux
      cinq divisions du niveau : ce sont des barrettes, tous les groupes d'un
      même niveau occupant les mêmes créneaux ;
    - les groupes d'option, rattachés à une seule division : section sportive
      (handball) et enseignements du MEF musique.
  Le nombre de DIVISION_APPARTENANCE est le seul élément qui distingue un
  regroupement d'un groupe ; aucune balise ne le déclare.

  Le placement est sans conflit : aucune division et aucun enseignant n'a deux
  séances au même moment. La vie de classe est en semaine A, ce qui laisse le
  créneau libre en semaine B.

  Les MEFS_APPARTENANCE de chaque division sont repris tels quels du sts_emp du
  même dossier. Les GROUPE/LIBELLE_LONG en sont dérivés : le descendant ne
  déclare aucun groupe dans ce jeu, mais il déclare toutes les matières, et le
  libellé se compose du niveau — ou du code de division pour une option — suivi
  du LIBELLE_LONG de la matière. Rien n'est inventé de toutes pièces.
"""
    n = ecrire(f"{BASE}/emp_sts_0750001A_2026.xml", extra, divisions, groupes)
    print(f"exemple2 : {n} séances, {len(divisions)} divisions, {len(groupes)} groupes")


exemple2()
