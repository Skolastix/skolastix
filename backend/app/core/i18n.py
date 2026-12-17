"""
Traduction des textes (voir plan_modularite.md § 5.8, lot 9).

Le texte **français sert de clé**. Dès le lot 1, les messages des nouveaux modules s'écrivent avec
`_()`, et ceux qui ont des trous passent leurs valeurs en arguments nommés plutôt qu'en f-string :
un message déjà complété ne pourrait plus être traduit.

```python
raise ValueError(_("Droit {operation} refusé sur {model}.", operation=operation, model=name))
```

Tant qu'aucune langue n'est ajoutée, `_()` renvoie le texte français, complété.
"""
from __future__ import annotations


def _(text: str, **values) -> str:
    return text.format(**values) if values else text
