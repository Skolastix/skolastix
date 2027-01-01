"""
Outils en ligne de commande du mécanisme de modules (voir architecture.md § 28).

    python -m backend.app.core.modules list               # modules chargés, dans l'ordre
    python -m backend.app.core.modules extensions Teacher # extensions appliquées à un modèle
    python -m backend.app.core.modules sync --db college-x # mettre une base à niveau (ou --all)
    python -m backend.app.core.modules ensure-config instance.yaml  # liste « modules » (mises à jour)
    python -m backend.app.core.modules ensure-setting instance.yaml section.clé valeur  # réglage absent
    python -m backend.app.core.modules purge <module> --db college-x [--yes]  # effacer un module retiré
    python -m backend.app.core.modules recompute --db college-x  # recalculer les champs stockés (ou --all)
"""
import argparse
import sys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="Modules chargés par l'instance, dans l'ordre de chargement")
    p_ext = sub.add_parser("extensions", help="Extensions appliquées à un modèle, de la plus récente à la plus ancienne")
    p_ext.add_argument("model", help="Nom de classe (Teacher) ou de table (teachers)")
    p_sync = sub.add_parser("sync", help="Mettre une base à niveau (sauvegarde préalable, restauration en cas d'échec)")
    target = p_sync.add_mutually_exclusive_group(required=True)
    target.add_argument("--db", help="Nom de la base")
    target.add_argument("--all", action="store_true", help="Toutes les bases de l'instance")
    p_conf = sub.add_parser("ensure-config", help="Ajouter ou compléter la liste « modules » d'un instance.yaml existant")
    p_conf.add_argument("path", help="Chemin d'instance.yaml")
    p_setting = sub.add_parser(
        "ensure-setting",
        help="Ajouter un réglage à un instance.yaml qui ne le porte pas (jamais modifié s'il y est)",
    )
    p_setting.add_argument("path", help="Chemin d'instance.yaml")
    p_setting.add_argument("key", help="Réglage, sous la forme section.clé (timetable_solver.server_executor)")
    p_setting.add_argument("value", help="Valeur, écrite telle quelle (scalaire YAML)")
    p_setting.add_argument("--comment", help="Commentaire écrit au-dessus du réglage ajouté (une ligne par ligne)")
    p_recompute = sub.add_parser(
        "recompute",
        help="Recalculer tous les champs calculés stockés d'une base (après un import ou des écritures en SQL brut)",
    )
    recompute_target = p_recompute.add_mutually_exclusive_group(required=True)
    recompute_target.add_argument("--db", help="Nom de la base")
    recompute_target.add_argument("--all", action="store_true", help="Toutes les bases de l'instance")
    p_purge = sub.add_parser(
        "purge",
        help="Effacer d'une base ce qu'un module retiré y a apporté (tables, colonnes, droits, groupes, paramètres)",
    )
    p_purge.add_argument("module", help="Nom du module, déjà retiré de la liste « modules » d'instance.yaml")
    p_purge.add_argument("--db", required=True, help="Nom de la base")
    p_purge.add_argument("--yes", action="store_true", help="Purger vraiment (sans : affiche seulement ce qui serait supprimé)")
    args = parser.parse_args(argv)

    if args.command == "purge":
        from backend.app.core.modules import ModuleError
        from backend.app.core.modules.purge import purge
        try:
            for line in purge(args.module, args.db, apply=args.yes):
                print(line)
        except ModuleError as error:
            print(f"✗ {error}", file=sys.stderr)
            return 1
        return 0

    if args.command == "ensure-config":
        from pathlib import Path

        from backend.app.core.modules.instance_file import ensure_modules_line
        for message in ensure_modules_line(Path(args.path)):
            print(message)
        return 0

    if args.command == "ensure-setting":
        from pathlib import Path

        from backend.app.core.modules.instance_file import ensure_setting
        added = ensure_setting(Path(args.path), args.key, args.value, args.comment)
        if added:
            print(added)
        return 0

    import backend.app.core.models  # noqa: F401  (charge aussi les modules)
    from backend.app.core.modules import describe_extensions, loaded_modules

    if args.command == "recompute":
        from backend.app.core import db_registry
        from backend.app.core.models.stored import recompute_stored_fields
        slugs = sorted(db_registry.known_slugs()) if args.all else [args.db]
        for slug in slugs:
            if not db_registry.is_known_slug(slug):
                print(f"✗ {slug} : base inconnue", file=sys.stderr)
                return 1
            # Mode système voulu : commande d'administration hors requête, qui recalcule des valeurs
            # stockées pour toute la base, sans utilisateur ni règle de lecture (comme `sync`).
            db = db_registry.sessionmaker_for(slug)()
            try:
                written = recompute_stored_fields(db)
                db.commit()
            finally:
                db.close()
            details = ", ".join(f"{table} {count}" for table, count in written.items()) or "aucun champ stocké"
            print(f"✓ {slug} : lignes réécrites — {details}")
        return 0

    if args.command == "sync":
        from backend.app.core import db_registry
        from backend.app.core.modules.upgrade import upgrade_database
        slugs = sorted(db_registry.known_slugs()) if args.all else [args.db]
        failures = 0
        for slug in slugs:
            if not db_registry.is_known_slug(slug):
                print(f"✗ {slug} : base inconnue", file=sys.stderr)
                failures += 1
                continue
            try:
                plan = upgrade_database(slug)
            except Exception as error:  # noqa: BLE001 — une base en échec (restaurée) n'arrête pas les suivantes
                print(f"✗ {slug} : échec, base restaurée ({error})", file=sys.stderr)
                failures += 1
                continue
            print(f"✓ {slug} : {'mise à niveau faite' if plan.needed else 'déjà à jour'}")
        return 1 if failures else 0

    if args.command == "list":
        for manifest in loaded_modules():
            depends = ", ".join(manifest.depends) or "—"
            print(f"{manifest.name:28} {manifest.version!s:10} dépend de : {depends}")
        return 0

    from backend.app.core.api.generic import MODEL_MAP
    model = MODEL_MAP.get(args.model) or next((m for m in MODEL_MAP.values() if m.__name__ == args.model), None)
    if model is None:
        print(f"Modèle inconnu : {args.model}", file=sys.stderr)
        return 1
    chain = describe_extensions(model)
    print(f"{model.__name__} ({getattr(model, '__tablename__', '')})")
    for entry in chain:
        print(f"  ← {entry}")
    print("  ← définition d'origine" if chain else "  aucune extension")
    return 0


if __name__ == "__main__":
    sys.exit(main())
