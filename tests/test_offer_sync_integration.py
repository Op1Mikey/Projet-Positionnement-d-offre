from copy import deepcopy

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session as SQLAlchemySession, selectinload
from decimal import Decimal

import app.database.import_offers as sync_module
from app.database.import_offers import generate_hash
from app.database.connection import engine
from app.api.main import (
    serialize_offer,
    get_new_offers
)
from app.database.import_offers import (
    extract_external_id,
    find_existing_offer,
    generate_hash,
)
from app.database.models import (
    Offer,
    OfferVersion,
    OfferRight,
    Source,
    Observation,
    OfferSourceTracking,
    OfferManualOverride,
)
from types import SimpleNamespace
from unittest.mock import Mock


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
            OfferVersion.valid_from,
            OfferVersion.valid_until,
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

def test_manual_offer_is_reconciled_with_official_collection(
    sync_environment, monkeypatch
):
    """Une offre manuelle est reconnue sans créer de doublon."""

    manual_name = "TEST F03 - Offre Manuelle Reconnue"

    # 1. Créer une offre manuellement, sans identifiant officiel.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        offer = Offer(
            operator="YAS",
            offer_key="manual-test-reconciliation",
            external_id=None,
            created_manually=True,
            category="internet",
            family="data",
            is_active=True,
        )

        db.add(offer)
        db.flush()

        db.add(
            OfferVersion(
                offer_id=offer.id,
                version_number=1,
                observation_id=None,
                offer_name=manual_name,
                price=1000,
                currency="Ar",
            )
        )

        db.commit()

    # 2. La collecte officielle retrouve cette même offre.
    official_offer = {
        **TEST_OFFER,
        "name": manual_name,
        "price_ariary": 100,
        "detail_url": (
            "https://www.yas.mg/offre?offer_id=TEST-F03-MANUAL"
        ),
    }

    run_sync(monkeypatch, [official_offer])

    # 3. Vérifier qu'il n'existe toujours qu'une seule offre.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        offers = db.scalars(
            select(Offer)
            .options(selectinload(Offer.versions))
            .where(
                Offer.operator == "YAS",
                Offer.offer_key == "manual-test-reconciliation",
            )
        ).all()

        assert len(offers) == 1

        offer = offers[0]

        # L'identifiant officiel doit être rattaché.
        assert offer.external_id == "TEST-F03-MANUAL"

        # La provenance manuelle doit être conservée.
        assert offer.created_manually is True

        # L'ancienne version est conservée et la nouvelle est créée.
        assert len(offer.versions) == 2

        versions = sorted(
            offer.versions,
            key=lambda version: version.version_number,
        )

        assert versions[0].version_number == 1
        assert float(versions[0].price) == 1000.0

        assert versions[1].version_number == 2
        assert float(versions[1].price) == 100.0

        # Le suivi de collecte doit exister.
        tracking = db.scalar(
            select(OfferSourceTracking).where(
                OfferSourceTracking.offer_id == offer.id
            )
        )

        assert tracking is not None
        assert tracking.last_seen_at is not None

def test_ambiguous_manual_offers_are_not_reconciled(
    sync_environment, monkeypatch
):
    """Deux offres manuelles homonymes ne doivent pas être fusionnées."""

    manual_name = "TEST F03 - Offre Ambigue"

    # 1. Créer deux offres manuelles portant le même nom.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        for index in range(2):
            offer = Offer(
                operator="YAS",
                offer_key=f"manual-test-ambiguous-{index}",
                external_id=None,
                created_manually=True,
                category="internet",
                family="data",
                is_active=True,
            )

            db.add(offer)
            db.flush()

            db.add(
                OfferVersion(
                    offer_id=offer.id,
                    version_number=1,
                    observation_id=None,
                    offer_name=manual_name,
                    price=1000,
                    currency="Ar",
                )
            )

        db.commit()

    # 2. Lancer une collecte officielle avec ce même nom.
    official_offer = {
        **TEST_OFFER,
        "name": manual_name,
        "detail_url": (
            "https://www.yas.mg/offre?offer_id=TEST-F03-AMBIGUOUS"
        ),
    }

    run_sync(monkeypatch, [official_offer])

    # 3. Vérifier qu'aucune offre manuelle n'a été choisie.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        manual_offers = db.scalars(
            select(Offer)
            .options(selectinload(Offer.versions))
            .where(
                Offer.operator == "YAS",
                Offer.offer_key.in_([
                    "manual-test-ambiguous-0",
                    "manual-test-ambiguous-1",
                ]),
            )
        ).all()

        assert len(manual_offers) == 2

        for offer in manual_offers:
            assert offer.external_id is None
            assert len(offer.versions) == 1
            assert offer.created_manually is True

        # La collecte ne doit pas rattacher l'identifiant
        # à l'une des deux offres ambiguës.
        assert all(
            offer.external_id != "TEST-F03-AMBIGUOUS"
            for offer in manual_offers
        )

def test_existing_official_id_does_not_merge_manual_offer(
    sync_environment, monkeypatch
):
    """Un identifiant officiel existant ne doit pas être attribué à une offre manuelle."""

    manual_name = "TEST F03 - Offre Collision"
    official_id = "TEST-F03-COLLISION"

    # 1. Créer une offre officielle possédant déjà cet identifiant.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        official_offer = Offer(
            operator="YAS",
            offer_key="official-test-collision",
            external_id=official_id,
            created_manually=False,
            category="internet",
            family="data",
            is_active=True,
        )

        db.add(official_offer)
        db.flush()

        db.add(
            OfferVersion(
                offer_id=official_offer.id,
                version_number=1,
                observation_id=None,
                offer_name="Ancienne offre officielle",
                price=2000,
                currency="Ar",
            )
        )

        # 2. Créer une offre manuelle portant le nom
        # que la collecte officielle va transmettre.
        manual_offer = Offer(
            operator="YAS",
            offer_key="manual-test-collision",
            external_id=None,
            created_manually=True,
            category="internet",
            family="data",
            is_active=True,
        )

        db.add(manual_offer)
        db.flush()

        db.add(
            OfferVersion(
                offer_id=manual_offer.id,
                version_number=1,
                observation_id=None,
                offer_name=manual_name,
                price=1000,
                currency="Ar",
            )
        )

        db.commit()

    # 3. La collecte transmet le même identifiant officiel,
    # mais avec le nom de l'offre manuelle.
    incoming_offer = {
        **TEST_OFFER,
        "name": manual_name,
        "price_ariary": 100,
        "detail_url": (
            f"https://www.yas.mg/offre?offer_id={official_id}"
        ),
    }

    run_sync(monkeypatch, [incoming_offer])

    # 4. Vérifier que les deux offres restent indépendantes.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        official = db.scalar(
            select(Offer)
            .options(selectinload(Offer.versions))
            .where(Offer.offer_key == "official-test-collision")
        )

        manual = db.scalar(
            select(Offer)
            .options(selectinload(Offer.versions))
            .where(Offer.offer_key == "manual-test-collision")
        )

        assert official is not None
        assert manual is not None

        # L'identifiant officiel reste sur l'offre officielle.
        assert official.external_id == official_id

        # L'offre manuelle reste indépendante.
        assert manual.external_id is None
        assert manual.created_manually is True

        # L'offre officielle reçoit une nouvelle version.
        assert len(official.versions) == 2

        official_versions = sorted(
            official.versions,
            key=lambda version: version.version_number,
        )

        assert official_versions[0].offer_name == "Ancienne offre officielle"
        assert official_versions[1].offer_name == manual_name
        assert float(official_versions[1].price) == 100.0

        # L'offre manuelle n'est ni modifiée ni fusionnée.
        assert len(manual.versions) == 1
        assert manual.versions[0].offer_name == manual_name
        assert float(manual.versions[0].price) == 1000.0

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
        ("valid_from", "2026-12-01T00:00:00+03:00"),
        ("valid_until", "2027-01-31T23:59:59+03:00"),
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

    elif field == "valid_from":
        assert versions[0].valid_from is None
        assert (
            versions[1].valid_from.isoformat()
            == "2026-12-01T00:00:00+03:00"
        )

    elif field == "valid_until":
        assert versions[0].valid_until is None
        assert (
            versions[1].valid_until.isoformat()
            == "2027-01-31T23:59:59+03:00"
        )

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

def test_generate_hash_is_stable():
    """La génération du hash doit être stable malgré l'ordre des clés."""

    first_data = {
        "operator": "YAS",
        "name": "First Premium",
        "price": 500,
    }

    second_data = {
        "price": 500,
        "name": "First Premium",
        "operator": "YAS",
    }

    assert generate_hash(first_data) == generate_hash(second_data)

@pytest.mark.parametrize(
    "offer_data, operator, expected",
    [
        (
            {"detail_url": "https://yas.mg/offer?offer_id=4130"},
            "YAS",
            "4130",
        ),
        (
            {"detail_url": "https://yas.mg/offer"},
            "YAS",
            None,
        ),
        (
            {"orange_details": {"id": 123}},
            "ORANGE",
            "123",
        ),
        (
            {"orange_details": {"id": None}},
            "ORANGE",
            None,
        ),
        (
            {"orange_details": "invalid"},
            "ORANGE",
            None,
        ),
        (
            {"detail_url": "https://airtel.mg/offer?id=123"},
            "AIRTEL",
            None,
        ),
    ],
)
def test_extract_external_id(offer_data, operator, expected):
    """Vérifie l'extraction des identifiants officiels par opérateur."""

    assert extract_external_id(offer_data, operator) == expected

def test_find_existing_offer_returns_none_without_name():
    """Une offre sans nom ne peut pas être recherchée."""

    session = Mock()

    result = find_existing_offer(
        session,
        {"price_ariary": 500},
        "YAS",
    )

    assert result is None
    session.scalar.assert_not_called()
    session.scalars.assert_not_called()


def test_find_existing_offer_matches_normalized_name():
    """La recherche ignore les accents, la casse et les différences de format."""

    existing_offer = SimpleNamespace(
        external_id=None,
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="Forfait ÉTÉ + 500",
            )
        ],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        existing_offer
    ]

    result = find_existing_offer(
        session,
        {"name": "forfait ete plus 500"},
        "YAS",
    )

    assert result is existing_offer
    session.scalars.assert_called_once()

def test_find_existing_offer_does_not_choose_ambiguous_match():
    """Une correspondance ambiguë ne doit pas être sélectionnée."""

    official_offer = SimpleNamespace(
        external_id="4130",
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="First Premium",
            )
        ],
    )

    unofficial_offer = SimpleNamespace(
        external_id=None,
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="First Premium",
            )
        ],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        unofficial_offer,
        official_offer,
    ]

    result = find_existing_offer(
        session,
        {"name": "First Premium"},
        "YAS",
    )

    assert result is None


def test_find_existing_offer_returns_none_for_multiple_unofficial_matches():
    """Plusieurs correspondances sans identifiant officiel sont ambiguës."""

    first_offer = SimpleNamespace(
        external_id=None,
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="First Premium",
            )
        ],
    )

    second_offer = SimpleNamespace(
        external_id=None,
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="First Premium",
            )
        ],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        first_offer,
        second_offer,
    ]

    result = find_existing_offer(
        session,
        {"name": "First Premium"},
        "YAS",
    )

    assert result is None


def test_find_existing_offer_returns_none_for_multiple_official_matches():
    """Plusieurs correspondances officielles ne doivent pas être choisies arbitrairement."""

    first_offer = SimpleNamespace(
        external_id="4130",
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="First Premium",
            )
        ],
    )

    second_offer = SimpleNamespace(
        external_id="4131",
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="First Premium",
            )
        ],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        first_offer,
        second_offer,
    ]

    result = find_existing_offer(
        session,
        {"name": "First Premium"},
        "YAS",
    )

    assert result is None

def test_find_existing_offer_ignores_offer_without_versions():
    """Une offre sans version ne doit pas être considérée comme correspondante."""

    existing_offer = SimpleNamespace(
        external_id=None,
        versions=[],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        existing_offer
    ]

    result = find_existing_offer(
        session,
        {"name": "First Premium"},
        "YAS",
    )

    assert result is None


def test_find_existing_offer_ignores_version_without_name():
    """Une version sans nom ne doit pas être considérée comme correspondante."""

    existing_offer = SimpleNamespace(
        external_id=None,
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name=None,
            )
        ],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        existing_offer
    ]

    result = find_existing_offer(
        session,
        {"name": "First Premium"},
        "YAS",
    )

    assert result is None


def test_find_existing_offer_searches_by_external_id():
    """La recherche utilise prioritairement l'identifiant officiel."""

    existing_offer = SimpleNamespace(id=42)

    session = Mock()
    session.scalar.return_value = existing_offer

    result = find_existing_offer(
        session,
        {
            "name": "First Premium",
            "detail_url": "https://yas.mg/offer?offer_id=4130",
        },
        "YAS",
    )

    assert result is existing_offer
    session.scalar.assert_called_once()
    session.scalars.assert_not_called()


def test_find_existing_offer_returns_none_without_match():
    """Aucune correspondance ne doit retourner None."""

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = []

    result = find_existing_offer(
        session,
        {"name": "Offre inexistante"},
        "YAS",
    )

    assert result is None


def test_find_existing_offer_returns_single_unofficial_match():
    """Une seule correspondance sans identifiant officiel est retenue."""

    existing_offer = SimpleNamespace(
        external_id=None,
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="First Premium",
            )
        ],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        existing_offer
    ]

    result = find_existing_offer(
        session,
        {"name": "First Premium"},
        "YAS",
    )

    assert result is existing_offer


def test_find_existing_offer_uses_latest_version_name():
    """La recherche utilise le nom de la version la plus récente."""

    existing_offer = SimpleNamespace(
        external_id=None,
        versions=[
            SimpleNamespace(
                version_number=1,
                offer_name="Ancien Forfait",
            ),
            SimpleNamespace(
                version_number=2,
                offer_name="Nouveau Forfait",
            ),
        ],
    )

    session = Mock()
    session.scalars.return_value.unique.return_value.all.return_value = [
        existing_offer
    ]

    result = find_existing_offer(
        session,
        {"name": "Nouveau Forfait"},
        "YAS",
    )

    assert result is existing_offer

@pytest.mark.parametrize(
    "invalid_validity",
    ["invalid", None, [], {}],
)
def test_create_offer_version_rejects_invalid_validity(
    invalid_validity,
):
    """Une validité non numérique doit être enregistrée comme None."""

    offer = SimpleNamespace(
        id=1,
        versions=[],
    )
    observation = SimpleNamespace(id=1)

    session = Mock()

    offer_data = {
        "name": "TEST Validité",
        "validity": {
            "value": invalid_validity,
            "unit": "days",
        },
    }

    version = sync_module.create_offer_version(
        session,
        offer,
        observation,
        offer_data,
    )

    assert version.validity_value is None
    assert version.validity_unit == "days"
    session.add.assert_called_once_with(version)
    session.flush.assert_called_once()


def test_create_offer_version_converts_string_benefits():
    """Une chaîne d'avantages doit être convertie en description."""

    offer = SimpleNamespace(
        id=1,
        versions=[],
    )
    observation = SimpleNamespace(id=1)

    session = Mock()

    offer_data = {
        "name": "TEST Avantages",
        "benefits": "Bonus appels gratuits",
    }

    version = sync_module.create_offer_version(
        session,
        offer,
        observation,
        offer_data,
    )

    assert version.description == "Bonus appels gratuits"
    assert version.version_number == 1
    session.add.assert_called_once_with(version)
    session.flush.assert_called_once()

@pytest.mark.parametrize(
    "orange_details, expected_active",
    [
        (None, True),
        ({}, True),
        ({"is_active": False}, False),
        ({"is_active": True}, True),
    ],
)
def test_update_offer_metadata_handles_orange_status(
    orange_details,
    expected_active,
):
    """Vérifie la gestion du statut actif des offres Orange."""

    offer = SimpleNamespace(
        category=None,
        family=None,
        subcategory=None,
        is_active=True,
    )

    offer_data = {
        "operator": "ORANGE",
        "category": "internet",
        "subcategory": "forfait",
        "orange_details": orange_details,
    }

    sync_module.update_offer_metadata(offer, offer_data)

    assert offer.category == "internet"
    assert offer.family == "data"
    assert offer.subcategory == "forfait"
    assert offer.is_active is expected_active


def test_update_offer_metadata_ignores_non_dict_orange_details():
    """Un orange_details non dictionnaire ne modifie pas le statut."""

    offer = SimpleNamespace(
        category=None,
        family=None,
        subcategory=None,
        is_active=False,
    )

    offer_data = {
        "operator": "ORANGE",
        "category": "mixte",
        "subcategory": "combo",
        "orange_details": "invalid",
    }

    sync_module.update_offer_metadata(offer, offer_data)

    assert offer.category == "mixte"
    assert offer.family == "mixte"
    assert offer.subcategory == "combo"
    assert offer.is_active is False

@pytest.mark.parametrize(
    "status",
    ["failed", "partial"],
)
def test_detect_absent_offers_ignores_unsuccessful_collection(status):
    """Une collecte non réussie ne doit pas détecter les absences."""

    session = Mock()
    session.scalars.side_effect = AssertionError(
        "Aucune requête ne doit être exécutée."
    )

    source = SimpleNamespace(id=1)
    collection_run = SimpleNamespace(
        id=10,
        status=status,
    )

    sync_module.detect_absent_offers(
        session,
        source,
        collection_run,
        None,
    )

    session.scalars.assert_not_called()

def test_create_rights_adds_call_credit():
    """Un crédit d'appel valide doit créer un droit en Ariary."""

    version = SimpleNamespace(rights=[])

    offer_data = {
        "call_credit_ariary": 500,
    }

    sync_module.create_rights(version, offer_data)

    assert len(version.rights) == 1

    right = version.rights[0]

    assert right.right_type == "calls"
    assert right.quantity == 500
    assert right.unit == "Ar"
    assert right.description == "Crédit d'appel"

def test_create_rights_converts_string_benefit():
    """Un avantage textuel unique doit être enregistré comme droit."""

    version = SimpleNamespace(rights=[])

    offer_data = {
        "benefits": "Bonus Internet gratuit",
    }

    sync_module.create_rights(version, offer_data)

    assert len(version.rights) == 1

    right = version.rights[0]

    assert right.right_type == "other"
    assert right.quantity is None
    assert right.unit is None
    assert right.description == "Bonus Internet gratuit"

def test_commercial_signature_handles_invalid_validity_and_empty_channel():
    """Une validité invalide et un canal vide doivent être normalisés."""

    offer_data = {
        "price_ariary": 500,
        "validity": {
            "value": "invalide",
            "unit": "jours",
        },
        "channel": "   ",
        "activation_code": "*123#",
    }

    signature = sync_module.commercial_signature_from_data(offer_data)

    assert signature[0] == Decimal("500")
    assert signature[1] == "Ar"
    assert signature[2] is None
    assert signature[3] == "jours"
    assert signature[4] is None
    assert signature[5] == "*123#"
    assert signature[6] is None
    assert signature[7] is None
    assert signature[8] == ()

def test_commercial_signature_from_version_uses_observation_activation_code():
    """Le code d'activation est récupéré depuis l'observation si nécessaire."""

    observation = SimpleNamespace(
        raw_payload={
            "activation_code": "*123#",
        }
    )

    version = SimpleNamespace(
        rights=[],
        activation_code=None,
        observation=observation,
        price=500,
        currency="Ar",
        validity_value=7,
        validity_unit="jours",
        channel="USSD",
    )

    signature = sync_module.commercial_signature_from_version(version)

    assert signature[0] == Decimal("500")
    assert signature[1] == "Ar"
    assert signature[2] == Decimal("7")
    assert signature[3] == "jours"
    assert signature[4] == "USSD"
    assert signature[5] == "*123#"
    assert signature[6] is None
    assert signature[7] is None
    assert signature[8] == ()

def test_commercial_signature_from_version_keeps_activation_code_without_observation():
    """Le code d'activation de la version est conservé sans observation."""

    version = SimpleNamespace(
        rights=[],
        activation_code="*456#",
        observation=None,
        price=1000,
        currency="Ar",
        validity_value=30,
        validity_unit="jours",
        channel="USSD",
    )

    signature = sync_module.commercial_signature_from_version(version)

    assert signature[5] == "*456#"

def test_import_offers_rejects_unknown_operator(monkeypatch):
    """Un opérateur inconnu doit être refusé avant l'import."""

    offers = [
        {
            "operator": "UNKNOWN",
            "name": "Offre de test",
        }
    ]

    monkeypatch.setattr(
        sync_module,
        "load_offers",
        lambda: offers,
    )
    monkeypatch.setattr(
        sync_module,
        "validate_pipeline_statuses",
        lambda _offers: None,
    )

    with pytest.raises(ValueError, match="Opérateur inconnu"):
        sync_module.import_offers()


def test_import_offers_rejects_offer_without_name(monkeypatch):
    """Une offre sans nom doit être refusée avant l'import."""

    offers = [
        {
            "operator": "YAS",
            "name": "",
        }
    ]

    monkeypatch.setattr(
        sync_module,
        "load_offers",
        lambda: offers,
    )
    monkeypatch.setattr(
        sync_module,
        "validate_pipeline_statuses",
        lambda _offers: None,
    )

    with pytest.raises(ValueError, match="ne possède pas de nom"):
        sync_module.import_offers()


def test_manual_override_remains_prioritary_after_sync(
    sync_environment, monkeypatch
):
    """Une correction manuelle reste prioritaire après une nouvelle collecte."""

    first_offer = deepcopy(TEST_OFFER)

    modified_offer = deepcopy(TEST_OFFER)
    modified_offer["price_ariary"] = 200
    modified_offer["internet_mb"] = 2048

    # 1. Première synchronisation.
    run_sync(monkeypatch, [first_offer])

    # 2. Création d'une correction manuelle.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        offer = db.scalar(
            select(Offer)
            .join(Offer.versions)
            .where(
                Offer.operator == "YAS",
                OfferVersion.offer_name == TEST_OFFER["name"],
            )
            .distinct()
        )

        assert offer is not None

        offer.manual_override = OfferManualOverride(
            override_values={
                "price_ariary": 500,
                "internet_mb": 4096,
            },
            updated_by="admin",
            reason="Test de priorité après synchronisation",
        )

        db.commit()

    # 3. Nouvelle collecte avec des données commerciales différentes.
    run_sync(monkeypatch, [modified_offer])

    # 4. Vérification de la persistance et de la sérialisation.
    with SQLAlchemySession(
        bind=sync_environment,
        join_transaction_mode="create_savepoint",
    ) as db:
        offer = db.scalar(
            select(Offer)
            .options(
                selectinload(Offer.versions).selectinload(
                    OfferVersion.observation
                ),
                selectinload(Offer.versions).selectinload(
                    OfferVersion.rights
                ),
                selectinload(Offer.manual_override),
            )
            .join(Offer.versions)
            .where(
                Offer.operator == "YAS",
                OfferVersion.offer_name == TEST_OFFER["name"],
            )
            .distinct()
        )

        assert offer is not None
        assert offer.manual_override is not None

        # La nouvelle version collectée doit bien exister.
        assert len(offer.versions) == 2

        latest_version = max(
            offer.versions,
            key=lambda version: version.version_number,
        )

        assert float(latest_version.price) == 200.0
        assert float(latest_version.rights[0].quantity) == 2048.0

        # La correction manuelle doit rester enregistrée.
        assert offer.manual_override.override_values == {
            "price_ariary": 500,
            "internet_mb": 4096,
        }

        # Les valeurs affichées doivent rester celles de la correction.
        result = serialize_offer(offer)

        assert result["price_ariary"] == 500
        assert result["internet_mb"] == 4096

        # Les métriques doivent être recalculées avec les valeurs corrigées.
        assert (
            result["calculated_metrics"]["price_per_go_ariary"]
            == 122.07
        )

def test_new_offers_are_counted_once(sync_environment, monkeypatch):
    """Ni le premier import ni les re-collectes ne gonflent le compteur."""

    first = {
        **TEST_OFFER,
        "name": "TEST - Offre initiale",
        "source_url": "https://example.test/nouvelles-offres",
    }
    second = {**first, "name": "TEST - Offre suivante"}

    def new_ids():
        with SQLAlchemySession(
            bind=sync_environment,
            join_transaction_mode="create_savepoint",
        ) as db:
            return {item["id"] for item in get_new_offers(db)["offers"]}

    before = new_ids()

    run_sync(monkeypatch, [first])
    assert new_ids() == before

    run_sync(monkeypatch, [first, second])
    after = new_ids()
    assert len(after - before) == 1

    run_sync(monkeypatch, [first, second])
    assert new_ids() == after
