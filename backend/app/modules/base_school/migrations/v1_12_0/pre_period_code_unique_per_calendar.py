"""
Code de période unique par type et par établissement (audit d'architecture, GEN-6 point 1 ;
architecture.md § 10.E), et non plus dans toute la base : l'écran « Calendrier des périodes »
propose P1, P2… pour chaque calendrier, et un deuxième type de période, ou le même type pour le
deuxième établissement d'une cité scolaire, butait sur l'index unique `ix_periods_code`.

Ce script retire cet index unique. L'ajout automatique du schéma (core/modules/schema.py) crée
ensuite les deux index que décrit le modèle : `ix_periods_code` (ordinaire) et
`uq_periods_type_school_code` (unique, sur type, établissement et code). Pas de doublon possible :
l'ancienne règle était plus stricte que la nouvelle. Un second passage ne fait rien.
"""
from sqlalchemy import inspect, text


def migrate(db, installed_version):
    connection = db.connection()
    inspector = inspect(connection)
    if "periods" not in inspector.get_table_names():
        return
    for index in inspector.get_indexes("periods"):
        if index["name"] == "ix_periods_code" and index.get("unique"):
            connection.execute(text('DROP INDEX "ix_periods_code"'))
