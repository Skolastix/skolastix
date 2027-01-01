"""
Passage VirusTotal des fichiers de la distribution Windows (desktop/README.md, point 9) — appelé par
le workflow « Distribution Windows » (.github/workflows/windows-package.yml) sur un runner Linux.

    VIRUSTOTAL_API_KEY=… python3 desktop/windows/smoke/virustotal_scan.py desktop/dist/*.exe desktop/dist/*.zip

Pour chaque fichier : si VirusTotal connaît déjà son SHA-256, son dernier rapport suffit ; sinon le
fichier est envoyé (adresse d'envoi des gros fichiers, jusqu'à 650 Mo) et l'analyse attendue.
Le résultat (moteurs qui signalent le fichier, lien vers le rapport) va dans le résumé du job.

INFORMATIF, jamais bloquant : un faux positif d'un moteur isolé est courant pour un installateur
NSIS non signé, et la décision de publier reste humaine. Le code de sortie ne vaut 1 qu'en cas
d'erreur d'appel ; sans clé (secret VIRUSTOTAL_API_KEY absent), le script se contente d'un avis.

Attention : un fichier envoyé à VirusTotal est partagé avec la communauté de sécurité. C'est sans
conséquence ici (fichiers publiés de toute façon sur la Release publique), jamais pour un fichier
privé.
"""
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Optional, Tuple

API = "https://www.virustotal.com/api/v3"
# API publique : 4 requêtes par minute. Une requête toutes les 30 s par fichier reste en dessous.
POLL_SECONDS = 30
TIMEOUT_SECONDS = 40 * 60


def call(url: str, key: str, data: Optional[bytes] = None, content_type: Optional[str] = None) -> Tuple[int, dict]:
    headers = {"x-apikey": key, "accept": "application/json"}
    if content_type:
        headers["content-type"] = content_type
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def upload(path: Path, key: str) -> str:
    status, body = call(f"{API}/files/upload_url", key)
    if status != 200:
        raise RuntimeError(f"upload_url : HTTP {status} {body}")
    boundary = uuid.uuid4().hex
    payload = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    status, body = call(body["data"], key, data=payload, content_type=f"multipart/form-data; boundary={boundary}")
    if status != 200:
        raise RuntimeError(f"envoi : HTTP {status} {body}")
    return body["data"]["id"]


def wait_for_analysis(analysis_id: str, key: str) -> dict:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        status, body = call(f"{API}/analyses/{analysis_id}", key)
        if status == 200 and body["data"]["attributes"].get("status") == "completed":
            return body["data"]["attributes"]["stats"]
    raise RuntimeError(f"analyse {analysis_id} non terminée après {TIMEOUT_SECONDS // 60} min")


def scan(path: Path, key: str) -> Tuple[str, dict, list]:
    digest = sha256(path)
    status, body = call(f"{API}/files/{digest}", key)
    attributes = body.get("data", {}).get("attributes", {}) if status == 200 else {}
    if attributes.get("last_analysis_stats") and attributes.get("last_analysis_date"):
        print(f"{path.name} : déjà connu de VirusTotal, dernier rapport repris.", flush=True)
    else:
        print(f"{path.name} : envoi ({path.stat().st_size // (1024 * 1024)} Mo) puis analyse…", flush=True)
        wait_for_analysis(upload(path, key), key)
        status, body = call(f"{API}/files/{digest}", key)
        attributes = body.get("data", {}).get("attributes", {}) if status == 200 else {}
    stats = attributes.get("last_analysis_stats", {})
    flagged = sorted(
        f"{engine} ({result.get('result')})"
        for engine, result in (attributes.get("last_analysis_results") or {}).items()
        if result.get("category") in ("malicious", "suspicious")
    )
    return digest, stats, flagged


def main(argv: list) -> int:
    key = os.environ.get("VIRUSTOTAL_API_KEY", "").strip()
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    files = [Path(arg) for arg in argv]
    if not key:
        message = ("Passage VirusTotal non fait : secret VIRUSTOTAL_API_KEY absent (clé gratuite d'un compte "
                   "virustotal.com, voir desktop/README.md).")
        print(f"::notice::{message}")
        if summary_file:
            with open(summary_file, "a", encoding="utf-8") as fh:
                fh.write(f"## VirusTotal\n\n{message}\n")
        return 0

    lines = ["## VirusTotal", "", "| Fichier | Signalé par | Non détecté | Rapport |", "|---|---|---|---|"]
    error = False
    for path in files:
        try:
            digest, stats, flagged = scan(path, key)
        except Exception as exc:  # noqa: BLE001 — fichier en erreur (réseau, quota…) signalé, les autres analysés
            error = True
            print(f"::warning::VirusTotal, {path.name} : {exc}")
            lines.append(f"| {path.name} | erreur : {exc} | | |")
            continue
        count = stats.get("malicious", 0) + stats.get("suspicious", 0)
        if count:
            print(f"::warning::{path.name} signalé par {count} moteur(s) VirusTotal : {', '.join(flagged)}")
        cell = f"⚠️ {count} : {', '.join(flagged)}" if count else "✅ aucun moteur"
        lines.append(f"| {path.name} | {cell} | {stats.get('undetected', 0)} | "
                     f"[rapport](https://www.virustotal.com/gui/file/{digest}) |")
    lines += ["", "Informatif : un faux positif isolé est courant pour un installateur non signé. "
              "La décision de publier reste la vôtre.", ""]
    text = "\n".join(lines)
    print(text)
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
