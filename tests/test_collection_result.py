
import pytest

from app.scrapers.base import CollectionResult


def create_result(**overrides):
    """Construit une collecte valide par défaut."""

    data = {
        "operator": "YAS",
        "source_name": "Source de test",
        "status": "success",
        "offers_found": 5,
    }

    data.update(overrides)

    return CollectionResult(**data)


def test_successful_collection_with_offers_is_valid():
    result = create_result()

    result.validate()


def test_empty_collection_without_confirmation_is_rejected():
    result = create_result(
        offers_found=0,
        empty_result_confirmed=False,
    )

    with pytest.raises(
        ValueError,
        match="Une collecte vide doit être explicitement confirmée",
    ):
        result.validate()


def test_empty_collection_with_confirmation_is_valid():
    result = create_result(
        offers_found=0,
        empty_result_confirmed=True,
    )

    result.validate()


def test_failed_collection_without_error_is_rejected():
    result = create_result(
        status="failed",
        error_message=None,
    )

    with pytest.raises(
        ValueError,
        match="Une collecte échouée doit préciser son erreur",
    ):
        result.validate()


def test_failed_collection_with_error_is_valid():
    result = create_result(
        status="failed",
        error_message="Erreur de connexion",
    )

    result.validate()


def test_partial_collection_is_valid():
    result = create_result(
        status="partial",
        offers_found=3,
    )

    result.validate()


def test_invalid_status_is_rejected():
    result = create_result(status="unknown")

    with pytest.raises(ValueError, match="Statut invalide"):
        result.validate()


def test_negative_offer_count_is_rejected():
    result = create_result(offers_found=-1)

    with pytest.raises(
        ValueError,
        match="Le nombre d'offres ne peut pas être négatif",
    ):
        result.validate()


def test_to_dict_includes_empty_result_confirmation():
    result = create_result(
        offers_found=0,
        empty_result_confirmed=True,
    )

    data = result.to_dict()

    assert data["empty_result_confirmed"] is True
    assert data["offers_found"] == 0
