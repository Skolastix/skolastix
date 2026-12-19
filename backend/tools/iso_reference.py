"""
Référence d'isofonctionnalité du chantier « modularité » (voir specs/plan_modularite.md § 7.1).

Enregistre l'état observable de l'application sur une base de démonstration — schéma de l'API,
menus par profil, droits, assistants et actions, contenu des bases, rapports, exports, problème
envoyé au solveur — puis compare deux enregistrements. La moindre différence non acceptée fait
échouer la comparaison.

Utilisation :

    python -m backend.tools.iso_reference record <dossier>            # état actuel
    python -m backend.tools.iso_reference record <dossier> --screens  # + captures d'écran
    python -m backend.tools.iso_reference compare <référence> <nouveau>

Chaque enregistrement tourne dans un dossier de travail isolé : sa propre configuration
d'instance (copie de `instance.example.yaml`, base SQLite dans un dossier temporaire), donc sans
jamais toucher à la base de développement ni au serveur en cours d'exécution. Le jeu de
démonstration utilise le hasard (`random`) : la graine est fixée ici, pour que deux
enregistrements produisent les mêmes données sans modifier `init_demo.py`.

Ce qui varie légitimement d'une exécution à l'autre est normalisé à l'enregistrement : dates
d'audit, empreintes de mots de passe (sel aléatoire), date et heure du jour dans les documents.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_SEED = 20261217
DEMO_DB = "timetable"
FRESH_DB = "fresh"


# --------------------------------------------------------------------------------------------
# Préparation de l'environnement isolé (AVANT tout import de backend.app : la configuration est
# lue à l'import de backend.app.core.config).
# --------------------------------------------------------------------------------------------

def _prepare_workdir(workdir: Path, frontend_dist: Path | None = None, port: int | None = None) -> Path:
    import yaml

    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "db").mkdir(exist_ok=True)
    config = yaml.safe_load((REPO_ROOT / "instance.example.yaml").read_text(encoding="utf-8")) or {}
    config.setdefault("database", {})
    config["database"]["backend"] = "sqlite"
    config["database"]["directory"] = str(workdir / "db")
    config.setdefault("server", {})
    if frontend_dist is not None:
        config["server"]["frontend_dist"] = str(frontend_dist)
    if port is not None:
        origin = f"http://127.0.0.1:{port}"
        config["server"]["allowed_origins"] = [origin, f"http://localhost:{port}"]
        config["server"]["public_url"] = origin
    # Clé de signature factice : le dossier de travail est jetable, jamais exposé.
    config["secret_key"] = "iso-reference-workdir-only-not-a-secret"
    # Journaux dans la sortie standard uniquement.
    config.pop("logging", None)
    config_path = workdir / "instance.yaml"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return config_path


# --------------------------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------------------------

AUDIT_DATE_COLUMNS = {"create_date", "write_date"}
SECRET_COLUMNS = {"password_hash", "token_hash"}


def _today_patterns() -> list[tuple[re.Pattern, str]]:
    today = date.today()
    return [
        (re.compile(re.escape(today.isoformat()) + r"([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?"), "<TODAY>"),
        (re.compile(re.escape(today.strftime("%d/%m/%Y")) + r"( (à )?\d{1,2}[:h]\d{2}(:\d{2})?)?"), "<TODAY>"),
        (re.compile(re.escape(today.strftime("%Y%m%d")) + r"(\d{4,6})?"), "<TODAY>"),
    ]


def _normalize_text(text: str) -> str:
    for pattern, replacement in _today_patterns():
        text = pattern.sub(replacement, text)
    return text


def _decode_files(node):
    """Fichiers exportés (base64) remis en texte, pour être normalisés et comparés ligne à ligne."""
    import base64

    if isinstance(node, list):
        return [_decode_files(item) for item in node]
    if not isinstance(node, dict):
        return node
    result = {}
    for key, value in node.items():
        if key == "data_base64" and isinstance(value, str):
            try:
                result["data_text"] = base64.b64decode(value).decode("utf-8").splitlines()
                continue
            except (ValueError, UnicodeDecodeError):
                pass
        result[key] = _decode_files(value)
    return result


def _drop_audit_dates(node):
    if isinstance(node, list):
        return [_drop_audit_dates(item) for item in node]
    if isinstance(node, dict):
        return {k: _drop_audit_dates(v) for k, v in node.items() if k not in AUDIT_DATE_COLUMNS}
    return node


def _json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, bytes):
        return f"<bytes:{len(value)}>"
    return str(value)


def _dump(path: Path, data, sort_keys: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=1, sort_keys=sort_keys, default=_json_default) + "\n",
        encoding="utf-8",
    )


# --------------------------------------------------------------------------------------------
# Enregistrement
# --------------------------------------------------------------------------------------------

def _dump_database(engine, out: Path, name: str) -> None:
    """Contenu de chaque table (lignes triées, colonnes triées par nom) et description du schéma."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    schema = {}
    data = {}
    with engine.connect() as conn:
        for table in sorted(inspector.get_table_names()):
            columns = inspector.get_columns(table)
            schema[table] = {
                "columns": {
                    c["name"]: {
                        "type": str(c["type"]),
                        "nullable": c["nullable"],
                        "default": None if c.get("default") is None else str(c["default"]),
                    }
                    for c in sorted(columns, key=lambda c: c["name"])
                },
                "unique": sorted(
                    [sorted(u["column_names"]) for u in inspector.get_unique_constraints(table)]
                    + [sorted(i["column_names"]) for i in inspector.get_indexes(table) if i.get("unique")]
                ),
                "foreign_keys": sorted(
                    f"{','.join(fk['constrained_columns'])}->{fk['referred_table']}.{','.join(fk['referred_columns'])}"
                    f" ondelete={(fk.get('options') or {}).get('ondelete')}"
                    for fk in inspector.get_foreign_keys(table)
                ),
            }
            names = sorted(c["name"] for c in columns if c["name"] not in AUDIT_DATE_COLUMNS)
            rows = conn.execute(text(f'SELECT {", ".join(chr(34) + n + chr(34) for n in names)} FROM "{table}"')).all()
            normalized = []
            for row in rows:
                record = {}
                for column_name, value in zip(names, row):
                    if column_name in SECRET_COLUMNS and value is not None:
                        value = "<secret>"
                    record[column_name] = value
                normalized.append(record)
            normalized.sort(key=lambda r: json.dumps(r, sort_keys=True, default=_json_default))
            data[table] = normalized
    _dump(out / f"db_{name}_schema.json", schema)
    _dump(out / f"db_{name}_data.json", data)


def _make_client():
    """TestClient sur l'application réelle, avec une identité choisie à chaque requête."""
    from fastapi import Depends
    from fastapi.testclient import TestClient

    from backend.app.core.database import current_db_user, get_db
    from backend.app.main import app
    from backend.app.models.user import User

    state = {"email": None}

    def override_current_db_user(db=Depends(get_db)):
        user = db.query(User).filter(User.email == state["email"]).one()
        db.klepsydrix_user_id = user.id
        return user

    app.dependency_overrides[current_db_user] = override_current_db_user
    client = TestClient(app)
    client.headers.update({"X-Klepsydrix-Database": DEMO_DB})
    return client, state


def _create_profile_users() -> None:
    """Deux comptes en plus du compte de démonstration (Admin) : Consultation, et sans aucun droit."""
    from backend.app.core.database import SessionLocal
    from backend.app.models.access import ResGroup
    from backend.app.models.user import User

    db = SessionLocal()
    try:
        consultant = User.create(db, {"first_name": "Iso", "last_name": "Consultation", "email": "iso-consultation@klepsydrix.local"})
        User.create(db, {"first_name": "Iso", "last_name": "Sans droit", "email": "iso-noright@klepsydrix.local"})
        group = db.query(ResGroup).filter(ResGroup.name == "Consultation").one()
        group.update(db, {"user_ids": [u.id for u in group.users] + [consultant.id]})
        db.commit()
    finally:
        db.close()


PROFILES = {
    "admin": "demo@klepsydrix.fr",
    "consultation": "iso-consultation@klepsydrix.local",
    "noright": "iso-noright@klepsydrix.local",
}


def _record_api(out: Path) -> None:
    from backend.app.api.generic import MODEL_MAP
    from backend.app.main import app

    # 1. Schéma complet de l'API : chemins et schémas triés par nom (leur ordre n'est visible de
    # personne), mais l'ordre des PROPRIÉTÉS de chaque schéma est conservé tel quel : c'est lui qui
    # fixe l'ordre des champs dans les écrans construits à partir du modèle.
    openapi = app.openapi()
    openapi = dict(openapi)
    openapi["paths"] = {k: openapi["paths"][k] for k in sorted(openapi["paths"])}
    components = dict(openapi.get("components", {}))
    components["schemas"] = {k: components["schemas"][k] for k in sorted(components.get("schemas", {}))}
    openapi["components"] = components
    _dump(out / "openapi.json", openapi)

    client, state = _make_client()

    # 2. Menus et panneaux reçus par chaque profil.
    for profile, email in PROFILES.items():
        state["email"] = email
        response = client.get("/api/ui/menus")
        _dump(out / f"menus_{profile}.json", {"status": response.status_code, "body": response.json()})

    state["email"] = PROFILES["admin"]

    # 3. Actions et assistants (étapes, champs, boutons), par ressource.
    actions = {}
    for resource in sorted(MODEL_MAP):
        response = client.get(f"/api/generic/{resource}/actions")
        actions[resource] = {"status": response.status_code, "body": response.json()}
    _dump(out / "actions.json", actions)

    # 4. Contenu de chaque ressource tel que l'API le sert à un administrateur, champs calculés
    # compris : c'est ce qui couvre les calculs faits à la lecture. Les clés de chaque
    # enregistrement sont triées (leur ordre dans une réponse JSON n'est visible de personne).
    for resource in sorted(MODEL_MAP):
        response = client.get(f"/api/generic/{resource}", params={"limit": 100000})
        try:
            body = response.json()
        except ValueError:
            body = response.text
        _dump(out / "records" / f"{resource}.json", {"status": response.status_code, "body": _drop_audit_dates(body)}, sort_keys=True)

    # 5. Rapports : registre, et rendu HTML de chacun sur toutes les données accessibles.
    response = client.get("/api/report/registry")
    registry = response.json()
    _dump(out / "reports_registry.json", registry)
    for report in registry:
        response = client.get(f"/api/report/{report['name']}", params={"format": "html"})
        (out / "reports").mkdir(exist_ok=True)
        (out / "reports" / f"{report['name']}.html").write_text(
            f"<!-- status {response.status_code} -->\n" + _normalize_text(response.text), encoding="utf-8"
        )

    # 6. Problèmes envoyés au solveur et score de la solution actuelle, à données fixes.
    from backend.app.core.database import SessionLocal
    from backend.app.modules.base_school.models.school import School
    db = SessionLocal()
    try:
        school_ids = [school.id for school in db.query(School).order_by(School.id).all()]
    finally:
        db.close()
    for kind in ("COURSE_PLACEMENT", "CLASSROOM_ASSIGNMENT", "OPTIMIZE_COURSE_PLACEMENT", "OPTIMIZE_CLASSROOM_ASSIGNMENT"):
        params = {"max_compute_seconds": 60, "max_no_progress_seconds": 10} if kind == "OPTIMIZE_COURSE_PLACEMENT" else {}
        response = client.get(f"/api/solver/{kind}/problem", params=params)
        try:
            body = response.json()
        except ValueError:
            body = response.text
        _dump(out / "solver" / f"{kind}_problem.json", {"status": response.status_code, "body": body}, sort_keys=True)
    response = client.get("/api/timetable/score")
    _dump(out / "solver" / "score.json", {"status": response.status_code, "body": response.json()}, sort_keys=True)

    # 7. Exports STS-web et SIECLE (écrivent en base : en dernier). Contenu normalisé (date du jour).
    exports = {}
    calls = [
        (resource, method, school_id)
        for school_id in school_ids
        for resource, method in (
            ("wizard_sts_exports", "rpc_audit"),
            ("wizard_sts_exports", "rpc_export"),
            ("wizard_eleves_exports", "rpc_preview"),
            ("wizard_eleves_exports", "rpc_export"),
        )
    ]
    for resource, method, school_id in calls:
        response = client.post(f"/api/generic/{resource}/1/call/{method}", json={"args": [], "kwargs": {"school_id": school_id}})
        try:
            body = _decode_files(response.json())
            body = json.loads(_normalize_text(json.dumps(body, ensure_ascii=False)))
        except ValueError:
            body = _normalize_text(response.text)
        exports[f"{resource}.{method}.school_{school_id}"] = {"status": response.status_code, "body": body}
    _dump(out / "exports.json", exports, sort_keys=True)


def _record_in_process(workdir: Path, out: Path) -> None:
    import random

    from backend.app.core import db_registry
    from backend.app.core.init_db import init_prod_data
    from backend.app.core.init_demo import seed_demo_data

    random.seed(DEMO_SEED)
    init_prod_data(slug=FRESH_DB)
    _dump_database(db_registry.engine_for(FRESH_DB), out, "fresh")

    random.seed(DEMO_SEED)
    seed_demo_data()
    _create_profile_users()
    _dump_database(db_registry.engine_for(DEMO_DB), out, "demo")

    _record_api(out)


def _build_frontend(dist: Path) -> None:
    result = subprocess.run(
        ["npx", "vite", "build", "--outDir", str(dist), "--emptyOutDir"],
        cwd=REPO_ROOT / "frontend", capture_output=True, text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout + result.stderr)
        raise SystemExit("Échec de la compilation du frontend.")


def _record_screens(workdir: Path, out: Path, port: int) -> None:
    """Captures de chaque page du menu, servies par un serveur dédié sur la base de démonstration."""
    import time
    import urllib.request

    dist = workdir / "dist"
    _build_frontend(dist)
    config_path = _prepare_workdir(workdir, frontend_dist=dist, port=port)
    env = dict(os.environ, KLEPSYDRIX_CONFIG=str(config_path))
    log = open(workdir / "server.log", "w")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=REPO_ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        else:
            raise SystemExit(f"Le serveur de captures n'a pas démarré (voir {workdir / 'server.log'}).")
        result = subprocess.run(
            ["node", str(REPO_ROOT / "frontend" / "scripts" / "iso-screenshots" / "capture.mjs"),
             f"http://127.0.0.1:{port}", str(out / "screens")],
            cwd=REPO_ROOT / "frontend", capture_output=True, text=True,
        )
        (workdir / "screens.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        if result.returncode != 0:
            sys.stderr.write(result.stdout[-4000:] + result.stderr[-4000:])
            raise SystemExit("Échec des captures d'écran.")
    finally:
        server.terminate()
        try:
            server.wait(timeout=30)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()


def record(out: Path, screens: bool, port: int, keep: bool) -> None:
    out = out.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    workdir = Path(tempfile.mkdtemp(prefix="iso_reference_"))
    try:
        config_path = _prepare_workdir(workdir)
        env = dict(os.environ, KLEPSYDRIX_CONFIG=str(config_path))
        # Processus séparé : la configuration (dossier des bases) est lue à l'import, et chaque
        # enregistrement doit partir d'un interpréteur neuf, comme un vrai démarrage du serveur.
        result = subprocess.run(
            [sys.executable, "-m", "backend.tools.iso_reference", "_record_in_process", str(workdir), str(out)],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True,
        )
        (out.parent / f"{out.name}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        if result.returncode != 0:
            sys.stderr.write(result.stdout[-4000:] + result.stderr[-6000:])
            raise SystemExit("Échec de l'enregistrement.")
        if screens:
            _record_screens(workdir, out, port)
    finally:
        if keep:
            print(f"Dossier de travail conservé : {workdir}")
        else:
            shutil.rmtree(workdir, ignore_errors=True)
    print(f"Enregistrement terminé : {out}")


# --------------------------------------------------------------------------------------------
# Comparaison
# --------------------------------------------------------------------------------------------

def _accepted_rules() -> list[dict]:
    """Écarts acceptés (plan_modularite.md § 7.1), appliqués aux deux côtés avant comparaison."""
    path = Path(__file__).with_name("iso_accepted.json")
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("rules", [])


def _apply_rules(relative: str, content: str, rules: list[dict]) -> str:
    for rule in rules:
        if "file" not in rule or not re.fullmatch(rule["file"], relative):
            continue
        if "drop_json_keys" in rule:
            data = json.loads(content)
            data = _drop_keys(data, rule["drop_json_keys"])
            content = json.dumps(data, ensure_ascii=False, indent=1)
        if "drop_json_items" in rule:
            # Éléments de liste ajoutés (un champ dans un formulaire décrit) : retirés partout où
            # ils apparaissent, désignés par une clé et sa valeur ({"key": "document_language"}).
            data = json.loads(content)
            for item in rule["drop_json_items"]:
                data = _drop_items(data, item)
            content = json.dumps(data, ensure_ascii=False, indent=1)
        for pattern, replacement in rule.get("renames", {}).items():
            content = re.sub(pattern, replacement, content)
        if "regex" in rule:
            content = re.sub(rule["regex"], rule.get("replace", ""), content)
        if rule.get("console_messages") and relative.endswith(".json"):
            # Console du navigateur : seuls comptent les messages distincts (première ligne, noms de
            # fichiers compilés sans leur empreinte) — leur nombre dépend du nombre de rendus, et
            # les traces de pile des noms de fichiers produits par la compilation.
            data = json.loads(content)
            data = {
                page: sorted({re.sub(r"-[A-Za-z0-9_-]{8}\.js", ".js", message.splitlines()[0] if message else "") for message in messages})
                for page, messages in data.items()
            }
            content = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
        resort = rule.get("resort")
        if resort and relative.endswith(".json"):
            data = json.loads(content)
            if resort == "recursive":
                content = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
            else:
                for path in resort:
                    data = _resort_path(data, path.split(".") if path else [])
                content = json.dumps(data, ensure_ascii=False, indent=1)
        if rule.get("resort_lists") and relative.endswith(".json"):
            data = json.loads(content)
            for path in rule["resort_lists"]:
                data = _resort_lists(data, path.split("."))
            content = json.dumps(data, ensure_ascii=False, indent=1)
        if rule.get("resort_items") and relative.endswith(".json"):
            data = json.loads(content)
            node = data
            parts = rule["resort_items"].split(".")
            for part in parts[:-1]:
                node = node[part]
            node[parts[-1]] = sorted(node[parts[-1]], key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=False))
            content = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
        if rule.get("resort_rows") and relative.endswith(".json"):
            data = json.loads(content)
            data = {
                key: sorted(rows, key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=False)) if isinstance(rows, list) else rows
                for key, rows in data.items()
            }
            content = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    return content


def _resort_path(node, parts):
    """Trie les clés du dictionnaire désigné (`*` : chacun des dictionnaires à ce niveau)."""
    if not parts:
        return {k: node[k] for k in sorted(node)} if isinstance(node, dict) else node
    head, rest = parts[0], parts[1:]
    if not isinstance(node, dict):
        return node
    if head == "*":
        return {k: _resort_path(v, rest) for k, v in node.items()}
    if head in node:
        node = dict(node)
        node[head] = _resort_path(node[head], rest)
    return node


def _resort_lists(node, parts):
    if not parts:
        return sorted(node, key=lambda v: json.dumps(v, sort_keys=True, ensure_ascii=False)) if isinstance(node, list) else node
    head, rest = parts[0], parts[1:]
    if not isinstance(node, dict):
        return node
    if head == "*":
        return {k: _resort_lists(v, rest) for k, v in node.items()}
    if head in node:
        node = dict(node)
        node[head] = _resort_lists(node[head], rest)
    return node


def _file_renames() -> dict:
    path = Path(__file__).with_name("iso_accepted.json")
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("file_renames", {})


def _drop_keys(data, paths: list[str]):
    """Retire des clés désignées par un chemin pointé, où `*` vaut « toute clé » (dicts)."""
    for path in paths:
        data = _drop_path(data, path.split("."))
    return data


def _drop_items(node, match: dict):
    """Retire, de toutes les listes, les objets dont les clés de `match` ont ces valeurs."""
    if isinstance(node, list):
        return [
            _drop_items(item, match) for item in node
            if not (isinstance(item, dict) and all(item.get(k) == v for k, v in match.items()))
        ]
    if isinstance(node, dict):
        return {k: _drop_items(v, match) for k, v in node.items()}
    return node


def _drop_path(node, parts):
    if not parts:
        return node
    head, rest = parts[0], parts[1:]
    if isinstance(node, list):
        return [_drop_path(item, parts) for item in node]
    if not isinstance(node, dict):
        return node
    if not rest:
        if head == "*":
            return {}
        return {k: v for k, v in node.items() if k != head}
    if head == "*":
        return {k: _drop_path(v, rest) for k, v in node.items()}
    if head in node:
        node = dict(node)
        node[head] = _drop_path(node[head], rest)
    return node


def _compare_images(a: Path, b: Path) -> str | None:
    from PIL import Image, ImageChops

    # En RGB, pas en RGBA : sur une image RGBA, getbbox() ne regarde que la transparence (Pillow ≥ 10,
    # `alpha_only=True` par défaut) — la différence de deux captures opaques y est toujours vide, et
    # aucune différence de pixels n'était signalée.
    image_a = Image.open(a).convert("RGB")
    image_b = Image.open(b).convert("RGB")
    if image_a.size != image_b.size:
        return f"taille {image_a.size} ≠ {image_b.size}"
    box = ImageChops.difference(image_a, image_b).getbbox()
    return None if box is None else f"pixels différents dans la zone {box}"


def compare(reference: Path, new: Path, max_lines: int) -> int:
    rules = _accepted_rules()
    renames = _file_renames()
    ref_files = {p.relative_to(reference).as_posix() for p in reference.rglob("*") if p.is_file()}
    # Fichiers renommés par un écart accepté : comparés sous leur nom de référence.
    new_paths = {renames.get(p.relative_to(new).as_posix(), p.relative_to(new).as_posix()): p for p in new.rglob("*") if p.is_file()}
    new_files = set(new_paths)
    problems = 0
    for missing in sorted(ref_files - new_files):
        print(f"✗ absent du nouvel enregistrement : {missing}")
        problems += 1
    for extra in sorted(new_files - ref_files):
        print(f"✗ en trop dans le nouvel enregistrement : {extra}")
        problems += 1
    for relative in sorted(ref_files & new_files):
        if relative.endswith(".png"):
            difference = _compare_images(reference / relative, new_paths[relative])
            if difference:
                print(f"✗ {relative} : {difference}")
                problems += 1
            continue
        a = _apply_rules(relative, (reference / relative).read_text(encoding="utf-8"), rules)
        b = _apply_rules(relative, new_paths[relative].read_text(encoding="utf-8"), rules)
        if a == b:
            continue
        problems += 1
        diff = list(difflib.unified_diff(a.splitlines(), b.splitlines(), f"référence/{relative}", f"nouveau/{relative}", lineterm="", n=2))
        print(f"✗ {relative} : {sum(1 for l in diff if l[:1] in '+-') - 2} ligne(s) différente(s)")
        for line in diff[:max_lines]:
            print("   " + line[:300])
        if len(diff) > max_lines:
            print(f"   … {len(diff) - max_lines} ligne(s) de plus")
    if problems:
        print(f"\n{problems} fichier(s) différent(s) de la référence.")
        return 1
    print(f"Identique à la référence ({len(ref_files)} fichiers comparés).")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_record = sub.add_parser("record", help="Enregistrer l'état actuel de l'application")
    p_record.add_argument("out", type=Path)
    p_record.add_argument("--screens", action="store_true", help="Ajouter les captures d'écran (Playwright)")
    p_record.add_argument("--port", type=int, default=8031)
    p_record.add_argument("--keep", action="store_true", help="Conserver le dossier de travail")
    p_compare = sub.add_parser("compare", help="Comparer deux enregistrements")
    p_compare.add_argument("reference", type=Path)
    p_compare.add_argument("new", type=Path)
    p_compare.add_argument("--max-lines", type=int, default=40)
    p_internal = sub.add_parser("_record_in_process")
    p_internal.add_argument("workdir", type=Path)
    p_internal.add_argument("out", type=Path)
    args = parser.parse_args(argv)

    if args.command == "record":
        record(args.out, args.screens, args.port, args.keep)
        return 0
    if args.command == "compare":
        return compare(args.reference, args.new, args.max_lines)
    _record_in_process(args.workdir, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
