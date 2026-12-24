# Skills de l'assistant

Un skill est une procédure écrite pour le modèle de langage : comment répondre à un type de question
avec les outils (voir `specs/archive/reflexion_integration_llm.md` §6.K). Chaque module range les siens dans
`<module>/llm/skills/*.md`, avec un en-tête :

```markdown
---
name: nom_du_skill
description: Une ligne, que le modèle lit pour décider de charger la procédure.
---
Étapes…
```

Seuls les skills des modules chargés et actifs dans la base sont proposés (`knowledge.py`).

**Règle** : un skill n'est écrit que pour un échec récurrent du jeu de questions de référence
(`llm_base/reference/questions.yaml`, rejoué par `python -m backend.tools.llm_reference`) sur une tâche en plusieurs étapes. Les quatre candidats prévus
par la spec sont prêts en brouillon dans `<module>/llm/skill_drafts/`, non chargés : déplacer un
brouillon dans `llm/skills/` l'active, après avoir constaté l'échec qu'il corrige et fait relire la
procédure par un personnel de direction.
