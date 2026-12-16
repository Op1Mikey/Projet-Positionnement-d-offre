from copy import deepcopy

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session as SQLAlchemySession

import app.database.import_offers as sync_module
from app.database.connection import engine
from app.database.models import (
    Offer,
    OfferVersion,
    OfferRight,
    Source,
    Observation,
    OfferSourceTracking,
)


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
            OfferVersion.id,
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

def get_tracking(connection, offer_name):
    """Récupère le suivi d'une offre dans sa source."""

    statement = (
        select(
            OfferSourceTracking.id,
            OfferSourceTracking.consecutive_absences,
            OfferSourceTracking.last_seen_at,
            OfferSourceTracking.withdrawal_candidate_at,
            OfferSourceTracking.withdrawal_confirmed_at,
            OfferSourceTracking.last_checked_run_id,
        )
        .join(Offer, Offer.id == OfferSourceTracking.offer_id)
        .join(OfferVersion, OfferVersion.offer_id == Offer.id)
        .where(OfferVersion.offer_name == offer_name)
    )

    return connection.execute(statement).first()



def run_sync(monkeypatch, offers):
    """Injecte les données contrôlées dans la synchronisation."""

    monkeypatch.setattr(
        sync_module,
        "load_offers",
        lambda: deepcopy(offers),
    )

    # Les tests utilisent des données fictives :
    # on isole donc la synchronisation de la validation
    # des statuts réels des scrapers.
    monkeypatch.setattr(
        sync_module,
        "validate_pipeline_statuses",
        lambda _offers: None,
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
    """Deux collectes identiques ne créent ni doublon ni nouvelle version."""

    run_sync(monkeypatch, [TEST_OFFER])
    run_sync(monkeypatch, [TEST_OFFER])

    versions = get_versions(sync_environment, TEST_OFFER["name"])

    offer_count_statement = (
        select(func.count(func.distinct(Offer.id)))
        .join(OfferVersion, OfferVersion.offer_id == Offer.id)
        .where(
            Offer.operator == "YAS",
            OfferVersion.offer_name == TEST_OFFER["name"],
        )
    )

    offer_count = sync_environment.execute(
        offer_count_statement
    ).scalar_one()

    assert offer_count == 1
    assert len(versions) == 1
    assert versions[0].version_number == 1
    assert float(versions[0].price) == 100.0

def test_same_offer_from_two_sources_is_not_duplicated(
    sync_environment, monkeypatch
):
    """Une même offre issue de deux sources reste une seule offre."""

    first_offer = deepcopy(TEST_OFFER)
    first_offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-CROSS-SOURCE"
    )
    first_offer["source_url"] = (
        "https://test.invalid/yas/internet/f03-cross-source"
    )

    second_offer = deepcopy(first_offer)
    second_offer["source_url"] = (
        "https://test.invalid/yas/forfait-mixte/f03-cross-source"
    )

    run_sync(monkeypatch, [first_offer, second_offer])

    source_urls = [
        first_offer["source_url"],
        second_offer["source_url"],
    ]

    source_count = sync_environment.execute(
        select(func.count(Source.id)).where(
            Source.source_url.in_(source_urls)
        )
    ).scalar_one()

    observation_count = sync_environment.execute(
        select(func.count(Observation.id))
        .join(Source, Observation.source_id == Source.id)
        .where(Source.source_url.in_(source_urls))
    ).scalar_one()

    offer_count = sync_environment.execute(
        select(func.count(Offer.id)).where(
            Offer.operator == "YAS",
            Offer.external_id == "TEST-F03-CROSS-SOURCE",
        )
    ).scalar_one()

    versions = get_versions(
        sync_environment,
        TEST_OFFER["name"],
    )

    assert source_count == 2
    assert observation_count == 2
    assert offer_count == 1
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

def test_commercial_change_preserves_previous_version_rights(
    sync_environment, monkeypatch
):
    """Une modification des droits conserve ceux de l'ancienne version."""

    first_offer = deepcopy(TEST_OFFER)
    first_offer["sms"] = {"same_network": 20}
    first_offer["calls_minutes"] = 30

    modified_offer = deepcopy(first_offer)
    modified_offer["internet_mb"] = 2048
    modified_offer["sms"] = {"same_network": 50}
    modified_offer["calls_minutes"] = 60

    run_sync(monkeypatch, [first_offer])
    run_sync(monkeypatch, [modified_offer])

    versions = get_versions(sync_environment, TEST_OFFER["name"])

    assert len(versions) == 2

    rights_statement = (
        select(
            OfferRight.offer_version_id,
            OfferRight.right_type,
            OfferRight.quantity,
            OfferRight.unit,
            OfferRight.description,
        )
        .where(
            OfferRight.offer_version_id.in_(
                [version.id for version in versions]
            )
        )
        .order_by(OfferRight.offer_version_id, OfferRight.right_type)
    )

    rights = sync_environment.execute(rights_statement).all()

    assert len(rights) == 8

    old_rights = [
        right for right in rights
        if right.offer_version_id == versions[0].id
    ]
    new_rights = [
        right for right in rights
        if right.offer_version_id == versions[1].id
    ]

    assert len(old_rights) == 4
    assert len(new_rights) == 4

def test_same_name_with_different_official_ids_creates_distinct_offers(
    sync_environment, monkeypatch
):
    """Deux identifiants officiels différents ne doivent pas être fusionnés."""

    first_offer = deepcopy(TEST_OFFER)
    first_offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-001"
    )

    second_offer = deepcopy(TEST_OFFER)
    second_offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-002"
    )

    run_sync(monkeypatch, [first_offer, second_offer])

    statement = (
        select(Offer.id, Offer.offer_key)
        .where(
            Offer.operator == "YAS",
            Offer.external_id.in_([
                "TEST-F03-001",
                "TEST-F03-002",
            ]),
        )
    )

    offers = sync_environment.execute(statement).all()

    assert len(offers) == 2
    assert offers[0].offer_key != offers[1].offer_key

    for offer in offers:
        versions = sync_environment.execute(
            select(OfferVersion.version_number).where(
                OfferVersion.offer_id == offer.id
            )
        ).scalars().all()

        assert versions == [1]


def test_offer_keys_remain_stable_after_repeated_sync(
    sync_environment, monkeypatch
):
    """Les clés restent identiques après plusieurs synchronisations."""

    first_offer = deepcopy(TEST_OFFER)
    first_offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-STABLE-001"
    )

    second_offer = deepcopy(TEST_OFFER)
    second_offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-STABLE-002"
    )

    offers = [first_offer, second_offer]

    run_sync(monkeypatch, offers)

    statement = (
        select(Offer.external_id, Offer.offer_key)
        .where(
            Offer.operator == "YAS",
            Offer.external_id.in_([
                "TEST-F03-STABLE-001",
                "TEST-F03-STABLE-002",
            ]),
        )
        .order_by(Offer.external_id)
    )

    first_keys = sync_environment.execute(statement).all()

    assert len(first_keys) == 2

    run_sync(monkeypatch, offers)

    second_keys = sync_environment.execute(statement).all()

    assert second_keys == first_keys

    offer_count = sync_environment.execute(
        select(func.count(Offer.id)).where(
            Offer.operator == "YAS",
            Offer.external_id.in_([
                "TEST-F03-STABLE-001",
                "TEST-F03-STABLE-002",
            ]),
        )
    ).scalar_one()

    assert offer_count == 2

    for external_id in [
        "TEST-F03-STABLE-001",
        "TEST-F03-STABLE-002",
    ]:
        version_count = sync_environment.execute(
            select(func.count(OfferVersion.id))
            .join(Offer, Offer.id == OfferVersion.offer_id)
            .where(Offer.external_id == external_id)
        ).scalar_one()

        assert version_count == 1


def test_first_sync_creates_source_tracking(
    sync_environment, monkeypatch
):
    """La première collecte crée le suivi de présence de l'offre."""

    run_sync(monkeypatch, [TEST_OFFER])

    tracking = get_tracking(
        sync_environment,
        TEST_OFFER["name"],
    )

    assert tracking is not None
    assert tracking.consecutive_absences == 0
    assert tracking.last_seen_at is not None
    assert tracking.withdrawal_candidate_at is None
    assert tracking.withdrawal_confirmed_at is None
    assert tracking.last_checked_run_id is not None

def test_offer_reappearance_resets_absences(
    sync_environment, monkeypatch
):
    """Une offre retrouvée dans sa source remet le compteur à zéro."""

    run_sync(monkeypatch, [TEST_OFFER])

    tracking = get_tracking(
        sync_environment,
        TEST_OFFER["name"],
    )

    tracking_id = tracking.id

    # Simuler une absence précédente.
    from sqlalchemy import update

    sync_environment.execute(
        update(OfferSourceTracking)
        .where(OfferSourceTracking.id == tracking_id)
        .values(
            consecutive_absences=1,
            withdrawal_candidate_at=None,
        )
    )

    run_sync(monkeypatch, [TEST_OFFER])

    tracking = get_tracking(
        sync_environment,
        TEST_OFFER["name"],
    )

    assert tracking.consecutive_absences == 0
    assert tracking.withdrawal_candidate_at is None

def test_two_absences_create_withdrawal_candidate(
    sync_environment, monkeypatch
):
    """Deux absences successives déclenchent une candidature au retrait."""

    witness_offer = deepcopy(TEST_OFFER)
    witness_offer["name"] = "TEST F03 - Offre Temoin"
    witness_offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-WITNESS"
    )

    tracked_offer = deepcopy(TEST_OFFER)
    tracked_offer["name"] = "TEST F03 - Offre Suivie"
    tracked_offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-TRACKED"
    )

    # Première collecte : les deux offres sont présentes.
    run_sync(monkeypatch, [tracked_offer, witness_offer])

    # Deuxième collecte : seule l'offre témoin est présente.
    run_sync(monkeypatch, [witness_offer])

    tracking = get_tracking(
        sync_environment,
        tracked_offer["name"],
    )

    assert tracking.consecutive_absences == 1
    assert tracking.withdrawal_candidate_at is None

    # Troisième collecte : l'offre suivie est toujours absente.
    run_sync(monkeypatch, [witness_offer])

    tracking = get_tracking(
        sync_environment,
        tracked_offer["name"],
    )

    assert tracking.consecutive_absences == 2
    assert tracking.withdrawal_candidate_at is not None
    assert tracking.withdrawal_confirmed_at is None

def test_confirmed_withdrawal_is_preserved_on_reappearance(
    monkeypatch,
    sync_environment,
):
    offer = deepcopy(TEST_OFFER)
    offer["name"] = "TEST F03 - Retrait Confirme"
    offer["detail_url"] = (
        "https://www.yas.mg/offre?offer_id=TEST-F03-CONFIRMED"
    )

    # Première collecte : création du suivi.
    run_sync(monkeypatch, [offer])

    tracking = get_tracking(
        sync_environment,
        offer["name"],
    )
    assert tracking is not None

    # Simulation d'une confirmation par un analyste.
    sync_environment.execute(
        update(OfferSourceTracking)
        .where(OfferSourceTracking.id == tracking.id)
        .values(withdrawal_confirmed_at=func.now())
    )

    # L'offre réapparaît lors d'une nouvelle collecte.
    run_sync(monkeypatch, [offer])

    tracking = get_tracking(
        sync_environment,
        offer["name"],
    )

    assert tracking.consecutive_absences == 0
    assert tracking.withdrawal_confirmed_at is not None