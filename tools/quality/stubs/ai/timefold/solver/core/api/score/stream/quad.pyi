# Stub local minimal, lu par mypy seul (`mypy_path` de pyproject.toml) : les génériques Java des
# flux de contraintes de Timefold (specs/architecture/09-tests.md § M, quatrième lot). L'API Python
# de Timefold (paquet `timefold`, typé : `py.typed`) annote ses joiners et ses collecteurs avec ces
# classes Java, qu'elle importe sous `TYPE_CHECKING` ; sans fichier de types, mypy les voit `Any`,
# les variables `A`, `B`… de `Joiners.*` et de `ConstraintCollectors.*` restent libres et leurs
# lambdas ne s'infèrent plus. Seules les classes génériques par lesquelles passent les types des
# flux sont déclarées, sans méthode : le code Python ne les appelle jamais.

from typing import Generic, TypeVar

A = TypeVar("A")
B = TypeVar("B")
C = TypeVar("C")
D = TypeVar("D")
ResultContainer = TypeVar("ResultContainer")
Result = TypeVar("Result")

class QuadJoiner(Generic[A, B, C, D]): ...
class QuadConstraintCollector(Generic[A, B, C, D, ResultContainer, Result]): ...
