import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pwdlib import PasswordHash

from app.api.main import app
from app.api.admin_auth import require_admin
from app.api.admin_routes import validate_override_values


client = TestClient(app)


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
        {"benefits": "un texte au lieu d'une liste"},
    ],
)
def test_override_validation_rejects_invalid_fields(values):
    with pytest.raises(HTTPException) as error:
        validate_override_values(values)

    assert error.value.status_code == 422
