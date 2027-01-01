"""
Type publié des champs liés (`related_field`, voir models/base.py) : comme un champ `related`
d'Odoo, un champ lié publie dans le schéma le type de la colonne qu'il recopie.

Ce qui est vérifié ici : la résolution de la cible, par ses deux chemins — une vraie relation
SQLAlchemy (lue dans le mapper) et une propriété Python sans clé étrangère (lue dans l'annotation
de son type de retour) — et le schéma qui en résulte. Sans elle, le champ était publié sans type :
l'interface affichait un booléen en zone de texte (« false ») et l'API acceptait n'importe quelle
valeur (constaté sur l'onglet « Contraintes mobiles » de la fiche Enseignant).
"""
from typing import Optional

from backend.app.core.api.generic import make_pydantic_model
from backend.app.core.models.base import related_field
from backend.app.modules.base_school.models.service import Service
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint


def _types(model, key: str) -> list:
    prop = make_pydantic_model(model, include_id=True).model_json_schema()["properties"][key]
    return [option.get("type") for option in prop.get("anyOf", [prop])]


def test_cible_par_annotation_de_propriete():
    # Teacher.constraint_record : lien polymorphe (type et identifiant de ressource, aucune clé
    # étrangère), autrefois une propriété annotée, aujourd'hui une relation filtrée
    # (HasResourceConstraint, audit GEN-6) — la cible se lit dans les deux cas.
    descriptor = getattr(Teacher, "only_one_half_day_per_day")
    assert descriptor.target_model(Teacher) is ResourceConstraint
    assert descriptor.target_column(Teacher) is ResourceConstraint.__table__.c.only_one_half_day_per_day


def test_cible_par_relation_sqlalchemy():
    descriptor = getattr(Service, "division_id")
    assert descriptor.target_column(Service) is not None
    assert descriptor.target_column(Service).name == "division_id"


def test_schema_publie_le_type_de_la_colonne_recopiee():
    assert _types(Teacher, "only_one_half_day_per_day") == ["boolean", "null"]
    assert _types(Teacher, "max_hours_per_day") == ["number", "null"]
    assert _types(Teacher, "max_gap_hours_per_week") == ["integer", "null"]
    assert _types(Service, "division_id") == ["integer", "null"]


def test_propriete_sans_annotation_reste_sans_type():
    # On n'exécute jamais la propriété pour deviner sa cible : sans annotation, cible inconnue.
    class Owner:
        @property
        def link(self):
            return None

    field = related_field("link", "anything")
    assert field.target_model(Owner) is None
    assert field.target_column(Owner) is None


def test_annotation_qui_ne_designe_pas_un_modele():
    class Owner:
        @property
        def link(self) -> Optional[int]:
            return None

    assert related_field("link", "anything").target_model(Owner) is None


def test_effacer_un_champ_lie_modifiable_vide_sa_cible():
    # Une contrainte effacée dans la fiche Enseignant arrive à None : elle doit être transmise,
    # comme pour une colonne ordinaire, sans quoi l'effacement est silencieusement ignoré.
    cleaned = Teacher.clean_payload({"max_worked_am_per_week": None}, allow_null=True)
    assert cleaned == {"max_worked_am_per_week": None}


def test_none_ignore_pour_un_champ_lie_en_lecture_seule_ou_une_relation():
    # Service.division_id est un champ lié en lecture seule : un None renvoyé par un formulaire
    # ne doit jamais vider la cible. Une relation _ids à None ne veut pas dire « vider la liste ».
    assert Service.clean_payload({"division_id": None}, allow_null=True) == {}
    assert Teacher.clean_payload({"course_ids": None}, allow_null=True) == {}


def test_none_ignore_en_creation():
    # Sans allow_null (création), un None laisse s'appliquer les valeurs par défaut.
    assert Teacher.clean_payload({"max_worked_am_per_week": None}) == {}
