"""
Import et export génériques, façon Odoo (voir architecture.md § 29, specs/archive/plan_import_export.md).

- `formats/` : lecteurs et écrivains purs (CSV, XLSX, ODS, TSV) ;
- `fields.py` : catalogue des champs exportables et importables, déduit du modèle ;
- `export.py` : lignes d'un export, lues avec les droits de l'utilisateur ;
- `importer.py` : moteur d'import (plan, mode Test, tout ou rien).
"""
