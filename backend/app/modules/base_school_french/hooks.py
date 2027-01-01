"""Points d'entrée du module base_school_french (voir core/modules/upgrade.py)."""
from sqlalchemy import text
from sqlalchemy.orm import Session


def post_install(db: Session):
    # Module ajouté à une base qui a déjà des villes : même traitement qu'à la mise à niveau 1.4.0.
    complete_french_cities(db)


def complete_french_cities(db: Session) -> None:
    """
    Villes déjà présentes, écrites sans passer par l'ORM : pays France pour celles qui n'en ont pas
    (valeur par défaut d'une ville avec ce module, RefCityFrench.create), puis département calculé
    comme RefCityFrench._compute_department — d'après le code INSEE, à défaut le code postal, pour
    une ville de France seulement. Un second passage ne change rien.
    """
    from backend.app.modules.base_school_french.models.ref_department import (
        department_code_from_insee,
        department_code_from_zip,
    )

    connection = db.connection()
    france = connection.execute(text("SELECT id FROM ref_countries WHERE code = 'FR'")).scalar()
    if france is not None:
        connection.execute(text("UPDATE ref_cities SET country_id = :france WHERE country_id IS NULL"), {"france": france})
    departments = {row.code: row.id for row in connection.execute(text("SELECT id, code FROM ref_departments"))}
    cities = connection.execute(text("SELECT id, country_id, insee_code, zip_code, department_id FROM ref_cities")).all()
    for city in cities:
        department = None
        if france is not None and city.country_id == france:
            department = departments.get(department_code_from_insee(city.insee_code) or department_code_from_zip(city.zip_code))
        if department != city.department_id:
            connection.execute(text("UPDATE ref_cities SET department_id = :department WHERE id = :id"), {"department": department, "id": city.id})
