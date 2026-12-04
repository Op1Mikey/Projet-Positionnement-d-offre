
from fastapi.middleware.cors import CORSMiddleware
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query


# Chemin vers le fichier consolidé
BASE_DIR = Path(__file__).resolve().parents[2]
DATA_FILE = BASE_DIR / "data" / "processed" / "all_offers.json"


# Initialisation de l'API
app = FastAPI(
    title="API de comparaison des offres télécoms",
    description="API permettant de consulter et comparer les offres Airtel, YAS et Orange à Madagascar.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def load_data():
    """Charge les données consolidées."""

    if not DATA_FILE.exists():
        raise HTTPException(
            status_code=500,
            detail="Le fichier des offres consolidées est introuvable."
        )

    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict) or not isinstance(data.get("offers"), list):
            raise ValueError("Structure du fichier consolidé invalide.")

        return data

    except (json.JSONDecodeError, ValueError):
        raise HTTPException(
            status_code=500,
            detail="Impossible de lire correctement les données consolidées."
        )


@app.get("/")
def home():
    """Accueil de l'API."""

    return {
        "message": "Bienvenue sur l'API de comparaison des offres télécoms.",
        "documentation": "/docs",
        "version": "1.0.0"
    }


@app.get("/health")
def health():
    """Vérifie que l'API fonctionne."""

    return {"status": "ok"}


@app.get("/offers")
def get_offers(
    operator: str | None = None,
    category: str | None = None
):
    """Retourne les offres avec des filtres facultatifs."""

    data = load_data()
    offers = data["offers"]

    if operator:
        offers = [
            offer for offer in offers
            if offer.get("operator", "").upper() == operator.upper()
        ]

    if category:
        offers = [
            offer for offer in offers
            if offer.get("category", "").lower() == category.lower()
        ]

    return {
        "total": len(offers),
        "offers": offers
    }


@app.get("/offers/{operator}")
def get_offers_by_operator(operator: str):
    """Retourne les offres d'un opérateur."""

    data = load_data()

    offers = [
        offer for offer in data["offers"]
        if offer.get("operator", "").upper() == operator.upper()
    ]

    if not offers:
        raise HTTPException(
            status_code=404,
            detail=f"Aucune offre trouvée pour l'opérateur {operator}."
        )

    return {
        "operator": operator.upper(),
        "total": len(offers),
        "offers": offers
    }


@app.get("/categories")
def get_categories():
    """Retourne les catégories disponibles."""

    data = load_data()

    categories = sorted({
        offer.get("category")
        for offer in data["offers"]
        if offer.get("category")
    })

    return {
        "total": len(categories),
        "categories": categories
    }


@app.get("/compare")
def compare_offers(
    category: str = Query(...),
    metric: str = Query("price_per_go_ariary"),
):
    """Classe les offres d'une catégorie selon un indicateur."""

    allowed_metrics = {
        "price_per_mb_ariary",
        "price_per_go_ariary",
        "price_per_minute_ariary",
        "price_per_sms_known_ariary"
    }

    if metric not in allowed_metrics:
        raise HTTPException(
            status_code=400,
            detail="Indicateur de comparaison non autorisé."
        )

    data = load_data()

    offers = [
        offer for offer in data["offers"]
        if offer.get("category", "").lower() == category.lower()
        and offer.get("calculated_metrics", {}).get(metric) is not None
    ]

    offers.sort(
        key=lambda offer: offer["calculated_metrics"][metric]
    )

    return {
        "category": category,
        "metric": metric,
        "total": len(offers),
        "offers": offers
    }
