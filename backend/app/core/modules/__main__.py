"""
Outils en ligne de commande du mécanisme de modules (voir architecture.md § 28).

    python -m backend.app.core.modules list               # modules chargés, dans l'ordre
    python -m backend.app.core.modules extensions Teacher # extensions appliquées à un modèle
"""
import argparse
import sys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="Modules chargés par l'instance, dans l'ordre de chargement")
    p_ext = sub.add_parser("extensions", help="Extensions appliquées à un modèle, de la plus récente à la plus ancienne")
    p_ext.add_argument("model", help="Nom de classe (Teacher) ou de table (teachers)")
    args = parser.parse_args(argv)

    import backend.app.models  # noqa: F401  (charge aussi les modules)
    from backend.app.core.modules import describe_extensions, loaded_modules

    if args.command == "list":
        for manifest in loaded_modules():
            depends = ", ".join(manifest.depends) or "—"
            print(f"{manifest.name:28} {manifest.version!s:10} dépend de : {depends}")
        return 0

    from backend.app.api.generic import MODEL_MAP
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
