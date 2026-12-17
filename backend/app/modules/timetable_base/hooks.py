"""Points d'entrée du bloc provisoire (voir core/modules/upgrade.py)."""


def post_install(db):
    # Réglages système et tables de référence d'une base neuve. Jamais rejoué sur une base
    # existante : celles d'avant les modules sont inscrites sans réinstallation.
    from backend.app.core.init_db import seed_reference_data

    seed_reference_data(db)
