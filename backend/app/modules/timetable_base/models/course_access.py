"""
Droit sur l'ensemble des cours, pour les opérations qui ne passent pas par le CRUD générique ou qui
portent sur TOUS les cours à la fois (score, aide au placement, calcul, remise à zéro de la grille,
emploi du temps d'un élève). Venu de `timetable_routes.py::_require_course_access` ; rangé dans la
couche modèle pour servir aussi aux méthodes de `Course` (audit d'architecture GEN-5) : il lève
`AccessDeniedError` (403 `ACCESS_DENIED`, core/errors.py), jamais une `HTTPException`.
"""
from sqlalchemy.orm import Session

from backend.app.core.i18n import _
from backend.app.core.models.base import AccessDeniedError


def require_course_access(db: Session, operation: str) -> None:
    """
    Vérification explicite, portant sur le MODÈLE Course : ces opérations agissent sur TOUS les
    cours à la fois, jamais sur un cours précis.

    D'où un traitement dissymétrique entre lecture et écriture (voir architecture.md §18.F) :
    - **lecture** (score, heatmap) : le droit `perm_read` suffit. Un domaine
      restrictif n'est pas appliqué — ces routes renvoient des agrégats calculés sur l'ensemble
      des cours, limite assumée et documentée ;
    - **écriture** (stop, remise à zéro, calcul) : le droit `perm_write` ne suffit PAS s'il est
      assorti d'un domaine. Un domaine signifie « vous pouvez écrire sur CE sous-ensemble » ; or ces
      opérations ne savent pas se restreindre à un sous-ensemble. Les laisser passer reviendrait à
      écrire sur des cours hors du domaine — exactement ce que le domaine interdit. Refus, plutôt
      qu'une écriture qui déborde.

    **Fail-closed sur le drapeau absent**, contrairement au reste du moteur de droits (base.py,
    generic.py::_check_rpc_access) qui traite son absence comme un mode système légitime. La
    différence tient au point d'appel : cette fonction n'est appelée QUE depuis des routes HTTP ou
    des méthodes appelées à distance (`/call/…`), où `current_db_user` a nécessairement déjà posé le
    drapeau (dépendance de routeur, garantie au démarrage par `core/route_guard.py`). Un drapeau
    absent ici ne peut donc signaler qu'un câblage cassé — cas où laisser passer une résolution ou
    une remise à zéro sur l'intégralité des cours serait le pire des comportements.
    """
    user_id = getattr(db, "skolastix_user_id", None)
    if user_id is None:
        raise RuntimeError(
            "require_course_access appelée sans db.skolastix_user_id : cette fonction n'est "
            "appelée que depuis des routes HTTP, où current_db_user pose toujours le drapeau. "
            "Son absence signale un câblage de routage cassé, pas un mode système légitime."
        )
    from backend.app.core.access_control import access_domain_clause, current_user
    from backend.app.modules.timetable_base.models.course import Course

    user = current_user(db)
    has_access, clause = access_domain_clause(db, Course, user, operation)
    if not has_access:
        raise AccessDeniedError(_("Droit « {operation} » refusé sur courses.", operation=operation))
    # clause None = droit total (au moins une ligne ir_model_access sans domaine) ; non-None =
    # restreint à un sous-ensemble, incompatible avec une action globale.
    if operation != "read" and clause is not None:
        raise AccessDeniedError(_(
            "Cette action porte sur l'ensemble des cours, or votre droit d'écriture est restreint à une partie "
            "d'entre eux."))
