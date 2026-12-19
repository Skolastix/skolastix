Modules de test du mécanisme de modules (voir `backend/tests/test_modules_mechanism.py`). Jamais
chargés par une instance réelle : seuls les tests les nomment, dans une configuration dédiée
(`modules_paths`), et toujours dans un processus séparé, puisque la liste des modules est figée pour
un processus.
