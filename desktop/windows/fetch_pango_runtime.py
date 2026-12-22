#!/usr/bin/env python3
"""
Récupère les bibliothèques natives dont WeasyPrint (impression PDF, backend/app/core/reports/) a besoin
sous Windows — Pango et sa fermeture de dépendances (GLib, HarfBuzz, Fontconfig, FreeType…) — depuis
le dépôt MSYS2 UCRT64, pour les embarquer dans la distribution autonome (plan §3.3, point 1) :
un poste Windows n'a ni MSYS2 ni « GTK runtime », et l'installer demanderait des droits admin.

Exécuté sur la machine de BUILD (Linux), jamais sur le poste utilisateur :
- télécharge l'index du dépôt (`ucrt64.db`, HTTPS) et calcule la fermeture des dépendances de
  `mingw-w64-ucrt-x86_64-pango` (%DEPENDS%, contraintes de version ignorées, %PROVIDES% résolus) ;
- télécharge chaque paquet et vérifie son SHA-256 contre l'index AVANT toute extraction (un écart =
  échec, rien n'est copié) ;
- n'extrait que `bin/*.dll`, `etc/fonts/` (configuration fontconfig, qui inclut les polices Windows
  via WINDOWSFONTDIR et met son cache sous %LOCALAPPDATA%) et `share/licenses/` (LGPL/MIT : les
  licences voyagent avec les binaires).

Résultat : <sortie>/bin, <sortie>/etc/fonts, <sortie>/licenses, <sortie>/PACKAGES.txt (liste exacte
des paquets et versions embarqués). Un cache local (--cache) évite de retélécharger d'un build à
l'autre ; les hashes y sont revérifiés à chaque usage.

Limite assumée : la signature GPG de l'index MSYS2 n'est pas vérifiée (pas de trousseau MSYS2 sur
la machine de build) — l'intégrité repose sur HTTPS + les SHA-256 de l'index. Voir desktop/README.md.

Usage : python3 -I fetch_pango_runtime.py --out <dossier> [--cache <dossier>]
"""
import argparse
import hashlib
import io
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REPO = "https://repo.msys2.org/mingw/ucrt64"
PREFIX = "mingw-w64-ucrt-x86_64-"
ROOT_PACKAGE = PREFIX + "pango"
# Dépendances déclarées mais inutiles au rendu PDF par WeasyPrint (outils, interpréteurs) — exclues
# de la fermeture si jamais elles y apparaissent, pour ne pas embarquer un Python/Perl de plus.
EXCLUDED = {PREFIX + name for name in ("python", "perl", "tcl", "tk", "gettext-tools", "gobject-introspection")}
KEEP_DIRS = ("ucrt64/bin/", "ucrt64/etc/fonts/", "ucrt64/share/licenses/")


def log(message):
    print(f"==> {message}", flush=True)


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "klepsydrix-build"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def zstd_decompress(data: bytes) -> bytes:
    completed = subprocess.run(["zstd", "-d", "-c", "-q"], input=data, capture_output=True, check=False)
    if completed.returncode != 0:
        sys.exit(f"zstd a échoué ({completed.stderr.decode(errors='replace')}) — installer zstd sur la machine de build.")
    return completed.stdout


def parse_index(db_bytes: bytes) -> dict:
    packages = {}
    with tarfile.open(fileobj=io.BytesIO(zstd_decompress(db_bytes))) as archive:
        for member in archive.getmembers():
            if not member.name.endswith("/desc"):
                continue
            text = archive.extractfile(member).read().decode("utf-8")
            fields, key = {}, None
            for line in text.splitlines():
                if line.startswith("%") and line.endswith("%"):
                    key = line.strip("%")
                    fields[key] = []
                elif line and key:
                    fields[key].append(line)
            name = fields["NAME"][0]
            packages[name] = {
                "name": name,
                "version": fields["VERSION"][0],
                "filename": fields["FILENAME"][0],
                "sha256": fields["SHA256SUM"][0],
                "depends": [re.split(r"[<>=]", d, maxsplit=1)[0] for d in fields.get("DEPENDS", [])],
                "provides": [re.split(r"[<>=]", p, maxsplit=1)[0] for p in fields.get("PROVIDES", [])],
            }
    return packages


def closure(packages: dict, root: str) -> list:
    providers = {}
    for package in packages.values():
        for provided in package["provides"]:
            providers.setdefault(provided, package["name"])
    seen, stack = {}, [root]
    while stack:
        wanted = stack.pop()
        name = wanted if wanted in packages else providers.get(wanted)
        if name is None:
            sys.exit(f"Dépendance introuvable dans l'index MSYS2 : {wanted}")
        if name in seen or name in EXCLUDED:
            continue
        seen[name] = packages[name]
        stack.extend(packages[name]["depends"])
    return sorted(seen.values(), key=lambda p: p["name"])


def get_package(package: dict, cache: Path) -> bytes:
    cached = cache / package["filename"]
    if cached.exists():
        data = cached.read_bytes()
        if hashlib.sha256(data).hexdigest() == package["sha256"]:
            return data
        cached.unlink()
    data = fetch(f"{REPO}/{package['filename']}")
    digest = hashlib.sha256(data).hexdigest()
    if digest != package["sha256"]:
        sys.exit(f"SHA-256 invalide pour {package['filename']} : {digest} != {package['sha256']} — abandon.")
    cached.write_bytes(data)
    return data


def extract(package: dict, data: bytes, out: Path) -> int:
    count = 0
    with tarfile.open(fileobj=io.BytesIO(zstd_decompress(data))) as archive:
        for member in archive.getmembers():
            name = member.name
            if not any(name.startswith(prefix) for prefix in KEEP_DIRS):
                continue
            if not (member.isfile() or member.isdir()) or ".." in Path(name).parts:
                continue
            if name.startswith("ucrt64/bin/") and not name.endswith(".dll"):
                continue
            relative = Path(name).relative_to("ucrt64")
            if relative.parts[0] == "share":  # share/licenses/<pkg> -> licenses/<pkg>
                relative = Path(*relative.parts[1:])
            target = out / relative
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, open(target, "wb") as sink:
                shutil.copyfileobj(source, sink)
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "klepsydrix-msys2-cache")
    args = parser.parse_args()
    if shutil.which("zstd") is None:
        sys.exit("zstd introuvable — requis pour décompresser les paquets MSYS2 (apt install zstd).")

    args.cache.mkdir(parents=True, exist_ok=True)
    log(f"Index {REPO}/ucrt64.db")
    packages = parse_index(fetch(f"{REPO}/ucrt64.db"))
    selected = closure(packages, ROOT_PACKAGE)
    log(f"{len(selected)} paquets dans la fermeture de {ROOT_PACKAGE}")

    if args.out.exists():
        shutil.rmtree(args.out)
    args.out.mkdir(parents=True)
    for package in selected:
        files = extract(package, get_package(package, args.cache), args.out)
        log(f"  {package['name']} {package['version']} — {files} fichiers (sha256 vérifié)")
    (args.out / "PACKAGES.txt").write_text(
        "Bibliothèques natives embarquées pour WeasyPrint (dépôt MSYS2 UCRT64) :\n"
        + "".join(f"{p['name']} {p['version']} sha256={p['sha256']}\n" for p in selected),
        encoding="utf-8",
    )
    dlls = list((args.out / "bin").glob("*.dll"))
    for required in ("libpango-1.0-0.dll", "libpangoft2-1.0-0.dll", "libgobject-2.0-0.dll",
                     "libharfbuzz-0.dll", "libfontconfig-1.dll"):
        if not (args.out / "bin" / required).exists():
            sys.exit(f"{required} absente du résultat — WeasyPrint ne pourrait pas la charger.")
    size = sum(f.stat().st_size for f in args.out.rglob("*") if f.is_file())
    log(f"OK : {len(dlls)} DLL, {size / 1e6:.1f} Mo dans {args.out}")


if __name__ == "__main__":
    main()
