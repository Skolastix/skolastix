"""
Version 1.4.0, après les ajouts automatiques (colonne `ref_cities.department_id`, table
`ref_departments`) et le chargement des départements et des villes livrés : les villes déjà
présentes reçoivent la France pour pays si elles n'en avaient pas — la valeur par défaut d'une ville
avec ce module — puis leur département (voir hooks.complete_french_cities).
"""
from backend.app.modules.base_school_french.hooks import complete_french_cities


def migrate(db, installed_version):
    complete_french_cities(db)
