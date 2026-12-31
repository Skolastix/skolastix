"""
Rejoue le jeu de questions de référence de l'assistant dans un vrai navigateur et écrit un rapport
(lots 7 et 8 de specs/archive/reflexion_integration_llm.md).

L'assistant tourne dans le navigateur (les outils s'exécutent dans l'interface, avec les droits de
l'utilisateur) : le seul moyen fidèle de l'évaluer est de lui poser les questions dans l'interface. Le
script se connecte avec un compte local, ouvre le panneau, pose chaque question dans une conversation
neuve, relève les outils réellement appelés (réponses de /api/llm/chat) et la réponse affichée.

Ce qui est vérifié automatiquement : l'appel d'au moins un outil attendu, l'absence d'outil interdit,
l'absence d'erreur. La qualité de la réponse se juge à la lecture du rapport (colonne « attendu »).

    SKOLASTIX_REF_PASSWORD=… python -m backend.tools.llm_reference \\
        --url http://localhost:3000 --database timetable --identifier demo@skolastix.app \\
        --out logs/llm_reference/rapport.md

Le mot de passe se lit dans l'environnement (jamais en argument, qui resterait dans l'historique du
shell). La base doit avoir l'assistant configuré (Paramètres › Réglages, rubrique Assistant IA).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

QUESTIONS = Path(__file__).resolve().parents[1] / "app" / "modules" / "llm_base" / "reference" / "questions.yaml"
ANSWER_TIMEOUT_SECONDS = 180


def login(page, url: str, database: str, identifier: str, password: str) -> None:
    page.goto(f"{url}/login")
    page.get_by_text("Compte local").click()
    page.get_by_placeholder("ex: timetable").fill(database)
    page.locator("input[type=text]").nth(1).fill(identifier)
    page.locator("input[type=password]").fill(password)
    page.keyboard.press("Enter")
    page.wait_for_url(lambda current: "/login" not in current, timeout=30_000)


def open_panel(page) -> None:
    if not page.locator(".assistant-panel").count():
        page.locator(".assistant-toggle").click()
    page.locator(".assistant-panel").wait_for()


def ask(page, question: str, tool_calls: list) -> dict:
    clear = page.get_by_label("Effacer la conversation")
    if clear.count():
        clear.click()
    tool_calls.clear()
    textarea = page.locator(".assistant-input textarea")
    textarea.fill(question)
    textarea.press("Enter")
    started = time.monotonic()
    page.wait_for_timeout(300)
    while page.locator(".assistant-busy").count() and time.monotonic() - started < ANSWER_TIMEOUT_SECONDS:
        page.wait_for_timeout(250)
    # Bulles du dernier tour, dans l'ordre du document, où qu'elles soient imbriquées (une réponse est
    # enveloppée avec ses actions dans .assistant-turn) : à partir de la dernière question posée.
    entries = page.locator(".assistant-body .assistant-msg-user, .assistant-body .assistant-msg-ai, "
                           ".assistant-body .assistant-trace, .assistant-body .assistant-error")
    texts = [(entries.nth(i).get_attribute("class") or "", entries.nth(i).inner_text()) for i in range(entries.count())]
    last_question = max((i for i, (cls, _text) in enumerate(texts) if "assistant-msg-user" in cls), default=0)
    texts = texts[last_question:]
    return {
        "seconds": round(time.monotonic() - started, 1),
        "tools": list(tool_calls),
        "traces": [text for cls, text in texts if "assistant-trace" in cls],
        "errors": [text for cls, text in texts if "assistant-error" in cls],
        "answer": next((text for cls, text in reversed(texts) if "assistant-msg-ai" in cls), ""),
        "timed_out": time.monotonic() - started >= ANSWER_TIMEOUT_SECONDS,
    }


def verdict(question: dict, result: dict) -> list[str]:
    problems = []
    expected = question.get("expected_tools") or []
    if expected and not set(expected) & set(result["tools"]):
        problems.append(f"aucun des outils attendus ({', '.join(expected)})")
    forbidden = set(question.get("forbidden_tools") or []) & set(result["tools"])
    if forbidden:
        problems.append(f"outils interdits appelés ({', '.join(sorted(forbidden))})")
    if result["errors"]:
        problems.append("erreur affichée")
    if result["timed_out"]:
        problems.append("pas de réponse à temps")
    if not result["answer"] and not result["errors"]:
        problems.append("réponse vide")
    return problems


def write_report(path: Path, rows: list, meta: dict) -> None:
    passed = sum(1 for _q, _r, problems in rows if not problems)
    lines = [
        "# Jeu de questions de référence de l'assistant",
        "",
        f"- Date : {meta['date']}",
        f"- Interface : {meta['url']} — base {meta['database']}",
        f"- Vérification automatique (outils, erreurs) : **{passed}/{len(rows)}** sans problème",
        "",
        "La qualité de chaque réponse se juge en la comparant à la ligne « Attendu ».",
        "",
    ]
    for question, result, problems in rows:
        status = "OK" if not problems else "À VOIR : " + " ; ".join(problems)
        lines += [
            f"## {question['id']} — {question['category']} — {status}",
            "",
            f"**Question** : {question['question']}",
            "",
            f"**Attendu** : {question['expected']}",
            "",
            f"**Outils appelés** : {', '.join(result['tools']) or 'aucun'} ({result['seconds']} s)",
            "",
        ]
        if question.get("skill"):
            lines += [f"**Skill candidat** : `{question['skill']}`", ""]
        if result["errors"]:
            lines += ["**Erreur** : " + " / ".join(result["errors"]), ""]
        lines += ["**Réponse** :", "", "> " + result["answer"].replace("\n", "\n> "), ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:3000")
    parser.add_argument("--database", required=True)
    parser.add_argument("--identifier", required=True)
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--only", nargs="*", help="Identifiants des questions à poser (toutes par défaut)")
    parser.add_argument("--out", type=Path, default=Path("logs/llm_reference/rapport.md"))
    parser.add_argument("--show", action="store_true", help="Afficher le navigateur")
    parser.add_argument("--chromium", help="Chromium déjà installé (ex. /snap/bin/chromium), à défaut de celui de Playwright")
    args = parser.parse_args(argv)

    password = os.environ.get("SKOLASTIX_REF_PASSWORD")
    if not password:
        print("Mot de passe attendu dans SKOLASTIX_REF_PASSWORD.", file=sys.stderr)
        return 2
    questions = yaml.safe_load(args.questions.read_text(encoding="utf-8"))
    if args.only:
        questions = [q for q in questions if q["id"] in set(args.only)]

    from playwright.sync_api import sync_playwright

    rows = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.show, executable_path=args.chromium or None)
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        tool_calls: list = []

        def on_response(response):
            if response.url.endswith("/api/llm/chat") and response.ok:
                try:
                    message = response.json().get("message") or {}
                    tool_calls.extend(call["function"]["name"] for call in message.get("tool_calls") or [])
                except Exception:  # noqa: BLE001 — réponse illisible : rien à relever
                    pass

        page.on("response", on_response)
        login(page, args.url.rstrip("/"), args.database, args.identifier, password)
        open_panel(page)
        for question in questions:
            result = ask(page, question["question"], tool_calls)
            problems = verdict(question, result)
            rows.append((question, result, problems))
            print(f"{question['id']} : {'OK' if not problems else '; '.join(problems)} — outils : {', '.join(result['tools']) or 'aucun'}")
        browser.close()

    write_report(args.out, rows, {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), "url": args.url, "database": args.database})
    print(f"Rapport : {args.out}")
    return 0 if all(not problems for _q, _r, problems in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
