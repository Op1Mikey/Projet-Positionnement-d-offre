
import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.api.main import (
    app,
    json_number,
    serialize_offer,
)
from app.database.connection import get_db

client = TestClient(app)


def test_health():
    """Vérifie que l'API est opérationnelle."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_get_all_offers():
    """Vérifie la récupération des 71 offres."""
    response = client.get("/offers")

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 71
    assert len(data["offers"]) == 71


@pytest.mark.parametrize(
    "family, expected_total",
    [
        ("data", 37),
        ("mixte", 24),
        ("voix_sms", 10),
    ],
)
def test_filter_by_family(family, expected_total):
    """Vérifie le filtrage des offres par famille."""
    response = client.get(
        "/offers",
        params={"family": family}
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == expected_total


def test_filter_by_operator():
    """Vérifie le filtrage des offres Airtel."""
    response = client.get(
        "/offers",
        params={"operator": "AIRTEL"}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 17


def test_filter_by_category():
    """Vérifie le filtrage des offres Internet."""
    response = client.get(
        "/offers",
        params={"category": "internet"}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 37


@pytest.mark.parametrize(
    "params, expected_total",
    [
        (
            {"family": "data", "metric": "price_per_go_ariary"},
            28
        ),
        (
            {"family": "data", "metric": "price_per_mb_ariary"},
            28
        ),
        (
            {"family": "mixte", "metric": "price_per_go_ariary"},
            24
        ),
        (
            {"family": "mixte", "metric": "price_per_sms_known_ariary"},
            24
        ),
    ],
)
def test_compare_offers(params, expected_total):
    """Vérifie les comparaisons par famille et indicateur."""
    response = client.get("/compare", params=params)

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == expected_total
    assert len(data["offers"]) == expected_total


def test_compare_without_category_or_family():
    """Vérifie qu'un filtre est obligatoire."""
    response = client.get("/compare")

    assert response.status_code == 400


def test_compare_invalid_metric():
    """Vérifie le rejet d'un indicateur non autorisé."""
    response = client.get(
        "/compare",
        params={
            "family": "data",
            "metric": "metric_inconnue"
        }
    )

    assert response.status_code == 400


def test_offer_not_found():
    """Vérifie le comportement lorsqu'une offre n'existe pas."""
    response = client.get("/offers/999999")

    assert response.status_code == 404


def test_invalid_family_returns_empty_result():
    """Vérifie le comportement avec une famille inconnue."""
    response = client.get(
        "/offers",
        params={"family": "famille_inconnue"}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_compare_returns_sorted_offers():
    """Vérifie que les offres sont classées par prix croissant."""
    response = client.get(
        "/compare",
        params={
            "family": "data",
            "metric": "price_per_go_ariary"
        }
    )

    assert response.status_code == 200

    offers = response.json()["offers"]

    values = [
        offer["calculated_metrics"]["price_per_go_ariary"]
        for offer in offers
    ]

    assert values == sorted(values)


def test_home():
    """Vérifie la page d'accueil de l'API."""
    response = client.get("/")

    assert response.status_code == 200
    data = response.json()

    assert data["version"] == "1.0.0"
    assert data["documentation"] == "/docs"


def test_get_categories():
    """Vérifie la récupération des catégories et familles."""
    response = client.get("/categories")

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 4
    assert set(data["categories"]) == {
        "internet", "mixte", "sms", "appels"
    }

    assert data["total_families"] == 3
    assert set(data["families"]) == {
        "data", "mixte", "voix_sms"
    }


def test_get_existing_offer():
    """Vérifie la récupération du détail d'une offre existante."""
    offers_response = client.get("/offers")

    assert offers_response.status_code == 200

    offers = offers_response.json()["offers"]
    assert len(offers) > 0

    offer_id = offers[0]["id"]

    response = client.get(f"/offers/{offer_id}")

    assert response.status_code == 200
    assert response.json()["id"] == offer_id


@pytest.mark.parametrize(
    "operator, expected_total",
    [
        ("AIRTEL", 17),
        ("ORANGE", 27),
        ("YAS", 27),
    ],
)
def test_get_offers_by_operator(operator, expected_total):
    """Vérifie la récupération des offres par opérateur."""
    response = client.get(f"/operators/{operator}/offers")

    assert response.status_code == 200

    data = response.json()

    assert data["operator"] == operator
    assert data["total"] == expected_total
    assert len(data["offers"]) == expected_total


def test_get_unknown_operator():
    """Vérifie l'erreur 404 pour un opérateur inconnu."""
    response = client.get("/operators/INCONNU/offers")

    assert response.status_code == 404


# ============================================================
# TESTS SUPPLEMENTAIRES POUR ATTEINDRE 100 % DE COUVERTURE
# ============================================================

def test_json_number_returns_non_decimal_value():
    """Vérifie qu'une valeur non Decimal est retournée telle quelle."""

    value = "valeur_test"

    result = json_number(value)

    assert result == value


def test_serialize_offer_without_versions():
    """Vérifie qu'une offre sans version retourne None."""

    offer = SimpleNamespace(versions=[])

    result = serialize_offer(offer)

    assert result is None


def test_get_offer_without_version_returns_404():
    """Vérifie l'erreur 404 lorsqu'une offre ne possède aucune version."""

    mock_db = MagicMock()
    mock_query = MagicMock()

    mock_db.query.return_value = mock_query
    mock_query.options.return_value = mock_query
    mock_query.filter.return_value = mock_query
    mock_query.first.return_value = SimpleNamespace(versions=[])

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        response = client.get("/offers/123456")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Aucune version disponible pour cette offre."
    )


def test_compare_by_category():
    """Vérifie la comparaison des offres filtrées par catégorie."""

    response = client.get(
        "/compare",
        params={
            "category": "internet",
            "metric": "price_per_go_ariary"
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["category"] == "internet"
