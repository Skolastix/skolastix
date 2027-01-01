"""Crochet avant commit : le cliquet de qualité (ruff, ESLint) sur les fichiers indexés.

Architecture.md § 9.M (cliquet) et § 5.J (crochets). La CI fait échouer une poussée dès qu'un
fichier a plus d'erreurs ruff ou ESLint, pour une règle, que la référence versionnée
(`tools/quality/baselines/`). Ce crochet fait la même vérification au moment du commit, sur les
seuls fichiers que le commit ajoute ou modifie : l'erreur se voit tout de suite, plus une heure plus
tard sur GitHub.

Comme le crochet du contrat de l'API (regenerate_api_types.py), il lit l'INDEX et pas le disque :
plusieurs sessions partagent le dépôt, avec des modifications non commitées. L'index est extrait
dans un dossier temporaire (`git checkout-index`, références du cliquet comprises), avec un lien vers
les `node_modules` du dépôt, et `tools/quality/ratchet.py <outil> --files …` y tourne.

Une nouvelle erreur arrête le commit, avec sa liste. Passer outre une fois :
`SKOLASTIX_SKIP_QUALITY=1 git commit …` (ou `git commit --no-verify`, qui saute tous les crochets).
Ignoré, avec un message, sans ruff dans l'environnement Python (`install.sh --dev`) ou sans
`node_modules`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RUFF = (".py",)
ESLINT = (".js", ".mjs", ".cjs", ".ts", ".tsx", ".vue")


def git(*args: str, input: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], input=input, check=True, capture_output=True).stdout


def say(message: str) -> None:
    print(f"[qualité] {message}", file=sys.stderr)


def staged_files() -> list[str]:
    # Ajoutés, copiés, modifiés, renommés : un fichier supprimé n'a plus rien à analyser.
    output = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode()
    return [path for path in output.split("\0") if path]


def node_modules() -> Path | None:
    top = Path(git("rev-parse", "--show-toplevel").decode().strip())
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip())
    for checkout in (top, common.parent):
        if (checkout / "frontend" / "node_modules").is_dir():
            return checkout / "frontend" / "node_modules"
    return None


def link_dir(source: Path, link: Path) -> None:
    try:
        link.symlink_to(source, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(source)], check=True, capture_output=True)


def main() -> int:
    if os.environ.get("SKOLASTIX_SKIP_QUALITY") == "1":
        return 0
    staged = staged_files()
    python_files = [p for p in staged if p.endswith(RUFF)]
    frontend_files = [p for p in staged if p.startswith("frontend/") and p.endswith(ESLINT)]
    checks = []
    if python_files:
        if subprocess.run([sys.executable, "-m", "ruff", "--version"], capture_output=True).returncode == 0:
            checks.append(("ruff", python_files))
        else:
            say("ruff ignoré : absent de l'environnement Python (install.sh --dev).")
    modules = node_modules() if frontend_files else None
    if frontend_files:
        if modules is not None and shutil.which("npx") is not None:
            checks.append(("eslint", frontend_files))
        else:
            say("ESLint ignoré : ni frontend/node_modules ni npx.")
    if not checks:
        return 0

    tmp = Path(tempfile.mkdtemp(prefix="skolastix-quality-"))
    link = tmp / "frontend" / "node_modules"
    try:
        git("checkout-index", "-a", f"--prefix={tmp}{os.sep}")
        # Le cliquet de ce crochet (qui connaît `--files`), pas forcément celui de l'index ; les
        # références, elles, restent celles de l'index.
        shutil.copyfile(Path(__file__).resolve().parents[1] / "quality" / "ratchet.py",
                        tmp / "tools" / "quality" / "ratchet.py")
        if modules is not None:
            link_dir(modules, link)
        failed = False
        for tool, files in checks:
            result = subprocess.run([sys.executable, str(tmp / "tools" / "quality" / "ratchet.py"), tool, "--files", *files],
                                    cwd=tmp, capture_output=True, text=True)
            if result.returncode != 0:
                failed = True
                sys.stderr.write(result.stdout + result.stderr)
        if failed:
            say("nouvelles erreurs (ci-dessus) : la CI refuserait ce commit. Commit arrêté.\n"
                "  Corriger, ou passer outre une fois : SKOLASTIX_SKIP_QUALITY=1 git commit …")
            return 1
    finally:
        # Le lien d'abord : rmtree ne doit jamais descendre dans le vrai node_modules.
        if link.is_symlink():
            link.unlink()
        elif getattr(link, "is_junction", lambda: False)():  # 3.12+
            os.rmdir(link)
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
