from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.database.import_offers import (
    commercial_signature_from_data,
    commercial_signature_from_version,
    create_offer_version,
)


@pytest.fixture
def base_offer():
    """Offre de référence utilisée pour les tests."""
    return {
        "operator": "YAS",
        "name": "Forfait Test",
        "price_ariary": 100,
        "internet_mb": 1024,
        "validity": {
            "value": 7,
            "unit": "days",
        },
        "channel": "USSD",
        "activation_code": "*123#",
        "benefits": ["Bonus Internet"],
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("price_ariary", 200),
        ("internet_mb", 2048),
        ("validity", {"value": 14, "unit": "days"}),
        ("channel", "Application"),
    ],
)
def test_commercial_change_detected(base_offer, field, value):
    """Un changement commercial doit modifier la signature."""
    modified_offer = deepcopy(base_offer)
    modified_offer[field] = value

    old_signature = commercial_signature_from_data(base_offer)
    new_signature = commercial_signature_from_data(modified_offer)

    assert old_signature != new_signature


def test_unchanged_offer_keeps_same_signature(base_offer):
    """Une offre identique doit conserver la même signature."""
    first_signature = commercial_signature_from_data(base_offer)
    second_signature = commercial_signature_from_data(
        deepcopy(base_offer)
    )

    assert first_signature == second_signature


def test_visual_rebranding_does_not_change_signature(base_offer):
    """Un changement de nom seul ne doit pas créer une version tarifaire."""
    modified_offer = deepcopy(base_offer)
    modified_offer["name"] = "Nouveau nom commercial"

    assert (
        commercial_signature_from_data(base_offer)
        == commercial_signature_from_data(modified_offer)
    )


def test_numeric_values_are_normalized(base_offer):
    """100 et 100.0 doivent être considérés comme équivalents."""
    modified_offer = deepcopy(base_offer)
    modified_offer["price_ariary"] = 100.0
    modified_offer["internet_mb"] = 1024.0

    assert (
        commercial_signature_from_data(base_offer)
        == commercial_signature_from_data(modified_offer)
    )


def test_create_offer_version_increments_version_number(base_offer):
    """La création d'une version utilise le numéro suivant."""
    offer = SimpleNamespace(
        id=1,
        versions=[
            SimpleNamespace(version_number=1),
            SimpleNamespace(version_number=2),
        ],
    )
    observation = SimpleNamespace(id=10)
    session = Mock()

    version = create_offer_version(
        session,
        offer,
        observation,
        base_offer,
    )

    assert version.version_number == 3
    assert version.offer_id == 1
    assert version.observation_id == 10
    assert version.price == 100
    assert version.validity_value == 7
    assert version.validity_unit == "days"
    assert version.channel == "USSD"

    session.add.assert_called_once_with(version)
    session.flush.assert_called_once()


def test_created_version_preserves_internet_right(base_offer):
    """Le droit Internet doit être associé à la nouvelle version."""
    offer = SimpleNamespace(id=1, versions=[])
    observation = SimpleNamespace(id=10)
    session = Mock()

    version = create_offer_version(
        session,
        offer,
        observation,
        base_offer,
    )

    internet_rights = [
        right for right in version.rights
        if right.right_type == "internet"
    ]

    assert len(internet_rights) == 1
    assert internet_rights[0].quantity == 1024
    assert internet_rights[0].unit == "MB"


def test_created_version_matches_commercial_signature(base_offer):
    """La version créée doit représenter la signature de l'offre collectée."""
    offer = SimpleNamespace(id=1, versions=[])
    observation = SimpleNamespace(id=10)
    session = Mock()

    version = create_offer_version(
        session,
        offer,
        observation,
        base_offer,
    )

    expected_signature = commercial_signature_from_data(base_offer)
    actual_signature = commercial_signature_from_version(version)

    assert actual_signature == expected_signature
