"""
Nomenclature des pays (`data/ref_countries.json`, ISO 3166-1) : avant que le fichier ne soit chargé,
chaque pays déjà présent reçoit son code s'il est reconnu à son nom normalisé — « FRANCE », créé par
un import SIECLE, devient la ligne `FR` au lieu de côtoyer un doublon « France ». Le chargement des
données (après les ajouts automatiques du schéma) ajoute ensuite les pays manquants et donne aux
pays reconnus le nom du fichier. Un pays non reconnu garde son nom, sans code.

Script `pre_` : il doit passer avant ce chargement. La colonne `code` (version 1.7.0) peut donc
manquer encore ; elle est créée ici avec son index unique, sous les noms qu'emploierait l'ajout
automatique (`core/modules/schema.py`), qui la trouve ensuite présente et n'y touche plus.
"""
import json
from pathlib import Path

from sqlalchemy import inspect, text

from backend.app.modules.base_school.models.ref_country import normalize_country_name

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "ref_countries.json"


def migrate(db, installed_version):
    connection = db.connection()
    if "ref_countries" not in inspect(connection).get_table_names():
        return
    columns = {column["name"] for column in inspect(connection).get_columns("ref_countries")}
    if "code" not in columns:
        connection.execute(text('ALTER TABLE "ref_countries" ADD COLUMN "code" VARCHAR(3)'))
        connection.execute(text('CREATE UNIQUE INDEX "uq_ref_countries_code" ON "ref_countries" ("code")'))

    records = json.loads(DATA_FILE.read_text(encoding="utf-8"))["records"]
    by_name = {normalize_country_name(record["name"]): record for record in records}
    used = {row.code for row in connection.execute(text('SELECT code FROM "ref_countries" WHERE code IS NOT NULL'))}
    rows = connection.execute(text('SELECT id, name FROM "ref_countries" WHERE code IS NULL ORDER BY id')).all()
    # Le nom exact du fichier d'abord : si « France » et « FRANCE » coexistent, c'est « France » qui
    # prend le code (le renommage qui suit ne heurte alors pas l'unicité du nom).
    rows.sort(key=lambda row: by_name.get(normalize_country_name(row.name), {}).get("name") != row.name)
    for row in rows:
        record = by_name.get(normalize_country_name(row.name))
        if record is None or record["code"] in used:
            continue
        connection.execute(text('UPDATE "ref_countries" SET code = :code WHERE id = :id'), {"code": record["code"], "id": row.id})
        used.add(record["code"])
