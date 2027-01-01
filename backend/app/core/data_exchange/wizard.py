"""
Assistant d'import générique (architecture.md § 29.J) : un `TransientModel` du socle, conduit par
l'assistant générique de l'interface (`GenericWizard.vue`) — aucun composant dédié. Il s'ouvre depuis
le menu « Importer / Exporter » de n'importe quelle liste, qui lui passe la ressource visée (`target_resource`).

Étapes (`import_action`, construites pour la ressource : la liste des champs proposés dans la
correspondance dépend du modèle) :
1. fichier (CSV, XLSX, ODS) et options → `rpc_analyze` : en-têtes, aperçu, correspondance proposée ;
2. correspondance des colonnes (widget `list_preview` éditable) → `rpc_test` : import à blanc ;
3. rapport du test → `rpc_import` : import réel, tout ou rien ;
4. résultat.

Le fichier transite par le formulaire, pas par la base (patron § 15.AB) : chaque appel le relit, et
le test et l'import partagent le même calcul (`importer.import_table`). Les trois appels exigent le
groupe « Import de données » ; les droits sur le modèle sont contrôlés par `create()`/`update()`.
"""
from __future__ import annotations

import base64
from html import escape
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.app.core.data_exchange import formats
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.core.upload_limits import assert_within_limit

SAMPLE_LENGTH = 60


def _decode_upload(data_file) -> tuple[bytes, Optional[str]]:
    """Octets et nom d'un champ `type: "binary"` ({filename, mime_type, data_base64}, § 15.Q)."""
    if not data_file:
        raise ValueError(_("Aucun fichier n'a été fourni."))
    if isinstance(data_file, (bytes, bytearray)):
        return assert_within_limit(bytes(data_file), _("Le fichier à importer")), None
    data = (data_file or {}).get("data_base64")
    if not data:
        raise ValueError(_("Le fichier fourni est vide ou illisible."))
    return assert_within_limit(base64.b64decode(data), _("Le fichier à importer")), data_file.get("filename")


def read_upload(data_file, sheet: Optional[str] = None) -> formats.Table:
    content, filename = _decode_upload(data_file)
    fmt = formats.format_from_filename(filename) or "csv"
    if fmt == "tsv":
        fmt = "csv"  # un .txt collé ou enregistré : le séparateur est détecté comme pour un CSV
    try:
        return formats.read(fmt, content, sheet=sheet or None)
    except formats.DataExchangeFormatError as error:
        raise ValueError(str(error)) from error


def _target_model(target_resource: Optional[str]):
    from backend.app.core.api.generic import MODEL_MAP
    from backend.app.core.models.base import TransientModel as Transient

    model = MODEL_MAP.get(target_resource or "")
    if model is None or issubclass(model, Transient):
        raise ValueError(_("Liste à importer inconnue : {resource}.", resource=target_resource))
    if getattr(model, "__importable__", True) is False:
        raise ValueError(_("Cette liste ne peut pas être importée."))
    return model


def _require_import_group(db: Session) -> None:
    from backend.app.core.access_control import user_has_group
    from backend.app.core.models.base import AccessDeniedError
    from backend.app.core.modules.security import IMPORT_GROUP

    if not user_has_group(db, IMPORT_GROUP):
        raise AccessDeniedError(_("Droit refusé : il faut appartenir au groupe « {group} ».", group=_(IMPORT_GROUP)))


def _sample(value: Any) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= SAMPLE_LENGTH else text[:SAMPLE_LENGTH - 1] + "…"


def _mapping_from_rows(table: formats.Table, mapping_rows) -> list[Optional[str]]:
    by_position = {int(row.get("position", 0)): row.get("target") or None for row in (mapping_rows or [])}
    return [by_position.get(index) for index in range(len(table.header))]


def _report_html(report, *, test: bool) -> str:
    counts = _("{records} enregistrement(s) lu(s) : {created} à créer, {updated} à mettre à jour.", records=report.records,
               created=report.created, updated=report.updated) if test else \
        _("{records} enregistrement(s) lu(s) : {created} créé(s), {updated} mis à jour.", records=report.records,
          created=report.created, updated=report.updated)
    parts = []
    if report.errors:
        title = ngettext("{count} erreur : rien ne sera écrit tant qu'elle n'est pas corrigée.",
                         "{count} erreurs : rien ne sera écrit tant qu'elles ne sont pas corrigées.",
                         len(report.errors), count=len(report.errors)) if test else \
            ngettext("{count} erreur : rien n'a été écrit.", "{count} erreurs : rien n'a été écrit.",
                     len(report.errors), count=len(report.errors))
        parts.append(f"<p><strong>{escape(title)}</strong></p>")
        rows = "".join(
            f"<tr><td>{escape(str(issue.line or ''))}</td><td>{escape(issue.column or '')}</td><td>{escape(issue.message)}</td></tr>"
            for issue in report.errors
        )
        parts.append(f"<table><thead><tr><th>{escape(_('Ligne'))}</th><th>{escape(_('Colonne'))}</th>"
                     f"<th>{escape(_('Erreur'))}</th></tr></thead><tbody>{rows}</tbody></table>")
    else:
        parts.append(f"<p><strong>{escape(_('Aucune erreur.'))}</strong> {escape(counts)}</p>")
        if test:
            parts.append(f"<p>{escape(_('Rien n’a encore été écrit : cliquez sur « Importer » pour enregistrer.'))}</p>")
    if report.removed_children:
        parts.append("<p>" + escape(ngettext(
            "{count} ligne enfant absente du fichier sera supprimée (option « Remplacer »).",
            "{count} lignes enfants absentes du fichier seront supprimées (option « Remplacer »).",
            report.removed_children, count=report.removed_children)) + "</p>")
    for warning in report.warnings:
        parts.append(f"<p>{escape(warning.message)}</p>")
    return "".join(parts)


class WizardDataImport(TransientModel):
    """Assistant d'import générique (singleton id=1 ; la ressource visée vient du formulaire)."""

    __tablename__ = "wizard_data_imports"
    _fields = ["id", "target_resource", "info_html", "data_file", "sheet", "replace_children",
               "analysis_html", "mapping_rows", "test_html", "result_html"]
    _field_info = {
        "target_resource": {"label": N_("Liste"), "type": "text", "readOnly": True},
        "info_html": {"type": "html", "label": None, "readOnly": True},
        "data_file": {"label": N_("Fichier à importer (CSV, Excel, LibreOffice)"), "type": "binary"},
        "sheet": {"label": N_("Feuille (classeur à plusieurs feuilles ; vide : la première)"), "type": "text"},
        "replace_children": {"label": N_("Remplacer les lignes enfants (supprimer celles absentes du fichier)"), "type": "boolean"},
        "analysis_html": {"type": "html", "label": None, "readOnly": True},
        "mapping_rows": {"label": N_("Correspondance des colonnes"), "type": "text", "widget": "list_preview"},
        "test_html": {"type": "html", "label": None, "readOnly": True},
        "result_html": {"type": "html", "label": None, "readOnly": True},
    }

    def __init__(self, id, target_resource=None, info_html=None, data_file=None, sheet=None, replace_children=False,
                 analysis_html=None, mapping_rows=None, test_html=None, result_html=None):
        self.id = id
        self.target_resource = target_resource
        self.info_html = info_html
        self.data_file = data_file
        self.sheet = sheet
        self.replace_children = replace_children
        self.analysis_html = analysis_html
        self.mapping_rows = mapping_rows or []
        self.test_html = test_html
        self.result_html = result_html

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        return [cls(id=1, info_html=_info_html())]

    @requires_access("write")
    def rpc_analyze(self, db: Session, target_resource=None, data_file=None, sheet=None, **kwargs) -> dict:
        """Lit le fichier et propose la correspondance des colonnes. N'écrit rien."""
        from backend.app.core.data_exchange.importer import suggest_mapping

        _require_import_group(db)
        model = _target_model(target_resource)
        table = read_upload(data_file, sheet)
        suggestion = suggest_mapping(model, table.header)
        remembered = _remembered_mapping(db, model, table.header)
        if remembered is not None:
            suggestion = remembered
        rows = []
        for index, column in enumerate(table.header):
            sample = next((row[index] for row in table.rows if row[index] not in (None, "")), None)
            rows.append({"id": index + 1, "position": index, "column": column or _("(sans titre)"),
                         "sample": _sample(sample), "target": suggestion[index]})
        recognized = sum(1 for path in suggestion if path)
        analysis = _("{rows} ligne(s), {columns} colonne(s) dont {recognized} reconnue(s). Vérifiez la correspondance : une colonne sans champ est ignorée.",
                     rows=len(table.rows), columns=len(table.header), recognized=recognized)
        html = f"<p>{escape(analysis)}</p>"
        if remembered is not None:
            html += f"<p>{escape(_('Correspondance reprise du dernier import d’un fichier aux mêmes colonnes.'))}</p>"
        return {"analysis_html": html, "mapping_rows": rows, "test_html": "", "result_html": ""}

    def _run(self, db: Session, *, dry_run: bool, target_resource, data_file, sheet, mapping_rows, replace_children):
        from backend.app.core.data_exchange.importer import ImportMappingError, import_table

        _require_import_group(db)
        model = _target_model(target_resource)
        table = read_upload(data_file, sheet)
        try:
            return import_table(db, model, table, _mapping_from_rows(table, mapping_rows), dry_run=dry_run,
                                replace_children=bool(replace_children))
        except ImportMappingError as error:
            raise ValueError(str(error)) from error

    @requires_access("write")
    def rpc_test(self, db: Session, target_resource=None, data_file=None, sheet=None, mapping_rows=None,
                 replace_children=False, **kwargs) -> dict:
        """Import à blanc : tout est exécuté, contrôles compris, puis annulé."""
        report = self._run(db, dry_run=True, target_resource=target_resource, data_file=data_file, sheet=sheet,
                           mapping_rows=mapping_rows, replace_children=replace_children)
        return {"test_html": _report_html(report, test=True), "test_report": report.as_dict()}

    @requires_access("write")
    def rpc_import(self, db: Session, target_resource=None, data_file=None, sheet=None, mapping_rows=None,
                   replace_children=False, **kwargs) -> dict:
        """Import réel, tout ou rien : la moindre erreur annule tout."""
        report = self._run(db, dry_run=False, target_resource=target_resource, data_file=data_file, sheet=sheet,
                           mapping_rows=mapping_rows, replace_children=replace_children)
        if report.applied:
            table = read_upload(data_file, sheet)
            _remember_mapping(db, _target_model(target_resource), table.header, _mapping_from_rows(table, mapping_rows))
        return {"result_html": _report_html(report, test=False), "result_report": report.as_dict()}


def _remembered_mapping(db: Session, model, header: list) -> Optional[list]:
    """Dernière correspondance d'un import réussi, pour la même ressource et le même en-tête."""
    from sqlalchemy import select

    from backend.app.core.data_exchange.importer import ImportMappingError, resolve_target
    from backend.app.core.models.data_import_mapping import DataImportMapping, header_signature
    from backend.app.core.system_mode import sudo

    # Mode système délibéré : mémoire technique partagée par la base ; seule la liste de chemins sort.
    with sudo(db) as sdb:
        memory = sdb.scalars(select(DataImportMapping).where(
            DataImportMapping.resource == model.__tablename__,
            DataImportMapping.signature == header_signature(header),
        )).first()
        targets = memory.targets() if memory is not None else None
    if targets is None or len(targets) != len(header):
        return None
    valid = []
    for path in targets:
        try:
            valid.append(resolve_target(model, path).path if path else None)
        except ImportMappingError:
            valid.append(None)  # champ disparu depuis (module retiré) : colonne à réassocier
    return valid


def _remember_mapping(db: Session, model, header: list, mapping: list) -> None:
    import json

    from sqlalchemy import select

    from backend.app.core.models.data_import_mapping import DataImportMapping, header_signature
    from backend.app.core.system_mode import sudo

    # Mode système délibéré : mémoire technique, écrite pour tout utilisateur qui importe.
    with sudo(db) as sdb:
        signature = header_signature(header)
        memory = sdb.scalars(select(DataImportMapping).where(
            DataImportMapping.resource == model.__tablename__, DataImportMapping.signature == signature,
        )).first()
        if memory is None:
            DataImportMapping.create(sdb, {"resource": model.__tablename__, "signature": signature, "mapping": json.dumps(mapping)})
        else:
            memory.update(sdb, {"mapping": json.dumps(mapping)})


def _info_html() -> str:
    return "".join([
        "<p>", escape(_("Choisissez un fichier CSV, Excel (.xlsx) ou LibreOffice (.ods). La première ligne donne les noms des colonnes.")), "</p>",
        "<p>", escape(_("Une colonne « id » (identifiant externe) met à jour les enregistrements qui le portent déjà et crée les autres ; sans elle, chaque ligne crée un enregistrement. Pour modifier des données existantes, partez d'un export « compatible import ».")), "</p>",
        "<p>", escape(_("L'import est tout ou rien : une seule erreur, et rien n'est écrit. L'étape « Test » vérifie tout avant d'écrire.")), "</p>",
    ])


def import_action(model) -> dict:
    """Étapes de l'assistant pour `model` : les champs proposés dans la correspondance en dépendent."""
    from backend.app.core.data_exchange.fields import model_fields
    from backend.app.core.data_exchange.importer import importable_targets

    options = [{"value": target["path"], "label": target["label"]} for target in importable_targets(model)]
    has_children = any(exchange_field.kind == "one2many" for exchange_field in model_fields(model))
    upload_fields = [
        {"key": "info_html", "type": "html", "label": None},
        {"key": "data_file", "label": N_("Fichier à importer (CSV, Excel, LibreOffice)"), "type": "binary"},
        {"key": "sheet", "label": N_("Feuille (classeur à plusieurs feuilles ; vide : la première)"), "type": "text"},
    ]
    if has_children:
        upload_fields.append({"key": "replace_children", "label": N_("Remplacer les lignes enfants (supprimer celles absentes du fichier)"), "type": "boolean"})
    params = {"target_resource": "target_resource", "data_file": "data_file", "sheet": "sheet"}
    full_params = {**params, "mapping_rows": "mapping_rows", "replace_children": "replace_children"}
    return {
        "id": "data_import",
        "label": N_("Importer"),
        "type": "wizard",
        "steps": [
            {"id": "upload", "title": N_("1. Fichier"), "fields": upload_fields,
             "rpc": "rpc_analyze", "rpcParams": params, "submitLabel": N_("Suivant")},
            {"id": "mapping", "title": N_("2. Correspondance des colonnes"),
             "fields": [
                 {"key": "analysis_html", "type": "html", "label": None},
                 {"key": "mapping_rows", "label": N_("Correspondance des colonnes"), "type": "text", "widget": "list_preview",
                  "widgetParams": {
                      "columns": [
                          {"key": "column", "label": N_("Colonne du fichier"), "width": 220, "readOnly": True},
                          {"key": "sample", "label": N_("Exemple"), "width": 220, "readOnly": True},
                          {"key": "target", "label": N_("Champ"), "type": "select", "options": options,
                           "editable": True, "width": 280},
                      ],
                      "listConfig": {"editableInline": True, "allowMultiSelect": False, "disableAdd": True, "disableDelete": True},
                  }},
             ],
             "rpc": "rpc_test", "rpcParams": full_params, "submitLabel": N_("Tester")},
            {"id": "test", "title": N_("3. Test"), "fields": [{"key": "test_html", "type": "html", "label": None}],
             "rpc": "rpc_import", "rpcParams": full_params, "submitLabel": N_("Importer")},
            {"id": "result", "title": N_("4. Résultat"), "isLast": True,
             "fields": [{"key": "result_html", "type": "html", "label": None}], "submitLabel": N_("Fermer")},
        ],
    }
