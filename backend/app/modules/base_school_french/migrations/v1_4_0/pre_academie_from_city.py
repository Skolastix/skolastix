"""
Version 1.4.0 : l'académie d'un établissement se déduit de sa ville (spec.md, cas particulier
`RefDepartement`) — avant les ajouts automatiques et le chargement des données :

- `schools.academie_id` disparaît : l'académie devient un champ lié (ville → département →
  académie), que l'import STS-web n'écrit plus ;
- les villes déjà présentes qui correspondent à une ville livrée (`data/ref_cities.json`, même code
  postal, même nom aux accents et à la casse près — l'import STS-web écrit « SAINT-MARTIN ») prennent
  le nom livré : le chargement du fichier, qui les reconnaît par le couple nom + code postal, les
  met alors à jour au lieu de créer un doublon.
"""
import json
from pathlib import Path

from sqlalchemy import inspect, text

from backend.app.core.modules.schema import drop_column
from backend.app.modules.base_school.models.ref_country import normalize_country_name as normalize

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "ref_cities.json"


def migrate(db, installed_version):
    connection = db.connection()
    tables = set(inspect(connection).get_table_names())
    if "schools" in tables:
        drop_column(connection, "schools", "academie_id")
    if "ref_cities" not in tables:
        return
    for record in json.loads(DATA_FILE.read_text(encoding="utf-8"))["records"]:
        name, zip_code = record["name"], record["zip_code"]
        rows = connection.execute(text("SELECT id, name FROM ref_cities WHERE zip_code = :zip ORDER BY id"), {"zip": zip_code}).all()
        if any(row.name == name for row in rows):
            continue
        same = next((row for row in rows if normalize(row.name) == normalize(name)), None)
        if same is not None:
            connection.execute(text("UPDATE ref_cities SET name = :name WHERE id = :id"), {"name": name, "id": same.id})
