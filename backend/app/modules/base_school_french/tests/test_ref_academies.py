"""
Nomenclature des académies livrée par base_school_french (`data/ref_academies.json`) : les codes de
la BCN, ceux que porte le flux STS-web (`PARAMETRES/UAJ/ACADEMIE/CODE`).
"""
import json
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "ref_academies.json"


def test_data_file_is_the_national_list():
    document = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    assert document["model"] == "ref_academies" and document["key"] == "code" and document["update"] is True
    academies = {record["code"]: record["name"] for record in document["records"]}
    assert len(academies) == len(document["records"]) == 34
    assert all(len(code) == 2 and code.isdigit() for code in academies)
    assert len(set(academies.values())) == 34
    assert {"01": "Paris", "24": "Créteil", "25": "Versailles", "43": "Mayotte", "70": "Normandie"}.items() <= academies.items()
    # Caen (05) et Rouen (21) ont fusionné en 2020 dans l'académie de Normandie (70).
    assert "05" not in academies and "21" not in academies
