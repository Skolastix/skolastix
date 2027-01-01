"""
Champs binaires des modèles et vignettes des images (audit d'architecture, FRONT-7 ; architecture.md
§ 15.AR).

**Le problème.** Une photo (enseignant, élève, personnel) est rangée dans sa fiche, dans une colonne
JSON `{filename, mime_type, data_base64}` (§ 15.Q). Lue avec chaque ligne, elle partait dans toutes
les listes et dans toutes les listes de choix : 30 Mo pour la liste des élèves d'un collège qui a
des photos, lus dans la base et encodés à chaque chargement, même pour un écran sans avatar.

**La règle, générique** (déduite de `info`, jamais modèle par modèle) :

- toute colonne d'un champ binaire (`info={"type": "binary"}`) est **chargée à la demande**
  (`deferred`) : lire une liste ne la lit pas dans la base. La sérialisation des listes
  (`api/generic.py::serialize_records`) ne la renvoie jamais ; seule la fiche (lecture d'un
  enregistrement) la renvoie ;
- une colonne image (`"widget": "image"` en plus) reçoit deux colonnes compagnes, ajoutées par le
  socle à la définition du modèle (`binary_field_companions`) :
  - `<champ>_128` : la vignette, 128 px au plus de côté (3 à 6 ko), octets JPEG (PNG si l'image a
    de la transparence) ; privée (jamais publiée par l'API générique) et chargée à la demande ;
  - `<champ>_128_version` : l'empreinte de la vignette (12 caractères), publiée (champ de
    support, `hidden`) : c'est tout ce qu'une ligne de liste porte de la photo. Vide sans photo.
- la vignette et son empreinte sont **calculées à l'enregistrement** de la photo, sur tout chemin
  d'écriture (écouteur `before_flush`, comme les champs d'audit) ; une valeur envoyée par un client
  pour l'une ou l'autre est recalculée d'après la photo.

La vignette est servie par sa propre adresse, `/api/avatar/{base}/{ressource}/{id}/{champ}?v=…`
(`api/avatar_endpoints.py`), que le navigateur garde en cache sans jamais la redemander.

Ce n'est pas un stockage hors base : décision de l'audit (FRONT-7, « Faut-il stocker les photos
hors de la base ? »).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import logging
from typing import Any, Optional

from sqlalchemy import Column, LargeBinary, String, Table, event, select, update
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import MappedColumn, Session, mapped_column

from backend.app.core.i18n import N_

logger = logging.getLogger(__name__)

# Côté le plus long de la vignette, en pixels (`avatar_128` / `image_128` d'Odoo). L'avatar est
# affiché en 20 à 32 px : 128 px couvre les écrans à forte densité.
THUMBNAIL_SIZE = 128
THUMBNAIL_JPEG_QUALITY = 85
# Longueur de l'empreinte publiée (hexadécimal de SHA-256) : 48 bits, assez pour qu'une photo
# changée change d'adresse ; c'est une clé de cache, pas une preuve d'intégrité.
THUMBNAIL_VERSION_LENGTH = 12
# Marqueur posé dans l'`info` des colonnes compagnes : le nom du champ image dont elles dérivent.
# Lu par l'échange de données (jamais exportées ni importées) et par la route d'avatar.
THUMBNAIL_OF = "thumbnail_of"


def is_binary_info(info: Optional[dict]) -> bool:
    """Champ binaire générique (`info={"type": "binary"}`), image comprise."""
    return (info or {}).get("type") == "binary"


def is_image_info(info: Optional[dict]) -> bool:
    """Champ image : binaire avec `widget: "image"` (ImageField.vue en fiche, avatar ailleurs)."""
    return is_binary_info(info) and (info or {}).get("widget") == "image"


def thumbnail_column_name(field: str) -> str:
    return f"{field}_128"


def thumbnail_version_column_name(field: str) -> str:
    return f"{field}_128_version"


def _column_info(value: Any) -> Optional[dict]:
    if isinstance(value, MappedColumn):
        return value.column.info
    if isinstance(value, Column):
        return value.info
    return None


def binary_field_companions(name: str, value: Any) -> dict[str, MappedColumn]:
    """
    Prépare un champ d'un modèle mappé AVANT qu'il ne rejoigne la classe (définition du modèle,
    `models/base.py::Base.__init_subclass__`, ou extension par un module,
    `modules/extension.py::apply_extension`) : une colonne binaire devient chargée à la demande ;
    une colonne image reçoit ses deux colonnes compagnes, renvoyées pour être ajoutées à la classe
    sous leur nom. Rien pour un autre champ.
    """
    info = _column_info(value)
    if not is_binary_info(info):
        return {}
    if isinstance(value, MappedColumn):
        value.deferred = True
    else:
        # Une `Column` nue ne porte pas d'option de chargement : le socle n'en déclare pas pour un
        # champ binaire, autant le dire tout de suite plutôt que de laisser la photo dans les listes.
        raise TypeError(f"Champ binaire « {name} » : déclarer la colonne avec mapped_column(), pas Column().")
    if not is_image_info(info):
        return {}
    return {
        thumbnail_column_name(name): mapped_column(
            LargeBinary, nullable=True, deferred=True,
            # Privée : jamais publiée ni acceptée par l'API générique (generic.py), ni échangée.
            info={"private": True, "copy": False, THUMBNAIL_OF: name, "label": N_("Vignette")},
        ),
        thumbnail_version_column_name(name): mapped_column(
            String(THUMBNAIL_VERSION_LENGTH), nullable=True,
            # Champ de support publié (`hidden`) : la seule trace de la photo dans une ligne de
            # liste, d'où l'interface tire l'adresse de l'avatar (utils/avatarUrl.ts).
            info={"hidden": True, "readOnly": True, "copy": False, THUMBNAIL_OF: name,
                  "label": N_("Version de la vignette"), "sortable": False, "filterable": False,
                  "groupable": False},
        ),
    }


def binary_columns(model: type) -> list[str]:
    """Noms des colonnes binaires d'un modèle mappé (rien pour un modèle transitoire)."""
    table = getattr(model, "__table__", None)
    if table is None:
        return []
    return [column.name for column in table.columns if is_binary_info(column.info)]


def image_columns(model: type) -> list[str]:
    """Noms des colonnes image d'un modèle mappé, celles qui ont une vignette."""
    table = getattr(model, "__table__", None)
    if table is None:
        return []
    return [column.name for column in table.columns if is_image_info(column.info)]


# ---------------------------------------------------------------------------------------------
# Calcul de la vignette
# ---------------------------------------------------------------------------------------------

def _image_bytes(value: Any) -> Optional[bytes]:
    if not isinstance(value, dict) or not value.get("data_base64"):
        return None
    try:
        return base64.b64decode(value["data_base64"])
    except (binascii.Error, ValueError, TypeError):
        return None


def make_thumbnail(value: Any) -> Optional[bytes]:
    """
    Vignette d'une valeur de champ image (`{filename, mime_type, data_base64}`) : 128 px au plus de
    côté, proportions gardées (l'avatar la recadre à l'affichage), orientation EXIF appliquée,
    métadonnées retirées. JPEG, ou PNG si l'image a de la transparence. None sans image, ou si les
    octets ne sont pas une image que Pillow sait lire (un SVG, un fichier abîmé) : l'avatar
    affiche alors les initiales.
    """
    raw = _image_bytes(value)
    if raw is None:
        return None
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(raw)) as source:
            # Décodage JPEG réduit d'emblée (sans effet sur un autre format) : une photo de
            # plusieurs mégapixels ne se décode pas en entier pour finir en 128 px.
            source.draft("RGB", (THUMBNAIL_SIZE * 2, THUMBNAIL_SIZE * 2))
            image = ImageOps.exif_transpose(source)
            image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE), Image.Resampling.LANCZOS)
            transparent = image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info)
            out = io.BytesIO()
            if transparent:
                image.convert("RGBA").save(out, "PNG", optimize=True)
            else:
                image.convert("RGB").save(out, "JPEG", quality=THUMBNAIL_JPEG_QUALITY, optimize=True)
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        logger.info("Vignette impossible à calculer (%s) : l'avatar montrera les initiales.", error)
        return None


def thumbnail_version(thumbnail: Optional[bytes]) -> Optional[str]:
    """Empreinte d'une vignette, publiée dans les listes et dans l'adresse de l'avatar."""
    if not thumbnail:
        return None
    return hashlib.sha256(thumbnail).hexdigest()[:THUMBNAIL_VERSION_LENGTH]


def thumbnail_media_type(thumbnail: bytes) -> str:
    return "image/png" if thumbnail.startswith(b"\x89PNG") else "image/jpeg"


# ---------------------------------------------------------------------------------------------
# Calcul à l'enregistrement
# ---------------------------------------------------------------------------------------------

def _changed(obj: Any, key: str) -> bool:
    attribute = sa_inspect(obj).attrs.get(key)
    return attribute is not None and attribute.history.has_changes()


@event.listens_for(Session, "before_flush")
def refresh_thumbnails(session: Session, _flush_context, _instances) -> None:
    """
    Vignette et empreinte recalculées quand la photo change — et aussi quand l'une des deux est
    modifiée seule (valeur envoyée par un client) : elles restent toujours celles de la photo.
    `before_flush`, pour la même raison que `models/base.py::stamp_audit_fields` : la valeur posée
    ici fait partie de l'INSERT ou de l'UPDATE.
    """
    for obj in list(session.new) + list(session.dirty):
        fields = image_columns(type(obj))
        if not fields:
            continue
        is_new = obj in session.new
        for field in fields:
            thumbnail_key, version_key = thumbnail_column_name(field), thumbnail_version_column_name(field)
            if not is_new and not any(_changed(obj, key) for key in (field, thumbnail_key, version_key)):
                continue
            thumbnail = make_thumbnail(getattr(obj, field))
            setattr(obj, thumbnail_key, thumbnail)
            setattr(obj, version_key, thumbnail_version(thumbnail))


# ---------------------------------------------------------------------------------------------
# Bases existantes
# ---------------------------------------------------------------------------------------------

def backfill_thumbnails(connection, model: type) -> int:
    """
    Vignettes des photos déjà enregistrées (migration d'un module, une fois les colonnes compagnes
    ajoutées par `core/modules/schema.py`). Les photos sont lues une à une, pour ne pas charger
    toutes celles d'une base en mémoire à la fois ; une ligne qui a déjà son empreinte est passée
    (le script peut être rejoué). Renvoie le nombre de vignettes écrites.
    """
    table: Table = getattr(model, "__table__")
    written = 0
    for field in image_columns(model):
        photo = table.c[field]
        thumbnail_column = table.c[thumbnail_column_name(field)]
        version_column = table.c[thumbnail_version_column_name(field)]
        ids = connection.execute(
            select(table.c.id).where(photo.is_not(None), version_column.is_(None)).order_by(table.c.id)
        ).scalars().all()
        for record_id in ids:
            value = connection.execute(select(photo).where(table.c.id == record_id)).scalar()
            thumbnail = make_thumbnail(value)
            if thumbnail is None:
                continue
            connection.execute(
                update(table).where(table.c.id == record_id)
                .values({thumbnail_column.name: thumbnail, version_column.name: thumbnail_version(thumbnail)})
            )
            written += 1
    return written
