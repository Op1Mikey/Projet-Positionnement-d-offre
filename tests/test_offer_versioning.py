from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import math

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


def test_sms_change_is_detected(base_offer):
    """Une modification du nombre de SMS doit changer la signature."""

    original_offer = deepcopy(base_offer)
    original_offer["sms"] = {
        "same_network": 20,
        "other_networks": 10,
    }

    modified_offer = deepcopy(original_offer)
    modified_offer["sms"]["same_network"] = 50

    old_signature = commercial_signature_from_data(original_offer)
    new_signature = commercial_signature_from_data(modified_offer)

    assert old_signature != new_signature


def test_calls_change_is_detected(base_offer):
    """Une modification de la durée des appels change la signature."""

    original_offer = deepcopy(base_offer)
    original_offer["calls_minutes"] = 30

    modified_offer = deepcopy(original_offer)
    modified_offer["calls_minutes"] = 60

    old_signature = commercial_signature_from_data(original_offer)
    new_signature = commercial_signature_from_data(modified_offer)

    assert old_signature != new_signature



def test_call_credit_change_is_detected(base_offer):
    """Une modification du crédit d'appel change la signature."""

    original_offer = deepcopy(base_offer)
    original_offer["call_credit_ariary"] = 1000

    modified_offer = deepcopy(original_offer)
    modified_offer["call_credit_ariary"] = 2000

    old_signature = commercial_signature_from_data(original_offer)
    new_signature = commercial_signature_from_data(modified_offer)

    assert old_signature != new_signature


def test_benefit_change_is_detected(base_offer):
    """Une modification des avantages textuels change la signature."""

    original_offer = deepcopy(base_offer)
    original_offer["benefits"] = ["Bonus Internet"]

    modified_offer = deepcopy(original_offer)
    modified_offer["benefits"] = ["Bonus Internet", "Bonus SMS"]

    old_signature = commercial_signature_from_data(original_offer)
    new_signature = commercial_signature_from_data(modified_offer)

    assert old_signature != new_signature


def test_rights_order_does_not_change_signature(base_offer):
    """L'ordre des droits ne doit pas modifier la signature."""

    first_offer = deepcopy(base_offer)
    first_offer["internet_mb"] = 1024
    first_offer["calls_minutes"] = 30
    first_offer["sms"] = {
        "same_network": 20,
        "other_networks": 10,
    }

    second_offer = deepcopy(first_offer)
    second_offer["sms"] = {
        "other_networks": 10,
        "same_network": 20,
    }

    first_signature = commercial_signature_from_data(first_offer)
    second_signature = commercial_signature_from_data(second_offer)

    assert first_signature == second_signature


def test_unchanged_offer_keeps_same_signature(base_offer):
    """Une offre identique doit conserver la même signature."""
    first_signature = commercial_signature_from_data(base_offer)
    second_signature = commercial_signature_from_data(
        deepcopy(base_offer)
    )

    assert first_signature == second_signature

def test_valid_from_change_is_detected(base_offer):
    """Un changement de date de début modifie la signature."""
    original_offer = deepcopy(base_offer)
    original_offer["valid_from"] = "2026-12-01T00:00:00+03:00"

    modified_offer = deepcopy(original_offer)
    modified_offer["valid_from"] = "2026-12-02T00:00:00+03:00"

    assert (
        commercial_signature_from_data(original_offer)
        != commercial_signature_from_data(modified_offer)
    )


def test_valid_until_change_is_detected(base_offer):
    """Un changement de date de fin modifie la signature."""
    original_offer = deepcopy(base_offer)
    original_offer["valid_until"] = "2027-01-31T23:59:59+03:00"

    modified_offer = deepcopy(original_offer)
    modified_offer["valid_until"] = "2027-02-28T23:59:59+03:00"

    assert (
        commercial_signature_from_data(original_offer)
        != commercial_signature_from_data(modified_offer)
    )


def test_identical_commercial_dates_keep_same_signature(base_offer):
    """Des dates commerciales identiques conservent la même signature."""
    offer = deepcopy(base_offer)
    offer["valid_from"] = "2026-12-01T00:00:00+03:00"
    offer["valid_until"] = "2027-01-31T23:59:59+03:00"

    assert (
        commercial_signature_from_data(offer)
        == commercial_signature_from_data(deepcopy(offer))
    )


def test_missing_commercial_dates_keep_same_signature(base_offer):
    """Les dates absentes ne modifient pas la signature."""
    assert (
        commercial_signature_from_data(base_offer)
        == commercial_signature_from_data(deepcopy(base_offer))
    )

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

    offer_data = deepcopy(base_offer)
    offer_data.update({
        "calls_minutes": 30,
        "valid_from": "2026-12-01T00:00:00+03:00",
        "valid_until": "2027-01-31T23:59:59+03:00",
        "call_credit_ariary": 500,
        "sms": {
            "same_network": 20,
            "other_networks": 10,
            "all_networks": 5,
        },
        "benefits": [
            "Bonus Internet",
            "Accès réseaux sociaux",
        ],
    })

    offer = SimpleNamespace(id=1, versions=[])
    observation = SimpleNamespace(id=10)
    session = Mock()

    version = create_offer_version(
        session,
        offer,
        observation,
        offer_data,
    )

    expected_signature = commercial_signature_from_data(offer_data)
    actual_signature = commercial_signature_from_version(version)

    assert actual_signature == expected_signature
    assert version.valid_from.isoformat() == "2026-11-30T21:00:00+00:00"
    assert version.valid_until.isoformat() == "2027-01-31T20:59:59+00:00"

def test_invalid_commercial_dates_are_rejected(base_offer):
    """Une date de fin antérieure à la date de début est rejetée."""

    offer_data = deepcopy(base_offer)
    offer_data.update({
        "valid_from": "2027-02-01T00:00:00+03:00",
        "valid_until": "2027-01-31T23:59:59+03:00",
    })

    offer = SimpleNamespace(id=1, versions=[])
    observation = SimpleNamespace(id=10)
    session = Mock()

    with pytest.raises(ValueError, match="date de fin"):
        create_offer_version(
            session,
            offer,
            observation,
            offer_data,
        )


def test_activation_code_fallback_from_observation(base_offer):
    """Le code d'activation est récupéré depuis l'observation si nécessaire."""

    version = SimpleNamespace(
        price=base_offer["price_ariary"],
        currency="Ar",
        validity_value=7,
        validity_unit="days",
        channel="USSD",
        activation_code=None,
        observation=SimpleNamespace(
            raw_payload={"activation_code": "*123#"}
        ),
        rights=[
            SimpleNamespace(
                right_type="internet",
                quantity=1024,
                unit="MB",
                description="Volume Internet",
                conditions=None,
            ),
            SimpleNamespace(
                right_type="other",
                quantity=None,
                unit=None,
                description="Bonus Internet",
                conditions=None,
            ),
        ],
    )

    expected_signature = commercial_signature_from_data(base_offer)
    actual_signature = commercial_signature_from_version(version)

    assert actual_signature == expected_signature


def test_missing_activation_code_keeps_signature_consistent(base_offer):
    """L'absence de code d'activation ne doit pas fausser la signature."""

    offer_data = deepcopy(base_offer)
    offer_data["activation_code"] = None

    version = SimpleNamespace(
        price=offer_data["price_ariary"],
        currency="Ar",
        validity_value=7,
        validity_unit="days",
        channel="USSD",
        activation_code=None,
        observation=SimpleNamespace(raw_payload={}),
        rights=[
            SimpleNamespace(
                right_type="internet",
                quantity=1024,
                unit="MB",
                description="Volume Internet",
                conditions=None,
            ),
            SimpleNamespace(
                right_type="other",
                quantity=None,
                unit=None,
                description="Bonus Internet",
                conditions=None,
            ),
        ],
    )

    expected_signature = commercial_signature_from_data(offer_data)
    actual_signature = commercial_signature_from_version(version)

    assert actual_signature == expected_signature


def test_invalid_validity_values_are_normalized(base_offer):
    """Une validité non numérique est normalisée à None."""

    offer_data = deepcopy(base_offer)
    offer_data["validity"] = {
        "value": "non précisé",
        "unit": "days",
    }

    signature = commercial_signature_from_data(offer_data)

    assert signature[2] is None


def test_missing_validity_is_normalized(base_offer):
    """Une validité absente est normalisée à None."""

    offer_data = deepcopy(base_offer)
    offer_data["validity"] = None

    signature = commercial_signature_from_data(offer_data)

    assert signature[2] is None
    assert signature[3] is None


def test_channel_whitespace_is_normalized(base_offer):
    """Les espaces autour du canal ne doivent pas modifier la signature."""

    offer_with_spaces = deepcopy(base_offer)
    offer_with_spaces["channel"] = "  USSD  "

    original_signature = commercial_signature_from_data(base_offer)
    modified_signature = commercial_signature_from_data(offer_with_spaces)

    assert original_signature == modified_signature


def test_activation_code_whitespace_changes_signature(base_offer):
    """Les espaces du code d'activation sont conservés dans la signature."""

    offer_with_spaces = deepcopy(base_offer)
    offer_with_spaces["activation_code"] = " *123# "

    original_signature = commercial_signature_from_data(base_offer)
    modified_signature = commercial_signature_from_data(offer_with_spaces)

    assert original_signature != modified_signature


def test_validity_unit_change_is_detected(base_offer):
    """Un changement d'unité de validité modifie la signature."""

    modified_offer = deepcopy(base_offer)
    modified_offer["validity"]["unit"] = "hours"

    original_signature = commercial_signature_from_data(base_offer)
    modified_signature = commercial_signature_from_data(modified_offer)

    assert original_signature != modified_signature


def test_adding_sms_rights_changes_signature(base_offer):
    """L'ajout de droits SMS doit modifier la signature."""

    offer_without_sms = deepcopy(base_offer)
    offer_without_sms.pop("sms", None)

    offer_with_sms = deepcopy(offer_without_sms)
    offer_with_sms["sms"] = {
        "same_network": 20,
    }

    original_signature = commercial_signature_from_data(offer_without_sms)
    modified_signature = commercial_signature_from_data(offer_with_sms)

    assert original_signature != modified_signature


def test_removing_sms_rights_changes_signature(base_offer):
    """La suppression de droits SMS doit modifier la signature."""

    offer_with_sms = deepcopy(base_offer)
    offer_with_sms["sms"] = {
        "same_network": 20,
        "other_networks": 10,
    }

    offer_without_sms = deepcopy(offer_with_sms)
    offer_without_sms.pop("sms")

    original_signature = commercial_signature_from_data(offer_with_sms)
    modified_signature = commercial_signature_from_data(offer_without_sms)

    assert original_signature != modified_signature


def test_removing_benefit_changes_signature(base_offer):
    """La suppression d'un avantage doit modifier la signature."""

    offer_with_benefit = deepcopy(base_offer)
    offer_without_benefit = deepcopy(offer_with_benefit)

    offer_without_benefit["benefits"] = []

    original_signature = commercial_signature_from_data(offer_with_benefit)
    modified_signature = commercial_signature_from_data(offer_without_benefit)

    assert original_signature != modified_signature


def test_removing_internet_right_changes_signature(base_offer):
    """La suppression du droit Internet doit modifier la signature."""

    offer_with_internet = deepcopy(base_offer)
    offer_without_internet = deepcopy(offer_with_internet)

    offer_without_internet["internet_mb"] = None

    original_signature = commercial_signature_from_data(offer_with_internet)
    modified_signature = commercial_signature_from_data(offer_without_internet)

    assert original_signature != modified_signature

def test_removing_calls_right_changes_signature(base_offer):
    """La suppression du droit d'appels doit modifier la signature."""

    offer_with_calls = deepcopy(base_offer)
    offer_with_calls["calls_minutes"] = 30

    offer_without_calls = deepcopy(offer_with_calls)
    offer_without_calls["calls_minutes"] = None

    original_signature = commercial_signature_from_data(offer_with_calls)
    modified_signature = commercial_signature_from_data(offer_without_calls)

    assert original_signature != modified_signature

def test_removing_call_credit_changes_signature(base_offer):
    """La suppression du crédit d'appel doit modifier la signature."""

    offer_with_credit = deepcopy(base_offer)
    offer_with_credit["call_credit_ariary"] = 500

    offer_without_credit = deepcopy(offer_with_credit)
    offer_without_credit["call_credit_ariary"] = None

    original_signature = commercial_signature_from_data(offer_with_credit)
    modified_signature = commercial_signature_from_data(offer_without_credit)

    assert original_signature != modified_signature

def test_removing_all_rights_changes_signature(base_offer):
    """La suppression de tous les droits doit modifier la signature."""

    offer_without_rights = deepcopy(base_offer)
    offer_without_rights["internet_mb"] = None
    offer_without_rights["calls_minutes"] = None
    offer_without_rights["call_credit_ariary"] = None
    offer_without_rights["sms"] = {}
    offer_without_rights["benefits"] = []

    original_signature = commercial_signature_from_data(base_offer)
    modified_signature = commercial_signature_from_data(offer_without_rights)

    assert original_signature != modified_signature

def test_adding_internet_right_changes_signature(base_offer):
    """L'ajout d'un droit Internet doit modifier la signature."""

    offer_without_internet = deepcopy(base_offer)
    offer_without_internet["internet_mb"] = None

    offer_with_internet = deepcopy(offer_without_internet)
    offer_with_internet["internet_mb"] = 2048

    original_signature = commercial_signature_from_data(offer_without_internet)
    modified_signature = commercial_signature_from_data(offer_with_internet)

    assert original_signature != modified_signature

def test_adding_sms_right_changes_signature(base_offer):
    """L'ajout d'un droit SMS doit modifier la signature."""

    offer_without_sms = deepcopy(base_offer)
    offer_without_sms["sms"] = {}

    offer_with_sms = deepcopy(offer_without_sms)
    offer_with_sms["sms"] = {"same_network": 50}

    original_signature = commercial_signature_from_data(offer_without_sms)
    modified_signature = commercial_signature_from_data(offer_with_sms)

    assert original_signature != modified_signature

def test_adding_calls_right_changes_signature(base_offer):
    """L'ajout d'un droit d'appels doit modifier la signature."""

    offer_without_calls = deepcopy(base_offer)
    offer_without_calls["calls_minutes"] = None

    offer_with_calls = deepcopy(offer_without_calls)
    offer_with_calls["calls_minutes"] = 60

    original_signature = commercial_signature_from_data(offer_without_calls)
    modified_signature = commercial_signature_from_data(offer_with_calls)

    assert original_signature != modified_signature

def test_adding_call_credit_changes_signature(base_offer):
    """L'ajout d'un crédit d'appel doit modifier la signature."""

    offer_without_credit = deepcopy(base_offer)
    offer_without_credit["call_credit_ariary"] = None

    offer_with_credit = deepcopy(offer_without_credit)
    offer_with_credit["call_credit_ariary"] = 1000

    original_signature = commercial_signature_from_data(offer_without_credit)
    modified_signature = commercial_signature_from_data(offer_with_credit)

    assert original_signature != modified_signature

def test_adding_benefit_changes_signature(base_offer):
    """L'ajout d'un avantage commercial doit modifier la signature."""

    offer_without_benefit = deepcopy(base_offer)
    offer_without_benefit["benefits"] = []

    offer_with_benefit = deepcopy(offer_without_benefit)
    offer_with_benefit["benefits"] = ["Accès réseaux sociaux"]

    original_signature = commercial_signature_from_data(offer_without_benefit)
    modified_signature = commercial_signature_from_data(offer_with_benefit)

    assert original_signature != modified_signature

def test_benefit_order_does_not_change_signature(base_offer):
    """L'ordre des bonus ne doit pas modifier la signature."""

    offer_first_order = deepcopy(base_offer)
    offer_first_order["benefits"] = [
        "Bonus Internet",
        "Accès réseaux sociaux",
    ]

    offer_second_order = deepcopy(base_offer)
    offer_second_order["benefits"] = [
        "Accès réseaux sociaux",
        "Bonus Internet",
    ]

    first_signature = commercial_signature_from_data(offer_first_order)
    second_signature = commercial_signature_from_data(offer_second_order)

    assert first_signature == second_signature

def test_duplicate_benefit_changes_signature(base_offer):
    """Un bonus répété est actuellement présent deux fois dans la signature."""

    offer_without_duplicate = deepcopy(base_offer)
    offer_without_duplicate["benefits"] = ["Bonus Internet"]

    offer_with_duplicate = deepcopy(base_offer)
    offer_with_duplicate["benefits"] = [
        "Bonus Internet",
        "Bonus Internet",
    ]

    first_signature = commercial_signature_from_data(offer_without_duplicate)
    second_signature = commercial_signature_from_data(offer_with_duplicate)

    assert first_signature != second_signature

def test_benefit_whitespace_is_normalized(base_offer):
    """Les espaces autour d'un bonus ne doivent pas modifier la signature."""

    offer_without_spaces = deepcopy(base_offer)
    offer_without_spaces["benefits"] = ["Bonus Internet"]

    offer_with_spaces = deepcopy(base_offer)
    offer_with_spaces["benefits"] = ["  Bonus Internet  "]

    first_signature = commercial_signature_from_data(offer_without_spaces)
    second_signature = commercial_signature_from_data(offer_with_spaces)

    assert first_signature == second_signature

def test_empty_benefits_are_ignored(base_offer):
    """Les bonus vides ou composés d'espaces doivent être ignorés."""

    offer_without_empty_benefits = deepcopy(base_offer)
    offer_without_empty_benefits["benefits"] = ["Bonus Internet"]

    offer_with_empty_benefits = deepcopy(base_offer)
    offer_with_empty_benefits["benefits"] = [
        "Bonus Internet",
        "",
        "   ",
    ]

    first_signature = commercial_signature_from_data(
        offer_without_empty_benefits
    )
    second_signature = commercial_signature_from_data(
        offer_with_empty_benefits
    )

    assert first_signature == second_signature

def test_benefits_string_matches_benefits_list(base_offer):
    """Une chaîne et une liste contenant le même bonus sont équivalentes."""

    offer_as_string = deepcopy(base_offer)
    offer_as_string["benefits"] = "Bonus Internet"

    offer_as_list = deepcopy(base_offer)
    offer_as_list["benefits"] = ["Bonus Internet"]

    string_signature = commercial_signature_from_data(offer_as_string)
    list_signature = commercial_signature_from_data(offer_as_list)

    assert string_signature == list_signature

def test_sms_rights_order_does_not_change_signature(base_offer):
    """L'ordre des catégories SMS ne doit pas modifier la signature."""

    offer_first_order = deepcopy(base_offer)
    offer_first_order["sms"] = {
        "same_network": 20,
        "other_networks": 10,
        "all_networks": 5,
    }

    offer_second_order = deepcopy(base_offer)
    offer_second_order["sms"] = {
        "all_networks": 5,
        "same_network": 20,
        "other_networks": 10,
    }

    first_signature = commercial_signature_from_data(offer_first_order)
    second_signature = commercial_signature_from_data(offer_second_order)

    assert first_signature == second_signature

def test_sms_network_quantity_change_is_detected(base_offer):
    """La modification de la quantité de SMS doit changer la signature."""

    offer_original = deepcopy(base_offer)
    offer_original["sms"] = {
        "same_network": 20,
        "other_networks": 10,
    }

    offer_modified = deepcopy(offer_original)
    offer_modified["sms"]["same_network"] = 50

    original_signature = commercial_signature_from_data(offer_original)
    modified_signature = commercial_signature_from_data(offer_modified)

    assert original_signature != modified_signature

def test_removing_one_sms_category_changes_signature(base_offer):
    """La suppression d'une catégorie SMS doit modifier la signature."""

    offer_with_all_sms = deepcopy(base_offer)
    offer_with_all_sms["sms"] = {
        "same_network": 20,
        "other_networks": 10,
        "all_networks": 5,
    }

    offer_without_one_category = deepcopy(offer_with_all_sms)
    offer_without_one_category["sms"].pop("other_networks")

    original_signature = commercial_signature_from_data(offer_with_all_sms)
    modified_signature = commercial_signature_from_data(
        offer_without_one_category
    )

    assert original_signature != modified_signature

def test_zero_sms_quantity_changes_signature(base_offer):
    """Une quantité SMS égale à zéro doit être distinguée d'une absence."""

    offer_without_sms = deepcopy(base_offer)
    offer_without_sms["sms"] = {}

    offer_with_zero_sms = deepcopy(base_offer)
    offer_with_zero_sms["sms"] = {"same_network": 0}

    original_signature = commercial_signature_from_data(offer_without_sms)
    modified_signature = commercial_signature_from_data(offer_with_zero_sms)

    assert original_signature != modified_signature

def test_sms_numeric_string_is_normalized(base_offer):
    """Une quantité SMS numérique en chaîne doit être normalisée."""

    offer_with_number = deepcopy(base_offer)
    offer_with_number["sms"] = {"same_network": 20}

    offer_with_string = deepcopy(base_offer)
    offer_with_string["sms"] = {"same_network": "20"}

    number_signature = commercial_signature_from_data(offer_with_number)
    string_signature = commercial_signature_from_data(offer_with_string)

    assert number_signature == string_signature

@pytest.mark.parametrize("value", [True, False])
def test_boolean_values_are_not_numeric(value):
    """Les booléens ne doivent pas être considérés comme des nombres."""

    from app.database.import_offers import is_numeric

    assert is_numeric(value) is False

@pytest.mark.parametrize("value", ["inconnu", "N/A", "", "abc"])
def test_non_numeric_strings_are_rejected(value):
    """Les chaînes non numériques doivent être rejetées."""

    from app.database.import_offers import is_numeric

    assert is_numeric(value) is False

@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_values_are_rejected(value):
    """Les valeurs infinies et NaN ne doivent pas être acceptées."""

    from app.database.import_offers import is_numeric

    assert is_numeric(value) is False

def test_decimal_string_is_normalized():
    """Une chaîne décimale doit être reconnue comme une valeur numérique."""

    from app.database.import_offers import is_numeric, normalize_numeric

    assert is_numeric("20.5") is True
    assert normalize_numeric("20.5") == normalize_numeric(20.5)

def test_negative_values_are_numeric():
    """Les nombres négatifs sont actuellement reconnus comme numériques."""

    from app.database.import_offers import is_numeric

    assert is_numeric(-10) is True
    assert is_numeric("-10") is True

def test_integer_string_is_normalized():
    """Une chaîne entière doit être équivalente à un entier."""

    from app.database.import_offers import is_numeric, normalize_numeric

    assert is_numeric("1024") is True
    assert normalize_numeric("1024") == normalize_numeric(1024)

def test_numeric_string_whitespace_is_normalized():
    """Les espaces autour d'une chaîne numérique ne doivent pas changer sa valeur."""

    from app.database.import_offers import is_numeric, normalize_numeric

    assert is_numeric(" 1024 ") is True
    assert normalize_numeric(" 1024 ") == normalize_numeric(1024)

def test_none_value_is_not_numeric():
    """Une valeur None ne doit pas être considérée comme numérique."""

    from app.database.import_offers import is_numeric, normalize_numeric

    assert is_numeric(None) is False
    assert normalize_numeric(None) is None