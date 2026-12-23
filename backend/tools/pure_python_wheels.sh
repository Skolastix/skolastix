#!/usr/bin/env bash
# Construit, pour les paquets de distribution (deploy/deb/build_deb.sh,
# desktop/windows/build_windows_package.sh), les wheels des dépendances publiées SEULEMENT en
# sources sur PyPI. Ces scripts installent avec `--only-binary :all:` (jamais de compilation au
# moment de l'assemblage, et la même chose sur toutes les plateformes) : une dépendance sans wheel
# y échouerait. Celles listées ici sont en pur Python, donc leur wheel (py3-none-any) sert sur
# toutes les plateformes, Windows compris. Le script le vérifie.
#
# Usage : backend/tools/pure_python_wheels.sh <python du venv> <constraints.txt> <dossier de sortie>
# Puis : uv pip install … --find-links <dossier de sortie>
set -euo pipefail

# Dépendances de backend/requirements.txt publiées sans wheel : à compléter si l'assemblage d'un
# paquet échoue sur « has no usable wheels » pour une dépendance en pur Python.
SDIST_ONLY=(odfpy)

die() { echo "❌ $*" >&2; exit 1; }

[[ $# -eq 3 ]] || die "Usage : $0 <python du venv> <constraints.txt> <dossier de sortie>"
VENV_PY="$1"; CONSTRAINTS="$2"; OUT="$3"
mkdir -p "$OUT"

for name in "${SDIST_ONLY[@]}"; do
  # Même version que le venv testé (ligne « nom==version » des contraintes).
  pin="$(grep -iE "^${name}==" "$CONSTRAINTS" || true)"
  [[ -n "$pin" ]] || die "$name absent de $CONSTRAINTS (installé dans le venv de développement ?)."
  "$VENV_PY" -m pip wheel --quiet --no-deps --wheel-dir "$OUT" "$pin"
done

for wheel in "$OUT"/*.whl; do
  [[ "$wheel" == *-py3-none-any.whl || "$wheel" == *-py2.py3-none-any.whl ]] \
    || die "$(basename "$wheel") n'est pas une wheel en pur Python : elle ne servirait que sur cette plateforme."
done
