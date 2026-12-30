
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session as SQLAlchemySession

from app.api.main import app
from app.database.connection import engine, get_db
from app.database.models import (
    Offer,
    OfferVersion,
    OfferManualOverride,
    OfferManualOverrideHistory,
)


@pytest.fixture
def admin_api_environment(monkeypatch):
    """Prépare une API isolée dans une transaction annulée à la fin."""

    if engine.url.database != "veille_telecom_test":
        pytest.fail(
            "Sécurité : les tests administrateur doivent utiliser "
            "veille_telecom_test."
        )

    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv(
        "ADMIN_PASSWORD_HASH",
        PasswordHash.recommended().hash("MotDePasseTresSolide!2026"),
    )
    monkeypatch.setenv(
        "ADMIN_TOKEN_SECRET",
        "secret-de-test-assez-long-pour-depasser-32-caracteres",
    )

    with engine.connect() as connection:
        transaction = connection.begin()

        def test_get_db():
            db = SQLAlchemySession(
                bind=connection,
                join_transaction_mode="create_savepoint",
            )
            try:
                yield db
            finally:
                db.close()

        previous_override = app.dependency_overrides.get(get_db)
        app.dependency_overrides[get_db] = test_get_db

        try:
            # Création d'une offre fictive dans la transaction de test.
            db = SQLAlchemySession(
                bind=connection,
                join_transaction_mode="create_savepoint",
            )

            offer = Offer(
                operator="YAS",
                offer_key="test-admin-override-integration",
                category="internet",
                family="data",
                is_active=True,
            )

            db.add(offer)
            db.flush()
            offer_id = offer.id
            db.commit()
            db.close()

            client = TestClient(app)

            login_response = client.post(
                "/auth/login",
                json={
                    "username": "admin",
                    "password": "MotDePasseTresSolide!2026",
                },
            )

            assert login_response.status_code == 200

            token = login_response.json()["access_token"]

            yield {
                "client": client,
                "offer_id": offer_id,
                "headers": {
                    "Authorization": f"Bearer {token}",
                },
                "connection": connection,
            }

        finally:
            if previous_override is None:
                app.dependency_overrides.pop(get_db, None)
            else:
                app.dependency_overrides[get_db] = previous_override

            transaction.rollback()


def test_admin_override_complete_lifecycle(admin_api_environment):
    """Vérifie création, modification, historique et restauration."""

    client = admin_api_environment["client"]
    offer_id = admin_api_environment["offer_id"]
    headers = admin_api_environment["headers"]
    connection = admin_api_environment["connection"]

    # 1. Création d'une correction manuelle.
    create_response = client.put(
        f"/admin/offers/{offer_id}/override",
        headers=headers,
        json={
            "values": {
                "name": "Offre corrigée",
                "price_ariary": 2000,
            },
            "reason": "Correction initiale du test",
        },
    )

    assert create_response.status_code == 200

    created_values = create_response.json()["values"]

    assert created_values == {
        "name": "Offre corrigée",
        "price_ariary": 2000,
    }

    override = connection.execute(
        select(
            OfferManualOverride.override_values,
            OfferManualOverride.updated_by,
        ).where(
            OfferManualOverride.offer_id == offer_id
        )
    ).one()

    assert override[0] == created_values
    assert override[1] == "admin"

    # 2. Modification : les champs non remplacés doivent être conservés.
    update_response = client.put(
        f"/admin/offers/{offer_id}/override",
        headers=headers,
        json={
            "values": {
                "price_ariary": 3000,
                "category": "mixte",
            },
            "reason": "Mise à jour du test",
        },
    )

    assert update_response.status_code == 200

    updated_values = update_response.json()["values"]

    assert updated_values == {
        "name": "Offre corrigée",
        "price_ariary": 3000,
        "category": "mixte",
    }

    override = connection.execute(
        select(OfferManualOverride.override_values).where(
            OfferManualOverride.offer_id == offer_id
        )
    ).scalar_one()

    assert override == updated_values

    # 3. Consultation de l'historique.
    history_response = client.get(
        f"/admin/offers/{offer_id}/override/history",
        headers=headers,
    )

    assert history_response.status_code == 200

    history_data = history_response.json()

    assert history_data["offer_id"] == offer_id
    assert history_data["total"] == 2

    entries = history_data["history"]

    assert len(entries) == 2

    actions = {entry["action"] for entry in entries}

    assert actions == {"create", "update"}

    create_entry = next(
        entry for entry in entries
        if entry["action"] == "create"
    )

    update_entry = next(
        entry for entry in entries
        if entry["action"] == "update"
    )

    assert create_entry["old_values"] == {}
    assert create_entry["new_values"] == {
        "name": "Offre corrigée",
        "price_ariary": 2000,
    }

    assert update_entry["old_values"] == {
        "name": "Offre corrigée",
        "price_ariary": 2000,
    }

    assert update_entry["new_values"] == updated_values

    # Vérification de l'ordre chronologique décroissant.
    timestamps = [
        datetime.fromisoformat(
            entry["changed_at"].replace("Z", "+00:00")
        )
        for entry in entries
    ]

    assert timestamps == sorted(timestamps, reverse=True)

    # 4. Restauration des données collectées.
    restore_response = client.post(
        f"/admin/offers/{offer_id}/override/restore",
        headers=headers,
        json={
            "reason": "Restauration des données collectées",
        },
    )

    assert restore_response.status_code == 200

    # La correction active doit avoir disparu.
    remaining_override = connection.execute(
        select(OfferManualOverride).where(
            OfferManualOverride.offer_id == offer_id
        )
    ).scalar_one_or_none()

    assert remaining_override is None

    # 5. Vérification de la conservation de l'historique.
    final_history_response = client.get(
        f"/admin/offers/{offer_id}/override/history",
        headers=headers,
    )

    assert final_history_response.status_code == 200

    final_history = final_history_response.json()

    assert final_history["total"] == 3

    restore_entry = next(
        entry for entry in final_history["history"]
        if entry["action"] == "restore"
    )

    assert restore_entry["old_values"] == updated_values
    assert restore_entry["new_values"] == {}
    assert restore_entry["changed_by"] == "admin"
    assert restore_entry["reason"] == (
        "Restauration des données collectées"
    )


def test_admin_override_rejects_inactive_offer(admin_api_environment):
    """Une offre inactive ne peut pas recevoir de correction."""

    client = admin_api_environment["client"]
    offer_id = admin_api_environment["offer_id"]
    headers = admin_api_environment["headers"]
    connection = admin_api_environment["connection"]

    connection.execute(
        Offer.__table__.update()
        .where(Offer.id == offer_id)
        .values(is_active=False)
    )

    response = client.put(
        f"/admin/offers/{offer_id}/override",
        headers=headers,
        json={
            "values": {"price_ariary": 2000},
            "reason": "Test offre inactive",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Offre active introuvable."


def test_restore_without_active_override_returns_404(admin_api_environment):
    """Une restauration sans correction active est refusée."""

    client = admin_api_environment["client"]
    offer_id = admin_api_environment["offer_id"]
    headers = admin_api_environment["headers"]

    response = client.post(
        f"/admin/offers/{offer_id}/override/restore",
        headers=headers,
        json={"reason": "Test restauration sans correction"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Aucune correction manuelle active pour cette offre."
    )


def test_override_history_for_unknown_offer_returns_404(
    admin_api_environment,
):
    """L'historique d'une offre inexistante est refusé."""

    client = admin_api_environment["client"]
    offer_id = admin_api_environment["offer_id"]
    headers = admin_api_environment["headers"]

    unknown_offer_id = offer_id + 10_000_000

    response = client.get(
        f"/admin/offers/{unknown_offer_id}/override/history",
        headers=headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Offre introuvable."


def test_admin_can_read_commercial_version_history(admin_api_environment):
    """Vérifie l'accès et les données de l'historique commercial."""

    client = admin_api_environment["client"]
    offer_id = admin_api_environment["offer_id"]
    headers = admin_api_environment["headers"]
    connection = admin_api_environment["connection"]

    # Création de deux versions commerciales de test.
    db = SQLAlchemySession(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    db.add_all([
        OfferVersion(
            offer_id=offer_id,
            version_number=1,
            offer_name="Forfait Test",
            price=1000,
            currency="Ar",
            valid_from=datetime(2027, 1, 1, tzinfo=timezone.utc),
            valid_until=datetime(2027, 1, 31, tzinfo=timezone.utc),
        ),
        OfferVersion(
            offer_id=offer_id,
            version_number=2,
            offer_name="Forfait Test",
            price=1500,
            currency="Ar",
            valid_from=None,
            valid_until=None,
        ),
    ])

    db.commit()
    db.close()

    # Sans authentification : accès refusé.
    unauthorized_response = client.get(
        f"/admin/offers/{offer_id}/versions"
    )

    assert unauthorized_response.status_code in (401, 403)

    # Avec authentification : accès autorisé.
    response = client.get(
        f"/admin/offers/{offer_id}/versions",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["offer_id"] == offer_id
    assert data["total"] == 2

    first_version = data["history"][0]
    assert first_version["version_number"] == 1
    assert first_version["offer_name"] == "Forfait Test"
    assert first_version["price"] == 1000
    assert first_version["valid_from"].startswith("2027-01-01")
    assert first_version["valid_until"].startswith("2027-01-31")
    assert first_version["recorded_at"] is not None

    second_version = data["history"][1]
    assert second_version["version_number"] == 2
    assert second_version["price"] == 1500
    assert second_version["valid_from"] is None
    assert second_version["valid_until"] is None
