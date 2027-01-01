"""
La liste `modules` d'`instance.yaml` (voir specs/archive/plan_modularite.md § 5.2).

- Une installation neuve reçoit la liste de **tous** les modules existants (`instance.example.yaml`).
- Une installation existante n'a pas encore cette ligne : la première mise à jour l'ajoute, avec tous
  les modules, pour que personne ne perde une fonction. Ensuite, la liste appartient à
  l'administrateur : un module réellement nouveau est signalé, jamais ajouté.
- Exception : un module **extrait** d'un module déjà listé (`extracted_from`) est ajouté, une seule
  fois — sans quoi une fonction disparaîtrait le jour où elle change de module.

Les modules déjà proposés sont notés dans `modules_acknowledged`, pour ne jamais réajouter un module
que l'administrateur a retiré. Le fichier est modifié comme du texte (ajout de lignes) : ses
commentaires sont conservés.

Même façon de faire pour un réglage dont la valeur par défaut d'un mode d'installation change
(`ensure_setting`) : ajouté s'il est absent, jamais touché s'il est présent, quelle que soit sa
valeur — c'est alors le choix de l'administrateur. Premier usage : `timetable_solver.server_executor:
separate` à la mise à jour du paquet Debian (deploy/deb/postinst, architecture.md § 27.J).

Aucune dépendance à la configuration chargée (`settings`) : utilisable par `install.sh` et par le
lanceur Windows avant tout démarrage du serveur.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from backend.app.core.modules.manifest import Manifest

DEFAULT_MODULES_DIR = Path(__file__).resolve().parents[2] / "modules"


def available_modules(modules_dir: Path = DEFAULT_MODULES_DIR) -> list[Manifest]:
    from backend.app.core.modules import discover_modules, resolve_order

    available = discover_modules([modules_dir])
    return resolve_order(sorted(available), available)


def modules_block(names: list[str], key: str = "modules") -> str:
    return f"{key}:\n" + "".join(f"  - {name}\n" for name in names)


def _insert_items(text: str, key: str, names: list[str]) -> str:
    """Ajoute des éléments à une liste YAML en bloc (`key:` suivi de `  - x`), ou crée la clé."""
    if not names:
        return text
    flow = re.search(rf"^{re.escape(key)}:[ \t]*\[([^\]\n]*)\][ \t]*$", text, flags=re.MULTILINE)
    if flow and flow.group(1).strip():
        # Liste en ligne (« modules: [a, b] ») : complétée en ligne, jamais doublée.
        items = [item.strip() for item in flow.group(1).split(",") if item.strip()] + list(names)
        return text[:flow.start()] + f"{key}: [{', '.join(items)}]" + text[flow.end():]
    match = re.search(rf"^{re.escape(key)}:[ \t]*(\[\])?[ \t]*\n", text, flags=re.MULTILINE)
    if match is None:
        if text and not text.endswith("\n"):
            text += "\n"
        return text + "\n" + modules_block(names, key)
    if match.group(1):  # « key: [] »
        return text[:match.start()] + modules_block(names, key) + text[match.end():]
    position = match.end()
    following = text[position:]
    item = re.match(r"((?:[ \t]*-[^\n]*\n|[ \t]*#[^\n]*\n)*)", following)
    end = position + (len(item.group(1)) if item else 0)
    indent = "  "
    existing = re.match(r"(?:[ \t]*#[^\n]*\n)*([ \t]*)-", following)
    if existing:
        indent = existing.group(1)
    return text[:end] + "".join(f"{indent}- {name}\n" for name in names) + text[end:]


def ensure_modules_line(path: Path, modules_dir: Path = DEFAULT_MODULES_DIR) -> list[str]:
    """
    Met à jour la liste `modules` d'un `instance.yaml` existant selon les règles du module ;
    retourne les messages à afficher.
    """
    import yaml

    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    manifests = available_modules(modules_dir)
    names = [m.name for m in manifests]
    messages: list[str] = []

    if "modules" not in data or data.get("modules") is None:
        text = _insert_items(text, "modules", names)
        text = _insert_items(text, "modules_acknowledged", names)
        path.write_text(text, encoding="utf-8")
        return [f"Ligne « modules » ajoutée à {path} avec tous les modules : {', '.join(names)}."]

    listed = list(data.get("modules") or [])
    acknowledged = set(data.get("modules_acknowledged") or []) | set(listed)
    to_add, to_acknowledge = [], []
    for manifest in manifests:
        if manifest.name in acknowledged:
            continue
        to_acknowledge.append(manifest.name)
        origin = manifest.extracted_from
        if origin and origin.get("module") in listed:
            to_add.append(manifest.name)
            messages.append(f"Module « {manifest.name} » extrait de « {origin['module']} » : ajouté à la liste des modules.")
        else:
            messages.append(f"Nouveau module disponible : « {manifest.name} » ({manifest.label or 'sans libellé'}) — non ajouté ; l'ajouter à « modules » pour l'utiliser.")
    if to_add or to_acknowledge:
        text = _insert_items(text, "modules", to_add)
        text = _insert_items(text, "modules_acknowledged", to_acknowledge if "modules_acknowledged" in data else sorted(acknowledged | set(to_acknowledge)))
        path.write_text(text, encoding="utf-8")
    return messages


def ensure_setting(path: Path, dotted_key: str, value: str, comment: Optional[str] = None) -> Optional[str]:
    """
    Ajoute `section.clé: valeur` à un `instance.yaml` qui ne porte pas encore cette clé, à la fin de
    sa section (créée au besoin à la fin du fichier), précédée de `comment` (une ligne de
    commentaire par ligne). Une clé déjà présente n'est jamais modifiée. `value` est écrite telle
    quelle (scalaire YAML). Retourne le message à afficher, ou None si le fichier n'a pas changé.
    Une section écrite en ligne (`section: {…}`) n'est pas réécrite : le message dit quoi ajouter.
    """
    import yaml

    section, _, key = dotted_key.partition(".")
    if not section or not key or "." in key:
        raise ValueError(f"Réglage attendu sous la forme section.clé : « {dotted_key} ».")
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    current = data.get(section)
    if isinstance(current, dict) and key in current:
        return None
    if text and not text.endswith("\n"):
        text += "\n"
    manual = f"Ajouter à la main dans {path}, section « {section} » : {key}: {value}"
    if current is not None and not isinstance(current, dict):
        return f"Section « {section} » illisible ({type(current).__name__}). {manual}"

    header = re.search(rf"^{re.escape(section)}:[ \t]*(#[^\n]*)?$", text, flags=re.MULTILINE)
    if header is None and section in data:
        return f"Section « {section} » écrite en ligne. {manual}"
    if header is None:
        indent, position, prefix = "  ", len(text), f"\n{section}:\n"
    else:
        # Fin de la section : dernière ligne indentée avant la première ligne non vide en colonne 0
        # (clé suivante, ou commentaire qui la précède).
        position = text.index("\n", header.end()) + 1
        indent, cursor = None, position
        for line in text[position:].splitlines(keepends=True):
            if line.strip() and line[0] not in " \t":
                break
            cursor += len(line)
            if line.strip():
                if indent is None and not line.lstrip().startswith("#"):
                    indent = line[:len(line) - len(line.lstrip())]
                position = cursor
        indent, prefix = indent or "  ", ""
    block = prefix + "".join(f"{indent}# {line}".rstrip() + "\n" for line in (comment or "").splitlines())
    block += f"{indent}{key}: {value}\n"
    updated = text[:position] + block + text[position:]
    try:
        reread = (yaml.safe_load(updated) or {}).get(section)
        expected = yaml.safe_load(value)
    except yaml.YAMLError:
        reread, expected = None, None
    if not isinstance(reread, dict) or key not in reread or reread[key] != expected:
        return f"Ajout impossible sans risque. {manual}"
    path.write_text(updated, encoding="utf-8")
    return f"Réglage ajouté à {path} : {section}.{key}: {value}."


def missing_modules_message(config_path: object) -> str:
    """`config_path` : seulement affiché — un chemin, ou le `yaml_file` des réglages (pydantic-settings
    le type chemin, texte ou liste de chemins), None pour le nom par défaut."""
    try:
        names = [m.name for m in available_modules()]
    except Exception:  # noqa: BLE001 - message d'aide, jamais bloquant en lui-même
        names = []
    return (
        f"La liste des modules à charger est absente de {config_path or 'instance.yaml'}. Ajouter :\n\n"
        + modules_block(names)
        + "\n(ou lancer : python -m backend.app.core.modules ensure-config <instance.yaml>)"
    )
