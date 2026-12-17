"""
Lecture et écriture des fichiers `.po` (format gettext), sans dépendance : le format est simple, et
les fichiers restent ceux qu'ouvrent les outils courants (Poedit, Weblate).

Pris en charge : `msgid`/`msgstr` sur une ou plusieurs lignes, échappements (`\\"`, `\\\\`, `\\n`,
`\\t`), commentaires de traducteur (`# …`), références (`#: fichier`), drapeaux (`#, fuzzy`) et
entrées obsolètes (`#~`, ignorées). Pas de pluriels ni de contextes : le projet n'en a pas besoin.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}


@dataclass
class Entry:
    msgid: str
    msgstr: str = ""
    references: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)

    @property
    def fuzzy(self) -> bool:
        return "fuzzy" in self.flags


def _unquote(text: str) -> str:
    text = text.strip()
    if not (text.startswith('"') and text.endswith('"')):
        raise ValueError(f"Chaîne .po mal formée : {text}")
    body, result, index = text[1:-1], [], 0
    while index < len(body):
        char = body[index]
        if char == "\\" and index + 1 < len(body):
            result.append(_ESCAPES.get(body[index + 1], body[index + 1]))
            index += 2
        else:
            result.append(char)
            index += 1
    return "".join(result)


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def parse(text: str) -> tuple[dict, list[Entry]]:
    """(en-tête sous forme de dictionnaire, entrées hors en-tête)."""
    entries: list[Entry] = []
    current: dict = {}
    target = None

    def flush():
        nonlocal current, target
        if "msgid" in current:
            entries.append(Entry(
                current["msgid"], current.get("msgstr", ""), current.get("references", []),
                current.get("flags", []), current.get("comments", []),
            ))
        current, target = {}, None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        if line.startswith("#~"):
            continue
        if line.startswith("#:"):
            if "msgid" in current:
                flush()
            current.setdefault("references", []).extend(line[2:].split())
        elif line.startswith("#,"):
            if "msgid" in current:
                flush()
            current.setdefault("flags", []).extend(flag.strip() for flag in line[2:].split(","))
        elif line.startswith("#"):
            if "msgid" in current:
                flush()
            current.setdefault("comments", []).append(line[1:].strip())
        elif line.startswith("msgid "):
            if "msgid" in current:
                flush()
            current["msgid"], target = _unquote(line[6:]), "msgid"
        elif line.startswith("msgstr "):
            current["msgstr"], target = _unquote(line[7:]), "msgstr"
        elif line.startswith('"') and target:
            current[target] += _unquote(line)
    flush()
    header: dict = {}
    body = []
    for entry in entries:
        if entry.msgid == "" and not header:
            for header_line in entry.msgstr.splitlines():
                if ":" in header_line:
                    key, value = header_line.split(":", 1)
                    header[key.strip()] = value.strip()
        else:
            body.append(entry)
    return header, body


def read(path: Path) -> tuple[dict, list[Entry]]:
    return parse(Path(path).read_text(encoding="utf-8"))


def render(header: dict, entries: list[Entry]) -> str:
    lines = ['msgid ""', 'msgstr ""']
    lines += [_quote(f"{key}: {value}\n") for key, value in header.items()]
    for entry in entries:
        lines.append("")
        lines += [f"# {comment}" for comment in entry.comments]
        if entry.references:
            lines.append("#: " + " ".join(entry.references))
        if entry.flags:
            lines.append("#, " + ", ".join(entry.flags))
        lines.append("msgid " + _quote(entry.msgid))
        lines.append("msgstr " + _quote(entry.msgstr))
    return "\n".join(lines) + "\n"


def write(path: Path, header: dict, entries: list[Entry]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(render(header, entries), encoding="utf-8")
