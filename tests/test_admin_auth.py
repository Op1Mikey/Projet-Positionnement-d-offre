import pytest
from types import SimpleNamespace
from fastapi.testclient import TestClient
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pwdlib import PasswordHash

from app.api.main import app, serialize_offer
from app.api.admin_auth import require_admin
from app.api.admin_routes import (
    validate_override_values,
    normalize_offer_name,
    find_similar_offer,
)
from sqlalchemy.orm import Session as SQLAlchemySession

from app.database.connection import engine, get_db
from app.database.models import Offer, OfferVersion, OfferRight


client = TestClient(app)

@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Yellow 200", "yellow 200"),
        ("YELLOW 200", "yellow 200"),
        ("Yéllow-200", "yellow 200"),
        ("Yellow+200", "yellow plus 200"),
        ("  Yellow   200  ", "yellow 200"),
    ],
)
def test_normalize_offer_name(name, expected):
    assert normalize_offer_name(name) == expected


def test_find_similar_offer_detects_identical_name():
    version = SimpleNamespace(
        version_number=1,
        offer_name="Yellow 200",
    )
    offer = SimpleNamespace(
        id=100,
        operator="YAS",
        is_active=True,
        versions=[version],
    )

    class FakeQuery:
        def filter(self, *args):
            return self

        def all(self):
            return [offer]

    class FakeDB:
        def query(self, model):
            return FakeQuery()

    result = find_similar_offer(
        FakeDB(),
        "YAS",
        "YELLOW-200",
    )

    assert result is not None
    assert result["exact"] is True
    assert result["offer"].id == 100


def test_find_similar_offer_detects_close_name():
    version = SimpleNamespace(
        version_number=1,
        offer_name="Internet 1000 Mo",
    )
    offer = SimpleNamespace(
        id=101,
        operator="YAS",
        is_active=True,
        versions=[version],
    )

    class FakeQuery:
        def filter(self, *args):
            return self

        def all(self):
            return [offer]

    class FakeDB:
        def query(self, model):
            return FakeQuery()

    result = find_similar_offer(
        FakeDB(),
        "YAS",
        "Internet 1000Mo",
    )

    assert result is not None
    assert result["exact"] is False

@pytest.fixture
def admin_db_environment():
    """Fournit une base isolée et annule les changements après le test."""

    if engine.url.database != "veille_telecom_test":
        pytest.fail(
            "Sécurité : les tests API doivent utiliser "
            "veille_telecom_test."
        )

    with engine.connect() as connection:
        transaction = connection.begin()

        def test_session():
            return SQLAlchemySession(
                bind=connection,
                join_transaction_mode="create_savepoint",
            )

        def override_get_db():
            db = test_session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

        yield connection

        app.dependency_overrides.pop(get_db, None)
        transaction.rollback()

def configure_admin(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv(
        "ADMIN_PASSWORD_HASH",
        PasswordHash.recommended().hash("MotDePasseTresSolide!2026")
    )
    monkeypatch.setenv(
        "ADMIN_TOKEN_SECRET",
        "secret-de-test-assez-long-pour-depasser-32-caracteres"
    )


def test_admin_login_returns_bearer_token(monkeypatch):
    configure_admin(monkeypatch)

    response = client.post(
        "/auth/login",
        json={
            "username": "admin",
            "password": "MotDePasseTresSolide!2026",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["username"] == "admin"
    assert data["expires_in"] == 45 * 60
    assert data["access_token"]


def test_admin_login_rejects_wrong_password(monkeypatch):
    configure_admin(monkeypatch)

    response = client.post(
        "/auth/login",
        json={"username": "admin", "password": "incorrect"},
    )

    assert response.status_code == 401


def test_admin_login_requires_configuration(monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD_HASH", raising=False)
    monkeypatch.delenv("ADMIN_TOKEN_SECRET", raising=False)

    response = client.post(
        "/auth/login",
        json={"username": "admin", "password": "secret"},
    )

    assert response.status_code == 503


def test_require_admin_accepts_valid_token(monkeypatch):
    configure_admin(monkeypatch)

    login_response = client.post(
        "/auth/login",
        json={
            "username": "admin",
            "password": "MotDePasseTresSolide!2026",
        },
    )
    token = login_response.json()["access_token"]

    username = require_admin(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    )

    assert username == "admin"


def test_require_admin_rejects_missing_token():
    with pytest.raises(HTTPException) as error:
        require_admin(None)

    assert error.value.status_code == 401


def test_admin_write_endpoint_requires_authentication():
    response = client.put(
        "/admin/offers/1/override",
        json={"values": {"name": "Nouvelle offre"}},
    )

    assert response.status_code == 401

def get_admin_headers(monkeypatch):
    """Prépare un jeton administrateur pour les tests API."""

    configure_admin(monkeypatch)

    response = client.post(
        "/auth/login",
        json={
            "username": "admin",
            "password": "MotDePasseTresSolide!2026",
        },
    )

    assert response.status_code == 200

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


def test_manual_offer_creation_requires_authentication():
    """La création d'une offre doit être protégée."""

    response = client.post(
        "/admin/offers",
        json={
            "operator": "YAS",
            "name": "Offre de test",
            "category": "internet",
            "price_ariary": 1000,
        },
    )

    assert response.status_code == 401

@pytest.mark.parametrize(
    "payload",
    [
        {
            "operator": "UNKNOWN",
            "name": "Offre test",
            "category": "internet",
            "price_ariary": 1500,
        },
        {
            "operator": "YAS",
            "name": "Offre test",
            "category": "invalide",
            "price_ariary": 1500,
        },
        {
            "operator": "YAS",
            "name": "",
            "category": "internet",
            "price_ariary": 1500,
        },
        {
            "operator": "YAS",
            "name": "   ",
            "category": "internet",
            "price_ariary": 1500,
        },
        {
            "operator": "YAS",
            "name": "Offre test",
            "category": "internet",
            "price_ariary": -100,
        },
        {
            "operator": "YAS",
            "name": "Offre test",
            "category": "internet",
            "price_ariary": 1500,
            "internet_mb": -500,
        },
    ],
)
def test_manual_offer_creation_rejects_invalid_data(
    monkeypatch,
    payload,
):
    """Les données invalides sont rejetées lors de la création."""

    headers = get_admin_headers(monkeypatch)

    response = client.post(
        "/admin/offers",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 422

def test_override_validation_accepts_supported_fields():
    validate_override_values({
        "name": "Forfait corrigé",
        "price_ariary": 5000,
        "category": "internet",
        "family": "data",
        "internet_mb": 2048,
        "sms": {"all_networks": 10},
        "benefits": ["Accès réseaux sociaux"],
    })


@pytest.mark.parametrize(
    "values",
    [
        {"operator": "YAS"},
        {"external_id": "12345"},
        {"category": "categorie_inconnue"},
        {"family": "famille_inconnue"},
        {"price_ariary": -100},
        {"internet_mb": -1},
        {"sms": {"all_networks": -2}},
        {"price_ariary": float("nan")},
        {"price_ariary": float("inf")},
        {"price_ariary": float("-inf")},
        {"internet_mb": float("nan")},
        {"internet_mb": float("inf")},
        {"calls_minutes": float("nan")},
        {"call_credit_ariary": float("inf")},
        {"validity": {"value": float("nan"), "unit": "jours"}},
        {"validity": {"value": float("inf"), "unit": "jours"}},
        {"sms": {"all_networks": float("nan")}},
        {"sms": {"same_network": float("inf")}},
        {"benefits": "un texte au lieu d'une liste"},
    ],
)
def test_override_validation_rejects_invalid_fields(values):
    with pytest.raises(HTTPException) as error:
        validate_override_values(values)

    assert error.value.status_code == 422



def test_restore_endpoint_requires_authentication():
    response = client.post(
        "/admin/offers/1/override/restore",
        json={"reason": "Test"},
    )

    assert response.status_code == 401


def test_serialize_offer_applies_manual_values_and_recalculates_metrics():
    version = SimpleNamespace(
        version_number=1,
        id=1,
        observation=None,
        offer_name="Nom collecté",
        price=1000,
        validity_value=7,
        validity_unit="jours",
        activation_code=None,
        description="Description collectée",
        rights=[],
    )
    offer = SimpleNamespace(
        id=10,
        operator="YAS",
        category="internet",
        family="data",
        subcategory=None,
        versions=[version],
        manual_override=SimpleNamespace(
            override_values={
                "name": "Nom corrigé",
                "price_ariary": 2000,
                "internet_mb": 1000,
                "category": "mixte",
            }
        ),
    )

    result = serialize_offer(offer)

    assert result["name"] == "Nom corrigé"
    assert result["category"] == "mixte"
    assert result["price_ariary"] == 2000
    assert result["calculated_metrics"]["price_per_go_ariary"] == 2000

def test_manual_offer_creation_succeeds(
    monkeypatch,
    admin_db_environment,
):
    """Une offre manuelle est créée avec sa version et ses droits."""

    headers = get_admin_headers(monkeypatch)

    payload = {
        "operator": "YAS",
        "name": "TEST F03 - Offre manuelle API",
        "category": "internet",
        "price_ariary": 1500,
        "internet_mb": 2048,
        "validity": {
            "value": 7,
            "unit": "days",
        },
        "description": "Offre créée pour tester l'API.",
        "activation_code": "*123#",
        "channel": "USSD",
        "benefits": ["Bonus test"],
    }

    response = client.post(
        "/admin/offers",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["message"] == "Offre créée avec succès."
    assert data["operator"] == "YAS"
    assert data["name"] == "TEST F03 - Offre manuelle API"
    assert data["created_manually"] is True
    assert data["version_number"] == 1
    db = SQLAlchemySession(
        bind=admin_db_environment,
        join_transaction_mode="create_savepoint",
    )

    try:
        offer = (
            db.query(Offer)
            .filter(Offer.id == data["offer_id"])
            .one_or_none()
        )

        assert offer is not None
        assert offer.operator == "YAS"
        assert offer.created_manually is True
        assert offer.is_active is True

        version = (
            db.query(OfferVersion)
            .filter(OfferVersion.offer_id == offer.id)
            .one_or_none()
        )

        assert version is not None
        assert version.version_number == 1
        assert version.offer_name == "TEST F03 - Offre manuelle API"
        assert float(version.price) == 1500
        assert version.validity_value == 7
        assert version.validity_unit == "days"

        rights = (
            db.query(OfferRight)
            .filter(OfferRight.offer_version_id == version.id)
            .all()
        )

        internet_right = next(
            (
                right
                for right in rights
                if right.right_type == "internet"
            ),
            None,
        )

        assert internet_right is not None
        assert float(internet_right.quantity) == 2048
        assert internet_right.unit == "MB"

        bonus_right = next(
            (
                right
                for right in rights
                if right.right_type == "other"
                and right.description == "Bonus test"
            ),
            None,
        )

        assert bonus_right is not None

    finally:
        db.close()

def test_manual_offer_creation_rejects_exact_duplicate(
    monkeypatch,
    admin_db_environment,
):
    """Une offre portant exactement le même nom est refusée."""

    headers = get_admin_headers(monkeypatch)

    payload = {
        "operator": "YAS",
        "name": "TEST F03 - Anti doublon exact",
        "category": "internet",
        "price_ariary": 1500,
        "validity": {
            "value": 7,
            "unit": "days",
        },
        "internet_mb": 2048,
    }

    first_response = client.post(
        "/admin/offers",
        json=payload,
        headers=headers,
    )

    assert first_response.status_code == 201, first_response.json()

    second_response = client.post(
        "/admin/offers",
        json=payload,
        headers=headers,
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"]["code"] == "EXACT_DUPLICATE"


def test_manual_offer_creation_requires_similar_name_confirmation(
    monkeypatch,
    admin_db_environment,
):
    """Un nom très proche nécessite une confirmation explicite."""

    headers = get_admin_headers(monkeypatch)

    payload = {
        "operator": "YAS",
        "name": "TEST F03 - Internet 1000 Mo",
        "category": "internet",
        "price_ariary": 1500,
        "validity": {
            "value": 7,
            "unit": "days",
        },
        "internet_mb": 2048,
    }

    first_response = client.post(
        "/admin/offers",
        json=payload,
        headers=headers,
    )

    assert first_response.status_code == 201

    similar_payload = {
        **payload,
        "name": "TEST F03 - Internet 1000 Mo Plus",
    }

    second_response = client.post(
        "/admin/offers",
        json=similar_payload,
        headers=headers,
    )

    assert second_response.status_code == 409
    assert (
        second_response.json()["detail"]["code"]
        == "SIMILAR_NAME_CONFIRMATION_REQUIRED"
    )


def test_manual_offer_creation_accepts_confirmed_similar_name(
    monkeypatch,
    admin_db_environment,
):
    """La création d'un nom proche est possible après confirmation."""

    headers = get_admin_headers(monkeypatch)

    payload = {
        "operator": "YAS",
        "name": "TEST F03 - Internet 1000 Mo",
        "category": "internet",
        "price_ariary": 1500,
        "validity": {
            "value": 7,
            "unit": "days",
        },
        "internet_mb": 2048,
    }

    first_response = client.post(
        "/admin/offers",
        json=payload,
        headers=headers,
    )

    assert first_response.status_code == 201

    similar_payload = {
        **payload,
        "name": "TEST F03 - Internet 1000 Mo Plus",
        "confirm_similar_name": True,
    }

    second_response = client.post(
        "/admin/offers",
        json=similar_payload,
        headers=headers,
    )

    assert second_response.status_code == 201
    assert second_response.json()["name"] == (
        "TEST F03 - Internet 1000 Mo Plus"
    )

def test_get_manual_offers_count(
    monkeypatch,
    admin_db_environment,
):
    """Retourne le nombre d'offres créées manuellement."""

    headers = get_admin_headers(monkeypatch)

    initial_response = client.get(
        "/admin/offers/manual",
        headers=headers,
        )
    assert initial_response.status_code == 200
    initial_count = initial_response.json()["total"]

    create_response = client.post(
        "/admin/offers",
        json={
            "operator": "YAS",
            "name": "TEST F03 - Comptage manuel",
            "category": "internet",
            "price_ariary": 1500,
            "validity": {
                "value": 7,
                "unit": "days",
            },
            "internet_mb": 2048,
        },
        headers=headers,
    )

    assert create_response.status_code == 201, create_response.json()

    response = client.get(
        "/admin/offers/manual",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == initial_count + 1


def test_delete_manual_offers(
    monkeypatch,
    admin_db_environment,
):
    """Supprime les offres manuelles et leurs versions."""

    headers = get_admin_headers(monkeypatch)
    initial_response = client.get(
        "/admin/offers/manual",
        headers=headers,
    )
    assert initial_response.status_code == 200
    initial_count = initial_response.json()["total"]

    create_response = client.post(
        "/admin/offers",
        json={
            "operator": "YAS",
            "name": "TEST F03 - Suppression manuelle",
            "category": "internet",
            "price_ariary": 1500,
            "validity": {
                "value": 7,
                "unit": "days",
            },
            "internet_mb": 2048,
        },
        headers=headers,
    )

    assert create_response.status_code == 201, create_response.json()
    offer_id = create_response.json()["offer_id"]

    response = client.delete(
        "/admin/offers/manual",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["deleted_count"] == initial_count + 1

    db = SQLAlchemySession(
        bind=admin_db_environment,
        join_transaction_mode="create_savepoint",
    )

    try:
        offer = db.query(Offer).filter(
            Offer.id == offer_id
        ).one_or_none()

        version = db.query(OfferVersion).filter(
            OfferVersion.offer_id == offer_id
        ).one_or_none()

        assert offer is None
        assert version is None

    finally:
        db.close()


def test_delete_manual_offers_preserves_collected_offers(
    monkeypatch,
    admin_db_environment,
):
    """La suppression ne touche pas aux offres collectées."""

    headers = get_admin_headers(monkeypatch)

    db = SQLAlchemySession(
        bind=admin_db_environment,
        join_transaction_mode="create_savepoint",
    )

    try:
        collected_offer = db.query(Offer).filter(
            Offer.created_manually.is_(False)
        ).first()

        if collected_offer is None:
            pytest.skip("Aucune offre collectée disponible pour ce test.")

        collected_offer_id = collected_offer.id

    finally:
        db.close()

    response = client.delete(
        "/admin/offers/manual",
        headers=headers,
    )

    assert response.status_code == 200

    db = SQLAlchemySession(
        bind=admin_db_environment,
        join_transaction_mode="create_savepoint",
    )

    try:
        collected_offer = db.query(Offer).filter(
            Offer.id == collected_offer_id
        ).one_or_none()

        assert collected_offer is not None
        assert collected_offer.created_manually is False

    finally:
        db.close()

def test_get_manual_offers_count_requires_admin():
    response = client.get("/admin/offers/manual")
    assert response.status_code == 401


def test_delete_manual_offers_requires_admin():
    response = client.delete("/admin/offers/manual")
    assert response.status_code == 401