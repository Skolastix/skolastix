"""Réglages d'instance de l'assistant : section `llm_base:` d'instance.yaml (voir
core/modules/instance_config.py).

**Pourquoi une liste blanche d'instance** (audit d'architecture du 2026-12-29, SEC-4 « SSRF ») :
l'adresse du fournisseur (`LLM_ENDPOINT`) est réglée par l'administrateur d'UN établissement, mais
c'est le serveur de l'instance, qui héberge aussi les autres établissements, qui s'y connecte. Sans
limite, cet administrateur pouvait faire interroger `http://localhost:5432`, les métadonnées d'un
hébergeur en nuage ou tout service du réseau interne. Seul le super-administrateur choisit donc les
fournisseurs possibles ; chaque base choisit parmi eux.
"""
from pydantic import BaseModel, ConfigDict, Field

from backend.app.core.modules.instance_config import module_config

# Albert, la plateforme de la DINUM, fournisseur de la première version (models/settings.py).
DEFAULT_ALLOWED_HOSTS = ["albert.api.etalab.gouv.fr"]


class LlmInstanceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Hôtes des fournisseurs que les bases peuvent régler : nom exact, ou `*.domaine` pour ses
    # sous-domaines (core/outbound.py::host_allowed).
    allowed_hosts: list[str] = Field(default_factory=lambda: list(DEFAULT_ALLOWED_HOSTS))
    # Faux par défaut : le serveur refuse de se connecter à une adresse non publique (boucle locale,
    # réseau privé, lien local), vérifiée après résolution DNS. Vrai seulement pour un fournisseur
    # hébergé sur le réseau interne de l'instance, décision du super-administrateur.
    allow_private_addresses: bool = False


def llm_instance_config() -> LlmInstanceConfig:
    return module_config("llm_base", LlmInstanceConfig)
