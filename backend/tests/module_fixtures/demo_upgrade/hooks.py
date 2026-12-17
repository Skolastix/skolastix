from sqlalchemy import text


def pre_install(db):
    pass


def post_install(db):
    db.execute(text("INSERT INTO demo_upgrade_logs (event) VALUES ('post_install')"))
