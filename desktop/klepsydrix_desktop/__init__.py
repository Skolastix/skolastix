"""
Lanceur de la distribution Windows autonome de Klepsydrix (plan_migration_multi_solver.md §3.3) :
serveur local sans droits administrateur, données dans %LOCALAPPDATA%, icône de notification,
mise à jour automatique opt-in, démarrage automatique à l'ouverture de session OPTIONNEL
(désactivé par défaut).

Périmètre délibérément restreint de ce mode de distribution : SQLite + SolverForge uniquement —
aucune JVM (Timefold), aucun service PostgreSQL. Voir desktop/README.md.

Tout le code de ce paquet est en Python standard (+ pystray/Pillow pour l'icône) et tourne aussi
sous Linux, où il est testé (desktop/tests/) — seuls les appels réellement propres à Windows
(registre HKCU, jonction NTFS, MessageBox, WinVerifyTrust) sont isolés derrière `os.name == "nt"`.
"""
