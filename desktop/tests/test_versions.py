import json
import os

import pytest

from klepsydrix_desktop import versions


def _make_version(root, version):
    directory = root / f"app-{version}"
    directory.mkdir()
    (directory / "build-info.json").write_text(json.dumps({"version": version}))
    return directory


def test_parse_version_is_strict():
    assert versions.parse_version("0.10.2") == (0, 10, 2)
    assert versions.parse_version("0.10.2") > versions.parse_version("0.9.9")
    for bad in ("1.2", "1.2.3-beta", "v1.2.3", "1.2.3.4", ""):
        with pytest.raises(ValueError):
            versions.parse_version(bad)


def test_activate_writes_pointer_previous_and_link(tmp_path):
    _make_version(tmp_path, "0.1.0")
    _make_version(tmp_path, "0.2.0")

    versions.activate(tmp_path, "app-0.1.0")
    assert versions.current_name(tmp_path) == "app-0.1.0"
    assert versions.previous_name(tmp_path) is None
    assert versions.link_target(tmp_path) == "app-0.1.0"

    versions.activate(tmp_path, "app-0.2.0")
    assert versions.current_name(tmp_path) == "app-0.2.0"
    assert versions.previous_name(tmp_path) == "app-0.1.0"
    assert versions.link_target(tmp_path) == "app-0.2.0"
    # La jonction/le lien désigne bien le contenu de la version active.
    assert json.loads((tmp_path / "current" / "build-info.json").read_text())["version"] == "0.2.0"


def test_activate_refuses_incomplete_version(tmp_path):
    (tmp_path / "app-0.3.0").mkdir()  # pas de build-info.json
    with pytest.raises(RuntimeError):
        versions.activate(tmp_path, "app-0.3.0")
    assert versions.current_name(tmp_path) is None


def test_ensure_link_repairs_a_stale_link(tmp_path):
    _make_version(tmp_path, "0.1.0")
    _make_version(tmp_path, "0.2.0")
    versions.activate(tmp_path, "app-0.1.0")
    # current.txt modifié à la main (ou par Klepsydrix.cmd) : le lien est réaligné.
    (tmp_path / "current.txt").write_text("app-0.2.0\n")
    assert versions.ensure_link(tmp_path)
    assert versions.link_target(tmp_path) == "app-0.2.0"


def test_ensure_link_never_deletes_a_real_directory(tmp_path):
    _make_version(tmp_path, "0.1.0")
    (tmp_path / "current.txt").write_text("app-0.1.0\n")
    real = tmp_path / "current"
    real.mkdir()
    (real / "precious.txt").write_text("x")
    assert versions.ensure_link(tmp_path) is False
    assert (real / "precious.txt").exists()


def test_prune_keeps_current_and_previous_and_cleans_partials(tmp_path):
    for v in ("0.1.0", "0.2.0", "0.3.0"):
        _make_version(tmp_path, v)
    (tmp_path / "app-0.4.0.partial-deadbeef").mkdir()
    versions.activate(tmp_path, "app-0.2.0")
    versions.activate(tmp_path, "app-0.3.0")

    removed = versions.prune(tmp_path, running="app-0.3.0")

    assert sorted(removed) == ["app-0.1.0", "app-0.4.0.partial-deadbeef"]
    assert versions.installed_versions(tmp_path) == ["app-0.2.0", "app-0.3.0"]
    assert os.path.lexists(tmp_path / "current")


def test_prune_never_removes_the_running_version_even_without_pointer(tmp_path):
    # Régression réelle : archive portable lancée sans Klepsydrix.cmd (aucun current.txt) — le
    # nettoyage voulait supprimer la version en cours d'exécution.
    _make_version(tmp_path, "0.1.0")
    _make_version(tmp_path, "0.2.0")
    assert versions.prune(tmp_path, running="app-0.2.0") == ["app-0.1.0"]
    assert (tmp_path / "app-0.2.0").is_dir()


def test_ensure_pointer_aligns_a_missing_or_dangling_pointer_on_the_running_version(tmp_path):
    _make_version(tmp_path, "0.1.0")
    versions.ensure_pointer(tmp_path, "app-0.1.0")
    assert versions.current_name(tmp_path) == "app-0.1.0"
    (tmp_path / "current.txt").write_text("app-9.9.9\n")  # dossier inexistant
    versions.ensure_pointer(tmp_path, "app-0.1.0")
    assert versions.current_name(tmp_path) == "app-0.1.0"
    # Pointeur valide vers une AUTRE version (bascule en attente de relance) : laissé tel quel.
    _make_version(tmp_path, "0.2.0")
    (tmp_path / "current.txt").write_text("app-0.2.0\n")
    versions.ensure_pointer(tmp_path, "app-0.1.0")
    assert versions.current_name(tmp_path) == "app-0.2.0"
