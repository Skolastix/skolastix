from sqlalchemy import text


def migrate(db, installed_version):
    db.execute(text("INSERT INTO demo_upgrade_logs (event) VALUES (:e)"), {"e": f"post 1.1.0 from {installed_version}"})
