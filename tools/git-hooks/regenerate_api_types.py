"""Crochet avant commit : contrat de l'API et types de l'interface régénérés depuis l'INDEX.

Architecture.md § 5.J (contrat typé) et § 9 (outillage). Le contrat de l'API pour l'interface
(`frontend/src/types/api.contract.json`), le JSON Schema des `ui.json`
(`backend/app/core/modules/ui.schema.json`) et les types TypeScript qui en sont tirés
(`api.generated.ts`, `ui.generated.ts`) sont commités ; `test_api_contract.py` et `codegen.test.ts`
font échouer la CI s'ils ne suivent pas le code. Ce crochet les régénère au moment du commit et
ajoute au commit ceux qui ont changé : plus de `npm run api:types` à penser à la main.

Pourquoi depuis l'index et pas depuis les fichiers du disque : plusieurs sessions travaillent dans
le même dépôt, avec des modifications non commitées. Le contrat doit décrire le code COMMITÉ, pas
le travail en cours d'à côté. Les fichiers indexés de `backend/` et `frontend/` sont donc extraits
dans un dossier temporaire (`git checkout-index`), qui reçoit l'environnement Python et les
`node_modules` du dépôt (liens), une base SQLite neuve et la configuration de l'instance avec les
modules d'`instance.example.yaml` (ceux de la passe « complet » de la CI, dont le contrat garde la
liste dans `x-skolastix-modules`). `npm run api:types` y tourne tel quel.

Un fichier régénéré différent est ajouté à l'index ; sur le disque, il n'est remplacé que s'il
n'avait pas de modification non indexée (sinon un avertissement le signale, rien n'est écrasé).

Ne tourne que si l'index touche ce dont le contrat dépend (`TRIGGERS`). Ignoré, avec un message,
sans environnement Python ou sans `node_modules` (dépôt pas installé avec `install.sh --dev`).
Contourner une fois : `SKOLASTIX_SKIP_API_TYPES=1 git commit …` (ou `git commit --no-verify`, qui
saute tous les crochets).

Sans dépendance hors de la bibliothèque standard (PyYAML vient de l'environnement du backend).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GENERATED = (
    "frontend/src/types/api.contract.json",
    "frontend/src/types/api.generated.ts",
    "frontend/src/types/ui.generated.ts",
    "backend/app/core/modules/ui.schema.json",
)

# Chemins indexés qui peuvent changer le contrat ou les types (préfixes).
TRIGGERS = (
    "backend/app/",
    "backend/requirements",
    "frontend/src/types/",
    "frontend/scripts/api-types.mjs",
    "frontend/package-lock.json",
    "instance.example.yaml",
)


def git(*args: str, input: bytes | None = None, cwd: Path | None = None) -> bytes:
    return subprocess.run(["git", *args], input=input, cwd=cwd, check=True, capture_output=True).stdout


def say(message: str) -> None:
    print(f"[api:types] {message}", file=sys.stderr)


def triggered() -> bool:
    staged = git("diff", "--cached", "--name-only", "-z").decode().split("\0")
    return any(path.startswith(TRIGGERS) and "/tests/" not in path for path in staged if path)


def installed_checkout(top: Path) -> Path | None:
    """Le dépôt qui a `backend/.venv` et `frontend/node_modules` : celui-ci, sinon le dépôt principal
    (une copie de travail `git worktree` n'a souvent ni l'un ni l'autre)."""
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip())
    for candidate in (top, common.parent):
        if (candidate / "backend" / ".venv").is_dir() and (candidate / "frontend" / "node_modules").is_dir():
            return candidate
    return None


def link_dir(source: Path, link: Path) -> None:
    try:
        link.symlink_to(source, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        # Windows sans droit de créer un lien symbolique : une jonction.
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(source)], check=True, capture_output=True)


def python_of(checkout: Path) -> Path:
    for candidate in (checkout / "backend" / ".venv" / "bin" / "python",
                      checkout / "backend" / ".venv" / "Scripts" / "python.exe"):
        if candidate.exists():
            return candidate
    raise FileNotFoundError("backend/.venv sans interpréteur Python")


def write_config(top: Path, checkout: Path, tmp: Path, python: Path) -> Path:
    """Configuration de l'instance locale (secrets, fournisseurs d'identité…), avec les modules
    d'instance.example.yaml de l'index et une base SQLite dans le dossier temporaire."""
    candidates = [os.environ.get("SKOLASTIX_CONFIG"), top / "instance.yaml", checkout / "instance.yaml"]
    local = next((Path(c) for c in candidates if c and Path(c).exists()), tmp / "instance.example.yaml")
    config = tmp / "instance.hook.yaml"
    script = (
        "import sys, yaml\n"
        "local, example, out, db = sys.argv[1:5]\n"
        "config = yaml.safe_load(open(local, encoding='utf-8'))\n"
        "modules = yaml.safe_load(open(example, encoding='utf-8'))['modules']\n"
        "config['modules'] = list(modules)\n"
        "config['modules_acknowledged'] = list(modules)\n"
        "config['database'] = {'backend': 'sqlite', 'directory': db}\n"
        "open(out, 'w', encoding='utf-8').write(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))\n"
    )
    (tmp / "db").mkdir()
    subprocess.run([str(python), "-c", script, str(local), str(tmp / "instance.example.yaml"), str(config), str(tmp / "db")],
                   check=True, capture_output=True)
    return config


def generate(top: Path, checkout: Path, tmp: Path) -> None:
    files = git("ls-files", "-z", "--", "backend", "frontend", "instance.example.yaml")
    git("checkout-index", "-z", "--stdin", f"--prefix={tmp}{os.sep}", input=files)
    link_dir(checkout / "backend" / ".venv", tmp / "backend" / ".venv")
    link_dir(checkout / "frontend" / "node_modules", tmp / "frontend" / "node_modules")
    python = python_of(checkout)
    env = {**os.environ, "SKOLASTIX_CONFIG": str(write_config(top, checkout, tmp, python))}
    env.pop("KLEPSYDRIX_CONFIG", None)
    steps = (
        ([str(python), "-m", "backend.app.core.init_db"], tmp),
        (["node", "scripts/api-types.mjs"], tmp / "frontend"),
    )
    for command, cwd in steps:
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
        if result.returncode != 0:
            sys.stderr.write(result.stdout[-4000:] + result.stderr[-4000:])
            raise RuntimeError(f"échec de « {' '.join(command)} » sur le code indexé")


def stage_changes(top: Path, tmp: Path) -> list[str]:
    changed = []
    for path in GENERATED:
        fresh = (tmp / path).read_bytes()
        staged_listing = git("ls-files", "-s", "--", path).decode().split()
        staged = git("cat-file", "blob", staged_listing[1]) if staged_listing else None
        if fresh == staged:
            continue
        blob = git("hash-object", "-w", "--stdin", input=fresh).decode().strip()
        mode = staged_listing[0] if staged_listing else "100644"
        git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}")
        changed.append(path)
        on_disk = top / path
        if not on_disk.exists() or on_disk.read_bytes() == staged:
            on_disk.write_bytes(fresh)
        else:
            say(f"{path} a des modifications non indexées : laissé tel quel sur le disque, "
                "la version régénérée est dans le commit.")
    return changed


def main() -> int:
    if os.environ.get("SKOLASTIX_SKIP_API_TYPES") == "1" or not triggered():
        return 0
    top = Path(git("rev-parse", "--show-toplevel").decode().strip())
    checkout = installed_checkout(top)
    if checkout is None or shutil.which("node") is None:
        say("ignoré : ni backend/.venv et frontend/node_modules (install.sh --dev), ni node.")
        return 0
    say("régénération du contrat de l'API et des types depuis l'index…")
    tmp = Path(tempfile.mkdtemp(prefix="skolastix-api-types-"))
    try:
        generate(top, checkout, tmp)
        changed = stage_changes(top, tmp)
    except (RuntimeError, subprocess.CalledProcessError, OSError) as error:
        say(f"{error}\n  Commit arrêté. Corriger, ou passer outre une fois : SKOLASTIX_SKIP_API_TYPES=1 git commit …")
        return 1
    finally:
        # Les liens d'abord : rmtree ne doit jamais descendre dans le vrai .venv ni node_modules.
        for link in (tmp / "backend" / ".venv", tmp / "frontend" / "node_modules"):
            if link.is_symlink() or getattr(link, "is_junction", lambda: False)():  # 3.12+
                link.unlink() if link.is_symlink() else os.rmdir(link)
        shutil.rmtree(tmp, ignore_errors=True)
    if changed:
        say("ajoutés au commit : " + ", ".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
