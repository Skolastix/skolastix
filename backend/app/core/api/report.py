"""
Endpoint générique d'impression (voir architecture.md §22) — UNE route paramétrée par le nom du
rapport, pas une route par document. Ajouter un PDF ne demande donc jamais de toucher au routage :
seulement une entrée dans `reports/REGISTRY` et un gabarit.

Reprend la forme d'Odoo (`/report/pdf/<reportname>/<docids>`), à un écart près : pas d'équivalent
de `/report/download`. Odoo en a besoin parce que le navigateur navigue directement vers l'URL ;
ici c'est impossible — `resolve_database` exige l'en-tête `X-Skolastix-Database`, qu'un
`window.open()` ou un `<a href>` ne peut pas porter. Le frontend télécharge donc via `apiFetch()`
puis un blob (voir services/api.ts::downloadReport), ce qui a l'avantage de garder TOUTES les
requêtes sur le chemin unique qui gère le jeton d'écriture et les redirections d'authentification.
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.app.core.database import get_db
from backend.app.core.i18n import _
from backend.app.core.pdf.pool import convert_pdf
from backend.app.core.reports import available_reports, get_report
from backend.app.core.reports.base import TEMPLATES_DIR, render_html

router = APIRouter(prefix="/api/report")


@router.get("/registry", summary="Lister les rapports disponibles")
def list_reports(db: Session = Depends(get_db)):
    """Sert à l'IHM (et au débogage) pour connaître les rapports sans les coder en dur côté client."""
    from backend.app.core.modules.activation import inactive_modules
    return [
        {
            "name": report.name,
            "label": _(report.label),  # dans la langue de l'utilisateur (voir core/i18n)
            "resource": report.model.__tablename__,
            "paperformat": report.paperformat,
        }
        # Rapports des modules actifs dans cette base (lot 10, voir core/modules/activation.py).
        for report in available_reports(inactive_modules(db)).values()
    ]


@router.get("/{report_name}", summary="Générer un rapport (PDF par défaut)")
async def generate_report(
    report_name: str,
    ids: str = Query("", description="Identifiants séparés par des virgules. Vide = tout ce qui est accessible."),
    format: str = Query("pdf", pattern="^(pdf|html)$"),
    # Canal UNIQUE et générique pour les options propres à UN rapport (ex: show_breaks du rapport
    # "emploi du temps", reports/timetable.py) — jamais un paramètre de premier niveau ici, qui
    # ferait fuiter la connaissance d'un rapport précis dans la route générique. Un objet JSON
    # encodé en une seule chaîne, décodé tel quel dans `params` (voir get_values(db, ids, params)) :
    # chaque rapport lit ses propres clés, cette route n'en connaît et n'en valide aucune.
    params: str = Query("", description='Objet JSON de paramètres propres au rapport, ex: {"show_breaks": false}.'),
    db: Session = Depends(get_db),
):
    """
    `format=html` n'est pas un gadget : c'est ce qui permet d'itérer sur un gabarit dans le
    navigateur sans regénérer un PDF à chaque fois, et c'est sur ce rendu que portent les tests de
    contenu. Emprunt direct à `/report/html/` d'Odoo.

    Aucun contrôle de droits explicite ici : `get_values` lit via `read()`/`browse()`, donc le
    moteur de droits et son domaine s'appliquent déjà (voir architecture.md §18.B). `ids` vide est
    une RECHERCHE (filtrage silencieux) ; `ids` fourni est une DÉSIGNATION, et `browse()` lève
    alors `AccessDeniedError` — traduite en 403 par le gestionnaire global — plutôt que de
    produire un document amputé d'apparence complète (§18.I).
    """
    from backend.app.core.modules.activation import inactive_modules, refusal
    from backend.app.core.reports import report_owner
    # Lecture de la base : dans un fil, comme toute la suite (route `async`, voir plus bas et
    # tests/test_async_routes.py).
    inactive = await run_in_threadpool(inactive_modules, db)
    report = get_report(report_name, inactive)
    owner = report_owner(report_name)
    if report is None and owner is not None and owner in inactive:
        raise refusal(owner)
    if report is None:
        raise HTTPException(status_code=404, detail=_("Rapport « {report_name} » inconnu.", report_name=report_name))

    try:
        parsed_ids = [int(value) for value in ids.split(",") if value.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail=_("Le paramètre « ids » doit être une liste d'entiers séparés par des virgules."))

    try:
        report_params = json.loads(params) if params else {}
        if not isinstance(report_params, dict):
            raise ValueError
    except ValueError:
        raise HTTPException(status_code=400, detail=_("Le paramètre « params » doit être un objet JSON valide."))

    # Route `async` (architecture.md §22.J) : la préparation lit la base, dont la session est
    # synchrone, donc dans un thread ; la conversion PDF passe ensuite par le pool d'impression
    # (ou un thread si `printing.workers` vaut 0). Aucun thread n'est bloqué pendant un rendu.
    html = await run_in_threadpool(render_html, report, db, parsed_ids, report_params)
    if format == "html":
        return Response(content=html, media_type="text/html")

    # Le nom de fichier est calculé côté serveur (équivalent de `print_report_name` d'Odoo) et
    # jamais reconstruit côté client. Volontairement sans accent : évite d'avoir à recourir à
    # l'encodage RFC 5987 (filename*=UTF-8'') pour un gain nul.
    filename = await run_in_threadpool(report.filename, db, parsed_ids)
    pdf = await convert_pdf(html, base_url=str(TEMPLATES_DIR))
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
