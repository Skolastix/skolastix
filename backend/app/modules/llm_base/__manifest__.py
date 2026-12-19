# Manifeste du module (voir core/modules/manifest.py, specs/architecture.md § 28.B).
{
    "name": "llm_base",
    "label": "Assistant",
    "version": "1.1.0",
    "description": (
        "Assistant conversationnel branché sur un modèle de langage (Albert, de la DINUM, par "
        "défaut) : il répond aux questions sur les données de l'établissement et sur le logiciel, "
        "avec les droits de l'utilisateur, et renvoie vers les écrans pour les modifications. "
        "Réglé base par base dans les paramètres système."
    ),
    "depends": [],
    # Dossier frontend/src/modules/llm_base/ : panneau de chat, harnais des outils.
    "frontend_depends": ["llm_base"],
}
