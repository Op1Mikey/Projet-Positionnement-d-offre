
import os
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from dotenv import load_dotenv

# Charger le .env situé à la racine du projet.
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

from app.database.connection import SessionLocal, engine
from app.database.models import (
    Offer,
    OfferManualOverride,
    OfferManualOverrideHistory,
    OfferRight,
    OfferSourceTracking,
    OfferVersion,
)


EXPECTED_DATABASE = "veille_telecom_test"


def pytest_sessionstart(session):
    """Interdit les tests E2E sur une autre base de données."""

    actual_database = engine.url.database

    if actual_database != EXPECTED_DATABASE:
        pytest.exit(
            "SÉCURITÉ : les tests E2E sont autorisés uniquement "
            f"sur {EXPECTED_DATABASE}. Base détectée : {actual_database}",
            returncode=2,
        )

@pytest.fixture
def e2e_baseline_offers():
    """Masque temporairement les offres créées manuellement."""

    db = SessionLocal()

    try:
        manual_offers = (
            db.query(Offer)
            .filter(Offer.created_manually.is_(True))
            .all()
        )

        previous_states = {
            offer.id: offer.is_active
            for offer in manual_offers
        }

        for offer in manual_offers:
            offer.is_active = False

        db.commit()

        yield

    finally:
        try:
            for offer in db.query(Offer).filter(
                Offer.id.in_(previous_states.keys())
            ).all():
                offer.is_active = previous_states[offer.id]

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()

@pytest.fixture
def active_offer_count():
    """Retourne le nombre réel d'offres actives en base."""

    db = SessionLocal()

    try:
        return (
            db.query(Offer)
            .filter(Offer.is_active.is_(True))
            .count()
        )
    finally:
        db.close()

@pytest.fixture
def e2e_offer():
    """Crée une offre fictive et la supprime après le test."""

    suffix = uuid.uuid4().hex[:12]
    offer_name = f"E2E Playwright {suffix}"

    db = SessionLocal()

    try:
        offer = Offer(
            operator="YAS",
            offer_key=f"playwright-e2e-{suffix}",
            category="internet",
            family="data",
            is_active=True,
        )

        db.add(offer)
        db.flush()

        version = OfferVersion(
            offer_id=offer.id,
            version_number=1,
            observation_id=None,
            offer_name=offer_name,
            description="Offre fictive réservée aux tests E2E.",
            price=Decimal("1000"),
            currency="Ar",
        )

        db.add(version)
        db.commit()

        offer_id = offer.id

        yield {
            "id": offer_id,
            "name": offer_name,
            "operator": "YAS",
        }

    finally:
        try:
            offer_id_value = locals().get("offer_id")

            if offer_id_value is not None:
                version_ids = [
                    row[0]
                    for row in db.query(OfferVersion.id)
                    .filter(OfferVersion.offer_id == offer_id_value)
                    .all()
                ]

                db.query(OfferManualOverrideHistory).filter(
                    OfferManualOverrideHistory.offer_id == offer_id_value
                ).delete(synchronize_session=False)

                db.query(OfferManualOverride).filter(
                    OfferManualOverride.offer_id == offer_id_value
                ).delete(synchronize_session=False)

                db.query(OfferSourceTracking).filter(
                    OfferSourceTracking.offer_id == offer_id_value
                ).delete(synchronize_session=False)

                if version_ids:
                    db.query(OfferRight).filter(
                        OfferRight.offer_version_id.in_(version_ids)
                    ).delete(synchronize_session=False)

                db.query(OfferVersion).filter(
                    OfferVersion.offer_id == offer_id_value
                ).delete(synchronize_session=False)

                db.query(Offer).filter(
                    Offer.id == offer_id_value
                ).delete(synchronize_session=False)

                db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()


@pytest.fixture
def admin_credentials():
    """Fournit les identifiants sans les afficher dans les résultats."""

    username = os.getenv("ADMIN_USERNAME")
    password = os.getenv("E2E_ADMIN_PASSWORD")

    if not username or not password:
        pytest.fail(
            "ADMIN_USERNAME ou E2E_ADMIN_PASSWORD manque dans le .env."
        )

    return {
        "username": username,
        "password": password,
    }
