from copy import deepcopy

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session as SQLAlchemySession

import app.database.import_offers as sync_module
from app.database.connection import engine
from app.database.models import Offer, OfferVersion


TEST_OFFER = {
    "operator": "YAS",
    "name": "TEST F03 - Offre Integration",
    "category": "internet",
    "price_ariary": 100,
    "internet_mb": 1024,
    "validity": {"value": 7, "unit": "days"},
    "channel": "USSD",
    "activation_code": "*123#",
    "benefits": ["Bonus test"],
}


@pytest.fixture
def sync_environment(monkeypatch):
    """Exécute la synchronisation dans une transaction annulée ensuite."""

    if engine.url.database != "veille_telecom_test":
        pytest.fail(
            "Sécurité : les tests d'intégration doivent utiliser "
            "veille_telecom_test."
        )

    with engine.connect() as connection:
        transaction = connection.begin()

        def test_session(_engine):
            return SQLAlchemySession(
                bind=connection,
                join_transaction_mode="create_savepoint",
            )

        monkeypatch.setattr(sync_module, "Session", test_session)

        yield connection

        transaction.rollback()


def get_versions(connection, offer_name):
    """Récupère les versions commerciales de l'offre testée."""

    statement = (
        select(
            OfferVersion.version_number,
            OfferVersion.price,
            OfferVersion.validity_value,
            OfferVersion.validity_unit,
            OfferVersion.channel,
        )
        .join(Offer, Offer.id == OfferVersion.offer_id)
        .where(
            Offer.operator == "YAS",
            OfferVersion.offer_name == offer_name,
        )
        .order_by(OfferVersion.version_number)
    )

    return connection.execute(statement).all()


def run_sync(monkeypatch, offers):
    """Injecte les données contrôlées dans la synchronisation."""

    monkeypatch.setattr(
        sync_module,
        "load_offers",
        lambda: deepcopy(offers),
    )

    sync_module.import_offers()


def test_first_sync_creates_offer_and_version(sync_environment, monkeypatch):
    """Une première collecte crée une offre et sa version initiale."""

    run_sync(monkeypatch, [TEST_OFFER])

    versions = get_versions(sync_environment, TEST_OFFER["name"])

    assert len(versions) == 1
    assert versions[0].version_number == 1
    assert float(versions[0].price) == 100.0


def test_identical_sync_does_not_create_new_version(
    sync_environment, monkeypatch
):
    """Deux collectes identiques ne doivent pas créer de version supplémentaire."""

    run_sync(monkeypatch, [TEST_OFFER])
    run_sync(monkeypatch, [TEST_OFFER])

    versions = get_versions(sync_environment, TEST_OFFER["name"])

    assert len(versions) == 1
    assert versions[0].version_number == 1


@pytest.mark.parametrize(
    "field,new_value",
    [
        ("price_ariary", 200),
        ("internet_mb", 2048),
        ("validity", {"value": 14, "unit": "days"}),
        ("channel", "Application"),
    ],
)
def test_commercial_change_creates_new_version(
    sync_environment, monkeypatch, field, new_value
):
    """Une modification commerciale doit créer une nouvelle version."""

    modified_offer = deepcopy(TEST_OFFER)
    modified_offer[field] = new_value

    run_sync(monkeypatch, [TEST_OFFER])
    run_sync(monkeypatch, [modified_offer])

    versions = get_versions(sync_environment, TEST_OFFER["name"])

    assert len(versions) == 2
    assert versions[0].version_number == 1
    assert versions[1].version_number == 2

    # L'ancienne version doit rester conservée.
    assert float(versions[0].price) == 100.0

    if field == "price_ariary":
        assert float(versions[1].price) == 200.0

    elif field == "validity":
        assert float(versions[1].validity_value) == 14.0

    elif field == "channel":
        assert versions[1].channel == "Application"
