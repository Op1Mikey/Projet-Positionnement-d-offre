import os
from pathlib import Path

import requests
from dotenv import load_dotenv


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env")

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000"
)

TIMEOUT = 10


# ==================================================
# EXCEPTIONS
# ==================================================

class APIError(Exception):
    """Erreur lors de la communication avec l'API."""

    def __init__(
        self,
        message,
        status_code=None,
        detail=None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail

# ==================================================
# CLIENT API
# ==================================================

def api_request(method, endpoint, *, json=None, token=None, params=None):
    """Effectue une requête HTTP vers l'API FastAPI."""

    url = f"{API_BASE_URL.rstrip('/')}/{endpoint.lstrip('/')}"
    headers = {}

    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        response = requests.request(
            method,
            url,
            json=json,
            params=params,
            headers=headers,
            timeout=TIMEOUT
        )
        response.raise_for_status()
        return response.json() if response.content else {}

    except requests.exceptions.ConnectionError as exc:
        raise APIError(
            "Impossible de contacter le backend FastAPI. "
            "Vérifiez que le serveur est démarré."
        ) from exc

    except requests.exceptions.Timeout as exc:
        raise APIError("Le serveur met trop de temps à répondre.") from exc

    except requests.exceptions.HTTPError as exc:
        response = exc.response

        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text

        if isinstance(detail, dict):
            message = detail.get("message", str(detail))
        else:
            message = str(detail)

        raise APIError(
            message,
            status_code=response.status_code,
            detail=detail,
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise APIError(f"Erreur de communication : {exc}") from exc


def api_get(endpoint, token=None, params=None):
    """Effectue une requête GET vers l'API FastAPI."""
    return api_request(
        "GET",
        endpoint,
        token=token,
        params=params
    )


def api_post(endpoint, payload=None, token=None):
    """Effectue une requête POST vers l'API FastAPI."""
    return api_request("POST", endpoint, json=payload, token=token)


def api_put(endpoint, payload=None, token=None):
    """Effectue une requête PUT vers l'API FastAPI."""
    return api_request("PUT", endpoint, json=payload, token=token)

def api_delete(endpoint, token=None):
    """Effectue une requête DELETE vers l'API FastAPI."""
    return api_request("DELETE", endpoint, token=token)
# ==================================================
# FONCTIONS MÉTIER
# ==================================================

def check_api_health():
    """Vérifie que l'API est opérationnelle."""
    return api_get("/health")


def get_offers():
    """Récupère toutes les offres actives."""
    return api_get("/offers")

def get_family_comparison(family, metric):
    """Récupère le classement des offres d'une famille."""
    return api_get(
        "/compare",
        params={
            "family": family,
            "metric": metric
        }
    )

def get_categories():
    """Récupère les catégories et familles disponibles."""
    return api_get("/categories")


def admin_login(username, password):
    """Ouvre une session administrateur."""
    return api_post(
        "/auth/login",
        {"username": username, "password": password}
    )

def create_manual_offer(payload, token):
    """Crée une nouvelle offre depuis l'administration."""
    return api_post(
        "/admin/offers",
        payload,
        token
    )

def save_offer_override(offer_id, values, reason, token):
    """Enregistre les corrections manuelles d'une offre."""
    return api_put(
        f"/admin/offers/{offer_id}/override",
        {"values": values, "reason": reason},
        token
    )


def get_offer_override_history(offer_id, token):
    """Récupère le journal des corrections d'une offre."""
    return api_get(
        f"/admin/offers/{offer_id}/override/history",
        token
    )

def get_offer_version_history(offer_id, token):
    """Récupère l'historique des versions commerciales d'une offre."""
    return api_get(
        f"/admin/offers/{offer_id}/versions",
        token
    )

def restore_offer(offer_id, reason, token):
    """Retire les corrections manuelles d'une offre."""
    return api_post(
        f"/admin/offers/{offer_id}/override/restore",
        {"reason": reason},
        token
    )

def get_new_offers():
    """Récupère les offres découvertes aujourd'hui."""

    return api_get("/stats/new-offers")

def get_manual_offers(token):
    """Récupère la liste des offres créées manuellement."""
    return api_get("/admin/offers/manual", token)


def delete_manual_offers(offer_ids, token):
    """Supprime les offres manuelles sélectionnées."""
    return api_post(
        "/admin/offers/manual/delete",
        {"offer_ids": offer_ids},
        token
    )
