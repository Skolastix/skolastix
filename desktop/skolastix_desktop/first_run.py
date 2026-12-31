"""
Premier lancement : la base par défaut (`timetable`, voir db_registry.DEFAULT_DB_NAME) n'existe pas
encore dans le dossier de données. Sur une installation serveur, c'est l'administrateur qui joue
`init_db`/`init_demo` en ligne de commande (user_doc/superadmin_doc.md §2.6) ; sur un poste
autonome, sans terminal ni administrateur, le lanceur le propose lui-même :

- **Base vide** (établissement réel) : schéma + données de référence (`init_db.init_prod_data`,
  le même code que la console d'administration) + UN compte local membre du groupe « Admin », dont
  l'utilisateur choisit l'email et le mot de passe — sans lui, personne ne pourrait jamais se
  connecter à une base de production vide (aucun SMTP, aucun OIDC sur un poste isolé).
- **Base de démonstration** : `init_demo.seed_demo_data` (compte demo@skolastix.app / Demo1234!).

Le mot de passe passe par le validateur UNIQUE de robustesse (`UserIdentityProvider.
_validate_password_strength`, models/user.py) avant toute écriture.
"""
import logging
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger("skolastix_desktop.first_run")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class AdminAccount:
    first_name: str
    last_name: str
    email: str
    password: str


class FirstRunError(ValueError):
    """Saisie refusée — message destiné à l'utilisateur."""


def default_database_exists() -> bool:
    """Vrai si la base par défaut existe ET porte un schéma — un fichier `timetable.db` vide (créé
    par une simple connexion, par exemple le nettoyage du mode exclusif au démarrage du serveur
    lors d'un premier lancement interrompu) compte comme absent."""
    import sqlite3

    from backend.app.core import db_registry

    path = db_registry._sqlite_directory() / f"{db_registry.DEFAULT_DB_NAME}.db"
    if not path.exists():
        return False
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        row = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    finally:
        connection.close()
    return row is not None


def validate_admin(account: AdminAccount) -> None:
    from backend.app.core.models.user import _validate_password_strength

    if not account.first_name.strip() or not account.last_name.strip():
        raise FirstRunError("Le prénom et le nom sont obligatoires.")
    if not _EMAIL_RE.match(account.email.strip()):
        raise FirstRunError("Adresse email invalide.")
    try:
        _validate_password_strength(account.password)
    except ValueError as exc:
        raise FirstRunError(str(exc)) from exc


def initialize_empty(account: AdminAccount) -> None:
    validate_admin(account)
    from argon2 import PasswordHasher
    from sqlalchemy import text

    from backend.app.core.database import SessionLocal
    from backend.app.core.init_db import init_prod_data

    init_prod_data()
    email = account.email.strip().lower()
    db = SessionLocal()
    try:
        # SQL brut, comme le compte de démonstration (init_demo.py §14) : aucun utilisateur courant
        # n'existe encore pour porter une écriture ORM soumise au moteur de droits.
        db.execute(text(
            "INSERT INTO users (first_name, last_name, email, active) VALUES (:first, :last, :email, true)"
        ), {"first": account.first_name.strip(), "last": account.last_name.strip(), "email": email})
        user_id = db.execute(text("SELECT id FROM users WHERE email = :email"), {"email": email}).scalar()
        db.execute(text(
            "INSERT INTO user_identity_providers (user_id, provider_key, external_subject, password_hash) "
            "VALUES (:user_id, 'local', :subject, :password_hash)"
        ), {"user_id": user_id, "subject": email, "password_hash": PasswordHasher().hash(account.password)})
        admin_group_id = db.execute(text("SELECT id FROM res_groups WHERE name = 'Admin'")).scalar()
        if admin_group_id is None:
            raise RuntimeError("Groupe Admin introuvable après init_prod_data — base incohérente.")
        db.execute(text("INSERT INTO res_group_users (group_id, user_id) VALUES (:g, :u)"), {"g": admin_group_id, "u": user_id})
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
    # Pas d'adresse dans le journal (audit d'architecture, SEC-5 point 8).
    logger.info("Base vide initialisée, compte administrateur créé.")


def initialize_demo() -> None:
    from backend.app.demo.init_demo import seed_demo_data
    seed_demo_data()
    logger.info("Base de démonstration initialisée.")


def run_wizard() -> Optional[str]:
    """Assistant graphique (Tk, embarqué dans l'interpréteur autonome). Retourne "empty", "demo"
    une fois la base créée, ou None si l'utilisateur a annulé (le lanceur s'arrête alors sans
    démarrer le serveur)."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    result = {"value": None}
    root = tk.Tk()
    root.title("Skolastix — première utilisation")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=16)
    frame.grid()

    ttk.Label(frame, text="Bienvenue dans Skolastix", font=("Segoe UI", 13, "bold")).grid(columnspan=2, sticky="w")
    ttk.Label(frame, text="Aucune base n'existe encore sur ce poste. Que souhaitez-vous créer ?",
              wraplength=420).grid(columnspan=2, sticky="w", pady=(4, 10))

    mode = tk.StringVar(value="empty")
    ttk.Radiobutton(frame, text="Une base vide pour mon établissement", variable=mode, value="empty").grid(columnspan=2, sticky="w")
    ttk.Radiobutton(frame, text="Une base de démonstration (données fictives)", variable=mode, value="demo").grid(columnspan=2, sticky="w")

    fields = {}
    labels = [("first_name", "Prénom"), ("last_name", "Nom"), ("email", "Email (identifiant)"),
              ("password", "Mot de passe"), ("confirm", "Confirmation")]
    admin_box = ttk.LabelFrame(frame, text="Compte administrateur de la base vide", padding=8)
    admin_box.grid(columnspan=2, sticky="we", pady=10)
    for row, (key, label) in enumerate(labels):
        ttk.Label(admin_box, text=label).grid(row=row, column=0, sticky="w", pady=2)
        entry = ttk.Entry(admin_box, width=36, show="•" if key in ("password", "confirm") else "")
        entry.grid(row=row, column=1, pady=2)
        fields[key] = entry
    ttk.Label(admin_box, text="8 caractères minimum, dont 3 types parmi : minuscules, majuscules, chiffres, caractères spéciaux.",
              wraplength=380, foreground="#555").grid(row=len(labels), columnspan=2, sticky="w", pady=(4, 0))
    demo_note = ttk.Label(frame, text="Compte de démonstration : demo@skolastix.app / Demo1234!", foreground="#555")

    def on_mode(*_):
        if mode.get() == "empty":
            admin_box.grid()
            demo_note.grid_remove()
        else:
            admin_box.grid_remove()
            demo_note.grid(columnspan=2, sticky="w", pady=10)
    mode.trace_add("write", on_mode)

    status = ttk.Label(frame, text="")
    status.grid(columnspan=2, sticky="w")

    def submit():
        try:
            if mode.get() == "demo":
                status.config(text="Création de la base de démonstration… (quelques secondes)")
                root.update()
                initialize_demo()
            else:
                account = AdminAccount(**{k: fields[k].get() for k in ("first_name", "last_name", "email", "password")})
                if account.password != fields["confirm"].get():
                    raise FirstRunError("Les deux mots de passe ne correspondent pas.")
                validate_admin(account)
                status.config(text="Création de la base… (quelques secondes)")
                root.update()
                initialize_empty(account)
        except FirstRunError as exc:
            status.config(text="")
            messagebox.showerror("Skolastix", str(exc), parent=root)
            return
        except Exception as exc:  # erreur inattendue : journalisée, jamais avalée
            logger.exception("Échec de l'initialisation de la base")
            status.config(text="")
            messagebox.showerror("Skolastix", f"Échec de la création de la base : {exc}", parent=root)
            return
        result["value"] = mode.get()
        root.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(columnspan=2, sticky="e", pady=(8, 0))
    ttk.Button(buttons, text="Annuler", command=root.destroy).grid(row=0, column=0, padx=4)
    ttk.Button(buttons, text="Créer et démarrer", command=submit).grid(row=0, column=1)
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    fields["first_name"].focus_set()
    root.attributes("-topmost", True)
    root.mainloop()
    return result["value"]
