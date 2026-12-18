"""
Moteur PDF de test pour test_pdf_pool.py : son « HTML » est une commande, ce qui permet de
provoquer dans un processus d'impression une attente, un plantage ou une inspection.

Importé DANS les processus d'impression (par `ENGINES`-like spec "module:classe") : doit rester
aussi léger que les vrais moteurs.
"""
import os
import sys
import time
from pathlib import Path

SPEC = "backend.tests.pdf_test_engines:ScriptedEngine"


class ScriptedEngine:
    name = "scripted"

    def convert(self, html: str, base_url: str) -> bytes:
        command, _, argument = html.partition(":")
        if command == "echo":
            return f"%PDF-{argument}|{os.getpid()}".encode()
        if command == "sleep":
            time.sleep(float(argument))
            return f"%PDF-slept|{os.getpid()}".encode()
        if command == "crash-always":
            os._exit(3)
        if command == "crash-once":
            # Le marqueur survit au processus : le deuxième essai, dans un processus neuf, réussit.
            marker = Path(argument)
            if not marker.exists():
                marker.write_text("crashed")
                os._exit(3)
            return b"%PDF-recovered"
        if command == "modules":
            return "\n".join(sorted(sys.modules)).encode()
        # Tout le reste, dont le document de préchauffage (worker.initialize) : un PDF factice.
        return b"%PDF-"
