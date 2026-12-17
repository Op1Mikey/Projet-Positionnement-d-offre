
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


# ==================================================
# CLIENT API
# ==================================================

def api_get(endpoint):
    """Effectue une requête GET vers l'API FastAPI."""

    url = f"{API_BASE_URL.rstrip('/')}/{endpoint.lstrip('/')}"

    try:
        response = requests.get(
            url,
            timeout=TIMEOUT
        )

        response.raise_for_status()

        return response.json()

    except requests.exceptions.ConnectionError as exc:
        raise APIError(
            "Impossible de contacter le backend FastAPI. "
            "Vérifiez que le serveur est démarré."
        ) from exc

    except requests.exceptions.Timeout as exc:
        raise APIError(
            "Le serveur met trop de temps à répondre."
        ) from exc

    except requests.exceptions.HTTPError as exc:
        raise APIError(
            f"Erreur HTTP : {exc.response.status_code}"
        ) from exc

    except requests.exceptions.RequestException as exc:
        raise APIError(
            f"Erreur de communication : {exc}"
        ) from exc


# ==================================================
# FONCTIONS MÉTIER
# ==================================================

def check_api_health():
    """Vérifie que l'API est opérationnelle."""

    return api_get("/health")


def get_offers():
    """Récupère toutes les offres actives."""

    return api_get("/offers")


def get_categories():
    """Récupère les catégories et familles disponibles."""

    return api_get("/categories")
