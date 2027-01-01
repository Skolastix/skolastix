"""
Wizard « Remonter vers STS-web » — audit puis génération du fichier montant.

Deux étapes, dans cet ordre et jamais l'inverse : **l'audit précède l'export**. Générer d'abord et
diagnostiquer ensuite reviendrait à laisser STS-web rendre le verdict, dans un message qui ne dit
ni quel objet est en cause ni quoi corriger.

Politique retenue pour ce projet (décision explicite) : **bloquant sur les anomalies
structurelles, avertissement sur les écarts de volume**. Une anomalie bloquante interdit la
génération ; un avertissement la laisse passer après affichage.

Le fichier produit descend par un champ binaire (§15.Q) — aucune écriture disque côté serveur,
aucun fichier temporaire à nettoyer.
"""
import base64
from typing import TYPE_CHECKING, Optional

from sqlalchemy.orm import Session

from backend.app.core.html_text import callout_html, esc
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.modules.timetable_french.models.sts_audit import BLOCKING, WARNING, audit, has_blocking
from backend.app.modules.timetable_french.models.sts_export import build_emp_sts, export_filename

if TYPE_CHECKING:
    # Modèles vus avec les champs que leur ajoutent base_school et base_school_french (core/modules/extension.py, « Typage »).
    from backend.app.modules.base_school_french.models.school import SchoolFrench as School
    from backend.app.modules.base_school_french.models.settings import SystemSettingSiecle as SystemSetting
else:
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.base_school.models.school import School


def _resolve_school(db: Session, school_id) -> School:
    """Un fichier vaut pour un RNE et un seul : l'établissement est un choix, pas un défaut."""
    if not school_id:
        raise ValueError(_("Choisissez l'établissement dont vous voulez remonter les services."))
    school = db.get(School, int(school_id))
    if not school:
        raise ValueError(_("Établissement introuvable."))
    return school


def _anomaly_rows(anomalies: list) -> list:
    return [
        {
            "id": index + 1,
            "severity_label": a["severity_label"],
            "code": a["code"],
            "label": a["label"],
            "message": a["message"],
        }
        for index, a in enumerate(anomalies)
    ]


def _audit_html(anomalies: list, school: School) -> str:
    bloquantes = [a for a in anomalies if a["severity"] == BLOCKING]
    avertissements = [a for a in anomalies if a["severity"] == WARNING]

    if not anomalies:
        return "<p>" + _(
            "<strong>{school}</strong> — aucune anomalie détectée. Le fichier peut être généré.",
            school=esc(school.name),
        ) + "</p>"
    counts = ngettext(
        "{count} anomalie(s) bloquante(s)", "{count} anomalie(s) bloquante(s)", len(bloquantes), count=len(bloquantes),
    ) + ", " + ngettext(
        "{count} avertissement(s)", "{count} avertissement(s)", len(avertissements), count=len(avertissements),
    )
    entete = f"<p><strong>{esc(school.name)}</strong> — {counts}.</p>"
    if bloquantes:
        entete += callout_html("danger", "<p>" + _(
            "<strong>La génération est impossible tant que les anomalies bloquantes subsistent.</strong> "
            "Ce sont des défauts structurels : le fichier serait rejeté par STS-web, ou produirait une "
            "remontée fausse en silence."
        ) + "</p>")
    else:
        entete += callout_html("warning", "<p>" + _(
            "Aucune anomalie bloquante. Les avertissements ci-dessus n'empêchent pas la génération, "
            "mais méritent un regard avant de transmettre."
        ) + "</p>")
    return entete


class WizardStsExport(TransientModel):
    """Enregistrement singleton (id=1 fixe, pas de liste), voir ui.json."""

    __tablename__ = "wizard_sts_exports"
    _fields = [
        "id", "info_html", "school_id", "audit_html", "anomaly_rows", "result_html", "export_file",
    ]
    _field_info = {
        "info_html": {"type": "html", "label": " ", "readOnly": True},
        "school_id": {"label": N_("Établissement"), "resource": "schools"},
        "audit_html": {"type": "html", "label": " ", "readOnly": True},
        "anomaly_rows": {"label": N_("Anomalies"), "type": "text", "widget": "list_preview", "readOnly": True},
        "result_html": {"type": "html", "label": " ", "readOnly": True},
        "export_file": {"label": N_("Fichier de remontée"), "type": "binary", "readOnly": True},
    }

    __actions__ = [{
        "id": "export_sts_flux",
        "label": N_("Remonter vers STS-web"),
        "type": "wizard",
        "steps": [
            {
                "id": "choose",
                "title": N_("1. Établissement"),
                "fields": [
                    {"key": "info_html", "type": "html", "label": " "},
                    {"key": "school_id", "label": N_("Établissement"), "resource": "schools"},
                ],
                "submitLabel": N_("Auditer"),
                "rpc": "rpc_audit",
                "rpcParams": {"school_id": "school_id"},
            },
            {
                "id": "review",
                "title": N_("2. Audit"),
                "fields": [
                    {"key": "audit_html", "type": "html", "label": " "},
                    {
                        "key": "anomaly_rows", "label": N_("Anomalies"), "type": "text",
                        "widget": "list_preview", "fullWidth": True,
                        "widgetParams": {
                            "columns": [
                                {"key": "severity_label", "label": N_("Sévérité"), "width": 120},
                                {"key": "label", "label": N_("Objet"), "width": 220},
                                {"key": "message", "label": N_("Anomalie"), "width": 520},
                            ],
                            "listConfig": {"editableInline": False, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
                        },
                    },
                ],
                "submitLabel": N_("Générer le fichier"),
                "rpc": "rpc_export",
                "rpcParams": {"school_id": "school_id"},
            },
            {
                "id": "result",
                "title": N_("3. Fichier"),
                "isLast": True,
                "fields": [
                    {"key": "result_html", "type": "html", "label": " "},
                    {"key": "export_file", "label": N_("Fichier de remontée"), "type": "binary"},
                ],
                "submitLabel": N_("Fermer"),
            },
        ],
    }]

    def __init__(self, id, info_html=None, school_id=None, audit_html=None, anomaly_rows=None,
                 result_html=None, export_file=None):
        self.id = id
        self.info_html = info_html
        self.school_id = school_id
        self.audit_html = audit_html
        self.anomaly_rows = anomaly_rows or []
        self.result_html = result_html
        self.export_file = export_file

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        html = callout_html("info", _(
            "<p><strong>Fonction expérimentale.</strong> Le format du fichier de remontée n'est pas "
            "publié par le ministère. Sur les quatre familles de données que STS-web attend — "
            "services, ARE, indemnités, cours et alternances — seule la dernière a des balises "
            "attestées, déduites du code de <strong>CDT</strong>. Le fichier produit est donc "
            "<strong>partiel par construction</strong> : ni les volumes horaires de service, ni les "
            "ARE, ni les indemnités n'y figurent.</p>"
            "<p>Si vous disposez des spécifications officielles, ou d'un fichier "
            "<code>emp_sts</code> réel pseudonymisé, n'hésitez pas à me les envoyer.</p>"
        )) + "<p>" + _(
            "L'audit passe d'abord : les anomalies <strong>bloquantes</strong> interdisent la "
            "génération, les <strong>avertissements</strong> la laissent passer."
        ) + "</p>"
        return [cls(id=1, info_html=html)]

    @requires_access("write")
    def rpc_audit(self, db: Session, school_id=None) -> dict:
        """Audit seul : aucune écriture, aucun fichier produit."""
        school = _resolve_school(db, school_id)
        anomalies = audit(db, school)
        return {
            "audit_html": _audit_html(anomalies, school),
            "anomaly_rows": _anomaly_rows(anomalies),
        }

    @requires_access("write")
    def rpc_export(self, db: Session, school_id=None) -> dict:
        """
        Génère le fichier, après avoir **rejoué l'audit**. Le rejouer plutôt que se fier au
        résultat de l'étape précédente : entre les deux, l'utilisateur a pu corriger les anomalies
        dans un autre onglet — ou les aggraver.
        """
        school = _resolve_school(db, school_id)
        anomalies = audit(db, school)
        if has_blocking(anomalies):
            bloquantes = [a for a in anomalies if a["severity"] == BLOCKING]
            raise ValueError(
                ngettext("{count} anomalie(s) bloquante(s) subsistent : la remontée produirait un fichier rejeté par STS-web. Corrigez-les puis relancez l'audit. Première anomalie : {label} — {message}", "{count} anomalie(s) bloquante(s) subsistent : la remontée produirait un fichier rejeté par STS-web. Corrigez-les puis relancez l'audit. Première anomalie : {label} — {message}", len(bloquantes), count=len(bloquantes), label=bloquantes[0]['label'], message=bloquantes[0]['message'])
            )

        annee = SystemSetting.get_school_year(db)
        contenu = build_emp_sts(db, school)
        avertissements = [a for a in anomalies if a["severity"] == WARNING]

        html = "<p>" + _(
            "Fichier de remontée généré pour <strong>{school}</strong> — RNE {uai}, année {year}-{next_year}.",
            school=esc(school.name), uai=esc(school.uai), year=esc(annee), next_year=esc(annee + 1),
        ) + "</p>" + _(
            "<p>Chargez-le dans STS-web par <em>Imports</em> puis <em>Emploi du temps</em>. "
            "À la question « Souhaitez-vous conserver les services, ARE, indemnités saisies dans "
            "STSWEB… ? », <strong>répondez NON</strong> : répondre oui n'importerait que les cours, "
            "et ceux dont le service n'existe pas déjà seraient rejetés.</p>"
            "<p>Si la remontée réussit, STS-web n'affiche aucun message.</p>"
        )
        if avertissements:
            html += "<p>" + ngettext(
                "{count} avertissement(s) subsistent, sans empêcher la génération — ils restent listés "
                "à l'étape précédente.",
                "{count} avertissement(s) subsistent, sans empêcher la génération — ils restent listés "
                "à l'étape précédente.",
                len(avertissements), count=len(avertissements),
            ) + "</p>"

        return {
            "result_html": html,
            "export_file": {
                "filename": export_filename(school, annee),
                "mime_type": "text/xml",
                "data_base64": base64.b64encode(contenu.encode("utf-8")).decode("ascii"),
            },
        }
