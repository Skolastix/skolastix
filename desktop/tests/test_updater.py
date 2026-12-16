import hashlib
import json
import zipfile

import pytest

from klepsydrix_desktop import updater

SHA = "a" * 64


def _manifest(**overrides):
    base = {"version": "0.2.0", "url": "https://example.org/Klepsydrix-0.2.0-win-x64.zip", "sha256": SHA}
    base.update(overrides)
    return base


# --- évaluation du manifeste ------------------------------------------------------------------

def test_newer_version_is_proposed():
    info = updater.evaluate_manifest(_manifest(), "0.1.0", "https://example.org/latest.json")
    assert info.version == "0.2.0" and not info.requires_manual_install


@pytest.mark.parametrize("current", ["0.2.0", "0.3.0"])
def test_same_or_older_version_is_ignored(current):
    assert updater.evaluate_manifest(_manifest(), current, "https://example.org/latest.json") is None


def test_min_version_requires_manual_install():
    info = updater.evaluate_manifest(_manifest(min_version="0.1.5"), "0.1.0", "https://example.org/latest.json")
    assert info.requires_manual_install


@pytest.mark.parametrize("bad", [
    {"sha256": "not-a-hash"},
    {"sha256": "A" * 63},
    {"url": "http://example.org/Klepsydrix-0.2.0-win-x64.zip"},  # pas HTTPS
    {"url": "https://example.org/Klepsydrix-0.2.0.exe"},          # pas une archive
    {"version": "0.2"},
])
def test_invalid_manifests_are_rejected(bad):
    with pytest.raises(updater.UpdateError):
        updater.evaluate_manifest(_manifest(**bad), "0.1.0", "https://example.org/latest.json")


def test_missing_field_is_rejected():
    manifest = _manifest()
    del manifest["sha256"]
    with pytest.raises(updater.UpdateError):
        updater.evaluate_manifest(manifest, "0.1.0", "https://example.org/latest.json")


def test_local_archive_only_allowed_from_a_local_test_feed():
    local_archive = _manifest(url="file:///tmp/Klepsydrix-0.2.0-win-x64.zip")
    assert updater.evaluate_manifest(local_archive, "0.1.0", "file:///tmp/latest.json")
    with pytest.raises(updater.UpdateError):
        updater.evaluate_manifest(local_archive, "0.1.0", "https://example.org/latest.json")


def test_unreachable_feed_is_an_update_error_not_a_crash(tmp_path):
    with pytest.raises(updater.UpdateError):
        updater.fetch_manifest((tmp_path / "absent.json").as_uri())
    with pytest.raises(updater.UpdateError):
        updater.fetch_manifest("http://127.0.0.1:9/latest.json")  # port fermé


# --- archive ----------------------------------------------------------------------------------

def _build_archive(path, version="0.2.0", root=None, build_version=None, with_python=True, extra=None):
    root = root or f"app-{version}"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{root}/build-info.json", json.dumps({"version": build_version or version}))
        if with_python:
            archive.writestr(f"{root}/python/bin/python3", "#!/bin/sh\n")
            archive.writestr(f"{root}/python/pythonw.exe", "MZ")
        archive.writestr(f"{root}/app/klepsydrix_desktop/__init__.py", "")
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return path


def _info_for(path, version="0.2.0", size=True):
    data = path.read_bytes()
    return updater.UpdateInfo(
        version=version, url=path.as_uri(), sha256=hashlib.sha256(data).hexdigest(),
        size=len(data) if size else None, min_version=None, requires_manual_install=False,
    )


def test_download_verifies_hash(tmp_path):
    archive = _build_archive(tmp_path / "feed.zip")
    downloaded = updater.download(_info_for(archive), tmp_path / "update")
    assert downloaded.read_bytes() == archive.read_bytes()


def test_download_with_bad_hash_leaves_nothing(tmp_path):
    archive = _build_archive(tmp_path / "feed.zip")
    good = _info_for(archive, size=False)
    bad = updater.UpdateInfo(**{**good.__dict__, "sha256": "0" * 64})
    with pytest.raises(updater.UpdateIntegrityError):
        updater.download(bad, tmp_path / "update")
    assert list((tmp_path / "update").iterdir()) == []


def test_download_with_wrong_size_is_refused(tmp_path):
    archive = _build_archive(tmp_path / "feed.zip")
    info = _info_for(archive)
    with pytest.raises(updater.UpdateIntegrityError):
        updater.download(updater.UpdateInfo(**{**info.__dict__, "size": info.size - 1}), tmp_path / "update")


def test_stage_extracts_a_new_version_directory(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    # Fichiers de la distribution portable à la racine de l'archive : tolérés, jamais extraits.
    archive = _build_archive(tmp_path / "a.zip", extra={"Klepsydrix.cmd": "@echo off", "LISEZMOI.txt": "x"})
    assert updater.stage(archive, install, "0.2.0") == "app-0.2.0"
    assert (install / "app-0.2.0" / "build-info.json").exists()
    assert sorted(p.name for p in install.iterdir()) == ["app-0.2.0"]


@pytest.mark.parametrize("kwargs,expected_error", [
    ({"extra": {"app-0.2.0/../evil.txt": "x"}}, "hors de"),
    ({"extra": {"other/file.txt": "x"}}, "hors de"),
    ({"build_version": "0.3.0"}, "contient la version"),
    ({"with_python": False}, "interpréteur"),
])
def test_stage_refuses_bad_archives_and_leaves_nothing(tmp_path, kwargs, expected_error):
    install = tmp_path / "install"
    install.mkdir()
    archive = _build_archive(tmp_path / "a.zip", **kwargs)
    with pytest.raises(updater.UpdateIntegrityError, match=expected_error):
        updater.stage(archive, install, "0.2.0")
    assert list(install.iterdir()) == []
    assert not (tmp_path / "evil.txt").exists()


def test_stage_refuses_symlinks(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    archive = _build_archive(tmp_path / "a.zip")
    with zipfile.ZipFile(archive, "a") as z:
        link = zipfile.ZipInfo("app-0.2.0/python/link")
        link.external_attr = (0o120777 << 16)
        z.writestr(link, "/etc/passwd")
    with pytest.raises(updater.UpdateIntegrityError, match="lien symbolique"):
        updater.stage(archive, install, "0.2.0")


def test_stage_refuses_unsigned_when_signature_required(tmp_path):
    # Hors Windows, verify_authenticode est toujours False : une installation signée n'accepte
    # donc jamais une archive dont elle ne peut pas vérifier les exécutables.
    install = tmp_path / "install"
    install.mkdir()
    archive = _build_archive(tmp_path / "a.zip")
    with pytest.raises(updater.UpdateIntegrityError, match="Signature"):
        updater.stage(archive, install, "0.2.0", require_signature=True)
    assert list(install.iterdir()) == []
