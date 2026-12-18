import json
import socket

import yaml

from klepsydrix_desktop import autostart, instance_config, paths
from klepsydrix_desktop.settings_store import DEFAULT_PORT, DesktopSettings
from klepsydrix_desktop.single_instance import InstanceLock, port_is_free


def _layout(tmp_path):
    app_dir = tmp_path / "app-0.1.0"
    app_dir.mkdir()
    (app_dir / "build-info.json").write_text(json.dumps({"version": "0.1.0"}))
    return paths.detect_layout(app_dir=app_dir, data_root=tmp_path / "data-root")


def test_layout_separates_code_and_data(tmp_path):
    layout = _layout(tmp_path)
    assert layout.packaged and layout.install_root == tmp_path
    assert layout.version == "0.1.0"
    for data_path in (layout.data_dir, layout.logs_dir, layout.instance_yaml, layout.desktop_json):
        assert layout.app_dir not in data_path.parents


def test_dev_checkout_is_not_packaged(tmp_path):
    layout = paths.detect_layout(app_dir=tmp_path, data_root=tmp_path / "d")
    assert not layout.packaged and layout.install_root is None


def test_instance_yaml_generated_once_with_random_secret(tmp_path):
    layout = _layout(tmp_path)
    assert instance_config.ensure_instance_yaml(layout) is True
    config = yaml.safe_load(layout.instance_yaml.read_text(encoding="utf-8"))
    assert config["database"] == {"backend": "sqlite", "directory": str(layout.data_dir)}
    assert config["logging"]["directory"] == str(layout.logs_dir)
    assert config["timetable_solver"]["engine"] == "solverforge"
    assert len(config["secret_key"]) >= 40

    # Jamais réécrit : les modifications de l'utilisateur survivent aux redémarrages/mises à jour.
    layout.instance_yaml.write_text("# modifié\n" + layout.instance_yaml.read_text(encoding="utf-8"), encoding="utf-8")
    assert instance_config.ensure_instance_yaml(layout) is False
    assert layout.instance_yaml.read_text(encoding="utf-8").startswith("# modifié")


def test_instance_yaml_escapes_windows_paths(tmp_path):
    layout = _layout(tmp_path)
    tricky = paths.Layout(app_dir=layout.app_dir, install_root=layout.install_root,
                          data_root=tmp_path / r"C:\Users\Élève\AppData\Local\Klepsydrix", build_info={})
    instance_config.ensure_instance_yaml(tricky)
    config = yaml.safe_load(tricky.instance_yaml.read_text(encoding="utf-8"))
    assert config["database"]["directory"] == str(tricky.data_dir)


def test_environment_points_server_to_loopback_and_solverforge(tmp_path):
    env = instance_config.environment(_layout(tmp_path), 47390)
    assert env["SERVER__PUBLIC_BASE_URL"] == "http://127.0.0.1:47390"
    assert env["TIMETABLE_SOLVER__ENGINE"] == "solverforge"
    assert env["KLEPSYDRIX_CONFIG"].endswith("instance.yaml")


def test_printing_defaults_to_one_process_unless_configured(tmp_path):
    """Un processus d'impression sur un poste (architecture.md §22.J) : imposé par
    l'environnement aux installations antérieures, jamais contre un réglage explicite."""
    layout = _layout(tmp_path)
    instance_config.ensure_instance_yaml(layout)
    config = yaml.safe_load(layout.instance_yaml.read_text(encoding="utf-8"))
    assert config["printing"] == {"workers": 1}
    # Section présente (nouvelle installation, ou choix de l'utilisateur) : rien d'imposé.
    assert "PRINTING__WORKERS" not in instance_config.environment(layout, 47390)

    # Installation antérieure, sans la section : un seul processus quand même.
    text = layout.instance_yaml.read_text(encoding="utf-8")
    start = text.index("# Impression PDF")
    end = text.index("  workers: 1\n") + len("  workers: 1\n")
    layout.instance_yaml.write_text(text[:start] + text[end:], encoding="utf-8")
    assert "printing" not in yaml.safe_load(layout.instance_yaml.read_text(encoding="utf-8"))
    assert instance_config.environment(layout, 47390)["PRINTING__WORKERS"] == "1"


def test_settings_defaults_and_roundtrip(tmp_path):
    path = tmp_path / "desktop.json"
    settings = DesktopSettings.load(path)
    assert settings.port == DEFAULT_PORT and settings.update.check_on_startup
    settings.update.skipped_version = "0.2.0"
    settings.port = 50000
    settings.save(path)
    again = DesktopSettings.load(path)
    assert again.port == 50000 and again.update.skipped_version == "0.2.0"
    # Aucune trace du démarrage automatique ici : sa seule source de vérité est HKCU\...\Run.
    assert "autostart" not in path.read_text()


def test_corrupted_settings_fall_back_to_defaults(tmp_path):
    path = tmp_path / "desktop.json"
    path.write_text("{ pas du json")
    assert DesktopSettings.load(path).port == DEFAULT_PORT
    path.write_text(json.dumps({"port": 80}))
    assert DesktopSettings.load(path).port == DEFAULT_PORT


def test_autostart_is_disabled_by_default_and_never_enabled_by_repair(tmp_path):
    # Hors Windows : aucun registre, donc rien d'activé — et repair() ne fait jamais qu'aligner
    # une entrée DÉJÀ présente, il n'en crée aucune.
    assert autostart.is_enabled() is False
    autostart.repair(tmp_path)
    assert autostart.is_enabled() is False


def test_autostart_command_targets_the_stable_junction(tmp_path):
    from klepsydrix_desktop import versions
    layout = _layout(tmp_path)
    versions.activate(layout.install_root, "app-0.1.0")
    command = autostart.expected_command(layout.install_root)
    assert str(tmp_path / "current") in command and command.endswith("-m klepsydrix_desktop --background")


def test_instance_lock_is_exclusive_and_released(tmp_path):
    first, second = InstanceLock(tmp_path / "k.lock"), InstanceLock(tmp_path / "k.lock")
    assert first.try_acquire()
    assert not second.try_acquire()
    first.release()
    assert second.try_acquire()
    second.release()


def test_port_is_free_detects_a_listener():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        assert not port_is_free(port)
    assert port_is_free(port)
