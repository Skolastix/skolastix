"""
Ce que l'assistant sait sans lire la base (voir specs/archive/reflexion_integration_llm.md §6.H et §6.K) :

- **skills** : procédures métier livrées par les modules (`<module>/llm/skills/*.md`, en-tête `name` et
  `description`), servies seulement pour les modules chargés et actifs dans la base ;
- **documentation** : les guides utilisateurs (`user_doc/*.md`) et les dossiers `doc/` des modules
  actifs, découpés en passages par titre de section et classés par une recherche BM25 (mots-clés), en
  Python pur et en mémoire. Pas d'embeddings : le corpus est petit, et la même recherche vaut pour
  SQLite et PostgreSQL.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

REPO_ROOT = Path(__file__).resolve().parents[4]
USER_DOC_DIR = REPO_ROOT / "user_doc"
SKILL_NAME = re.compile(r"^[a-z0-9_]+$")


def _active_modules(inactive: frozenset) -> list:
    from backend.app.core.modules import loaded_modules
    return [manifest for manifest in loaded_modules() if manifest.name not in inactive]


# --------------------------------------------------------------------------------------------
# Skills
# --------------------------------------------------------------------------------------------

@dataclass
class Skill:
    name: str
    description: str
    module: str
    content: str


def _parse_skill(path: Path, module: str) -> Optional[Skill]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    if not match:
        return None
    header = dict(
        (key.strip(), value.strip())
        for key, value in (line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)
    )
    name = header.get("name", "")
    if not SKILL_NAME.match(name) or not header.get("description"):
        return None
    return Skill(name=name, description=header["description"], module=module, content=match.group(2).strip())


def list_skills(inactive: frozenset = frozenset()) -> list[Skill]:
    skills: dict[str, Skill] = {}
    for manifest in _active_modules(inactive):
        folder = manifest.path / "llm" / "skills"
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            skill = _parse_skill(path, manifest.name)
            if skill and skill.name not in skills:
                skills[skill.name] = skill
    return sorted(skills.values(), key=lambda skill: skill.name)


def get_skill(name: str, inactive: frozenset = frozenset()) -> Optional[Skill]:
    return next((skill for skill in list_skills(inactive) if skill.name == name), None)


# --------------------------------------------------------------------------------------------
# Documentation : passages et BM25
# --------------------------------------------------------------------------------------------

# Mots trop fréquents pour départager des passages.
STOPWORDS = set("""
a à au aux avec ce ces cet cette d dans de des du elle elles en est et eux il ils je l la le les leur
leurs lui ma mais me même mes moi mon ne nos notre nous on ou où par pas pour qu que qui sa se ses son
sont sur ta te tes toi ton tu un une vos votre vous y comment quel quelle quels quelles est-ce
""".split())

MAX_PASSAGE_CHARS = 1800


def tokenize(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", text.lower())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    tokens = re.findall(r"[a-z0-9]+", normalized)
    out = []
    for token in tokens:
        if token in STOPWORDS or len(token) < 2:
            continue
        # Racinisation minimale du français : pluriels et quelques terminaisons courantes.
        for suffix in ("ements", "ement", "ations", "ation", "ees", "es", "s", "x", "e"):
            if len(token) > len(suffix) + 3 and token.endswith(suffix):
                token = token[: -len(suffix)]
                break
        out.append(token)
    return out


@dataclass
class Passage:
    title: str
    source: str
    text: str
    tokens: list[str] = field(default_factory=list)


def split_markdown(text: str, source: str) -> list[Passage]:
    """Découpe un guide en passages, un par section (titres #, ##, ###), avec le fil des titres."""
    passages: list[Passage] = []
    trail: list[str] = []
    buffer: list[str] = []

    def flush():
        body = "\n".join(buffer).strip()
        if body:
            title = " › ".join(trail) or source
            for start in range(0, len(body), MAX_PASSAGE_CHARS):
                passages.append(Passage(title=title, source=source, text=body[start:start + MAX_PASSAGE_CHARS]))
        buffer.clear()

    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        heading = None if in_code else re.match(r"^(#{1,3})\s+(.*)$", line)
        if heading:
            flush()
            level = len(heading.group(1))
            trail[:] = trail[: level - 1] + [heading.group(2).strip()]
        else:
            buffer.append(line)
    flush()
    for passage in passages:
        passage.tokens = tokenize(f"{passage.title} {passage.title} {passage.text}")
    return passages


class Bm25Index:
    def __init__(self, passages: list[Passage], k1: float = 1.5, b: float = 0.75):
        self.passages = passages
        self.k1, self.b = k1, b
        self.frequencies = [Counter(passage.tokens) for passage in passages]
        self.average_length = (sum(len(p.tokens) for p in passages) / len(passages)) if passages else 0
        document_frequency: Counter = Counter()
        for counts in self.frequencies:
            document_frequency.update(counts.keys())
        count = len(passages)
        self.idf = {term: math.log(1 + (count - df + 0.5) / (df + 0.5)) for term, df in document_frequency.items()}

    def search(self, query: str, limit: int = 5) -> list[tuple[float, Passage]]:
        terms = tokenize(query)
        scored = []
        for passage, counts in zip(self.passages, self.frequencies):
            length = len(passage.tokens) or 1
            score = 0.0
            for term in terms:
                tf = counts.get(term)
                if not tf:
                    continue
                score += self.idf.get(term, 0) * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * length / (self.average_length or 1)))
            if score > 0:
                scored.append((score, passage))
        scored.sort(key=lambda item: -item[0])
        return scored[:limit]


def _documentation_files(inactive: frozenset) -> Iterable[tuple[Path, str]]:
    if USER_DOC_DIR.is_dir():
        for path in sorted(USER_DOC_DIR.glob("*.md")):
            yield path, f"user_doc/{path.name}"
    for manifest in _active_modules(inactive):
        folder = manifest.path / "doc"
        if folder.is_dir():
            for path in sorted(folder.glob("*.md")):
                yield path, f"{manifest.name}/doc/{path.name}"


_index_cache: dict[tuple, Bm25Index] = {}


def documentation_index(inactive: frozenset = frozenset()) -> Bm25Index:
    """Index des passages, reconstruit seulement si les fichiers ou les modules actifs changent."""
    files = list(_documentation_files(inactive))
    key = tuple((str(path), path.stat().st_mtime_ns) for path, _source in files)
    if key not in _index_cache:
        passages: list[Passage] = []
        for path, source in files:
            passages.extend(split_markdown(path.read_text(encoding="utf-8"), source))
        _index_cache.clear()
        _index_cache[key] = Bm25Index(passages)
    return _index_cache[key]


def search_documentation(query: str, inactive: frozenset = frozenset(), limit: int = 5) -> list[dict]:
    return [
        {"title": passage.title, "source": passage.source, "score": round(score, 2), "text": passage.text}
        for score, passage in documentation_index(inactive).search(query, limit)
    ]
