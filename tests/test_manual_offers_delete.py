"""Suppression sélective des offres manuelles (base de test, annulée)."""
import pytest
from sqlalchemy.orm import Session

from app.database.models import (
    Offer, OfferManualOverride, OfferRight, OfferVersion,
)
from tests.test_admin_auth import (  # noqa: F401
    admin_db_environment, client, get_admin_headers,
)

URL = "/admin/offers/manual/delete"


@pytest.fixture
def context(monkeypatch, admin_db_environment):
    db = Session(bind=admin_db_environment,
                 join_transaction_mode="create_savepoint")
    yield db, get_admin_headers(monkeypatch)
    db.close()


def make(db, name, manual=True, external_id=None):
    offer = Offer(operator="YAS", offer_key=f"test-del-{name}",
                  external_id=external_id, created_manually=manual,
                  category="internet", family="data")
    version = OfferVersion(offer=offer, version_number=1,
                           offer_name=name, price=1000)
    version.rights.append(OfferRight(right_type="internet", quantity=10))
    db.add(offer)
    db.commit()
    return offer.id, version.id


def exists(db, offer_id):
    db.expire_all()
    return db.get(Offer, offer_id) is not None


def delete(headers, ids):
    return client.post(URL, json={"offer_ids": ids}, headers=headers)


def test_deletes_only_selection_with_versions_and_rights(context):
    db, headers = context
    first, version_id = make(db, "a")
    second, _ = make(db, "b", external_id="OFFICIEL-1")  # rattachée
    kept, _ = make(db, "c")

    response = delete(headers, [first, second])

    assert response.json()["deleted_count"] == 2
    assert not exists(db, first) and not exists(db, second)
    assert exists(db, kept)
    assert db.query(OfferVersion).filter_by(offer_id=first).count() == 0
    assert db.query(OfferRight).filter_by(
        offer_version_id=version_id).count() == 0


def test_deletes_corrected_offer(context):
    db, headers = context
    offer_id, _ = make(db, "corrigee")
    db.add(OfferManualOverride(offer_id=offer_id, updated_by="admin",
                               override_values={"name": "Nouveau nom"}))
    db.commit()

    listed = client.get("/admin/offers/manual", headers=headers).json()
    assert any(o["name"] == "Nouveau nom" for o in listed["offers"])
    assert delete(headers, [offer_id]).status_code == 200
    assert not exists(db, offer_id)


@pytest.mark.parametrize("case, status", [("collected", 409), ("unknown", 404)])
def test_refusal_is_atomic(context, case, status):
    db, headers = context
    manual, _ = make(db, "manuelle")
    other = (make(db, "collectee", manual=False)[0]
             if case == "collected" else 999999999)

    assert delete(headers, [manual, other]).status_code == status
    assert exists(db, manual)


def test_empty_selection_is_rejected(context):
    assert delete(context[1], []).status_code == 422


def test_requires_authentication(monkeypatch):
    get_admin_headers(monkeypatch)
    assert client.post(URL, json={"offer_ids": [1]}).status_code == 401
    bad = {"Authorization": "Bearer faux"}
    assert delete(bad, [1]).status_code == 401
