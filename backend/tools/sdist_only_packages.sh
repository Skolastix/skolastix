# shellcheck shell=bash
# Sourcé par les scripts de paquetage (deploy/deb/build_deb.sh,
# desktop/windows/build_windows_package.sh). Ils installent les dépendances Python verrouillées
# avec `--only-binary :all:` (jamais de compilation à l'assemblage, la même chose sur toutes les
# plateformes) : une dépendance publiée SEULEMENT en sources sur PyPI y échouerait. Celles listées
# ici sont en pur Python : uv les construit depuis leurs sources, dont l'empreinte est vérifiée par
# `--require-hashes` comme celle de toute autre dépendance, et la wheel obtenue (py3-none-any) sert
# sur toutes les plateformes, Windows compris (si une dépendance n'était pas en pur Python, uv
# refuserait la wheel construite pour une autre plateforme que la cible).
#
# À compléter si l'assemblage d'un paquet échoue sur « has no usable wheels » pour une dépendance
# en pur Python.
SDIST_ONLY_PACKAGES=(odfpy)

# Arguments correspondants pour `uv pip install` (`--no-binary` l'emporte, paquet par paquet, sur
# `--only-binary :all:`).
SDIST_ONLY_ARGS=()
for _sdist_only in "${SDIST_ONLY_PACKAGES[@]}"; do
  SDIST_ONLY_ARGS+=(--no-binary "$_sdist_only")
done
unset _sdist_only
