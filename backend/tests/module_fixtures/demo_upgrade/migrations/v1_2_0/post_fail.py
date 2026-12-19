from sqlalchemy import text


def migrate(db, installed_version):
    db.execute(text("INSERT INTO demo_upgrade_logs (event) VALUES ('post 1.2.0 (annulé)')"))
    raise RuntimeError("Échec volontaire de la migration 1.2.0")
