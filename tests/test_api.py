
import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.api.main import (
    app,
    json_number,
    serialize_offer,
)
from sqlalchemy.orm import Session as SQLAlchemySession

from app.database.connection import engine, get_db
from app.database.models import Offer

client = TestClient(app)

@pytest.fixture
def api_db_environment():
    """Isole les tests API et masque temporairement les offres manuelles."""

    if engine.url.database != "veille_telecom_test":
        pytest.fail(
            "Sécurité : les tests API doivent utiliser "
            "veille_telecom_test."
        )

    with engine.connect() as connection:
        transaction = connection.begin()

        def override_get_db():
            db = SQLAlchemySession(
                bind=connection,
                join_transaction_mode="create_savepoint",
            )
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

        try:
            connection.execute(
                Offer.__table__.update()
                .where(Offer.created_manually.is_(True))
                .values(is_active=False)
            )

            yield
        finally:
            app.dependency_overrides.pop(get_db, None)
            transaction.rollback()

def test_health():
    """Vérifie que l'API est opérationnelle."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_get_all_offers(api_db_environment):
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
def test_filter_by_family(api_db_environment, family, expected_total):
    """Vérifie le filtrage des offres par famille."""
    response = client.get(
        "/offers",
        params={"family": family}
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == expected_total


def test_filter_by_operator(api_db_environment):
    """Vérifie le filtrage des offres Airtel."""
    response = client.get(
        "/offers",
        params={"operator": "AIRTEL"}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 17


def test_filter_by_category(api_db_environment):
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
            21
        ),
        (
            {
                "family": "voix_sms",
                "metric": "price_per_minute_ariary"
            },
            10
        ),
        (
            {
                "family": "voix_sms",
                "metric": "price_per_sms_known_ariary"
            },
            6
        ),
    ],
)
def test_compare_offers(api_db_environment, params, expected_total):
    """Vérifie les comparaisons par famille et indicateur."""
    response = client.get("/compare", params=params)

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == expected_total
    assert len(data["offers"]) == expected_total


def test_compare_voix_sms_by_minute(api_db_environment):
    """Vérifie les familles et le classement pour le prix par minute."""
    response = client.get(
        "/compare",
        params={
            "family": "voix_sms",
            "metric": "price_per_minute_ariary"
        }
    )

    assert response.status_code == 200

    data = response.json()
    offers = data["offers"]

    assert data["total"] == 10
    assert len(offers) == 10

    for offer in offers:
        assert offer["family"] in {"voix_sms", "mixte"}
        assert offer["calls_minutes"] > 0
        assert (
            offer["calculated_metrics"]["price_per_minute_ariary"]
            is not None
        )

    prices = [
        offer["calculated_metrics"]["price_per_minute_ariary"]
        for offer in offers
    ]

    assert prices == sorted(prices)


def test_compare_voix_sms_by_sms(api_db_environment):
    """Vérifie que seules les offres SMS dédiées sont comparées."""
    response = client.get(
        "/compare",
        params={
            "family": "voix_sms",
            "metric": "price_per_sms_known_ariary"
        }
    )

    assert response.status_code == 200

    data = response.json()
    offers = data["offers"]

    assert data["total"] == 6
    assert len(offers) == 6

    for offer in offers:
        assert offer["category"] == "sms"
        assert offer["calculated_metrics"]["sms_count_known"] > 0
        assert (
            offer["calculated_metrics"]["price_per_sms_known_ariary"]
            is not None
        )

    prices = [
        offer["calculated_metrics"]["price_per_sms_known_ariary"]
        for offer in offers
    ]

    assert prices == sorted(prices)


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


def test_compare_returns_sorted_offers(api_db_environment):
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


def test_get_categories(api_db_environment):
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


def test_get_existing_offer(api_db_environment):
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
def test_get_offers_by_operator(api_db_environment, operator, expected_total):
    """Vérifie la récupération des offres par opérateur."""
    response = client.get(f"/operators/{operator}/offers")

    assert response.status_code == 200

    data = response.json()

    assert data["operator"] == operator
    assert data["total"] == expected_total
    assert len(data["offers"]) == expected_total


def test_get_unknown_operator(api_db_environment):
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


def test_compare_by_category(api_db_environment):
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
