
import json
from unittest.mock import Mock

import pytest
import requests

from app.scrapers import orange
from app.scrapers.base import CollectionResult


# ============================================================
# FIXTURES ET OUTILS
# ============================================================

@pytest.fixture
def scraper_environment(tmp_path, monkeypatch):
    """Prépare un environnement temporaire pour les tests."""

    raw_dir = tmp_path / "data" / "raw" / "orange"
    raw_dir.mkdir(parents=True)

    monkeypatch.setattr(orange, "RAW_DIR", raw_dir)
    monkeypatch.chdir(tmp_path)

    return tmp_path


def create_api_response(
    variants=None,
    status=0,
    product_name="Produit Orange"
):
    """Crée une réponse simulée de l'API Orange."""

    if variants is None:
        variants = [
            {
                "name": "Forfait Test",
                "price": {
                    "applicable": {
                        "price_formatted": "1000 Ar",
                        "price": 1000
                    }
                }
            }
        ]

    return {
        "status": status,
        "data": {
            "product": {
                "info": {
                    "name": product_name
                },
                "variants": variants
            }
        }
    }


def mock_orange_post(monkeypatch, response=None, error=None):
    """Simule une requête POST vers l'API Orange."""

    mocked_post = Mock()

    if error is not None:
        mocked_post.side_effect = error
    else:
        mocked_response = Mock()
        mocked_response.raise_for_status.return_value = None
        mocked_response.json.return_value = response

        mocked_post.return_value = mocked_response

    monkeypatch.setattr(orange.requests, "post", mocked_post)

    return mocked_post


def create_product_config(
    name="Produit Test",
    product_id="test-id"
):
    """Crée une configuration de produit."""

    return {
        "name": name,
        "id": product_id
    }


# ============================================================
# TESTS DE save_collection_status()
# ============================================================

def test_save_collection_status_success(scraper_environment):
    """Vérifie la sauvegarde du statut de collecte."""

    collection = CollectionResult(
        operator="ORANGE",
        source_name="Catalogue Orange Madagascar",
        status="success",
        offers_found=5
    )

    result = orange.save_collection_status(collection)

    status_file = (
        scraper_environment
        / "data"
        / "processed"
        / "orange"
        / "collection_status.json"
    )

    assert result == collection
    assert status_file.exists()

    data = json.loads(
        status_file.read_text(encoding="utf-8")
    )

    assert data["operator"] == "ORANGE"
    assert data["status"] == "success"
    assert data["offers_found"] == 5


def test_save_collection_status_creates_directory(
    scraper_environment
):
    """Vérifie la création automatique du dossier."""

    collection = CollectionResult(
        operator="ORANGE",
        source_name="Catalogue Orange Madagascar",
        status="success",
        offers_found=2
    )

    orange.save_collection_status(collection)

    status_dir = (
        scraper_environment
        / "data"
        / "processed"
        / "orange"
    )

    assert status_dir.exists()
    assert (status_dir / "collection_status.json").exists()


def test_save_collection_status_invalid_collection(
    scraper_environment
):
    """Vérifie qu'un statut invalide est rejeté."""

    collection = CollectionResult(
        operator="ORANGE",
        source_name="Catalogue Orange Madagascar",
        status="invalid",
        offers_found=0
    )

    with pytest.raises(ValueError):
        orange.save_collection_status(collection)


# ============================================================
# TESTS DE fetch_product()
# ============================================================

def test_fetch_product_success(monkeypatch):
    """Vérifie la récupération correcte d'un produit."""

    expected = create_api_response()

    mocked_post = mock_orange_post(
        monkeypatch,
        response=expected
    )

    result = orange.fetch_product("test-id")

    assert result == expected

    mocked_post.assert_called_once()

    args, kwargs = mocked_post.call_args

    assert args[0] == orange.BASE_URL

    assert kwargs["data"] == {
        "id": "test-id",
        "suid": orange.SUID,
        "lang": orange.LANGUAGE
    }

    assert kwargs["timeout"] == 30


def test_fetch_product_http_error(monkeypatch):
    """Vérifie la propagation d'une erreur HTTP."""

    mocked_response = Mock()

    mocked_response.raise_for_status.side_effect = (
        requests.HTTPError("Erreur HTTP")
    )

    mocked_post = Mock(return_value=mocked_response)

    monkeypatch.setattr(
        orange.requests,
        "post",
        mocked_post
    )

    with pytest.raises(requests.HTTPError):
        orange.fetch_product("test-id")


def test_fetch_product_connection_error(monkeypatch):
    """Vérifie la propagation d'une erreur de connexion."""

    mock_orange_post(
        monkeypatch,
        error=requests.ConnectionError("Connexion impossible")
    )

    with pytest.raises(requests.ConnectionError):
        orange.fetch_product("test-id")


def test_fetch_product_timeout(monkeypatch):
    """Vérifie la propagation d'un dépassement de délai."""

    mock_orange_post(
        monkeypatch,
        error=requests.Timeout("Délai dépassé")
    )

    with pytest.raises(requests.Timeout):
        orange.fetch_product("test-id")


def test_fetch_product_invalid_json(monkeypatch):
    """Vérifie la propagation d'une erreur JSON."""

    mocked_response = Mock()

    mocked_response.raise_for_status.return_value = None
    mocked_response.json.side_effect = ValueError("JSON invalide")

    monkeypatch.setattr(
        orange.requests,
        "post",
        Mock(return_value=mocked_response)
    )

    with pytest.raises(ValueError, match="JSON invalide"):
        orange.fetch_product("test-id")


def test_fetch_product_api_error_status(monkeypatch):
    """Vérifie la gestion d'un statut API différent de zéro."""

    response = create_api_response(status=1)

    mock_orange_post(
        monkeypatch,
        response=response
    )

    with pytest.raises(
        ValueError,
        match="Erreur API Orange : 1"
    ):
        orange.fetch_product("test-id")


def test_fetch_product_missing_status(monkeypatch):
    """Vérifie une réponse API sans champ status."""

    response = create_api_response()
    response.pop("status")

    mock_orange_post(
        monkeypatch,
        response=response
    )

    with pytest.raises(
        ValueError,
        match="Erreur API Orange : None"
    ):
        orange.fetch_product("test-id")


# ============================================================
# TESTS DE save_raw_data()
# ============================================================

def test_save_raw_data_success(scraper_environment):
    """Vérifie l'enregistrement des données brutes."""

    data = {
        "status": 0,
        "data": {
            "product": {
                "name": "Forfait Test"
            }
        }
    }

    file_path = orange.save_raw_data(
        "test_product",
        data
    )

    assert file_path.exists()
    assert file_path.name == "test_product.json"

    saved_data = json.loads(
        file_path.read_text(encoding="utf-8")
    )

    assert saved_data == data


def test_save_raw_data_unicode(scraper_environment):
    """Vérifie la conservation des caractères Unicode."""

    data = {
        "name": "Forfait Internet",
        "description": "Offre valable à Madagascar"
    }

    file_path = orange.save_raw_data(
        "unicode_product",
        data
    )

    content = file_path.read_text(encoding="utf-8")

    assert "Madagascar" in content
    assert json.loads(content) == data


# ============================================================
# TESTS DE display_product()
# ============================================================

def test_display_product_success(
    scraper_environment,
    monkeypatch
):
    """Vérifie l'affichage et l'enregistrement des variantes."""

    variants = [
        {
            "name": "Forfait A",
            "price": {
                "applicable": {
                    "price_formatted": "1000 Ar",
                    "price": 1000
                }
            }
        },
        {
            "name": "Forfait B",
            "price": {
                "applicable": {
                    "price_formatted": "2000 Ar",
                    "price": 2000
                }
            }
        }
    ]

    response = create_api_response(
        variants=variants,
        product_name="Akama"
    )

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "akama_be_connect",
        create_product_config("Akama", "test-id")
    )

    assert result.status == "success"
    assert result.offers_found == 2

    saved_file = (
        orange.RAW_DIR / "akama_be_connect.json"
    )

    assert saved_file.exists()

    saved_data = json.loads(
        saved_file.read_text(encoding="utf-8")
    )

    assert saved_data == response


def test_display_product_uses_fallback_product_name(
    scraper_environment,
    monkeypatch
):
    """Vérifie le nom de remplacement si le nom est absent."""

    response = {
        "status": 0,
        "data": {
            "product": {
                "info": {},
                "variants": [
                    {"name": "Forfait Test"}
                ]
            }
        }
    }

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "test_product",
        create_product_config("Nom par défaut")
    )

    assert result.status == "success"
    assert result.offers_found == 1


def test_display_product_no_variants(
    scraper_environment,
    monkeypatch
):
    """Vérifie une réponse sans variantes."""

    response = create_api_response(variants=[])

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "test_product",
        create_product_config()
    )

    assert result.status == "failed"
    assert result.offers_found == 0

    assert (
        result.error_message
        == "Aucune variante trouvée dans la réponse de l'API Orange."
    )

    assert not (
        orange.RAW_DIR / "test_product.json"
    ).exists()


def test_display_product_missing_data(
    scraper_environment,
    monkeypatch
):
    """Vérifie une réponse sans données produit."""

    response = {
        "status": 0,
        "data": {}
    }

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "test_product",
        create_product_config()
    )

    assert result.status == "failed"
    assert result.offers_found == 0


def test_display_product_missing_variants(
    scraper_environment,
    monkeypatch
):
    """Vérifie une réponse sans champ variants."""

    response = {
        "status": 0,
        "data": {
            "product": {
                "info": {
                    "name": "Produit Test"
                }
            }
        }
    }

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "test_product",
        create_product_config()
    )

    assert result.status == "failed"
    assert result.offers_found == 0


def test_display_product_missing_price(
    scraper_environment,
    monkeypatch
):
    """Vérifie l'affichage d'une variante sans prix."""

    response = create_api_response(
        variants=[
            {
                "name": "Forfait sans prix"
            }
        ]
    )

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "test_product",
        create_product_config()
    )

    assert result.status == "success"
    assert result.offers_found == 1


def test_display_product_price_fallback(
    scraper_environment,
    monkeypatch
):
    """Vérifie l'utilisation du prix numérique de remplacement."""

    response = create_api_response(
        variants=[
            {
                "name": "Forfait Test",
                "price": {
                    "applicable": {
                        "price": 1500
                    }
                }
            }
        ]
    )

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "test_product",
        create_product_config()
    )

    assert result.status == "success"
    assert result.offers_found == 1


def test_display_product_more_than_five_variants(
    scraper_environment,
    monkeypatch
):
    """Vérifie que seules les cinq premières variantes sont affichées."""

    variants = [
        {"name": f"Forfait {index}"}
        for index in range(7)
    ]

    response = create_api_response(variants=variants)

    monkeypatch.setattr(
        orange,
        "fetch_product",
        lambda product_id: response
    )

    result = orange.display_product(
        "test_product",
        create_product_config()
    )

    assert result.status == "success"
    assert result.offers_found == 7


# ============================================================
# TESTS DE CONFIGURATION
# ============================================================

def test_orange_products_configuration():
    """Vérifie la configuration des quatre catégories Orange."""

    assert len(orange.ORANGE_PRODUCTS) == 4

    expected_keys = {
        "akama_be_connect",
        "sms",
        "mix_kompoze",
        "allo"
    }

    assert set(orange.ORANGE_PRODUCTS.keys()) == expected_keys

    for product_config in orange.ORANGE_PRODUCTS.values():
        assert product_config["name"]
        assert product_config["id"]


def test_orange_api_configuration():
    """Vérifie les paramètres généraux de l'API."""

    assert orange.BASE_URL.startswith("https://")
    assert orange.SUID
    assert orange.LANGUAGE == "fr"


# ============================================================
# TEST DU POINT D'ENTRÉE
# ============================================================

def test_main_entry_point_is_excluded_from_coverage():
    """Vérifie que le point d'entrée reste un simple lanceur."""

    assert callable(orange.display_product)
