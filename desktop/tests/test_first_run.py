"""
Premier lancement, en sous-process : `backend.app.core.config.settings` est figé au premier import,
il faut donc un interpréteur neuf dont l'environnement pointe vers un dossier de données vierge —
exactement la situation d'un poste qui vient d'installer Skolastix.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

DESKTOP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_DIR.parent

SCRIPT = r"""
import json, os, sys
from pathlib import Path
from skolastix_desktop import paths, instance_config, first_run

layout = paths.detect_layout(app_dir=Path(sys.argv[1]), data_root=Path(sys.argv[2]))
layout.ensure_data_dirs()
instance_config.ensure_instance_yaml(layout)
os.environ.update(instance_config.environment(layout, 47399))
instance_config.assert_supported_configuration()
result = {"exists_before": first_run.default_database_exists()}

try:
    first_run.initialize_empty(first_run.AdminAccount("Ada", "Lovelace", "ada@example.org", "faible"))
except first_run.FirstRunError as exc:
    result["weak_refused"] = str(exc)
result["exists_after_refusal"] = first_run.default_database_exists()

first_run.initialize_empty(first_run.AdminAccount("Ada", "Lovelace", "Ada@Example.org", "Solide-2026"))
result["exists_after"] = first_run.default_database_exists()

from backend.app.core.database import SessionLocal
from backend.app.core.models.user import UserIdentityProvider
from sqlalchemy import text
db = SessionLocal()
identity = UserIdentityProvider.verify_local_password(db, "ada@example.org", "Solide-2026")
result["login_ok"] = identity is not None
result["is_admin"] = bool(db.execute(text(
    "SELECT 1 FROM res_group_users gu JOIN res_groups g ON g.id = gu.group_id "
    "JOIN user_identity_providers p ON p.user_id = gu.user_id "
    "WHERE g.name = 'Admin' AND p.external_subject = 'ada@example.org'")).scalar())
db.close()
print(json.dumps(result))
"""


def test_first_run_creates_database_with_a_working_admin_account(tmp_path):
    data_root = tmp_path / "data-root"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SKOLASTIX", "KLEPSYDRIX", "SERVER__", "SOLVER_", "TIMETABLE_SOLVER__"))}
    env["PYTHONPATH"] = os.pathsep.join([str(DESKTOP_DIR), str(REPO_ROOT)])
    completed = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(REPO_ROOT), str(data_root)],
        env=env, capture_output=True, text=True, timeout=300,
    )
    assert completed.returncode == 0, completed.stderr[-3000:]
    result = json.loads(completed.stdout.strip().splitlines()[-1])

    assert result["exists_before"] is False
    assert "caractères" in result["weak_refused"]
    assert result["exists_after_refusal"] is False  # refus AVANT toute écriture
    assert result["exists_after"] is True
    assert result["login_ok"] and result["is_admin"]
    # Toutes les écritures dans le dossier de données — rien ailleurs.
    assert (data_root / "data" / "timetable.db").exists()
    assert (data_root / "instance.yaml").exists()
