"""
Table `ir_modules` : ce qu'une base contient RÉELLEMENT (voir specs/archive/plan_modularite.md § 5.4).

`instance.yaml` dit quels modules chaque base *devrait* contenir ; `ir_modules` dit lesquels elle
contient, et en quelle version — c'est ce qui permet de savoir d'où part une base pour jouer les bons
scripts, et de ne jamais rejouer une installation. Table technique (une `Table` SQLAlchemy, pas un
modèle) : invisible de l'API générique et des droits, comme le verrou du mode exclusif.

`state` : `installed`, ou `removed` pour un module retiré de la liste — sa ligne reste, avec sa
version, pour que son retour soit une mise à niveau et non une seconde installation (ses données sont
toujours là).

`active` : le module est-il activé dans cette base (lot 10, voir activation.py) ? Vrai par défaut ;
un module désactivé reste installé, avec ses tables et ses données.
"""
from sqlalchemy import Boolean, Column, Integer, String, Table, true

from backend.app.core.models.base import Base

ir_modules = Table(
    "ir_modules",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(64), nullable=False, unique=True),
    Column("version", String(32), nullable=False),
    Column("state", String(16), nullable=False, server_default="installed"),
    Column("active", Boolean, nullable=False, server_default=true()),
)
